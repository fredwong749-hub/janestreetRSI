"""Probability of Backtest Overfitting by CSCV (Bailey, Borwein, Lopez de Prado, Zhu 2015, Alg. 2.3).

M is T x N (rows = time, columns = configurations). Rows are split into ``n_blocks`` contiguous
blocks; for each of the ``C(S, S/2)`` choices of in-sample blocks (S=16: 12,870; the paper's printed
12,780 is an arithmetic slip) the in-sample Sharpe winner's out-of-sample relative rank
``w = rank/(N+1)`` gives ``logit = ln(w/(1-w))``; ``PBO = P[logit < 0]``. Ties get average ranks.
Authors' rejection convention: PBO > 0.05.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import comb

import numpy as np


@dataclass
class PBOResult:
    pbo: float
    logits: np.ndarray
    n_combinations: int
    n_configs: int
    n_blocks: int
    is_best: np.ndarray         # IS winner column per combination
    oos_rank_rel: np.ndarray    # w per combination
    oos_sr_winner: np.ndarray   # OOS Sharpe of the IS winner


def _sharpe(s1: np.ndarray, s2: np.ndarray, n: np.ndarray) -> np.ndarray:
    n = n[:, None] if s1.ndim == 2 else n
    mean = s1 / n
    var = (s2 / n - mean**2) * n / (n - 1)
    sd = np.sqrt(np.maximum(var, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(sd > 0, mean / sd, 0.0)


def cscv_pbo(M, n_blocks: int = 16) -> PBOResult:
    M = np.asarray(M, dtype=float)
    if M.ndim != 2 or M.shape[1] < 2:
        raise ValueError("M must be T x N with N >= 2")
    T, N = M.shape
    if n_blocks < 2 or n_blocks % 2 or T < 2 * n_blocks:
        raise ValueError("n_blocks must be even and T >= 2*n_blocks")
    edges = np.linspace(0, T, n_blocks + 1).astype(int)
    s1 = np.stack([M[a:b].sum(0) for a, b in zip(edges[:-1], edges[1:])])
    s2 = np.stack([(M[a:b] ** 2).sum(0) for a, b in zip(edges[:-1], edges[1:])])
    cnt = np.diff(edges).astype(float)
    combs = np.array(list(combinations(range(n_blocks), n_blocks // 2)))
    C = combs.shape[0]
    is1, is2, isn = s1[combs].sum(1), s2[combs].sum(1), cnt[combs].sum(1)
    sr_is = _sharpe(is1, is2, isn)
    sr_oos = _sharpe(s1.sum(0) - is1, s2.sum(0) - is2, cnt.sum() - isn)
    best = sr_is.argmax(1)
    rows = np.arange(C)
    v = sr_oos[rows, best][:, None]
    rank = (sr_oos < v).sum(1) + ((sr_oos == v).sum(1) + 1) / 2.0   # 1 = worst .. N = best
    w = rank / (N + 1)
    logits = np.log(w / (1 - w))
    assert C == comb(n_blocks, n_blocks // 2)
    return PBOResult(float((logits < 0).mean()), logits, C, N, n_blocks, best, w, sr_oos[rows, best])
