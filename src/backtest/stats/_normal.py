"""Standard normal cdf / quantile from the stdlib (no scipy dependency)."""
from __future__ import annotations

from statistics import NormalDist

_N = NormalDist()


def cdf(x: float) -> float:
    return _N.cdf(x)


def ppf(p: float) -> float:
    return _N.inv_cdf(p)
