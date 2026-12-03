"""B7/B8 anchors: Bailey and Lopez de Prado 2014, Bailey et al. 2014/2015, HLZ 2016."""
from __future__ import annotations

from math import comb

import numpy as np
import pytest

from src.backtest.stats.cpcv import assemble_paths, cpcv_splits, leakage_count, n_paths
from src.backtest.stats.dsr import dsr, effective_trials, expected_max_sr, psr
from src.backtest.stats.hlz import bonferroni_threshold, haircut_sharpe
from src.backtest.stats.minbtl import (
    expected_max_zero_skill, max_trials_for_length, min_backtest_length_bound_years,
    min_backtest_length_years, min_track_record_length,
)
from src.backtest.stats.pbo import cscv_pbo

PAPER = dict(n_obs=1250, var_sr=0.5, periods_per_year=250)


def test_dsr_anchor_n46():
    d, _ = dsr(2.5, n_trials=46, skew=-3, kurt=10, **PAPER)
    assert d == pytest.approx(0.9505, abs=0.005)
    assert round(d, 4) == 0.9505


def test_dsr_n100_about_090():
    d, _ = dsr(2.5, n_trials=100, skew=-3, kurt=10, **PAPER)
    assert d == pytest.approx(0.90, abs=0.01)
    assert round(d, 4) == 0.9004


def test_dsr_normal_n88():
    d, _ = dsr(2.5, n_trials=88, skew=0, kurt=3, **PAPER)
    assert d == pytest.approx(0.95, abs=0.005)


def test_dsr_monotone_in_trials():
    ds = [dsr(2.5, n_trials=n, skew=-3, kurt=10, **PAPER)[0] for n in (1, 10, 46, 100, 1000)]
    assert ds == sorted(ds, reverse=True)


def test_psr_basics():
    assert psr(0.1, 0.1, 100) == pytest.approx(0.5)
    assert psr(0.2, 0.0, 1000) > 0.99
    with pytest.raises(ValueError):
        psr(10.0, 0.0, 100, skew=0.0, kurt=-5.0)


def test_effective_trials_bounds():
    rng = np.random.default_rng(0)
    base = rng.standard_normal((500, 1))
    same = np.hstack([base] * 5)
    n, rho = effective_trials(same)
    assert rho == pytest.approx(1.0) and n == pytest.approx(1.0)
    indep = rng.standard_normal((20000, 8))
    n, rho = effective_trials(indep)
    assert rho < 0.02 and 7.8 < n <= 8.0
    # N_hat = rho + (1-rho)*M exactly
    mix = base + 0.8 * rng.standard_normal((500, 6))
    n, rho = effective_trials(mix)
    assert n == pytest.approx(rho + (1 - rho) * 6)


def test_expected_max_sr_scaling():
    assert expected_max_sr(1, 0.5) == 0.0
    assert expected_max_sr(100, 4.0) == pytest.approx(2 * expected_max_sr(100, 1.0))


def test_minbtl_anchors():
    assert min_backtest_length_years(45, 1.0) == pytest.approx(4.998, abs=1e-3)
    assert min_backtest_length_years(7, 1.0) == pytest.approx(1.923, abs=1e-3)
    assert expected_max_zero_skill(10) == pytest.approx(1.5746, abs=1e-4)
    assert max_trials_for_length(5.0, 1.0) == 45
    assert max_trials_for_length(2.0, 1.0) == 7
    assert max_trials_for_length(1.0, 3.0) >= 7 and max_trials_for_length(0.1, 1.0) == 1
    assert min_backtest_length_bound_years(45, 1.0) > min_backtest_length_years(45, 1.0)


def test_min_track_record_length():
    assert min_track_record_length(0.1, 0.1) == float("inf")
    n = min_track_record_length(0.1, 0.0, skew=0.0, kurt=3.0, alpha=0.05)
    assert n == pytest.approx(1 + (1 + 0.5 * 0.01) * (1.6448536 / 0.1) ** 2, rel=1e-4)


def test_hlz():
    assert bonferroni_threshold(124, 0.05) == pytest.approx(3.54, abs=0.005)
    assert bonferroni_threshold(1, 0.05) == pytest.approx(1.95996, abs=1e-4)
    sr_h, frac, t_adj = haircut_sharpe(0.75, 3.0, 200)
    assert 0 < sr_h < 0.75 and frac == pytest.approx(1 - sr_h / 0.75) and t_adj < 3.0
    assert haircut_sharpe(0.75, 3.0, 1)[0] == pytest.approx(0.75, rel=1e-9)
    assert haircut_sharpe(0.75, 1.0, 1000)[0] == 0.0


def test_pbo_combinations_and_noise():
    rng = np.random.default_rng(20261110)
    res = cscv_pbo(rng.standard_normal((800, 20)), 16)
    assert res.n_combinations == comb(16, 8) == 12870
    assert 0.4 <= res.pbo <= 0.6
    assert res.logits.shape == (12870,) and res.is_best.shape == (12870,)


def test_pbo_detects_real_skill_and_overfit():
    rng = np.random.default_rng(1)
    T, N = 1600, 30
    M = rng.standard_normal((T, N)) * 0.01
    M[:, 7] += 0.004           # one genuinely better configuration, persistent
    assert cscv_pbo(M, 16).pbo < 0.05
    # anti-persistent: the IS winner tends to be an OOS loser
    half = np.sign(np.arange(T) - T / 2)[:, None]
    M2 = rng.standard_normal((T, N)) * 0.01 + half * 0.004 * (rng.standard_normal(N) > 0)[None, :]
    assert cscv_pbo(M2, 16).pbo > 0.05


def _adversarial_t1(T=600, h=5):
    return np.minimum(np.arange(T) + h, T - 1)


def test_cpcv_counts_and_paths():
    assert n_paths(6, 2) == 5 and n_paths(10, 2) == 9 and n_paths(6, 3) == 10
    t1 = _adversarial_t1()
    sp = cpcv_splits(t1, n_groups=6, k=2, embargo=6)
    assert len(sp) == 15
    paths = assemble_paths(sp, 6, 2)
    assert len(paths) == 5
    for p in paths:
        assert [g for _, g in p] == list(range(6))
    for s in sp:
        assert set(s.path_of_group) == set(s.test_groups)


@pytest.mark.parametrize("embargo", [0, 3, 12])
@pytest.mark.parametrize("h", [1, 5, 40, 150])
def test_cpcv_zero_leaks_overlapping_labels(h, embargo):
    t1 = _adversarial_t1(600, h)
    sp = cpcv_splits(t1, 6, 2, embargo=embargo)
    assert leakage_count(sp, t1) == 0
    for s in sp:
        assert not set(s.train_idx) & set(s.test_idx)
        # independent brute force: no train window overlaps any test window
        idx = np.arange(600)
        for i in s.train_idx[:: max(1, len(s.train_idx) // 60)]:
            assert not np.any((idx[s.test_idx] <= t1[i]) & (t1[s.test_idx] >= i))


def test_cpcv_random_label_horizons_bruteforce():
    rng = np.random.default_rng(3)
    T = 300
    t1 = np.minimum(np.arange(T) + rng.integers(0, 60, T), T - 1)
    sp = cpcv_splits(t1, 6, 2, embargo=2)
    for s in sp:
        tr, te = s.train_idx, s.test_idx
        a = np.maximum(tr[:, None], te[None, :])           # overlap of [i,t1i] and [j,t1j]
        b = np.minimum(t1[tr][:, None], t1[te][None, :])
        assert not np.any(a <= b)


def test_cpcv_embargo_after_block():
    t1 = np.arange(600)                                    # no label overlap, pure embargo
    sp = cpcv_splits(t1, 6, 2, embargo=10)
    s = sp[0]                                              # test groups 0 and 1: [0,200)
    assert 200 not in s.train_idx and 209 not in s.train_idx and 210 in s.train_idx


def test_cpcv_rejects_bad_t1():
    with pytest.raises(ValueError):
        cpcv_splits(np.arange(100) - 1, 6, 2)
