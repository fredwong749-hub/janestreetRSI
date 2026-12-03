"""INFRA-A-000018: Shiller monthly S&P data (two vintages) -> ``fundamentals_monthly``; SSGA SPY distributions ->
``corporate_actions``, behind ``Store.as_of``.

Unit level (tiny synthetic CSVs; the Yale workbook only when the raw store is on the machine): the month-label parser
(``2009.1`` = October), the readers' header checks, scope, every quarantine reason, the ASSUMED point-in-time rules
(Shiller: a whole vintage is known the day after its save date; SPY: ex-date 00:00 UTC), the public cutoff, and the
A10 helpers (trailing sums, T-bill conversion, monthly comparison, the parity-forward r - q on a synthetic chain).
Workspace layer (skipped when the newest manifest predates the sources): counts, delays and the recon block.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.store import Store
from src.etl import ingest as ing
from src.validate import recon

FAR = "2199-01-01T00:00:00Z"

SHILLER_HEADER = "date_yyyymm,sp_comp_price_P,dividend_D,earnings_E,cpi,date_fraction,gs10_pct\n"
#: row 0 out of scope; 2009-03 blank D/E (kept, null); 2009-04 P = 0; 2009-05 CPI blank; 2009-13 bad month;
#: second 2009-02 duplicate
SHILLER_CSV = (SHILLER_HEADER
               + "2008-12,900.0,28.0,15.0,210.0,2008.958,2.4\n"
               + "2009-01,865.58,28.01,12.2,211.143,2009.042,2.52\n"
               + "2009-02,805.23,27.0,10.0,212.0,2009.125,2.87\n"
               + "2009-03,757.13,,,212.7,2009.208,2.82\n"
               + "2009-04,0,26.0,8.0,213.2,2009.292,2.93\n"
               + "2009-05,900.0,25.5,7.5,,2009.375,3.29\n"
               + "2009-13,900.0,25.5,7.5,214.0,2009.375,3.29\n"
               + "2009-02,806.0,27.0,10.0,212.0,2009.125,2.87\n")

SSGA_HEADER = ("FUND NAME,TICKER,CUSIP,EX-DATE,RECORD DATE,PAYABLE DATE,DIVIDEND ($),SHORT TERM CAPITAL GAIN ($),"
               "LONG TERM CAPITAL GAIN ($),FREQUENCY\n")
SSGA_ROWS = [
    "SPDR Bill ETF,BIL,78468R663,06/02/2025,06/02/2025,06/05/2025,0.316408,,,Monthly",   # other ticker: ignored
    "SPDR S&P 500 ETF Trust,SPY,78462F103,06/20/2025,06/20/2025,07/31/2025,1.761117,,,Quarterly",
    "SPDR S&P 500 ETF Trust,SPY,78462F103,12/20/2024,12/20/2024,01/31/2025,1.965548,0.000000,0.000000,Quarterly",
    "SPDR S&P 500 ETF Trust,SPY,78462F103,12/20/2024,12/20/2024,01/31/2025,1.965548,,,Quarterly",       # duplicate
    "SPDR S&P 500 ETF Trust,SPY,78462F103,09/20/2024,09/20/2024,10/31/2024,abc,,,Quarterly",           # non-numeric
    "SPDR S&P 500 ETF Trust,SPY,78462F103,06/21/2024,06/21/2024,07/31/2024,-1.0,,,Quarterly",          # negative
    "SPDR S&P 500 ETF Trust,SPY,78462F103,03/15/2024,03/18/2024,03/01/2024,1.59,,,Quarterly",          # ex > payable
    "SPDR S&P 500 ETF Trust,SPY,78462F103,13/40/2023,12/19/2023,01/31/2024,1.90,,,Quarterly",          # bad ex-date
    "SPDR S&P 500 ETF Trust,SPY,78462F103,09/15/2023,09/18/2023,10/31/2023,1.58,0.10,,Quarterly",
    "SPDR S&P 500 ETF Trust,SPY,78462F103,12/19/2008,12/23/2008,01/30/2009,0.69,,,Quarterly",          # before scope
]


def make_raw(root: Path, shiller: str | None = SHILLER_CSV, ssga: list[str] | None = None) -> Path:
    raw = root / "raw"
    (raw / "shiller").mkdir(parents=True)
    (raw / "ssga").mkdir(parents=True)
    if shiller is not None:
        (raw / ing.SHILLER_NOMINAL_FILE).write_text(shiller)
    rows = SSGA_ROWS if ssga is None else ssga
    (raw / ing.SSGA_FILE).write_text(SSGA_HEADER + "\n".join(rows) + "\n")
    return raw


@pytest.fixture()
def built(tmp_path: Path) -> tuple[Path, list[pd.DataFrame], Store]:
    raw = make_raw(tmp_path)
    canon = tmp_path / "canonical"
    canon.mkdir()
    q: list[pd.DataFrame] = []
    assert ing.build_shiller(raw, canon, q) == 3
    assert ing.build_corporate_actions(raw, canon, q) == 3
    return canon, q, Store(canon)


# ---------------------------------------------------------------- parsing
@pytest.mark.parametrize("label,expect", [
    ("2009-01", (2009, 1)), ("2009-10", (2009, 10)), ("2009.01", (2009, 1)), ("2009.1", (2009, 10)),
    ("2009.10", (2009, 10)), (2009.1, (2009, 10)), (2009.12, (2009, 12)), ("1871.01", (1871, 1)),
    ("2009-13", None), ("2009.13", None), ("2009.00", None), ("abc", None), ("", None), ("nan", None),
])
def test_shiller_month(label, expect) -> None:
    assert ing.shiller_month(label) == expect


def test_month_end_and_vintage_availability() -> None:
    assert ing.month_end(2024, 2) == pd.Timestamp("2024-02-29T00:00Z")
    assert ing.month_end(2023, 12) == pd.Timestamp("2023-12-31T00:00Z")
    assert ing.shiller_available_ts(dt.date(2023, 9, 17)) == pd.Timestamp("2023-09-18T00:00Z")
    assert {s: v[0] for s, v in ing.SHILLER_VINTAGES.items()} == {
        ing.SHILLER_NOMINAL_SOURCE: "SHILLER.SP500", ing.SHILLER_YALE_SOURCE: "SHILLER.SP500@2023-09"}


def test_num_cells() -> None:
    v, text = ing._num_cells([1.5, "2.5", "", "NA", " ", "x", 3])
    assert np.allclose(v[[0, 1, 6]], [1.5, 2.5, 3.0]) and np.isnan(v[[2, 3, 4, 5]]).all() and text == 1


def test_readers_refuse_unexpected_headers(tmp_path: Path) -> None:
    raw = make_raw(tmp_path, shiller="date,P,D\n2009-01,1,2\n")
    with pytest.raises(ValueError, match="unexpected header"):
        ing.build_shiller(raw, tmp_path, [])
    (raw / ing.SSGA_FILE).write_text("TICKER,EX-DATE\nSPY,01/01/2020\n")
    with pytest.raises(ValueError, match="unexpected header"):
        ing.build_corporate_actions(raw, tmp_path, [])


def test_absent_sources_are_marked(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    assert ing.build_shiller(tmp_path / "raw", tmp_path, []) == 0
    assert ing.build_corporate_actions(tmp_path / "raw", tmp_path, []) == 0
    assert all(ing.READER_NOTES[s] == {"present": False}
               for s in (ing.SHILLER_NOMINAL_SOURCE, ing.SHILLER_YALE_SOURCE, ing.SSGA_SOURCE))


# ---------------------------------------------------------------- Shiller rows, quarantine, PIT
def test_shiller_rows_and_quarantine(built) -> None:
    _canon, q, st = built
    df = st.as_of(FAR, ["SHILLER.SP500"], None, table=ing.FUND_TABLE)
    assert list(df["observation_month"]) == ["2009-01", "2009-02", "2009-03"]   # 2008-12 out of scope
    blank = df[df["observation_month"] == "2009-03"].iloc[0]
    assert np.isnan(blank["dividend_d"]) and np.isnan(blank["earnings_e"]) and blank["price_p"] == pytest.approx(757.13)
    jan = df.iloc[0]
    assert (jan["dividend_d"], jan["long_rate"], jan["vintage"]) == (pytest.approx(28.01), pytest.approx(2.52), "2026-10")
    assert jan["vintage_date"] == dt.date(2026, 10, 5) and np.isnan(jan["cape"])
    qq = pd.concat(q)
    qs = qq[qq["source"] == ing.SHILLER_NOMINAL_SOURCE]
    assert sorted(qs["reason"]) == ["duplicate_month", "nonpositive_cpi", "nonpositive_price", "unparsable_date"]
    assert set(qs["table"]) == {ing.FUND_TABLE}
    assert qs.loc[qs["reason"] == "duplicate_month", "raw_row_ref"].item() == f"{ing.SHILLER_NOMINAL_FILE}#row=7"
    note = ing.READER_NOTES[ing.SHILLER_NOMINAL_SOURCE]
    assert (note["rows_raw"], note["rows_before_scope"], note["rows_kept"], note["rows_quarantined"]) == (8, 1, 3, 4)
    assert note["last_month_with_dividend"] == "2009-02"


def test_shiller_point_in_time(built) -> None:
    _canon, _q, st = built
    df = st.as_of(FAR, ["SHILLER.SP500"], None, table=ing.FUND_TABLE)
    assert (df["event_time"] == pd.to_datetime(["2009-01-31T00:00Z", "2009-02-28T00:00Z", "2009-03-31T00:00Z"])).all()
    vis = pd.Timestamp("2026-10-06T00:00Z")
    assert (df["available_ts"] == vis).all() and (df["knowledge_from"] == df["available_ts"]).all()
    assert (df["valid_from"] == df["event_time"]).all()
    # a vintage is invisible before its publication, whatever the observation month
    assert st.as_of("2025-06-30T23:59:59Z", ["SHILLER.SP500"], None, table=ing.FUND_TABLE).empty
    assert st.as_of(vis - pd.Timedelta(microseconds=1), ["SHILLER.SP500"], None, table=ing.FUND_TABLE).empty
    assert len(st.as_of(vis, ["SHILLER.SP500"], None, table=ing.FUND_TABLE)) == 3


def test_shiller_public_cutoff(tmp_path: Path) -> None:
    raw = make_raw(tmp_path, shiller=SHILLER_HEADER + "2025-06,6029.9,77.35,222.5,322.5,2025.458,4.38\n"
                                                      "2025-07,6200.0,77.8,224.0,323.0,2025.542,4.39\n")
    with pytest.raises(ValueError, match="after the public cutoff"):
        ing.build_shiller(raw, tmp_path, [])


YALE = ing.DEFAULT_RAW / ing.SHILLER_YALE_FILE


@pytest.mark.skipif(not YALE.is_file(), reason="Yale workbook not on this machine")
def test_yale_workbook(tmp_path: Path) -> None:
    f, nulled = ing.read_shiller_xls(YALE)
    assert len(f) == 1833 and nulled == 0
    assert f["label"].iloc[0] == "1871.01" and f["label"].iloc[-1] == "2023.09"
    oct09 = f[f["label"] == "2009.10"].iloc[0]          # 2009.1 in the sheet = October
    assert oct09["price_p"] == pytest.approx(1067.66) and oct09["cape"] == pytest.approx(19.358008443486845)
    assert ing.shiller_month(oct09["label"]) == (2009, 10)
    raw = tmp_path / "raw"
    (raw / "shiller").mkdir(parents=True)
    (raw / ing.SHILLER_YALE_FILE).symlink_to(YALE)
    q: list[pd.DataFrame] = []
    assert ing.build_shiller(raw, tmp_path, q) == 177 and not q
    st = Store(tmp_path)
    df = st.as_of(FAR, ["SHILLER.SP500@2023-09"], None, table=ing.FUND_TABLE)
    assert df["observation_month"].iloc[0] == "2009-01" and df["observation_month"].iloc[-1] == "2023-09"
    # the vintage's last month ends after the save date: available_ts is clamped up to its event_time
    last = df.iloc[-1]
    assert last["event_time"] == last["available_ts"] == pd.Timestamp("2023-09-30T00:00Z")
    assert (df["available_ts"].iloc[:-1] == pd.Timestamp("2023-09-18T00:00Z")).all()
    assert st.as_of("2023-09-17T23:59:59Z", ["SHILLER.SP500@2023-09"], None, table=ing.FUND_TABLE).empty
    assert len(st.as_of("2023-09-18T00:00Z", ["SHILLER.SP500@2023-09"], None, table=ing.FUND_TABLE)) == 176
    assert df["dividend_d"].notna().sum() == 174 and df["cape"].notna().all()


# ---------------------------------------------------------------- SSGA rows, quarantine, PIT
def test_corporate_actions_rows(built) -> None:
    _canon, q, st = built
    df = st.as_of(FAR, None, None, table=ing.CORP_TABLE)
    assert set(df["instrument_id"]) == {"ETF.SPY"} and len(df) == 3
    assert [str(x) for x in df["ex_date"]] == ["2023-09-15", "2024-12-20", "2025-06-20"]
    last = df.iloc[-1]
    assert (last["amount"], last["ticker"], last["cusip"], last["action_type"], last["frequency"]) == (
        pytest.approx(1.761117), "SPY", "78462F103", "cash_dividend", "Quarterly")
    assert str(last["payable_date"]) == "2025-07-31" and str(last["record_date"]) == "2025-06-20"
    assert np.isnan(last["st_capital_gain"]) and pd.isna(last["declaration_date"])
    assert df.iloc[0]["st_capital_gain"] == pytest.approx(0.10) and np.isnan(df.iloc[0]["lt_capital_gain"])
    assert df.iloc[1]["st_capital_gain"] == 0.0
    qs = pd.concat(q)
    qs = qs[qs["source"] == ing.SSGA_SOURCE]
    assert sorted(qs["reason"]) == ["duplicate_ex_date", "ex_after_payable", "negative_amount", "nonnumeric_amount",
                                    "unparsable_date"]
    assert qs.loc[qs["reason"] == "unparsable_date", "event_time"].item() == ing.UNPARSABLE_EVENT_TIME
    assert qs.loc[qs["reason"] == "duplicate_ex_date", "raw_row_ref"].item() == f"{ing.SSGA_FILE}#row=3"
    note = ing.READER_NOTES[ing.SSGA_SOURCE]
    assert (note["rows_raw"], note["rows_of_stored_tickers"], note["rows_before_scope"], note["rows_kept"]) == (10, 9, 1, 3)
    assert note["instruments"]["ETF.SPY"]["rows_with_capital_gain"] == 1


def test_corporate_actions_point_in_time(built) -> None:
    _canon, _q, st = built
    df = st.as_of(FAR, ["ETF.SPY"], None, table=ing.CORP_TABLE)
    assert (df["event_time"] == pd.to_datetime(df["ex_date"].astype(str)).dt.tz_localize("UTC")).all()
    assert (df["available_ts"] == df["event_time"]).all() and (df["knowledge_from"] == df["event_time"]).all()
    ex = pd.Timestamp("2024-12-20T00:00Z")
    before = st.as_of(ex - pd.Timedelta(microseconds=1), ["ETF.SPY"], ["ex_date", "amount"], table=ing.CORP_TABLE)
    at = st.as_of(ex, ["ETF.SPY"], ["ex_date", "amount"], table=ing.CORP_TABLE)
    assert len(before) == 1 and len(at) == 2 and at["event_time"].max() == ex


def test_corporate_actions_public_cutoff(tmp_path: Path) -> None:
    raw = make_raw(tmp_path, ssga=["SPDR S&P 500 ETF Trust,SPY,78462F103,09/19/2025,09/19/2025,10/31/2025,1.83,,,Quarterly"])
    with pytest.raises(ValueError, match="after the public cutoff"):
        ing.build_corporate_actions(raw, tmp_path, [])


def test_sources_registered() -> None:
    for s, table in ((ing.SHILLER_NOMINAL_SOURCE, ing.FUND_TABLE), (ing.SHILLER_YALE_SOURCE, ing.FUND_TABLE),
                     (ing.SSGA_SOURCE, ing.CORP_TABLE)):
        spec = ing.SOURCES[s]
        assert spec.table == table and spec.kind == "ASSUMED" and spec.note
    # the workbook's forward 10-year return columns (Q..V) are never read
    assert max(j for j, _, _ in ing.SHILLER_XLS_COLUMNS) == 16


# ---------------------------------------------------------------- A10 helpers
def test_trailing_sum() -> None:
    ex = pd.Series(pd.to_datetime(["2020-03-20", "2020-06-19", "2020-09-18", "2020-12-18", "2021-03-19"]))
    am = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    ends = pd.Series(pd.to_datetime(["2020-12-31", "2021-03-19", "2021-03-18", "2019-12-31"]))
    # (end - 365 d, end]: 2021-03-19 - 365 d = 2020-03-19, so the 2020-03-20 ex-date (364 days earlier) is inside
    assert list(recon.trailing_sum(ex, am, ends)) == [10.0, 15.0, 10.0, 0.0]


def test_tbill_discount_to_cc() -> None:
    r = recon.tbill_discount_to_cc(np.array([5.0, 0.0]))
    assert r[1] == 0.0
    assert r[0] == pytest.approx(-math.log(1 - 0.05 * 91 / 360) / (91 / 365))
    assert 0.0505 < r[0] < 0.0515      # continuous act/365 is above the act/360 discount rate


def test_compare_monthly() -> None:
    a = pd.Series([1.0, 2.0, 3.0], index=["2020-01", "2020-02", "2020-03"])
    b = pd.Series([1.0005, 2.01, np.nan, 9.0], index=["2020-01", "2020-02", "2020-03", "2020-04"])
    rel = recon.compare_monthly(a, b, 0.001, "rel")
    assert (rel["common_months"], rel["within_tol"], rel["first"], rel["last"]) == (2, 1, "2020-01", "2020-02")
    bp = recon.compare_monthly(a, b, 1.0, "bp")              # percent inputs: 0.05 bp and 1 bp
    assert bp["within_tol"] == 2 and bp["max_abs_diff"] == pytest.approx(1.0)
    dec = recon.compare_monthly(pd.Series([0.02], index=["2020-01"]), pd.Series([0.0225], index=["2020-01"]), 25.0,
                                "bp_decimal")
    assert dec["within_tol"] == 1 and dec["mean_diff"] == pytest.approx(-25.0)
    assert recon.compare_monthly(a, pd.Series(dtype=float), 1.0, "rel")["common_months"] == 0


def _synthetic_chain(root: Path, F: float, DF: float, S: float) -> tuple[str, str]:
    """SPX AM monthly chain on 2015-01-30 for the 2015-02-20 expiry with C - P = DF (F - K) exactly."""
    exp = ing.spx_monthly_expiration(2015, 2)
    day = pd.Timestamp("2015-01-30T00:00Z")
    rows = []
    for j, k in enumerate(np.arange(F - 60, F + 61, 5.0)):
        put = 30.0 + max(k - F, 0.0)
        call = put + DF * (F - k)
        for cp, m in (("C", call), ("P", put)):
            rows.append({"iid": ing.option_instrument_id("SPX", exp, cp, int(round(k * 1000))), "cp": cp, "k": k,
                         "bid": m - 0.5, "ask": m + 0.5, "seq": len(rows)})
    r = pd.DataFrame(rows)
    ev = pd.Series([day] * len(r), dtype="datetime64[us, UTC]")
    out = ing._contract_frame(r["iid"], ev, ev + pd.Timedelta(seconds=86_401), ing.ODX_SOURCE, r["seq"].to_numpy())
    out["bid"], out["ask"], out["strike"], out["cp_flag"] = r["bid"], r["ask"], r["k"], r["cp"]
    out["underlying_close"] = S
    out["option_root"], out["expiry_date"] = "SPX", exp
    ing.write_partitions(out, "options_eod", root)
    return str(exp), "2015-01-30"


def test_implied_rq_month_ends(tmp_path: Path) -> None:
    F, DF, S = 2003.0, 0.9995, 1995.0
    exp, day = _synthetic_chain(tmp_path, F, DF, S)
    imp = recon.implied_rq_month_ends(Store(tmp_path), ["2015-01", "2015-02"])
    assert len(imp) == 1                                    # no chain in February
    row = imp.iloc[0]
    assert (row["month"], row["chain_date"], row["expiry"], row["dte"]) == ("2015-01", day, exp, 21)
    tau = (21 - 6.5 / 24) / 365
    assert row["F"] == pytest.approx(F, abs=1e-6) and row["rq"] == pytest.approx(math.log(F / S) / tau, abs=1e-9)


def test_reconcile_dividends_synthetic(built) -> None:
    _canon, _q, st = built
    rep = recon.reconcile_dividends(st)
    assert rep is not None and rep["gate"] is False
    assert set(rep["pairs"]) == {"spy_ttm_yield_vs_shiller"}   # no Yale rows, bars, rates or chain in the fixture
    p = rep["pairs"]["spy_ttm_yield_vs_shiller"]
    assert p["common_months"] == 0                            # the fixture's Shiller months (2009) are before 2010-01


def test_reconcile_dividends_absent(tmp_path: Path) -> None:
    assert recon.reconcile_dividends(Store(tmp_path)) is None


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    if not ms:
        pytest.skip("no manifest")
    m = max(ms, key=lambda x: x["created_at"])
    if ing.SSGA_SOURCE not in m["sources"]:
        pytest.skip("newest manifest predates the Shiller / SSGA sources")
    return m


def test_workspace_counts_and_delays(manifest: dict) -> None:
    assert manifest["tables"][ing.FUND_TABLE]["rows_by_instrument"] == {"SHILLER.SP500": 198, "SHILLER.SP500@2023-09": 177}
    assert manifest["tables"][ing.CORP_TABLE]["rows_by_instrument"] == {"ETF.SPY": 66}
    srcs = manifest["sources"]
    assert all(srcs[s]["kind"] == "ASSUMED" for s in (ing.SHILLER_NOMINAL_SOURCE, ing.SHILLER_YALE_SOURCE, ing.SSGA_SOURCE))
    assert srcs[ing.SSGA_SOURCE]["delay_seconds"]["max"] == 0.0
    assert srcs[ing.SHILLER_YALE_SOURCE]["delay_seconds"]["min"] == 0.0     # the clamped 2023-09 row
    for s in (ing.SHILLER_NOMINAL_SOURCE, ing.SHILLER_YALE_SOURCE, ing.SSGA_SOURCE):
        assert s not in manifest["quarantine"]["by_source"]
    assert {ing.SHILLER_NOMINAL_FILE, ing.SHILLER_YALE_FILE, ing.SSGA_FILE} <= set(manifest["raw_files"])


def test_workspace_recon(canonical_root: Path, manifest: dict) -> None:
    rep = json.loads((canonical_root.parent / "snapshots" / f"{manifest['snapshot_id']}.recon.json").read_text())
    r = rep["informational"]["dividends_shiller_spy_implied"]["pairs"]
    assert r["shiller_vintage_revision"]["dividend_d"]["common_months"] >= 160
    assert r["shiller_p_vs_spx_closes"]["common_months"] == 186 and r["shiller_p_vs_spx_closes"]["within_tol_rate"] > 0.95
    assert r["shiller_gs10_vs_fred_dgs10"]["within_tol_rate"] > 0.95
    assert r["spy_ttm_yield_vs_shiller"]["within_tol_rate"] > 0.95
    assert r["implied_q_vs_shiller"]["months_with_chain"] >= 150
    assert not rep["unexplained"]
