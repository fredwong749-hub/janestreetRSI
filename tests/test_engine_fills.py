"""B4 fault injection + fill-model rules + engine scenarios (risk, cancel, expiry, settlement, rolls)."""
from __future__ import annotations

import pandas as pd
import pytest
import yaml

from src.backtest.event_driven import run
from src.backtest.fills import CostError, FillModel, OrderState, Reject, instrument_kind
from src.backtest.strategy_api import BUY, LIMIT, SELL, Context, Order
from tests.engine_util import BASE, CLOSES, OPENS, Scripted, bars, cfg, make_store

COSTED = {"frictionless": False, "costs": {"path": "configs/costs_stub.yaml"}}


@pytest.fixture()
def st(tmp_path):
    return make_store(tmp_path, [bars(OPENS, CLOSES)])


def E(side, qty, **kw):
    return Order("ES.c.0", side, qty, **kw)


# --------------------------------------------------------------------------- B4: never a signal-bar / zero-latency fill
@pytest.mark.parametrize("latency", [1, 2, 3])
def test_never_fills_on_the_signal_bar_or_before_it_could_be_known(st, latency) -> None:
    script = {i: [E(BUY if i % 2 == 0 else SELL, 1)] for i in range(0, 7)}
    r = run(Scripted(script), "x", cfg(fill={"latency_bars": latency}, risk={"max_abs_position": 9, "max_order_qty": 9}), 1, store=st)
    assert len(r.fills) == int((r.orders["status"] == "filled").sum()) >= 5
    for _, f in r.fills.iterrows():
        sig_bar_open = f["signal_ts"] - pd.Timedelta(seconds=61)
        assert f["ts"] > f["signal_ts"] - pd.Timedelta(seconds=61)  # strictly after the signal bar's open
        assert f["ts"] >= f["signal_ts"] + pd.Timedelta(minutes=latency - 1)  # not before the order could arrive
        assert f["ts"] >= sig_bar_open + pd.Timedelta(minutes=1)  # never the signal bar itself
    # default latency 1: signal bar k -> fill at the open of bar k+2 (bar k+1 opened before the signal was visible)
    r1 = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(), 1, store=st)
    assert r1.fills.iloc[0]["ts"] == BASE + pd.Timedelta(minutes=3)


def test_zero_latency_never_fills_on_or_before_the_signal(st) -> None:
    # latency 0 = no EXTRA latency; the earliest fill is still the open of bar k+2 (bar k+1 opened before the signal)
    r0 = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(fill={"latency_bars": 0}), 1, store=st)
    r1 = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(), 1, store=st)
    assert r0.fills.iloc[0]["ts"] == r1.fills.iloc[0]["ts"] == BASE + pd.Timedelta(minutes=3)
    assert (r0.fills["ts"] > r0.fills["order_ts"]).all()
    assert r0.stats["latency_bars"] == 0 and r0.stats["effective_latency_bars"] == 1
    with pytest.raises(ValueError):
        run(Scripted({1: [E(BUY, 1)]}), "x", cfg(fill={"latency_bars": -1}), 1, store=st)


def test_order_after_the_last_bar_never_fills(st) -> None:
    r = run(Scripted({9: [E(BUY, 1)], 8: [E(BUY, 1)]}), "x", cfg(), 1, store=st)
    assert len(r.fills) == 0 and set(r.orders["status"]) == {"open_at_end"}


def test_index_and_option_orders_are_never_filled(tmp_path) -> None:
    spx = bars(OPENS, CLOSES, instrument="SPX", source="hf.thillsss.spx_1m", volume=None)
    s = make_store(tmp_path, [bars(OPENS, CLOSES), spx])
    r = run(Scripted({1: [Order("SPX", BUY, 1), E(BUY, 1), Order("OPT.SPX.C.4500", BUY, 1)]}), "x",
            cfg(instruments=["ES.c.0", "SPX"]), 1, store=s)
    o = r.orders
    assert (o[o["instrument"] == "SPX"]["status"] == "rejected").all()
    assert o[o["instrument"] == "SPX"]["reason"].str.startswith("no_tradable_print").all()
    assert (o[o["instrument"] == "OPT.SPX.C.4500"]["reason"] == "instrument_not_in_run").all()
    assert set(r.fills["instrument"]) == {"ES.c.0"}
    assert instrument_kind("OPT.SPX.C.4500") == "option" and instrument_kind("SPXW.C.4500") == "option"
    assert instrument_kind("ES.c.0") == "future" and instrument_kind("VX.F.2020-04-15") == "future" and instrument_kind("VIX") == "index"


def _fm(**kw):
    from src.backtest.costs_stub import CostModel

    return FillModel(CostModel.from_yaml("configs/costs_stub.yaml"), {"ES.c.0": 50.0, "OPT.X.C.1": 100.0}, **kw)


def _state(o: Order) -> OrderState:
    return OrderState(1, o, pd.Timestamp(0, tz="UTC"), 0, 0, o.qty)


BAR = {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 10, "session_phase": "rth"}


def test_option_needs_bid_ask_and_never_mid() -> None:
    fm = _fm()
    o = Order("OPT.X.C.1", BUY, 1)
    assert fm.execute(_state(o), BAR, 1e6) == Reject("option_requires_bid_ask")
    ex = fm.execute(_state(o), {**BAR, "bid": 1.0, "ask": 1.4, "mid": 1.2}, 1e6)
    assert ex.price == 1.4 and ex.liquidity == "quote"
    assert fm.execute(_state(Order("OPT.X.C.1", SELL, 1)), {**BAR, "bid": 1.0, "ask": 1.4}, 1e6).price == 1.0
    assert fm.execute(_state(o), {**BAR, "bid": 0.0, "ask": 1.4}, 1e6) == Reject("option_requires_bid_ask")
    assert fm.execute(_state(Order("SPX", BUY, 1)), BAR, 1e6) == Reject("no_tradable_print:index")


def test_zero_cost_requires_the_frictionless_flag(tmp_path, st) -> None:
    from src.backtest.costs_stub import CostBreakdown

    class Zero:
        participation_cap = 0.1

        def quote(self, order, bar, phase, adv, sigma=None):
            return CostBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    with pytest.raises(CostError):
        FillModel(Zero(), {"ES.c.0": 50.0}).execute(_state(Order("ES.c.0", BUY, 1)), BAR, 1e6)
    r = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(), 1, store=st)  # explicit FRICTIONLESS
    assert r.stats["frictionless"] is True and r.fills["total_expensive"].eq(0).all()
    r2 = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(**COSTED), 1, store=st)
    assert r2.stats["frictionless"] is False and (r2.fills["fees"] > 0).all()


def test_bad_fill_model_options() -> None:
    with pytest.raises(ValueError):
        _fm(impact_for_fill="linear")
    with pytest.raises(ValueError):
        _fm(on_cap="fill_anyway")
    assert FillModel(None, {}, True).cap == float("inf")


def test_impact_model_selection_changes_the_price(st) -> None:
    px = {}
    for m in ("sqrt_Y1", "sqrt_Y05", "almgren"):
        r = run(Scripted({1: [E(BUY, 3)]}), "x", cfg(**COSTED, fill={"impact": m}), 1, store=st)
        f = r.fills.iloc[0]
        px[m] = f["price"]
        assert f["impact"] == f[{"sqrt_Y1": "impact_sqrt_Y1", "sqrt_Y05": "impact_sqrt_Y05", "almgren": "impact_almgren"}[m]]
    assert px["sqrt_Y1"] > px["sqrt_Y05"] > OPENS[3]


# --------------------------------------------------------------------------- limit orders
def test_limit_rules(st) -> None:
    # bar 3: open 4505 high 4507 low 4504. Signal on bar 1 -> eligible at bar 3.
    def one(o: Order, **c):
        return run(Scripted({1: [o]}), "x", cfg(**c), 1, store=st)

    r = one(E(BUY, 1, type=LIMIT, limit_price=4504.5))  # trades through (low 4504 < 4504.5): passive fill at L
    assert r.fills.iloc[0]["price"] == 4504.5 and r.fills.iloc[0]["liquidity"] == "passive_limit"
    r = one(E(BUY, 1, type=LIMIT, limit_price=4504.0))  # touch only: no fill, expires
    assert len(r.fills) == 0 and r.orders.iloc[0]["status"] == "expired"
    r = one(E(BUY, 1, type=LIMIT, limit_price=4510.0))  # marketable at the open: fills at the open, never above L
    assert r.fills.iloc[0]["price"] == 4505.0 and r.fills.iloc[0]["liquidity"] == "marketable_limit"
    r = one(E(SELL, 1, type=LIMIT, limit_price=4506.5))  # sell trades through (high 4507 > 4506.5)
    assert r.fills.iloc[0]["price"] == 4506.5
    r = one(E(SELL, 1, type=LIMIT, limit_price=4507.0))  # touch only
    assert len(r.fills) == 0
    r = one(E(SELL, 1, type=LIMIT, limit_price=4500.0))  # marketable sell at the open (4505 >= 4500)
    assert r.fills.iloc[0]["price"] == 4505.0
    # costs: marketable limit is capped at L; passive fill pays fees only
    r = one(E(BUY, 1, type=LIMIT, limit_price=4505.0), **COSTED)
    assert r.fills.iloc[0]["price"] == 4505.0
    r = one(E(BUY, 1, type=LIMIT, limit_price=4504.5), **COSTED)
    f = r.fills.iloc[0]
    assert f["price"] == 4504.5 and f["half_spread"] == 0 and f["impact"] == 0 and f["fees"] == 2.0
    r = one(E(SELL, 1, type=LIMIT, limit_price=4500.0), **COSTED)  # marketable sell: open minus costs, floored at L
    f = r.fills.iloc[0]
    assert f["price"] == 4505.0 - (f["half_spread"] + f["impact"]) / 50.0 and f["price"] >= 4500.0


def test_limit_ttl_keeps_the_order_live(st) -> None:
    # bars 3..: lows are 4504, 4505(4506-1), 4505, ... ; a buy limit at 4504.2 fills on bar 3 only if ttl>=1 (low 4504)
    r = run(Scripted({1: [E(BUY, 1, type=LIMIT, limit_price=4503.0, ttl_bars=5)]}), "x", cfg(), 1, store=st)
    assert len(r.fills) == 0 and r.orders.iloc[0]["status"] == "expired"
    # sell limit 4507.5: bar 3 (high 4507) does not reach it, bar 4 (open 4507, high 4508) trades through it
    r = run(Scripted({1: [E(SELL, 1, type=LIMIT, limit_price=4507.5, ttl_bars=2)]}), "x", cfg(), 1, store=st)
    assert len(r.fills) == 1 and r.fills.iloc[0]["ts"] == BASE + pd.Timedelta(minutes=4) and r.fills.iloc[0]["price"] == 4507.5
    r = run(Scripted({1: [E(SELL, 1, type=LIMIT, limit_price=4507.5, ttl_bars=1)]}), "x", cfg(), 1, store=st)
    assert len(r.fills) == 0 and r.orders.iloc[0]["status"] == "expired"


def test_order_validation() -> None:
    for kw in ({"side": "hold"}, {"qty": 0}, {"qty": 1.5}, {"type": "stop"}, {"type": LIMIT}, {"limit_price": 1.0},
               {"type": LIMIT, "limit_price": -1.0}, {"ttl_bars": 0}):
        args = {"instrument": "ES.c.0", "side": BUY, "qty": 1, **kw}
        with pytest.raises(ValueError):
            Order(**args)
    assert Order("ES.c.0", SELL, 2).sign == -1


# --------------------------------------------------------------------------- participation cap
def _capped(tmp_path, on_cap):
    s = make_store(tmp_path, [bars(OPENS, CLOSES)])
    return s, cfg(**COSTED, fill={"on_cap": on_cap}, adv={"fallback": 20})  # cap 10% of 20 = 2 contracts


def test_cap_rejects_oversized_orders(tmp_path) -> None:
    s, c = _capped(tmp_path, "reject")
    r = run(Scripted({1: [E(BUY, 3), E(BUY, 2)]}), "x", c, 1, store=s)
    assert list(r.orders["status"]) == ["rejected", "filled"] and r.orders.iloc[0]["reason"] == "participation_cap"
    assert list(r.fills["qty"]) == [2]


def test_cap_splits_across_bars(tmp_path) -> None:
    s, c = _capped(tmp_path, "split")
    r = run(Scripted({1: [E(BUY, 5)]}), "x", c, 1, store=s)
    assert list(r.fills["qty"]) == [2, 2, 1]
    assert list(r.fills["ts"]) == [BASE + pd.Timedelta(minutes=m) for m in (3, 4, 5)]
    assert r.orders.iloc[0]["status"] == "filled" and r.orders.iloc[0]["filled_qty"] == 5
    s2 = make_store(tmp_path / "t", [bars(OPENS, CLOSES)])
    r = run(Scripted({1: [E(BUY, 5)]}), "x", cfg(**COSTED, fill={"on_cap": "split"}, adv={"fallback": 5}), 1, store=s2)
    assert len(r.fills) == 0 and r.orders.iloc[0]["reason"] == "participation_cap"  # cap_qty = 0: nothing can be split


# --------------------------------------------------------------------------- risk, cancel, expiry
def test_risk_limits(st) -> None:
    c = cfg(risk={"max_abs_position": 2, "max_order_qty": 2})
    r = run(Scripted({1: [E(BUY, 3), E(BUY, 2), E(BUY, 1)]}), "x", c, 1, store=st)
    assert list(r.orders["reason"]) == ["risk_max_order_qty", "", "risk_max_position"]
    assert r.stats["n_rejected"] == 2 and r.stats["final_positions"] == {"ES.c.0": 2}
    c = cfg(risk={"max_abs_position": {"default": 1}, "max_order_qty": 9})
    r = run(Scripted({1: [E(BUY, 2)]}), "x", c, 1, store=st)
    assert r.orders.iloc[0]["reason"] == "risk_max_position"


class Canceller:
    def __init__(self) -> None:
        self.oid = None
        self.r: list[bool] = []

    def on_bar(self, ctx: Context) -> None:
        i = int((ctx.now - BASE - pd.Timedelta(seconds=61)) / pd.Timedelta(minutes=1))
        if i == 1:
            self.oid = ctx.submit(E(BUY, 1))
        if i == 2:
            assert ctx.cancel(self.oid) is True
            assert ctx.cancel(self.oid) is False


def test_cancel_before_fill(st) -> None:
    r = run(Canceller(), "x", cfg(), 1, store=st)
    assert len(r.fills) == 0 and r.orders.iloc[0]["status"] == "cancelled"


def test_non_tradable_bars_and_expiry(tmp_path) -> None:
    ph = ["rth"] * 3 + ["eth"] * 12
    s = make_store(tmp_path, [bars(OPENS + OPENS[:5], CLOSES + CLOSES[:5], phase=ph)])
    sc = Scripted({1: [E(BUY, 1)]})
    r = run(sc, "x", cfg(fill={"max_wait_bars": 4}), 1, store=s)
    assert len(sc.seen) == 0  # (engine runs a copy) ...
    assert len(r.fills) == 0 and r.orders.iloc[0]["status"] == "expired" and "max_wait" in r.orders.iloc[0]["reason"]
    # with eth tradable the same order fills at bar 3
    r = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(tradable_phases=["rth", "eth"], strategy_phases=["rth"]), 1, store=s)
    assert len(r.fills) == 1 and r.fills.iloc[0]["ts"] == BASE + pd.Timedelta(minutes=3)


# --------------------------------------------------------------------------- settlement, rolls, multi-day
def test_variation_margin_settlement_at_session_end(tmp_path) -> None:
    ph = ["rth"] * 6 + ["eth"] * 4
    s = make_store(tmp_path, [bars(OPENS, CLOSES, phase=ph)])
    r = run(Scripted({1: [E(BUY, 2)]}), "x", cfg(), 1, store=s)
    # buy 2 at open of bar 3 (4505); last RTH bar is 5 with close 4509 -> settlement variation = 2*(4509-4505)*50 = 400
    assert len(r.settlements) == 1
    row = r.settlements.iloc[0]
    assert row["settle_price"] == 4509.0 and row["variation_margin"] == 400.0 and row["position"] == 2
    assert r.stats["variation_margin"] == 400.0  # the settled amount; the ETH tail is unsettled until the final settle rule
    # equity after the ETH bars: mark to last close 4516: 2*(4516-4505)*50
    assert abs(r.stats["net_pnl"] - 2 * (4516 - 4505) * 50) < 1e-8


def test_held_roll_is_counted(tmp_path) -> None:
    s = make_store(tmp_path, [bars(OPENS, CLOSES, contract=[1] * 6 + [2] * 4)])
    r = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(), 1, store=s)
    assert r.stats["n_roll_held"] == 1


def test_multi_day_and_settlement_gap(tmp_path) -> None:
    d1 = bars(OPENS, CLOSES)
    d2 = bars(OPENS, CLOSES, start=BASE + pd.Timedelta(days=1), seq0=10)
    s = make_store(tmp_path, [d1, d2])
    r = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(end="2024-03-05"), 1, store=s)
    assert len(r.settlements) == 2  # rth -> rth with a >12h gap settles the first session
    assert len(r.pnl_daily) == 2 and abs(r.pnl_daily.sum() - r.stats["net_pnl"]) < 1e-8
    assert list(r.pnl_daily.index.strftime("%Y-%m-%d")) == ["2024-03-04", "2024-03-05"]


def test_two_instruments_interleave_by_available_ts(tmp_path) -> None:
    spx = bars(OPENS, CLOSES, instrument="SPX", source="hf.thillsss.spx_1m", volume=None, delay_s=30)
    s = make_store(tmp_path, [bars(OPENS, CLOSES), spx])
    seen: list[pd.Timestamp] = []

    class Rec:
        def on_bar(self, ctx):
            seen.append(ctx.now)

    run(Rec(), "x", cfg(instruments=["ES.c.0", "SPX"], point_value={"ES.c.0": 50.0}), 1, store=s)
    assert len(seen) == 20 and seen == sorted(seen)


def test_no_data_in_window(tmp_path) -> None:
    s = make_store(tmp_path, [bars(OPENS, CLOSES)])
    r = run(Scripted({}), "x", cfg(start="2025-01-02", end="2025-01-03"), 1, store=s)
    assert r.stats["n_bars"] == 0 and len(r.pnl_daily) == 0 and len(r.fills) == 0 and r.stats["net_pnl"] == 0


def test_toy_strategy_loads_by_name_and_runs_on_real_data(store, tmp_path) -> None:
    from src.backtest.event_driven import _load_strategy

    s = _load_strategy("toy_fixed")
    c = yaml.safe_load(open("configs/backtest_toy.yaml"))
    c.update(start="2024-03-04", end="2024-03-05")
    r = run(s, store.snapshots()[-1], c, 1, store=store)
    r2 = run(s, store.snapshots()[-1], c, 1, store=store)
    assert r.digest() == r2.digest() and r.stats["n_fills"] > 0 and r.stats["final_positions"] == {}
    assert (r.fills["ts"].dt.tz_convert("America/New_York").dt.hour.between(9, 15)).all()


def test_real_cost_model_and_config_aliases(tmp_path, st) -> None:
    c = cfg(frictionless=False, costs={"path": "configs/costs.yaml", "version": "costs-1.4.0"})
    c.pop("fill", None)
    c["latency_bars"] = 1
    c["canonical_root"] = str(st.root)
    r = run(Scripted({1: [E(BUY, 2)]}), "x", c, 1)  # store from canonical_root alias
    f = r.fills.iloc[0]
    assert f["half_spread"] == 2 * 0.5 * 0.25 * 50  # 10:03 ET is rth_mid: half = 0.5 tick
    assert abs(f["fees"] - 2 * 2.33) < 1e-9 and f["impact_sqrt_Y1"] > f["impact_sqrt_Y05"] > 0
    assert abs(f["price"] - (OPENS[3] + (f["half_spread"] + f["impact"]) / (2 * 50.0))) < 1e-9
    assert r.stats["cost_model"] == "src.backtest.costs"
    with pytest.raises(ValueError):
        run(Scripted({}), "x", {**c, "latency_bars": -1}, 1)


def test_submit_accepts_a_mapping_of_order_fields(st) -> None:
    as_obj = run(Scripted({1: [E(BUY, 1)]}), "x", cfg(), 1, store=st)
    as_map = run(Scripted({1: [{"instrument": "ES.c.0", "side": "buy", "qty": 1, "type": "market"}]}), "x", cfg(), 1, store=st)
    assert as_map.digest() == as_obj.digest()
    with pytest.raises(TypeError):
        run(Scripted({1: [{"instrument": "ES.c.0", "side": "buy", "qty": 1, "price": 1.0}]}), "x", cfg(), 1, store=st)


def test_fill_price_stays_inside_the_bar_and_excess_cost_is_cash() -> None:
    from src.backtest.costs_stub import CostBreakdown

    class Big:  # 4 points of half spread + 6 points of impact per contract on ES (USD for the whole order)
        participation_cap = 0.1

        def quote(self, order, bar, phase, adv, sigma=None):
            q = order.qty
            return CostBreakdown(4 * 50.0 * q, 6 * 50.0 * q, 3 * 50.0 * q, 2 * 50.0 * q, 2.33 * q, (4 + 6) * 50.0 * q + 2.33 * q)

    bar = {"open": 100.0, "high": 103.0, "low": 95.0, "close": 101.0, "volume": 10.0, "session_phase": "rth"}
    fm = FillModel(Big(), {"ES.c.0": 50.0})
    buy = fm.execute(_state(Order("ES.c.0", BUY, 2)), bar, 1e6)
    assert buy.price == 103.0 and abs(buy.cash_cost - (110.0 - 103.0) * 2 * 50.0) < 1e-9
    sell = fm.execute(_state(Order("ES.c.0", SELL, 1)), bar, 1e6)
    assert sell.price == 95.0 and abs(sell.cash_cost - (95.0 - 90.0) * 50.0) < 1e-9
    # total slippage = in-price part + cash part = half_spread + impact, unchanged by the clamp
    assert abs((buy.price - 100.0) * 2 * 50.0 + buy.cash_cost - (buy.half_spread + buy.impact)) < 1e-9
    fits = fm.execute(_state(Order("ES.c.0", BUY, 1)), {**bar, "high": 120.0}, 1e6)
    assert fits.price == 110.0 and fits.cash_cost == 0.0
