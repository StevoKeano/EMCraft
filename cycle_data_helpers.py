#!/usr/bin/env python3
"""Pure parsing / transformation / scoring helpers for update_cycle_data.py.

Everything in this module is side-effect free (no HTTP, no disk): it maps raw
provider payloads (World Bank, FRED, DBnomics, Eurostat, Freedom House, GDELT)
into dated ``(datetime, float)`` series and scores those series into the
level/delta Z-scores the cycle engine consumes. Keeping it separate from
``update_cycle_data.py`` makes the logic unit-testable (tests/test_update_cycle_data.py)
without network access. Stdlib only.
"""
import io
import math
import re
import statistics
import zipfile
from datetime import datetime, timedelta

# GDELT 2.0 export column indexes (0-based, 61 columns).
GD_COL_EVENT_ROOT = 28   # EventRootCode, e.g. "14" protest, "13"/"15"/"16" conflict
GD_COL_AVG_TONE = 34     # AvgTone
GD_COL_GEO = 53          # ActionGeo_CountryCode (FIPS 10-4)
# Rolling cap for per-determinant GDELT history kept in the state file.
GD_MAX_HISTORY = 150

GD_FIPS = {
    "United States": {"US"},
    "China": {"CH"},
    # FIPS 10-4 codes for the EU member states (GDELT has no EU aggregate code).
    # EN=Estonia, EZ=Czechia, GM=Germany, ... HR=Croatia (ER was Eritrea — wrong).
    "European Union": {"AU", "BE", "BU", "CY", "DA", "EN", "HR", "EZ", "FI", "FR",
                       "GM", "GR", "HU", "EI", "IT", "LG", "LH", "LU", "MT", "NL",
                       "PL", "PO", "RO", "SI", "LO", "SP", "SW"},
}

RAW_FIELD_TO_DET = {
    "protest": "3. Internal Order & Disorder",
    "conflict": "5. External Order & Disorder",
    "tone": "16. Character & Civility",
}

# GDELT raw series kind -> dispersion floor rule. Event counts get a floor of
# max(pstdev, 0.25*|mean|) (min 0.15); average tone gets a flat 1.0 floor. This
# stops an 8-30 day window's tiny sample pstdev from inflating Z / momentum.
GD_SERIES_KIND = {"protest": "event", "external": "event", "general": "tone"}


def clamp(v, lo=-3.0, hi=3.0):
    return max(lo, min(hi, v))


def annualize(series):
    """Bucket dated observations into calendar-year means so daily/quarterly
    series are frequency-comparable with annual ones before z-scoring."""
    by_year = {}
    for when, value in series:
        if value is not None and math.isfinite(value):
            by_year.setdefault(when.year, []).append(value)
    return sorted((datetime(y, 6, 30), statistics.mean(v)) for y, v in by_year.items())


# --------------------------------------------------------------------------
# Payload parsers (raw provider JSON/text -> dated series)
# --------------------------------------------------------------------------

def parse_wb_indicator(payload):
    """World Bank single-indicator JSON response -> sorted [(datetime, float)]."""
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return []
    out = []
    for entry in payload[1]:
        if entry.get("value") is None:
            continue
        try:
            out.append((datetime(int(entry["date"]), 6, 30), float(entry["value"])))
        except (ValueError, TypeError):
            continue
    return sorted(out)


def parse_wb_multi_average(payload):
    """World Bank multi-country response -> calendar-year *unweighted means*."""
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return []
    by_year = {}
    for entry in payload[1]:
        if entry.get("value") is None:
            continue
        try:
            year = int(entry["date"])
        except (ValueError, TypeError):
            continue
        by_year.setdefault(year, []).append(float(entry["value"]))
    return sorted((datetime(y, 6, 30), statistics.mean(v)) for y, v in by_year.items())


def parse_wb_gdp_weights(payload):
    """World Bank nominal-GDP (NY.GDP.MKTP.CD) response -> {(iso, year): value}."""
    weight = {}
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return weight
    for entry in payload[1]:
        cc = (entry.get("country") or {}).get("id")
        if entry.get("value") is None or not cc:
            continue
        try:
            weight[(cc, int(entry["date"]))] = float(entry["value"])
        except (ValueError, TypeError):
            continue
    return weight


def parse_wb_weighted_average(payload, weight):
    """World Bank multi-country response combined across members weighted by
    ``weight`` = {(iso, year): gdp}; missing/non-positive weights fall back to 1."""
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return []
    num, den = {}, {}
    for entry in payload[1]:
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


def parse_fred_observations(payload):
    """FRED observations JSON -> [(datetime, float)]; raises on FRED errors."""
    if isinstance(payload, dict) and payload.get("error_message"):
        raise RuntimeError("FRED error: " + payload["error_message"])
    out = []
    for obs in (payload.get("observations") or []):
        value = obs.get("value")
        if value in (".", "", None):
            continue
        try:
            out.append((datetime.strptime(obs["date"], "%Y-%m-%d"), float(value)))
        except (KeyError, ValueError):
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


def parse_dbnomics_series(payload):
    """DBnomics v22 series response (first doc) -> sorted [(datetime, float)]."""
    docs = (payload.get("series") or {}).get("docs") or []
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


def parse_freedomhouse_series(payload):
    """Freedom House (FIW) via DBnomics -> calendar-year means."""
    docs = (payload.get("series") or {}).get("docs") or []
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


def parse_eurostat_payload(payload, geo):
    """Eurostat dissemination JSON -> observations for ``geo`` as [(datetime, float)].

    Value keys are flat row-major indexes over the (reversed) ``size`` array;
    rows for other geos, and non-TOTAL age slices, are skipped."""
    dims = payload.get("id") or []
    sizes = payload.get("size") or []
    dimvals = {dim: list(payload["dimension"][dim]["category"]["index"].keys())
               for dim in dims}
    gi = dims.index("geo")
    ti = dims.index("time")
    ai = dims.index("age") if "age" in dims else None
    out = []
    for key, value in (payload.get("value") or {}).items():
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


def parse_gdelt_tone_text(text):
    """GDELT DOC timelinetone payload -> [(datetime, tone)] from `YYYYMMDD,tone` rows."""
    out = []
    for match in re.finditer(r"(\d{8}),(-?\d+(?:\.\d+)?)", text):
        try:
            out.append((datetime.strptime(match.group(1), "%Y%m%d"),
                        float(match.group(2))))
        except ValueError:
            continue
    return out


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# GDELT raw export slices
# --------------------------------------------------------------------------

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


def summarize_gdelt_days(by_day):
    """Per-day GDELT accumulator dicts -> {"date", "values", "history"}.

    Counts are normalized per-slice so windows of different sizes compare; the
    most recent day becomes `values`, earlier days become `history`."""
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
            if len(hist) > GD_MAX_HISTORY:
                del hist[:-GD_MAX_HISTORY]
