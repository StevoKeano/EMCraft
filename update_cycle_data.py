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
Network, disk, and orchestration stay in this module; the pure parsing,
transformation, and scoring helpers live in cycle_data_helpers.py.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from cycle_data_helpers import (
    GD_FIPS,
    GD_MAX_HISTORY,
    GD_SERIES_KIND,
    RAW_FIELD_TO_DET,
    aggregate_gdelt_slice,
    annualize,
    clamp,
    gdelt_slice_url,
    merge_gdelt_history,
    parse_db_period,
    parse_dbnomics_series,
    parse_eurostat_payload,
    parse_freedomhouse_series,
    parse_fred_observations,
    parse_gdelt_tone_text,
    parse_wb_gdp_weights,
    parse_wb_indicator,
    parse_wb_multi_average,
    parse_wb_weighted_average,
    split_recent_prior,
    summarize_gdelt_days,
    zscore,
    zscore_anchor_tone,
    zscore_gdelt,
)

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


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------

def http_get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def http_get_bytes(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ---------------------------------------------------------------------------
# Provider fetchers — URL construction + transport; parsing is delegated to
# cycle_data_helpers so every payload->series mapping stays unit-testable.
# ---------------------------------------------------------------------------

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
    return parse_wb_indicator(data)


def fetch_fred(series_id):
    url = ("https://api.stlouisfed.org/fred/series/observations"
           "?series_id={s}&api_key={k}&file_type=json&observation_start=1990-01-01"
           ).format(s=series_id, k=FRED_API_KEY)
    return parse_fred_observations(json.loads(http_get(url)))


def fetch_wb_multi(indicator, iso_list):
    """World Bank series averaged across a member-state list (EU aggregate fix)."""
    url = ("https://api.worldbank.org/v2/country/{isos}/indicator/{ind}"
           "?format=json&date=1980:2026&per_page=2000").format(
               isos=";".join(iso_list), ind=indicator)
    return parse_wb_multi_average(json.loads(http_get(url, timeout=30)))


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
    return parse_wb_weighted_average(data, parse_wb_gdp_weights(data_g))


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
    return parse_freedomhouse_series(data)


def fetch_eurostat(dataset, geo):
    """Eurostat dissemination JSON (keyless) — e.g. ilc_di12 Gini for EU27_2020."""
    base = ("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
            "/{0}?format=JSON&lang=EN".format(dataset))
    for params in ("&geo={0}&age=TOTAL".format(geo), "&geo={0}".format(geo), ""):
        try:
            payload = json.loads(http_get(base + params, timeout=30))
            return parse_eurostat_payload(payload, geo)
        except urllib.error.HTTPError:
            continue  # dataset may lack the age dim — widen the query
    return []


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
    return parse_gdelt_tone_text(text)


def fetch_dbnomics(provider, dataset, code):
    url = ("https://api.db.nomics.world/v22/series/{p}/{d}/{c}?observations=1"
           ).format(p=provider, d=dataset, c=code)
    return parse_dbnomics_series(json.loads(http_get(url, timeout=25)))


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


# ---------------------------------------------------------------------------
# GDELT raw export snapshot: 15-min slice fan-out + per-day summarization
# ---------------------------------------------------------------------------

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
    return summarize_gdelt_days(by_day)


# ---------------------------------------------------------------------------
# State file + previous snapshot carry-forward
# ---------------------------------------------------------------------------

def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    write_json_atomic(path, state, indent=1)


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


def write_json_atomic(path, obj, indent=2):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=indent)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# Per-country determinant scoring
# ---------------------------------------------------------------------------

class ProviderScore(NamedTuple):
    """Outcome of scoring one (provider, series) spec for one determinant.

    z            — (level, delta) tuple, or None when the series had no usable
                   observations (or, with `tag`, a precomputed source id that
                   carries a special status like FRED's missing key).
    used_members — True when the EU member-average fallback produced the series.
    tag          — precomputed source id to record instead of the default tag."""
    z: object
    used_members: bool = False
    tag: str = None


def _active_specs(det):
    """Series specs for one determinant, minus globally disabled providers."""
    return [s for s in SERIES_SPEC.get(det, []) if s[0] not in DISABLED_PROVIDERS]


def _record_failed(provider, sid, name, det, notes_out, det_ids, log, exc):
    det_ids.append("{0}:{1}:FAILED".format(provider, sid))
    notes_out.append((name, det, "{0} {1}: {2}".format(provider, sid, exc)))
    log("{0} {1} FAILED: {2}".format(provider, sid, str(exc)[:90]))


def _score_provider_series(provider, sid, sign, cfg, pooled, memo, fred_cache):
    """Fetch + Z-score one non-GDELT provider series for one determinant.

    Returns a ProviderScore, or None when the provider does not apply to this
    country (nothing is recorded in that case)."""
    baseline = pooled.get((provider, sid))
    if provider == "wb":
        series, used_members = resolve_series("wb", sid, cfg, memo)
        smooth = sid in ("SE.SEC.ENRR", "SE.TER.ENRR")
        return ProviderScore(zscore(series, sign, baseline, smooth=smooth), used_members)
    if provider == "wbshare":
        series, _ = resolve_series("wbshare", sid, cfg, memo)
        return ProviderScore(zscore(series, sign, baseline))
    if provider == "imfweo":
        series, _ = resolve_series("imfweo", sid, cfg, memo)
        return ProviderScore(zscore(series, sign, baseline))
    if provider == "fred":
        if not cfg["fred"]:
            return None
        if not FRED_API_KEY:
            return ProviderScore(None, tag="fred:{0}:nokey".format(sid))
        if sid not in fred_cache:
            fred_cache[sid] = fetch_fred(sid)
            time.sleep(0.5)
        return ProviderScore(zscore(annualize(fred_cache[sid]), sign))
    if provider == "dbnomics":
        if not (cfg.get("db") or {}).get(sid):
            return None
        series, _ = resolve_series("dbnomics", sid, cfg, memo)
        return ProviderScore(zscore(series, sign, baseline))
    if provider == "fh":
        if not cfg.get("fh"):
            return None
        series, _ = resolve_series("fh", sid, cfg, memo)
        return ProviderScore(zscore(series, sign, baseline))
    if provider == "eurostat":
        if not cfg.get("eurostat_geo"):
            return None
        series, _ = resolve_series("eurostat", sid, cfg, memo)
        return ProviderScore(zscore(series, sign, baseline))
    return None


def _score_gdelt(det, sid, sign, name, cfg, snap, state, det_ids, det_z, det_d, log):
    """GDELT scoring for one determinant: raw export window first (keyless, no
    DOC API rate limits), DOC timeline API only when history is too thin."""
    global _GDELT_DOC_BLOCKED
    field = {"protest": "protest", "external": "conflict", "general": "tone"}[sid]
    if snap is not None and state is not None:
        val = ((snap.get("values") or {}).get(name) or {}).get(field)
        if val is not None:
            hist = state.setdefault(name, {}).setdefault(det, [])
            if hist and hist[-1][0] == snap["date"]:
                hist[-1] = [snap["date"], val]
            else:
                hist.append([snap["date"], val])
            if len(hist) > GD_MAX_HISTORY:
                del hist[:-GD_MAX_HISTORY]
            series = [(datetime.strptime(d, "%Y-%m-%d"), float(v))
                      for d, v in hist]
            z = zscore_gdelt(series, sign, GD_SERIES_KIND[sid])
            if z is None:
                det_ids.append("gdelt-raw:{0}:accum({1}pts)".format(sid, len(series)))
                log("gdelt raw {0}: accumulating history ({1} pts)".format(
                    sid, len(series)))
            else:
                det_ids.append("gdelt-raw:{0}".format(sid))
                det_z.append(z[0])
                det_d.append(z[1])
                log("gdelt raw {0} ({1} pts) -> z={2:+.2f} d={3:+.2f}".format(
                    sid, len(series), z[0], z[1]))
            return
    # History too thin: fall back to the DOC timeline API.
    z = None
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
        log("gdelt doc {0} -> z={1:+.2f} d={2:+.2f}".format(sid, z[0], z[1]))
        return
    det_ids.append("gdelt:{0}:nodata".format(sid))
    log("gdelt {0}: no usable observations".format(sid))


def collect_country(name, cfg, prev_data, notes_out, snap=None, state=None,
                    pooled=None, memo=None):
    pooled = pooled or {}
    fred_cache = {}
    levels, deltas, source_ids, statuses = [], [], [], []

    def log(msg):
        print("  [{0}] {1}".format(name, msg), flush=True)

    for det in DETERMINANTS:
        det_z, det_d, det_ids = [], [], []
        for provider, sid, sign in _active_specs(det):
            if provider == "gdelt":
                try:
                    _score_gdelt(det, sid, sign, name, cfg, snap, state,
                                 det_ids, det_z, det_d, log)
                except Exception as exc:
                    _record_failed(provider, sid, name, det, notes_out, det_ids,
                                   log, exc)
                continue
            try:
                res = _score_provider_series(provider, sid, sign, cfg, pooled,
                                             memo, fred_cache)
            except Exception as exc:
                _record_failed(provider, sid, name, det, notes_out, det_ids,
                               log, exc)
                continue
            if res is None:
                continue  # provider not applicable for this country
            if res.z is None:
                det_ids.append(res.tag or "{0}:{1}:nodata".format(provider, sid))
                if res.tag is None:
                    log("{0} {1}: no usable observations".format(provider, sid))
                continue
            tag = res.tag or "{0}:{1}".format(provider, sid)
            if provider == "wb" and res.used_members:
                tag += ":members-avg"
            if (provider, sid) in POOLED_KEYS and pooled.get((provider, sid)):
                tag += ":pooled"
            det_ids.append(tag)
            det_z.append(res.z[0])
            det_d.append(res.z[1])
            log("{0} {1} -> z={2:+.2f} d={3:+.2f}".format(provider, sid,
                                                          res.z[0], res.z[1]))

        if det_z:
            levels.append(statistics.mean(det_z))
            deltas.append(statistics.mean(det_d))
            statuses.append("ok")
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


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def parse_args(argv=None):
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
    return parser.parse_args(argv)


def fetch_gdelt_window(state, args):
    """Fetch the raw GDELT window; backfill when history is short; merge it into
    the persistent state. Returns the snapshot, or None on failure."""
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
        return snap
    except Exception as exc:
        print("gdelt raw bucket fetch failed: {0}".format(str(exc)[:80]))
        return None


def build_pooled_baseline(memo):
    """Pooled cross-country + historical baseline for structural / level-comparable
    indicators: fetch each peer's processed series once (memoized), pool the
    observations across all three countries, then score every country against that
    shared distribution so it ranks relative to its peers AND over time — rather
    than only against its own past, which rewards decline (post-2008 deleveraging,
    emissions cuts off a high peak) and punishes mature powers whose metrics peaked
    decades ago. Cyclical flow indicators (not in POOLED_KEYS) keep their
    single-country history inside zscore()."""
    poolvals = {}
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
    return pooled


def rollup_sources(det_acc):
    """Per-determinant coverage metadata for the cycle-engine popup."""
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
    return sources


def build_payload(baselines, sources, out_path):
    """cycle-data.json document; keeps the previously selected country."""
    selected = None
    if os.path.exists(out_path):
        try:
            with open(out_path, encoding="utf-8") as fh:
                selected = json.load(fh).get("country")
        except (OSError, ValueError):
            pass
    return {
        "schema": SCHEMA,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": ("auto-regenerated by update_cycle_data.py "
                   "(World Bank / FRED / DBnomics / Eurostat / GDELT)"),
        "country": selected if selected in COUNTRIES else "United States",
        "sources": sources,
        "baselines": baselines,
    }


def main(argv=None):
    args = parse_args(argv)
    DISABLED_PROVIDERS.update(p.strip() for p in args.disable.split(",") if p.strip())

    prev = prev_snapshot(args.out)
    baselines, det_acc, any_ok = {}, {}, False
    state = load_state(STATE_PATH)
    snap = None
    if "gdelt" not in DISABLED_PROVIDERS:
        snap = fetch_gdelt_window(state, args)

    memo = {}
    pooled = build_pooled_baseline(memo)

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

    payload = build_payload(baselines, rollup_sources(det_acc), args.out)
    write_json_atomic(args.out, payload, indent=2)
    if state:
        save_state(STATE_PATH, state)
    print("wrote {0}".format(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
