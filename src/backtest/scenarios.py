"""Engine scenarios (Rubric B6 and B11). Docs: docs/infra/scenarios.md.

B6  ``vec_vs_event(snapshot_id, config_path, seed)``: the toy strategy run by the event-driven engine and by its
    vectorized twin (``src/strategies/toy_fixed/vectorized.py`` through ``vectorized.screen`` with the same cost
    model); returns PnL / Sharpe both ways and the deviations.

B11 ``list_scenarios()`` / ``run_scenario(name, tmp_dir)``: synthetic, self-contained market situations (a tiny
    Store written under ``tmp_dir``; nothing outside it is touched) run through ``event_driven.run`` and compared
    with a HAND-COMPUTED expectation (the arithmetic is in the comments of each scenario and repeated in
    ``tests/test_scenarios_b11.py``). ``match`` is True only if every expected key equals the engine's value
    (floats within 1e-8). The expectation encodes the exchange economics, not the engine's current behaviour:
    a scenario the engine gets wrong returns ``match=False`` and is reported, never "fixed" in the fixture.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.backtest.event_driven import Store_from, load_config, load_cost_model, run
from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.backtest.vectorized import screen
from src.etl.sessions import classify_sessions
from src.strategies.toy_fixed import vectorized as twin
from src.strategies.toy_fixed.strategy import ToyFixed

ATOL = 1e-8
FAR = pd.Timestamp("2200-01-01T00:00:00Z")
SOURCE = "scenario.synthetic"


# ============================================================================ B6
def vec_vs_event(snapshot_id: str, config_path: str | Path, seed: int, *, store: Any | None = None) -> dict[str, Any]:
    """Run ToyFixed event-driven and its vectorized twin on the same snapshot / config / cost model.

    Returns pnl_event, pnl_vec, rel_dev (|vec - event| / |event|), sharpe_event, sharpe_vec, abs_sharpe_dev
    (Sharpe of New York daily PnL, sqrt(252) annualised, both on the same set of dates) plus diagnostics."""
    cfg = load_config(config_path)
    if store is None:
        store = Store_from(cfg.get("store_root"))
    res = run(ToyFixed(), snapshot_id, config_path, seed, store=store)

    frame, diag = twin.toy_frame(store, cfg)
    adv, sigma = twin.causal_adv_sigma(frame, cfg)
    lag, n_lag_mismatch = twin.eligibility_lag(frame, cfg)
    signals, returns, market = twin.screen_inputs(frame, adv, sigma)
    cm = load_cost_model(cfg)
    if cfg["frictionless"]:
        cm = cm.frictionless()
    scr = screen(signals, returns, cm, market=market, instrument="ES", lag=lag)

    d_vec = twin.daily(scr["pnl"])
    d_evt = res.pnl_daily.copy()
    d_evt.index = pd.DatetimeIndex(d_evt.index).astype("datetime64[ns, UTC]")
    # Sharpe on the engine's trading dates (one per daily settlement). Vec PnL on any other New York date (ETH-only
    # dates such as Sunday evenings) is carried into the next trading date and reported.
    days = d_evt.index
    off = ~d_vec.index.isin(days)
    pnl_off = float(d_vec[off].abs().sum())
    if len(days):
        nxt = np.minimum(np.searchsorted(days.asi8, d_vec.index.asi8, side="left"), len(days) - 1)
        d_vec = pd.Series(d_vec.to_numpy(), index=days[nxt]).groupby(level=0).sum().reindex(days, fill_value=0.0)

    pnl_event, pnl_vec = float(res.stats["net_pnl"]), float(scr["total_pnl"])
    sh_e, sh_v = twin.sharpe(d_evt), twin.sharpe(d_vec)

    # same signal series? engine orders (submit clock, side) vs twin target changes
    tgt = frame["target"].to_numpy()
    chg = np.flatnonzero(np.diff(np.r_[0.0, tgt]) != 0)
    twin_orders = {(pd.Timestamp(frame["available_ts"].iloc[i]).value, BUY if np.r_[0.0, tgt][i + 1] > np.r_[0.0, tgt][i] else SELL)
                   for i in chg}
    evt_orders = {(pd.Timestamp(t).value, s) for t, s in zip(res.orders["submit_ts"], res.orders["side"])}
    gross_evt = float(res.stats["gross_pnl"])
    return {
        "pnl_event": pnl_event, "pnl_vec": pnl_vec,
        "rel_dev": abs(pnl_vec - pnl_event) / max(abs(pnl_event), 1e-12),
        "sharpe_event": sh_e, "sharpe_vec": sh_v, "abs_sharpe_dev": abs(sh_v - sh_e),
        "pnl_rel_tol": 0.05, "sharpe_abs_tol": 0.1,
        "pass": bool(abs(pnl_vec - pnl_event) <= 0.05 * abs(pnl_event) and abs(sh_v - sh_e) <= 0.1),
        "gross_event": gross_evt, "gross_vec": float(scr["gross_pnl"].sum()),
        "costs_event": float(res.stats["costs_paid"]), "costs_vec": float(scr["cost"].sum()),
        "n_fills_event": int(res.stats["n_fills"]), "n_trades_vec": int(scr["n_trades"]),
        "n_rejected_event": int(res.stats["n_rejected"]), "n_orders_event": int(res.stats["n_orders"]),
        "n_signal_mismatch": len(twin_orders ^ evt_orders), "n_lag_mismatch": n_lag_mismatch, "lag": lag,
        "n_days": len(days), "pnl_vec_off_trading_days": pnl_off, "snapshot_id": snapshot_id, "seed": seed, "status": "UNVALIDATED",
        **diag,
    }


def vec_vs_event_mixed(snapshot_id: str, config_path: str | Path, seed: int, *, store: Any | None = None) -> dict[str, Any]:
    """B6 for a MIXED book (INFRA-B-000006): :class:`~src.strategies.toy_mixed.strategy.ToyMixed` (ToyFixed on ES.c.0
    1-minute bars plus a fixed short VX.c.0 daily leg) event-driven vs the two twins: the ToyFixed twin for the ES leg
    and ``toy_mixed.vectorized.vx_leg_pnl`` for the VX leg (same cost model, same causal ADV / sigma, the engine's
    daily-row conventions). Returns the same keys as :func:`vec_vs_event` plus the per-leg numbers
    (``pnl_event_by_instrument``, ``pnl_vec_es``, ``pnl_vec_vx``, ``vx_*`` diagnostics)."""
    from src.strategies.toy_mixed import vectorized as mixed_twin
    from src.strategies.toy_mixed.strategy import VX, ToyMixed

    cfg = load_config(config_path)
    if store is None:
        store = Store_from(cfg.get("store_root"))
    res = run(ToyMixed(), snapshot_id, config_path, seed, store=store)

    cm = load_cost_model(cfg)
    if cfg["frictionless"]:
        cm = cm.frictionless()
    frame, diag = twin.toy_frame(store, cfg)
    adv, sigma = twin.causal_adv_sigma(frame, cfg)
    lag, n_lag_mismatch = twin.eligibility_lag(frame, cfg)
    signals, returns, market = twin.screen_inputs(frame, adv, sigma)
    scr = screen(signals, returns, cm, market=market, instrument="ES", lag=lag)
    vx_frame = mixed_twin.vx_leg_frame(store, cfg)
    vx_daily, vx_diag = mixed_twin.vx_leg_pnl(vx_frame, cfg, cm)

    d_es = twin.daily(scr["pnl"])
    d_vec = pd.concat([d_es, vx_daily]).groupby(level=0, sort=True).sum()
    d_vec.index = pd.DatetimeIndex(d_vec.index).astype("datetime64[ns, UTC]")
    d_evt = res.pnl_daily.copy()
    d_evt.index = pd.DatetimeIndex(d_evt.index).astype("datetime64[ns, UTC]")
    days = d_evt.index
    off = ~d_vec.index.isin(days)
    pnl_off = float(d_vec[off].abs().sum())
    if len(days):
        nxt = np.minimum(np.searchsorted(days.asi8, d_vec.index.asi8, side="left"), len(days) - 1)
        d_vec = pd.Series(d_vec.to_numpy(), index=days[nxt]).groupby(level=0).sum().reindex(days, fill_value=0.0)

    pnl_vec_es, pnl_vec_vx = float(scr["total_pnl"]), float(vx_daily.sum())
    pnl_event, pnl_vec = float(res.stats["net_pnl"]), pnl_vec_es + pnl_vec_vx
    sh_e, sh_v = twin.sharpe(d_evt), twin.sharpe(d_vec)
    tgt = frame["target"].to_numpy()
    chg = np.flatnonzero(np.diff(np.r_[0.0, tgt]) != 0)
    twin_orders = {(pd.Timestamp(frame["available_ts"].iloc[i]).value, BUY if np.r_[0.0, tgt][i + 1] > np.r_[0.0, tgt][i] else SELL)
                   for i in chg}
    es_orders = res.orders[res.orders["instrument"] != VX]
    evt_orders = {(pd.Timestamp(t).value, s) for t, s in zip(es_orders["submit_ts"], es_orders["side"])}
    by_inst = {k: float(v) for k, v in res.stats["pnl_by_instrument"].items()}
    return {
        "pnl_event": pnl_event, "pnl_vec": pnl_vec,
        "rel_dev": abs(pnl_vec - pnl_event) / max(abs(pnl_event), 1e-12),
        "sharpe_event": sh_e, "sharpe_vec": sh_v, "abs_sharpe_dev": abs(sh_v - sh_e),
        "pnl_rel_tol": 0.05, "sharpe_abs_tol": 0.1,
        "pass": bool(abs(pnl_vec - pnl_event) <= 0.05 * abs(pnl_event) and abs(sh_v - sh_e) <= 0.1),
        "pnl_event_by_instrument": by_inst, "pnl_vec_es": pnl_vec_es, "pnl_vec_vx": pnl_vec_vx,
        "rel_dev_es": abs(pnl_vec_es - by_inst.get("ES.c.0", 0.0)) / max(abs(by_inst.get("ES.c.0", 0.0)), 1e-12),
        "rel_dev_vx": abs(pnl_vec_vx - by_inst.get(VX, 0.0)) / max(abs(by_inst.get(VX, 0.0)), 1e-12),
        "gross_event": float(res.stats["gross_pnl"]), "gross_vec": float(scr["gross_pnl"].sum()) + float(vx_diag["vx_gross"]),
        "costs_event": float(res.stats["costs_paid"]), "costs_vec": float(scr["cost"].sum()) + float(vx_diag["vx_costs"]),
        "n_fills_event": int(res.stats["n_fills"]), "n_trades_vec": int(scr["n_trades"]) + len(vx_diag["vx_fills"]),
        "n_rejected_event": int(res.stats["n_rejected"]), "n_orders_event": int(res.stats["n_orders"]),
        "n_roll_held_event": int(res.stats["n_roll_held"]), "vx_n_rolls_vec": int(vx_diag["vx_n_rolls"]),
        "n_signal_mismatch": len(twin_orders ^ evt_orders), "n_lag_mismatch": n_lag_mismatch, "lag": lag,
        "n_days": len(days), "pnl_vec_off_trading_days": pnl_off, "snapshot_id": snapshot_id, "seed": seed,
        "status": "UNVALIDATED", "wall_seconds_event": float(res.timing.get("wall_seconds", float("nan"))),
        **diag,
    }


# ============================================================================ B11 fixtures
@dataclass
class ScriptAt:
    """Submits the given orders when ``ctx.now`` equals a key (UTC ISO string)."""

    script: dict[str, list[Order]] = field(default_factory=dict)

    def on_bar(self, ctx: Context) -> None:
        for o in self.script.get(ctx.now.strftime("%Y-%m-%dT%H:%M:%S"), []):
            ctx.submit(o)


def _bars(instrument: str, phase_rules: str, rows: list[tuple[str, float, float, int]], *, tick: float,
          phase: str | None = None, volume: int = 1000, flat_bar: bool = False, seq0: int = 0) -> pd.DataFrame:
    """rows = (UTC minute 'YYYY-MM-DDTHH:MM', open, close, contract_id). high/low = max/min(open, close) +/- tick
    (``flat_bar``: no trade range, high = low = open = close). Phase = sessions.classify_sessions unless given.
    Data delay 61 s (the store's ASSUMED vendor delay for 1-minute bars)."""
    ev = pd.DatetimeIndex([pd.Timestamp(r[0] + ":00Z") for r in rows]).as_unit("us")
    o = pd.Series([float(r[1]) for r in rows])
    c = pd.Series([float(r[2]) for r in rows])
    hi = pd.concat([o, c], axis=1).max(axis=1) + (0.0 if flat_bar else tick)
    lo = pd.concat([o, c], axis=1).min(axis=1) - (0.0 if flat_bar else tick)
    av = ev + pd.Timedelta(seconds=61)
    ph = [phase] * len(rows) if phase else list(classify_sessions(phase_rules, ev))
    return pd.DataFrame({
        "instrument_id": instrument, "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
        "knowledge_from": av, "knowledge_to": FAR, "source": SOURCE, "source_seq": range(seq0, seq0 + len(rows)),
        "open": o, "high": hi, "low": lo, "close": c, "volume": volume, "contract_id": [int(r[3]) for r in rows],
        "session_phase": ph,
    })


def _store(tmp_dir: str | Path, name: str, bars: list[pd.DataFrame], daily: pd.DataFrame | None = None) -> Any:
    from src.data.store import Store

    root = Path(tmp_dir) / name / "canonical"
    root.mkdir(parents=True, exist_ok=True)
    s = Store(root)
    frame = pd.concat(bars, ignore_index=True)
    frame["source_seq"] = range(len(frame))
    s.append(frame, table="bars_1m")
    if daily is not None:
        s.append(daily, table="futures_daily")
    return Store(root)


def _cfg(inst: str, start: str, end: str, **over: Any) -> dict[str, Any]:
    c: dict[str, Any] = {"instruments": [inst], "start": start, "end": end, "frictionless": True,
                         "allow_unregistered_snapshot": True, "risk": {"max_abs_position": 5, "max_order_qty": 5},
                         "adv": {"days": 20, "fallback": 1_000_000}, "fill": {"max_wait_bars": 60}}
    for k, v in over.items():
        c[k] = {**c[k], **v} if isinstance(v, dict) and isinstance(c.get(k), dict) else v
    return c


def _daily_rows(instrument: str, rows: list[tuple[str, float, float, float, int]], *, avail_utc: str = "14:00",
                seq0: int = 0) -> pd.DataFrame:
    """``futures_daily`` rows like the Cboe per-contract files: rows = (trade date 'YYYY-MM-DD', open, close, settle,
    contract_id); high/low = max/min(open, close) +/- one VX tick; ``event_time`` = date 00:00 UTC; ``available_ts``
    = the NEXT calendar day at ``avail_utc`` (the store's ASSUMED next-day 08:00 America/Chicago = 14:00 UTC in
    winter); ``session_phase`` 'rth' (a daily record summarises the regular session)."""
    ev = pd.DatetimeIndex([pd.Timestamp(r[0] + "T00:00:00Z") for r in rows]).as_unit("us")
    av = pd.DatetimeIndex([pd.Timestamp(f"{r[0]}T{avail_utc}:00Z") + pd.Timedelta(days=1) for r in rows]).as_unit("us")
    o = pd.Series([float(r[1]) for r in rows])
    c = pd.Series([float(r[2]) for r in rows])
    return pd.DataFrame({
        "instrument_id": instrument, "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
        "knowledge_from": av, "knowledge_to": FAR, "source": SOURCE, "source_seq": range(seq0, seq0 + len(rows)),
        "open": o, "high": pd.concat([o, c], axis=1).max(axis=1) + 0.05, "low": pd.concat([o, c], axis=1).min(axis=1) - 0.05,
        "close": c, "settle": [float(r[3]) for r in rows], "volume": 1000, "open_interest": 0, "efp": 0,
        "contract_id": [int(r[4]) for r in rows], "session_phase": "rth",
    })


def _actual(res: Any, inst: str) -> dict[str, Any]:
    f = res.fills
    o = res.orders
    return {
        "net_pnl": float(res.stats["net_pnl"]),
        "final_position": int(res.stats["final_positions"].get(inst, 0)),
        "final_positions": {k: int(v) for k, v in res.stats["final_positions"].items()},
        "fills": [(pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M"), s, int(q), float(p))
                  for t, s, q, p in zip(f["ts"], f["side"], f["qty"], f["price"])],
        "fills_by_instrument": [(pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M"), i, s, int(q), float(p))
                                for t, i, s, q, p in zip(f["ts"], f["instrument"], f["side"], f["qty"], f["price"])],
        "fees": float(f["fees"].sum()) if len(f) else 0.0,
        "order_status": [str(s) for s in o["status"]],
        "settlements": [(pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M"), float(p))
                        for t, p in zip(res.settlements["ts"], res.settlements["settle_price"])],
        "settlements_by_instrument": [(pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M"), i, float(p), k)
                                      for t, i, p, k in zip(res.settlements["ts"], res.settlements["instrument"],
                                                            res.settlements["settle_price"], res.settlements["kind"])],
        "pnl_daily": {pd.Timestamp(d).strftime("%Y-%m-%d"): float(v) for d, v in res.pnl_daily.items()},
        "pnl_by_instrument": {k: float(v) for k, v in res.stats["pnl_by_instrument"].items()},
        "n_roll_held": int(res.stats["n_roll_held"]),
        "n_expiry_settled": int(res.stats["n_expiry_settled"]),
    }


def _eq(a: Any, b: Any) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=ATOL)
        except (TypeError, ValueError):
            return False
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_eq(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    return a == b


# ---------------------------------------------------------------------------- the scenarios
VX_F1 = "VX.F.2024-03-20"


def _vx_expiry_soq(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Long 1 VX March 2024 (VX.F.2024-03-20, $1000/pt) held into its final settlement.
    2024-03-19 RTH bars 13:30-13:34 UTC; expiry morning 2024-03-20 ETH bars 11:00-11:02 UTC (the expiring contract
    stops at 08:00 CT = 13:00 UTC); final settlement value = SOQ 15.35 (futures_daily settle row of 2024-03-20).
    Buy on bar 13:30 (ctx.now 13:31:01) -> eligible from the first bar opening >= 13:31:01 = bar 13:32, open 14.60.
    Expiry: after the contract's last bar the position is cash settled at the SOQ by one settlement fill (sell 1 at
    15.35, ts = end of the last bar 11:03, order_id 0, tag 'expiry', no cost) and disappears:
        pnl = (15.35 - 14.60) * 1000 = 750.00,   final position 0."""
    rows = [("2024-03-19T13:30", 14.50, 14.55, 20240320), ("2024-03-19T13:31", 14.55, 14.60, 20240320),
            ("2024-03-19T13:32", 14.60, 14.65, 20240320), ("2024-03-19T13:33", 14.70, 14.75, 20240320),
            ("2024-03-19T13:34", 14.75, 14.80, 20240320),
            ("2024-03-20T11:00", 14.90, 14.95, 20240320), ("2024-03-20T11:01", 14.95, 15.00, 20240320),
            ("2024-03-20T11:02", 15.00, 15.05, 20240320)]
    d_ev = pd.DatetimeIndex([pd.Timestamp("2024-03-20T00:00:00Z")]).as_unit("us")
    d_av = pd.DatetimeIndex([pd.Timestamp("2024-03-20T13:35:00Z")]).as_unit("us")  # SOQ known after the open
    daily = pd.DataFrame({"instrument_id": VX_F1, "event_time": d_ev, "available_ts": d_av, "valid_from": d_ev,
                          "valid_to": FAR, "knowledge_from": d_av, "knowledge_to": FAR, "source": SOURCE,
                          "source_seq": [0], "open": [np.nan], "high": [np.nan], "low": [np.nan], "close": [np.nan],
                          "settle": [15.35], "volume": [0], "open_interest": [0], "efp": [0],
                          "contract_id": [20240320], "session_phase": ["closed"]})
    st = _store(tmp, "vx_expiry_soq", [_bars(VX_F1, "VX", rows, tick=0.05)], daily)
    strat = ScriptAt({"2024-03-19T13:31:01": [Order(VX_F1, BUY, 1)]})
    res = run(strat, "scenario", _cfg(VX_F1, "2024-03-19", "2024-03-20"), 1, store=st)
    expected = {"net_pnl": (15.35 - 14.60) * 1000, "final_position": 0,
                "fills": [("2024-03-19T13:32", "buy", 1, 14.60), ("2024-03-20T11:03", "sell", 1, 15.35)]}
    return expected, _actual(res, VX_F1)


def _vx_monthly_roll(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Long 1 VX.c.0 (unadjusted front-month continuous, $1000/pt) held through the March->April 2024 roll.
    contract 20240320 (F1): 2024-03-19 RTH 13:30-13:33 UTC, expiry-morning ETH 2024-03-20 11:00-11:01 UTC;
    contract 20240417 (F2): 2024-03-21 RTH 13:30-13:32 UTC.  F2 trades 1.30 above F1 (contango).
    Buy on bar 13:30 (now 13:31:01) -> fills at the open of bar 13:32 = 14.60.
    A continuous position is a position in F1 until the roll and in F2 after it; the roll closes F1 at its last
    print (close of 2024-03-20 11:01 = 15.00) and opens F2 at its first print (open of 2024-03-21 13:30 = 16.30).
    The F1->F2 price jump (16.30 - 15.00 = 1.30) is a calendar spread, not PnL:
        pnl = (15.00 - 14.60) * 1000 + (16.50 - 16.30) * 1000 = 400 + 200 = 600.00,  position 1 (now in F2)."""
    a, b = 20240320, 20240417
    rows = [("2024-03-19T13:30", 14.50, 14.55, a), ("2024-03-19T13:31", 14.55, 14.60, a),
            ("2024-03-19T13:32", 14.60, 14.65, a), ("2024-03-19T13:33", 14.70, 14.75, a),
            ("2024-03-20T11:00", 14.90, 14.95, a), ("2024-03-20T11:01", 14.95, 15.00, a),
            ("2024-03-21T13:30", 16.30, 16.35, b), ("2024-03-21T13:31", 16.35, 16.40, b),
            ("2024-03-21T13:32", 16.40, 16.50, b)]
    st = _store(tmp, "vx_monthly_roll", [_bars("VX.c.0", "VX.c.0", rows, tick=0.05)])
    strat = ScriptAt({"2024-03-19T13:31:01": [Order("VX.c.0", BUY, 1)]})
    res = run(strat, "scenario", _cfg("VX.c.0", "2024-03-19", "2024-03-21"), 1, store=st)
    expected = {"net_pnl": (15.00 - 14.60) * 1000 + (16.50 - 16.30) * 1000, "final_position": 1, "n_roll_held": 1}
    return expected, _actual(res, "VX.c.0")


def _es_quarterly_roll(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Long 1 ES.c.0 ($50/pt) held through the March->June 2024 quarterly roll (Databento calendar roll).
    contract 1 (ESH4): 2024-03-14 RTH 13:30-13:33 UTC, expiry-morning ETH 2024-03-15 12:00-12:01 UTC (ESH4 stops
    08:30 CT); contract 2 (ESM4): 2024-03-18 RTH 13:30-13:32 UTC, 53 points above.
    Buy on bar 13:30 (now 13:31:01) -> fills at the open of bar 13:32 = 5152.
    Roll: close ESH4 at its last print 5162 (close of 03-15 12:01), open ESM4 at its first print 5215:
        pnl = (5162 - 5152) * 50 + (5220 - 5215) * 50 = 500 + 250 = 750.00,  position 1."""
    rows = [("2024-03-14T13:30", 5150, 5151, 1), ("2024-03-14T13:31", 5151, 5152, 1), ("2024-03-14T13:32", 5152, 5153, 1),
            ("2024-03-14T13:33", 5153, 5154, 1), ("2024-03-15T12:00", 5160, 5161, 1), ("2024-03-15T12:01", 5161, 5162, 1),
            ("2024-03-18T13:30", 5215, 5216, 2), ("2024-03-18T13:31", 5216, 5217, 2), ("2024-03-18T13:32", 5217, 5220, 2)]
    st = _store(tmp, "es_quarterly_roll", [_bars("ES.c.0", "ES.c.0", rows, tick=1.0)])
    strat = ScriptAt({"2024-03-14T13:31:01": [Order("ES.c.0", BUY, 1)]})
    res = run(strat, "scenario", _cfg("ES.c.0", "2024-03-14", "2024-03-18"), 1, store=st)
    expected = {"net_pnl": (5162 - 5152) * 50.0 + (5220 - 5215) * 50.0, "final_position": 1, "n_roll_held": 1}
    return expected, _actual(res, "ES.c.0")


def _opening_auction(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """ES.c.0 across the 09:30 ET cash open on 2024-03-04, real cost model (configs/costs.yaml, costs-1.4.0; ES block unchanged since 1.0.0).
    ETH bars 14:26-14:29 UTC (last ETH close 5100), RTH from 14:30 UTC; the 14:30 bar opens on the opening
    print 5105 (gap +5). The strategy sees ETH bars (strategy_phases [eth, rth]); only RTH is tradable.
    * buy 1 on bar 14:27 (now 14:28:01): eligible from bar 14:29 (ETH, not tradable: waits) -> fills on the opening
      print, bar 14:30 open 5105. Cost quote (no history: ADV = fallback 1e6, sigma = fallback 0.01, price = bar
      close 5106, bucket rth_open): half spread 1 tick = 0.25*50 = 12.50; impact sqrt Y=1
      0.01*sqrt(1/1e6)*5106*50 = 2.553; fees 1.38+0.10+0.85 = 2.33.  price = 5105 + (12.50+2.553)/50 = 5105.30106
    * sell 1 on bar 14:31 (now 14:32:01) -> bar 14:33 open 5110, close 5109: impact 0.01*0.001*5109*50 = 2.5545,
      price = 5110 - (12.50+2.5545)/50 = 5109.69891
    pnl = (5109.69891 - 5105.30106)*50 - 2*2.33 = 219.8925 - 4.66 = 215.2325 (= 250 - 25 - 5.1075 - 4.66)."""
    eth = [("2024-03-04T14:26", 5098, 5099, 1), ("2024-03-04T14:27", 5099, 5100, 1),
           ("2024-03-04T14:28", 5100, 5100, 1), ("2024-03-04T14:29", 5100, 5100, 1)]
    rth = [("2024-03-04T14:30", 5105, 5106, 1), ("2024-03-04T14:31", 5106, 5107, 1),
           ("2024-03-04T14:32", 5108, 5109, 1), ("2024-03-04T14:33", 5110, 5109, 1)]
    st = _store(tmp, "opening_auction", [_bars("ES.c.0", "ES.c.0", eth + rth, tick=1.0)])
    strat = ScriptAt({"2024-03-04T14:28:01": [Order("ES.c.0", BUY, 1)], "2024-03-04T14:32:01": [Order("ES.c.0", SELL, 1)]})
    cfg = _cfg("ES.c.0", "2024-03-04", "2024-03-04", frictionless=False,
               costs={"path": "configs/costs.yaml", "version": "costs-1.4.0"}, strategy_phases=["eth", "rth"])
    res = run(strat, "scenario", cfg, 1, store=st)
    expected = {"net_pnl": 215.2325, "final_position": 0, "fees": 4.66,
                "fills": [("2024-03-04T14:30", "buy", 1, 5105.30106), ("2024-03-04T14:33", "sell", 1, 5109.69891)]}
    return expected, _actual(res, "ES.c.0")


def _trading_halt(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """ES.c.0 2024-03-04, frictionless, fill.max_wait_bars = 10.
    (a) halt with NO bars: RTH bars 15:00-15:02, nothing 15:03-15:07, trading resumes 15:08 (open 5095).
        buy 1 on bar 15:01 (now 15:02:01): no bar exists in the halt, so no fill there; the order participates in
        the reopening print, bar 15:08 open 5095 (5 minutes < max_wait 10: it has not expired).
    (b) halt with non-tradable bars: 12 zero-volume 'halt' bars 15:10-15:21 (price frozen at 5097).
        sell 1 on bar 15:09 (now 15:10:01): eligible from bar 15:10 (halt); it waits 10 bars and expires at
        bar 15:20 (j - eligible = 10 >= max_wait_bars) -> status 'expired', never filled; RTH resumes 15:22.
    Final position 1, marked at the last RTH close 5093: pnl = (5093 - 5095) * 50 = -100.00."""
    pre = [("2024-03-04T15:00", 5100, 5101, 1), ("2024-03-04T15:01", 5101, 5102, 1), ("2024-03-04T15:02", 5102, 5103, 1)]
    post = [("2024-03-04T15:08", 5095, 5096, 1), ("2024-03-04T15:09", 5096, 5097, 1)]
    halt = [(f"2024-03-04T15:{m:02d}", 5097, 5097, 1) for m in range(10, 22)]
    after = [("2024-03-04T15:22", 5090, 5091, 1), ("2024-03-04T15:23", 5092, 5093, 1)]
    st = _store(tmp, "trading_halt", [_bars("ES.c.0", "ES.c.0", pre + post, tick=1.0),
                                      _bars("ES.c.0", "ES.c.0", halt, tick=1.0, phase="halt", volume=0, flat_bar=True),
                                      _bars("ES.c.0", "ES.c.0", after, tick=1.0)])
    strat = ScriptAt({"2024-03-04T15:02:01": [Order("ES.c.0", BUY, 1)], "2024-03-04T15:10:01": [Order("ES.c.0", SELL, 1)]})
    res = run(strat, "scenario", _cfg("ES.c.0", "2024-03-04", "2024-03-04", fill={"max_wait_bars": 10}), 1, store=st)
    expected = {"net_pnl": (5093 - 5095) * 50.0, "final_position": 1, "order_status": ["filled", "expired"],
                "fills": [("2024-03-04T15:08", "buy", 1, 5095.0)]}
    return expected, _actual(res, "ES.c.0")


def _cme_early_close(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """ES.c.0 on Friday 2024-11-29 (day after Thanksgiving): NYSE closes 13:00 ET, so RTH = 09:30-13:00 ET
    (14:30-18:00 UTC); CME keeps trading to 13:15 ET (ETH bars 18:00-18:02 UTC). Next session: Monday 2024-12-02
    RTH 14:30-14:32 UTC. Frictionless.
    buy 1 on bar 17:55 (now 17:56:01) -> fills at the open of bar 17:57 = 6002.
    Daily settlement on the early-close day is at the early close: close of the 12:59 ET bar (17:59 UTC) = 6005,
    NOT a later ETH print and not a 16:00 ET price that does not exist:
        VM 11-29 = (6005 - 6002) * 50 = 150;   12-02 settles at its last RTH close 6025: (6025 - 6005) * 50 = 1000
        pnl_daily = {2024-11-29: 150, 2024-12-02: 1000}, net = 1150.00, position 1."""
    rows = [("2024-11-29T17:55", 6000, 6001, 1), ("2024-11-29T17:56", 6001, 6002, 1), ("2024-11-29T17:57", 6002, 6003, 1),
            ("2024-11-29T17:58", 6003, 6004, 1), ("2024-11-29T17:59", 6004, 6005, 1),
            ("2024-11-29T18:00", 6010, 6011, 1), ("2024-11-29T18:01", 6011, 6012, 1), ("2024-11-29T18:02", 6012, 6013, 1),
            ("2024-12-02T14:30", 6020, 6021, 1), ("2024-12-02T14:31", 6021, 6022, 1), ("2024-12-02T14:32", 6022, 6025, 1)]
    st = _store(tmp, "cme_early_close", [_bars("ES.c.0", "ES.c.0", rows, tick=1.0)])
    strat = ScriptAt({"2024-11-29T17:56:01": [Order("ES.c.0", BUY, 1)]})
    res = run(strat, "scenario", _cfg("ES.c.0", "2024-11-29", "2024-12-02"), 1, store=st)
    expected = {"net_pnl": (6025 - 6002) * 50.0, "final_position": 1,
                "fills": [("2024-11-29T17:57", "buy", 1, 6002.0)],
                "settlements": [("2024-11-29T17:59", 6005.0), ("2024-12-02T14:32", 6025.0)],
                "pnl_daily": {"2024-11-29": (6005 - 6002) * 50.0, "2024-12-02": (6025 - 6005) * 50.0}}
    return expected, _actual(res, "ES.c.0")


VX_NOV = "VX.F.2024-11-20"


def _mixed_es_vx_daily(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """One book, two tables (INFRA-B-000006): ES.c.0 1-minute bars (bars_1m, 60 s, 61 s delay) and the dated
    VX.F.2024-11-20 from futures_daily (86400 s; Cboe-style rows: event_time = trade date 00:00 UTC, visible the
    next day 14:00 UTC = 08:00 CST; settle = the exchange settlement, on the expiry date the SOQ). Frictionless.
    Daily rows: 11-15 (o 15.90 c 16.00 s 16.05; visible 11-16, so the contract has printed before the first decision:
    an order for an instrument with no visible row yet is rejected 'no_bars_yet'), 11-18 (o 16.00 c 16.20 s 16.25),
    11-19 (o 16.50 c 16.60 s 16.70), 11-20 (o 16.80 c 16.90 s 17.00).
    ES RTH bars: 11-18 14:30 5900->5901, 14:31 5901->5902; 11-20 14:30 5950->5952, 14:31 5952->5955;
    11-21 14:30 5960->5962; 11-29 (NYSE early close, RTH ends 18:00 UTC) 17:58 5970->5972, 17:59 5972->5975,
    18:00 ETH 5980->5981; 12-02 14:30 5990->5995.
    (a) VX decision from a 1-minute event: buy 1 VX on the ES bar 11-18 14:30 (now 14:31:01). Eligible from the first
        VX row labelled >= 14:31:01 = the 11-19 row; it is processed when visible (11-20 14:00 UTC) and fills at that
        row's open 16.50 with ts = the 11-19 session open 08:30 CST = 14:30 UTC. 11-19 settles on its row at 16.70
        (ts 15:00 CST = 21:00 UTC): VM (16.70 - 16.50) * 1000 = 200 -> pnl_daily 11-19.
    (b) ES decision from the VX daily event (now 11-20 14:00 UTC): buy 1 ES -> first ES bar labelled >= 14:00 =
        11-20 14:30, fills at 5950. ES settles 11-20 at its last RTH close 5955 (ts 14:31): VM 250.
    (c) VX expiry while ES is open: the 11-20 row (expiry date) is processed 11-21 14:00; a sell sent on that event
        expires (contract_expired); the final settlement sells 1 at the SOQ 17.00 with ts = the 11-20 settle time
        (21:00 UTC): VM (17.00 - 16.70) * 1000 = 300 -> pnl_daily 11-20 = 300 + 250 = 550. ES stays long.
    (d) ES 11-21 settles 5962: VM 350. Early close 11-29: settles at the 17:59 bar close 5975 (not the 18:00 ETH
        print): VM 650. 12-02 settles 5995 at the run end: VM 1000.
    net = 200 + 550 + 350 + 650 + 1000 = 2750 = VX (17.00 - 16.50) * 1000 + ES (5995 - 5950) * 50; the 11-15 and
    11-18 dates carry zero settlements (position 0)."""
    es = [("2024-11-18T14:30", 5900, 5901, 1), ("2024-11-18T14:31", 5901, 5902, 1),
          ("2024-11-20T14:30", 5950, 5952, 1), ("2024-11-20T14:31", 5952, 5955, 1),
          ("2024-11-21T14:30", 5960, 5962, 1),
          ("2024-11-29T17:58", 5970, 5972, 1), ("2024-11-29T17:59", 5972, 5975, 1), ("2024-11-29T18:00", 5980, 5981, 1),
          ("2024-12-02T14:30", 5990, 5995, 1)]
    vx = [("2024-11-15", 15.90, 16.00, 16.05, 20241120), ("2024-11-18", 16.00, 16.20, 16.25, 20241120),
          ("2024-11-19", 16.50, 16.60, 16.70, 20241120),
          ("2024-11-20", 16.80, 16.90, 17.00, 20241120)]
    st = _store(tmp, "mixed_es_vx_daily", [_bars("ES.c.0", "ES.c.0", es, tick=1.0)], _daily_rows(VX_NOV, vx))
    strat = ScriptAt({"2024-11-18T14:31:01": [Order(VX_NOV, BUY, 1)],      # from an ES 1-minute event
                      "2024-11-20T14:00:00": [Order("ES.c.0", BUY, 1)],    # from the VX 11-19 daily event
                      "2024-11-21T14:00:00": [Order(VX_NOV, SELL, 1)]})    # on the expiry event: expires
    cfg = _cfg("ES.c.0", "2024-11-15", "2024-12-02",
               instruments=["ES.c.0", {"name": VX_NOV, "table": "futures_daily", "bar_seconds": 86400}])
    res = run(strat, "scenario", cfg, 1, store=st)
    expected = {"net_pnl": 2750.0, "final_positions": {"ES.c.0": 1}, "n_expiry_settled": 1,
                "pnl_by_instrument": {"ES.c.0": (5995 - 5950) * 50.0, VX_NOV: (17.00 - 16.50) * 1000},
                "fills_by_instrument": [("2024-11-19T14:30", VX_NOV, "buy", 1, 16.50),
                                        ("2024-11-20T14:30", "ES.c.0", "buy", 1, 5950.0),
                                        ("2024-11-20T21:00", VX_NOV, "sell", 1, 17.00)],
                "order_status": ["filled", "filled", "expired"],
                "settlements_by_instrument": [("2024-11-15T21:00", VX_NOV, 16.05, "daily"),
                                              ("2024-11-18T14:31", "ES.c.0", 5902.0, "daily"),
                                              ("2024-11-18T21:00", VX_NOV, 16.25, "daily"),
                                              ("2024-11-19T21:00", VX_NOV, 16.70, "daily"),
                                              ("2024-11-20T14:31", "ES.c.0", 5955.0, "daily"),
                                              ("2024-11-20T21:00", VX_NOV, 17.00, "expiry"),
                                              ("2024-11-21T14:30", "ES.c.0", 5962.0, "daily"),
                                              ("2024-11-29T17:59", "ES.c.0", 5975.0, "daily"),
                                              ("2024-12-02T14:30", "ES.c.0", 5995.0, "daily")],
                "pnl_daily": {"2024-11-15": 0.0, "2024-11-18": 0.0, "2024-11-19": 200.0, "2024-11-20": 550.0,
                              "2024-11-21": 350.0, "2024-11-29": 650.0, "2024-12-02": 1000.0}}
    return expected, _actual(res, "ES.c.0")


SCENARIOS: dict[str, Callable[[str | Path], tuple[dict[str, Any], dict[str, Any]]]] = {
    "vx_monthly_roll": _vx_monthly_roll,
    "vx_expiry_soq": _vx_expiry_soq,
    "es_quarterly_roll": _es_quarterly_roll,
    "opening_auction": _opening_auction,
    "trading_halt": _trading_halt,
    "cme_early_close": _cme_early_close,
    "mixed_es_vx_daily": _mixed_es_vx_daily,
}


def list_scenarios() -> list[str]:
    return list(SCENARIOS)


def run_scenario(name: str, tmp_dir: str | Path) -> dict[str, Any]:
    """-> {"expected": {...}, "actual": {...}, "match": bool}. ``actual`` holds only the expected keys
    (``actual_full`` has every engine field); floats compared with abs tol 1e-8."""
    if name not in SCENARIOS:
        raise KeyError(f"unknown scenario {name!r}; known: {list_scenarios()}")
    expected, full = SCENARIOS[name](tmp_dir)
    actual = {k: full[k] for k in expected}
    return {"expected": expected, "actual": actual, "match": _eq(expected, actual), "actual_full": full}
