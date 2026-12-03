"""Small statistics shared by the payoffs and the grid (PBO / DSR / MinBTL come from src/backtest/stats)."""
from __future__ import annotations

import math

import numpy as np

ANN = 252.0


def blocks(pnl: np.ndarray, hold: int) -> np.ndarray:
    """Non-overlapping sums of ``hold`` consecutive rows (a trailing partial block is dropped).

    A book that opens one lot every session and holds it ``hold`` sessions has overlapping trades; summing the
    per-entry P&L over blocks of ``hold`` entries gives approximately independent block P&Ls (only neighbouring
    blocks share a path), so the block Sharpe is not inflated by the overlap the way a per-entry Sharpe is."""
    x = np.nan_to_num(np.asarray(pnl, float))
    nb = len(x) // hold
    return x[: nb * hold].reshape(nb, hold).sum(1) if nb else np.zeros(0)


def block_sharpe(pnl: np.ndarray, hold: int) -> tuple[float, np.ndarray]:
    b = blocks(pnl, hold)
    if len(b) < 3:
        return float("nan"), b
    sd = b.std(ddof=1)
    if not sd > 0:
        return float("nan"), b
    return float(b.mean() / sd * math.sqrt(ANN / hold)), b


def nw_t(x: np.ndarray, lags: int = 2) -> float:
    """Newey-West (Bartlett) t-stat of the mean."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 10:
        return float("nan")
    e = x - x.mean()
    s = (e @ e) / n
    for k in range(1, min(lags, n - 1) + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(s / n)) if s > 0 else float("nan")
