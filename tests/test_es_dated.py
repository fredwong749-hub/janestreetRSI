"""INFRA-A-000006: dated ES contracts (ES.F.<expiry>) behind Store.as_of.

Reader rule (outrights only, symbol -> expiry incl. the December year roll-over, spread exclusion), session
rules of a dated contract (front window, expiry-day truncation, March-2020 halts), Store visibility, the
expiry-Friday RTH coverage, the ES calendar helpers and the ES.c.0-vs-dated reconciliation pair."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from src.data import futures_calendar as fc
from src.data.store import Store
from src.etl import ingest as ing
from src.etl import sessions as S
from src.validate import recon

RAW = ing.DEFAULT_RAW
needs_raw = pytest.mark.skipif(not (RAW / "SHA256SUMS").exists(), reason="raw store not present")
REPO = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- symbol -> expiry (pure)
@pytest.mark.parametrize("symbol, day, expiry", [
    ("ESZ0", dt.date(2010, 6, 6), dt.date(2010, 12, 17)),     # first row of the file: Dec 2010
    ("ESZ0", dt.date(2010, 12, 17), dt.date(2010, 12, 17)),   # on its expiry day it is still Dec 2010
    ("ESZ0", dt.date(2010, 12, 20), dt.date(2020, 12, 18)),   # the Monday after: the digit rolls to Dec 2020
    ("ESH1", dt.date(2010, 6, 7), dt.date(2011, 3, 18)),      # year digit ahead of the current year
    ("ESM4", dt.date(2013, 3, 27), dt.date(2024, 6, 21)),     # hmm: 2014-06-20 expired? no -> 2014
    ("ESU8", dt.date(2017, 7, 13), dt.date(2018, 9, 21)),
    ("ESH0", dt.date(2019, 1, 11), dt.date(2020, 3, 20)),
    ("ESM6", dt.date(2025, 4, 23), dt.date(2026, 6, 18)),
])
def test_es_symbol_expiry(symbol: str, day: dt.date, expiry: dt.date) -> None:
    got = S.es_symbol_expiry(symbol, day)
    if (symbol, day) == ("ESM4", dt.date(2013, 3, 27)):
        expiry = dt.date(2014, 6, 20)  # 2014-06-20 >= 2013-03-27, so it is the 2014 contract
    assert got == expiry


@pytest.mark.parametrize("bad", ["ESH4-ESM4", "ESF4", "ES", "ESZ24", "NQZ4", "esz4"])
def test_es_symbol_rejects_spreads_and_non_quarterly(bad: str) -> None:
    with pytest.raises(ValueError):
        S.es_symbol_expiry(bad, dt.date(2024, 1, 2))


def test_es_calendar_helpers() -> None:
    assert S.es_quarterly_expiry(2024, 6) == dt.date(2024, 6, 21)
    assert S.es_quarterly_expiry(2015, 3) == dt.date(2015, 3, 20)
    assert S.es_previous_expiry(dt.date(2024, 3, 15)) == dt.date(2023, 12, 15)  # March -> previous December
    assert S.es_front_window(dt.date(2024, 6, 21)) == (dt.date(2024, 3, 15), dt.date(2024, 6, 21))
    assert S.es_next_expiry(dt.date(2024, 6, 21)) == dt.date(2024, 6, 21)      # held through its expiry Friday
    assert S.es_next_expiry(dt.date(2024, 6, 22)) == dt.date(2024, 9, 20)
    assert S.es_next_expiry(dt.date(2024, 12, 21)) == dt.date(2025, 3, 21)     # year roll
    assert S.es_expiries("2010-06-01", "2025-06-30") == S.es_expiries(dt.date(2010, 6, 1), dt.date(2025, 6, 30))
    assert len(S.es_expiries("2010-06-07", "2025-06-30")) == 61
    assert S.es_contract_expiry("ES.F.2024-06-21") == dt.date(2024, 6, 21)
    assert S.es_contract_expiry("ES.c.0") is None and S.es_contract_expiry("SPX") is None
    with pytest.raises(ValueError):
        S.es_contract_expiry("ES.F.2024-06-20")   # a Thursday, not an expiry
    with pytest.raises(ValueError):
        S.es_previous_expiry(dt.date(2024, 6, 20))
    assert fc.es_expiry(2020, 3) == dt.date(2020, 3, 20) and fc.es_contract_month(dt.date(2020, 3, 20)) == (2020, 3)
    assert fc.es_expiry_calendar("2010-06-01", "2010-12-31") == [dt.date(2010, 6, 18), dt.date(2010, 9, 17), dt.date(2010, 12, 17)]
    assert fc.es_last_trading_day("ES.F.2024-06-21") == dt.date(2024, 6, 21)
    assert fc.es_soq_time("ES.F.2024-06-21") == pd.Timestamp("2024-06-21 13:30", tz="UTC")   # 09:30 EDT
    assert fc.es_soq_time("ES.F.2024-12-20") == pd.Timestamp("2024-12-20 14:30", tz="UTC")   # 09:30 EST
    assert fc.es_vendor_front_contract("2024-06-21") == "ES.F.2024-06-21"
    assert fc.es_vendor_front_contract(dt.date(2024, 6, 24)) == "ES.F.2024-09-20"
    assert fc.es_symbol_contract("ESZ0", dt.date(2010, 6, 6)) == "ES.F.2010-12-17"
    assert fc.expiry_of("ES.F.2024-06-21") == dt.date(2024, 6, 21) and fc.expiry_of("VX.F.2020-04-15") == dt.date(2020, 4, 15)
    with pytest.raises(ValueError):
        fc.expiry_of("ES.c.0")
    with pytest.raises(ValueError):
        fc.es_last_trading_day("VX.F.2020-04-15")


# ---------------------------------------------------------------- reader rule on a synthetic table
def _table(rows: list[tuple[str, str, int]]) -> pa.Table:
    return pa.table({
        "symbol": pa.array([r[0] for r in rows], pa.large_string()),
        "ts_event": pa.array([pd.Timestamp(r[1], tz="UTC") for r in rows], pa.timestamp("ns", tz="UTC")),
        "instrument_id": pa.array([r[2] for r in rows], pa.uint32()),
    })


def test_es_fut_contracts_outright_rule_and_spread_exclusion() -> None:
    t = _table([
        ("ESZ0", "2010-06-06", 1), ("ESZ0", "2010-12-17", 1),            # Dec 2010
        ("ESZ0", "2011-01-03", 2), ("ESZ0", "2020-12-18", 2),            # Dec 2020: same symbol, new vendor id
        ("ESH1", "2010-06-07", 3),
        ("ESZ0-ESH1", "2010-06-07", 4), ("ESH1-ESM1", "2010-06-07", 5),  # calendar spreads: dropped
    ])
    keep, mapping, note = ing.es_fut_contracts(t["symbol"], t["ts_event"], t["instrument_id"])
    assert keep.tolist() == [True] * 5 + [False] * 2
    assert mapping == {1: "ES.F.2010-12-17", 2: "ES.F.2020-12-18", 3: "ES.F.2011-03-18"}
    assert note["rows_kept"] == 5 and note["rows_dropped"] == 2 and note["symbols_dropped"] == 2
    assert note["dropped_symbols_are_spreads"] and note["contracts"] == 3
    assert note["contract_symbols"]["ES.F.2020-12-18"] == "ESZ0" and note["contract_vendor_ids"]["ES.F.2020-12-18"] == 2


def test_es_fut_contracts_rejects_inconsistent_vendor_ids() -> None:
    # one vendor id whose rows resolve to two different contracts (Dec 2010 and Dec 2020)
    with pytest.raises(ValueError, match="spans two contracts"):
        ing.es_fut_contracts(*(_table([("ESZ0", "2010-06-06", 1), ("ESZ0", "2011-01-03", 1)])[c] for c in ("symbol", "ts_event", "instrument_id")))
    # two vendor ids for the same contract
    with pytest.raises(ValueError, match="two instrument_ids"):
        ing.es_fut_contracts(*(_table([("ESZ0", "2010-06-06", 1), ("ESZ0", "2010-06-07", 2)])[c] for c in ("symbol", "ts_event", "instrument_id")))
    # one vendor id with two symbols
    with pytest.raises(ValueError, match="more than one symbol"):
        ing.es_fut_contracts(*(_table([("ESZ0", "2010-06-06", 1), ("ESH1", "2010-06-07", 1)])[c] for c in ("symbol", "ts_event", "instrument_id")))


@needs_raw
def test_read_es_fut_daily_raw() -> None:
    df = ing.read_es_fut_daily(RAW)
    assert len(df) == 16129 and df["instrument_id"].nunique() == 65
    assert (df["event_time"] == df["event_time"].dt.normalize()).all()                          # UTC-day bars
    assert (df["available_ts"] - df["event_time"] == pd.Timedelta(days=1, seconds=1)).all()     # ASSUMED delay
    note = ing.READER_NOTES["databento.glbx.es_fut_ohlcv_1d"]
    assert note["rows_total"] == 28158 and note["rows_dropped"] == 28158 - 16129 and note["symbols_dropped"] == 150
    # every contract expired by the cutoff has its last daily row ON its expiry date (the SOQ day)
    last = df.groupby("instrument_id")["event_time"].max().dt.date
    for inst, d in last.items():
        e = fc.expiry_of(str(inst))
        if e <= dt.date(2025, 6, 30):
            assert d == e, (inst, d)
    assert df["source_seq"].is_monotonic_increasing and df["source_seq"].is_unique


# ---------------------------------------------------------------- session rules of a dated contract
def test_dated_contract_session_rules() -> None:
    inst = "ES.F.2024-06-21"
    assert S.is_known_instrument(inst) and S.get_session_rules(inst).instrument == inst
    # front window [2024-03-15, 2024-06-21): RTH expected like the venue; outside: 0
    assert S.expected_bar_count(inst, "2024-03-14", "1m") == 0        # deferred (second) month
    assert S.expected_bar_count(inst, "2024-03-15", "1m") == 390      # previous contract's expiry Friday
    assert S.expected_bar_count("ES.c.0", "2024-03-15", "1m") == 0    # ... where ES.c.0 has no RTH
    assert S.expected_bar_count(inst, "2024-05-24", "1m") == 390
    assert S.expected_bar_count(inst, "2024-05-27", "1m") == 0        # Memorial Day: no RTH
    assert S.expected_bar_count(inst, "2024-06-20", "1m") == 390
    assert S.expected_bar_count(inst, "2024-06-21", "1m") == 0        # own expiry: stops at the SOQ
    assert S.expected_bar_count(inst, "2024-06-21", "1m", phase="eth") == 0  # not front any more
    assert S.expected_bar_count(inst, "2024-06-24", "1m", phase="all") == 0
    s = S.get_session(inst, "2024-06-21")
    assert s is not None and s.close == pd.Timestamp("2024-06-21 13:30", tz="UTC") and s.close_reason == "contract_expiry"
    assert s.rth is None
    assert S.get_session(inst, "2024-06-24") is None                   # no session after expiry
    assert S.get_session(inst, "2024-06-20").close == S.get_session("ES", "2024-06-20").close
    # the previous expiry Friday is a full session for this contract (unlike ES_c0)
    assert S.get_session(inst, "2024-03-15").close == S.get_session("ES", "2024-03-15").close
    assert S.get_session("ES_c0", "2024-03-15").close_reason == "contract_expiry"
    ts = pd.DatetimeIndex([pd.Timestamp("2024-06-21 13:29", tz="UTC"), pd.Timestamp("2024-06-21 13:30", tz="UTC"),
                           pd.Timestamp("2024-06-21 14:00", tz="UTC"), pd.Timestamp("2024-06-24 14:00", tz="UTC")])
    assert S.classify_sessions(inst, ts).tolist() == ["eth", "closed", "closed", "closed"]
    assert S.classify_sessions("ES.F.2024-09-20", ts).tolist() == ["eth", "rth", "rth", "rth"]
    assert S.explained_gaps(inst, "2014-01-01", "2014-12-31")[0]["instrument"] == inst
    with pytest.raises(ValueError):
        S.get_session("ES.F.2024-06-20", "2024-06-20")


def test_march_2020_circuit_breaker_halts() -> None:
    # SEC Release 34-92428: Level 1 MWCB halts 03-09 09:34:13, 03-12 09:35:44, 03-16 09:30:01, 03-18 12:56:17 ET
    assert S.expected_bar_count("ES", "2020-03-09", "1m") == 390 - 13
    assert S.expected_bar_count("ES_c0", "2020-03-12", "1m") == 390 - 13
    assert S.expected_bar_count("ES.F.2020-03-20", "2020-03-16", "1m") == 390 - 14
    assert S.expected_bar_count("ES.F.2020-03-20", "2020-03-18", "1m") == 390 - 13
    assert S.expected_bar_count("ES", "2020-03-10", "1m") == 390
    assert S.expected_bar_count("SPX", "2020-03-09", "1m") == 391        # the index keeps printing
    assert S.classify_session("ES.c.0", "2020-03-09T13:35:00Z") == "rth"   # 09:35 EDT, last bar before the halt
    assert S.classify_session("ES.c.0", "2020-03-09T13:36:00Z") == "halt"
    assert S.classify_session("ES.c.0", "2020-03-09T13:48:00Z") == "halt"
    assert S.classify_session("ES.c.0", "2020-03-09T13:49:00Z") == "rth"
    assert S.classify_session("ES.F.2020-03-20", "2020-03-18T17:00:00Z") == "halt"   # 13:00 EDT
    s = S.get_session("ES", "2020-03-18")
    assert any("MWCB" in n for n in s.notes)


# ---------------------------------------------------------------- Store visibility (A3/A4 style)
@needs_raw
def test_dated_contracts_listed_and_visible_through_store(store: Store) -> None:
    dated = [i for i in store.instruments("bars_1m") if i.startswith("ES.F.")]
    assert len(dated) == 65 and dated[0] == "ES.F.2010-06-18" and dated[-1] == "ES.F.2026-06-18"
    assert set(dated) <= set(store.instruments("futures_daily"))
    inst = "ES.F.2024-06-21"
    T = pd.Timestamp("2024-03-15 14:10:30", tz="UTC")     # 10:10:30 EDT on the previous contract's expiry Friday
    df = store.as_of(T, [inst], ["close", "session_phase", "contract_id"], table="bars_1m")
    assert df["available_ts"].max() <= T and df["event_time"].max() <= T
    # the 10:09 EDT bar (14:09Z) is visible at 14:10:30Z (61 s), the 10:10 bar is not
    assert df["event_time"].max() == pd.Timestamp("2024-03-15 14:09", tz="UTC")
    day = df[df["event_time"] >= pd.Timestamp("2024-03-15 13:30", tz="UTC")]
    assert (day["session_phase"] == "rth").all() and len(day) == 40
    assert df["contract_id"].nunique() == 1 and df["source"].unique().tolist() == ["databento.glbx.es_fut_ohlcv_1m"]
    # ES.c.0 has no RTH bar that day: the RTH session is carried by the dated contract
    c0 = store.as_of(T, ["ES.c.0"], ["session_phase"], table="bars_1m")
    c0 = c0[c0["event_time"] >= pd.Timestamp("2024-03-15 13:30", tz="UTC")]
    assert c0.empty
    # daily rows: UTC-day bars, visible the next UTC midnight + 1 s
    d = store.as_of(pd.Timestamp("2024-06-22 00:00:00", tz="UTC"), [inst], ["close", "settle"], table="futures_daily")
    assert d["event_time"].max() == pd.Timestamp("2024-06-20", tz="UTC")
    d = store.as_of(pd.Timestamp("2024-06-22 00:00:01", tz="UTC"), [inst], ["close", "settle"], table="futures_daily")
    assert d["event_time"].max() == pd.Timestamp("2024-06-21", tz="UTC") and d["settle"].isna().all()
    # nothing of the contract is visible before its first row
    assert store.as_of(pd.Timestamp("2023-03-01", tz="UTC"), [inst], [], table="bars_1m").empty


@needs_raw
def test_every_expiry_friday_has_rth_bars_on_the_next_dated_contract(store: Store) -> None:
    expiries = S.es_expiries("2010-06-07", "2025-06-30")
    assert len(expiries) == 61
    short = []
    for e in expiries:
        nxt = fc.es_vendor_front_contract(e + dt.timedelta(days=1))
        T = pd.Timestamp(e, tz="UTC") + pd.Timedelta(hours=23)
        df = store.as_of(T, [nxt], ["session_phase"], table="bars_1m")
        day = df[(df["event_time"].dt.tz_convert("America/New_York").dt.date == e) & (df["session_phase"] == "rth")]
        if len(day) < S.expected_bar_count(nxt, e, "1m") - 2:
            short.append((str(e), nxt, len(day)))
        # and the expiring contract itself has no tradable bar at or after the 09:30 ET SOQ (2018-06-15 and
        # 2023-06-16 carry one vendor print stamped exactly at the SOQ minute; it is classified 'closed')
        old = store.as_of(T, [f"ES.F.{e.isoformat()}"], ["session_phase"], table="bars_1m")
        soq = fc.es_soq_time(f"ES.F.{e.isoformat()}")
        assert old["event_time"].max() <= soq
        assert (old.loc[old["event_time"] >= soq, "session_phase"] == "closed").all()
        assert old.loc[old["session_phase"] == "rth", "event_time"].max().date() < e
    assert short == []


@needs_raw
def test_universe_and_final_trade(store: Store) -> None:
    u = fc.universe("ES", as_of="2024-06-20 20:00:00+00:00", store=store)
    assert u[:3] == ["ES.F.2024-06-21", "ES.F.2024-09-20", "ES.F.2024-12-20"] and "ES.F.2024-03-15" not in u
    u2 = fc.universe("ES", as_of="2024-06-21 20:00:00+00:00", store=store)
    assert u2[0] == "ES.F.2024-09-20"                     # expired on its expiry date (same rule as VX)
    assert all(fc.expiry_of(i) > dt.date(2024, 6, 21) for i in u2)
    assert "ES.F.2026-06-18" not in fc.universe("ES", as_of="2025-04-01", store=store)   # not yet listed/traded
    assert "ES.F.2026-06-18" in fc.universe("ES", as_of="2025-06-30 23:00:00+00:00", store=store)
    vx = fc.universe("VX", as_of="2020-04-15 20:00:00+00:00", store=store)
    assert vx and vx[0] == "VX.F.2020-05-20"
    with pytest.raises(ValueError):
        fc.universe("CL", as_of="2024-01-01", store=store)
    ft = fc.es_final_trade("ES.F.2024-06-21", as_of="2100-01-01", store=store)
    assert ft is not None and ft["last_bar_time"] == pd.Timestamp("2024-06-21 13:29", tz="UTC") and ft["soq_time"] == fc.es_soq_time("ES.F.2024-06-21")
    daily = store.as_of("2100-01-01", ["ES.F.2024-06-21"], ["close"], table="futures_daily")
    assert float(daily["close"].iloc[-1]) == ft["close"]           # the UTC-day bar of the expiry date ends at the SOQ
    assert fc.es_final_trade("ES.F.2024-06-21", as_of="2024-06-21 13:29:30+00:00", store=store)["last_bar_time"] == pd.Timestamp("2024-06-21 13:28", tz="UTC")
    assert fc.es_final_trade("ES.F.2024-06-21", as_of="2024-06-20 00:00:00+00:00", store=store) is None


# ---------------------------------------------------------------- explained gaps in the manifest
@needs_raw
def test_manifest_explains_dated_contract_gaps(store: Store) -> None:
    sid = store.snapshots()[-1]
    man = json.loads((store.root.parent / "snapshots" / f"{sid}.json").read_text())
    gaps = [g for g in man["explained_gaps"] if str(g["instrument"]).startswith("ES.F.")]
    assert gaps and all(g["reason"] and g["source"] for g in gaps)
    by = {(g["instrument"], g["date"]): g for g in gaps}
    assert by[("ES.F.2012-12-21", "2012-10-29")]["kind"] == "nyse_holiday_no_rth"     # Hurricane Sandy
    assert by[("ES.F.2014-06-20", "2014-06-12")]["kind"] == "vendor_outage"
    assert by[("ES.F.2015-03-20", "2014-12-31")]["kind"] == "vendor_gap_unflagged"
    assert by[("ES.F.2024-06-21", "2024-05-27")]["kind"] == "nyse_holiday_no_rth"
    deferred = [g for g in gaps if g["kind"] == "deferred_month_no_rth"]
    assert deferred and all(g["date"] < g["instrument"][5:] for g in deferred)
    # no deferred entry inside a front window, no venue entry outside it
    for g in gaps:
        e = fc.expiry_of(g["instrument"]); lo, hi = S.es_front_window(e); d = dt.date.fromisoformat(g["date"])
        assert (g["kind"] == "deferred_month_no_rth") == (not lo <= d < hi), g
    assert "ES.F.2024-06-21" in [g for g in man["explained_gaps"] if g["instrument"] == "ES.c.0" and g["date"] == "2024-03-15"][0]["notes"]
    src = man["sources"]["databento.glbx.es_fut_ohlcv_1m"]
    assert src["kind"] == "ASSUMED" and src["assumed_delay_seconds"] == 61 and src["reader"]["contracts"] == 65
    assert src["reader"]["symbols_dropped"] == 150 and src["reader"]["dropped_symbols_are_spreads"]
    assert man["sources"]["databento.glbx.es_fut_ohlcv_1d"]["assumed_delay_seconds"] == 86401
    assert {"databento/es_fut_ohlcv-1d_2010-2025.parquet", "databento/es_fut_ohlcv-1m_2010-2025.parquet"} <= set(man["raw_files"])


# ---------------------------------------------------------------- reconciliation pair (pure logic on a fake store)
class _FakeStore:
    root = Path("/nonexistent")

    def __init__(self, frames: dict[str, pd.DataFrame]) -> None:
        self._f = frames

    def instruments(self, table: str | None = None) -> list[str]:
        return sorted(self._f)

    def as_of(self, T: object, instruments: list[str], fields: list[str], *, table: str | None = None) -> pd.DataFrame:
        return pd.concat([self._f[i] for i in instruments], ignore_index=True)


def _bars(inst: str, cid: int, start: str, n: int, close0: float = 4000.0) -> pd.DataFrame:
    ts = pd.date_range(start, periods=n, freq="1min", tz="UTC")
    return pd.DataFrame({"instrument_id": inst, "event_time": ts, "close": close0 + np.arange(n) * 0.25, "contract_id": cid,
                         "session_phase": "rth", "source_seq": np.arange(n)})


def test_reconcile_es_dated_pure_logic() -> None:
    # 2024-06-20 (Thu) bars belong to ES.F.2024-06-21, 2024-06-24 (Mon) to ES.F.2024-09-20 (rule: earliest expiry >= day)
    a = _bars("ES.F.2024-06-21", 11, "2024-06-20 14:00", 5)
    b = _bars("ES.F.2024-09-20", 12, "2024-06-24 14:00", 5, 4100.0)
    c0 = pd.concat([a.assign(instrument_id="ES.c.0"), b.assign(instrument_id="ES.c.0")], ignore_index=True)
    pair, breaks = recon.reconcile_es_dated(_FakeStore({"ES.c.0": c0, "ES.F.2024-06-21": a, "ES.F.2024-09-20": b}))
    assert pair["n_compared"] == 10 and pair["n_days"] == 2 and pair["n_exceed_threshold"] == 0 and breaks == []
    # (1) a close differing by two ticks, (2) a c0 bar absent from the dated table, (3) a dated bar absent from c0
    a2 = a.copy(); a2.loc[1, "close"] += 0.5
    a2 = a2.drop(index=2)
    c0b = c0.drop(index=3)
    pair, breaks = recon.reconcile_es_dated(_FakeStore({"ES.c.0": c0b, "ES.F.2024-06-21": a2, "ES.F.2024-09-20": b}))
    kinds = sorted(b_["kind"] for b_ in breaks)
    assert kinds == ["close", "missing_in_c0", "missing_in_dated"] and pair["n_exceed_threshold"] == 3
    assert all(not b_["explained"] for b_ in breaks)
    # (4) roll calendar: ES.c.0 still carries the June contract on the Monday after expiry
    c0c = c0.copy(); c0c.loc[5:, "contract_id"] = 11
    pair, breaks = recon.reconcile_es_dated(_FakeStore({"ES.c.0": c0c, "ES.F.2024-06-21": a, "ES.F.2024-09-20": b}))
    assert [b_["kind"] for b_ in breaks] == ["roll_calendar"] and breaks[0]["rule_contract"] == "ES.F.2024-09-20"
    # (5) a contract ES.c.0 holds that the dated table does not have
    pair, breaks = recon.reconcile_es_dated(_FakeStore({"ES.c.0": c0, "ES.F.2024-06-21": a}))
    assert [b_["kind"] for b_ in breaks] == ["contract_not_in_dated_table"]


@needs_raw
def test_recon_report_has_dated_pair_without_breaks(store: Store) -> None:
    sid = store.snapshots()[-1]
    rep = json.loads((store.root.parent / "snapshots" / f"{sid}.recon.json").read_text())
    pairs = [p for p in rep["pairs"] if p.get("secondary") == recon.ES_DATED]
    assert len(pairs) == 1
    p = pairs[0]
    assert p["instrument"] == "ES.c.0" and p["field"] == "close" and p["n_contracts"] == 65
    assert p["n_compared"] == 5209544 and p["n_exceed_threshold"] == 0 and p["n_days"] >= 3797   # NY dates incl. Sundays
    assert p["secondary_bars_outside_primary_window"] == 120 and p["window"][0].startswith("2010-06-07")
    assert not [b for b in rep["breaks"] if b.get("dated_contract") or b.get("kind")]
    assert rep["silently_accepted"] == 0 and rep["unexplained"] == []
