"""INFRA-A-000009: Cboe SPX SET settlement values behind Store.as_of, and ES final settlement at the SET.

* ``index_daily`` gains ``SPX.SET``: one flat row per expiration date (open = high = low = close = SET), the raw
  label in ``event`` (SPX_SET_MONTHLY / SPX_SET_QUARTERLY), ASSUMED visible from 10:30 America/New_York on the
  expiration date;
* ``futures_calendar.es_final_settlement(expiry)`` reads that value through ``Store.as_of`` (A8 gold standard);
* the engine settles an ``ES.F.<expiry>`` position at the SET of the expiry date when the store holds it, else at
  the contract's own ``futures_daily`` settle with a logged warning (docs/infra/engine.md 'Expiry'); the VX path and
  the ``ExpiryError`` semantics are unchanged.
"""
from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest.event_driven import ExpiryError, run
from src.backtest.strategy_api import BUY, SELL, Order
from src.data import futures_calendar as fc
from src.data.store import Store
from src.etl import ingest as ing
from tests.engine_util import FAR, bars
from tests.test_engine_expiry import BUY_1, SOQ, VX, ScriptAt, _expiry_fills, cfg, daily, make_store, vx_bars

RAW = ing.DEFAULT_RAW
needs_raw = pytest.mark.skipif(not (RAW / "cboe_spx_settlement" / "SHA256SUMS").exists(),
                               reason="raw cboe_spx_settlement not present")
SRC = "scenario.synthetic"
ES = "ES.F.2024-03-15"
HOLIDAY_THURSDAYS = ["2008-03-20", "2014-04-17", "2019-04-18", "2022-04-14", "2025-04-17"]


def set_row(day: str, value: float, event: str = "SPX_SET_QUARTERLY", seq: int = 0, instrument: str = "SPX.SET",
            avail: str | None = None) -> pd.DataFrame:
    """One ``index_daily`` row as the SPX.SET reader writes it (flat, label in ``event``, 10:30 ET availability)."""
    ev = pd.DatetimeIndex([pd.Timestamp(day + "T00:00:00Z")]).as_unit("us")
    av_ts = pd.Timestamp(avail) if avail else pd.Timestamp(day + " 10:30", tz="America/New_York").tz_convert("UTC")
    av = pd.DatetimeIndex([av_ts]).as_unit("us")
    return pd.DataFrame({"instrument_id": instrument, "event_time": ev, "available_ts": av, "valid_from": ev,
                         "valid_to": FAR, "knowledge_from": av, "knowledge_to": FAR, "source": SRC,
                         "source_seq": [seq], "open": [value], "high": [value], "low": [value], "close": [value],
                         "event": [event], "session_phase": ["rth"]})


# ----------------------------------------------------------------------------- reader (raw file)


@pytest.fixture(scope="module")
def spx_set() -> pd.DataFrame:
    if not (RAW / "cboe_spx_settlement" / "SHA256SUMS").exists():
        pytest.skip("raw cboe_spx_settlement not present")
    return ing.read_spx_set(RAW)


@needs_raw
def test_reader_counts_labels_and_holiday_thursdays(spx_set: pd.DataFrame) -> None:
    """210 rows 2008-01-18 .. 2025-06-20: 70 quarterly / 140 monthly; five Good-Friday weeks settle on a Thursday."""
    assert len(spx_set) == 210 and (spx_set["instrument_id"] == "SPX.SET").all()
    assert spx_set["event"].value_counts().to_dict() == {"SPX_SET_MONTHLY": 140, "SPX_SET_QUARTERLY": 70}
    assert spx_set["event_time"].iloc[0] == pd.Timestamp("2008-01-18T00:00Z")
    assert spx_set["event_time"].iloc[-1] == pd.Timestamp("2025-06-20T00:00Z") and spx_set["event_time"].max() <= ing.CUTOFF
    assert spx_set["event_time"].is_monotonic_increasing and spx_set["source_seq"].tolist() == list(range(210))
    days = spx_set["event_time"].dt.tz_convert("UTC")
    thursdays = days[days.dt.day_of_week != 4].dt.strftime("%Y-%m-%d").tolist()
    assert thursdays == HOLIDAY_THURSDAYS
    note = ing.READER_NOTES["cboe.spx_settlement"]
    assert note["rows"] == 210 and note["quarterly_rows"] == 70 and note["monthly_rows"] == 140
    assert note["holiday_shifted_dates"] == HOLIDAY_THURSDAYS and note["close_only"] and note["flat_rows"] == 210
    assert (spx_set["source"] == "cboe.spx_settlement").all()


@needs_raw
def test_reader_rows_are_flat_quarterly_on_es_expiries_and_available_1030_et(spx_set: pd.DataFrame) -> None:
    flat = (spx_set["open"] == spx_set["close"]) & (spx_set["high"] == spx_set["close"]) & (spx_set["low"] == spx_set["close"])
    assert flat.all() and (spx_set["close"] > 0).all()
    q = spx_set[spx_set["event"] == "SPX_SET_QUARTERLY"]
    for d in q["event_time"].dt.date:
        assert fc.es_expiry(d.year, d.month) == d, d
    m = spx_set[spx_set["event"] == "SPX_SET_MONTHLY"]
    assert not m["event_time"].dt.month.isin([3, 6, 9, 12]).any()
    local = spx_set["available_ts"].dt.tz_convert("America/New_York")
    assert (local.dt.strftime("%H:%M") == "10:30").all()
    assert (local.dt.date == spx_set["event_time"].dt.date).all()
    assert set((spx_set["available_ts"] - spx_set["event_time"]).dt.total_seconds()) == {52200.0, 55800.0}
    clean, quarantined = ing.split_quarantine(spx_set, RAW)
    assert len(quarantined) == 0 and len(clean) == 210
    assert spx_set.loc[spx_set["event_time"] == pd.Timestamp("2025-06-20T00:00Z"), "close"].iloc[0] == 6010.21


def _write_raw(tmp_path: Path, body: str) -> Path:
    raw = tmp_path / "raw"
    (raw / "cboe_spx_settlement").mkdir(parents=True)
    (raw / "cboe_spx_settlement" / "spx_set_2026-11-12.csv").write_text(body)
    return raw


@pytest.mark.parametrize("body,match", [
    ("date,set_value,event\n2020-10-16,3400.5,SPX_SET_MONTHLY\n", "unexpected columns"),
    ("date,set_value,event,source_url\n2020-11-20,3500.25,SPX_SET_MONTHLY,u\n2020-10-16,3400.5,SPX_SET_MONTHLY,u\n",
     "strictly increasing"),
    ("date,set_value,event,source_url\n2020-10-16,3400.5,SPX_SET_WEEKLY,u\n", "unexpected event labels"),
    ("date,set_value,event,source_url\n2020-10-16,3400.5,SPX_SET_QUARTERLY,u\n", "quarterly months"),
    ("date,set_value,event,source_url\n2020-12-18,3600.75,SPX_SET_MONTHLY,u\n", "quarterly months"),
    ("date,set_value,event,source_url\n2020-10-15,3400.5,SPX_SET_MONTHLY,u\n", "third-Friday"),
    ("date,set_value,event,source_url\n2020-10-16,0,SPX_SET_MONTHLY,u\n", "non-positive"),
])
def test_reader_rejects_malformed_files(tmp_path: Path, body: str, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        ing.read_spx_set(_write_raw(tmp_path, body))


def test_reader_accepts_the_good_friday_thursday(tmp_path: Path) -> None:
    """2025-04-18 was Good Friday: the April 2025 SET settled on Thursday 2025-04-17 (the rule, not a date list)."""
    body = "date,set_value,event,source_url\n2025-04-17,5300.5,SPX_SET_MONTHLY,u\n2025-06-20,6000.25,SPX_SET_QUARTERLY,u\n"
    df = ing.read_spx_set(_write_raw(tmp_path, body))
    assert df["event_time"].dt.strftime("%Y-%m-%d").tolist() == ["2025-04-17", "2025-06-20"]
    assert ing.READER_NOTES["cboe.spx_settlement"]["holiday_shifted_dates"] == ["2025-04-17"]
    with pytest.raises(ValueError, match="third-Friday"):
        ing.read_spx_set(_write_raw(tmp_path / "b", "date,set_value,event,source_url\n2025-04-18,5300.5,SPX_SET_MONTHLY,u\n"))


# ----------------------------------------------------------------------------- Store.as_of visibility


@pytest.fixture()
def set_store(tmp_path: Path, spx_set: pd.DataFrame) -> Store:
    """A store holding only the SPX.SET rows, as ingest would write them."""
    root = tmp_path / "canonical"
    root.mkdir()
    s = Store(root)
    df = ing.stamp_session_phase(spx_set.drop(columns=["_raw_file"]), "index_daily")
    s.append(df, table="index_daily")
    return Store(root)


@needs_raw
def test_set_visible_at_1031_et_not_1029_et_on_the_expiration_date(set_store: Store) -> None:
    """2025-06-20 (EDT): the June 2025 SET is visible at 10:31 ET, not at 10:29 ET; the day before, nothing."""
    def rows(T: str) -> list[float]:
        df = set_store.as_of(pd.Timestamp(T, tz="America/New_York"), "SPX.SET", ["close", "event"], table="index_daily")
        return df.loc[df["event_time"] == pd.Timestamp("2025-06-20T00:00Z"), "close"].tolist()
    assert rows("2025-06-20 10:29") == [] and rows("2025-06-20 10:30") == [6010.21] and rows("2025-06-20 10:31") == [6010.21]
    assert rows("2025-06-19 23:59") == []
    # an EST date: 2025-01-17 10:30 ET = 15:30 UTC (2025-03-21 is already EDT: 14:30 UTC)
    df = set_store.as_of("2025-01-17T15:29:59Z", "SPX.SET", ["close"], table="index_daily")
    assert not (df["event_time"] == pd.Timestamp("2025-01-17T00:00Z")).any()
    df = set_store.as_of("2025-01-17T15:30:00Z", "SPX.SET", ["close", "event"], table="index_daily")
    last = df.iloc[-1]
    assert last["event_time"] == pd.Timestamp("2025-01-17T00:00Z") and last["event"] == "SPX_SET_MONTHLY"
    df = set_store.as_of("2025-03-21T14:30:00Z", "SPX.SET", ["close", "event"], table="index_daily")
    assert df.iloc[-1]["event_time"] == pd.Timestamp("2025-03-21T00:00Z") and df.iloc[-1]["event"] == "SPX_SET_QUARTERLY"
    # the whole series, in order, with its labels; the `event` field is a value column of index_daily
    full = set_store.as_of("2025-07-01T00:00Z", "SPX.SET", ["close", "event"], table="index_daily")
    assert len(full) == 210 and full["event"].notna().all() and list(full.columns[-2:]) == ["close", "event"]


@needs_raw
def test_set_in_the_workspace_store(store: Store) -> None:
    """The canonical layer of this workspace carries SPX.SET next to the Cboe index histories; other instruments
    have a null `event`."""
    insts = set(store.instruments("index_daily"))
    if "SPX.SET" not in insts:
        pytest.skip("workspace canonical layer predates INFRA-A-000009 (no SPX.SET); rebuild with src.etl.ingest")
    df = store.as_of("2025-07-01T00:00Z", ["SPX.SET", "VIX"], ["close", "event", "session_phase"], table="index_daily")
    s = df[df["instrument_id"] == "SPX.SET"]
    assert len(s) == 210 and (s["session_phase"] == "rth").all() and s["event"].notna().all()
    assert df.loc[df["instrument_id"] == "VIX", "event"].isna().all()
    T = pd.Timestamp("2025-06-20 10:29", tz="America/New_York")
    assert not (store.as_of(T, "SPX.SET", ["close"], table="index_daily")["event_time"] == pd.Timestamp("2025-06-20T00:00Z")).any()
    T = pd.Timestamp("2025-06-20 10:31", tz="America/New_York")
    assert (store.as_of(T, "SPX.SET", ["close"], table="index_daily")["event_time"] == pd.Timestamp("2025-06-20T00:00Z")).any()


# ----------------------------------------------------------------------------- es_final_settlement (A8 hook)


@needs_raw
def test_es_final_settlement_reads_the_set_through_the_store(set_store: Store) -> None:
    assert fc.es_final_settlement(dt.date(2025, 6, 20), store=set_store) == 6010.21
    assert fc.es_final_settlement("2025-06-20", store=set_store) == 6010.21
    assert fc.es_final_settlement("ES.F.2025-06-20", store=set_store) == 6010.21
    assert fc.es_final_settlement("2020-06-19", store=set_store) == 3161.26
    assert fc.es_final_settlement("2008-03-20", store=set_store) == 1302.64   # the Good-Friday Thursday of 2008
    # point in time: before the 10:30 ET publication the value is not knowable; after it, it is
    assert fc.es_final_settlement("2025-06-20", as_of="2025-06-20T14:29:59Z", store=set_store) is None
    assert fc.es_final_settlement("2025-06-20", as_of="2025-06-20T14:30:00Z", store=set_store) == 6010.21
    # beyond the data set: nothing visible, not an error
    assert fc.es_final_settlement("2025-09-19", store=set_store) is None
    # not an ES final settlement date: a monthly SET date, a wrong Friday, a weekday
    for bad in ("2025-04-17", "2025-06-13", "2025-06-18", "ES.F.2025-06-13"):
        with pytest.raises(ValueError):
            fc.es_final_settlement(bad, store=set_store)


def test_es_final_settlement_rejects_ambiguous_values(tmp_path: Path) -> None:
    root = tmp_path / "canonical"
    root.mkdir()
    s = Store(root)
    s.append(pd.concat([set_row("2024-03-15", 5180.25), set_row("2024-03-15", 5181.0, seq=1)], ignore_index=True), table="index_daily")
    with pytest.raises(ValueError, match="several SPX SET values"):
        fc.es_final_settlement("2024-03-15", store=Store(root))
    assert fc.es_final_settlement("2024-03-15", as_of="2024-03-15T00:00Z", store=Store(root)) is None


@needs_raw
def test_every_expired_es_contract_has_a_set_close_to_its_last_trade(store: Store) -> None:
    """Gold standard on the workspace layer: every dated ES contract expired by the cutoff has a SET, and the SET is
    within 2% of the contract's last trade before the SOQ (the futures/cash basis plus the opening gap)."""
    if "SPX.SET" not in set(store.instruments("index_daily")):
        pytest.skip("workspace canonical layer predates INFRA-A-000009 (no SPX.SET); rebuild with src.etl.ingest")
    T = pd.Timestamp("2025-07-01T00:00Z")
    ids = sorted(i for i in store.instruments("futures_daily") if i.startswith("ES.F.") and fc.expiry_of(i) <= dt.date(2025, 6, 30))
    assert len(ids) >= 60
    for cid in ids:
        soq = fc.es_final_settlement(cid, store=store)
        assert soq is not None and soq > 0, cid
        last = fc.es_final_trade(cid, as_of=T, store=store)
        assert last is not None, cid
        assert abs(soq - last["close"]) / soq < 0.02, (cid, soq, last["close"])


# ----------------------------------------------------------------------------- engine: ES expiry at the SET


def es_bars() -> list[pd.DataFrame]:
    a = bars([5150, 5151, 5152, 5153], [5151, 5152, 5153, 5154], start=pd.Timestamp("2024-03-14T13:30:00Z"),
             phase="rth", contract=1, instrument=ES, source=SRC)
    b = bars([5160, 5161], [5161, 5162], start=pd.Timestamp("2024-03-15T12:00:00Z"), phase="eth", contract=1,
             instrument=ES, source=SRC, seq0=10)
    return [a, b]


def es_store(root: Path, dailies: list[pd.DataFrame] | None, sets: list[pd.DataFrame] | None) -> Store:
    s = make_store(root, es_bars(), dailies)
    if sets:
        s.append(pd.concat(sets, ignore_index=True), table="index_daily")
    return Store(root / "canonical")


ES_BUY = {"2024-03-14T13:31:01": [Order(ES, BUY, 1)]}   # -> open of bar 13:32 = 5152
ES_CFG = dict(inst=ES, start="2024-03-14", end="2024-03-15")
OWN_SETTLE, SET = 5170.0, 5180.25


def test_es_expiry_fills_at_the_set_not_the_contracts_own_settle(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Both prices stored and different: the settlement fill is at the SET 5180.25, never at the own settle 5170.
    buy 1 at 5152; 03-14 daily settlement at the last RTH close 5154: (5154-5152)*50 = 100; expiry at the SET:
    (5180.25-5154)*50 = 1312.5; net (5180.25-5152)*50 = 1412.5, position 0, no warning."""
    s = es_store(tmp_path, [daily(ES, "2024-03-15", OWN_SETTLE)], [set_row("2024-03-15", SET)])
    with caplog.at_level(logging.WARNING, logger="src.backtest.event_driven"):
        r = run(ScriptAt(ES_BUY), "x", cfg(**ES_CFG), 1, store=s)
    assert "SPX.SET" not in caplog.text
    assert r.stats["net_pnl"] == pytest.approx((SET - 5152) * 50.0, abs=1e-8) and r.stats["final_positions"] == {}
    assert r.stats["n_expiry_settled"] == 1
    ef = _expiry_fills(r)
    assert len(ef) == 1 and list(ef["price"]) == [SET] and ef["ts"].iloc[0] == pd.Timestamp("2024-03-15T12:02:00Z")
    assert ef["liquidity"].iloc[0] == "expiry" and ef["order_id"].iloc[0] == 0 and ef["fees"].iloc[0] == 0.0
    st = r.settlements
    assert list(st["kind"]) == ["daily", "expiry"] and list(st["settle_price"]) == [5154.0, SET]
    assert st["variation_margin"].tolist() == pytest.approx([100.0, 1312.5])
    pnl = {d.strftime("%Y-%m-%d"): v for d, v in r.pnl_daily.items()}
    assert pnl == pytest.approx({"2024-03-14": 100.0, "2024-03-15": 1312.5})
    assert r.positions["mark"].iloc[-1] == SET and r.cash.iloc[-1] == pytest.approx(1_000_000 + 1412.5)


def test_es_expiry_uses_the_set_even_without_a_futures_daily_row(tmp_path: Path) -> None:
    s = es_store(tmp_path, None, [set_row("2024-03-15", SET)])
    r = run(ScriptAt(ES_BUY), "x", cfg(**ES_CFG), 1, store=s)
    assert list(_expiry_fills(r)["price"]) == [SET] and r.stats["net_pnl"] == pytest.approx((SET - 5152) * 50.0, abs=1e-8)


def test_es_expiry_without_a_set_row_uses_the_substitute_and_warns(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """A SET on another date is not this expiry's SET: the own settle 5170 is used and the substitution is logged."""
    s = es_store(tmp_path, [daily(ES, "2024-03-15", OWN_SETTLE)], [set_row("2024-03-14", SET, event="SPX_SET_MONTHLY")])
    with caplog.at_level(logging.WARNING, logger="src.backtest.event_driven"):
        r = run(ScriptAt(ES_BUY), "x", cfg(**ES_CFG), 1, store=s)
    assert list(_expiry_fills(r)["price"]) == [OWN_SETTLE]
    assert r.stats["net_pnl"] == pytest.approx((OWN_SETTLE - 5152) * 50.0, abs=1e-8)
    assert "ES.F.2024-03-15: no SPX.SET value on 2024-03-15" in caplog.text and "substitute" in caplog.text


@pytest.mark.parametrize("dailies,sets", [
    pytest.param(None, None, id="nothing"),
    pytest.param([daily(ES, "2024-03-15", np.nan)], None, id="null_substitute_no_set"),
    pytest.param([daily(ES, "2024-03-14", OWN_SETTLE)], [set_row("2024-03-14", SET, event="SPX_SET_MONTHLY")], id="both_wrong_date"),
    pytest.param([daily(ES, "2024-03-15", OWN_SETTLE)],
                 [set_row("2024-03-15", SET), set_row("2024-03-15", SET + 1, seq=1)], id="ambiguous_set"),
])
def test_es_expiry_missing_set_and_substitute_raises(tmp_path: Path, dailies, sets) -> None:
    s = es_store(tmp_path, dailies, sets)
    with pytest.raises(ExpiryError, match="cannot be carried past expiry"):
        run(ScriptAt(ES_BUY), "x", cfg(**ES_CFG), 1, store=s)


def test_es_flat_at_expiry_needs_neither_price(tmp_path: Path) -> None:
    s = es_store(tmp_path, None, None)
    sc = {**ES_BUY, "2024-03-14T13:32:01": [Order(ES, SELL, 1)]}
    r = run(ScriptAt(sc), "x", cfg(**ES_CFG), 1, store=s)
    assert r.stats["final_positions"] == {} and r.stats["n_expiry_settled"] == 0 and len(_expiry_fills(r)) == 0


def test_vx_expiry_ignores_the_spx_set(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """The VX path is unchanged: a SET row on the VX expiry date does not touch the VIX SOQ settlement."""
    s = make_store(tmp_path, vx_bars(), [daily(VX, "2024-03-20", SOQ)])
    s.append(set_row("2024-03-20", 5200.0, event="SPX_SET_MONTHLY"), table="index_daily")
    with caplog.at_level(logging.WARNING, logger="src.backtest.event_driven"):
        r = run(ScriptAt(BUY_1), "x", cfg(), 1, store=Store(tmp_path / "canonical"))
    assert list(_expiry_fills(r)["price"]) == [SOQ] and r.stats["net_pnl"] == pytest.approx(750.0, abs=1e-8)
    assert caplog.text == ""


def test_es_expiry_at_the_set_is_deterministic_and_resumable(tmp_path: Path) -> None:
    s = es_store(tmp_path, [daily(ES, "2024-03-15", OWN_SETTLE)], [set_row("2024-03-15", SET)])
    c = cfg(**ES_CFG)
    r1 = run(ScriptAt(ES_BUY), "x", c, 1, store=s)
    r2 = run(ScriptAt(ES_BUY), "x", c, 1, store=s)
    ck = run(ScriptAt(ES_BUY), "x", c, 1, store=s, stop_after=4)
    r3 = run(None, "x", c, 1, store=s, resume=ck)
    assert r1.digest() == r2.digest() == r3.digest() and list(_expiry_fills(r1)["price"]) == [SET]
