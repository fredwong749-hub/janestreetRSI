"""B13: accounting conservation as hypothesis property tests (random order streams), plus Account unit tests."""
from __future__ import annotations

import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings, strategies as hst

from src.backtest.accounting import Account, InvariantError, point_value, verify_against_fills
from src.backtest.event_driven import run
from src.backtest.strategy_api import BUY, LIMIT, MARKET, SELL, Context, Order
from tests.engine_util import BASE, bars, cfg, make_store

N = 40
_rng_opens = [4500 + ((i * 7) % 13) - 6 + i // 5 for i in range(N)]
_rng_closes = [o + ((i * 5) % 7) - 3 for i, o in enumerate(_rng_opens)]
PHASES = ["rth"] * 25 + ["eth"] * 15

_STORE: dict[str, object] = {}


def store(tmp_path_factory):
    if "s" not in _STORE:
        _STORE["s"] = make_store(tmp_path_factory.mktemp("prop"), [bars(_rng_opens, _rng_closes, phase=PHASES,
                                                                       contract=[1] * 30 + [2] * 10, volume=500)])
    return _STORE["s"]


class Stream:
    """Replays a random order stream: orders[i] is a list of (side, qty, type, limit_offset, ttl) for bar i."""

    def __init__(self, orders: list[list[tuple]]) -> None:
        self.orders = orders

    def on_bar(self, ctx: Context) -> None:
        i = int((ctx.now - BASE - pd.Timedelta(seconds=61)) / pd.Timedelta(minutes=1))
        if i >= len(self.orders):
            return
        last = float(ctx.as_of("ES.c.0", ["close"], table="bars_1m", lookback=pd.Timedelta(minutes=5))["close"].iloc[-1])
        for side, qty, typ, off, ttl in self.orders[i]:
            if typ == LIMIT:
                ctx.submit(Order("ES.c.0", side, qty, LIMIT, round(last + off, 2), ttl))
            else:
                ctx.submit(Order("ES.c.0", side, qty))
        if i % 11 == 10:  # exercise cancellation of whatever is still open
            for oid in range(1, 4):
                ctx.cancel(oid)


order_s = hst.tuples(hst.sampled_from([BUY, SELL]), hst.integers(1, 4), hst.sampled_from([MARKET, LIMIT]),
                     hst.floats(-6, 6, allow_nan=False, allow_infinity=False), hst.integers(1, 4))
stream_s = hst.lists(hst.lists(order_s, max_size=2), min_size=0, max_size=25)


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(stream=stream_s, frictionless=hst.booleans(), on_cap=hst.sampled_from(["reject", "split"]),
       latency=hst.integers(1, 3), adv=hst.sampled_from([20, 1000]))
def test_accounting_invariants_hold_on_every_random_run(tmp_path_factory, stream, frictionless, on_cap, latency, adv) -> None:
    s = store(tmp_path_factory)
    c = cfg(frictionless=frictionless, costs={"path": "configs/costs_stub.yaml"}, fill={"on_cap": on_cap, "latency_bars": latency},
            adv={"fallback": adv}, risk={"max_abs_position": 6, "max_order_qty": 4})
    r = run(Stream(stream), "x", c, 1, store=s)  # Account.check() runs after every fill / settlement; and at the end
    f = r.fills
    sign = f["side"].map({"buy": 1, "sell": -1})
    pos = int((sign * f["qty"]).sum())
    assert pos == r.stats["final_positions"].get("ES.c.0", 0)  # sum(fill qty) == position
    notional = float((sign * f["qty"] * f["price"] * 50.0).sum())
    cash = 1_000_000 - notional - float(f["fees"].sum()) - float(f["cost_as_cash"].sum())  # cash_t == cash_0 - notional - fees - cost booked as cash
    assert abs(r.cash.iloc[-1] - cash) < 1e-6 if len(r.cash) else True
    last_close = _rng_closes[-1]
    mtm = pos * last_close * 50.0
    assert abs(r.stats["net_pnl"] - ((cash - 1_000_000) + mtm)) < 1e-6  # pnl == cash delta + MTM
    assert abs(r.pnl_daily.sum() + r.stats["pnl_after_last_settlement"] - r.stats["net_pnl"]) < 1e-6
    verify_against_fills(f, 1_000_000, {"ES.c.0": 50.0}, float(r.cash.iloc[-1]), r.stats["final_positions"])
    if frictionless:
        assert f["fees"].eq(0).all() and r.stats["gross_pnl"] == r.stats["net_pnl"]
    # the intraday record is conservative too: equity_t = cash_t - cash_0 + pos_t * mark_t * pv
    p = r.positions
    eq = (p["cash"] - 1_000_000) + p["position"] * p["mark"] * 50.0
    assert (eq - p["pnl_total"]).abs().max() < 1e-6 if len(p) else True


@settings(max_examples=200, deadline=None)
@given(events=hst.lists(hst.one_of(
    hst.tuples(hst.just("fill"), hst.sampled_from([1, -1]), hst.integers(1, 5), hst.floats(1000, 6000), hst.floats(0, 5)),
    hst.tuples(hst.just("mark"), hst.just(0), hst.just(0), hst.floats(1000, 6000), hst.just(0.0)),
    hst.tuples(hst.just("settle"), hst.just(0), hst.just(0), hst.floats(1000, 6000), hst.just(0.0))), max_size=40))
def test_account_invariants_after_every_event(events) -> None:
    a = Account(1e6, {"ES.c.0": 50.0})
    for kind, sign, qty, px, fee in events:
        if kind == "fill":
            a.apply_fill("ES.c.0", sign, qty, px, fee)
        elif kind == "mark":
            a.set_mark("ES.c.0", px)
        else:
            a.set_mark("ES.c.0", px)
            a.settle("ES.c.0", px)
        a.check()
    assert a.n_events == sum(e[0] != "mark" for e in events)


def test_account_known_numbers() -> None:
    a = Account(1000.0, {"ES.c.0": 50.0})
    a.apply_fill("ES.c.0", 1, 2, 4500.0, 4.0)
    a.set_mark("ES.c.0", 4510.0)
    assert a.cash == 1000.0 - 2 * 4500 * 50 - 4 and a.unrealized() == 2 * 10 * 50 and a.pnl_total() == 1000.0 - 4
    assert a.settle("ES.c.0", 4510.0) == 1000.0 and a.lot_ref["ES.c.0"] == 4510.0
    a.apply_fill("ES.c.0", -1, 3, 4520.0, 0.0)  # closes 2 (realized 2*20*50) and flips to short 1 at 4520
    assert a.pos["ES.c.0"] == -1 and a.avg["ES.c.0"] == 4520.0 and a.realized == 2 * 20 * 50
    assert a.vm_account == 1000.0 + 2 * 10 * 50  # settled VM + closing leg realised vs the settlement reference
    a.set_mark("ES.c.0", 4500.0)
    assert a.pnl_total() == (2 * 20 * 50 + 1 * 20 * 50) - 4
    a.apply_fill("ES.c.0", 1, 1, 4500.0, 0.0)
    assert a.pos["ES.c.0"] == 0 and "ES.c.0" not in a.avg


def test_account_detects_corruption_and_bad_inputs() -> None:
    a = Account(1000.0, {"ES.c.0": 50.0})
    a.apply_fill("ES.c.0", 1, 1, 4500.0, 1.0)
    a.cash += 5.0
    with pytest.raises(InvariantError):
        a.check()
    b = Account(1000.0, {"ES.c.0": 50.0})
    b.apply_fill("ES.c.0", 1, 1, 4500.0, 1.0)
    b.pos["ES.c.0"] = 3
    with pytest.raises(InvariantError):
        b.check()
    c = Account(1000.0, {"ES.c.0": 50.0})
    c.apply_fill("ES.c.0", 1, 1, 4500.0, 1.0)
    c.set_mark("ES.c.0", 4500.0)
    c.realized += 1.0
    with pytest.raises(InvariantError):
        c.check()
    for bad in ((1, 0, 4500.0, 0.0), (0, 1, 4500.0, 0.0), (1, 1, -1.0, 0.0), (1, 1, 4500.0, -1.0)):
        with pytest.raises(ValueError):
            Account(1000.0, {"ES.c.0": 50.0}).apply_fill("ES.c.0", *bad)
    c.set_mark("ES.c.0", -5.0)  # ignored
    assert c.mark["ES.c.0"] == 4500.0
    f = pd.DataFrame({"instrument": ["ES.c.0"], "side": ["buy"], "qty": [1], "price": [4500.0], "fees": [1.0]})
    with pytest.raises(InvariantError):
        verify_against_fills(f, 1000.0, {"ES.c.0": 50.0}, 1000.0 - 4500 * 50 - 1.0, {"ES.c.0": 2})
    with pytest.raises(InvariantError):
        verify_against_fills(f, 1000.0, {"ES.c.0": 50.0}, 5.0, {"ES.c.0": 1})
    assert point_value("ES.c.0") == 50.0 and point_value("VX.F.2020-04-15") == 1000.0
    assert point_value("X.1", {"X.1": 7}) == 7.0
    with pytest.raises(KeyError):
        point_value("ZZ.1")
