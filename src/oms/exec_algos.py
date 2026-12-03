"""TWAP / VWAP / POV child-order schedulers (Rubric C10).

The participation cap is read from ``configs/costs.yaml`` through
:meth:`src.backtest.costs.CostModel.from_yaml` (the same object the backtest uses); the number is
never written in this module. A caller may tighten it, never loosen it.

Cap invariant (checked exactly with :class:`fractions.Fraction`, no float rounding):

    for every bucket i:  child_qty[i] <= cap * bucket_volume[i]

so cumulative participation never exceeds the cap either. Quantities are whole contracts. Targets that
a bucket cannot absorb roll forward to later buckets; what no bucket can absorb is reported as
``unscheduled_qty`` and never sent.

Algorithms (target per bucket BEFORE the cap):

* TWAP: ``Q // n`` per bucket, the ``Q % n`` remainder one lot each to the EARLIEST buckets.
* VWAP: cumulative rounding against the volume profile:
  ``target_i = rhu(Q * C_i) - rhu(Q * C_{i-1})``, ``C_i`` = cumulative volume share, ``rhu`` = round half up.
* POV: ``floor(rate * realized_volume_i)``, capped by the remaining quantity; ``rate <= cap`` required.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Sequence

from src.oms.risk_gateway import DEFAULT_COSTS_PATH, OrderIntent, RiskDecision


def _frac(x: float | int | Fraction) -> Fraction:
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    if not math.isfinite(x):
        raise ValueError(f"non-finite value {x!r}")
    return Fraction(repr(float(x)))  # the decimal the config/feed wrote, exactly


def load_participation_cap(costs_path: str | Path = DEFAULT_COSTS_PATH) -> Fraction:
    """Participation cap from costs.yaml via the backtest's own CostModel."""
    from src.backtest.costs import CostModel  # lazy: pulls pandas

    return _frac(CostModel.from_yaml(costs_path).participation_cap)


@dataclass(frozen=True)
class ChildOrder:
    index: int
    qty: int
    bucket_volume: Fraction
    cap_qty: int  # floor(cap * bucket_volume)
    target_qty: int  # pre-cap target for this bucket


@dataclass(frozen=True)
class Schedule:
    algo: str
    total_qty: int
    cap: Fraction
    children: tuple[ChildOrder, ...]
    unscheduled_qty: int
    rate: Fraction | None = None

    @property
    def qtys(self) -> list[int]:
        return [c.qty for c in self.children]

    def cap_respected(self) -> bool:
        return all(c.qty <= self.cap * c.bucket_volume for c in self.children)


def _resolve_cap(cap: float | Fraction | None, costs_path: str | Path) -> Fraction:
    cfg = load_participation_cap(costs_path)
    if cap is None:
        return cfg
    c = _frac(cap)
    if c <= 0 or c > cfg:
        raise ValueError(f"cap {c} must be in (0, {cfg}] (costs.yaml participation_cap)")
    return c


def _check_inputs(total_qty: int, volumes: Sequence[float]) -> list[Fraction]:
    if not isinstance(total_qty, int) or isinstance(total_qty, bool) or total_qty < 0:
        raise ValueError("total_qty must be a non-negative int (whole contracts)")
    if len(volumes) == 0:
        raise ValueError("need at least one bucket")
    v = [_frac(x) for x in volumes]
    if any(x < 0 for x in v):
        raise ValueError("bucket volumes must be >= 0")
    return v


def _apply_cap(algo: str, total: int, targets: list[int], vols: list[Fraction], cap: Fraction, rate: Fraction | None = None) -> Schedule:
    carry = 0
    kids = []
    for i, (t, v) in enumerate(zip(targets, vols)):
        capq = math.floor(cap * v)
        carry += t
        q = min(carry, capq)
        carry -= q
        kids.append(ChildOrder(i, q, v, capq, t))
    placed = sum(k.qty for k in kids)
    sched = Schedule(algo, total, cap, tuple(kids), total - placed, rate)  # POV targets may not reach total
    assert sched.cap_respected() and 0 <= placed <= total
    return sched


def _rhu(x: Fraction) -> int:
    return math.floor(x + Fraction(1, 2))


def twap(total_qty: int, bucket_volumes: Sequence[float], *, cap: float | None = None, costs_path: str | Path = DEFAULT_COSTS_PATH) -> Schedule:
    vols = _check_inputs(total_qty, bucket_volumes)
    c = _resolve_cap(cap, costs_path)
    n = len(vols)
    base, rem = divmod(total_qty, n)
    targets = [base + (1 if i < rem else 0) for i in range(n)]
    return _apply_cap("TWAP", total_qty, targets, vols, c)


def vwap(total_qty: int, expected_volumes: Sequence[float], *, cap: float | None = None, costs_path: str | Path = DEFAULT_COSTS_PATH) -> Schedule:
    vols = _check_inputs(total_qty, expected_volumes)
    c = _resolve_cap(cap, costs_path)
    tot = sum(vols)
    if tot <= 0:
        raise ValueError("volume profile sums to zero")
    targets, cum, prev = [], Fraction(0), 0
    for v in vols:
        cum += v
        here = _rhu(total_qty * cum / tot)
        targets.append(here - prev)
        prev = here
    return _apply_cap("VWAP", total_qty, targets, vols, c)


def pov(total_qty: int, rate: float, realized_volumes: Sequence[float], *, costs_path: str | Path = DEFAULT_COSTS_PATH) -> Schedule:
    vols = _check_inputs(total_qty, realized_volumes)
    c = load_participation_cap(costs_path)
    r = _frac(rate)
    if r <= 0 or r > c:
        raise ValueError(f"POV rate {r} must be in (0, {c}] (costs.yaml participation_cap)")
    remaining, targets = total_qty, []
    for v in vols:
        q = min(remaining, math.floor(r * v))
        targets.append(q)
        remaining -= q
    return _apply_cap("POV", total_qty, targets, vols, r, rate=r)


def submit_schedule(
    schedule: Schedule,
    gateway: Any,
    *,
    instrument: str,
    side: str,
    id_prefix: str,
    ord_type: str = "LIMIT",
    limit_price: float | None = None,
    ts: float = 0.0,
    buckets: Sequence[int] | None = None,
) -> list[RiskDecision]:
    """Send child orders (all buckets, or the given bucket indices) through the risk gateway only."""
    out = []
    for c in schedule.children:
        if c.qty <= 0 or (buckets is not None and c.index not in buckets):
            continue
        intent = OrderIntent(f"{id_prefix}-{c.index}", instrument, side, c.qty, ord_type, limit_price, ts)
        out.append(gateway.submit(intent))
    return out
