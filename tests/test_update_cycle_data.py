"""Tests for the Dalio cycle-data pipeline (update_cycle_data.py + helpers).

All network access is mocked at the fetch/transport layer; every artifact is
written under pytest's tmp_path. Covers pure parsing, Z-score math (including
boundaries), GDELT slice aggregation/state, the provider dispatch in
collect_country, and an end-to-end main() run.
"""
import io
import json
import math
import urllib.error
import zipfile
from datetime import datetime, timedelta

import pytest

import cycle_data_helpers as H
import update_cycle_data as ucd


# ---------------------------------------------------------------------------
# helpers / fixtures
# ---------------------------------------------------------------------------

ALL_PROVIDERS = {"wb", "wbshare", "fred", "dbnomics", "imfweo", "fh",
                 "eurostat", "gdelt"}


@pytest.fixture(autouse=True)
def isolated_module_state(monkeypatch):
    """Keep global caches/flags from leaking between tests (and silence sleeps)."""
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", set())
    monkeypatch.setattr(ucd, "_MEMO", {})
    monkeypatch.setattr(ucd, "_WLD_TRADE", None)
    monkeypatch.setattr(ucd, "_GDELT_DOC_BLOCKED", False)
    monkeypatch.setattr(ucd, "FRED_API_KEY", "")
    monkeypatch.setattr(ucd.time, "sleep", lambda s: None)


def yearly(base, n=12, step=1.7):
    """Deterministic pseudo-noisy annual series (>=8 pts scores fine)."""
    return [(datetime(2010 + i, 6, 30), base + step * (((i * 7919) % 11) - 5))
            for i in range(n)]


def daily(base, n, step=0.9):
    start = datetime(2024, 1, 1)
    return [(start + timedelta(days=i), base + step * (((i * 31) % 7) - 3))
            for i in range(n)]


def slice_zip(rows):
    """Build a GDELT 2.0 export-slice zip; rows are (root, tone, fips)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        lines = []
        for root, tone, geo in rows:
            cols = [""] * 61
            cols[H.GD_COL_EVENT_ROOT], cols[H.GD_COL_AVG_TONE], cols[H.GD_COL_GEO] = \
                root, tone, geo
            lines.append("\t".join(cols))
        zf.writestr("g.export.CSV", "\n".join(lines) + "\n")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# pure transformation / parsing
# ---------------------------------------------------------------------------

def test_clamp_boundaries():
    assert H.clamp(-99) == -3.0
    assert H.clamp(99) == 3.0
    assert H.clamp(0) == 0
    assert H.clamp(-3.0) == -3.0          # exact boundary untouched
    assert H.clamp(2.5, -1.0, 1.0) == 1.0  # custom window
    assert H.clamp(-2.5, -1.0, 1.0) == -1.0


def test_annualize_buckets_years_and_skips_nonfinite():
    series = [(datetime(2020, 1, 5), 1.0), (datetime(2020, 7, 1), 3.0),
              (datetime(2021, 3, 1), 10.0), (datetime(2021, 9, 1), None),
              (datetime(2021, 10, 1), float("nan"))]
    out = H.annualize(series)
    assert out == [(datetime(2020, 6, 30), 2.0), (datetime(2021, 6, 30), 10.0)]
    assert H.annualize([]) == []


@pytest.mark.parametrize("period,expected", [
    ("2024-Q1", datetime(2024, 3, 28)),
    ("2024-Q4", datetime(2024, 12, 28)),
    ("2024-05", datetime(2024, 5, 15)),
    ("2024", datetime(2024, 6, 30)),
])
def test_parse_db_period_formats(period, expected):
    assert H.parse_db_period(period) == expected


@pytest.mark.parametrize("period", ["junk", "24-05", "Q1", ""])
def test_parse_db_period_rejects_garbage(period):
    assert H.parse_db_period(period) is None


def test_parse_wb_indicator_skips_nulls_and_bad_dates():
    payload = [
        {"page": 1},
        [
            {"date": "2020", "value": 10.5},
            {"date": "2021", "value": None},
            {"date": "oops", "value": 11.0},
            {"date": "2022", "value": "12.5"},
        ],
    ]
    assert H.parse_wb_indicator(payload) == [
        (datetime(2020, 6, 30), 10.5), (datetime(2022, 6, 30), 12.5)]
    for bad in (None, [], [{}], "junk"):
        assert H.parse_wb_indicator(bad) == []


def test_parse_wb_weighted_average_uses_gdp_weights():
    payload = [{}, [
        {"date": "2020", "value": 10.0, "country": {"id": "DEU"}},
        {"date": "2020", "value": 20.0, "country": {"id": "FRA"}},
        {"date": "2021", "value": 5.0, "country": {"id": "DEU"}},
    ]]
    weights = H.parse_wb_gdp_weights([{}, [
        {"date": "2020", "value": 3.0, "country": {"id": "DEU"}},
        {"date": "2020", "value": 1.0, "country": {"id": "FRA"}},
    ]])
    out = H.parse_wb_weighted_average(payload, weights)
    # 2020: (10*3 + 20*1) / (3+1) = 12.5 ; 2021: no weight -> w=1 -> 5
    assert out[0][1] == pytest.approx(12.5)
    assert out[1][1] == pytest.approx(5.0)
    # zero/negative weights fall back to 1.0
    out2 = H.parse_wb_weighted_average(payload, {("DEU", 2020): 0.0,
                                                 ("FRA", 2020): -5.0})
    assert out2[0][1] == pytest.approx(15.0)
    assert H.parse_wb_weighted_average(None, weights) == []
    assert H.parse_wb_gdp_weights(None) == {}


def test_parse_fred_observations_and_error_message():
    payload = {"observations": [
        {"date": "2020-01-01", "value": "1.5"},
        {"date": "2021-01-01", "value": "."},
        {"date": "2022-01-01", "value": ""},
        {"date": "2023-01-01", "value": "2.5"},
    ]}
    assert H.parse_fred_observations(payload) == [
        (datetime(2020, 1, 1), 1.5), (datetime(2023, 1, 1), 2.5)]
    with pytest.raises(RuntimeError, match="FRED error"):
        H.parse_fred_observations({"error_message": "bad key"})


def test_parse_dbnomics_series():
    payload = {"series": {"docs": [{
        "period": ["2020-Q1", "2021-Q2", "junk", "2022", "2023"],
        "value": [1.0, None, 2.0, ".", 3.5]}]}}
    assert H.parse_dbnomics_series(payload) == [
        (datetime(2020, 3, 28), 1.0), (datetime(2023, 6, 30), 3.5)]
    assert H.parse_dbnomics_series({}) == []


def test_parse_eurostat_decodes_flat_indexes_and_filters():
    payload = {
        "id": ["age", "geo", "time"], "size": [1, 2, 2],
        # flat value keys are row-major over the *reversed* size dims, i.e.
        # index = time + 2*geo + 4*age -> 0/1 = EU27_2020, 2/3 = DEU
        "dimension": {
            "age": {"category": {"index": {"TOTAL": 0}}},
            "geo": {"category": {"index": {"EU27_2020": 0, "DEU": 1}}},
            "time": {"category": {"index": {"2019": 0, "2020": 1}}},
        },
        "value": {"0": 30.1, "1": 30.5, "2": 19.0, "3": 18.9},
    }
    out = H.parse_eurostat_payload(payload, "EU27_2020")
    assert out == [(datetime(2019, 6, 30), 30.1), (datetime(2020, 6, 30), 30.5)]
    assert H.parse_eurostat_payload(payload, "DEU") == [
        (datetime(2019, 6, 30), 19.0), (datetime(2020, 6, 30), 18.9)]


def test_parse_gdelt_tone_text():
    text = "20240101,1.5\nnot-a-row\n20240103,-2\n20240104,x\n"
    assert H.parse_gdelt_tone_text(text) == [
        (datetime(2024, 1, 1), 1.5), (datetime(2024, 1, 3), -2.0)]


# ---------------------------------------------------------------------------
# Z-score math (levels, momentum, floors, short-window shrinkage)
# ---------------------------------------------------------------------------

def test_zscore_requires_eight_points_and_nonzero_stdev():
    assert ucd.zscore(yearly(10.0, 7), 1) is None
    flat = [(datetime(2010 + i, 6, 30), 5.0) for i in range(12)]
    assert ucd.zscore(flat, 1) is None          # stdev 0 -> no signal
    assert ucd.zscore([], 1) is None


def test_zscore_sign_baseline_and_clamp():
    series = yearly(10.0)
    plain = ucd.zscore(series, 1)
    flipped = ucd.zscore(series, -1)
    assert plain is not None and flipped is not None
    assert flipped[0] == pytest.approx(-plain[0])
    assert all(-3.0 <= z <= 3.0 for z in plain)
    # pooled baseline: level is scored against peers, not own history
    latest = series[-1][1]
    with_bl = ucd.zscore(series, 1, baseline=(5.0, 4.0))
    assert with_bl[0] == pytest.approx((latest - 5.0) / 4.0)
    # extreme baseline clamps hard
    assert ucd.zscore(series, 1, baseline=(1e6, 1.0))[0] == -3.0


def test_zscore_smooth_caps_momentum():
    series = yearly(10.0, 12)
    smooth = ucd.zscore(series, 1, smooth=True)
    assert abs(smooth[1]) <= 0.9 + 1e-9         # smoothed delta is capped at ±0.9
    raw = ucd.zscore(series, 1, smooth=False)
    assert abs(raw[1]) <= 3.0 + 1e-9


def test_zscore_gdelt_floors_and_short_window_shrinkage():
    series = daily(4.0, 10)
    z = ucd.zscore_gdelt(series, 1, "event")
    assert z is not None
    assert abs(z[1]) <= 0.24 + 1e-9             # delta bounded below 60 pts
    weight = 10 / 60.0
    mean = sum(v for _, v in series) / len(series)
    stdev = max(__import__("statistics").pstdev([v for _, v in series]),
                0.25 * abs(mean))
    expect_z = ((series[-1][1] - mean) / stdev) * weight
    assert z[0] == pytest.approx(expect_z)      # reliability weight applied
    assert ucd.zscore_gdelt(daily(4.0, 7), 1, "event") is None  # <8 pts
    # constant tone series -> floored stdev keeps score finite and zeroed
    const_tone = [(datetime(2024, 6, 1) + timedelta(days=i), -1.0)
                  for i in range(60)]
    z60 = ucd.zscore_gdelt(const_tone, 1, "tone")
    assert z60 == (0.0, 0.0)


def test_zscore_gdelt_full_history_not_shrunk():
    series = daily(4.0, 80)
    z = ucd.zscore_gdelt(series, 1, "event")
    mean = sum(v for _, v in series) / len(series)
    stdev = max(__import__("statistics").pstdev([v for _, v in series]),
                0.25 * abs(mean))
    z_now = (series[-1][1] - mean) / stdev
    assert abs(z_now) < 3.0
    assert z[0] == pytest.approx(z_now)          # weight == 1.0 at n >= 60


def test_zscore_anchor_tone_and_split():
    recent = [(datetime(2024, 3, 1), 7.4), (datetime(2024, 3, 2), 7.6)]
    prior = [(datetime(2024, 1, 5), 5.0), (datetime(2024, 1, 6), 5.0)]
    z = ucd.zscore_anchor_tone(recent, prior, 1)
    assert z[0] == pytest.approx((7.5 - 5.0) / 1.2)
    assert z[1] == pytest.approx(z[0])          # prior sits exactly at anchor
    assert ucd.zscore_anchor_tone([], prior, 1) is None
    series = [(datetime(2024, 1, 1), 1.0), (datetime(2024, 3, 30), 2.0),
              (datetime(2024, 4, 1), 3.0)]
    r, p = ucd.split_recent_prior(series)       # 60-day window from last point
    assert r == [(datetime(2024, 3, 30), 2.0), (datetime(2024, 4, 1), 3.0)]
    assert p == [(datetime(2024, 1, 1), 1.0)]
    assert ucd.split_recent_prior([]) == ([], [])


# ---------------------------------------------------------------------------
# GDELT raw slices + persistent state
# ---------------------------------------------------------------------------

def test_aggregate_gdelt_slice_buckets_events_and_tones():
    acc = {k: {"protest": 0, "conflict": 0, "tones": []} for k in H.GD_FIPS}
    rows = [("14", "1.2", "US"), ("13", "-2.0", "US"), ("15", "0.5", "CH"),
            ("16", "0.9", "GM"), ("14", "not-a-tone", "FR"), ("10", "2", "ZZ"),
            ("", "", "")]
    H.aggregate_gdelt_slice(slice_zip(rows), acc)
    assert acc["United States"]["protest"] == 1
    assert acc["United States"]["conflict"] == 1
    assert acc["China"]["conflict"] == 1
    assert acc["European Union"]["conflict"] == 1     # GM=Germany, FR=France
    assert acc["European Union"]["protest"] == 1
    assert acc["United States"]["tones"] == [1.2, -2.0]
    # short rows / unknown geos ignored; non-FIPS 'ZZ' untouched
    assert acc["China"]["protest"] == 0


def test_merge_gdelt_history_merges_overwrites_and_caps():
    state = {"United States": {H.RAW_FIELD_TO_DET["protest"]: [
        ["2024-01-01", 1.0], ["2024-01-02", 2.0]]}}
    H.merge_gdelt_history(state, {
        "United States": {"protest": {"2024-01-02": 9.0, "2024-01-03": 3.0}},
        "China": {"tone": {"2024-01-03": -0.5}},
    })
    hist = state["United States"][H.RAW_FIELD_TO_DET["protest"]]
    assert hist == [["2024-01-01", 1.0], ["2024-01-02", 9.0], ["2024-01-03", 3.0]]
    assert state["China"][H.RAW_FIELD_TO_DET["tone"]] == [["2024-01-03", -0.5]]
    H.merge_gdelt_history(state, None)          # no-op on missing history
    # rolling cap keeps the most recent GD_MAX_HISTORY days
    day0 = datetime(2024, 1, 1)
    dates = {(day0 + timedelta(days=d)).strftime("%Y-%m-%d"): float(d)
             for d in range(160)}
    big = {"United States": {H.RAW_FIELD_TO_DET["protest"]: []}}
    H.merge_gdelt_history(big, {"United States": {"protest": dates}})
    merged = big["United States"][H.RAW_FIELD_TO_DET["protest"]]
    assert len(merged) == H.GD_MAX_HISTORY
    assert merged[0][0] == "2024-01-11"          # 10 oldest of 160 dropped
    assert merged[-1][0] == "2024-06-08"


def test_summarize_gdelt_days_normalizes_per_slice():
    mk = lambda p, c, tones: {k: {"protest": p, "conflict": c, "tones": list(tones)}
                              for k in H.GD_FIPS}
    by_day = {"2024-05-31": {"slices": 1, "countries": mk(1, 1, [])},
              "2024-06-01": {"slices": 2, "countries": mk(2, 4, [1.0, 3.0])},
              "2024-06-02": {"slices": 1, "countries": mk(4, 2, [])}}
    out = H.summarize_gdelt_days(by_day)
    assert out["date"] == "2024-06-02"
    assert out["values"]["United States"]["protest"] == 4.0
    hist = out["history"]["United States"]
    assert hist["protest"]["2024-06-01"] == 1.0          # 2 events / 2 slices
    assert hist["tone"]["2024-06-01"] == 2.0
    # days without tone samples yield a None tone, which is skipped entirely
    assert hist["tone"] == {"2024-06-01": 2.0}
    assert "2024-05-31" not in hist["tone"]
    assert hist["protest"]["2024-05-31"] == 1.0
    with pytest.raises(RuntimeError):
        H.summarize_gdelt_days({})


def test_fetch_gdelt_snapshot_offline(monkeypatch):
    """Transport-level mock: fake clock + fake slice payloads, zero network."""
    class FixedDateTime:
        @classmethod
        def now(cls, tz=None):
            return datetime(2024, 6, 15, 12, 5, tzinfo=tz)

        @classmethod
        def strptime(cls, s, f):
            return datetime.strptime(s, f)

    monkeypatch.setattr(ucd, "datetime", FixedDateTime)
    fetched = []

    def fake_bytes(url, timeout=60):
        fetched.append(url)
        stamp = url.split("/")[-1].split(".")[0]
        return slice_zip([("14", "1.0", "US")]) if stamp.startswith("20240615") \
            else slice_zip([("13", "-1.0", "US"), ("14", "2.0", "CH")])

    monkeypatch.setattr(ucd, "http_get_bytes", fake_bytes)
    out = ucd.fetch_gdelt_snapshot(window_hours=1, backfill_days=1,
                                   backfill_per_day=2)
    assert out["date"] == "2024-06-15"
    assert out["values"]["United States"]["protest"] == 1.0     # 1 event/slice
    assert out["values"]["United States"]["conflict"] == 0.0
    hist = out["history"]["United States"]
    assert hist["conflict"] == {"2024-06-14": 1.0}
    assert out["history"]["China"]["protest"] == {"2024-06-14": 1.0}
    assert len(fetched) == 6                                   # 4 slices + 2 backfill


# ---------------------------------------------------------------------------
# resolve_series caching / EU member fallback
# ---------------------------------------------------------------------------

def test_resolve_series_memoizes_and_uses_member_fallback(monkeypatch):
    calls = []

    def fake_wb(ind, iso):
        calls.append((ind, iso))
        return []                                  # aggregate missing -> fallback

    def fake_gdpw(ind, members):
        calls.append((ind, tuple(members)))
        return yearly(60.0, 10)

    monkeypatch.setattr(ucd, "fetch_wb", fake_wb)
    monkeypatch.setattr(ucd, "fetch_wb_multi_gdpw", fake_gdpw)
    cfg = dict(ucd.COUNTRIES["European Union"])
    memo = {}
    series, used = ucd.resolve_series("wb", "GC.DOD.TOTL.GD.ZS", cfg, memo)
    assert used is True and len(series) == 10
    again, again_used = ucd.resolve_series("wb", "GC.DOD.TOTL.GD.ZS", cfg, memo)
    assert again is series
    assert len(calls) == 2                         # second hit served from memo


# ---------------------------------------------------------------------------
# collect_country: provider dispatch, tags, carry-forward, failures
# ---------------------------------------------------------------------------

def _us_cfg():
    return ucd.COUNTRIES["United States"]


def test_collect_country_shapes_and_statuses(monkeypatch):
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", ALL_PROVIDERS - {"wb"})
    monkeypatch.setattr(ucd, "fetch_wb", lambda ind, iso: yearly(50.0, 15))
    notes = []
    levels, deltas, ids, statuses = ucd.collect_country(
        "United States", _us_cfg(), {}, notes, None, None, {}, {})
    assert len(levels) == len(deltas) == len(ids) == len(statuses) == 18
    assert not notes
    assert all(-3.0 <= v <= 3.0 for v in levels + deltas)
    for det, status in zip(ucd.DETERMINANTS, statuses):
        has_wb = any(p == "wb" for p, _s, _sg in ucd.SERIES_SPEC.get(det, []))
        assert status == ("ok" if has_wb else "missing")
    wb_ids = [i for det in ids for i in det]
    assert wb_ids and all(i.startswith("wb:") for i in wb_ids)


def test_collect_country_carry_forward_on_missing(monkeypatch):
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", ALL_PROVIDERS - {"wb"})
    det14 = "14. Resource Allocation"
    det15 = "15. Infrastructure & Investment"
    monkeypatch.setattr(ucd, "fetch_wb",
                        lambda ind, iso: [] if ind.startswith("NE.GDI")
                        else yearly(50.0, 15))
    prev = {"United States": {det14: (1.5, -0.5)}}
    levels, deltas, ids, statuses = ucd.collect_country(
        "United States", _us_cfg(), prev, [], None, None, {}, {})
    i14 = ucd.DETERMINANTS.index(det14)
    i15 = ucd.DETERMINANTS.index(det15)
    assert statuses[i14] == "missing"
    assert levels[i14] == 1.5 and deltas[i14] == -0.5   # carried, not re-zeroed
    assert ids[i14] == ["wb:NE.GDI.TOTL.ZS:nodata"]
    # no prior value for this determinant -> zeroed but still flagged missing
    assert statuses[i15] == "missing"
    assert levels[i15] == 0.0 and deltas[i15] == 0.0
    assert ids[i15] == ["wb:NE.GDI.FTOT.ZS:nodata"]


def test_collect_country_fred_nokey_tag_without_network(monkeypatch):
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", ALL_PROVIDERS - {"fred"})

    def explode(*a):
        raise AssertionError("network touched!")

    monkeypatch.setattr(ucd, "http_get", explode)      # FRED_API_KEY="" -> nokey
    _, _, ids, statuses = ucd.collect_country(
        "United States", _us_cfg(), {}, [], None, None, {}, {})
    i1 = ucd.DETERMINANTS.index("1. Debt & Financial Cycle")
    assert "fred:T10Y2Y:nokey" in ids[i1]
    assert statuses[i1] == "missing"


def test_collect_country_provider_failure_records_note(monkeypatch):
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", ALL_PROVIDERS - {"wb"})

    def fake_wb(ind, iso):
        if ind == "MS.MIL.XPND.GD.ZS":
            raise urllib.error.URLError("boom")
        return yearly(50.0, 15)

    monkeypatch.setattr(ucd, "fetch_wb", fake_wb)
    notes = []
    _, _, ids, statuses = ucd.collect_country(
        "United States", _us_cfg(), {}, notes, None, None, {}, {})
    i12 = ucd.DETERMINANTS.index("12. Military Strength")
    assert ids[i12] == ["wb:MS.MIL.XPND.GD.ZS:FAILED"]
    assert any("boom" in n[2] for n in notes)
    assert statuses[i12] == "missing"


def test_collect_country_gdelt_raw_updates_state(monkeypatch):
    """Raw-slice path: 70 stored days + today's snapshot -> scored + appended."""
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", ALL_PROVIDERS - {"gdelt"})
    hist = [["2024-%02d-%02d" % (m, d), float(3 + (d % 5))]
            for m in (1, 2, 3) for d in range(1, 29)]          # ~84 pts -> keep 70
    hist = hist[:70]
    state = {"United States": {det: [list(p) for p in hist]
                               for det in ("3. Internal Order & Disorder",
                                           "5. External Order & Disorder",
                                           "16. Character & Civility")}}
    snap = {"date": "2024-04-01",
            "values": {"United States": {"protest": 5.0, "conflict": 2.0,
                                         "tone": -1.5}}}
    _, _, ids, statuses = ucd.collect_country(
        "United States", _us_cfg(), {}, [], snap, state, {}, {})
    i3 = ucd.DETERMINANTS.index("3. Internal Order & Disorder")
    assert "gdelt-raw:protest" in ids[i3]
    assert statuses[i3] == "ok"
    appended = state["United States"]["3. Internal Order & Disorder"]
    assert appended[-1] == ["2024-04-01", 5.0]
    # same-day rerun replaces (not duplicates) the last point
    ucd.collect_country("United States", _us_cfg(), {}, [], snap, state, {}, {})
    assert sum(1 for p in appended if p[0] == "2024-04-01") == 1


def test_collect_country_gdelt_thin_history_accumulates(monkeypatch):
    monkeypatch.setattr(ucd, "DISABLED_PROVIDERS", ALL_PROVIDERS - {"gdelt"})
    monkeypatch.setattr(ucd, "_GDELT_DOC_BLOCKED", True)   # no DOC API network
    hist = [["2024-03-%02d" % d, float(d % 4)] for d in range(1, 6)]  # 5 pts
    state = {"United States": {"3. Internal Order & Disorder":
                               [list(p) for p in hist]}}
    snap = {"date": "2024-03-10",
            "values": {"United States": {"protest": 3.0, "conflict": 1.0,
                                         "tone": -2.0}}}
    _, _, ids, statuses = ucd.collect_country(
        "United States", _us_cfg(), {}, [], snap, state, {}, {})
    i3 = ucd.DETERMINANTS.index("3. Internal Order & Disorder")
    i5 = ucd.DETERMINANTS.index("5. External Order & Disorder")
    # 6 points is still below the 8-point floor: recorded as accumulating, no Z
    assert ids[i3] == ["gdelt-raw:protest:accum(6pts)"]
    assert statuses[i3] == "missing"
    # external had no stored history yet: today's slice seeds a 1-point series
    assert ids[i5] == ["gdelt-raw:external:accum(1pts)"]
    assert statuses[i5] == "missing"
    assert state["United States"]["3. Internal Order & Disorder"][-1] == \
        ["2024-03-10", 3.0]


# ---------------------------------------------------------------------------
# state / snapshot persistence (tmp_path only)
# ---------------------------------------------------------------------------

def test_state_roundtrip_and_prev_snapshot(tmp_path):
    path = str(tmp_path / "gdelt_state.json")
    state = {"United States": {"3. Internal Order & Disorder":
                               [["2024-01-01", 2.0]]}}
    ucd.save_state(path, state)
    assert ucd.load_state(path) == state
    assert ucd.load_state(str(tmp_path / "missing.json")) == {}

    out = str(tmp_path / "cycle-data.json")
    json.dump({"baselines": {"China": {"level": [1.0] * 18,
                                       "delta": [0.5] * 18}}},
              open(out, "w", encoding="utf-8"))
    snap = ucd.prev_snapshot(out)
    assert snap["China"]["2. Reserve Currency Status"] == (1.0, 0.5)
    assert ucd.prev_snapshot(str(tmp_path / "nope.json")) == {}


# ---------------------------------------------------------------------------
# end-to-end main() with every network call mocked
# ---------------------------------------------------------------------------

DISABLE_NON_WB = "fred,dbnomics,gdelt,fh,eurostat,imfweo,wbshare"


def test_main_end_to_end_writes_valid_payload(monkeypatch, tmp_path):
    monkeypatch.setattr(ucd, "STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setattr(ucd, "fetch_wb", lambda ind, iso: yearly(50.0, 15, 2.3))
    out = str(tmp_path / "cycle-data.json")

    rc = ucd.main(["--out", out, "--disable", DISABLE_NON_WB])
    assert rc == 0
    doc = json.load(open(out, encoding="utf-8"))
    assert doc["schema"] == ucd.SCHEMA
    assert doc["country"] == "United States"
    assert set(doc["baselines"]) == set(ucd.COUNTRIES)
    for data in doc["baselines"].values():
        assert len(data["level"]) == len(data["delta"]) == 18
    assert set(doc["sources"]) == set(ucd.DETERMINANTS)
    statuses = {v["status"] for v in doc["sources"].values()}
    assert statuses <= {"ok", "partial", "missing"}
    # pooled baselines were built from the (mocked) cross-country fetches
    pooled_notes = ";".join(v["note"] for v in doc["sources"].values())
    assert ":pooled" in pooled_notes
    # selection is sticky across runs
    doc["country"] = "China"
    json.dump(doc, open(out, "w", encoding="utf-8"))
    assert ucd.main(["--out", out, "--disable", DISABLE_NON_WB]) == 0
    assert json.load(open(out, encoding="utf-8"))["country"] == "China"


def test_main_all_providers_disabled_exits_1_without_touching_out(monkeypatch,
                                                                  tmp_path):
    monkeypatch.setattr(ucd, "STATE_PATH", str(tmp_path / "state.json"))
    out = str(tmp_path / "cycle-data.json")
    every = ",".join(sorted(ALL_PROVIDERS))
    rc = ucd.main(["--out", out, "--disable", every])
    assert rc == 1
    assert not (tmp_path / "cycle-data.json").exists()
    assert not (tmp_path / "cycle-data.json.tmp").exists()


# ---------------------------------------------------------------------------
# transport-level fetch behaviour (retries / widened fallbacks), still mocked
# ---------------------------------------------------------------------------

def test_fetch_wb_retries_transport_errors(monkeypatch):
    calls = {"n": 0}

    def flaky(url, timeout=12):
        calls["n"] += 1
        if calls["n"] < 3:
            raise urllib.error.URLError("temp down")
        return json.dumps([{}, [{"date": "2020", "value": 1.0}]])

    monkeypatch.setattr(ucd, "http_get", flaky)
    assert ucd.fetch_wb("X.IND", "USA") == [(datetime(2020, 6, 30), 1.0)]
    assert calls["n"] == 3


def test_fetch_wb_gives_up_after_three_attempts(monkeypatch):
    def always_down(url, timeout=12):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(ucd, "http_get", always_down)
    with pytest.raises(urllib.error.URLError):
        ucd.fetch_wb("X.IND", "USA")


def test_fetch_eurostat_widens_query_on_404(monkeypatch):
    seen = []

    def picky(url, timeout=30):
        seen.append(url)
        if "age=TOTAL" in url:
            raise urllib.error.HTTPError(url, 404, "no age dim", {}, None)
        return json.dumps({
            "id": ["geo", "time"], "size": [1, 2],
            "dimension": {"geo": {"category": {"index": {"EU27_2020": 0}}},
                          "time": {"category": {"index": {"2019": 0,
                                                          "2020": 1}}}},
            "value": {"0": 30.0, "1": 31.0}})

    monkeypatch.setattr(ucd, "http_get", picky)
    out = ucd.fetch_eurostat("ilc_di12", "EU27_2020")
    assert out == [(datetime(2019, 6, 30), 30.0), (datetime(2020, 6, 30), 31.0)]
    assert len(seen) == 2      # first (age=TOTAL) attempt 404s, retry succeeds
