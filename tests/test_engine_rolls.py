"""Held contract rolls on a continuous series (B11 groundwork, B13 conservation across the roll).

Rule (docs/infra/engine.md, 'Rolls'): when ``contract_id`` changes with a position open, the engine closes the
outgoing contract at its last print (close of its last bar) and reopens the same signed quantity in the incoming
contract at its first print (open of its first bar); two fills with order_id 0, liquidity/tag 'roll', each costed
through the cost model unless frictionless. The calendar spread between the two prints never enters PnL.

Fixture (tests/engine_util): RTH minute bars from BASE, contract 1 on bars 0-5 and contract 2 on bars 6-9.
buy 2 on bar 1 (now = bar 1 + 61 s) -> fills at the open of bar 3 = 4505. Roll at bar 6: out at close(bar 5) = 4509,
in at open(bar 6) = 4510; final mark close(bar 9) = 4516.
    frictionless pnl = 2*(4509-4505)*50 + 2*(4516-4510)*50 = 400 + 600 = 1000   (the engine used to book
    2*(4516-4505)*50 = 1100, i.e. the +1 point jump between the two contracts)
"""
from __future__ import annotations

import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings, strategies as hst

from src.backtest.accounting import verify_against_fills
from src.backtest.event_driven import run
from src.backtest.strategy_api import BUY, SELL, Context, Order
from tests.engine_util import BASE, CLOSES, OPENS, Scripted, bars, cfg, make_store

CONTRACTS = [1] * 6 + [2] * 4
STUB = {"path": "configs/costs_stub.yaml"}  # half spread rth 0.5 tick * 0.25 * $50 = 6.25/contract, fee 2.0/contract


def E(side, qty, **kw):
    return Order("ES.c.0", side, qty, **kw)


@pytest.fixture()
def st(tmp_path):
    return make_store(tmp_path, [bars(OPENS, CLOSES, contract=CONTRACTS)])


def _roll_fills(r):
    f = r.fills
    return f[f["tag"] == "roll"].reset_index(drop=True)


def test_frictionless_roll_two_legs_quantity_preserved_spread_not_pnl(st) -> None:
    r = run(Scripted({1: [E(BUY, 2)]}), "x", cfg(), 1, store=st)
    assert r.stats["n_roll_held"] == 1 and r.stats["final_positions"] == {"ES.c.0": 2}
    assert r.stats["net_pnl"] == pytest.approx(1000.0, abs=1e-8)
    rf = _roll_fills(r)
    assert len(r.fills) == 3 and len(rf) == 2
    assert list(rf["side"]) == ["sell", "buy"] and list(rf["qty"]) == [2, 2]
    assert list(rf["price"]) == [4509.0, 4510.0]                      # last print of contract 1, first print of contract 2
    assert list(rf["contract_id"]) == [1, 2]
    assert list(rf["order_id"]) == [0, 0] and set(rf["liquidity"]) == {"roll"}
    assert list(rf["ts"]) == [BASE + pd.Timedelta(minutes=6), BASE + pd.Timedelta(minutes=6)]  # end of bar 5 / open of bar 6
    assert list(rf["signal_ts"]) == [BASE + pd.Timedelta(minutes=5)] * 2 and (rf["ts"] > rf["order_ts"]).all()
    assert rf[["half_spread", "impact", "fees", "cost_as_cash"]].to_numpy().sum() == 0.0
    assert len(r.orders) == 1  # roll legs are not orders


def test_short_position_rolls_with_mirrored_legs(st) -> None:
    r = run(Scripted({1: [E(SELL, 2)]}), "x", cfg(), 1, store=st)
    rf = _roll_fills(r)
    assert list(rf["side"]) == ["buy", "sell"] and list(rf["qty"]) == [2, 2] and list(rf["price"]) == [4509.0, 4510.0]
    assert r.stats["final_positions"] == {"ES.c.0": -2} and r.stats["net_pnl"] == pytest.approx(-1000.0, abs=1e-8)


def test_roll_legs_are_costed_through_the_cost_model(st) -> None:
    r = run(Scripted({1: [E(BUY, 2)]}), "x", cfg(frictionless=False, costs=STUB), 1, store=st)
    rf = _roll_fills(r)
    assert len(rf) == 2 and list(rf["qty"]) == [2, 2]
    assert list(rf["fees"]) == [4.0, 4.0] and list(rf["half_spread"]) == [12.5, 12.5]
    assert (rf["impact"] > 0).all() and (rf["cost_as_cash"] == 0).all()
    # moved against the trader from the print and inside the bar's range
    assert 4505.0 < rf.loc[0, "price"] < 4509.0 and 4510.0 < rf.loc[1, "price"] < 4512.0
    assert r.stats["gross_pnl"] == pytest.approx(1000.0, abs=1e-8)
    assert r.stats["net_pnl"] == pytest.approx(1000.0 - r.stats["costs_paid"], abs=1e-8)
    assert r.stats["costs_paid"] == pytest.approx(float((r.fills["half_spread"] + r.fills["impact"] + r.fills["fees"]).sum()))


def test_roll_leg_above_participation_cap_is_split_at_the_same_print(st) -> None:
    # stub cap 10 % of ADV; ADV fallback 20 -> at most 2 contracts per fill. Position 4 (built 2 + 2 by on_cap split).
    c = cfg(frictionless=False, costs=STUB, adv={"fallback": 20}, fill={"on_cap": "split"},
            risk={"max_abs_position": 6, "max_order_qty": 4})
    r = run(Scripted({1: [E(BUY, 4)]}), "x", c, 1, store=st)
    assert r.stats["final_positions"] == {"ES.c.0": 4}
    rf = _roll_fills(r)
    assert list(rf["qty"]) == [2, 2, 2, 2] and list(rf["side"]) == ["sell", "sell", "buy", "buy"]
    assert list(rf["contract_id"]) == [1, 1, 2, 2]


def test_no_position_at_the_boundary_means_no_roll_fills(st) -> None:
    r = run(Scripted({1: [E(BUY, 1)], 2: [E(SELL, 1)]}), "x", cfg(), 1, store=st)  # fills at bars 3 and 4, flat by bar 6
    assert r.stats["n_roll_held"] == 0 and len(_roll_fills(r)) == 0 and len(r.fills) == 2


def test_roll_is_deterministic_and_resumable(st) -> None:
    r1 = run(Scripted({1: [E(BUY, 2)]}), "x", cfg(frictionless=False, costs=STUB), 1, store=st)
    r2 = run(Scripted({1: [E(BUY, 2)]}), "x", cfg(frictionless=False, costs=STUB), 1, store=st)
    ck = run(Scripted({1: [E(BUY, 2)]}), "x", cfg(frictionless=False, costs=STUB), 1, store=st, stop_after=5)
    r3 = run(None, "x", cfg(frictionless=False, costs=STUB), 1, store=st, resume=ck)
    assert r1.digest() == r2.digest() == r3.digest()


# --------------------------------------------------------------------------- B13 across the roll
class Stream:
    def __init__(self, orders: list[list[tuple]]) -> None:
        self.orders = orders

    def on_bar(self, ctx: Context) -> None:
        i = int((ctx.now - BASE - pd.Timedelta(seconds=61)) / pd.Timedelta(minutes=1))
        for side, qty in self.orders[i] if i < len(self.orders) else []:
            ctx.submit(Order("ES.c.0", side, qty))


order_s = hst.tuples(hst.sampled_from([BUY, SELL]), hst.integers(1, 3))
stream_s = hst.lists(hst.lists(order_s, max_size=2), min_size=0, max_size=8)


@settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(stream=stream_s, frictionless=hst.booleans())
def test_conservation_holds_across_the_roll(st, stream, frictionless) -> None:
    """sum(fills.qty) == position, cash == cash_0 - notional - fees - cost_as_cash, pnl == cash delta + MTM; and the
    roll legs net to zero quantity, so they never change the position."""
    c = cfg(frictionless=frictionless, costs=STUB, risk={"max_abs_position": 6, "max_order_qty": 3})
    r = run(Stream(stream), "x", c, 1, store=st)  # Account.check() after every fill
    f = r.fills
    sign = f["side"].map({"buy": 1, "sell": -1})
    pos = int((sign * f["qty"]).sum())
    assert pos == r.stats["final_positions"].get("ES.c.0", 0)
    cash = 1_000_000 - float((sign * f["qty"] * f["price"] * 50.0).sum()) - float(f["fees"].sum()) - float(f["cost_as_cash"].sum())
    assert abs(r.cash.iloc[-1] - cash) < 1e-6
    assert abs(r.stats["net_pnl"] - ((cash - 1_000_000) + pos * CLOSES[-1] * 50.0)) < 1e-6
    verify_against_fills(f, 1_000_000, {"ES.c.0": 50.0}, float(r.cash.iloc[-1]), r.stats["final_positions"])
    rf = f[f["tag"] == "roll"]
    held = int((sign * f["qty"])[(f["tag"] != "roll") & (f["ts"] < BASE + pd.Timedelta(minutes=6))].sum())
    assert r.stats["n_roll_held"] == (1 if held != 0 else 0)
    assert int((rf["side"].map({"buy": 1, "sell": -1}) * rf["qty"]).sum()) == 0
    assert int(rf.loc[rf["contract_id"] == 1, "qty"].sum()) == abs(held) == int(rf.loc[rf["contract_id"] == 2, "qty"].sum())
    assert (rf["order_id"] == 0).all() and (rf["ts"] > rf["order_ts"]).all()
    if frictionless:
        assert r.stats["gross_pnl"] == r.stats["net_pnl"]
