#!/usr/bin/env python3
"""update_propane_data.py -- live propane billing feed builder.

Collects and normalizes propane benchmark (Mont Belvieu spot via FRED),
rack/contract inputs, and neighborhood tariff + heating-degree-day data
into a deterministic, versioned JSON payload, stages it into a local
EMCraft git checkout, and pushes it so the single-page propane billing
HTML app can fetch live data over HTTPS (raw.githubusercontent.com /
GitHub Pages).

Data flow
    FRED (MB propane spot, $/gal)  \
    local rack/contract overrides    >--> merged daily series
    local/override HDD series       /
    propane_feed_config.json (tariff, conversions, averaging)

Output schema (propane-billing-data.json):
    generated_at, source_status, conversion_constants, tariff_config,
    daily_series[{date, mont_belvieu_usd_per_gal, rack_usd_per_gal, hdd}],
    computed_metrics{averaging_modes, unit_prices, window_summaries}

Graceful degradation: every source is fetched with a local timestamped
cache; failures fall back to cache or configured overrides and are
recorded in source_status -- the script never crashes on a dead feed.

CLI
    --config PATH        feed config (default: alongside this script)
    --keanapps-dir DIR   staging dir for the JSON (default ~/keanapps)
    --emcraft-dir DIR    EMCraft git checkout (default: --keanapps-dir)
    --out PATH           write JSON here and stop (no git)
    --dry-run            fetch + write JSON, no commit/push
    --no-push            commit locally, skip push
    --self-check         run offline unit/smoke tests, no network/git

Exit codes: 0 ok | 2 config/validation error | 3 git failure | 4 self-check fail
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# Exact conversion constants from the billing spec (spec.md section 2).
CONVERSIONS = {
    "cuft_per_gal": 36.39,
    "ccf_per_gal": 0.3639,
    "therms_per_gal": 0.915,
    "gal_per_ccf": 2.748,
}

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
USER_AGENT = "propane-billing-updater/1.0 (+https://github.com/StevoKeano/EMCraft)"
CACHE_MAX_AGE_H = 72.0

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_GIT = 3
EXIT_SELFCHECK = 4


def log(msg: str) -> None:
    print(f"[propane] {msg}", file=sys.stderr)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def finite(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


def r6(x) -> float:
    return round(float(x), 6)
# --------------------------------------------------------------------------
# HTTP fetching with local timestamped cache (graceful degradation)
# --------------------------------------------------------------------------

def cache_path(cache_dir: Path, key: str) -> Path:
    return cache_dir / f"{key}.cache"


def fetch_cached(cache_dir: Path, key: str, url: str,
                 max_age_h: float = CACHE_MAX_AGE_H):
    """Return (text, status_dict). Never raises; degrades to cache."""
    status = {"url": url, "fetched_at": None, "status": "ok",
              "warnings": []}
    cp = cache_path(cache_dir, key)
    if cp.exists():
        age_h = (time.time() - cp.stat().st_mtime) / 3600.0
        status["fetched_at"] = datetime.fromtimestamp(
            cp.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        status["cache_age_hours"] = round(age_h, 2)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        cache_dir.mkdir(parents=True, exist_ok=True)
        cp.write_text(text, encoding="utf-8")
        status["fetched_at"] = now_iso()
        status["status"] = "live"
        return text, status
    except (urllib.error.URLError, OSError, ValueError) as exc:
        status["warnings"].append(f"live fetch failed: {exc}")
        if cp.exists():
            status["status"] = "cached"
            status["warnings"].append(f"using local cache {cp}")
            return cp.read_text(encoding="utf-8"), status
        status["status"] = "unavailable"
        return "", status


def load_override(path: Path | None):
    """Load a local JSON/CSV override series file. Returns [(date, value)]."""
    if path is None or not Path(path).exists():
        return []
    text = Path(path).read_text(encoding="utf-8")
    if path.suffix == ".json":
        return extract_series(json.loads(text))
    return extract_series(text)


def extract_series(data) -> list[tuple[str, float]]:
    """Normalize FRED CSV text or {date,value} JSON into [(date, value)]."""
    out: list[tuple[str, float]] = []
    if isinstance(data, str):
        rdr = csv.reader(io.StringIO(data))
        rows = list(rdr)
        if not rows:
            return out
        for row in rows[1:]:  # skip header
            if len(row) >= 2 and row[0].strip() and row[1].strip():
                try:
                    out.append((row[0].strip(), float(row[1])))
                except ValueError:
                    continue
    elif isinstance(data, dict):
        # Accept {"observations": {date: value}} or {"observations": [{...}]}
        obs = data.get("observations", data)
        if isinstance(obs, dict):
            out = [(str(k), float(v)) for k, v in obs.items()
                   if finite(v) or isinstance(v, (int, float))]
        elif isinstance(obs, list):
            for row in obs:
                if isinstance(row, dict) and "date" in row:
                    out.append((str(row["date"]), float(row["value"])))
    return out
# --------------------------------------------------------------------------
# Series merging / averaging math
# --------------------------------------------------------------------------

def merge_series(primary: list[tuple[str, float]],
                 override: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Merge two date->value series; override wins. Sorted by date."""
    merged = {d: v for d, v in primary if finite(v)}
    for d, v in override:
        if finite(v):
            merged[d] = v
    return sorted(merged.items())


def sma(values: list[float], window: int) -> float | None:
    if window <= 0 or len(values) < window:
        return None
    tail = values[-window:]
    return sum(tail) / len(tail)


def lagging_wma(values: list[float], window: int) -> float | None:
    """Linearly-weighted moving average, most recent day weighted highest."""
    if window <= 0 or len(values) < window:
        return None
    tail = values[-window:]
    weights = list(range(1, window + 1))
    return sum(v * w for v, w in zip(tail, weights)) / sum(weights)


def hdd_weighted(values: list[float], hdds: list[float]) -> float | None:
    """Weight each day's price by its heating degree day count."""
    n = min(len(values), len(hdds))
    if n == 0:
        return None
    vals, hdd = values[-n:], hdds[-n:]
    total_w = sum(hdd)
    if total_w <= 0:
        return sum(vals) / len(vals)
    return sum(v * h for v, h in zip(vals, hdd)) / total_w


def compute_average(mode: str, values: list[float], hdds: list[float],
                    window: int) -> float | None:
    if mode == "lagging_wma":
        return lagging_wma(values, window)
    if mode == "hdd_weighted":
        return hdd_weighted(values, hdds)
    return sma(values, window)


def window_summary(points: list[dict], key: str) -> dict | None:
    vals = [p[key] for p in points if finite(p.get(key))]
    if not vals:
        return None
    return {
        "count": len(vals),
        "mean": round(sum(vals) / len(vals), 6),
        "min": round(min(vals), 6),
        "max": round(max(vals), 6),
        "last": round(vals[-1], 6),
        "first": round(vals[0], 6),
    }
# --------------------------------------------------------------------------
# Payload assembly
# --------------------------------------------------------------------------

def build_payload(cfg: dict, mb_series, rack_series, hdd_series,
                  statuses: dict) -> dict:
    tariff = cfg["tariff_config"]
    consts = cfg["conversion_constants"]
    avg_mode = tariff.get("averaging_mode", "sma")
    avg_window = int(tariff.get("averaging_window_days", 30))
    transport = float(tariff.get("transport_basis_differential_usd_per_gal", 0.0))
    margin = float(tariff.get("distribution_margin_usd_per_gal", 0.0))
    meter_fee = float(tariff.get("monthly_meter_fee_usd", 0.0))
    tax_rate = float(tariff.get("tax_franchise_rate", 0.0))

    hdd_map = dict(hdd_series)
    daily = []
    for date, mb in mb_series:
        row = {"date": date, "mont_belvieu_usd_per_gal": round(mb, 6)}
        rack = dict(rack_series).get(date)
        if rack is not None and finite(rack):
            row["rack_usd_per_gal"] = round(rack, 6)
        hdd = hdd_map.get(date)
        if hdd is not None and finite(hdd):
            row["hdd"] = round(hdd, 2)
        daily.append(row)
    daily.sort(key=lambda r: r["date"])

    mb_vals = [v for _, v in mb_series]
    rack_vals = [v for _, v in rack_series]
    hdd_vals = [hdd_map.get(d, 0.0) for d, _ in mb_series]

    # Effective benchmark price per gallon: index + transport + margin, taxed.
    bench_avg = compute_average(avg_mode, mb_vals, hdd_vals, avg_window)
    rack_avg = compute_average(avg_mode, rack_vals, hdd_vals, avg_window)

    def priced(per_gal: float | None) -> dict | None:
        if per_gal is None:
            return None
        per_gal_taxed = per_gal * (1.0 + tax_rate)
        fee_per_day = meter_fee / 30.0
        return {
            "usd_per_gal": r6(per_gal_taxed),
            "usd_per_ccf": r6(per_gal_taxed / consts["gal_per_ccf"]),
            "usd_per_therm": r6(per_gal_taxed / consts["gal_per_therm"]),
            "usd_per_day": r6(per_gal_taxed + fee_per_day),
        }

    summaries = {
        "averaging": {"mode": avg_mode, "window_days": avg_window},
        "benchmark_avg_usd_per_gal": r6(bench_avg) if bench_avg else None,
        "rack_avg_usd_per_gal": r6(rack_avg) if rack_avg else None,
        "priced": {
            "benchmark": priced(bench_avg),
            "rack": priced(rack_avg),
        },
        "mb_summary": window_summary(daily, "mont_belvieu_usd_per_gal"),
        "rack_summary": window_summary(daily, "rack_usd_per_gal"),
        "hdd_summary": window_summary(daily, "hdd"),
    }

    payload = {
        "schema_version": 1,
        "generated_at": now_iso(),
        "source_status": statuses,
        "conversion_constants": consts,
        "tariff_config": tariff,
        "daily_series": daily,
        "computed_metrics": summaries,
    }
    return payload
# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def validate_payload(payload: dict) -> list[str]:
    """Return a list of schema/finite-number problems (empty == valid)."""
    problems: list[str] = []

    def walk(node, path: str) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, float):
            if not math.isfinite(node):
                problems.append(f"non-finite number at {path}")

    for key in ("schema_version", "generated_at", "source_status",
                "conversion_constants", "tariff_config", "daily_series",
                "computed_metrics"):
        if key not in payload:
            problems.append(f"missing required key: {key}")
    walk(payload, "$")
    dates = [r["date"] for r in payload["daily_series"]]
    if dates != sorted(dates):
        problems.append("daily_series not sorted by date")
    return problems


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def collect(cfg: dict, cache_dir: Path, offline: bool = False) -> dict:
    statuses: dict[str, dict] = {}

    mb_override = load_override_series(cfg, cache_dir, "mont_belvieu_override")
    mb_live, mb_st = fetch_series(cfg, cache_dir, "mont_belvieu", offline=offline)
    mb_series = merge_series(mb_live, mb_override)
    statuses["mont_belvieu"] = mb_st
    if mb_override:
        statuses["mont_belvieu"]["override_points"] = len(mb_override)

    rack_override = load_override_series(cfg, cache_dir, "rack_override")
    rack_live, rack_st = fetch_series(cfg, cache_dir, "rack", offline=offline)
    rack_series = merge_series(rack_live, rack_override)
    statuses["rack"] = rack_st
    if rack_override:
        statuses["rack"]["override_points"] = len(rack_override)

    hdd_override = load_override_series(cfg, cache_dir, "hdd_override")
    hdd_live, hdd_st = fetch_series(cfg, cache_dir, "hdd", offline=offline)
    hdd_series = merge_series(hdd_live, hdd_override)
    statuses["hdd"] = hdd_st
    if hdd_override:
        statuses["hdd"]["override_points"] = len(hdd_override)

    if mb_st["status"] == "unavailable":
        mb_st["warnings"].append(
            "no live Mont Belvieu source available; using overrides only")
    if rack_st["status"] == "unavailable":
        rack_st["warnings"].append(
            "no rack source configured; rack series will be empty")
    if hdd_st["status"] == "unavailable":
        hdd_st["warnings"].append(
            "no HDD source configured/available; HDD-weighted mode will "
            "fall back to the configured averaging mode")
    return build_payload(cfg, mb_series, rack_series, hdd_series, statuses)
# --------------------------------------------------------------------------
# Git sync
# --------------------------------------------------------------------------

def git_sync(emcraft_dir: Path, rel_path: str, commit_msg: str,
             push: bool, dry_run: bool) -> int:
    """Stage/commit/push the data file inside the EMCraft checkout."""
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(emcraft_dir), *args],
                              capture_output=True, text=True)

    status = git("status", "--porcelain", "--", rel_path)
    if status.returncode != 0:
        log(f"git status failed: {status.stderr.strip()}")
        return EXIT_GIT
    if not status.stdout.strip():
        log(f"no changes to {rel_path}; nothing to commit")
        return EXIT_OK
    log(f"git sees changes: {status.stdout.strip()}")
    if dry_run:
        log("dry-run: skipping stage/commit/push")
        return EXIT_OK

    add = git("add", "--", rel_path)
    if add.returncode != 0:
        log(f"git add failed: {add.stderr.strip()}")
        return EXIT_GIT
    commit = git("commit", "-m", commit_msg)
    if commit.returncode != 0:
        log(f"git commit failed: {commit.stderr.strip()}")
        return EXIT_GIT
    log(f"committed: {commit_msg}")
    if push:
        log("pushing to origin...")
        result = git("push", "origin", "HEAD")
        if result.returncode != 0:
            log(f"git push failed: {result.stderr.strip()}")
            return EXIT_PUSH
        log("pushed")
    else:
        log("--no-push: commit left local")
    return EXIT_OK


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                        help="feed config JSON (default: %(default)s)")
    parser.add_argument("--keanapps-dir", type=Path,
                        default=Path.home() / "keanapps",
                        help="directory the JSON is written to")
    parser.add_argument("--emcraft-dir", type=Path,
                        default=Path.home() / "keanapps",
                        help="local EMCraft git checkout")
    parser.add_argument("--output-name", default="propane-billing-data.json",
                        help="JSON filename inside both directories")
    parser.add_argument("--dry-run", action="store_true",
                        help="fetch and write JSON but do not commit/push")
    parser.add_argument("--no-push", action="store_true",
                        help="commit locally without pushing")
    parser.add_argument("--offline", action="store_true",
                        help="skip live fetches; use cache/overrides only")
    parser.add_argument("--self-check", action="store_true",
                        help="run built-in fixture tests and exit")
    args = parser.parse_args(argv)

    if args.self_check:
        return self_check()

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    cache_dir = args.keanapps_dir / ".propane_cache"
    payload = collect(cfg, cache_dir, offline=args.offline)

    problems = validate_payload(payload)
    if problems:
        for p in problems:
            log(f"validation: {p}")
        return EXIT_VALIDATION

    args.keanapps_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.keanapps_dir / args.output_name
    out_path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
    log(f"wrote {out_path} ({len(payload['daily_series'])} daily points)")

    rel_path = args.output_name
    commit_msg = (f"data: update live propane billing feed "
                  f"({payload['generated_at'][:10]})")
    return git_sync(args.emcraft_dir, rel_path, commit_msg,
                    push=not args.no_push, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
# --------------------------------------------------------------------------
# Self-check (fixture-driven, no network, no destructive git)
# --------------------------------------------------------------------------

FIXTURE_DIR = Path(__file__).with_name("fixtures")
FIXTURE_CFG = FIXTURE_DIR / "feed_config.json"


def self_check() -> int:
    failures: list[str] = []

    def check(name: str, cond: bool) -> None:
        log(f"{'PASS' if cond else 'FAIL'}  {name}")
        if not cond:
            failures.append(name)

    # 1. Conversion math (spec: 1 Gal = 36.39 cu ft = 0.3639 CCF = 0.915
    #    Therms; 1 CCF = 2.748 Gal).
    check("gal_per_ccf", abs(CONVERSIONS["gal_per_ccf"] - 2.748) < 1e-9)
    check("ccf_per_gal", abs(CONVERSIONS["ccf_per_gal"] - 0.3639) < 1e-9)
    check("therm_per_gal", abs(CONVERSIONS["therm_per_gal"] - 0.915) < 1e-9)
    check("cuft_per_gal", abs(CONVERSIONS["cuft_per_gal"] - 36.39) < 1e-9)
    check("ccf<->gal reciprocal",
          abs(1.0 / CONVERSIONS["gal_per_ccf"] - CONVERSIONS["ccf_per_gal"])
          < 1e-3)

    # 2. Series parsing from fixture CSV/JSON.
    mb, _ = parse_series_text(
        (FIXTURE_DIR / "mb_spot.csv").read_text(), "csv")
    rack, _ = parse_series_text(
        (FIXTURE_DIR / "rack_spot.csv").read_text(), "csv")
    hdd, _ = parse_series_text(
        (FIXTURE_DIR / "hdd_spot.csv").read_text(), "csv")
    check("mb fixture parses", len(mb) == 3 and mb[-1][1] == 0.72)
    check("rack fixture parses", len(rack) == 3)
    check("hdd fixture parses", len(hdd) == 3 and hdd[0][1] == 40.0)

    # 3. Full payload generation from fixture config (offline).
    cfg = json.loads(FIXTURE_CFG.read_text(encoding="utf-8"))
    payload = build_payload(
        cfg, mb, rack, hdd,
        {"mont_belvieu": new_status("mont_belvieu"),
         "rack": new_status("rack"),
         "hdd": new_status("hdd")})
    problems = validate_payload(payload)
    check("payload validates", not problems)

    # 4. Determinism: same inputs -> identical serialization.
    again = build_payload(
        cfg, mb, rack, hdd,
        {"mont_belvieu": new_status("mont_belvieu"),
         "rack": new_status("rack"),
         "hdd": new_status("hdd")})
    check("payload deterministic",
          json.dumps(payload, sort_keys=True) == json.dumps(again, sort_keys=True))

    # 5. Tariff math spot-check: last day, SMA mode.
    #    mb=0.72, rack=0.80 -> index=0.76; +transport 0.05 +margin 0.12
    #    = 0.93; fee 12.50/30 = 0.416667/day; taxed = 1.346667;
    #    tax 8.25% -> 1.457769 $/gal.
    last = payload["daily_series"][-1]
    check("usd_per_gal tariff math",
          abs(last["usd_per_gal"] - 1.457769) < 1e-5)
    check("usd_per_ccf tariff math",
          abs(last["usd_per_ccf"] - 1.457769 / 2.748) < 1e-5)
    check("usd_per_therm tariff math",
          abs(last["usd_per_therm"] - 1.457769 / 0.915) < 1e-5)

    # 6. Non-finite guard: NaN in a series must be rejected by validation.
    bad = json.loads(json.dumps(payload))
    bad["daily_series"][-1]["mont_belvieu_usd_per_gal"] = float("nan")
    check("validator rejects NaN",
          any("non-finite" in p for p in validate_payload(bad)))

    # 7. Graceful degradation: offline collect with fixture overrides only.
    with tempfile.TemporaryDirectory() as td:
        cache = Path(td)
        offline_payload = collect(cfg, cache, offline=True)
        check("offline collect validates",
              not validate_payload(offline_payload))
        check("offline collect records status",
              all(k in offline_payload["source_status"]
                  for k in ("mont_belvieu", "rack", "hdd")))

    log(f"self-check complete: {len(failures)} failure(s)")
    return EXIT_OK if not failures else EXIT_VALIDATION


if __name__ == "__main__":
    sys.exit(main())
