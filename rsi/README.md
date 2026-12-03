# rsi/ — forecast versions for the RSI v4 inner loop (player side)

The standard is `docs/architecture/10-RSI指南-信息指标优先与两层循环.md`; the project mapping is
`docs/architecture/11-RSI-v4落地方案-信息指标循环.md` (rules revision **H1.1** since 2026-11-17, `rsi/HARNESS_REVISIONS.md`;
the section "H1.1" below lists what changed for a version author). The unit of
the inner loop is a **forecast version**, scored on an information metric (QLIKE against the realised RTH variance of
the next SPX session), not a strategy scored on PnL. The ruler, zones, labels, benchmarks, acceptance rules, lint,
runner and agent skills live in the judge repo (`~/quant/harness-eval-dev/eval/rsi/`, frozen to
`~/quant/harness-eval/` by the human's `judge_sync`). **A round's agent may write only `rsi/versions/<id>/`.**

## The problem a version solves (docs/11 §2.1, fixed by the harness)

* Cutoff: NYSE trading day D, 20:00 America/New_York + 1 s (`ctx.sample.cutoff_ts`; `eval/rsi/problem.cutoff_ts`,
  ruling R1: the D 16:00 `options_eod` snapshot becomes available at 20:00:01 EDT).
* Instrument: SPX.
* Outputs, both **predicted variances in daily units, > 0 and finite**:
  * `h_rth`: forecast of `rv_rth(D+1)` = sum of squared 5-minute log returns of SPX over D+1's 09:30–16:00 ET session;
  * `h_gap`: forecast of `gap2(D+1)` = squared log gap from D's 16:00 close to D+1's 09:30 bar **close** (H1.1; H1
    used that bar's open, stale before the late 2010s).
  * rv_rth's P_0 is the same 09:30 close (H1.1), so its first 5-minute return runs 09:31 -> 09:35 (n stays 78 / 42).
* Nothing else. Positions, monetisation, costs are not in a version (they happen after the gate, Rubric D + lockbox).

## H1.1 — what changed for a version author (PLAYER-RSI-004)

Standard: `rsi/HARNESS_REVISIONS.md` §H1.1; judge side `~/quant/harness-eval-dev` (JUDGE-RSI-006, master 79d03de):
`docs/rsi/DECISIONS-006.md`, `docs/rsi/API.md`, `docs/rsi/LOOP.md`, `docs/rsi/MEASUREMENT.md` §4.

* **Labels** (rule 7, R8): P_0 = the 09:30 bar's close for `rv_rth` and `gap2` (`eval/rsi/problem.py`
  `RV_P0_RULE = GAP_OPEN_RULE = "close_0930"`). The shared label helper `session_labels` of v001 / r-level / r-bar /
  v006 follows it (PLAYER-RSI-004): over the 1202 explore sessions its rv_rth and gap2 equal the judge's
  `labels_h1s1_explore_p0-close_0930.parquet` to max |Δ| 4.3e-19 and 0 (no NaN mismatch). v002..v005, v007..v009
  keep their H1 helper (historical candidates; a version re-judged under H1.1 copies v006's helper).
* **`version.json` fields** (R3, R7, R13; validated by the lint):
  * `target`: `"h_rth"` (default) or `"h_gap"`, the output the version is judged on (QLIKE vs rv_rth or vs
    gap2 > 0) against that target's champion; the champion is a pair (h_rth, h_gap) = (v006, v001) at the start of
    H1.1. The identical rule counts changes of the declared output only, so a gap-only version declares `h_gap`
    (v009 does).
  * `revision`: the harness revision the version was written under (`"H1"` for v001..v009 and the references).
  * `constants`: `{"inherited": N, "new": M, "pit": K}`, required for every version not declaring
    `rules_revision: "H1"`. inherited = fixed numbers copied unchanged from the parent; new = fixed numbers this
    version adds; pit = coefficients fitted point in time inside the version (`ctx.fit_cache`, expanding window,
    weekly refit at the latest). Exchange, label, IV2 and stratum rule constants and structural integers are not
    counted. The shipped versions carry their count and its reasoning (`constants_detail`); v006 =
    {inherited 4 (v002's explore-fitted lc_*), new 0, pit 6 (HAR-RS + Duan)}.
  * `stochastic`: `false` unless the version draws seeded random numbers (then the rerun uses the H1 keep rule
    instead of the determinism check, R10).
* **Params-source rule** (rule 2, `eval/rsi/lint.py` `check_params`): every number in `params.json` needs a source in
  `_source` (one string, a `{key: source}` map, or the harness writer's `{"file": ...}`): `harness:<benchmarks_*.json
  | references_*.json>` (the file must exist and hold that very number) or `literature:<citation, year before 2010>`.
  Nothing fitted by the agent on explore. r-level / r-bar pass (written by `python -m eval.rsi.measure params` from
  `benchmarks_h1s1_p0-close_0930.json`); v002..v009 fail it as written (their lc_* / ev_* / cal_theta were fitted on
  explore under H1). New constants are fitted point in time in the version or cited from pre-2010 literature; the
  first H1.1 round (v010) re-expresses v006's lc_* point in time.
* **Briefs**: a round's brief is `rsi/BRIEF_TEMPLATE.md` filled with the champion pair, the parent, the journal
  pointer, the hard rules and the last 8 journal records, nothing else (rule 3); every rule lives in the judge's
  skills.
* **What an agent may read**: the explore zone only: `~/quant/ext/rsi-measure-h1s1/*_explore_*` files (labels,
  benchmarks), `benchmarks_h1s1_p0-close_0930.json`, `table_h1s1_p0-close_0930.*`, the agent-readable
  `references_h1s1_<v>_p0-close_0930.json`, explore runs under `rsi/runs/`. Never `~/quant/rsi-archive` or
  `~/quant/rsi-private` (judge-owned decide / gate caches), and no label, bar-derived rv or gap2 of a non-explore date
  in any form: `eval.rsi scan-transcript` flags such reads after every round (R14).
* **`ctx.data.instruments(table)` is point in time** (rule 11, R16): it lists only ids with a row visible at the
  view's cutoff. Inside `ctx.fit_cache(..., refit="M")` the view is bound to the 1st of the month, so a monthly cache
  of the listing misses ids first listed between the 1st and D (see the next item). `rsi/_testing/fake_api.py`
  mirrors the judge's `PitIndex`.
* **Monthly option listing (PLAYER-RSI-004, coordinator ruling A):** r-bar and v002..v009 cache the `options_eod`
  listing per month (`spx_option_ids`, `refit="M"`). Under the point-in-time listing that cache misses the ids first
  listed after the 1st: measured on the 1202 explore origins, the ATM chain id set shrinks on 983 (81.8 %), median
  37 % of the ids missing; on a random 60 affected origins IV2 changed on 15 (p90 |Δ ln IV2| 0.107, max 0.389).
  **r-bar and v006 carry the fix**: `implied_var` adds `add_late_ids(index, ctx.data.instruments("options_eod"),
  first)`, the ids of the sample's own listing in the month's expiry window that the anchor listing lacked (both
  listings are at or before D's cutoff). This restores the H1 chain: v006's IV2 equals the H1 chain's exactly on the
  60 origins, and r-bar reproduces benchmarks IV2 again. v002..v005 and v007..v009 keep the H1 code (never run
  again as candidates); **an H1.1 re-expression of any of them (e.g. v009 as the first gap candidate) must copy
  v006's `implied_var` and `add_late_ids`.**

## Layout

```
rsi/
  README.md               this file
  HARNESS_REVISIONS.md    outer loop record (H1, H2, ...; append only; only the human approves)
  journal.jsonl           one line per round, written by the runner (format below)
  versions/<id>/          a version (the only thing a round's agent writes)
    version.json
    pipeline.py
    params.json           reference versions only: constants the HARNESS fits on explore and writes
    *.py, prompts/        optional helper modules / prompts (H1: no prompts are read, there is no ctx.llm)
  versions/v001/          baseline log HAR-RV: the first champion
  versions/r-level/       reference: v001 x c (never a champion)
  versions/r-bar/         bar: w HAR + (1-w) IV2, x k on FOMC/CPI/NFP next days (never a champion)
  _testing/fake_api.py    local test double of harness.api on Store.as_of (tests only; not the harness)
  runs/                   runner results, per run (gitignored)
  cache/                  stage cache (gitignored)
  noise.json              A/A noise floor per sample size (runner `aa`)        [coordinator, later]
  memory_probe.md         MEMORY-PROBE-001 record                               [separate task]
```

## version.json

```json
{
  "id": "v002",
  "parent": "v001",
  "title": "one line",
  "hypothesis": "what should improve and why (a mechanism, not a statistic)",
  "changes": [
    {"what": "the edit, naming the stage",
     "problem": "what is wrong in the parent, as a mechanism",
     "expected_effect": "what the outputs should do",
     "how_to_check": "where in the smoke stage outputs the change is visible"}
  ],
  "expected_change": {"strata": ["event", "high_vix", "quiet"], "share": 0.12, "direction": "up on event next-days"},
  "created": "YYYY-MM-DD",
  "author": "worker / session id",
  "rules_revision": "H1.1",
  "target": "h_rth",
  "revision": "H1.1",
  "constants": {"inherited": 0, "new": 0, "pit": 5},
  "stochastic": false
}
```

* `changes`: one entry per logical change, each with all four keys. A reader that cannot see results is asked, for
  each entry, whether it is visible in the smoke outputs; none visible = rejected.
* `expected_change.share`: the fraction of samples **inside the named strata** whose output should change; below
  0.05 the version is rejected before scoring (the identical rule is counted inside the target strata too).
* `rules_revision`: the H number in force when the version was written (`rsi/HARNESS_REVISIONS.md`).
* Reference versions use `parent` = the version they are built on (`v001`); they never become champion.

## pipeline.py

```python
STAGES = [("load_rv", load_rv), ("fit_har", fit_har), ("predict", predict)]

def predict(ctx, sample, upstream) -> dict:      # every stage has this signature
    ...
    return {"h_rth": 3.1e-05, "h_gap": 9.0e-06}   # the LAST stage returns exactly these two keys
```

* `fn(ctx, sample, upstream) -> dict`; `sample` is `ctx.sample`; `upstream` is `{stage name: output dict}` for every
  earlier stage of this sample. Stage outputs must be JSON-serialisable (floats, ints, str, bool, None, lists, dicts):
  the runner caches them by (stage code fingerprint, upstream key, sample, data version), so a version that changes
  only its last stage reuses the earlier ones.
* The last stage returns exactly `{"h_rth": float > 0, "h_gap": float > 0}`. A non-positive or non-finite value counts
  as no output; below 90 % valid outputs the version fails (docs/11 §4).
* Deterministic: same inputs, same bytes. A seeded model must take its seed from code, never from the clock.
* A version is a full copy: it does not import other versions. Copy the parent's stages verbatim and edit; the
  reference versions do exactly that (`tests/test_rsi_versions.py` asserts the copied stages are identical).

### What `ctx` gives (harness.api.Ctx, JUDGE-RSI-002)

| attribute | meaning |
|---|---|
| `ctx.sample` | `date` (NY session D), `cutoff_ts` (D 20:00:01 ET as UTC), `stratum` |
| `ctx.data.table(name, instrument=None, start=None)` | `Store.as_of(cutoff_ts, instrument, table=name)`: every table and instrument of the canonical store as known at the cutoff, optionally only rows with `event_time >= start`. There is no argument that moves the cutoff. |
| `ctx.data.instruments(table)` | sorted instrument ids of a table **visible at the view's cutoff** (H1.1 rule 11; inside `fit_cache` the anchor's cutoff) |
| `ctx.features(ids)` | registered features (`features/registry.yaml`) evaluated at the cutoff (offline = online) |
| `ctx.cache` | per-sample scratch dict |
| `ctx.fit_cache(key, fn, refit="D")` | `fn(data)` memoised per (stage fingerprint, key, anchor) for the run, `data` = a view bound to the anchor's cutoff (the sample date for `"D"`, the ISO week's Monday for `"W"`, the 1st of the month for `"M"`); use it for model fits. The value must not depend on which sample computes it first (v001: pairs whose target is at or before the week's first session, `refit="W"`). |
| `ctx.params` | the version's `params.json` (keys starting with `_` dropped) — being added by JUDGE-RSI-003 |
| `ctx.llm` | **not provided in H1** (docs/11 §2.3) |

`instrument` may be a list (`options_eod` has ~730 k contracts). `rsi/_testing/fake_api.py` implements this contract on
`Store.as_of` for the tests (mirroring `eval/rsi/api.py`); when the two differ, the judge's api wins and the versions
are adapted.

### What a version may import

Python standard library, `numpy`, `pandas`, `scipy`, `statsmodels`, `sklearn`, `xgboost`, and `harness.api`. Nothing
else: not `src.*` (the registered features are reached through `ctx.features`; logic you want from `src/` is restated
in the version with a citation), not another version.

### What a version may not do (enforced by `eval/rsi/lint.py`, AST, before import)

* open, read or write files; touch processes, network, environment variables, the clock as an input;
  `exec` / `eval` / dynamic imports;
* read data any other way than `ctx` (no `Store`, no parquet, no `data/` paths);
* contain a research-period year literal (2010 to 2025, in code, comments, strings or prompts): priors come from
  literature published before the research period or from point-in-time statistics computed at run time (the one
  exception is the lint's `# judge:allow-year` block, at most 2 module-level constants);
* contain a numeric literal other than 0, 1, 2, an index or a `WINDOWS` entry without a same-line
  `# source: <registry feature | fitted-on-explore:<file> | citation>` (rule (i)); module-level state other than
  constants, `global`, `functools`, `from __future__` (see `eval/rsi/lint.py` for the full list);
* output anything but the two variances; write outside `rsi/versions/<id>/`.

## Results and the journal

* `rsi/runs/<run_id>/` (gitignored): per-sample stage outputs and scores of each runner step (smoke, early, explore,
  decide, rerun); only explore is readable by the agent; decide gives one comparison line; gate gives one line.
* `rsi/cache/` (gitignored): the stage cache.
* `rsi/journal.jsonl`: **written only by the runner**, one JSON object per line, append only. The file is created
  empty; the runner's first append is a header line and readers skip it:

  ```json
  {"type": "header", "schema": "rsi-journal/1", "rules_revision": "H1", "split_id": "<split>", "created": "<ts>"}
  {"type": "round", "round": 1, "version": "v002", "parent": "v001", "champion": "v001", "status": "rejected:decide",
   "hypothesis": "...", "what_happened": "...", "learned": "...", "numbers": {"explore": "...", "decide": "..."},
   "rules_revision": "H1", "ts": "<ts>"}
  ```

  `status` is `eliminated` / `rejected:<step>` / `accepted`. Every round is journaled, passed or not; the next round's
  agent reads the last 8 lines first. Accepted versions also get a TRIAL_LEDGER `note` (written by the Orchestrator;
  it does not count toward N).
* `rsi/HARNESS_REVISIONS.md`: the outer loop (H1 ...). Any change to ruler, zones, rules, skills, tools or sampling
  is a new revision (or H*.n correction) approved by the human; every journal line carries its revision.

## Skills (the agent's system prompt)

The numbered skill files are in the judge repo, not here, so a round cannot edit them:
`~/quant/harness-eval/eval/rsi/skills/` (frozen; dev copy `~/quant/harness-eval-dev/eval/rsi/skills/`):
`00-task`, `10-diagnosis`, `20-domain`, `25-lessons`, `30-experiments`, `40-harness`, `critic`. Read them before
writing a version; this README is the format reference that `40-harness` points to.

## The shipped versions

| id | stages | role | reproduces (eval/rsi/benchmarks.py) |
|---|---|---|---|
| `v001` | `load_rv` → `fit_har` → `predict` | baseline, first champion | `har` |
| `r-level` | v001's three → `scale_level` (`h_rth × c`) | level reference | `r_level` |
| `r-bar` | v001's three → `implied_var` → `event_day` → `blend` | bar | `r_bar` (IV2 = `iv2_cc`) |

PLAYER-RSI-002: the reference versions reproduce the harness benchmarks, so that champion v001 == benchmarks `har` up
to numerical noise once the harness writes its constants. Measured on 50 random research sessions (seed 20261116):
max |har_log − benchmarks har_log| = 7.1e-15, max |IV2 − benchmarks iv2_cc| = 7.2e-16, identical rv_rth / gap2 label
series and IV2 methods. Shared stages and helpers are byte-identical across the three versions.

`params.json` (written by the harness after its explore fit, `python -m eval.rsi.measure params`,
eval/rsi/params_writer.py: it replaces the whole file with `_comment`, `_source` and the keys below; shipped with
placeholders; keys starting with `_` are dropped from `ctx.params`). **v001 has no params.json** (DECISIONS-003 R8):
its bias stays Duan's point-in-time smearing. `predict` still honours a `bias` key if one is ever written, but the
harness writes none, so all three versions run on Duan smearing.

| version | key | harness constant (benchmarks.py `consts`) | placeholder | h1s1 (written) |
|---|---|---|---|---|
| `r-level` | `c` | `r_level_c` = mean(rv / har) on explore | 1.0 (= v001) | H1 1.0113 → **H1.1 1.0109** |
| `r-bar` | `w`, `k` | `r_bar_w`, `r_bar_k` (grid, explore QLIKE) | 0.5, 1.0 | H1 0.65, 1.0 → **H1.1 0.60, 1.0** |
| `r-bar` | `phi` | `overnight_share_phi` = Σ gap2 / Σ (gap2 + rv_rth) on explore; IV2_rth = (1 − phi) IV2_cc | 0.0 (IV2 not split) | H1 0.1909 → **H1.1 0.3524** |

H1.1 values from `benchmarks_h1s1_p0-close_0930.json` (sha256 0b3e6dc6…; B 1.1743 → 1.1611), written by
`python -m eval.rsi.measure params` (PLAYER-RSI-004).

**Caveat (DECISIONS-003 R8): c and w were fitted against the benchmark HAR** (`har` = exp(har_log) · B, explore
lognormal bias B = 1.174), not against v001's Duan-smeared HAR (exp(duan) between 1.185 and 1.266, mean 1.247, on the
sample below). So r-level / r-bar as run are not exactly the explore-optimal references. Measured on the PLAYER-RSI-003
reproduction sample (50 random research origins, seed 20261116, plus 2012-10-26, 2018-12-03, 2018-12-04; labels and
benchmarks from the h1s1 measurement cache): mean QLIKE v001 0.22372 vs benchmarks `har` 0.23517, difference
−0.01145 (SE 0.00714, t ≈ −1.6, not significant); v001 has the lower loss on 21 of 53 origins. har_log agrees to
7.1e-15, so the bias term accounts for the whole difference. Whether v001 should take the explore bias B is the
coordinator's decision.

### v001 definitions (benchmarks.py HAR-RV, ruling R6; labels.py)

* RV history: `ctx.data.table("bars_1m", "SPX")`, one row per session up to D (the days with RTH bars, which are
  exactly the NYSE sessions in the store) with the harness label `rv_rth`: RTH bars, one per minute, 09:30 to the
  scheduled close (16:00; 13:00 on NYSE early closes: July 3, the Friday after Thanksgiving, December 24); P_0 = close
  of the 09:30 bar (H1.1; H1: its open), P_k = close of the last bar at or before 09:30 + 5k − 1 min, P_n = close of the last bar at or
  before the close; n = 78 (42); rv = Σ squared log differences; NaN when < 90 % of the scheduled bars, a hole
  > 15 min, no 09:30 bar or a bad price. gap2 = ln(P_0 / previous session's last RTH close)².
* Model: OLS of ln rv(s+1) on [1, ln RV_s, mean ln RV_{s−4..s}, mean ln RV_{s−21..s}] (mean of logs; NaN labels
  carried forward for the regressors only, a NaN target drops the pair), expanding window from the first session,
  refit once per ISO week on every pair whose target is at or before the week's first session (the harness refits at
  the first origin of each ISO week), `ctx.fit_cache("har:<week start>", ..., refit="W")`. `har_log` = x_D'b.
  Below 250 pairs: the 22-session mean log (the harness gives no forecast; never reached).
* `h_rth = exp(har_log + bias)`, `bias` = `ctx.params["bias"]` if present (the harness's explore log-bias, making v001
  == benchmarks `har`), else Duan's smearing ln mean exp(training residuals). **Shipped: no bias key, Duan active.**
* `h_gap` = mean of the finite gap2 of the last 22 sessions (= benchmarks `gap_mean22` when >= 15 are finite).

### IV2 convention (r-bar `implied_var`; benchmarks.py IV², ruling R7)

1. Chain: the D 16:00 `options_eod` snapshot (event_time = D), visible at the 20:00:01 cutoff; SPX and SPXW
   (`SPXO.SPX.*`, `SPXO.SPXW.*`) expiring in (D, D + 35 days], strikes within ±5 % of the D SPX close (`load_rv`
   `close_px`); one row per contract, preferring source `optionsdx.options_eod`, then the lowest `source_seq`.
2. mid = (bid + ask) / 2 when bid > 0 and ask >= bid; PM = `settlement_time` PM, or SPXW with the field missing.
3. Per (expiry, PM/AM): forward F = K* + C(K*) − P(K*) at the strike minimising |C − P| (r = 0); ATM-forward total
   variance w = the Black (undiscounted) total variance implied by the straddle C + P at the two strikes bracketing F,
   linear in strike to F (the version inverts by bisection on √w in the judge's bracket; the judge uses brentq, same
   root within 1e-12).
4. Clock = NYSE sessions in (D, E] (PM) or (D, E) (AM). Candidates: clock >= 1, sorted (clock, AM after PM, E); the
   first of the three nearest with a valid w gives `iv2_cc` = w / clock (`exact` when clock = 1, else `flat`,
   `_am` suffix for AM). None → `iv2_cc` = NaN and the blend uses HAR alone.
5. The clock's sessions are `ctx.sessions(D)`: the harness calendar as known at the cutoff (DECISIONS-003 R14/R15;
   realised sessions plus the unscheduled closures not yet announced at D), the same calendar as the judge's
   `benchmarks.clock_sessions`. The versions keep no holiday rules of their own (PLAYER-RSI-003).

Event (r-bar `event_day`, the harness `event` stratum flag): a `MACRO.FOMC` / `MACRO.CPI` / `MACRO.NFP` `event_ts`
visible at the cutoff inside (cutoff, RTH close of `ctx.next_session()`] (the next session known at the cutoff, R15). `blend`: `h_rth = (w HAR + (1 − w)(1 − phi)
iv2_cc) × (k if event)`, HAR alone without IV2; `h_gap` = v001's.

## Rulings made in PLAYER-RSI-001 (human asleep; coordinator to confirm)

1. **Bias of v001 = Duan smearing on the training residuals**, not a mean correction fitted on explore (docs/11 §3
   wording). Reason: it is the point-in-time mean correction of a log model, keeps the baseline free of
   harness-written constants, and leaves the explore level fit to r-level, whose c then measures exactly the level
   misfit that remains. If benchmarks.py's HAR-RV uses an explore bias, its numbers will differ from v001's.
2. **v001's RV input uses the target's 5-minute grid**, not the registered 1-minute `rv` (the registry has no daily
   5-minute RV feature); the grid convention above is the player's and may differ in detail from `labels.py`.
3. **c and k scale `h_rth` only**; `h_gap` of both reference versions is v001's (the references in docs/11 §3 are
   about the RTH level and the RTH bar; a gap reference is a later H revision if wanted).
4. **IV2 deviations to reconcile with benchmarks.py** (written before it exists): (a) at a cutoff of exactly 20:00 ET
   in EDT the D chain is not visible (`options_eod` available_ts = D + 1 day 00:00:01 UTC = 20:00:01 EDT), so Q = the
   previous session for most of the year — reported to JUDGE-RSI-001; (b) "D+1" is the next weekday, holidays not
   skipped (no exchange calendar is importable); (c) vendor IV is used as given, not recomputed from mids; (d) flat
   extrapolation when no expiry brackets tau*; (e) no VIX1D² cross-check (that is the judge's).
5. **API requests** to JUDGE-RSI-002 (hub notes 2026-11-16): list-valued `instrument`, `ctx.data.instruments(table)`,
   `ctx.params`, and `upstream = {stage: output}`.
6. **Stale SPX open**: the first 1-minute SPX bar's open is ≈ the previous close in most years before the late 2010s
   (the index opening value is computed before most constituents trade), so a gap label on it is near-degenerate there;
   reported to JUDGE-RSI-001. v001's `h_gap` follows the label as defined.

   **Superseded by PLAYER-RSI-002:** rulings 1, 2 and 4 (v001 and r-bar now reproduce the harness benchmarks), 5 (the
   requests are in eval/rsi/api.py or JUDGE-RSI-003).

## Rulings made in PLAYER-RSI-002 (coordinator to confirm)

**Superseded by PLAYER-RSI-003:** rulings 3, 4 and 5 (the versions use the harness's cutoff-aware calendar
`ctx.sessions` / `ctx.next_session`; no holiday rules, no Juneteenth year constant, past sessions = the calendar's).

1. **`bias` is a log-bias**: `params.json` `bias` = ln of benchmarks `har_log_bias_B` (additive on the log forecast,
   like Duan's term it replaces). The harness writer must write the log, not B itself; one key serves all three
   versions because `predict` is shared.
2. **v001 ships with Duan smearing active** (no `bias` key); with the harness's key, v001 == benchmarks `har`.
3. **Juneteenth needs one year constant**: the NYSE holiday exists from one year of the research period on; it sits in
   the lint's `# judge:allow-year` block (`JUNETEENTH_FIRST_YEAR`, the only allowed year line). Without it the IV2
   clock and the event window are wrong around that holiday in its first two years. The player's year test mirrors
   the lint's exemption (at most 2 marked constant lines).
4. **Unscheduled closures are not in the version's calendar**: a version cannot know them by rule, and the hurricane
   closure was announced after the previous trading day's cutoff, so the harness's realised-calendar clock uses
   information that was not available at that sample's cutoff. Measured differences: 3 research samples (the Friday
   before the hurricane closure, and the two sessions before the day of mourning), IV2 clock 5 vs 3, 2 vs 1, 3 vs 2;
   every other sample matches within 1e-15. Reported to the coordinator as a judge-side note; the version does not
   hard-code those dates (that would put research-period events into version code).
5. **The version's past sessions are the days with SPX RTH bars** (equal to XNYS over the whole store; asserted by
   tests/test_rsi_versions.py), so a data gap would remove a session where the harness keeps a NaN label; none exists.
6. **No VIX1D test-tail fallback in r-bar**: benchmarks `r_bar` uses beta * VIX1D² / 252 for test-tail samples without
   `options_eod`; r-bar returns HAR × k^event there (no `options_eod` after the research period). Adding it needs a
   `beta_vix1d` constant from the harness; left for the test-tail task.
7. **The versions pass the judge's lint** (`python -m eval.rsi lint`): rule (i) `# source:` comments, no `__future__`,
   no module-level calls, no `getattr`; `ctx.params` is read directly (it does not exist on `eval/rsi/api.Ctx` until
   JUDGE-RSI-003 lands, so the real runner fails on `predict` until then).

