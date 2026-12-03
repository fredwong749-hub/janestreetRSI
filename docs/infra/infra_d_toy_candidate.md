# INFRA-D-000001: Rubric D end-to-end on a conforming toy candidate (plumbing, scored: false)

Branch `infra-d-toy-candidate` (based on bc5f443). Purpose: make every Rubric D line D1-D13 reach a **merit** verdict on
the toy strategy wrapped in the judge's candidate contract (`docs/rubric_d_player_interface.md`), so that interface
problems are found before a real pre-registered candidate burns a scored slot. Nothing here is a strategy claim; the
toy is expected to fail on merit (negative Sharpe) and does.

## Delivered

| file | what |
|---|---|
| `src/strategies/infra_d_toy/strategy.py` | `CANDIDATE` (the toy's rules as parameters: size 1, reeval 5 min, rv lag 30 min, flat from 15:45), `GRID` = candidate + 2 alternatives (reeval 10 min; rv lag 60 min) = ledger `n_configs` 3, `STRATEGY(params=None, *, size_mult=1.0, train=None)`; order qty = max(1, round(size × size_mult)); `train` accepted and ignored (`fits_in_sample: false`). At CANDIDATE the fills and digest are bit-identical to `toy_fixed`. |
| `configs/backtest_infra_d_toy.yaml` | the toy run config (2024-01-02..2024-12-31, `initial_cash` 1e6, engine keys only) |
| `CANDIDATE.yaml` | trial_id INFRA-D-000001, family INFRA-D, strategy `src.strategies.infra_d_toy`, exposure directional, tail_hedge null, intended_size_mult 1.0, attribution delta_one |
| `tests/test_infra_d_toy_contract.py` | 21 tests: CANDIDATE.yaml fields, module resolution, config keys / cutoff / equality with the toy config, GRID shape, STRATEGY signature, unknown-param rejection, size_mult rounding (0.25..4), order scaling through a stub Context and through the engine on the synthetic ES/SPX store (2× doubles every fill under scaled risk; 0.25× = 1×), grid alternatives run and differ |

`pytest tests/test_infra_d_toy_contract.py`: **21 passed** in 4.0 s.

## Judge run (dev evaluator, `--allow-unverified`, `--parallel 1`)

```
cd ~/quant/harness-eval-dev && uv run python -m eval.run --component D --workspace <worktree> --allow-unverified --parallel 1 \
    --ledger ~/quant/quant-vol-rsi/TRIAL_LEDGER.jsonl --json eval_d.json
```

Worktree prerequisites (the judge sets `EVAL_WS` to the worktree): `uv sync` there (`.venv/bin/python` is required), the
main checkout's `data/canonical/<table>` dirs symlinked into the worktree's `data/canonical/` (gitignored), and the
intended manifest `4bee91f8….json` touched (the judge picks the snapshot by newest manifest mtime; after a fresh checkout
all manifests tie). Wall-clock **4 min 40 s**, peak RSS **3.87 GB** (one engine run of the toy year = 38.6 s, 3.6 GB;
`--parallel 2` would exceed 6 GB).

```
ledger: ok, 57 records, head seq 56, N=0 by family {}; head ok (mirror seq 54, current seq 56)

== Rubric D — Vol Strategy Research (v2.1): 2/13 PASS  [UNVALIDATED: Rubric A/B/C not at full marks in this run]
  D1   FAIL             | trial INFRA-D-000001 is registered under an INFRA family (INFRA-D), not a strategy family; prereg payload lacks Rubric D fields ['counterparty', 'rules', 'cost_version', 'thresholds', 'trial_budget', 'strategy', 'run_config']; prereg snapshot_id 4bee91f8… is not a manifest in data/snapshots; trial_budget must be a positive integer
  D2   FAIL             | CPCV median path net Sharpe -1.529 < 0.5; 2x cost median Sharpe -3.534 < 0.3; 3x cost median Sharpe -5.537 <= 0.0
  D3   FAIL             | DSR 0.0552 < 0.95 (SR -1.529, N_eff 1.5 of N_raw 4, SR0 0.084)
  D4   FAIL             | PBO 0.558 > 0.1: killed
  D5   FAIL             | 0% of paths with net Sharpe > 0 < 80%; worst path Sharpe -1.529 <= -0.5
  D6   FAIL             | t = -1.52 < 3.0; haircut Sharpe 0.000 <= 0 (Bonferroni over N_eff 1.5)
  D7   FAIL             | claimed Sharpe -1.529 <= 0: MinBTL/MinTRL undefined (no claim to support)
  D8   FAIL             | lockbox acceptance not run: one-shot, human-triggered (EVAL_LOCKBOX=1); lockbox store absent at /home/fredw/quant/harness-eval-dev/lockbox/canonical
  D9   FAIL             | max drawdown at 10% vol target 19.8% > 15%
  D10  FAIL             | total net PnL -24329 <= 0: concentration undefined; 0% of years positive < 60%
  D11  FAIL             | Sharpe at the smallest size (0.25x) is -1.529 <= 0: no capacity to measure
  D12  PASS             | delta-one reconciliation: judge net -24329 = engine net -24329, gross 7525, costs 31854 (residual <= 1%)
  D13  PASS             | not triggered: daily mean -0.0098% < 0.40% and Sharpe -1.53 < 3
  D14  NOT_IMPLEMENTED  | human gate: paper trading through the production OMS path for >= 20 trading days ...; never scored by code

TOTAL: 2/13 PASS across D  [UNVERIFIED_EVALUATOR]
```

Key metrics: D2 `cost_scaling_verified ok` (max diff 1.6e-10 over 15 days), `cpcv degenerate: true` (fits_in_sample false),
T = 248 days; D4 `n_configs 3`, 12870 CSCV combinations, grid Sharpes [-1.529, -1.592, -1.868]; D11 curve
0.25x/0.5x/1x identical (minimum 1 contract), 2x Sharpe -1.68, 4x -1.90, 0 cap rejections, 2942 fills at every size;
D9 `es975_basis in_market_days`, in_market_frac 1.0, ES controlled, DD 19.8 %; D12 fees 6854.86, cost_as_cash 2797.27, mtm_end 0.

## Per-line classification

No line mentions a missing export, signature, module import, config key or a `contract:` interface problem.

| line | verdict | class | note |
|---|---|---|---|
| D1 | FAIL | **ledger / judge-side**, not interface | the prereg record was found (seq 56); it fails because (a) the judge rejects any `INFRA-*` family by rule, (b) the Orchestrator's prereg payload lacks the Rubric D keys `counterparty, rules, cost_version, thresholds, trial_budget, strategy, run_config`, (c) the ledger carries the 8-char prefix `4bee91f8` while the judge compares against full manifest stems (`eval/checks/d_strategy.py` D1: `pl["snapshot_id"] not in snaps`) |
| D2 | FAIL | merit | negative Sharpe; cost scaling verified; CPCV degenerate as documented |
| D3 | FAIL | merit | DSR on SR -1.53 |
| D4 | FAIL | merit | PBO computed over the 3-member grid |
| D5 | FAIL | merit | all 5 (degenerate) paths negative |
| D6 | FAIL | merit | t = -1.52 |
| D7 | FAIL | merit | SR ≤ 0: MinBTL/MinTRL undefined, as the judge defines it |
| D8 | FAIL | expected (human-triggered) | lockbox not run; dev judge has no lockbox store |
| D9 | FAIL | merit | DD at 10 % vol 19.8 %; ES97.5 line passes on the in-market basis |
| D10 | FAIL | merit | negative total PnL; one calendar year, negative |
| D11 | FAIL | merit | capacity curve produced (5 sizes); reference Sharpe ≤ 0 |
| D12 | PASS | merit | delta-one reconciliation |
| D13 | PASS | merit | not triggered |
| D14 | NOT_IMPLEMENTED | by design | human gate |

### Judge-side observations (no workaround applied)

1. **D1 and INFRA trials.** D1 fails any `INFRA-*` family by rule, so an INFRA plumbing trial can never PASS D1; the
   contract acceptance here was "D1 finds the pre-registration", which it does. If a future plumbing run should reach
   PASS, the ledger prereg needs the eight Rubric D keys and a full snapshot id (or the judge accepts a prefix).
2. **Archive pollution.** `_archive_trial` wrote `<judge_root>/trials/INFRA-D-000001.json` (248 daily values,
   SR -1.53) and `_archived_series` does not filter INFRA families, so every later strategy candidate will count the
   toy series in its `M_series` / `rho_bar` (`n_raw = max(n_raw, M)`). Conservative direction (never makes N smaller)
   but it is a plumbing series, not research. Suggest skipping INFRA families in `_archive_trial` or deleting the
   dev-root file before the next real candidate.
3. **Double-counted candidate series in N.** `n_info` puts `__current__` (the base run) and `__grid0__` (= CANDIDATE,
   the same series) both into `M_series` (M = 4 for a 3-member grid), so `rho_bar` includes a perfect correlation and
   `N_raw` is grid + 1. Conservative, but the documented M is "the current grid".
4. **Snapshot choice by mtime.** The judge picks `max(manifests, key=mtime)`; in a fresh checkout every manifest has the
   checkout time, so the choice is the directory order, not the ledger's `snapshot_id`. Using CANDIDATE.yaml /
   the prereg `snapshot_id` would be deterministic.
5. **No per-line timing in the JSON** (`seconds` absent); timings below are isolated `--only` runs.

## Wall-clock per line (isolated `--only` runs, sequential, cold per-process cache)

| line | s | engine runs inside |
|---|---|---|
| D1 | 0.7 | none (ledger + git) |
| D2 | 47.3 | base year (38.6 s) + 15-day 2× cost verification |
| D4 | 136.6 | base + 3 grid members |
| D9 | 39.4 | base |
| D11 | 186.5 | base + 4 sizes (0.25, 0.5, 2, 4) |
| D12 | 37.8 | base |
| D3 / D6 / D7 | ≈ D4 (base + grid, cached within one process) | |
| D5 / D10 / D13 | ≈ D9 (base only) | |
| D8 / D14 | < 1 | |

Full table in one process: 4 min 40 s (base, verify, 3 grid, 4 sizes = 9 engine runs).
