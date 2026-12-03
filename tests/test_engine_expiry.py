"""Final settlement of a dated contract held into expiry (B11 vx_expiry_soq groundwork, B13 conservation across expiry).

Rule (docs/infra/engine.md, 'Expiry'): after the last bar of a dated contract (``VX.F.<expiry>``, ``ES.F.<expiry>``)
on its expiry date, an open position is cash-settled at the final settlement price = the ``futures_daily`` ``settle``
of that date (Cboe VX: the SOQ) by one settlement fill (order_id 0, liquidity/tag 'expiry', zero cost, ts = end of
that bar), a ``settlements`` row of kind 'expiry' is written, the variation margin lands in that date's ``pnl_daily``
and the position is 0. No usable settle price with a position open raises ``ExpiryError``; a flat contract needs no
settle row. Continuous ``.c.N`` series never expire. Pending orders expire with reason ``contract_expired`` and later
orders are rejected with it.

Fixture: VX.F.2024-03-20 ($1000/pt). 2024-03-19 RTH bars 13:30-13:34 UTC (opens 14.50 .. 14.75, closes 14.55 .. 14.80),
expiry morning 2024-03-20 ETH bars 11:00-11:02 UTC (opens 14.90 .. 15.00, closes 14.95 .. 15.05); SOQ 15.35.
buy 1 on bar 13:30 (now 13:31:01) -> fills at the open of bar 13:32 = 14.60.
    daily settlement 03-19 at 14.80: (14.80-14.60)*1000 = 200;  expiry 03-20 at 15.35: (15.35-14.80)*1000 = 550
    net = (15.35-14.60)*1000 = 750, position 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings, strategies as hst

from src.backtest.accounting import verify_against_fills
from src.backtest.event_driven import ConfigError, ExpiryError, expiry_date, run
from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.data.store import Store
from tests.engine_util import FAR, bars

VX = "VX.F.2024-03-20"
ES = "ES.F.2024-03-15"
D1 = pd.Timestamp("2024-03-19T13:30:00Z")  # 5 RTH bars
D2 = pd.Timestamp("2024-03-20T11:00:00Z")  # 3 ETH bars on the expiry date
OPENS_1, CLOSES_1 = [14.50, 14.55, 14.60, 14.70, 14.75], [14.55, 14.60, 14.65, 14.75, 14.80]
OPENS_2, CLOSES_2 = [14.90, 14.95, 15.00], [14.95, 15.00, 15.05]
SOQ = 15.35
STUB = {"path": "configs/costs_stub.yaml"}
SRC = "scenario.synthetic"


def vx_bars(instrument: str = VX, contract: int = 20240320, extra: list[pd.DataFrame] | None = None) -> list[pd.DataFrame]:
    a = bars(OPENS_1, CLOSES_1, start=D1, phase="rth", contract=contract, instrument=instrument, source=SRC)
    b = bars(OPENS_2, CLOSES_2, start=D2, phase="eth", contract=contract, instrument=instrument, source=SRC, seq0=10)
    return [a, b] + (extra or [])


def daily(instrument: str, day: str, settle: float | None, seq: int = 0, avail: str | None = None) -> pd.DataFrame:
    ev = pd.DatetimeIndex([pd.Timestamp(day + "T00:00:00Z")]).as_unit("us")
    av = pd.DatetimeIndex([pd.Timestamp(avail or (day + "T13:35:00Z"))]).as_unit("us")
    return pd.DataFrame({"instrument_id": instrument, "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
                         "knowledge_from": av, "knowledge_to": FAR, "source": SRC, "source_seq": [seq], "open": [np.nan],
                         "high": [np.nan], "low": [np.nan], "close": [np.nan], "settle": [settle], "volume": [0],
                         "open_interest": [0], "efp": [0], "contract_id": [20240320], "session_phase": ["closed"]})


def make_store(root: Path, frames: list[pd.DataFrame], dailies: list[pd.DataFrame] | None = None) -> Store:
    (root / "canonical").mkdir(parents=True, exist_ok=True)
    s = Store(root / "canonical")
    frame = pd.concat(frames, ignore_index=True)
    frame["source_seq"] = range(len(frame))
    s.append(frame, table="bars_1m")
    if dailies:
        s.append(pd.concat(dailies, ignore_index=True), table="futures_daily")
    return Store(root / "canonical")


def cfg(inst: str = VX, start: str = "2024-03-19", end: str = "2024-03-20", **over):
    c = {"instruments": [inst], "start": start, "end": end, "frictionless": True, "allow_unregistered_snapshot": True,
         "risk": {"max_abs_position": 5, "max_order_qty": 5}, "adv": {"days": 20, "fallback": 1_000_000}}
    for k, v in over.items():
        c[k] = {**c[k], **v} if isinstance(v, dict) and isinstance(c.get(k), dict) else v
    return c


@dataclass
class ScriptAt:
    script: dict[str, list[Order]] = field(default_factory=dict)
    submitted: list[int] = field(default_factory=list)

    def on_bar(self, ctx: Context) -> None:
        for o in self.script.get(ctx.now.strftime("%Y-%m-%dT%H:%M:%S"), []):
            self.submitted.append(ctx.submit(o))


BUY_1 = {"2024-03-19T13:31:01": [Order(VX, BUY, 1)]}  # -> open of bar 13:32 = 14.60
T_EXPIRY = pd.Timestamp("2024-03-20T11:03:00Z")  # end of the contract's last bar


@pytest.fixture()
def st(tmp_path):
    return make_store(tmp_path, vx_bars(), [daily(VX, "2024-03-20", SOQ)])


def _expiry_fills(r):
    return r.fills[r.fills["tag"] == "expiry"].reset_index(drop=True)


def test_long_position_is_cash_settled_at_the_soq_and_removed(st) -> None:
    r = run(ScriptAt(BUY_1), "x", cfg(), 1, store=st)
    assert r.stats["net_pnl"] == pytest.approx(750.0, abs=1e-8) and r.stats["final_positions"] == {}
    assert r.stats["n_expiry_settled"] == 1 and r.stats["n_roll_held"] == 0
    ef = _expiry_fills(r)
    assert len(r.fills) == 2 and len(ef) == 1 and len(r.orders) == 1
    row = ef.iloc[0]
    assert (row["side"], int(row["qty"]), row["price"]) == ("sell", 1, SOQ)
    assert row["order_id"] == 0 and row["liquidity"] == "expiry" and int(row["contract_id"]) == 20240320
    assert row["ts"] == T_EXPIRY and row["signal_ts"] == row["order_ts"] == pd.Timestamp("2024-03-20T11:02:00Z")
    assert ef[["half_spread", "impact", "fees", "cost_as_cash", "total_expensive"]].to_numpy().sum() == 0.0
    # settlement rows: the 03-19 daily settlement, then the final one; VM lands in the expiry date's pnl_daily
    s = r.settlements
    assert list(s["kind"]) == ["daily", "expiry"] and list(s["settle_price"]) == [14.80, SOQ]
    assert list(s["position"]) == [1, 0] and s["variation_margin"].tolist() == pytest.approx([200.0, 550.0])
    assert s["ts"].iloc[-1] == T_EXPIRY
    pnl = {d.strftime("%Y-%m-%d"): v for d, v in r.pnl_daily.items()}
    assert pnl == pytest.approx({"2024-03-19": 200.0, "2024-03-20": 550.0})
    assert r.stats["pnl_after_last_settlement"] == pytest.approx(0.0, abs=1e-8)
    assert r.stats["costs_paid"] == 0.0 and r.stats["fees"] == 0.0
    # records: one extra row for the settlement, position 0 marked at the SOQ; cash reflects it
    assert r.positions["position"].iloc[-1] == 0 and r.positions["mark"].iloc[-1] == SOQ
    assert r.positions["ts"].is_monotonic_increasing
    assert r.cash.iloc[-1] == pytest.approx(1_000_000 + 750.0)


def test_short_position_is_settled_with_a_buy_at_the_soq(st) -> None:
    r = run(ScriptAt({"2024-03-19T13:31:01": [Order(VX, SELL, 1)]}), "x", cfg(), 1, store=st)
    ef = _expiry_fills(r)
    assert list(ef["side"]) == ["buy"] and list(ef["qty"]) == [1] and list(ef["price"]) == [SOQ]
    assert r.stats["net_pnl"] == pytest.approx(-750.0, abs=1e-8) and r.stats["final_positions"] == {}


@pytest.mark.parametrize("dailies", [
    pytest.param([], id="no_row"),
    pytest.param([daily(VX, "2024-03-20", np.nan)], id="null_settle"),
    pytest.param([daily(VX, "2024-03-19", SOQ)], id="wrong_date"),
    pytest.param([daily(VX, "2024-03-20", SOQ), daily(VX, "2024-03-20", 15.40, seq=1)], id="ambiguous"),
], )
def test_missing_or_ambiguous_settle_price_with_a_position_raises(tmp_path, dailies) -> None:
    s = make_store(tmp_path, vx_bars(), dailies)
    with pytest.raises(ExpiryError, match="final settlement price"):
        run(ScriptAt(BUY_1), "x", cfg(), 1, store=s)


def test_flat_at_expiry_needs_no_settle_price_and_writes_no_expiry_row(tmp_path) -> None:
    s = make_store(tmp_path, vx_bars())  # no futures_daily at all
    sc = {**BUY_1, "2024-03-19T13:33:01": [Order(VX, SELL, 1)]}  # sell fills at the open of bar 13:34 = 14.75
    r = run(ScriptAt(sc), "x", cfg(), 1, store=s)
    assert r.stats["net_pnl"] == pytest.approx((14.75 - 14.60) * 1000, abs=1e-8) and r.stats["final_positions"] == {}
    assert len(_expiry_fills(r)) == 0 and r.stats["n_expiry_settled"] == 0
    assert list(r.settlements["kind"]) == ["daily"]


def test_pending_orders_expire_and_later_orders_are_rejected(tmp_path) -> None:
    # data error: the contract keeps printing on 03-21 (same contract id). Expiry still happens after the last bar of
    # 03-20; the later bars carry no position and orders on them are rejected.
    late = bars([15.10, 15.20], [15.15, 15.25], start=pd.Timestamp("2024-03-21T13:30:00Z"), phase="rth",
                contract=20240320, instrument=VX, source=SRC, seq0=20)
    s = make_store(tmp_path, vx_bars(extra=[late]), [daily(VX, "2024-03-20", SOQ)])
    sc = {**BUY_1, "2024-03-20T11:03:01": [Order(VX, SELL, 1)], "2024-03-21T13:31:01": [Order(VX, BUY, 1)]}
    strat = ScriptAt(sc)
    r = run(strat, "x", cfg(end="2024-03-21", strategy_phases=["rth", "eth"]), 1, store=s)
    o = r.orders.set_index("order_id")
    assert list(o["status"]) == ["filled", "expired", "rejected"]
    assert list(o["reason"].iloc[1:]) == ["contract_expired", "contract_expired"]
    assert r.stats["net_pnl"] == pytest.approx(750.0, abs=1e-8) and r.stats["final_positions"] == {}
    assert len(r.fills) == 2 and (r.positions["position"].to_numpy()[-3:] == 0).all()


def test_run_ending_before_expiry_carries_the_position(tmp_path) -> None:
    s = make_store(tmp_path, vx_bars())  # no settle row needed: the contract has not expired yet
    r = run(ScriptAt(BUY_1), "x", cfg(end="2024-03-19"), 1, store=s)
    assert r.stats["final_positions"] == {VX: 1} and r.stats["n_expiry_settled"] == 0
    assert r.stats["net_pnl"] == pytest.approx((14.80 - 14.60) * 1000, abs=1e-8)


def test_continuous_series_never_expires_it_rolls(tmp_path) -> None:
    # the same prints as VX.c.0 (no settle row, the stream ends on a VX expiry date): the position is carried and
    # marked at the last print; with a new contract printing afterwards it is a roll (INFRA-B-000004), not an expiry
    c0 = [f.assign(instrument_id="VX.c.0") for f in vx_bars()]
    s = make_store(tmp_path / "a", c0)
    r = run(ScriptAt({"2024-03-19T13:31:01": [Order("VX.c.0", BUY, 1)]}), "x", cfg("VX.c.0"), 1, store=s)
    assert r.stats["final_positions"] == {"VX.c.0": 1} and r.stats["n_expiry_settled"] == 0
    assert r.stats["net_pnl"] == pytest.approx((15.05 - 14.60) * 1000, abs=1e-8) and len(r.fills) == 1
    nxt = bars([16.30, 16.40], [16.35, 16.50], start=pd.Timestamp("2024-03-21T13:30:00Z"), phase="rth",
               contract=20240417, instrument="VX.c.0", source=SRC, seq0=20)
    s2 = make_store(tmp_path / "b", c0 + [nxt])
    r2 = run(ScriptAt({"2024-03-19T13:31:01": [Order("VX.c.0", BUY, 1)]}), "x", cfg("VX.c.0", end="2024-03-21"), 1, store=s2)
    assert r2.stats["n_roll_held"] == 1 and r2.stats["n_expiry_settled"] == 0 and r2.stats["final_positions"] == {"VX.c.0": 1}
    assert set(r2.fills["tag"]) == {"", "roll"} and "kind" in r2.settlements.columns


def test_es_dated_contract_without_a_set_row_settles_at_its_own_settle_with_a_warning(tmp_path, caplog) -> None:
    """Store without an SPX.SET row for the expiry date: the documented substitute (the contract's own expiry-date
    settle) is used and logged (docs/infra/engine.md 'Expiry'); tests/test_spx_set.py covers the SET path."""
    a = bars([5150, 5151, 5152, 5153], [5151, 5152, 5153, 5154], start=pd.Timestamp("2024-03-14T13:30:00Z"),
             phase="rth", contract=1, instrument=ES, source=SRC)
    b = bars([5160, 5161], [5161, 5162], start=pd.Timestamp("2024-03-15T12:00:00Z"), phase="eth", contract=1,
             instrument=ES, source=SRC, seq0=10)
    s = make_store(tmp_path, [a, b], [daily(ES, "2024-03-15", 5170.0)])
    with caplog.at_level("WARNING", logger="src.backtest.event_driven"):
        r = run(ScriptAt({"2024-03-14T13:31:01": [Order(ES, BUY, 1)]}), "x", cfg(ES, "2024-03-14", "2024-03-15"), 1, store=s)
    assert "no SPX.SET value on 2024-03-15" in caplog.text and "substitute" in caplog.text
    assert r.stats["net_pnl"] == pytest.approx((5170 - 5152) * 50.0, abs=1e-8) and r.stats["final_positions"] == {}
    ef = _expiry_fills(r)
    assert list(ef["price"]) == [5170.0] and ef["ts"].iloc[0] == pd.Timestamp("2024-03-15T12:02:00Z")


def test_dated_ids_are_validated_against_the_calendar_rules(tmp_path) -> None:
    assert expiry_date(VX) == pd.Timestamp("2024-03-20").date() and expiry_date(ES) == pd.Timestamp("2024-03-15").date()
    assert expiry_date("VX.c.0") is None and expiry_date("ES.c.0") is None and expiry_date("SPX") is None
    for bad in ("VX.F.2024-03-21", "ES.F.2024-03-14", "ES.F.2024-04-19"):
        with pytest.raises(ConfigError):
            expiry_date(bad)
    s = make_store(tmp_path, [f.assign(instrument_id="VX.F.2024-03-21") for f in vx_bars()])
    with pytest.raises(ConfigError):
        run(ScriptAt({}), "x", cfg("VX.F.2024-03-21"), 1, store=s)


def test_expiry_is_deterministic_and_resumable(st) -> None:
    c = cfg(frictionless=False, costs=STUB)
    r1 = run(ScriptAt(BUY_1), "x", c, 1, store=st)
    r2 = run(ScriptAt(BUY_1), "x", c, 1, store=st)
    ck = run(ScriptAt(BUY_1), "x", c, 1, store=st, stop_after=6)
    r3 = run(None, "x", c, 1, store=st, resume=ck)
    assert r1.digest() == r2.digest() == r3.digest()
    assert r1.stats["n_expiry_settled"] == 1 and _expiry_fills(r1)["fees"].iloc[0] == 0.0


# --------------------------------------------------------------------------- B13 across expiry
class Stream:
    """Random orders on the 03-19 RTH bars (bar i = i-th RTH bar) and on the expiry-morning bars (i >= 5)."""

    def __init__(self, orders: list[list[tuple]]) -> None:
        self.orders = orders

    def on_bar(self, ctx: Context) -> None:
        d = ctx.now - pd.Timedelta(seconds=61)
        i = int((d - D1) / pd.Timedelta(minutes=1)) if d < D2 else 5 + int((d - D2) / pd.Timedelta(minutes=1))
        for side, qty in self.orders[i] if i < len(self.orders) else []:
            ctx.submit(Order(VX, side, qty))


order_s = hst.tuples(hst.sampled_from([BUY, SELL]), hst.integers(1, 3))
stream_s = hst.lists(hst.lists(order_s, max_size=2), min_size=0, max_size=8)


@settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(stream=stream_s, frictionless=hst.booleans())
def test_conservation_holds_across_expiry(st, stream, frictionless) -> None:
    """sum(fills.qty) == 0 == final position, cash == cash_0 - notional - fees - cost_as_cash, pnl == cash delta;
    the expiry fill is exactly the position held after the last bar, at the SOQ, costless; pnl_daily sums to net."""
    c = cfg(frictionless=frictionless, costs=STUB, strategy_phases=["rth", "eth"],
            risk={"max_abs_position": 6, "max_order_qty": 3})
    r = run(Stream(stream), "x", c, 1, store=st)  # Account.check() after every fill and settlement
    f = r.fills
    sign = f["side"].map({"buy": 1, "sell": -1})
    assert int((sign * f["qty"]).sum()) == 0 and r.stats["final_positions"] == {}
    cash = 1_000_000 - float((sign * f["qty"] * f["price"] * 1000.0).sum()) - float(f["fees"].sum()) - float(f["cost_as_cash"].sum())
    assert abs(r.cash.iloc[-1] - cash) < 1e-6 and abs(r.stats["net_pnl"] - (cash - 1_000_000)) < 1e-6
    verify_against_fills(f, 1_000_000, {VX: 1000.0}, float(r.cash.iloc[-1]), r.stats["final_positions"])
    ef = f[f["tag"] == "expiry"]
    held = int((sign * f["qty"])[f["tag"] != "expiry"].sum())
    assert r.stats["n_expiry_settled"] == (1 if held != 0 else 0) and len(ef) == (1 if held != 0 else 0)
    if held != 0:
        assert int(ef["qty"].iloc[0]) == abs(held) and ef["price"].iloc[0] == SOQ and ef["fees"].iloc[0] == 0.0
        assert ef["ts"].iloc[0] == T_EXPIRY and (ef["ts"] > ef["order_ts"]).all()
        assert list(r.settlements["kind"])[-1] == "expiry" and int(r.settlements["position"].iloc[-1]) == 0
        assert abs(float(r.pnl_daily.sum()) - r.stats["net_pnl"]) < 1e-6
    assert (r.orders["status"] != "open_at_end").all()  # nothing survives expiry: filled / rejected / expired
    assert r.positions["ts"].is_monotonic_increasing
    if frictionless:
        assert r.stats["gross_pnl"] == r.stats["net_pnl"]
