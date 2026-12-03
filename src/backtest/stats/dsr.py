"""Probabilistic and Deflated Sharpe Ratio (Bailey and Lopez de Prado, JPM 40(5), 2014).

    PSR(SR*) = Phi[ (SR - SR*) sqrt(T-1) / sqrt(1 - g3*SR + (g4-1)/4 * SR^2) ]        (per-period SR)
    SR0      = sqrt(V{SR}) * [ (1-g) Phi^-1(1-1/N) + g Phi^-1(1-1/(N e)) ],  g = Euler-Mascheroni
    DSR      = PSR(SR0)

``kurt`` is the NON-excess kurtosis (normal = 3). With ``periods_per_year`` given, ``sr`` and
``var_sr`` are annualised (SR, SR^2) as in the paper's example and converted per period.
Effective trials follow App. A.3: N_hat = rho + (1 - rho) * M.
"""
from __future__ import annotations

import math

import numpy as np

from ._normal import cdf, ppf

EULER_GAMMA = 0.5772156649  # the constant the paper's own code uses


def expected_max_sr(n_trials: int, var_sr: float) -> float:
    """E[max SR] over ``n_trials`` zero-mean trials with SR variance ``var_sr`` (SR0)."""
    if n_trials < 1:
        raise ValueError("n_trials must be >= 1")
    if n_trials == 1:
        return 0.0
    z = (1 - EULER_GAMMA) * ppf(1 - 1.0 / n_trials) + EULER_GAMMA * ppf(1 - 1.0 / (n_trials * math.e))
    return math.sqrt(var_sr) * z


def psr(sr: float, sr_benchmark: float, n_obs: int, skew: float = 0.0, kurt: float = 3.0) -> float:
    """P[true SR > sr_benchmark]; all Sharpe ratios per period."""
    if n_obs < 2:
        raise ValueError("n_obs must be >= 2")
    var_term = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    if var_term <= 0:
        raise ValueError(f"non-positive PSR variance term {var_term}; check skew/kurt and SR units")
    return cdf((sr - sr_benchmark) * math.sqrt(n_obs - 1) / math.sqrt(var_term))


def dsr(
    sr: float,
    n_obs: int,
    n_trials: float,
    var_sr: float,
    skew: float = 0.0,
    kurt: float = 3.0,
    periods_per_year: float | None = None,
) -> tuple[float, float]:
    """Deflated Sharpe Ratio. Returns ``(dsr, sr0)`` with ``sr0`` per period when annualised input."""
    sr0 = expected_max_sr(int(round(n_trials)) if n_trials >= 1 else 1, var_sr)
    if periods_per_year:
        root = math.sqrt(periods_per_year)
        sr, sr0 = sr / root, sr0 / root
    return psr(sr, sr0, n_obs, skew, kurt), sr0


def sample_moments(returns) -> tuple[float, float, float, int]:
    """Per-period SR, skewness, non-excess kurtosis, T of a return series (NaNs dropped)."""
    r = np.asarray(returns, dtype=float)
    r = r[~np.isnan(r)]
    if r.size < 3:
        raise ValueError("need at least 3 observations")
    sd = r.std(ddof=1)
    if sd == 0:
        raise ValueError("zero-variance returns")
    z = (r - r.mean()) / sd
    return float(r.mean() / sd), float((z**3).mean()), float((z**4).mean()), int(r.size)


def effective_trials(trial_returns) -> tuple[float, float]:
    """``(N_hat, rho_bar)`` from a T x M matrix of trial returns; rho_bar = mean off-diagonal corr
    (clipped to [0,1]); ``N_hat = rho + (1 - rho) * M``."""
    X = np.asarray(trial_returns, dtype=float)
    if X.ndim != 2:
        raise ValueError("expected a T x M matrix")
    M = X.shape[1]
    if M == 1:
        return 1.0, 1.0
    C = np.nan_to_num(np.corrcoef(X, rowvar=False), nan=0.0)
    rho = float(np.clip((C.sum() - np.trace(C)) / (M * M - M), 0.0, 1.0))
    return rho + (1.0 - rho) * M, rho
