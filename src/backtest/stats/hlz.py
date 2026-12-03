"""Multiple-testing hurdles (Harvey, Liu and Zhu, RFS 29(1), 2016; Harvey and Liu, JPM 2015).

* ``bonferroni_threshold(n, alpha)``: two-sided t hurdle at FWER alpha (124 tests, 5%: 3.54).
* ``haircut_sharpe(sr, t, n_tests)``: Bonferroni haircut ``p_adj = min(1, n p)``,
  ``t_adj = Phi^-1(1 - p_adj/2)``, ``SR_h = SR * t_adj / t``. Returns ``(sr_haircut, fraction, t_adj)``.
* HLZ new-factor floor t >= 3.0. Reports must show raw and haircut Sharpe together.
"""
from __future__ import annotations

import math

from ._normal import ppf

HLZ_T_FLOOR = 3.0


def bonferroni_threshold(n_tests: int, alpha: float = 0.05) -> float:
    if n_tests < 1:
        raise ValueError("n_tests must be >= 1")
    return -ppf(alpha / (2.0 * n_tests))


def haircut_sharpe(sr: float, t: float, n_tests: int) -> tuple[float, float, float]:
    """Bonferroni haircut of ``sr`` observed with t-statistic ``t`` after ``n_tests`` tests."""
    if t <= 0 or sr == 0:
        return 0.0, 1.0, 0.0
    p = math.erfc(t / math.sqrt(2.0))          # two-sided, exact in the tail
    p_adj = min(1.0, n_tests * p)
    if p_adj >= 1.0:
        return 0.0, 1.0, 0.0
    t_adj = -ppf(p_adj / 2.0)
    sr_h = sr * t_adj / t
    return sr_h, 1.0 - sr_h / sr, t_adj
