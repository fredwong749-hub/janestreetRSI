"""B6 on a MIXED book (INFRA-B-000006): ToyMixed (ToyFixed on ES.c.0 1-minute bars + a fixed short VX.c.0 daily leg)
event-driven vs its vectorized twins (ToyFixed twin for ES, ``toy_mixed.vectorized`` for the VX leg)."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest.event_driven import load_config, load_cost_model
from src.backtest.scenarios import _daily_rows, vec_vs_event_mixed
from src.data.store import Store
from src.strategies.toy_mixed import vectorized as mixed_twin
from tests.test_vec_vs_event import DAYS, _synthetic

REPO = Path(__file__).resolve().parents[1]
VX = "VX.c.0"
SRC = "scenario.synthetic"


def _mixed_store(root: Path, second_source: bool = True) -> Store:
    st = _synthetic(root)
    rows = [("2024-03-01", 14.00, 14.10, float("nan"), 1), ("2024-03-04", 14.20, 14.00, float("nan"), 1),
            ("2024-03-05", 14.05, 14.50, float("nan"), 1), ("2024-03-06", 14.60, 14.30, float("nan"), 2)]
    frames = [_daily_rows(VX, rows, avail_utc="22:01").assign(source="databento.xcbf.vx_ohlcv_1d.pub105")]
    if second_source:  # a second feed with different prints: the config must pick one
        frames.append(_daily_rows(VX, [(d, o + 0.02, c - 0.01, s, k) for d, o, c, s, k in rows], seq0=50)
                      .assign(source="databento.xcbf.vx_ohlcv_1d.pub106"))
    for f in frames:  # Databento-style: visible the same day 16:01 CT (22:01 UTC)
        f["available_ts"] = (pd.DatetimeIndex(f["event_time"]) + pd.Timedelta(hours=22, minutes=1)).as_unit("us")
        f["knowledge_from"] = f["available_ts"]
        st.append(f, table="futures_daily")
    return Store(root / "canonical")


def _cfg(**over) -> dict:
    c = {"instruments": ["ES.c.0", {"name": VX, "table": "futures_daily", "bar_seconds": 86400,
                                     "source": "databento.xcbf.vx_ohlcv_1d.pub105"}],
         "start": DAYS[0], "end": DAYS[-1], "table": "bars_1m",
         "costs": {"path": "configs/costs.yaml", "version": "costs-1.4.0"}, "frictionless": False,
         "fill": {"model": "next_open", "impact": "sqrt_Y1", "on_cap": "reject", "latency_bars": 1, "max_wait_bars": 60},
         "risk": {"max_abs_position": 1, "max_order_qty": 1}, "allow_unregistered_snapshot": True,
         "adv": {"days": 20, "fallback": 1_000_000}}
    c.update(over)
    return c


def test_mixed_twin_matches_engine_on_synthetic_store(tmp_path) -> None:
    st = _mixed_store(tmp_path)
    r = vec_vs_event_mixed("synthetic", _cfg(), 1, store=st)
    assert r["n_orders_event"] > 10 and r["n_rejected_event"] == 0 and r["n_signal_mismatch"] == 0 and r["lag"] == 2
    assert r["n_roll_held_event"] == 1 == r["vx_n_rolls_vec"]
    assert r["n_trades_vec"] == r["n_fills_event"] and r["pnl_vec_off_trading_days"] == 0.0
    assert abs(r["pnl_vec_vx"] - r["pnl_event_by_instrument"][VX]) < 1e-9
    assert abs(r["pnl_vec_es"] - r["pnl_event_by_instrument"]["ES.c.0"]) < 1e-6
    assert abs(r["pnl_vec"] - r["pnl_event"]) < 1e-6 and abs(r["costs_vec"] - r["costs_event"]) < 1e-6
    assert r["abs_sharpe_dev"] < 1e-9 and r["pass"] is True and r["status"] == "UNVALIDATED"


def test_mixed_twin_frictionless(tmp_path) -> None:
    st = _mixed_store(tmp_path, second_source=False)
    r = vec_vs_event_mixed("synthetic", _cfg(frictionless=True), 1, store=st)
    assert r["costs_vec"] == 0.0 == r["costs_event"]
    assert abs(r["pnl_vec_vx"] - r["pnl_event_by_instrument"][VX]) < 1e-9 and abs(r["pnl_vec"] - r["pnl_event"]) < 1e-6
    # hand value of the VX leg: the sell is decided on the first VX event (the 03-04 row, clock 03-04 22:01) and is
    # eligible from the first row labelled >= that = the 03-05 row: short 1 from its open 14.05, settled at the close
    # 14.50: -450; 03-06 is a contract change: close leg at the 03-05 close 14.50 (VM 0), open leg at 14.60, settle
    # 14.30: -(14.30 - 14.60) * 1000 = +300  ->  -150 USD
    assert r["pnl_event_by_instrument"][VX] == pytest.approx(-150.0, abs=1e-8)


def test_vx_leg_frame_and_pnl_shapes(tmp_path) -> None:
    st = _mixed_store(tmp_path)
    cfg = load_config(_cfg())
    frame = mixed_twin.vx_leg_frame(st, cfg)
    assert list(frame["day"]) == [pd.Timestamp(d).value // 86_400_000_000_000 for d in DAYS]
    assert (frame["ref"] == frame["close"]).all()  # no settle column value: the close is the settlement price
    assert list(frame["fill_ts"].astype(str).str[11:16]) == ["14:30"] * 3 and list(frame["settle_ts"].astype(str).str[11:16]) == ["21:00"] * 3
    daily, diag = mixed_twin.vx_leg_pnl(frame, cfg, load_cost_model(cfg))
    assert list(daily.index.strftime("%Y-%m-%d")) == DAYS and diag["vx_entry_row"] == 1 and diag["vx_n_rolls"] == 1
    assert len(diag["vx_fills"]) == 3 and daily.iloc[0] == 0.0
    empty, d0 = mixed_twin.vx_leg_pnl(frame.iloc[:0], cfg, load_cost_model(cfg))
    assert len(empty) == 0 and d0["vx_entry_row"] is None
    late, d1 = mixed_twin.vx_leg_pnl(frame.iloc[-1:], cfg, load_cost_model(cfg))  # a single row: nothing eligible
    assert float(late.sum()) == 0.0 and d1["vx_entry_row"] is None


def _workspace_store() -> Store | None:
    base = Path(os.environ["EVAL_WS"]) if os.environ.get("EVAL_WS") else REPO
    root = base / "data" / "canonical"
    if not (root / "bars_1m" / "instrument=ES.c.0").is_dir() or not (root / "futures_daily" / "instrument=VX.c.0").is_dir():
        return None
    s = Store(root)
    return s if s.snapshots() else None


def test_b6_mixed_toy_2024_matches_to_1e12_and_runs_under_two_minutes() -> None:
    """The mixed B6 run: configs/backtest_toy_mixed.yaml (2024 ES + VX.c.0 daily), newest snapshot. ~90 s both sides."""
    st = _workspace_store()
    if st is None:
        pytest.skip("no canonical ES/SPX/VX layer in this workspace (set EVAL_WS to a workspace that has one)")
    r = vec_vs_event_mixed(st.snapshots()[-1], "configs/backtest_toy_mixed.yaml", 1, store=st)
    print({k: r[k] for k in ("pnl_event", "pnl_vec", "rel_dev", "sharpe_event", "sharpe_vec", "abs_sharpe_dev",
                             "pnl_event_by_instrument", "pnl_vec_vx", "n_roll_held_event", "wall_seconds_event")})
    assert r["rel_dev"] <= 1e-12 and r["rel_dev_vx"] <= 1e-12 and r["abs_sharpe_dev"] <= 1e-9 and r["pass"] is True
    assert r["n_signal_mismatch"] == 0 and r["n_spx_late_rows"] == 0 and r["n_rejected_event"] == 0
    assert r["n_roll_held_event"] == r["vx_n_rolls_vec"] >= 10
    assert r["wall_seconds_event"] < 120.0  # B12-style budget for one ES year with a daily VX leg
