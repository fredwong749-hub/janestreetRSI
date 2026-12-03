"""Completeness report (Rubric A5): expected-vs-actual bar counts, explained vs unexplained."""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import pytest

from src.etl.sessions import get_session
from src.validate import completeness as C


def T(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz="UTC")


def grid_bars(inst: str, days: list[str]) -> pd.DataFrame:
    ts = pd.DatetimeIndex([], tz="UTC")
    for d in days:
        ts = ts.append(get_session(inst, d).minute_grid())
    return pd.DataFrame({"ts": ts})


def test_complete_data_has_no_gaps():
    bars = grid_bars("SPX", ["2024-11-27", "2024-11-29", "2024-12-02"])
    rep = C.completeness_report(bars, "SPX", "2024-11-27", "2024-12-02")
    s = rep.summary()
    assert s["expected_bars"] == 391 + 211 + 391 and s["missing_bars"] == 0
    assert s["pass_missing_frac"] and rep.gaps.empty
    assert rep.explained_days["exchange_holiday_weekday"] == [dt.date(2024, 11, 28)]
    assert rep.explained_days["nyse_early_close"] == [dt.date(2024, 11, 29)]
    assert rep.missing_minutes().empty
    assert rep.top_unexplained_gaps().empty


def test_missing_minutes_listed_and_classified():
    bars = grid_bars("ES_c0", ["2024-06-04", "2024-06-05"])
    drop = pd.date_range(T("2024-06-04 14:00"), periods=5, freq="1min")   # RTH (10:00 ET)
    drop2 = pd.date_range(T("2024-06-04 23:00"), periods=3, freq="1min")  # ETH (18:00 CT)
    bars = bars[~bars["ts"].isin(drop.append(drop2))]
    # A5 gate = RTH only: 390 expected per day, the ETH gap is not counted
    rep = C.completeness_report(bars, "ES_c0", "2024-06-04", "2024-06-05")
    assert rep.phase == "rth" and rep.expected == 2 * 390
    assert rep.missing == 5 and rep.missing_unexplained == 5
    assert rep.bars_outside_session == 0
    assert rep.bars_by_phase == {"eth": 2 * 990 - 3, "rth": 2 * 390 - 5}
    g = rep.gaps
    assert list(g["n_missing"]) == [5] and list(g["trade_date"]) == [dt.date(2024, 6, 4)]
    assert g["gap_start"].iloc[0] == T("2024-06-04 14:00") and \
        g["gap_end"].iloc[0] == T("2024-06-04 14:05")
    assert list(rep.missing_minutes()) == list(drop)
    assert list(rep.unexplained_days_over_threshold().index) == [dt.date(2024, 6, 4)]
    # ETH reported separately (information); the 2024-06-04 23:00 UTC gap belongs to trade
    # date 06-05 but its UTC date 06-04 is vendor-degraded -> explained
    eth = C.completeness_report(bars, "ES_c0", "2024-06-04", "2024-06-05", phase="eth",
                                degraded_utc_dates={dt.date(2024, 6, 4)})
    assert eth.expected == 2 * 990 and eth.missing == 3 and eth.missing_unexplained == 0
    assert list(eth.gaps["reason"]) == ["explained:degraded_source"]
    assert list(eth.gaps["trade_date"]) == [dt.date(2024, 6, 5)]
    assert list(eth.missing_minutes(explained=True)) == list(drop2)
    both = C.completeness_report(bars, "ES_c0", "2024-06-04", "2024-06-05", phase="all")
    assert both.expected == 2 * 1380 and both.missing == 8
    assert list(both.gaps["n_missing"]) == [5, 3]
    over = both.days_over_threshold()
    assert list(over.index) == [dt.date(2024, 6, 4), dt.date(2024, 6, 5)]
    py = both.per_year()
    assert int(py.loc[2024, "missing"]) == 8 and int(py.loc[2024, "days_over_thr"]) == 2
    with pytest.raises(ValueError):
        C.completeness_report(bars, "ES_c0", "2024-06-04", "2024-06-05", phase="xyz")


def test_session_phase_column_is_used():
    bars = grid_bars("ES", ["2024-06-04"])
    bars["session_phase"] = "eth"          # a table that says nothing is RTH
    rep = C.completeness_report(bars, "ES", "2024-06-04", "2024-06-04")
    assert rep.missing == 390 and rep.zero_bar_days() == [dt.date(2024, 6, 4)]
    assert rep.summary()["zero_bar_days_unexplained"] == ["2024-06-04"]


def test_explained_gap_days_are_classified():
    # trade date 2014-06-12 lies in a Databento GLBX.MDP3 outage: zero bars, explained with a
    # reason and a source by sessions.explained_gaps (without the vendor-condition file)
    bars = grid_bars("ES_c0", ["2014-06-11", "2014-06-16"])
    rep = C.completeness_report(bars, "ES_c0", "2014-06-11", "2014-06-16")
    assert rep.zero_bar_days() == [dt.date(2014, 6, 12), dt.date(2014, 6, 13)]
    assert rep.zero_bar_days(explained=False) == []
    assert set(rep.gaps["reason"]) == {"explained:vendor_data_unavailable"}
    assert rep.missing_unexplained == 0
    assert rep.explained_days["explained_gaps:vendor_outage"] == [
        dt.date(2014, 6, 12), dt.date(2014, 6, 13)]
    raw = C.completeness_report(bars, "ES_c0", "2014-06-11", "2014-06-16",
                                use_explained_gaps=False)
    assert raw.missing_unexplained == 2 * 390
    # a US-holiday morning is booked to the next trade date and listed
    hol = C.completeness_report(grid_bars("ES", ["2013-01-22"]), "ES", "2013-01-18",
                                "2013-01-22", phase="all")
    assert hol.explained_days["us_holiday_booked_to_next_trade_date"] == [dt.date(2013, 1, 21)]
    assert hol.explained_days["explained_gaps:no_session"] == [dt.date(2013, 1, 21)]


def test_bars_outside_session_and_on_holidays_counted():
    bars = grid_bars("SPX", ["2024-11-27"])
    extra = pd.DataFrame({"ts": [T("2024-11-27 21:05"),            # 16:05 ET: post_close print
                                 T("2024-11-28 15:00")]})          # Thanksgiving: closed
    rep = C.completeness_report(pd.concat([bars, extra]), "SPX", "2024-11-27", "2024-11-29")
    assert rep.bars_outside_session == 1
    assert rep.bars_by_phase == {"closed": 1, "post_close": 1, "rth": 391}
    assert rep.bars_on_non_trading_days == [dt.date(2024, 11, 28)]
    # 11-29 has no bars at all -> whole day missing, unexplained
    assert rep.per_day.loc[dt.date(2024, 11, 29), "missing_unexplained"] == 211
    assert rep.summary()["days_with_zero_bars"] == 1


def test_index_input_and_naive_rejected():
    bars = grid_bars("SPX", ["2024-06-04"]).set_index("ts")
    assert C.completeness_report(bars, "SPX", "2024-06-04", "2024-06-04").missing == 0
    with pytest.raises(ValueError):
        C.completeness_report(pd.DataFrame({"ts": [pd.Timestamp("2024-06-04 14:00")]}),
                              "SPX", "2024-06-04", "2024-06-04")
    empty = C.completeness_report(bars, "SPX", "2024-06-08", "2024-06-09")  # weekend
    assert empty.expected == 0 and empty.missing_frac == 0.0


def test_five_minute_completeness():
    bars = grid_bars("SPX", ["2024-06-04"])
    b5 = bars[bars["ts"].dt.minute % 5 == 0]
    b5 = b5[b5["ts"] < T("2024-06-04 20:00")]
    rep = C.completeness_report(b5, "SPX", "2024-06-04", "2024-06-04", "5m")
    assert rep.expected == 78 and rep.missing == 0


def test_loaders_and_cli(tmp_path, monkeypatch, capsys):
    spx = tmp_path / "spx.txt"
    spx.write_text("datetime,open,high,low,close\n"
                   "2024-06-04 08:30:00,1,2,0.5,1.5\n2024-06-04 08:31:00,1.5,2,1,1.2\n")
    df = C.load_spx_1m(spx)
    assert list(df["ts"]) == [T("2024-06-04 13:30"), T("2024-06-04 13:31")]
    es = tmp_path / "es.parquet"
    pd.DataFrame({"close": [1.0, 2.0]},
                 index=pd.DatetimeIndex([T("2024-06-04 14:00"), T("2024-06-04 14:01")],
                                        name="ts_event")).to_parquet(es)
    assert len(C.load_es_1m(es, columns=("ts_event", "close"))) == 2
    assert len(C.load_es_1m(es, columns=("close",))) == 2
    cond = tmp_path / "cond.json"
    cond.write_text(json.dumps({"GLBX.MDP3": {"non_available_days": ["2024-06-04"]}}))
    assert C.load_degraded_days("GLBX.MDP3", cond) == {dt.date(2024, 6, 4)}
    assert C.load_degraded_days("XCBF.PITCH", cond) == set()

    monkeypatch.setattr(C, "load_spx_1m", lambda: df)
    es_df = C.load_es_1m(es)
    monkeypatch.setattr(C, "load_es_1m", lambda: es_df)
    monkeypatch.setattr(C, "load_degraded_days", lambda ds: {dt.date(2024, 6, 4)})
    assert C.main(["--source", "spx", "--start", "2024-06-04", "--end", "2024-06-04",
                   "--out", str(tmp_path / "out")]) == 0
    assert C.main(["--source", "es", "--start", "2024-06-04", "--end", "2024-06-04"]) == 0
    out = capsys.readouterr().out
    assert "per year" in out and "top unexplained gaps" in out
    assert (tmp_path / "out" / "completeness_SPX_rth_1m_2024-06-04_2024-06-04_summary.json").exists()


@pytest.mark.skipif(not C.SPX_TXT.exists(), reason="raw SPX file not available")
def test_raw_spx_completeness_smoke():
    rep = C.completeness_report(C.load_spx_1m(), "SPX", "2024-01-02", "2024-12-31")
    s = rep.summary()
    assert s["trade_days"] == 252 and s["days_with_zero_bars"] == 0
    assert s["bars_on_non_trading_days"] == []
    assert s["missing_frac"] <= 0.001
