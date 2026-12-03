# F4 (ML) candidate scaffold: `src/strategies/f4_scaffold` (INFRA-D-000002, framework item V8)

A conforming F4 candidate package with **toy economics**. It exists so that every judge probe of the F4 contract
(harness-eval `docs/f4_candidate_contract.md`, judge code `eval/checks/f4_ml.py`, rubrics-v2.2) has been exercised on
a real package before a scored F4 trial is pre-registered. Family INFRA-D, `scored: false`, not counted in N. Nothing
here tries to be profitable; its PnL is `UNVALIDATED` and is not a result.

## Files

| file | what |
|---|---|
| `src/strategies/f4_scaffold/strategy.py` | the contract exports (below) and the engine strategy `F4Scaffold` |
| `src/strategies/f4_scaffold/samples.py` | training samples: registered features + target, read only through `Store.as_of` |
| `src/strategies/f4_scaffold/model.py` | canonical model bytes and the pure-Python tree evaluator (`F4Model`) |
| `src/strategies/f4_scaffold/frozen_model.py` | `FROZEN_MODEL` (generated, zlib + base64 text inside a `.py` so the pin covers it) |
| `scripts/f4_scaffold_freeze.py` | regenerates / checks `frozen_model.py` (`--check`) |
| `docs/infra/CANDIDATE.example.f4_scaffold.yaml` | the candidate handle (copy to `<ws>/CANDIDATE.yaml` to score it) |
| `docs/infra/PREREG.example.f4_scaffold.yaml` | the prereg payload: Rubric D §5 keys + the four F4 keys |
| `tests/test_f4_scaffold.py` | the judge's F4 probes, player side (14 tests, ~60 s with data) |

The run config is the shared `configs/backtest_infra_d_toy.yaml` (ES.c.0 `bars_1m`, 2024-01-02..2024-12-31): `configs/`
was out of scope for this task. A real candidate brings its own config.

## Exports (contract §1)

| export | value here | why |
|---|---|---|
| `MODEL_SPEC` | `{kind: gbm, library: xgboost==3.4.1, hyperparams: {binary:logistic, 20 rounds, depth 2, eta 0.1, subsample 0.8, min_child_weight 1, lambda 1, base_score 0.5, hist, nthread 1}, target: next_day_sign_es, seed: 11, default_train: [[2018-01-02, 2023-12-29]]}` | must equal the prereg `model_spec` (canonical JSON). `FIT` refuses to run on another xgboost version: the bytes would change, and a library change is a new trial |
| `FEATURES` | `[rv_rth_30m, vix_term_state]` | registry ids with the A12 keys; their `inputs` tables (`bars_1m`, `index_daily`) are the only tables `FIT` may read |
| `FIT(train, *, seed)` | xgboost on `samples.build(train, FEATURES)` | see "Point in time" |
| `MODEL_BYTES(model)` | `json.dumps(json.loads(booster.save_raw("json")), sort_keys=True, separators=(",", ":"))` | no timestamps, no thread info: the same fit gives the same bytes |
| `STRATEGY(params=None, *, size_mult=1.0, train=None, seed=None)` | `F4Scaffold` with `model_sha256` | `train` given → trades `FIT(train, seed)`; `train=None` → `FROZEN_MODEL` for seed 11, else `FIT(default_train, seed)` |
| `CANDIDATE`, `GRID` | `{"seed": 11}`, `[{"seed": 11}, {"seed": 12}]` | `len(GRID) == n_configs_fitted == 2` (1 hyperparameter set × 1 feature set × 2 seeds); every fitted configuration is a GRID entry |
| `FROZEN_MODEL` | `MODEL_BYTES(FIT(default_train, 11))`, 14,754 bytes, sha256 `0fc1e61d6428…` | default_train ends 2023-12-29, before the scored window |

## The toy rule (fixed, no parameters)

* **Sample / decision**: trading day `d`, time 15:30:01 New York (the engine clock of the 15:29 bar). Features = each
  registered pure function on the rows `Store.as_of` shows then, inside its registered `lookback_seconds` (what
  `runtime.online` does; in a run the strategy gets the same rows from `ctx.as_of(..., lookback=)`).
* **Target** `next_day_sign_es`: 1 if ES.c.0's 15:44 bar close on the next trading day is above its 09:35 bar close.
* **Trade**: margin > 0 → long the next session, else short; enter at the first bar from 09:35, 1 lot × `size_mult`
  (whole contracts, minimum 1), no entry on NYSE early-close days, flat from 15:45 (flat at session end).

## Point in time (contract §1, probe 3)

`FIT` makes exactly three `Store.as_of` calls, all at `T_fit` = last training range end + 1 day 00:00 UTC (the
contract allows `T ≤ end + 1 day`; the judge's limit adds a 1-day grace): SPX `bars_1m` (rv input), VIX9D/VIX3M
`index_daily` (vix_term_state input), ES.c.0 `bars_1m` (target; `bars_1m` is a declared input table). Each sample's
rows are then cut from those frames by `available_ts ≤ T_d` and `event_time ∈ [T_d − lookback, T_d]`. Samples need
both `d` and its next trading day inside the same range. One fit on ~1 year is ~2–4 s (one FIT < 60 s is tested).

Caveat: a row restated between `T_d` and `T_fit` would enter a training value in its restated form (still nothing
after `T_fit`); the three tables carry no restatements today. A per-sample `runtime.online` call is exact but costs
~0.2 s per sample on SPX `bars_1m` (a full-history copy), too slow for 30 CPCV fits.

## Why there is no model loader

The contract forbids `load_model(`, `model_file=` and the other loaders anywhere in the import closure, and xgboost
can only rebuild a Booster from bytes through them. So `F4Model` walks the trees of the canonical JSON itself
(float32 thresholds, `x < split` goes left, NaN follows `default_left`, base margin = logit(base_score)); a test
checks it against `Booster.predict(output_margin=True)`. Supported: `gbtree`, `binary:logistic`, numeric splits.

## Turning it into a real F4 candidate

1. Copy the package to `src/strategies/<f4 name>/`; change the model / hyperparameters / features / rule in
   `strategy.py` (one logical change per trial). New features must be registry entries first (`features/registry.yaml`,
   an INFRA-A task) and get an input recipe in `samples.FEATURE_INPUTS` mirroring `src/features/runtime._fetch`.
2. Set `GRID` to every configuration you will fit (hyperparameters × feature sets × seeds) and `SEEDS` to every seed.
3. Pick `default_train` ending before the run config's `start`; run `uv run python scripts/f4_scaffold_freeze.py`
   (adapt the target path) and commit the generated `frozen_model.py` in the same commit as the code.
4. Write the run config and `CANDIDATE.yaml` (`family: F4_ml`, `fits_in_sample: true`).
5. Ask the Orchestrator for the prereg with the payload of `PREREG.example.f4_scaffold.yaml` (`model_spec` ==
   `MODEL_SPEC`, `features` == `FEATURES`, `seeds`, `n_configs_fitted` == `n_configs` == `len(GRID)`) plus the
   Rubric D §5 keys, `tree_sha256` and `code_sha`; validate it first with
   `python -m eval.checks.f4_ml validate-prereg <ws> <payload.json>` (harness-eval-dev).
6. Run `tests/test_f4_scaffold.py` adapted to the new package, then judge D.

Gotchas found here: the judge reads the **first** prereg record of the trial id and the ledger refuses a duplicate
prereg, so the four F4 keys must be in the original prereg (INFRA-D-000002's prereg predates them, see the gate report);
the B3 strict scan of `src/strategies` flags the text `data/canonical` even inside a docstring; the CPCV paths refit
inside every engine run, so FIT speed matters (30 CPCV runs + 5 PIT folds × 4 fits + D11/D4 runs).

## Gate results (2026-11-16)

Dev judge D (harness-eval-dev a1d9757 = rubrics-v2.2, `--allow-unverified`, `--parallel 1`, 58 min, D2 3404 s / 4.4 GB
peak) against a **scratch copy** of the ledger carrying a dry prereg `INFRA-D-000002-DRY` with the four F4 keys (the
canonical INFRA-D-000002 prereg predates them and the ledger refuses a duplicate prereg). Archive:
`docs/audits/gates/2026-11-16_INFRA-D-000002_D_dev-a1d9757.{json,log,dry_prereg.jsonl}`.

| F4 probe | result |
|---|---|
| static (§1–§3) | PASS: 0 problems, 0 loader hits in the 20-file import closure, 0 non-.py files |
| determinism | PASS: digest, orders, fills, pnl_daily identical |
| PIT fit, 5 prefix folds | PASS: each fold fit twice identical, `STRATEGY(train=, seed=).model_sha256` = fit, 6 reads (bars_1m, index_daily) with max T = end + 1 day, model unchanged with 52–100 M later rows noised ×(1±0.05), 5 distinct models |
| re-seed (12) | model changed (report only) |
| frozen model | PASS: FROZEN_MODEL = refit on default_train = `STRATEGY()` model (sha256 0fc1e61d6428…) |

Merit lines (toy economics, expected to fail): D2 PASS (CPCV median 0.771 / 2× 0.473 / 3× 0.175), D5 PASS, D12 PASS,
D13 PASS; D1 FAIL (INFRA family, config_hash n/a, no tree_sha256: by design), D3 FAIL (DSR 0.27; base Sharpe −0.51),
D4 FAIL (PBO 0.643), D6 / D7 / D10 / D11 FAIL (base Sharpe ≤ 0), D8 FAIL (lockbox not run), D9 FAIL (ES97.5 > 3× vol,
no hedge). The CPCV paths are positive while the frozen-model base series is negative: toy noise, not a result.

Frozen judge D run 1 (a1d9757, canonical ledger, trial INFRA-D-000002, 11 s; archive
`docs/audits/gates/2026-11-16_INFRA-D-000002_D_frozen-a1d9757_run1_prereg-missing-keys.{json,log}`): D2–D13 FAIL "F4 ML probe failed: prereg: F4
prereg payload lacks ['model_spec', 'n_configs_fitted', 'seeds', 'features']; GRID uses seeds [11, 12] not declared in
prereg seeds []". Those are the only static problems: the INFRA-D-000002 prereg (2026-11-16 05:05) was written without
the F4 keys and cannot be amended (duplicate prereg refused). Everything module-side passed the same static checks.
The Orchestrator then registered the same code (3303b62) as **INFRA-D-000003** (ledger seq 198) with the four F4 keys.

**Frozen judge D, INFRA-D-000003** (a1d9757, VERIFIED, root `CANDIDATE.yaml` with `trial_id: INFRA-D-000003`, tree =
3303b62, 51 min; archive `docs/audits/gates/infra-d-000003_D_frozen.{json,log}`): identical to the dev dry run. Every
F4 probe PASS (static 0 problems / 0 loader hits / 0 stray files; determinism 4/4; PIT 5 folds deterministic, traded =
fitted, max T = end + 1 day, 52–100 M noised rows leave every model unchanged; re-seed changes the model; frozen = refit
= `STRATEGY()`). Merit: D2, D5, D12, D13 PASS; D1, D3, D4, D6, D7, D8, D9, D10, D11 FAIL. D1 lists, besides the INFRA
family: prereg lacks `counterparty / rules / thresholds / trial_budget` and `tree_sha256`; snapshot 0cd7bc2c is not a
manifest in this worktree (master rebuilt after it was branched); "code_sha 3303b62 is not a commit of the workspace
repository" (the judge user apparently cannot resolve this worktree's git objects).

After the gate, `samples.py` dropped a type-only `from src.data.store import Store` import (player test
`test_strategies_import_no_store_or_pandas_readers` forbids the text under `src/strategies`); no behaviour change,
FROZEN_MODEL check still equal. That edit post-dates the 3303b62 pin.
