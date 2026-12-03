"""Combinatorial Purged Cross-Validation (Lopez de Prado, AFML ch. 7 and 12).

Observations are indexed ``0..T-1`` in time order; ``t1[i] >= i`` is the index of the last
observation whose data the label of ``i`` uses (label window ``[i, t1[i]]``).

* N contiguous groups, k held out per split: ``C(N,k)`` splits, ``C(N,k)*k/N`` OOS paths
  (N=6, k=2: 15 splits, 5 paths).
* Purge: a training observation is dropped if its label window overlaps the label windows of the
  test block, i.e. ``t1[i] >= lo`` and ``i <= max(t1[lo:hi])`` (both sides of the block).
* Embargo: ``embargo`` further observations are dropped right after the purged region
  (after ``max(t1[lo:hi])``, which is at or beyond the block end).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from math import comb

import numpy as np


@dataclass
class Split:
    split_id: int
    test_groups: tuple[int, ...]
    train_idx: np.ndarray
    test_idx: np.ndarray
    test_blocks: list[tuple[int, int]] = field(default_factory=list)  # [lo, hi) per test group
    path_of_group: dict[int, int] = field(default_factory=dict)       # test group -> path id


def n_paths(n_groups: int, k: int) -> int:
    """Number of complete OOS paths: C(N,k) * k / N."""
    return comb(n_groups, k) * k // n_groups


def group_bounds(n_obs: int, n_groups: int) -> list[tuple[int, int]]:
    edges = np.linspace(0, n_obs, n_groups + 1).astype(int)
    return [(int(edges[g]), int(edges[g + 1])) for g in range(n_groups)]


def cpcv_splits(t1, n_groups: int = 6, k: int = 2, embargo: int = 0) -> list[Split]:
    t1 = np.asarray(t1, dtype=np.int64)
    T = t1.size
    idx = np.arange(T)
    if np.any(t1 < idx):
        raise ValueError("t1[i] must be >= i")
    if not 0 < k < n_groups or T < n_groups or embargo < 0:
        raise ValueError("need 0 < k < n_groups <= T and embargo >= 0")
    bounds = group_bounds(T, n_groups)
    next_path = [0] * n_groups
    out: list[Split] = []
    for sid, groups in enumerate(combinations(range(n_groups), k)):
        blocks = [bounds[g] for g in groups]
        keep = np.ones(T, dtype=bool)
        for lo, hi in blocks:
            reach = int(t1[lo:hi].max())
            keep[lo:hi] = False
            keep &= ~((t1 >= lo) & (idx <= reach))
            keep[reach + 1 : reach + 1 + embargo] = False
        test_idx = np.concatenate([np.arange(lo, hi) for lo, hi in blocks])
        paths = {}
        for g in groups:
            paths[g] = next_path[g]
            next_path[g] += 1
        out.append(Split(sid, tuple(groups), np.flatnonzero(keep), test_idx, blocks, paths))
    assert all(v == n_paths(n_groups, k) for v in next_path)
    return out


def assemble_paths(splits: list[Split], n_groups: int, k: int) -> list[list[tuple[int, int]]]:
    """Per path, the ``(split_id, group)`` supplying each group in time order; each group once."""
    P = n_paths(n_groups, k)
    table: list[dict[int, int]] = [dict() for _ in range(P)]
    for s in splits:
        for g, p in s.path_of_group.items():
            table[p][g] = s.split_id
    return [[(table[p][g], g) for g in range(n_groups)] for p in range(P)]


def leakage_count(splits: list[Split], t1) -> int:
    """(train, test-block) violations: training label windows overlapping a test block's labels."""
    t1 = np.asarray(t1, dtype=np.int64)
    bad = 0
    for s in splits:
        tr = s.train_idx
        for lo, hi in s.test_blocks:
            reach = int(t1[lo:hi].max())
            bad += int(np.sum((t1[tr] >= lo) & (tr <= reach)))
    return bad
