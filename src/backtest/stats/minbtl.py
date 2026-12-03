"""Minimum Backtest Length and Minimum Track Record Length.

MinBTL (Bailey, Borwein, Lopez de Prado, Zhu, Notices AMS 61(5), 2014), annualised SR, years::

    MinBTL(N, SR) = (E[max_N] / SR)^2,  E[max_N] = (1-g) Phi^-1(1-1/N) + g Phi^-1(1-1/(N e))
    (the paper's closed-form upper bound is 2 ln N / SR^2; ``min_backtest_length_bound_years``)

MinTRL (Bailey and Lopez de Prado 2012, per-period SR, periods)::

    1 + [1 - g3 SR + (g4-1)/4 SR^2] (Z_alpha / (SR - SR*))^2
"""
from __future__ import annotations

import math

from ._normal import ppf
from .dsr import EULER_GAMMA


def expected_max_zero_skill(n_trials: int) -> float:
    if n_trials < 1:
        raise ValueError("n_trials must be >= 1")
    if n_trials == 1:
        return 0.0
    return (1 - EULER_GAMMA) * ppf(1 - 1.0 / n_trials) + EULER_GAMMA * ppf(1 - 1.0 / (n_trials * math.e))


def min_backtest_length_years(n_trials: int, sr_annual: float) -> float:
    if sr_annual <= 0:
        raise ValueError("sr_annual must be > 0")
    return (expected_max_zero_skill(n_trials) / sr_annual) ** 2


def min_backtest_length_bound_years(n_trials: int, sr_annual: float) -> float:
    return 2.0 * math.log(n_trials) / sr_annual**2


def max_trials_for_length(years: float, sr_annual: float, n_cap: int = 10_000_000) -> int:
    """Largest N with ``MinBTL(N, SR) <= years`` (E[max] is increasing in N: binary search)."""
    if min_backtest_length_years(2, sr_annual) > years:
        return 1
    lo, hi = 2, 4
    while hi < n_cap and min_backtest_length_years(hi, sr_annual) <= years:
        lo, hi = hi, hi * 2
    hi = min(hi, n_cap)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if min_backtest_length_years(mid, sr_annual) <= years:
            lo = mid
        else:
            hi = mid
    return hi if min_backtest_length_years(hi, sr_annual) <= years else lo


def min_track_record_length(
    sr: float, sr_benchmark: float, skew: float = 0.0, kurt: float = 3.0, alpha: float = 0.05
) -> float:
    """Periods needed so that P[SR > benchmark] >= 1 - alpha; ``inf`` if ``sr <= sr_benchmark``."""
    if sr <= sr_benchmark:
        return math.inf
    z = ppf(1 - alpha)
    return 1.0 + (1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr) * (z / (sr - sr_benchmark)) ** 2
