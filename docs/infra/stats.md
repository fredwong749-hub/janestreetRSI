# Overfitting statistics (INFRA-B-000002, Rubric B7 / B8)

Package `src/backtest/stats/` (stdlib `NormalDist`, numpy only; no scipy).

| module | API |
|---|---|
| `cpcv.py` | `cpcv_splits(t1, n_groups=6, k=2, embargo=0) -> [Split]` (`train_idx`, `test_idx`, `test_blocks`, `path_of_group`), `n_paths(N,k)=C(N,k)k/N`, `assemble_paths`, `leakage_count` |
| `dsr.py` | `psr`, `expected_max_sr`, `dsr(...) -> (dsr, sr0)`, `effective_trials(TxM) -> (N_hat, rho_bar)`, `sample_moments` |
| `pbo.py` | `cscv_pbo(M, n_blocks=16)` -> `.pbo .logits .n_combinations .is_best` (vectorised, ties = average rank) |
| `minbtl.py` | `min_backtest_length_years`, `max_trials_for_length`, `min_track_record_length`, closed-form bound |
| `hlz.py` | `bonferroni_threshold`, `haircut_sharpe -> (sr_h, fraction, t_adj)` |

CPCV: purge drops a training obs if `t1[i] >= lo and i <= max(t1[lo:hi])` (both sides of each test block); embargo drops `embargo` obs after that reach.

Anchors reproduced (exact in `tests/test_stats_anchors.py`): DSR N=46 0.9505, N=100 0.9004, Normal N=88 0.9505; MinBTL(45,1)=4.998, MinBTL(7,1)=1.923, E[max](10)=1.5746; C(16,8)=12,870; Bonferroni(124)=3.538; CPCV(6,2) = 15 splits / 5 paths / 0 leaks.

Notes: pure-noise PBO fluctuates with the draw (20 configs: seeds gave 0.35-0.60), so a fixed seed matters for any band test. The Bonferroni haircut of SR 0.75 at t=3 with 200 tests is 0.15, harsher than the "about 0.32" quoted in the design doc (that figure comes from the multi-method average in HL); we implement Bonferroni only.
