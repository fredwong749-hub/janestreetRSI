# VOL-ML-001: the volatility agent's compute engine (EXPLORATION)

This is a multi-process XGBoost study over the canonical store. It produces an **out-of-sample (CPCV), cost-net PnL
heat map** with multiplicity accounted for: PBO, DSR and MinBTL.

It is **not a scored trial** and holds no ledger slot. Every PnL in it is UNVALIDATED. Its only legitimate use is to
pre-register ONE spec later, and that is the coordinator's decision. Verdict of this run: **nothing qualifies** (see
`summary.md`).

## Run

```sh
uv sync --extra ml                       # xgboost 3.4.1, scikit-learn 1.9.1 (optional group; default deps unchanged)
uv run python -m src.volagent.cache      # once: base inputs via Store.as_of -> var/volagent/ (git-ignored)
uv run python -m src.volagent.grid --configs src/volagent/configs.yaml --out research/2026-11-15-vol-agent/
#   add --rebuild to recompute the feature matrix / targets / payoff rows from the cached base inputs
```

The worktree needs `data/canonical/<table>` linked to the main checkout's tables (symlinks; `data/canonical/*` is
git-ignored).

Measured on this box (20 cores):

| step | wall | peak RSS |
|---|---|---|
| `cache` (Store.as_of extraction: 30.3 M option rows read, 7.33 M kept, 3,584 SPX sessions) | 78 s | 2.83 GB |
| `--rebuild` (surface 3,480 dates, features, targets, payoffs) | ~11 s, plus ~40 s for the first surface build | 1.85 GB |
| grid (16 configs, 10 worker processes, XGBoost nthread 2, CPCV 15 splits each = 240 fits) | **15.3 s** total, 13 s of fits | parent 0.37 GB; worker max 0.31 GB; **sum bound 3.39 GB** |

## Files

| file | content |
|---|---|
| `manifest.json` | Status (`pre-fit` is written before any fit, then `complete`). Also: every config with `model_spec` per the F4 contract, `config_hash`, `n_configs_fitted`, library versions, snapshot id, code commit + `src/volagent` tree sha, rules, feature sets, executor, wall time per config, RSS. |
| `fit_log.jsonl` | One line per configuration per run. The runner refuses a run whose distinct hashes, together with the logged ones, would exceed 16. |
| `heatmap.json` | Contents:<br>• rows = configs (grouped by target / feature set);<br>• columns = payoff x cost multiple; `path_cells` = the same per CPCV path;<br>• per cell: mean-path OOS net SR, min / max / per-path SR, SR of the path-averaged series, hit rate, trades, turnover, USD per trade, `informational` flag (payoff without base edge);<br>• the unconditional baselines and the gross-at-0x line per payoff, with era rows;<br>• prediction quality (OOS corr, sign hit, y < 0 base rate, top-10 gain features, CPCV leakage count = 0);<br>• PBO, DSR, MinBTL, best / worst cells, qualify verdict.<br>The file is deterministic: no timestamps. |
| `oos_predictions.parquet` | OOS prediction per decision date for 16 configs x 5 paths. |
| `summary.md` | The auto tables plus `notes.md`, the hand-written reading. |

## Design

All code is in `src/volagent/`: importable, tested, and reads data only through `Store.as_of`.

* `data.py`: the ONLY reader. Each loader makes one `as_of(CUTOFF, ...)` call (one per series for `options_eod`) and
  reduces the rows to one per session, keeping the latest `available_ts` used.
* `cache.py`: derived artefacts under `var/volagent/`. It never touches canonical data.
* `features.py`: 45 pure features in a registry list. Each has `name, family, inputs, lookback, available_at_rule`.
  `FEATURE_SETS`: `core` (34: realised + HAR + index-implied + calendar) and `full` (45: core + VX term + option
  surface).
* `surface.py`:
  - parity forward via the F2-000010 method;
  - ATM IV at the forward;
  - 25-delta IVs from the vendor delta;
  - total-variance tenor interpolation.
* `targets.py`: T1 `t1_vrp22`, T2 `t2_vrp5` and T3 `t3_absret_bucket`. T3 is defined but not fitted. Each target's
  docstring names the killed cards its payoffs touch.
* `payoffs.py`: P1-P4, short side, both legs quoted, costs-1.4.0. Each payoff names its killed relatives.
* `grid.py`: the manifest-first runner. It uses `src/backtest/stats/{cpcv,pbo,dsr,minbtl}.py`.

### Point in time (the VOL-RESEARCH-001 rule: no daily table is visible at its own 16:00 close)

Row = session D. **Decision time = the next session's 09:30 ET open** (`data.decision_ts`). **Entry = that next
session E's 16:00 option snapshot.** A value computed at D is never traded on D.

`features.check_availability` asserts, on the real build, that every input's `available_ts` is at or before the
decision time. It returns 0 late rows for every input column. `tests/test_volagent_features.py` adds three checks:

* a perturb-the-future property test on every feature;
* a lookback test;
* a real-store probe: `as_of(decision_ts)` VIX equals the matrix value, and the registered `vx_term_slope` equals the
  matrix value.

| feature family (count) | inputs | available_at_rule | catalogue id (research/2026-11-15-vol-models/catalog.yaml) |
|---|---|---|---|
| realised + HAR (18): `rv_d/5d/22d_log` (HAR d/w/m, F1 `har_design`), `rvtot_22d_log`, `bv_22d_log`, `jump_share_22d`, `neg_semivar_share_5d`, `signed_jump_d`, `parkinson/gk/rs/yz_22d_log`, `on_share_22d`, `r_on_d`, `ret_1d/5d/22d`, `dd_63d` | `bars_1m` SPX RTH | D 16:01:01 ET (bar + 61 s) | a1/a1p (RV), a2 (bipower / jump share), a5 (semivariance), a7 (range estimators), a8 (overnight split), b1 (HAR) |
| implied (11): `vix_log_var`, `vix9d_vix`, `vix_vix3m`, `vix3m_vix6m`, `vvix_log`, `vvix_vix`, `skew_idx`, `vrp_vix_rv22`, `vrp_vix_rvtot22`, `vix_chg_1d/5d` | `index_daily` | D 16:30 ET (ASSUMED) | e4 (VRP ex ante), e5 (term structure), e6 (VVIX), e7 (SKEW) |
| VX (3): `vx_term_slope` (= the registered feature), `vx_slope_rel`, `vx_basis` | `futures_daily` Cboe VX, settle null before 2013-05-20 | D+1 08:00 CT (ASSUMED) | e5 |
| surface (8): `atm30_log_var`, `atm7_log_var`, `atm_term`, `rr25`, `bf25`, `rq30`, `vrp_atm_rv22`, `atm30_vix` | `options_eod` SPX/SPXW (bid, ask, strike, cp, underlying_close, delta, iv only) | D+1 00:00:01 UTC (ASSUMED 86,401 s) | e1 (BS IV surface), e4 |
| calendar (5): `days_to_fomc/cpi/nfp`, `days_to_spx_expiry`, `dow_next` | `macro_events` (scheduled rows visible 60 days ahead); option ids (metadata) | schedule row visible at the decision time | (calendar) |

| payoff | entry | exit / settlement | features visible at entry? |
|---|---|---|---|
| P1 hedged SPX-root ATM straddle (smallest DTE >= 35), 22 sessions | E 16:00 snapshot: sell at the bid / buy at the ask | E+22 snapshot quotes; hedge at every snapshot (vendor delta) | yes: D's inputs are visible by E 09:30 |
| P2 SPXW Friday ATM straddle | E 16:00 snapshot | SPX close of the expiry session (PM) | yes |
| P3 25d/10d put spread, SPX root (smallest DTE >= 21) | E 16:00 snapshot | `SPX.SET` (AM, visible 10:30 ET on the expiry date) | yes |
| P4 SPXW weekly model-free strip (MODEL-MAP section 2.0), truncated to K/S [0.88, 1.08] | E 16:00 snapshot | SPX close of the expiry session; hedge at every snapshot | yes |

Costs: the costs-1.4.0 SPXO `quote_fill` rule, i.e. half the quoted spread plus fees of 1.53 USD per contract per side.
The ES hedge costs the rth_close half spread plus fees, 11.705 USD per contract side, with fractional contracts.
**No sqrt / Almgren impact term**: EOD chains carry no reliable volume (INFRA-A-000014). The 2022-H2 rows are
historicaldata.net 16:15 records. OptionsDX is preferred on duplicate (id, date) pairs.

### Why these 16 configurations

16 = 2 targets x 2 feature sets x 2 depths x 2 seeds. The study cap is MinBTL at SR 0.5 on 14.0 years: at most 18
trials (`src/backtest/stats/minbtl.py`).

* Each target is matched to its payoff's horizon.
* The feature-set axis asks whether the VX and option-surface inputs add anything over realised + index.
* Depth is the single capacity knob. Learning rate, number of trees, subsample, colsample, min_child_weight and lambda
  are fixed.
* Seeds are spent openly. The F4 contract counts them anyway, and the second seed measures fit instability:
  N_hat is 3.2 on P1, so the pairs are near-duplicates.

The payoff and cost-multiple columns are not fitted configurations. The DSR is nevertheless also reported at
N = 64 (configs x payoffs).

## Proposed `features/registry.yaml` entries (for INFRA-A; not edited here)

| proposal | why |
|---|---|
| `bv_22d_log`, `jump_share_22d`, `neg_semivar_share_5d` | catalogue a2 / a5 status `not_implemented`; tested here as pure functions of the session stats. |
| `yz_22d_log`, `parkinson_22d_log` | a7; the most-used split features in the grid's gain ranking. |
| `atm30_log_var`, `rr25`, `bf25`, `rq30` | e1 / e4 from `options_eod`. |
| `dd_63d`, `vvix_log` | the top T2 split features. |

Each entry would use `module: src.volagent.features`, and `function:` would wrap
`REGISTRY[<name>].fn(base_frame(...))`. Registering them needs a runtime `_fetch` branch per input table in
`src/features/runtime.py` (A12 offline = online parity). That work is INFRA-A's.

## Framework checklist (docs/architecture/09, V1-V10)

| item | status in this deliverable |
|---|---|
| V1 | **partly met.** Every feature is pure, has an `available_at_rule` and is unit-tested (point in time + lookback + exact values). A12 offline = online parity needs the registry entries above (INFRA-A). |
| V2 | **met.** Targets and payoffs declare their killed-card clauses. The gross-at-0x line per payoff is reported before and beside the model (base-edge flag, informational cells). |
| V3 | **met.** The manifest is written before the fit. The runner refuses > 16 configs (file) and > 16 distinct configs (study fit log), with tests. The manifest records library versions, seeds, snapshot, code sha and tree sha. |
| V4 | **met.** Two runs are byte-identical: a synthetic test across process runs, plus three real-data runs with identical cells. |
| V5 | **met.** Evaluation uses CPCV OOS only (6 groups, k = 2, 5-session embargo, leakage count 0). PBO, DSR and MinBTL are written into `heatmap.json`. |
| V6 | **met.** Dashboard `/api/research/volagent` and the Research page "Vol agent" tab, with EXPLORATION banner and N count. |
| V7-V10 | not this task (catalogue / F4 package / ledger / write-back). The `notes.md` reading is the input V10 needs. |
