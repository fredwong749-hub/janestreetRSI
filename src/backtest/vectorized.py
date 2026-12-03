"""Vectorized SCREENER (Rubric B6 interface). SCREENING ONLY: not validation, not a result.

``screen(signals, returns, costs)`` gives a quick, cheap PnL/Sharpe estimate to rank candidates and to
produce CPCV paths. Anything it reports is ``UNVALIDATED``: a strategy counts as validated only when the
event-driven engine (``src/backtest/event_driven.py``, same strategy code as live) reproduces it within
the pre-declared tolerance. Every output carries ``stats['screening_only'] = True``.

Shift discipline (the only look-ahead defence here, so read it)
---------------------------------------------------------------
* ``signals[t]`` is the target position decided with data AS OF ``t`` only. Build it from
  ``Store.as_of(t, ...)`` snapshots or from the features runtime (``src/features/runtime.py``);
  :func:`signals_from_store` does the former. This module never reads files.
* ``returns[t]`` is the simple return realised over the bar that ENDS at ``t`` (close[t-1] -> close[t]).
* The position that earns ``returns[t]`` is ``signals[t - lag]`` with ``lag = max(1, latency_bars)`` where
  ``latency_bars`` comes from the cost model (``configs/costs.yaml``, shipped value 1), so ``lag = 1``:
  the signal decided at bar t's close fills at bar t+1's open and earns the return over bar t+1.
  (``returns[t+1]`` is close[t]->close[t+1]; fills at open[t+1] vs close[t] is the screener's
  simplification, which the event-driven run resolves.) A signal can never earn the return of
  its own bar (that would be a signal-bar fill).
* ``lag`` below 1 is refused.

Two accounting modes
--------------------
* ``costs`` is a ``float``: positions are exposure (fraction of capital, 1.0 = fully long), the cost is
  ``costs`` (fraction) per unit of ``|delta position|``. ``returns`` PnL is in return units.
* ``costs`` is a :class:`~src.backtest.costs.CostModel`: positions are CONTRACTS and ``market`` (a frame
  aligned to ``returns`` with ``price``, ``adv``, ``sigma`` columns and ``session_phase`` or a UTC
  index) supplies the quote inputs. PnL is USD; the Sharpe is scale free. The expensive total
  (``total_expensive``) is charged on every traded bar. Orders above the participation cap raise.

Reports Sharpe at 1x, 2x and 3x costs (the cost cliff, HARNESS v2 section 4).
"""
from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np
import pandas as pd

from .costs import CostModel

COST_MULTIPLES = (1.0, 2.0, 3.0)


def _series(x: Any, name: str) -> pd.Series:
    if isinstance(x, pd.DataFrame):
        if x.shape[1] != 1:
            raise ValueError(f"{name}: expected one column, got {x.shape[1]}")
        x = x.iloc[:, 0]
    if not isinstance(x, pd.Series):
        x = pd.Series(np.asarray(x, dtype=float))
    return x.astype(float)


def _sharpe(pnl: np.ndarray, periods_per_year: float) -> float:
    if pnl.size < 2:
        return float("nan")
    sd = pnl.std(ddof=1)
    return float("nan") if sd == 0 else float(pnl.mean() / sd * math.sqrt(periods_per_year))


def signals_from_store(store, times, fn: Callable[[pd.DataFrame], float], instruments, fields=None) -> pd.Series:
    """Causal signal builder: ``fn`` only ever sees ``store.as_of(T, instruments, fields)`` for each T."""
    vals = [float(fn(store.as_of(T, instruments, fields))) for T in times]
    return pd.Series(vals, index=pd.Index(list(times)), dtype=float)


def screen(
    signals,
    returns,
    costs: float | CostModel,
    *,
    market: pd.DataFrame | None = None,
    instrument: str = "ES",
    lag: int | None = None,
    periods_per_year: float = 252.0,
) -> dict[str, Any]:
    """Screen one signal series against one return series. SCREENING ONLY (see module docstring).

    Returns a dict with ``screening_only=True``, ``status='UNVALIDATED'``, ``pnl`` (per-bar Series),
    ``gross_pnl``, ``cost`` series, ``turnover``, ``n_trades``, ``sharpe`` (net, 1x), ``sharpe_gross``,
    ``sharpe_by_cost_multiple`` ({1.0, 2.0, 3.0}), ``lag``, ``frictionless``.
    """
    sig = _series(signals, "signals")
    ret = _series(returns, "returns")
    if not sig.index.equals(ret.index):
        raise ValueError("signals and returns must share the same index (signal t is aligned to bar t)")
    if isinstance(costs, CostModel):
        model: CostModel | None = costs
        latency = costs.latency_bars
    elif isinstance(costs, (int, float)) and costs >= 0:
        model, latency = None, 1
    else:
        raise TypeError("costs must be a CostModel or a non-negative float (fraction per unit turnover)")
    lag = max(1, latency) if lag is None else int(lag)
    if lag < 1:
        raise ValueError("lag < 1 would let a signal earn its own bar (signal-bar fill)")

    pos = sig.shift(lag).fillna(0.0)             # the position held over bar t
    dpos = pos.diff().fillna(pos.iloc[0] if len(pos) else 0.0)   # entering from flat counts as a trade
    traded = dpos != 0

    cost = pd.Series(0.0, index=sig.index)
    if model is None:
        gross = pos * ret
        cost = dpos.abs() * float(costs)
    else:
        if market is None or not {"price", "adv", "sigma"} <= set(market.columns):
            raise ValueError("CostModel mode needs market with price, adv, sigma columns")
        if not market.index.equals(ret.index):
            raise ValueError("market must share the index of returns")
        price = market["price"].astype(float)
        gross = pos * price.shift(1) * float(model.instrument_cfg(instrument)["multiplier"]) * ret
        gross = gross.fillna(0.0)
        phases = market["session_phase"] if "session_phase" in market.columns else None
        for t in sig.index[traded.values]:
            phase = phases.loc[t] if phases is not None else "rth"
            bar = {"close": float(price.loc[t]), "ts": t if isinstance(t, pd.Timestamp) else None}
            q = model.quote(
                {"instrument": instrument, "qty": abs(float(dpos.loc[t]))},
                bar, phase, float(market.loc[t, "adv"]), sigma=float(market.loc[t, "sigma"]),
            )
            cost.loc[t] = q.total_expensive
    net = gross - cost
    by_mult = {m: _sharpe((gross - m * cost).to_numpy(), periods_per_year) for m in COST_MULTIPLES}
    return {
        "screening_only": True,
        "status": "UNVALIDATED",
        "note": "vectorized screener output; valid only after event-driven reproduction",
        "frictionless": bool(model.is_frictionless) if model is not None else float(costs) == 0.0,
        "lag": lag,
        "pnl": net,
        "gross_pnl": gross,
        "cost": cost,
        "turnover": float(dpos.abs().sum()),
        "n_trades": int(traded.sum()),
        "total_pnl": float(net.sum()),
        "sharpe": by_mult[1.0],
        "sharpe_gross": _sharpe(gross.to_numpy(), periods_per_year),
        "sharpe_by_cost_multiple": by_mult,
    }
