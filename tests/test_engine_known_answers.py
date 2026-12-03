"""B1: known-answer tests (hand-computed PnL), plus cost-booking arithmetic."""
from __future__ import annotations

import pandas as pd
import pytest

from src.backtest.event_driven import run
from src.backtest.strategy_api import BUY, SELL, Order
from tests.engine_util import CLOSES, OPENS, Scripted, Silent, bars, cfg, make_store


@pytest.fixture()
def toy_store(tmp_path):
    return make_store(tmp_path, [bars(OPENS, CLOSES)])


def three_trades() -> Scripted:
    return Scripted({1: [Order("ES.c.0", BUY, 2)], 4: [Order("ES.c.0", SELL, 1)], 6: [Order("ES.c.0", SELL, 1)]})


def test_ten_bar_toy_three_trades_hand_computed(toy_store) -> None:
    """10 bars, 3 trades, frictionless. Data delay is 61 s, so a signal on bar k (visible at t_k + 61 s) is eligible
    at the first bar opening at or after that instant, bar k+2:
        buy 2 (signal bar 1)  -> fills at open of bar 3 = 4505
        sell 1 (signal bar 4) -> fills at open of bar 6 = 4510   realized (4510-4505)*50*1 = 250
        sell 1 (signal bar 6) -> fills at open of bar 8 = 4511   realized (4511-4505)*50*1 = 300
    pnl = 550, flat at the end. After bar 3 (close 4506) the open 2 lots are worth 2*(4506-4505)*50 = 100."""
    r = run(three_trades(), "toy", cfg(), 1, store=toy_store)
    assert r.stats["frictionless"] is True
    assert list(r.fills["price"]) == [4505.0, 4510.0, 4511.0]
    assert list(r.fills["qty"]) == [2, 1, 1]
    assert list(r.fills["ts"]) == [pd.Timestamp("2024-03-04T15:03:00Z"), pd.Timestamp("2024-03-04T15:06:00Z"),
                                   pd.Timestamp("2024-03-04T15:08:00Z")]
    assert abs(r.stats["net_pnl"] - 550.0) < 1e-8
    assert abs(r.pnl_daily.iloc[0] - 550.0) < 1e-8 and len(r.pnl_daily) == 1
    assert r.stats["final_positions"] == {}
    row3 = r.positions.iloc[3]
    assert row3["position"] == 2 and abs(row3["pnl_total"] - 100.0) < 1e-8
    assert abs(r.stats["realized_pnl"] - 550.0) < 1e-8 and abs(r.stats["variation_margin"] - 550.0) < 1e-8
    assert (r.fills["fees"] == 0).all() and (r.fills["half_spread"] == 0).all()
    assert abs(r.cash.iloc[-1] - (1_000_000 + 550.0)) < 1e-8


def test_zero_signal_means_no_fills_and_zero_pnl(toy_store) -> None:
    r = run(Silent(), "toy", cfg(frictionless=False, costs={"path": "configs/costs_stub.yaml"}), 1, store=toy_store)
    assert len(r.fills) == 0 and len(r.orders) == 0
    assert r.stats["n_fills"] == 0 and r.stats["net_pnl"] == 0.0
    assert (r.pnl_daily == 0.0).all() and (r.cash == 1_000_000).all()


def test_buy_and_hold_on_real_es_matches_bars(store) -> None:
    """Buy 1 ES on the first bar of 2024-03-04 RTH and hold to the end of 2024-03-05; frictionless.
    Expected = 50 * (last close - open of the eligible bar), computed here straight from the as-of bars."""

    class BuyHold:
        done = False

        def on_bar(self, ctx):
            if not self.done:
                self.done = True
                ctx.submit(Order("ES.c.0", BUY, 1))

    c = cfg(start="2024-03-04", end="2024-03-05")
    snap = store.snapshots()[-1]
    r = run(BuyHold(), snap, {**c, "allow_unregistered_snapshot": False}, 1, store=store)
    T = pd.Timestamp("2024-03-05T23:59:59.999999Z")
    b = store.as_of(T, "ES.c.0", ["open", "close", "session_phase"], table="bars_1m")
    b = b[(b["event_time"] >= pd.Timestamp("2024-03-04T00:00Z")) & b["close"].notna()].reset_index(drop=True)
    first = b[b["session_phase"] == "rth"].iloc[0]  # first rth bar: the strategy acts on it
    signal_avail = first["available_ts"]
    fill_bar = b[b["event_time"] >= signal_avail].iloc[0]
    expected = 50.0 * (b["close"].iloc[-1] - fill_bar["open"])
    assert len(r.fills) == 1 and r.fills.iloc[0]["price"] == fill_bar["open"]
    assert r.fills.iloc[0]["ts"] == fill_bar["event_time"]
    assert abs(r.stats["net_pnl"] - expected) < 1e-8
    # pnl_daily is settlement based: settled pnl + pnl after the last settlement == net
    assert abs(r.pnl_daily.sum() + r.stats["pnl_after_last_settlement"] - expected) < 1e-8
    assert r.stats["pnl_daily_basis"] == "settlement"
    assert r.stats["final_positions"] == {"ES.c.0": 1}


def test_costs_are_booked_exactly(toy_store) -> None:
    r = run(three_trades(), "toy", cfg(frictionless=False, costs={"path": "configs/costs_stub.yaml"}), 1, store=toy_store)
    assert r.stats["frictionless"] is False
    f = r.fills
    opens = {3: 4505.0, 6: 4510.0, 8: 4511.0}
    for (_, row), o in zip(f.iterrows(), opens.values()):
        sign = 1 if row["side"] == "buy" else -1
        assert abs(row["price"] - (o + sign * (row["half_spread"] + row["impact"]) / (row["qty"] * 50.0))) < 1e-9
        assert row["half_spread"] == 0.5 * 0.25 * 50 * row["qty"] and row["fees"] == 2.0 * row["qty"]
        assert row["impact_sqrt_Y1"] > row["impact_sqrt_Y05"] > 0 and row["impact_almgren"] > 0
        assert row["total_expensive"] >= row["half_spread"] + row["fees"]
    gross = 50.0 * ((4510 - 4505) + (4511 - 4505))
    paid = float((f["half_spread"] + f["impact"] + f["fees"]).sum())
    assert abs(r.stats["net_pnl"] - (gross - paid)) < 1e-8
    assert abs(r.stats["gross_pnl"] - gross) < 1e-8


def test_pnl_daily_is_settlement_to_settlement(store) -> None:
    """Buy-and-hold 2024-03-04..08: daily pnl == variation margin at each RTH settlement; sum == (last settle - fill) * pv."""
    from src.backtest.strategy_api import Order

    class BH:
        done = False

        def on_bar(self, ctx):
            if not self.done:
                ctx.submit(Order("ES.c.0", "buy", 1))
                self.done = True

    r = run(BH(), store.snapshots()[-1], {"instruments": ["ES.c.0"], "start": "2024-03-04", "end": "2024-03-08",
                                          "frictionless": True, "latency_bars": 1}, 1, store=store)
    s = r.settlements
    assert list(r.pnl_daily.index.strftime("%Y-%m-%d")) == ["2024-03-04", "2024-03-05", "2024-03-06", "2024-03-07", "2024-03-08"]
    assert abs(r.pnl_daily.to_numpy() - s["variation_margin"].to_numpy()).max() < 1e-9
    assert abs(r.pnl_daily.sum() - (s["settle_price"].iloc[-1] - r.fills["price"].iloc[0]) * 50.0) < 1e-9
