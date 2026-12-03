"""INFRA-A-000015: FRED H.15 + U.S. Treasury daily rates -> ``rates_daily`` behind ``Store.as_of``.

Unit level (tiny synthetic CSVs): the FRED / Treasury readers (headers, '.' and blank cells, negative rates, scope),
the instrument-id / basis / tenor map, every quarantine reason, the ASSUMED point-in-time rule (H.15 next federal
business day 16:15 ET; Treasury same day 18:00 ET) incl. weekends, federal holidays and DST, the public cutoff, and
the A10 comparison helper. Workspace layer (skipped when the newest manifest predates the sources): row counts per
instrument, quarantine, delays and the informational recon block.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.store import Store
from src.etl import ingest as ing
from src.validate import recon

FAR = "2199-01-01T00:00:00Z"
TABLE = ing.RATES_TABLE

FRED_FILES = {
    # '.' and blank = no observation; a 2009 row is out of scope; -0.05 is a valid negative rate
    "DGS3MO": "observation_date,DGS3MO\n2009-12-31,0.06\n2022-07-01,1.72\n2022-07-04,\n2022-07-05,1.79\n2022-07-06,.\n"
              "2022-07-07,-0.05\n",
    "DGS10": "observation_date,DGS10\n2022-07-01,2.88\n2022-07-05,2.81\n2022-07-06,4.40\n2022-07-07,2.93\n2022-07-08,abc\n"
             "2022-07-11,2.99\n2022-07-11,3.10\n2022-07-12,26.5\n",
    "DFF": "DATE,DFF\n2022-07-01,1.58\n2022-07-02,1.58\n2022-07-03,1.58\n2022-07-04,1.58\n2022-07-05,1.58\n",
}
PAR_2022 = ('Date,"1 Mo","3 Mo","1 Yr","10 Yr"\n'
            "07/05/2022,1.28,1.79,2.79,2.81\n07/01/2022,1.25,1.72,2.73,2.88\n")
BILL_2022 = ('Date,"4 WEEKS BANK DISCOUNT","4 WEEKS COUPON EQUIVALENT","13 WEEKS BANK DISCOUNT","13 WEEKS COUPON EQUIVALENT"\n'
             "07/05/2022,1.26,1.28,,1.80\n07/01/2022,1.22,1.24,1.66,1.69\n")


def make_rates_raw(root: Path, fred: dict[str, str] | None = None, par: str = PAR_2022, bill: str = BILL_2022) -> Path:
    raw = root / "raw"
    (raw / "fred").mkdir(parents=True)
    (raw / "treasury").mkdir(parents=True)
    for s, text in (FRED_FILES if fred is None else fred).items():
        (raw / "fred" / f"{s}.csv").write_text(text)
    (raw / "treasury" / "daily_treasury_yield_curve_2022.csv").write_text(par)
    (raw / "treasury" / "daily_treasury_bill_rates_2022.csv").write_text(bill)
    return raw


@pytest.fixture()
def built(tmp_path: Path) -> tuple[Path, list[pd.DataFrame], Store]:
    raw = make_rates_raw(tmp_path)
    canon = tmp_path / "canonical"
    canon.mkdir()
    q: list[pd.DataFrame] = []
    n = ing.build_rates_public(raw, canon, q)
    assert n > 0
    return canon, q, Store(canon)


# ---------------------------------------------------------------- id map
def test_fred_series_map_matches_the_plan() -> None:
    ids = {ing.RATES_PREFIX + v[0] for v in ing.FRED_SERIES.values()}
    assert ids == {*(f"RATES.USD.TBILL.{t}" for t in ("4W", "3M", "6M", "1Y")),
                   *(f"RATES.USD.CMT.{t}" for t in ("1M", "3M", "6M", "1Y", "2Y", "5Y", "10Y", "30Y")),
                   "RATES.USD.SOFR", "RATES.USD.EFFR", "RATES.USD.DFF"}
    assert {v[2] for k, v in ing.FRED_SERIES.items() if k.startswith("DTB")} == {"discount"}
    assert {v[2] for k, v in ing.FRED_SERIES.items() if k.startswith("DGS")} == {"cmt"}
    assert {ing.FRED_SERIES[k][2] for k in ("SOFR", "EFFR", "DFF")} == {"overnight"}
    # disjoint from the historicaldata.net ids RATES.USD.<tenor>
    assert not ids & {f"RATES.USD.{t}" for t, _ in ing.RATE_TENORS}


def test_treasury_columns() -> None:
    par = ing.treasury_columns(["Date", "1 Mo", "1.5 Month", "2 Mo", "30 Yr"], "par")
    assert par == {"1 Mo": ("RATES.USD.PAR.1M", 1 / 12, "cmt"), "1.5 Month": ("RATES.USD.PAR.1.5M", 0.125, "cmt"),
                   "2 Mo": ("RATES.USD.PAR.2M", 2 / 12, "cmt"), "30 Yr": ("RATES.USD.PAR.30Y", 30.0, "cmt")}
    bill = ing.treasury_columns(["Date", "6 WEEKS BANK DISCOUNT", "52 WEEKS COUPON EQUIVALENT"], "bill")
    assert bill == {"6 WEEKS BANK DISCOUNT": ("RATES.USD.BILL.6W.BDR", 6 / 52, "discount"),
                    "52 WEEKS COUPON EQUIVALENT": ("RATES.USD.BILL.52W.CE", 1.0, "coupon_equivalent")}
    for header, kind in ((["Date", "15 Yr"], "par"), (["Date", "4 WEEKS AVERAGE"], "bill"), (["When", "1 Mo"], "par"),
                         (["Date", "1 Mo", "1 Mo"], "par")):
        with pytest.raises(ValueError):
            ing.treasury_columns(header, kind)


def test_reader_refuses_unknown_series_and_header(tmp_path: Path) -> None:
    raw = make_rates_raw(tmp_path / "a", fred={"DGS7": "observation_date,DGS7\n2022-07-01,3.0\n"})
    with pytest.raises(ValueError, match="unknown FRED series"):
        ing.read_fred_rates(raw)
    raw = make_rates_raw(tmp_path / "b", fred={"DGS2": "date,value\n2022-07-01,3.0\n"})
    with pytest.raises(ValueError, match="unexpected header"):
        ing.read_fred_rates(raw)
    raw = make_rates_raw(tmp_path / "c", par=PAR_2022.replace("07/05/2022", "07/05/2021"))
    with pytest.raises(ValueError, match="dates outside 2022"):
        ing.read_treasury_rates(raw, "par")


# ---------------------------------------------------------------- parsing + quarantine
def test_build_rows_blank_negative_scope_and_quarantine(built) -> None:
    canon, q, st = built
    r = st.as_of(FAR, None, None, table=TABLE)
    m3 = r[r["instrument_id"] == "RATES.USD.CMT.3M"]
    # 2009 row out of scope, blank 07-04 and '.' 07-06 are no rows; negative kept
    assert [str(t.date()) for t in m3["event_time"]] == ["2022-07-01", "2022-07-05", "2022-07-07"]
    assert m3["rate_pct"].tolist() == [1.72, 1.79, -0.05]
    assert (m3["basis"] == "cmt").all() and (m3["tenor_years"] == 0.25).all() and m3["carried_forward_from"].isna().all()
    reasons = {(x.instrument_id, str(x.event_time.date())): x.reason for x in pd.concat(q).itertuples()}
    assert reasons == {
        ("RATES.USD.CMT.10Y", "2022-07-08"): "unparsable_row",
        ("RATES.USD.CMT.10Y", "2022-07-12"): "rate_out_of_range",
        ("RATES.USD.CMT.10Y", "2022-07-11"): "duplicate_contract_row",
        ("RATES.USD.CMT.10Y", "2022-07-06"): "rate_jump",     # 2.81 -> 4.40 = 159 bp
    }
    qq = pd.concat(q)
    assert (qq["table"] == TABLE).all() and not qq["salvaged"].any()
    assert set(qq["raw_row_ref"]) >= {"fred/DGS10.csv#row=4"}
    y10 = r[r["instrument_id"] == "RATES.USD.CMT.10Y"]
    # the jump rule compares consecutive valid observations: 4.40 -> 2.93 is 147 bp, so 07-07 is kept
    assert y10["rate_pct"].tolist() == [2.88, 2.81, 2.93, 2.99]
    note = ing.READER_NOTES[ing.FRED_SOURCE]
    assert note["blank_skipped"] == 2 and note["rows_before_scope"] == 1
    assert note["rows_kept"] + note["rows_quarantined"] == note["cells_raw"] - 3
    dff = r[r["instrument_id"] == "RATES.USD.DFF"]
    assert len(dff) == 5 and (dff["basis"] == "overnight").all()


def test_jump_rule_scope() -> None:
    cells = pd.DataFrame({
        "iid": ["A"] * 3 + ["B"] * 3 + ["C"] * 2,
        "day": pd.to_datetime(["2022-01-03", "2022-01-04", "2022-01-05"] * 2 + ["2022-01-03", "2022-01-04"]),
        "raw": ["1.0", "2.6", "2.7", "1.0", "2.6", "2.7", "1.0", "2.5"],
        "tenor_years": [10.0] * 3 + [0.25] * 3 + [10.0] * 2,
        "basis": ["cmt"] * 3 + ["cmt"] * 3 + ["discount"] * 2,
    })
    _, reason = ing.rates_reasons(cells)
    # only the >= 1Y CMT series is checked; exactly 150 bp is allowed, 160 bp is not
    assert reason.tolist() == [None, "rate_jump", None, None, None, None, None, None]
    cells.loc[1, "raw"] = "2.5"
    assert ing.rates_reasons(cells)[1].tolist()[1] is None


def test_treasury_rows(built) -> None:
    _, _, st = built
    r = st.as_of(FAR, None, None, table=TABLE)
    b13 = r[r["instrument_id"] == "RATES.USD.BILL.13W.BDR"]
    assert b13["rate_pct"].tolist() == [1.66]                      # blank 07-05 cell: no row
    ce = r[r["instrument_id"] == "RATES.USD.BILL.13W.CE"]
    assert ce["rate_pct"].tolist() == [1.69, 1.80] and (ce["basis"] == "coupon_equivalent").all()
    par = r[r["source"] == ing.PAR_SOURCE]
    assert sorted(par["instrument_id"].unique()) == ["RATES.USD.PAR.10Y", "RATES.USD.PAR.1M", "RATES.USD.PAR.1Y",
                                                     "RATES.USD.PAR.3M"]
    assert not r.duplicated(["instrument_id", "event_time"]).any()
    assert r.groupby("source")["source_seq"].apply(lambda s: s.is_unique).all()


def test_absent_sources_are_marked(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    assert ing.build_rates_public(tmp_path / "raw", tmp_path, []) == 0
    assert all(ing.READER_NOTES[s] == {"present": False} for s in (ing.FRED_SOURCE, ing.PAR_SOURCE, ing.BILL_SOURCE))


def test_public_cutoff_refuses_later_rows(tmp_path: Path) -> None:
    raw = make_rates_raw(tmp_path, fred={"DFF": "observation_date,DFF\n2025-06-30,4.33\n2025-07-01,4.33\n"})
    with pytest.raises(ValueError, match="after the public cutoff"):
        ing.build_rates_public(raw, tmp_path, [])


# ---------------------------------------------------------------- point in time
def test_business_days_after() -> None:
    d = pd.Series(pd.to_datetime(["2022-07-01", "2022-07-02", "2022-11-10", "2022-01-14", "2024-06-18", "2022-07-05"]))
    got = [str(x.date()) for x in ing.rates_business_days_after(d)]
    # Fri before Independence Day (Mon) -> Tue; Sat -> Tue; Thu before Veterans Day (Fri) -> Mon; Fri before MLK -> Tue;
    # Tue before Juneteenth (Wed) -> Thu; ordinary Tue -> Wed
    assert got == ["2022-07-05", "2022-07-05", "2022-11-14", "2022-01-18", "2024-06-20", "2022-07-06"]


def test_available_ts_rules() -> None:
    d = pd.Series(pd.to_datetime(["2022-01-14", "2022-07-05"]))
    fred = ing.rates_available_ts(d, ing.FRED_SOURCE)
    assert [str(x) for x in fred] == ["2022-01-18 21:15:00+00:00", "2022-07-06 20:15:00+00:00"]   # 16:15 EST / EDT
    tsy = ing.rates_available_ts(d, ing.PAR_SOURCE)
    assert [str(x) for x in tsy] == ["2022-01-14 23:00:00+00:00", "2022-07-05 22:00:00+00:00"]    # 18:00 EST / EDT
    assert (ing.rates_available_ts(d, ing.BILL_SOURCE) == tsy).all()
    with pytest.raises(ValueError):
        ing.rates_available_ts(d, ing.RATES_SOURCE)


def test_store_point_in_time(built) -> None:
    _, _, st = built
    cmt = st.as_of(FAR, "RATES.USD.CMT.3M", None, table=TABLE)
    row = cmt.iloc[0]                                     # 2022-07-01 (Fri) -> Tue 2022-07-05 16:15 EDT
    assert row["available_ts"] == pd.Timestamp("2022-07-05T20:15:00Z")
    before = st.as_of(row["available_ts"] - pd.Timedelta(microseconds=1), "RATES.USD.CMT.3M", [], table=TABLE)
    assert row["event_time"] not in set(before["event_time"])
    assert row["event_time"] in set(st.as_of(row["available_ts"], "RATES.USD.CMT.3M", [], table=TABLE)["event_time"])
    par = st.as_of("2022-07-01T22:00:00Z", "RATES.USD.PAR.3M", ["rate_pct"], table=TABLE)
    assert par["rate_pct"].tolist() == [1.72]             # same number, known the same evening from Treasury
    assert st.as_of("2022-07-01T21:59:59Z", "RATES.USD.PAR.3M", ["rate_pct"], table=TABLE).empty


# ---------------------------------------------------------------- A10 helper
def test_compare_rate_series() -> None:
    t = pd.to_datetime(["2022-07-01", "2022-07-05", "2022-07-06", "2022-07-07"], utc=True)
    a = pd.DataFrame({"event_time": t[:3], "rate_pct": [1.72, 1.79, 1.80]})
    b = pd.DataFrame({"event_time": t[1:], "rate_pct": [1.80, 1.83, 1.9]})
    c = recon.compare_rate_series(a, b)
    assert (c["common_days"], c["only_a"], c["only_b"], c["equal_exact"], c["within_1bp"]) == (2, 1, 1, 0, 1)
    assert c["max_abs_diff_bp"] == pytest.approx(3.0)
    assert c["largest_differences"][0] == {"day": "2022-07-06", "a": 1.8, "b": 1.83, "diff_bp": pytest.approx(-3.0)}


def test_reconcile_rates_synthetic(built) -> None:
    canon, _, st = built
    rep = recon.reconcile_rates(st)
    assert rep is not None and rep["gate"] is False
    p = rep["pairs"]["fred_cmt_vs_treasury_par/3M"]
    # FRED 3M has 07-01, 07-05, 07-07; par has 07-01, 07-05: equal on both common days
    assert (p["common_days"], p["within_1bp"], p["only_a"], p["only_b"]) == (2, 2, 1, 0)
    y = rep["pairs"]["fred_cmt_vs_treasury_par/10Y"]
    assert y["common_days"] == 2 and y["max_abs_diff_bp"] == 0.0
    assert "fred_tbill_vs_treasury_bill_bdr/4W" not in rep["pairs"]   # no DTB4WK file in the fixture
    assert "headline_3m_2022h2" not in rep                             # no historicaldata.net rows


def test_reconcile_rates_absent(tmp_path: Path) -> None:
    assert recon.reconcile_rates(Store(tmp_path)) is None


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    if not ms:
        pytest.skip("no manifest")
    m = max(ms, key=lambda x: x["created_at"])
    if ing.FRED_SOURCE not in m["sources"]:
        pytest.skip("newest manifest predates the FRED / Treasury rate sources")
    return m


WS_ROWS = {**{f"RATES.USD.CMT.{t}": 3875 for t in ("1M", "3M", "6M", "1Y", "2Y", "5Y", "10Y", "30Y")},
           **{f"RATES.USD.TBILL.{t}": 3875 for t in ("4W", "3M", "6M", "1Y")},
           "RATES.USD.EFFR": 3892, "RATES.USD.DFF": 5660, "RATES.USD.SOFR": 1809,
           "RATES.USD.PAR.3M": 3875, "RATES.USD.PAR.1.5M": 92, "RATES.USD.PAR.4M": 673, "RATES.USD.PAR.2M": 1675,
           "RATES.USD.BILL.13W.BDR": 3875, "RATES.USD.BILL.6W.CE": 92}


def test_workspace_counts_and_delays(manifest: dict) -> None:
    rows = manifest["tables"][TABLE]["rows_by_instrument"]
    for iid, n in WS_ROWS.items():
        assert rows[iid] == n, iid
    srcs = manifest["sources"]
    assert (srcs[ing.FRED_SOURCE]["rows"], srcs[ing.PAR_SOURCE]["rows"], srcs[ing.BILL_SOURCE]["rows"]) == (57_861, 45_065, 35_880)
    assert all(srcs[s]["kind"] == "ASSUMED" for s in (ing.FRED_SOURCE, ing.PAR_SOURCE, ing.BILL_SOURCE))
    assert srcs[ing.PAR_SOURCE]["delay_seconds"]["min"] == 79_200 and srcs[ing.PAR_SOURCE]["delay_seconds"]["max"] == 82_800
    assert srcs[ing.FRED_SOURCE]["delay_seconds"]["min"] >= 159_300      # never before the next business day 16:15 ET
    for s in (ing.FRED_SOURCE, ing.PAR_SOURCE, ing.BILL_SOURCE):
        assert s not in manifest["quarantine"]["by_source"]
    assert sum(k.startswith("fred/") and k.endswith(".csv") for k in manifest["raw_files"]) == 15


def test_workspace_recon(canonical_root: Path, manifest: dict) -> None:
    rep = json.loads((canonical_root.parent / "snapshots" / f"{manifest['snapshot_id']}.recon.json").read_text())
    r = rep["informational"]["rates_fred_treasury_historicaldata"]
    h = r["headline_3m_2022h2"]
    assert h["days_all_three"] == 125 and h["days_all_within_1bp"] == 125 and h["window"] == ["2022-07-01", "2022-12-30"]
    assert all(p["within_1bp"] == p["common_days"] > 100 for p in r["pairs"].values())
    assert not rep["unexplained"]


def test_workspace_values(store: Store, manifest: dict) -> None:
    r = store.as_of("2020-04-01T00:00:00Z", ["RATES.USD.TBILL.1Y", "RATES.USD.SOFR"], ["rate_pct", "basis"], table=TABLE)
    assert np.isfinite(r["rate_pct"]).all() and set(r["basis"]) == {"discount", "overnight"}
    assert r["event_time"].max() < pd.Timestamp("2020-04-01T00:00:00Z")
