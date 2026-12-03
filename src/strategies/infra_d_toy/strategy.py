"""infra_d_toy: the toy rules (``src.strategies.toy_fixed``) wrapped in the Rubric D candidate contract.

Plumbing only (trial INFRA-D-000001, family INFRA-D, scored: false). It exists so that every Rubric D line
(D1-D13) can reach a merit verdict on a conforming candidate before a real pre-registered candidate burns a scored
slot. The economics are the toy's; nothing here tries to be profitable.

Contract (docs/rubric_d_player_interface.md §2, judge side):
* ``CANDIDATE: dict``                     the parameters being scored (the toy's rules, written out)
* ``GRID: list[dict]``                    the candidate plus every alternative considered (D4 PBO); len == ledger n_configs
* ``STRATEGY(params=None, *, size_mult=1.0, train=None)`` -> fresh engine strategy
    - ``params=None`` -> CANDIDATE; ``params=g`` for ``g`` in GRID -> that configuration
    - ``size_mult``   -> every order quantity is scaled by it, rounded to whole contracts, minimum 1 (D11 runs 0.25..4)
    - ``train``       -> accepted and ignored: CANDIDATE.yaml says ``fits_in_sample: false`` (nothing is fitted)

Rules (ES.c.0, RTH bars only; the engine calls ``on_bar`` only on RTH bars), identical to ``toy_fixed`` at CANDIDATE:
* signal = SPX ``rv_rth_30m`` now < ``rv_rth_30m`` ``rv_lag_minutes`` earlier (registered pure function in
  ``src.features.rv`` applied to ``ctx.as_of`` data; NaN -> no signal)
* every ``reeval_minutes``: signal -> target long ``size`` ES (times ``size_mult``), otherwise target flat
  (orders only on a change of target)
* from ``flat_from`` New York time: flat only (close at session end)
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from src.backtest.strategy_api import BUY, SELL, Context, Order
from src.features.rv import LOOKBACK as RV_WINDOW
from src.features.rv import rv_rth_30m

TRADE = "ES.c.0"
SIGNAL = "SPX"
LOOKBACK_MARGIN = pd.Timedelta(minutes=9)  # on top of rv_lag + the feature's own 31-minute window

CANDIDATE: dict[str, Any] = {
    "size": 1,               # contracts at size_mult 1.0 (the toy's fixed 1 lot)
    "reeval_minutes": 5,     # the signal is re-evaluated every 5 minutes (the toy)
    "rv_lag_minutes": 30,    # compare rv now with rv this many minutes earlier (the toy)
    "flat_from": "15:45",    # New York time from which the book is flat (the toy)
}

# The candidate and the alternatives considered. len(GRID) must equal the ledger prereg ``n_configs`` (3).
GRID: list[dict[str, Any]] = [
    CANDIDATE,
    {**CANDIDATE, "reeval_minutes": 10},   # slower re-evaluation (longer minimum hold)
    {**CANDIDATE, "rv_lag_minutes": 60},   # longer comparison lag
]

_KEYS = frozenset(CANDIDATE)


def _resolve(params: dict[str, Any] | None) -> dict[str, Any]:
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise TypeError(f"params must be a dict (one of GRID) or None, got {type(params).__name__}")
    unknown = sorted(set(params) - _KEYS)
    if unknown:
        raise ValueError(f"unknown parameter(s) {unknown}; known: {sorted(_KEYS)}")
    p = {**CANDIDATE, **params}
    if int(p["size"]) != p["size"] or p["size"] < 1:
        raise ValueError("size must be a positive integer")
    if int(p["reeval_minutes"]) != p["reeval_minutes"] or not 1 <= p["reeval_minutes"] <= 60:
        raise ValueError("reeval_minutes must be an integer in 1..60")
    if int(p["rv_lag_minutes"]) != p["rv_lag_minutes"] or p["rv_lag_minutes"] < 1:
        raise ValueError("rv_lag_minutes must be a positive integer")
    hh, mm = str(p["flat_from"]).split(":")
    p["_flat_from_minute"] = int(hh) * 60 + int(mm)
    return p


def scaled_qty(size: int, size_mult: float) -> int:
    """Whole contracts at ``size_mult`` times the configured size, never below 1 (contract §2)."""
    if not size_mult > 0:
        raise ValueError("size_mult must be > 0")
    return max(1, int(round(size * float(size_mult))))


class InfraDToy:
    name = "infra_d_toy"

    def __init__(self, params: dict[str, Any] | None = None, size_mult: float = 1.0) -> None:
        p = _resolve(params)
        self.params = {k: p[k] for k in CANDIDATE}
        self.size_mult = float(size_mult)
        self.qty = scaled_qty(int(p["size"]), size_mult)
        self.reeval = int(p["reeval_minutes"])
        self.lag = pd.Timedelta(minutes=int(p["rv_lag_minutes"]))
        self.lookback = self.lag + RV_WINDOW + LOOKBACK_MARGIN
        self.flat_from_minute = int(p["_flat_from_minute"])
        self.target = 0  # position this strategy has asked for (orders in flight are not visible via ctx.position)

    def _move_to(self, ctx: Context, want: int) -> None:
        delta = want - self.target
        if delta:
            ctx.submit(Order(TRADE, BUY if delta > 0 else SELL, abs(delta)))
            self.target = want

    def on_bar(self, ctx: Context) -> None:
        now = ctx.now
        local = now.tz_convert("America/New_York")
        if local.hour * 60 + local.minute >= self.flat_from_minute:
            self._move_to(ctx, 0)
            return
        if now.minute % self.reeval:
            return
        ev = ctx.as_of(SIGNAL, ["close"], table="bars_1m", lookback=self.lookback)
        t = now.floor("min") - pd.Timedelta(minutes=1)  # label of the newest bar visible now
        a, b = rv_rth_30m(ev, t), rv_rth_30m(ev, t - self.lag)
        self._move_to(ctx, self.qty if (a == a and b == b and a < b) else 0)


def STRATEGY(params: dict[str, Any] | None = None, *, size_mult: float = 1.0,
             train: list[tuple[str, str]] | None = None) -> InfraDToy:
    """Fresh engine strategy. ``train`` is ignored: nothing is fitted (CANDIDATE.yaml fits_in_sample: false)."""
    del train
    return InfraDToy(params, size_mult=size_mult)
