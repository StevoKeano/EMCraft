#!/usr/bin/env python3
"""Regenerate cycle-data.json for cycle-engine.html from open macro APIs.

Pulls real series (World Bank primary; FRED/IMF/WID/GDELT best-effort),
converts each series to a level Z-score + 12-month momentum delta, and
writes cycle-data.json with per-determinant source coverage metadata.
Determinants with no working source carry their prior values forward
and are flagged "missing" so the popup shows honest coverage.

Usage:  python3 update_cycle_data.py [--out cycle-data.json]
Stdlib only. Run daily (cron / GitHub Action) and commit the output.
"""
import argparse
import io
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "cycle-data.json")
STATE_PATH = os.path.join(HERE, "gdelt_state.json")
DISABLED_PROVIDERS = set()
_GDELT_DOC_BLOCKED = False
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
SCHEMA = "cycle-engine-baselines-v1"
# Set FRED_API_KEY in the environment (or a CI secret). Never commit the key.
FRED_API_KEY = os.environ.get("FRED_API_KEY", "")

DETERMINANTS = [
    "1. Debt & Financial Cycle", "2. Reserve Currency Status", "3. Internal Order & Disorder",
    "4. Wealth, Income & Values Gaps", "5. External Order & Disorder", "6. Innovation & Technology",
    "7. Acts of Nature", "8. Education", "9. Competitiveness & Cost",
    "10. Economic Output", "11. Share of World Trade", "12. Military Strength",
    "13. Geology & Geography", "14. Resource Allocation", "15. Infrastructure & Investment",
    "16. Character & Civility", "17. Governance & Rule of Law", "18. Leadership",
]

COUNTRIES = {
    "United States": {"wb": "USA", "wid": "us", "fred": True,
                      "gdelt": '"united states" or "u.s."',
                      "db": {"reserve": "Q.W00.RAXGFXARUSDRT_PT"}},
    "China": {"wb": "CHN", "wid": "cn", "fred": False, "gdelt": '"china"',
              "db": {"reserve": "Q.W00.RAXGFXARCNYRT_PT"}},
    "European Union": {"wb": "EMU", "wid": "eu", "fred": False,
                       "gdelt": '"european union" or "eurozone"',
                       "db": {"reserve": "Q.W00.RAXGFXAREURORT_PT"}},
}

# determinant -> list of provider fetch specs (provider, series id, sign)
SERIES_SPEC = {
    "1. Debt & Financial Cycle": [
        ("wb", "FS.AST.PRVT.GD.ZS", -1),
        ("wb", "FS.AST.DOMS.GD.ZS", -1),
        ("fred", "T10Y2Y", -1),
        ("fred", "VIXCLS", -1),
    ],
    "2. Reserve Currency Status": [
        ("dbnomics", "reserve", 1),
    ],
    "3. Internal Order & Disorder": [("gdelt", "protest", -1)],
    "4. Wealth, Income & Values Gaps": [
        ("wid", "TOP10SHAREINCINC", -1),
        ("wb", "SI.DST.10TH.10", -1),
        ("wb", "SI.POV.GINI", -1),
    ],
    "5. External Order & Disorder": [("gdelt", "external", -1)],
    "6. Innovation & Technology": [
        ("wb", "GB.XPD.RSDV.GD.ZS", 1),
        ("wb", "IP.PAT.RESD", 1),
    ],
    "7. Acts of Nature": [("wb", "EN.GHG.CO2.PC.CE.AR5", -1)],
    "8. Education": [("wb", "SE.SEC.ENRR", 1), ("wb", "SE.TER.ENZZ", 1)],
    "9. Competitiveness & Cost": [("wb", "NE.TRD.GNFS.ZS", 1)],
    "10. Economic Output": [
        ("wb", "NY.GDP.MKTP.KD", 1),
        ("wb", "NY.GDP.MKTP.KD.ZG", 1),
        ("fred", "GDP", 1),
    ],
    "11. Share of World Trade": [
        ("wb", "TG.VAL.TOTL.GD.ZS", 1),
        ("fred", "B020RE1A156NBEA", 1),
    ],
    "12. Military Strength": [("wb", "MS.MIL.XPND.GD.ZS", 1)],
    "13. Geology & Geography": [("wb", "AG.LND.ARBL.ZS", 1)],
    "14. Resource Allocation": [("wb", "NE.GDI.TOTL.ZS", 1)],
    "15. Infrastructure & Investment": [("wb", "NE.GDI.FTOT.ZS", 1)],
    "16. Character & Civility": [("gdelt", "general", 1)],
}
MANUAL_DETERMINANTS = {
    "17. Governance & Rule of Law": "V-Dem/WJP require auth token — value carried forward",
    "18. Leadership": "No open series — value carried forward",
}

GDELT_QUERY = {
    "protest": "({country}) (protest OR riot OR unrest OR insurrection)",
    "external": "({country}) (war OR sanctions OR tariff OR blockade OR military buildup)",
    "general": "({country})",
}


def clamp(v, lo=-3.0, hi=3.0):
    return max(lo, min(hi, v))


def http_get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def http_get_bytes(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_wb(indicator, iso):
    url = ("https://api.worldbank.org/v2/country/{iso}/indicator/{ind}"
           "?format=json&date=1985:2026&per_page=100").format(iso=iso, ind=indicator)
    for attempt in range(3):
        try:
            data = json.loads(http_get(url, timeout=20))
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 2:
                raise
            print("  wb retry {n}/2 {ind} {iso}: {e}".format(
                n=attempt + 1, ind=indicator, iso=iso, e=str(exc)[:60]), flush=True)
            time.sleep(3 * (attempt + 1))
    if not isinstance(data, list) or len(data) < 2 or not data[1]:
        return []
    out = []
    for entry in data[1]:
        if entry.get("value") is None:
            continue
        try:
            out.append((datetime(int(entry["date"]), 6, 30), float(entry["value"])))
        except (ValueError, TypeError):
            continue
    return sorted(out)


def fetch_fred(series_id):
    url = ("https://api.stlouisfed.org/fred/series/observations"
           "?series_id={s}&api_key={k}&file_type=json&observation_start=1990-01-01"
           ).format(s=series_id, k=FRED_API_KEY)
    data = json.loads(http_get(url))
    if isinstance(data, dict) and data.get("error_message"):
        raise RuntimeError("FRED error: " + data["error_message"])
    out = []
    for obs in (data.get("observations") or []):
        value = obs.get("value")
        if value in (".", "", None):
            continue
        try:
            out.append((datetime.strptime(obs["date"], "%Y-%m-%d"), float(value)))
        except (KeyError, ValueError):
            continue
    return out


def fetch_imf(indicator, iso3):
    url = ("https://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/WEO/{c}.{i}"
           ).format(c=iso3, i=indicator)
    root = ET.fromstring(http_get(url))
    out = []
    for obs in root.iter("Obs"):
        try:
            period = obs.get("TIME_PERIOD")
            value = obs.get("OBS_VALUE")
            if len(period) == 4:
                dt = datetime(int(period), 6, 30)
            else:
                dt = datetime.strptime(period[:7], "%Y-%m")
            out.append((dt, float(value)))
        except (TypeError, ValueError):
            continue
    return out


def fetch_wid(code, wid_country):
    url = ("https://wid.world/api/wid_table_data_download.php"
           "?code={c}&country={k}&period=1980-2026&format=json").format(c=code, k=wid_country)
    data = json.loads(http_get(url))
    if isinstance(data, dict) and data.get("code"):
        raise RuntimeError("WID route error: " + str(data.get("message")))
    out = []
    for row in data if isinstance(data, list) else []:
        year = row.get("YEAR") or row.get("year")
        val = row.get(code) or row.get("VALUE")
        try:
            out.append((datetime(int(float(year)), 6, 30), float(val)))
        except (TypeError, ValueError):
            continue
    return out


def fetch_gdelt_tone(query, country_cfg):
    url = ("https://api.gdeltproject.org/api/v2/doc/doc?query={q}"
           "&mode=timelinetone&timespan=120d").format(
               q=urllib.parse.quote(query.format(country=country_cfg["gdelt"])))
    for attempt in range(3):
        try:
            text = http_get(url, timeout=20)
            break
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 2:
                raise
            wait = 20 * (attempt + 1)
            print("  gdelt 429; backing off {0}s".format(wait), flush=True)
            time.sleep(wait)
    out = []
    for match in re.finditer(r"(\d{8}),(-?\d+(?:\.\d+)?)", text):
        try:
            out.append((datetime.strptime(match.group(1), "%Y%m%d"), float(match.group(2))))
        except ValueError:
            continue
    return out


def parse_db_period(period):
    m = re.match(r"(\d{4})-Q(\d)", period)
    if m:
        return datetime(int(m.group(1)), 3 * int(m.group(2)), 28)
    m = re.match(r"(\d{4})-(\d{2})", period)
    if m:
        return datetime(int(m.group(1)), int(m.group(2)), 15)
    m = re.match(r"(\d{4})$", period)
    if m:
        return datetime(int(m.group(1)), 6, 30)
    return None


def fetch_dbnomics(provider, dataset, code):
    url = ("https://api.db.nomics.world/v22/series/{p}/{d}/{c}?observations=1"
           ).format(p=provider, d=dataset, c=code)
    data = json.loads(http_get(url, timeout=25))
    docs = (data.get("series") or {}).get("docs") or []
    if not docs:
        return []
    rec = docs[0]
    out = []
    for period, value in zip(rec.get("period") or [], rec.get("value") or []):
        if value in (None, "."):
            continue
        when = parse_db_period(str(period))
        if when is None:
            continue
        try:
            out.append((when, float(value)))
        except (TypeError, ValueError):
            continue
    return sorted(out)


GD_FIPS = {
    "United States": {"US"},
    "China": {"CH"},
    "European Union": {"AU", "BE", "BU", "CY", "DA", "EN", "ER", "EZ", "FI", "FR",
                       "GM", "GR", "HU", "EI", "IT", "LG", "LH", "LU", "MT", "NL",
                       "PL", "PO", "RO", "SI", "LO", "SP", "SW"},
}


def fetch_gdelt_snapshot():
    """Download the latest GDELT 2.0 daily export bucket (no DOC API rate limits).

    Returns {country: {"protest": n, "conflict": n, "tone": mean}, "date": "YYYY-MM-DD"}.
    """
    listing = http_get("https://data.gdeltproject.org/gdeltv2/lastupdate.txt", timeout=20)
    url = None
    stamp = None
    for line in listing.splitlines():
        if "export.CSV.zip" in line:
            url = line.split()[-1].replace("http://", "https://")
            stamp = line.split("/")[-1].split(".")[0][:8]
    if not url:
        raise RuntimeError("gdelt lastupdate.txt has no export file")
    zf = zipfile.ZipFile(io.BytesIO(http_get_bytes(url, timeout=120)))
    csv_name = zf.namelist()[0]
    acc = {name: {"protest": 0, "conflict": 0, "tones": []} for name in GD_FIPS}
    with zf.open(csv_name) as fh:
        for raw in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
            cols = raw.rstrip("\n").split("\t")
            if len(cols) < 54:
                continue
            geo = cols[53]
            if not geo:
                continue
            for name, codes in GD_FIPS.items():
                if geo not in codes:
                    continue
                root = cols[24]
                if root == "14":
                    acc[name]["protest"] += 1
                elif root in ("13", "15", "16"):
                    acc[name]["conflict"] += 1
                try:
                    acc[name]["tones"].append(float(cols[29]))
                except ValueError:
                    pass
    out = {"date": "{0}-{1}-{2}".format(stamp[:4], stamp[4:6], stamp[6:8]) if stamp else
           datetime.now(timezone.utc).strftime("%Y-%m-%d")}
    for name, a in acc.items():
        out[name] = {
            "protest": a["protest"],
            "conflict": a["conflict"],
            "tone": statistics.mean(a["tones"]) if a["tones"] else None,
        }
    return out


def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=1)
    os.replace(tmp, path)


def zscore(series, sign):
    """Return (z_level, z_delta_12m) for a dated value series, or None."""
    pts = [(d, v) for d, v in series if v is not None and math.isfinite(v)]
    if len(pts) < 8:
        return None
    nums = [v for _, v in pts]
    mean = statistics.mean(nums)
    stdev = statistics.pstdev(nums)
    if stdev == 0:
        return None
    latest_date, latest_val = pts[-1]

    def z_at(value):
        return (value - mean) / stdev

    z_now = z_at(latest_val)
    ref_date = latest_date - timedelta(days=365)
    older = [v for d, v in pts if d <= ref_date]
    z_ref = z_at(older[-1]) if older else z_at(nums[-2])
    return sign * clamp(z_now), sign * clamp(z_now - z_ref)


def zscore_anchor_tone(recent, prior, sign):
    """GDELT average tone has no long comparable history in one call —
    anchor around neutral 5.0 (sigma ~1.2) and use window-over-window delta."""
    if not recent:
        return None
    mean_recent = statistics.mean(v for _, v in recent)
    z_now = (mean_recent - 5.0) / 1.2
    if prior:
        z_ref = (statistics.mean(v for _, v in prior) - 5.0) / 1.2
    else:
        z_ref = 0.0
    return sign * clamp(z_now), sign * clamp(z_now - z_ref)


def split_recent_prior(series, days=60):
    if not series:
        return [], []
    cut = series[-1][0] - timedelta(days=days)
    return [p for p in series if p[0] > cut], [p for p in series if p[0] <= cut]


def collect_country(name, cfg, prev_data, notes_out, snap=None, state=None):
    global _GDELT_DOC_BLOCKED
    wb_cache, fred_cache, db_cache = {}, {}, {}
    levels, deltas, source_ids, statuses = [], [], [], []

    def log(msg):
        print("  [{0}] {1}".format(name, msg), flush=True)

    for det in DETERMINANTS:
        specs = [s for s in SERIES_SPEC.get(det, []) if s[0] not in DISABLED_PROVIDERS]
        det_z, det_d, det_ids = [], [], []
        for provider, sid, sign in specs:
            try:
                if provider == "wb":
                    if sid not in wb_cache:
                        wb_cache[sid] = fetch_wb(sid, cfg["wb"])
                        time.sleep(0.3)
                    z = zscore(wb_cache[sid], sign)
                elif provider == "fred":
                    if not cfg["fred"]:
                        continue
                    if not FRED_API_KEY:
                        det_ids.append("fred:{0}:nokey".format(sid))
                        continue
                    if sid not in fred_cache:
                        fred_cache[sid] = fetch_fred(sid)
                        time.sleep(0.5)
                    z = zscore(fred_cache[sid], sign)
                elif provider == "dbnomics":
                    code = (cfg.get("db") or {}).get(sid)
                    if not code:
                        continue
                    if code not in db_cache:
                        db_cache[code] = fetch_dbnomics("IMF", "COFER", code)
                        time.sleep(0.4)
                    z = zscore(db_cache[code], sign)
                elif provider == "imf":
                    z = zscore(fetch_imf(sid, cfg["imf"]), sign)
                elif provider == "wid":
                    z = zscore(fetch_wid(sid, cfg["wid"]), sign)
                elif provider == "gdelt":
                    try:
                        if _GDELT_DOC_BLOCKED:
                            raise urllib.error.HTTPError(
                                "https://api.gdeltproject.org", 429, "earlier 429", {}, None)
                        raw = fetch_gdelt_tone(GDELT_QUERY[sid], cfg)
                        time.sleep(5.5)
                        recent, prior = split_recent_prior(raw)
                        z = zscore_anchor_tone(recent, prior, sign)
                    except urllib.error.HTTPError as exc:
                        if exc.code != 429:
                            raise
                        _GDELT_DOC_BLOCKED = True
                        if snap is None or state is None:
                            raise
                        field = {"protest": "protest", "external": "conflict",
                                 "general": "tone"}[sid]
                        val = (snap.get(name) or {}).get(field)
                        if val is None:
                            raise RuntimeError("gdelt raw bucket has no {0} data".format(field))
                        hist = state.setdefault(name, {}).setdefault(det, [])
                        if not hist or hist[-1][0] != snap["date"]:
                            hist.append([snap["date"], val])
                        if len(hist) > 150:
                            del hist[:-150]
                        series = [(datetime.strptime(d, "%Y-%m-%d"), float(v)) for d, v in hist]
                        z = zscore(series, sign)
                        if z is None:
                            det_ids.append("gdelt-raw:{0}:accum({1}pts)".format(sid, len(series)))
                            log("gdelt raw {0}: accumulating history ({1} pts)".format(sid, len(series)))
                            continue
                        det_ids.append("gdelt-raw:{0}".format(sid))
                        det_z.append(z[0])
                        det_d.append(z[1])
                        log("gdelt raw {0} ({1} pts) -> z={2:+.2f} d={3:+.2f}".format(
                            sid, len(series), z[0], z[1]))
                        continue
                else:
                    continue
            except Exception as exc:
                det_ids.append("{0}:{1}:FAILED".format(provider, sid))
                notes_out.append((name, det, "{0} {1}: {2}".format(provider, sid, exc)))
                log("{0} {1} FAILED: {2}".format(provider, sid, str(exc)[:90]))
                continue
            if z is None:
                det_ids.append("{0}:{1}:nodata".format(provider, sid))
                log("{0} {1}: no usable observations".format(provider, sid))
                continue
            det_ids.append("{0}:{1}".format(provider, sid))
            det_z.append(z[0])
            det_d.append(z[1])
            log("{0} {1} -> z={2:+.2f} d={3:+.2f}".format(provider, sid, z[0], z[1]))

        if det_z:
            levels.append(statistics.mean(det_z))
            deltas.append(statistics.mean(det_d))
            statuses.append("ok" if det_z else "missing")
            source_ids.append(det_ids)
        else:
            carry = prev_data.get(name, {}).get(det)
            if carry is not None:
                levels.append(carry[0])
                deltas.append(carry[1])
            else:
                levels.append(0.0)
                deltas.append(0.0)
            statuses.append("missing")
            source_ids.append(det_ids)
    return levels, deltas, source_ids, statuses


def prev_snapshot(path):
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        return {}
    snap = {}
    for country, data in (old.get("baselines") or {}).items():
        snap[country] = dict(zip(DETERMINANTS, zip(data.get("level", []), data.get("delta", []))))
    return snap


def main():
    parser = argparse.ArgumentParser(description="Regenerate cycle-data.json from open data APIs")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--disable", default="", help="comma list of providers to skip: wb,fred,imf,wid,gdelt")
    args = parser.parse_args()
    DISABLED_PROVIDERS.update(p.strip() for p in args.disable.split(",") if p.strip())

    prev = prev_snapshot(args.out)
    baselines, det_acc, any_ok = {}, {}, False
    state = load_state(STATE_PATH)
    snap = None
    if "gdelt" not in DISABLED_PROVIDERS:
        try:
            snap = fetch_gdelt_snapshot()
            print("gdelt raw bucket {0}: US protest={1} conflict={2} tone={3}".format(
                snap["date"], snap["United States"]["protest"],
                snap["United States"]["conflict"], snap["United States"]["tone"]))
        except Exception as exc:
            print("gdelt raw bucket fetch failed: {0}".format(str(exc)[:80]))

    for name, cfg in COUNTRIES.items():
        notes = []
        levels, deltas, ids, statuses = collect_country(name, cfg, prev, notes, snap, state)
        baselines[name] = {
            "level": [round(clamp(v), 2) for v in levels],
            "delta": [round(clamp(v), 2) for v in deltas],
        }
        for i, det in enumerate(DETERMINANTS):
            note_bits = list(ids[i]) if any(ids[i]) else []
            if det in MANUAL_DETERMINANTS:
                note_bits.append(MANUAL_DETERMINANTS[det])
            if statuses[i] == "missing":
                note_bits.append("{0}: carried forward from prior snapshot".format(name))
            acc = det_acc.setdefault(det, {"statuses": [], "bits": []})
            acc["statuses"].append(statuses[i])
            acc["bits"].extend(note_bits)
        if any(s != "missing" for s in statuses):
            any_ok = True
        ok_count = sum(1 for s in statuses if s == "ok")
        print("{0}: {1}/18 determinants live".format(name, ok_count))
        for note in notes:
            print("   warn {0} / {1}: {2}".format(*note))

    if not any_ok:
        print("ERROR: every provider failed — leaving existing cycle-data.json untouched")
        return 1

    sources = {}
    for det, acc in det_acc.items():
        st = acc["statuses"]
        ok_n = sum(1 for s in st if s == "ok")
        if ok_n == len(st):
            gstatus = "ok"
        elif ok_n:
            gstatus = "partial"
        else:
            gstatus = "missing"
        seen, bits = set(), []
        for b in acc["bits"]:
            if b not in seen:
                seen.add(b)
                bits.append(b)
        providers = sorted({b.split(":")[0] for b in bits
                            if ":" in b and b.split(":")[0] not in COUNTRIES})
        sources[det] = {
            "source": ", ".join(providers) or "none",
            "status": gstatus,
            "retrieved": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "note": "; ".join(bits) or "no open source mapped",
        }

    selected = None
    if os.path.exists(args.out):
        try:
            with open(args.out, encoding="utf-8") as fh:
                selected = json.load(fh).get("country")
        except (OSError, ValueError):
            pass
    payload = {
        "schema": SCHEMA,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "auto-regenerated by update_cycle_data.py (World Bank / FRED / IMF / WID / GDELT)",
        "country": selected if selected in COUNTRIES else "United States",
        "sources": sources,
        "baselines": baselines,
    }
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, args.out)
    if state:
        save_state(STATE_PATH, state)
    print("wrote {0}".format(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
