#!/usr/bin/env python3
"""Fetch daily Mont Belvieu spot propane (FRED DPROPANEMBTX) and Lakeway TX HDD
(Open-Meteo), write propane-billing-data.json, and optionally commit/push."""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.parse
import urllib.request

LAKEWAY_LAT = 30.3638
LAKEWAY_LON = -97.9795

CONVERSIONS = {
    "gal_to_cuft": 36.39,
    "gal_to_ccf": 0.3639,
    "gal_to_therms": 0.915,
    "ccf_to_gal": 2.748,
}

TARIFF_CONFIG = {
    "transport_diff_usd_per_gal": 0.14,
    "distribution_margin_usd_per_gal": 1.4876,
    "monthly_meter_fee_usd": 15.0,
    "tax_franchise_rate_pct": 0.0,
    "default_averaging_mode": "SMA",
}

REFERENCE_STATEMENT = {
    "provider": "Webberville Propane, Inc.",
    "account": "397600",
    "customer": "STEPHEN KEAN",
    "service_address": "203 HIGHVIEW TRAIL, LAKEWAY TX 78738",
    "statement_date": "2026-11-30",
    "read_date": "2026-11-24",
    "due_date": "2026-12-31",
    "begin_date": "2026-10-25",
    "end_date": "2026-11-24",
    "prev_read": 32900.0,
    "pres_read": 34000.0,
    "begin_ccf": 329.0,
    "end_ccf": 340.0,
    "usage_ccf": 11.0,
    "billed_gallons": 30.4,
    "billed_rate_usd_per_gal": 2.72,
    "billed_vapor_charge_usd": 82.58,
    "service_fee_usd": 15.0,
    "total_due_usd": 97.58,
}


def fetch_fred_observations(series_id: str, start_date: str, api_key: str) -> dict[str, float]:
    params = urllib.parse.urlencode({
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start_date,
    })
    url = f"https://api.stlouisfed.org/fred/series/observations?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "EMCraft-Propane/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FRED HTTP {exc.code} for {series_id}: {detail[:400]}") from exc 
    out: dict[str, float] = {}
    for obs in payload.get("observations", []):
        d = obs.get("date")
        v = obs.get("value", ".")
        if d and v not in (".", "", None):
            try:
                out[d] = float(v)
            except ValueError:
                pass
    return out


def fetch_open_meteo_hdd(start_date: str, end_date: str) -> dict[str, float]:
    params = urllib.parse.urlencode({
        "latitude": LAKEWAY_LAT,
        "longitude": LAKEWAY_LON,
        "start_date": start_date,
        "end_date": end_date,
        "daily": "temperature_2m_mean",
        "temperature_unit": "fahrenheit",
        "timezone": "America/Chicago",
    })
    url = f"https://archive-api.open-meteo.com/v1/archive?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "EMCraft-Propane/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    daily = payload.get("daily", {})
    dates = daily.get("time", [])
    temps = daily.get("temperature_2m_mean", [])
    out: dict[str, float] = {}
    for d, t in zip(dates, temps):
        if d and t is not None:
            out[d] = round(max(0.0, 65.0 - float(t)), 2)
    return out


def build_payload(days: int = 366) -> dict:
    today = datetime.now(timezone.utc).date()
    start_dt = today - timedelta(days=days - 1)
    fetch_start = (start_dt - timedelta(days=10)).isoformat()
    start_iso = start_dt.isoformat()
    end_iso = today.isoformat()

    api_key = os.environ.get("FRED_API_KEY", "").strip()
    source_status = []

    mb_raw: dict[str, float] = {}
    if not api_key:
        raise RuntimeError("FRED_API_KEY is not set in environment")

    mb_raw = fetch_fred_observations("DPROPANEMBTX", fetch_start, api_key)
    if not mb_raw:
        raise RuntimeError("FRED DPROPANEMBTX returned 0 valid observations")
    source_status.append({
        "source": "fred_DPROPANEMBTX",
        "status": "live",
        "observations": len(mb_raw),
        "warning": None,
    })

    hdd_raw: dict[str, float] = {}
    try:
        hdd_raw = fetch_open_meteo_hdd(start_iso, end_iso)
        source_status.append({
            "source": "open_meteo_lakeway_tx",
            "status": "live",
            "observations": len(hdd_raw),
            "warning": None,
        })
    except Exception as exc:
        source_status.append({
            "source": "open_meteo_lakeway_tx",
            "status": "fallback",
            "warning": f"Open-Meteo fetch failed ({exc})",
        })

    # Forward-fill weekends/holidays from the latest trading day posting
    sorted_dates = sorted(mb_raw.keys())
    last_spot = mb_raw[sorted_dates[0]]
    for d in sorted_dates:
        if d <= start_iso:
            last_spot = mb_raw[d]

    tr = TARIFF_CONFIG["transport_diff_usd_per_gal"]
    dist = TARIFF_CONFIG["distribution_margin_usd_per_gal"]
    ccf_per_gal = CONVERSIONS["gal_to_ccf"]
    therm_per_gal = CONVERSIONS["gal_to_therms"]

    daily_series = []
    for i in range(days):
        cur = (start_dt + timedelta(days=i)).isoformat()
        if cur in mb_raw:
            last_spot = mb_raw[cur]
        spot = round(last_spot, 4)
        rack = round(spot + tr, 4)
        deliv_gal = round(rack + dist, 4)
        deliv_ccf = round(deliv_gal / ccf_per_gal, 5)
        deliv_therm = round(deliv_gal / therm_per_gal, 5)
        hdd = hdd_raw.get(cur, 0.0)
        daily_series.append({
            "date": cur,
            "mont_belvieu_usd_per_gal": spot,
            "rack_usd_per_gal": rack,
            "delivered_usd_per_gal": deliv_gal,
            "delivered_usd_per_ccf": deliv_ccf,
            "delivered_usd_per_therm": deliv_therm,
            "hdd": hdd,
        })

    tail30 = daily_series[-30:]
    sma_gal = round(sum(r["delivered_usd_per_gal"] for r in tail30) / len(tail30), 5)
    sma_ccf = round(sma_gal / ccf_per_gal, 5)
    sma_therm = round(sma_gal / therm_per_gal, 5)

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_status": source_status,
        "conversion_constants": CONVERSIONS,
        "tariff_config": TARIFF_CONFIG,
        "reference_statement": REFERENCE_STATEMENT,
        "summary": {
            "latest_date": daily_series[-1]["date"],
            "sma_30d_usd_per_gal": sma_gal,
            "sma_30d_usd_per_ccf": sma_ccf,
            "sma_30d_usd_per_therm": sma_therm,
        },
        "daily_series": daily_series,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keanapps-dir", default="/home/steve/keanapps")
    ap.add_argument("--emcraft-dir", default="/home/steve/keanapps")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    payload = build_payload()
    out_path = Path(args.keanapps_dir) / "propane-billing-data.json"
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(payload['daily_series'])} days, latest={payload['summary']['latest_date']}, spot=${payload['daily_series'][-1]['mont_belvieu_usd_per_gal']:.4f}/gal)")

    if args.dry_run:
        return 0

    repo = Path(args.emcraft_dir)
    diff = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "propane-billing-data.json"], capture_output=True, text=True)
    if not diff.stdout.strip():
        print("No JSON changes to commit.")
        return 0

    subprocess.run(["git", "-C", str(repo), "add", "propane-billing-data.json"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", f"data: update live FRED propane feed ({payload['summary']['latest_date']})"], check=True)
    if not args.no_push:
        subprocess.run(["git", "-C", str(repo), "push", "origin", "HEAD"], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
