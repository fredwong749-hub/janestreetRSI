"""B6: vectorized twin of ToyFixed vs the event-driven engine (thresholds: PnL <= 5 %, Sharpe <= 0.1)."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest.scenarios import _bars, vec_vs_event
from src.data.store import Store
from src.features.rv import rv_rth_30m
from src.strategies.toy_fixed.vectorized import _RV

REPO = Path(__file__).resolve().parents[1]
DAYS = ["2024-03-04", "2024-03-05", "2024-03-06"]


def _walk(n: int, p0: float, step: float, rng: np.random.Generator, tick: float) -> np.ndarray:
    return np.round((p0 + np.cumsum(rng.normal(0, step, n))) / tick) * tick


def _synthetic(root: Path, drop_spx_minutes: int = 25) -> Store:
    """3 days of ES.c.0 and SPX 1-minute RTH bars (14:30-20:59 UTC), random walks, a few SPX minutes missing."""
    rng = np.random.default_rng(7)
    es, spx = [], []
    for d in DAYS:
        mins = pd.date_range(f"{d}T14:30Z", f"{d}T20:59Z", freq="min")
        n = len(mins)
        eo = _walk(n, 5100, 1.0, rng, 0.25)
        ec = np.round((eo + rng.normal(0, 0.8, n)) / 0.25) * 0.25
        so = _walk(n, 5090, 0.9, rng, 0.01)
        sc = np.round(so + rng.normal(0, 0.7, n), 2)
        keep = np.ones(n, bool)
        keep[rng.choice(np.arange(1, n), drop_spx_minutes, replace=False)] = False
        fmt = [t.strftime("%Y-%m-%dT%H:%M") for t in mins]
        es.append(_bars("ES.c.0", "ES.c.0", [(f, o, c, 1) for f, o, c in zip(fmt, eo, ec)], tick=0.25))
        spx.append(_bars("SPX", "SPX", [(f, o, c, 0) for f, o, c, k in zip(fmt, so, sc, keep) if k], tick=0.01))
    (root / "canonical").mkdir(parents=True)
    s = Store(root / "canonical")
    for i, f in enumerate([pd.concat(es, ignore_index=True), pd.concat(spx, ignore_index=True)]):
        f["source_seq"] = range(len(f))
        if i == 1:
            f["volume"] = None
        s.append(f, table="bars_1m")
    return Store(root / "canonical")


def _cfg(**over) -> dict:
    c = {"instruments": ["ES.c.0"], "start": DAYS[0], "end": DAYS[-1], "table": "bars_1m",
         "costs": {"path": "configs/costs.yaml", "version": "costs-1.4.0"}, "frictionless": False,
         "fill": {"model": "next_open", "impact": "sqrt_Y1", "on_cap": "reject", "latency_bars": 1, "max_wait_bars": 60},
         "risk": {"max_abs_position": 1, "max_order_qty": 1}, "allow_unregistered_snapshot": True,
         "adv": {"days": 20, "fallback": 1_000_000}}
    c.update(over)
    return c


def test_rv_twin_is_bit_identical_to_the_pure_feature(tmp_path) -> None:
    st = _synthetic(tmp_path)
    T_end = pd.Timestamp(f"{DAYS[-1]}T23:59Z")
    spx = st.as_of(T_end, "SPX", ["close"], table="bars_1m")
    rv = _RV(spx)
    for T in pd.date_range(f"{DAYS[1]}T14:30Z", f"{DAYS[1]}T20:59Z", freq="7min"):
        now = T + pd.Timedelta(seconds=61)
        vis = st.as_of(now, "SPX", ["close"], table="bars_1m")
        want = rv_rth_30m(vis, T)
        got, late = rv(T.value, now.value)
        assert late == 0
        assert (got == want) or (got != got and want != want), (T, got, want)


def test_twin_matches_engine_on_synthetic_store(tmp_path) -> None:
    st = _synthetic(tmp_path)
    r = vec_vs_event("synthetic", _cfg(), 1, store=st)
    assert r["n_orders_event"] > 10 and r["n_rejected_event"] == 0
    assert r["n_signal_mismatch"] == 0 and r["n_lag_mismatch"] == 0 and r["lag"] == 2
    assert r["n_spx_late_rows"] == 0 and r["pnl_vec_off_trading_days"] == 0.0
    assert r["n_trades_vec"] == r["n_fills_event"]
    # same fills, same costs: equal up to float summation order
    assert abs(r["pnl_vec"] - r["pnl_event"]) < 1e-6
    assert abs(r["costs_vec"] - r["costs_event"]) < 1e-6
    assert r["abs_sharpe_dev"] < 1e-9 and r["pass"] is True
    assert r["status"] == "UNVALIDATED"


def test_twin_matches_engine_frictionless(tmp_path) -> None:
    st = _synthetic(tmp_path)
    r = vec_vs_event("synthetic", _cfg(frictionless=True), 1, store=st)
    assert r["costs_vec"] == 0.0 and r["costs_event"] == 0.0
    assert abs(r["pnl_vec"] - r["pnl_event"]) < 1e-6 and r["n_signal_mismatch"] == 0


def _workspace_store() -> Store | None:
    base = Path(os.environ["EVAL_WS"]) if os.environ.get("EVAL_WS") else REPO
    root = base / "data" / "canonical"
    if not (root / "bars_1m" / "instrument=ES.c.0").is_dir():
        return None
    s = Store(root)
    return s if s.snapshots() else None


def test_b6_toy_2024_es_within_tolerance() -> None:
    """The B6 run: configs/backtest_toy.yaml (2024 ES), newest snapshot. ~45 s per side."""
    st = _workspace_store()
    if st is None:
        pytest.skip("no canonical ES/SPX layer in this workspace (set EVAL_WS to a workspace that has one)")
    r = vec_vs_event(st.snapshots()[-1], "configs/backtest_toy.yaml", 1, store=st)
    print({k: r[k] for k in ("pnl_event", "pnl_vec", "rel_dev", "sharpe_event", "sharpe_vec", "abs_sharpe_dev")})
    assert r["rel_dev"] <= 0.05 and r["abs_sharpe_dev"] <= 0.1 and r["pass"] is True
    assert r["n_signal_mismatch"] == 0 and r["n_spx_late_rows"] == 0
