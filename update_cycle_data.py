#!/usr/bin/env python3
"""Regenerate cycle-data.json for cycle-engine.html from open macro APIs.

Pulls real series (World Bank incl. GOV_WGI_*_EST governance indicators +
general-government gross debt (GC.DOD.TOTL.GD.ZS) + resource/endowment series,
FRED, IMF COFER via DBnomics, Eurostat Gini, Freedom House via DBnomics,
GDELT raw export window),
converts each series to a level Z-score + 12-month momentum delta, and
writes cycle-data.json with per-determinant source coverage metadata.
Structural / institutional and level-comparable ratios (governance/leadership
WGI, reserve share, R&D %GDP, military %GDP, Gini/inequality, arable land,
resource rents, renewables, CO2 per capita, and the credit/debt-to-GDP ratios)
are scored against a POOLED cross-country + historical baseline so the United
States, China, and European Union rank accurately relative to each other as well
as over time; cyclical flows (GDP, growth, patents, VIX, term spread, trade/
investment shares, education) and GDELT stay on single-country history.
Short-window GDELT raw series get a dispersion floor + reliability shrinkage so
8-20 day baselines cannot produce extreme Z-scores or momentum spikes.
Determinants with no working source carry their prior values forward
and are flagged "missing" so the popup shows honest coverage.

Usage:  python3 update_cycle_data.py [--out cycle-data.json]
Stdlib only. Run daily (cron / GitHub Action) and commit the output.
"""
import argparse
import io
import json
from concurrent.futures import ThreadPoolExecutor
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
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
    "United States": {"wb": "USA", "fred": True,
                      "gdelt": '"united states" or "u.s."',
                      "db": {"reserve": "Q.W00.RAXGFXARUSDRT_PT"},
                      "fh": "united-states"},
    "China": {"wb": "CHN", "fred": False, "gdelt": '"china"',
              "db": {"reserve": "Q.W00.RAXGFXARCNYRT_PT"},
              "fh": "china"},
    # WB/EUU publish no inequality or WGI values for the aggregate — fall back
    # to a member-state average (WB) plus the Eurostat EU-27 Gini (ilc_di12).
    "European Union": {"wb": "EMU", "fred": False,
                       "gdelt": '"european union" or "eurozone"',
                       "db": {"reserve": "Q.W00.RAXGFXAREURORT_PT"},
                       "wb_members": ["DEU", "FRA", "ITA", "ESP", "POL", "NLD"],
                       "fh": "germany;france;italy;spain;poland;netherlands",
                       "eurostat_geo": "EU27_2020"},
}

# determinant -> list of provider fetch specs (provider, series id, sign)
SERIES_SPEC = {
    "1. Debt & Financial Cycle": [
        ("wb", "FS.AST.PRVT.GD.ZS", -1),
        ("wb", "FS.AST.DOMS.GD.ZS", -1),
        ("wb", "GC.DOD.TOTL.GD.ZS", -1),
        ("imfweo", "GGXWDG_NGDP", -1),
        ("fred", "T10Y2Y", 1),
        ("fred", "VIXCLS", -1),
    ],
    "2. Reserve Currency Status": [
        ("dbnomics", "reserve", 1),
    ],
    "3. Internal Order & Disorder": [("gdelt", "protest", -1)],
    "4. Wealth, Income & Values Gaps": [
        ("wb", "SI.DST.10TH.10", -1),
        ("wb", "SI.POV.GINI", -1),
        ("eurostat", "ilc_di12", -1),
    ],
    "5. External Order & Disorder": [("gdelt", "external", -1)],
    "6. Innovation & Technology": [
        ("wb", "GB.XPD.RSDV.GD.ZS", 1),
        ("wb", "IP.PAT.RESD", 1),
    ],
    "7. Acts of Nature": [
        ("wb", "EN.GHG.CO2.PC.CE.AR5", -1),
        ("wb", "EN.ATM.PM25.MC.M3", -1),
    ],
    "8. Education": [("wb", "SE.SEC.ENRR", 1), ("wb", "SE.TER.ENRR", 1)],
    "9. Competitiveness & Cost": [
        ("wb", "NV.IND.MANF.ZS", 1),
        ("wb", "NY.GDP.PCAP.PP.KD", 1),
        ("wb", "BN.CAB.XOKA.GD.ZS", 1),
    ],
    "10. Economic Output": [
        ("wb", "NY.GDP.MKTP.PP.KD", 1),
        ("wb", "NY.GDP.MKTP.KD", 1),
        ("wb", "NY.GDP.MKTP.KD.ZG", 1),
        ("fred", "GDP", 1),
    ],
    "11. Share of World Trade": [
        ("wbshare", "trade_share", 1),
        ("fred", "B020RE1A156NBEA", 1),
    ],
    "12. Military Strength": [("wb", "MS.MIL.XPND.GD.ZS", 1)],
    "13. Geology & Geography": [
        ("wb", "AG.LND.ARBL.ZS", 1),
        ("wb", "NY.GDP.TOTL.RT.ZS", 1),
        ("wb", "ER.H2O.INTR.PC", 1),
    ],
    "14. Resource Allocation": [("wb", "NE.GDI.TOTL.ZS", 1)],
    "15. Infrastructure & Investment": [("wb", "NE.GDI.FTOT.ZS", 1)],
    "16. Character & Civility": [("gdelt", "general", 1)],
    "17. Governance & Rule of Law": [
        ("wb", "GOV_WGI_RL_EST", 1),
        ("wb", "GOV_WGI_CC_EST", 1),
    ],
    "18. Leadership": [
        ("wb", "GOV_WGI_PV_EST", 1),
        ("wb", "GOV_WGI_VA_EST", 1),
        ("wb", "GOV_WGI_RQ_EST", 1),
        ("fh", "pr", 1),
    ],
}
MANUAL_DETERMINANTS = {}

# Structural / institutional and level-comparable ratios whose *single-country*
# historical dispersion (pstdev) distorts mature powers: their metrics peaked
# decades ago (EU WGI/arable/reserve-share) or a post-2008 deleveraging reads as
# an extreme "boom". These (provider, series) keys are scored against a *pooled*
# cross-country + historical baseline (United States + China + European Union
# observations, all years) so they rank accurately relative to each peer AND over
# time, instead of relative only to their own past. Cyclical flows (GDP, growth,
# patents, VIX, term spread, trade/investment shares, education) and GDELT stay
# on single-country history.
POOLED_KEYS = {
    ("wb", "GOV_WGI_RL_EST"), ("wb", "GOV_WGI_CC_EST"),
    ("wb", "GOV_WGI_PV_EST"), ("wb", "GOV_WGI_VA_EST"), ("wb", "GOV_WGI_RQ_EST"),
    ("dbnomics", "reserve"),
    ("wb", "GB.XPD.RSDV.GD.ZS"),
    ("wb", "MS.MIL.XPND.GD.ZS"),
    ("wb", "SI.DST.10TH.10"), ("wb", "SI.POV.GINI"), ("eurostat", "ilc_di12"),
    ("wb", "AG.LND.ARBL.ZS"), ("wb", "NY.GDP.TOTL.RT.ZS"), ("wb", "ER.H2O.INTR.PC"),
    ("wb", "EN.GHG.CO2.PC.CE.AR5"), ("wb", "EN.ATM.PM25.MC.M3"),
    ("wb", "FS.AST.PRVT.GD.ZS"), ("wb", "FS.AST.DOMS.GD.ZS"),
    ("wb", "GC.DOD.TOTL.GD.ZS"),
    ("wb", "NV.IND.MANF.ZS"), ("wb", "NY.GDP.PCAP.PP.KD"), ("wb", "BN.CAB.XOKA.GD.ZS"),
    ("wb", "NY.GDP.MKTP.PP.KD"), ("wb", "NY.GDP.MKTP.KD"), ("wb", "NY.GDP.MKTP.KD.ZG"),
    ("wb", "SE.SEC.ENRR"), ("wb", "SE.TER.ENRR"),
    ("wbshare", "trade_share"),
}

# GDELT raw series kind -> dispersion floor rule. Event counts get a floor of
# max(pstdev, 0.25*|mean|) (min 0.15); average tone gets a flat 1.0 floor. This
# stops an 8-30 day window's tiny sample pstdev from inflating Z / momentum.
GD_SERIES_KIND = {"protest": "event", "external": "event", "general": "tone"}

# Share-of-world-trade is scored against the *global* distribution of trading
# nations (not just the US/China/EU trio, where the EU aggregate would be the
# ceiling and drag the US below the peer mean). A representative basket of major
# trading economies sets the mean/stdev so genuinely large traders (US, China)
# read positive and the EU bloc reads higher still.
GLOBAL_TRADE_POOL = [
    "USA", "CHN", "JPN", "DEU", "FRA", "ITA", "ESP", "NLD", "POL", "GBR",
    "IND", "KOR", "CAN", "MEX", "RUS", "ARE", "SAU", "BRA", "TUR", "CHE",
    "BEL", "SWE", "IDN", "THA", "VNM",
]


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


def annualize(series):
    """Bucket dated observations into calendar-year means so daily/quarterly
    series are frequency-comparable with annual ones before z-scoring."""
    by_year = {}
    for when, value in series:
        if value is not None and math.isfinite(value):
            by_year.setdefault(when.year, []).append(value)
    return sorted((datetime(y, 6, 30), statistics.mean(v)) for y, v in by_year.items())


def fetch_wb_multi(indicator, iso_list):
    """World Bank series averaged across a member-state list (EU aggregate fix)."""
    url = ("https://api.worldbank.org/v2/country/{isos}/indicator/{ind}"
           "?format=json&date=1980:2026&per_page=2000").format(
               isos=";".join(iso_list), ind=indicator)
    data = json.loads(http_get(url, timeout=30))
    if not isinstance(data, list) or len(data) < 2 or not data[1]:
        return []
    by_year = {}
    for entry in data[1]:
        if entry.get("value") is None:
            continue
        try:
            year = int(entry["date"])
        except (ValueError, TypeError):
            continue
        by_year.setdefault(year, []).append(float(entry["value"]))
    return sorted((datetime(y, 6, 30), statistics.mean(v)) for y, v in by_year.items())


def fetch_wb_multi_gdpw(indicator, iso_list):
    """World Bank series combined across a member-state list weighted by nominal
    GDP (NY.GDP.MKTP.CD) rather than an unweighted mean, so large high-debt states
    (France/Italy) are not masked by small low-debt ones."""
    url = ("https://api.worldbank.org/v2/country/{isos}/indicator/{ind}"
           "?format=json&date=1980:2026&per_page=3000").format(
               isos=";".join(iso_list), ind=indicator)
    data = json.loads(http_get(url, timeout=30))
    url_g = ("https://api.worldbank.org/v2/country/{isos}/indicator/NY.GDP.MKTP.CD"
             "?format=json&date=1980:2026&per_page=3000").format(isos=";".join(iso_list))
    try:
        data_g = json.loads(http_get(url_g, timeout=30))
    except (urllib.error.URLError, TimeoutError):
        data_g = None
    weight = {}
    if isinstance(data_g, list) and len(data_g) >= 2 and data_g[1]:
        for entry in data_g[1]:
            cc = (entry.get("country") or {}).get("id")
            if entry.get("value") is None or not cc:
                continue
            try:
                weight[(cc, int(entry["date"]))] = float(entry["value"])
            except (ValueError, TypeError):
                continue
    if not isinstance(data, list) or len(data) < 2 or not data[1]:
        return []
    num, den = {}, {}
    for entry in data[1]:
        cc = (entry.get("country") or {}).get("id")
        if entry.get("value") is None or not cc:
            continue
        try:
            year = int(entry["date"])
            val = float(entry["value"])
        except (ValueError, TypeError):
            continue
        w = weight.get((cc, year), 1.0)
        if w <= 0:
            w = 1.0
        num[year] = num.get(year, 0.0) + val * w
        den[year] = den.get(year, 0.0) + w
    return sorted((datetime(y, 6, 30), num[y] / den[y])
                  for y in num if den[y])


_WLD_TRADE = None


def _world_trade_totals():
    """(exports_by_year, imports_by_year) for the WLD aggregate, current US$."""
    global _WLD_TRADE
    if _WLD_TRADE is None:
        _WLD_TRADE = (dict(fetch_wb("TX.VAL.MRCH.CD.WT", "WLD")),
                      dict(fetch_wb("TM.VAL.MRCH.CD.WT", "WLD")))
    return _WLD_TRADE


def fetch_wb_trade_share(iso):
    """Merchandise (exports + imports) as a percent of the world total, per year."""
    tx = dict(fetch_wb("TX.VAL.MRCH.CD.WT", iso))
    tm = dict(fetch_wb("TM.VAL.MRCH.CD.WT", iso))
    wtx, wtm = _world_trade_totals()
    out = []
    for when in sorted(tx):
        y = when.year
        wt = wtx.get(when, 0.0) + wtm.get(when, 0.0)
        imp = tm.get(when)
        if wt > 0 and imp is not None:
            out.append((when, (tx[when] + imp) / wt * 100.0))
    return out


def fetch_imf_weo(indicator, cfg):
    """Keyless DBnomics IMF WEO series (e.g. GGXWDG_NGDP general government gross
    debt %GDP). Uses the `WEO:latest` release with the
    `{iso3}.{subject}.pcent_gdp` series code. The EMU aggregate is absent in WEO,
    so for the European Union we average the listed member states. Actuals only
    (period <= current year), since WEO:latest carries multi-year projections."""
    cy = datetime.now(timezone.utc).year
    iso = cfg["wb"]
    codes = cfg.get("wb_members") if (iso == "EMU" and cfg.get("wb_members")) else [iso]
    unit = "pcent_gdp" if indicator.endswith(("_NGDP", "_NGDPD")) else ""
    by_year = {}
    for c in codes:
        code = "{0}.{1}.{2}".format(c, indicator, unit) if unit else "{0}.{1}".format(c, indicator)
        try:
            raw = fetch_dbnomics("IMF", "WEO:latest", code)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            print("  imfweo {0}: {1}".format(code, str(exc)[:60]), flush=True)
            continue
        for when, value in raw:
            if when.year <= cy and value is not None and math.isfinite(value):
                by_year.setdefault(when.year, []).append(value)
    return sorted((datetime(y, 6, 30), statistics.mean(v)) for y, v in by_year.items())

def fetch_fh(indic, co_spec):
    """Freedom House (FIW) via DBnomics — co_spec is ';'-separated country slugs."""
    cos = co_spec.split(";")
    dims = urllib.parse.quote(json.dumps({"co_ter": cos, "indic": [indic]}))
    url = ("https://api.db.nomics.world/v22/series/FH/FIW"
           "?dimensions={0}&observations=1&limit=200").format(dims)
    for attempt in range(3):
        try:
            time.sleep(1.5)
            data = json.loads(http_get(url, timeout=25))
            break
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 2:
                raise
            wait = 10 * (attempt + 1)
            print("  fh 429; backing off {0}s".format(wait), flush=True)
            time.sleep(wait)
    docs = (data.get("series") or {}).get("docs") or []
    by_year = {}
    for rec in docs:
        for period, value in zip(rec.get("period") or [], rec.get("value") or []):
            if value in (None, "."):
                continue
            try:
                by_year.setdefault(int(period), []).append(float(value))
            except (TypeError, ValueError):
                continue
    return sorted((datetime(y, 6, 30), statistics.mean(v)) for y, v in by_year.items())

def fetch_eurostat(dataset, geo):
    """Eurostat dissemination JSON (keyless) — e.g. ilc_di12 Gini for EU27_2020."""
    base = ("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
            "/{0}?format=JSON&lang=EN".format(dataset))
    d = None
    for params in ("&geo={0}&age=TOTAL".format(geo), "&geo={0}".format(geo), ""):
        try:
            d = json.loads(http_get(base + params, timeout=30))
            break
        except urllib.error.HTTPError:
            continue  # dataset may lack the age dim — widen the query
    if d is None:
        return []
    dims = d.get("id") or []
    sizes = d.get("size") or []
    dimvals = {dim: list(d["dimension"][dim]["category"]["index"].keys()) for dim in dims}
    gi = dims.index("geo")
    ti = dims.index("time")
    ai = dims.index("age") if "age" in dims else None
    out = []
    for key, value in (d.get("value") or {}).items():
        k = int(key)
        idx = []
        for s in reversed(sizes):
            idx.append(k % s)
            k //= s
        idx.reverse()
        if dimvals["geo"][idx[gi]] != geo:
            continue
        if ai is not None and dimvals["age"][idx[ai]] != "TOTAL":
            continue
        try:
            out.append((datetime(int(dimvals["time"][idx[ti]]), 6, 30), float(value)))
        except (TypeError, ValueError):
            continue
    return sorted(out)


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


_MEMO = {}


def resolve_series(provider, sid, cfg, memo=None):
    """Fetch + process a provider series exactly as the scorer consumes it, with
    the EU member-state average fallback applied. Memoized so the cross-country
    pool pass and the per-country scoring pass share a single download.
    Returns (series, used_members)."""
    if memo is None:
        memo = _MEMO
    key = (provider, sid, cfg.get("wb"), tuple(cfg.get("wb_members") or ()),
           cfg.get("eurostat_geo"), cfg.get("fh"), (cfg.get("db") or {}).get(sid))
    if key in memo:
        return memo[key]
    used_members = False
    series = []
    if provider == "wb":
        series = fetch_wb(sid, cfg["wb"])
        if not series and cfg.get("wb_members"):
            series = fetch_wb_multi_gdpw(sid, cfg["wb_members"])
            used_members = bool(series)
        time.sleep(0.3)
    elif provider == "wbshare":
        series = fetch_wb_trade_share(cfg["wb"])
        time.sleep(0.3)
    elif provider == "imfweo":
        series = fetch_imf_weo(sid, cfg)
        used_members = bool(cfg.get("wb_members")) and cfg.get("wb") == "EMU"
        time.sleep(0.4)
    elif provider == "dbnomics":
        code = (cfg.get("db") or {}).get(sid)
        if code:
            series = annualize(fetch_dbnomics("IMF", "COFER", code))
            time.sleep(0.4)
    elif provider == "fh":
        if cfg.get("fh"):
            series = fetch_fh(sid, cfg["fh"])
            time.sleep(0.4)
    elif provider == "eurostat":
        if cfg.get("eurostat_geo"):
            series = fetch_eurostat(sid, cfg["eurostat_geo"])
            time.sleep(0.3)
    memo[key] = (series, used_members)
    return memo[key]


GD_FIPS = {
    "United States": {"US"},
    "China": {"CH"},
    # FIPS 10-4 codes for the EU member states (GDELT has no EU aggregate code).
    # EN=Estonia, EZ=Czechia, GM=Germany, ... HR=Croatia (ER was Eritrea — wrong).
    "European Union": {"AU", "BE", "BU", "CY", "DA", "EN", "HR", "EZ", "FI", "FR",
                       "GM", "GR", "HU", "EI", "IT", "LG", "LH", "LU", "MT", "NL",
                       "PL", "PO", "RO", "SI", "LO", "SP", "SW"},
}
# GDELT 2.0 export column indexes (0-based, 61 columns).
GD_COL_EVENT_ROOT = 28   # EventRootCode, e.g. "14" protest, "13"/"15"/"16" conflict
GD_COL_AVG_TONE = 34     # AvgTone
GD_COL_GEO = 53          # ActionGeo_CountryCode (FIPS 10-4)
RAW_FIELD_TO_DET = {
    "protest": "3. Internal Order & Disorder",
    "conflict": "5. External Order & Disorder",
    "tone": "16. Character & Civility",
}


def gdelt_slice_url(stamp):
    return "https://data.gdeltproject.org/gdeltv2/{0}.export.CSV.zip".format(stamp)


def aggregate_gdelt_slice(payload, acc):
    zf = zipfile.ZipFile(io.BytesIO(payload))
    with zf.open(zf.namelist()[0]) as fh:
        for raw in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
            cols = raw.rstrip("\n").split("\t")
            if len(cols) <= GD_COL_GEO:
                continue
            geo = cols[GD_COL_GEO]
            if not geo:
                continue
            for name, codes in GD_FIPS.items():
                if geo not in codes:
                    continue
                root = cols[GD_COL_EVENT_ROOT]
                if root == "14":
                    acc[name]["protest"] += 1
                elif root in ("13", "15", "16"):
                    acc[name]["conflict"] += 1
                try:
                    acc[name]["tones"].append(float(cols[GD_COL_AVG_TONE]))
                except ValueError:
                    pass


def fetch_gdelt_snapshot(window_hours=24, backfill_days=10, backfill_per_day=6):
    """Aggregate recent GDELT 2.0 15-min export slices (no DOC API rate limits).

    A single 15-min slice often has zero matching events, so we pull the last
    `window_hours` of 15-min slices for the current day and, for history,
    `backfill_per_day` slices sampled across each of the previous `backfill_days`
    days. Counts are normalized per-slice so windows of different sizes compare.
    Returns {"date", "values": {country: {protest, conflict, tone}},
            "history": {country: {field: {YYYY-MM-DD: value}}}}.
    """
    now = datetime.now(timezone.utc)
    floor = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
    stamps = [(floor - timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M%S")
              for i in range(window_hours * 4)]
    if backfill_days:
        hours = ["{0:02d}".format((24 * i) // max(1, backfill_per_day))
                 for i in range(backfill_per_day)]
        for d in range(1, backfill_days + 1):
            day = (now - timedelta(days=d)).strftime("%Y%m%d")
            stamps.extend("{0}{1}0000".format(day, h) for h in hours)
    stamp_list = sorted(set(stamps))

    def fetch_one(stamp):
        try:
            return stamp, http_get_bytes(gdelt_slice_url(stamp), timeout=90)
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 403):
                print("  gdelt slice {0} error: {1}".format(stamp, str(exc)[:60]), flush=True)
            return stamp, None
        except (urllib.error.URLError, TimeoutError) as exc:
            print("  gdelt slice {0} skipped: {1}".format(stamp, str(exc)[:60]), flush=True)
            return stamp, None

    by_day = {}
    done = ok = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for stamp, payload in pool.map(fetch_one, stamp_list):
            done += 1
            if payload is not None:
                date = "{0}-{1}-{2}".format(stamp[:4], stamp[4:6], stamp[6:8])
                day = by_day.setdefault(date, {"slices": 0, "countries": {}})
                countries = day["countries"] or {name: {"protest": 0, "conflict": 0,
                                                        "tones": []} for name in GD_FIPS}
                try:
                    aggregate_gdelt_slice(payload, countries)
                except zipfile.BadZipFile:
                    pass
                else:
                    day["countries"] = countries
                    day["slices"] += 1
                    ok += 1
            if done % 24 == 0:
                print("  gdelt slices fetched: {0}/{1}".format(done, len(stamp_list)),
                      flush=True)
    print("  gdelt slices ok: {0}/{1}".format(ok, len(stamp_list)), flush=True)
    if not by_day:
        raise RuntimeError("no gdelt export slices could be fetched")
    out = {"date": max(by_day), "values": {}, "history": {}}
    for date, acc in sorted(by_day.items()):
        nslices = acc["slices"]
        for name in GD_FIPS:
            vals = {
                "protest": acc["countries"][name]["protest"] / nslices,
                "conflict": acc["countries"][name]["conflict"] / nslices,
                "tone": (statistics.mean(acc["countries"][name]["tones"])
                         if acc["countries"][name]["tones"] else None),
            }
            if date == out["date"]:
                out["values"][name] = vals
            elif date < out["date"]:
                hist = out["history"].setdefault(name, {})
                for field, value in vals.items():
                    if value is not None:
                        hist.setdefault(field, {})[date] = value
    return out


def merge_gdelt_history(state, history):
    for name, fields in (history or {}).items():
        for field, by_date in fields.items():
            det = RAW_FIELD_TO_DET[field]
            hist = state.setdefault(name, {}).setdefault(det, [])
            existing = {d: v for d, v in hist}
            existing.update(by_date)
            hist[:] = sorted(([d, v] for d, v in existing.items()), key=lambda e: e[0])
            if len(hist) > 150:
                del hist[:-150]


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


def zscore(series, sign, baseline=None, smooth=False):
    """Return (z_level, z_delta_12m) for a dated value series, or None.

    `baseline` is an optional pooled (mean, stdev) computed from the cross-country
    + historical pool for this series; when given the country's level is scored
    against the peer distribution rather than only its own history. Without it we
    fall back to single-country historical stats (cyclical flow indicators).

    `smooth` dampens single-year reporting jumps in the momentum term: for annual
    series the 12m delta compares a trailing 3-year mean against the prior 3-year
    mean (and caps the per-series contribution), so a one-off statistical revision
    (e.g. a post-COVID World Bank enrollment correction) cannot fabricate a large
    delta. The level still uses the latest observation."""
    pts = [(d, v) for d, v in series if v is not None and math.isfinite(v)]
    if len(pts) < 8:
        return None
    nums = [v for _, v in pts]
    if baseline is not None:
        mean, stdev = baseline
    else:
        mean = statistics.mean(nums)
        stdev = statistics.pstdev(nums)
    if stdev == 0:
        return None
    latest_date, latest_val = pts[-1]

    def z_at(value):
        return (value - mean) / stdev

    z_now = z_at(latest_val)
    if smooth and len(nums) >= 6:
        recent = statistics.mean(nums[-3:])
        prior = statistics.mean(nums[-6:-3])
        delta = clamp(z_at(recent) - z_at(prior), -0.9, 0.9)
        return sign * clamp(z_now), sign * delta
    ref_date = latest_date - timedelta(days=365)
    older = [v for d, v in pts if d <= ref_date]
    z_ref = z_at(older[-1]) if older else z_at(nums[-2])
    return sign * clamp(z_now), sign * clamp(z_now - z_ref)


def zscore_gdelt(series, sign, kind, reliability_target=60):
    """Short-window Z for GDELT raw daily counts/tone.

    A tiny sample pstdev over ~8-30 days inflates Z and momentum, so the
    dispersion is floored before scoring: event counts use max(pstdev,
    0.25*|mean|) (min 0.15) and average tone uses max(pstdev, 1.0). The score is
    additionally shrunk toward 0 by a reliability weight (n/reliability_target,
    capped at 1) until 60+ days of history exist, so daily GDELT noise cannot
    manufacture ±0.4-0.6 momentum spikes."""
    pts = [(d, v) for d, v in series if v is not None and math.isfinite(v)]
    n = len(pts)
    if n < 8:
        return None
    nums = [v for _, v in pts]
    mean = statistics.mean(nums)
    if kind == "tone":
        floor = 1.0
    else:
        floor = 0.25 * abs(mean) if mean else 0.15
    stdev = max(statistics.pstdev(nums), floor)
    latest_date, latest_val = pts[-1]

    def z_at(value):
        return (value - mean) / stdev

    z_now = z_at(latest_val)
    # Momentum compares trailing-3-day means vs the prior 3-day means, not the two
    # most recent days: raw daily counts swing wildly and would fake ±0.5 spikes.
    if n >= 6:
        recent = statistics.mean(nums[-3:])
        prior = statistics.mean(nums[-6:-3])
        z_ref = z_at(prior)
        delta_z = z_at(recent) - z_ref
    else:
        ref_date = latest_date - timedelta(days=365)
        older = [v for d, v in pts if d <= ref_date]
        z_ref = z_at(older[-1]) if older else z_at(nums[-2])
        delta_z = z_now - z_ref
    weight = min(1.0, n / float(reliability_target))
    delta = delta_z * weight
    if n < reliability_target:
        # Sub-60-day raw history cannot support a 12-month momentum reading, so
        # bound it (daily GDELT noise must not fabricate ±0.4-0.6 spikes).
        delta = clamp(delta, -0.24, 0.24)
    return sign * clamp(z_now * weight), sign * clamp(delta)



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


def collect_country(name, cfg, prev_data, notes_out, snap=None, state=None,
                    pooled=None, memo=None):
    global _GDELT_DOC_BLOCKED
    pooled = pooled or {}
    fred_cache = {}
    levels, deltas, source_ids, statuses = [], [], [], []

    def log(msg):
        print("  [{0}] {1}".format(name, msg), flush=True)

    for det in DETERMINANTS:
        specs = [s for s in SERIES_SPEC.get(det, []) if s[0] not in DISABLED_PROVIDERS]
        det_z, det_d, det_ids = [], [], []
        for provider, sid, sign in specs:
            used_members = False
            try:
                if provider == "wb":
                    series, used_members = resolve_series("wb", sid, cfg, memo)
                    smooth = sid in ("SE.SEC.ENRR", "SE.TER.ENRR")
                    z = zscore(series, sign, pooled.get((provider, sid)), smooth=smooth)
                elif provider == "wbshare":
                    series, _ = resolve_series("wbshare", sid, cfg, memo)
                    z = zscore(series, sign, pooled.get((provider, sid)))
                elif provider == "imfweo":
                    series, _ = resolve_series("imfweo", sid, cfg, memo)
                    z = zscore(series, sign, pooled.get((provider, sid)))
                elif provider == "fred":
                    if not cfg["fred"]:
                        continue
                    if not FRED_API_KEY:
                        det_ids.append("fred:{0}:nokey".format(sid))
                        continue
                    if sid not in fred_cache:
                        fred_cache[sid] = fetch_fred(sid)
                        time.sleep(0.5)
                    z = zscore(annualize(fred_cache[sid]), sign)
                elif provider == "dbnomics":
                    code = (cfg.get("db") or {}).get(sid)
                    if not code:
                        continue
                    series, _ = resolve_series("dbnomics", sid, cfg, memo)
                    z = zscore(series, sign, pooled.get((provider, sid)))
                elif provider == "fh":
                    if not cfg.get("fh"):
                        continue
                    series, _ = resolve_series("fh", sid, cfg, memo)
                    z = zscore(series, sign, pooled.get((provider, sid)))
                elif provider == "eurostat":
                    if not cfg.get("eurostat_geo"):
                        continue
                    series, _ = resolve_series("eurostat", sid, cfg, memo)
                    z = zscore(series, sign, pooled.get((provider, sid)))
                elif provider == "gdelt":
                    # Raw export window first: keyless, no DOC API rate limits.
                    z = None
                    field = {"protest": "protest", "external": "conflict",
                             "general": "tone"}[sid]
                    if snap is not None and state is not None:
                        val = ((snap.get("values") or {}).get(name) or {}).get(field)
                        if val is not None:
                            hist = state.setdefault(name, {}).setdefault(det, [])
                            if hist and hist[-1][0] == snap["date"]:
                                hist[-1] = [snap["date"], val]
                            else:
                                hist.append([snap["date"], val])
                            if len(hist) > 150:
                                del hist[:-150]
                            series = [(datetime.strptime(d, "%Y-%m-%d"), float(v))
                                      for d, v in hist]
                            z = zscore_gdelt(series, sign, GD_SERIES_KIND[sid])
                            if z is None:
                                det_ids.append("gdelt-raw:{0}:accum({1}pts)".format(
                                    sid, len(series)))
                                log("gdelt raw {0}: accumulating history ({1} pts)".format(
                                    sid, len(series)))
                            else:
                                det_ids.append("gdelt-raw:{0}".format(sid))
                                det_z.append(z[0])
                                det_d.append(z[1])
                                log("gdelt raw {0} ({1} pts) -> z={2:+.2f} d={3:+.2f}".format(
                                    sid, len(series), z[0], z[1]))
                            continue
                    # History too thin: fall back to the DOC timeline API.
                    if not _GDELT_DOC_BLOCKED:
                        try:
                            raw = fetch_gdelt_tone(GDELT_QUERY[sid], cfg)
                            time.sleep(5.5)
                            recent, prior = split_recent_prior(raw)
                            z = zscore_anchor_tone(recent, prior, sign)
                        except urllib.error.HTTPError as exc:
                            if exc.code != 429:
                                raise
                            _GDELT_DOC_BLOCKED = True
                        if z is not None:
                            det_ids.append("gdelt-doc:{0}".format(sid))
                            det_z.append(z[0])
                            det_d.append(z[1])
                            log("gdelt doc {0} -> z={1:+.2f} d={2:+.2f}".format(
                                sid, z[0], z[1]))
                            continue
                    det_ids.append("gdelt:{0}:nodata".format(sid))
                    log("gdelt {0}: no usable observations".format(sid))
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
            tag = "{0}:{1}".format(provider, sid)
            if provider == "wb" and used_members:
                tag += ":members-avg"
            if (provider, sid) in POOLED_KEYS and pooled.get((provider, sid)):
                tag += ":pooled"
            det_ids.append(tag)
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
    parser.add_argument("--disable", default="",
                        help="comma list of providers to skip: "
                             "wb,fred,dbnomics,gdelt,fh,eurostat")
    parser.add_argument("--gdelt-hours", type=int, default=24,
                        help="hours of 15-min GDELT slices to aggregate for the current day")
    parser.add_argument("--gdelt-backfill", type=int, default=30,
                        help="prior days to sample when raw history is short")
    parser.add_argument("--gdelt-min-history", type=int, default=20,
                        help="raw points below which a backfill runs")
    args = parser.parse_args()
    DISABLED_PROVIDERS.update(p.strip() for p in args.disable.split(",") if p.strip())

    prev = prev_snapshot(args.out)
    baselines, det_acc, any_ok = {}, {}, False
    state = load_state(STATE_PATH)
    snap = None
    if "gdelt" not in DISABLED_PROVIDERS:
        need_hist = any(len(((state.get(name) or {}).get(det) or [])) < args.gdelt_min_history
                        for name in COUNTRIES for det in RAW_FIELD_TO_DET.values())
        try:
            snap = fetch_gdelt_snapshot(window_hours=args.gdelt_hours,
                                        backfill_days=args.gdelt_backfill if need_hist else 0)
            merge_gdelt_history(state, snap.get("history"))
            us = snap["values"].get("United States", {})
            print("gdelt raw {0}: US protest={1:.2f}/slice conflict={2:.2f}/slice tone={3}".format(
                snap["date"], us.get("protest") or 0.0, us.get("conflict") or 0.0,
                round(us.get("tone") or 0.0, 2)))
        except Exception as exc:
            print("gdelt raw bucket fetch failed: {0}".format(str(exc)[:80]))

    # Pooled cross-country + historical baseline for structural / level-comparable
    # indicators: fetch each peer's processed series once (memoized), pool the
    # observations across all three countries, then score every country against that
    # shared distribution so it ranks relative to its peers AND over time — rather
    # than only against its own past, which rewards decline (post-2008 deleveraging,
    # emissions cuts off a high peak) and punishes mature powers whose metrics peaked
    # decades ago.
    memo, poolvals = {}, {}
    for name, cfg in COUNTRIES.items():
        for det in DETERMINANTS:
            for provider, sid, _sign in SERIES_SPEC.get(det, []):
                if (provider, sid) not in POOLED_KEYS or provider in DISABLED_PROVIDERS:
                    continue
                try:
                    series, _ = resolve_series(provider, sid, cfg, memo)
                except Exception as exc:
                    print("  pool fetch {0} {1}/{2}: {3}".format(
                        provider, name, sid, str(exc)[:60]), flush=True)
                    continue
                vals = [v for _, v in series if v is not None and math.isfinite(v)]
                if vals:
                    poolvals.setdefault((provider, sid), []).extend(vals)
    pooled = {}
    for key, vals in poolvals.items():
        if len(vals) >= 8:
            mean = statistics.mean(vals)
            sd = statistics.pstdev(vals)
            if sd:
                pooled[key] = (mean, sd)
    # Share of world trade: replace the 3-country peer pool (where the EU bloc
    # aggregate is the ceiling and the US falls below the peer mean) with a
    # global-trading-nation baseline so large-but-open economies still rank high.
    if "wbshare" not in DISABLED_PROVIDERS:
        try:
            gvals = []
            for iso in GLOBAL_TRADE_POOL:
                for _when, val in fetch_wb_trade_share(iso):
                    if val is not None and math.isfinite(val):
                        gvals.append(val)
            if len(gvals) >= 8:
                pooled[("wbshare", "trade_share")] = (statistics.mean(gvals),
                                                      statistics.pstdev(gvals))
                print("trade-share baseline pooled over {0} trading nations".format(
                    len(GLOBAL_TRADE_POOL)), flush=True)
        except Exception as exc:
            print("  trade-share global baseline failed: {0}".format(str(exc)[:70]),
                  flush=True)
    print("pooled baselines built for {0}/{1} structural series".format(
        len(pooled), len(POOLED_KEYS)))

    for name, cfg in COUNTRIES.items():
        notes = []
        levels, deltas, ids, statuses = collect_country(
            name, cfg, prev, notes, snap, state, pooled, memo)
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
        "source": ("auto-regenerated by update_cycle_data.py "
                   "(World Bank / FRED / DBnomics / Eurostat / GDELT)"),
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
