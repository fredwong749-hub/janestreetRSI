# Harness revisions (outer loop)

Append only. One section per revision (H1, H2, ...); comparability-preserving fixes are H<n>.<m>. Only the human
approves a revision; agents and audits propose. Every journal line, version.json and TRIAL_LEDGER note carries the
revision in force (docs/architecture/10, 外层循环).

---

## H1 — information metric first, two-layer loop (2026-11-16)

**Status:** adopted by the human; being built (judge side JUDGE-RSI-001 / JUDGE-RSI-002, player side PLAYER-RSI-001).
Rounds run under H1: **0**. Versions accepted under H1: **0**. Champion: `v001` (baseline, by definition).

### Trigger

The human's decision of 2026-11-16 04:30 PST: from now on `docs/architecture/10-RSI指南-信息指标优先与两层循环.md` is
this project's RSI standard (mapping: `docs/architecture/11-RSI-v4落地方案-信息指标循环.md`, which names this record H1).

### Findings that motivated it

* The inner loop selected on PnL (Rubric D net Sharpe / DSR / PBO of strategy trials). docs/10 documents, on the
  Analyst Desk, that a PnL-like selector has an A/A noise as large as the step between versions, degrades into rule
  search, and cannot tell whether an intermediate judgement improved. This project's record agrees in kind: families
  F1 and F3 were closed on free evidence without a scored trial, and the binding constraint is the tradable set, not
  the forecasts (TASKS / STATE, families-closed notes).
* There was no information-layer metric, no split between explore / decide / gate, no benchmark against the market's
  own forecast (IV²), no A/A floor and no per-round journal.
* Found while building H1 (PLAYER-RSI-001, reported to JUDGE-RSI-001 on the hub):
  1. `options_eod` rows become available at quote date + 1 day 00:00:01 UTC, i.e. 20:00:01 EDT: at a cutoff of exactly
     20:00 ET the D chain is invisible during daylight time, so IV² silently lags a session on most days unless the
     cutoff moves by a second or more.
  2. The first 1-minute SPX bar's open is about the previous close in most years before the late 2010s (on 10.8 % of
     the sessions of one early year exactly equal); a gap label ending at that open is near-degenerate in those years.

### Components

| component | before (H0: v3 loop, docs/08) | after (H1) | why |
|---|---|---|---|
| unit of the inner loop | strategy trial, registered in TRIAL_LEDGER, scored on PnL (Rubric D) | forecast version `rsi/versions/<id>/`, outputs `{h_rth, h_gap}` only | select on forecast quality; PnL only after the gate |
| problem | per-trial preregistration | fixed: cutoff D 20:00 ET, SPX, targets rv_rth(D+1) (5-minute RTH) and gap2(D+1) (`eval/rsi/problem.py`) | one problem makes versions comparable |
| ruler | net Sharpe, DSR, PBO, MinTRL | QLIKE (primary), paired difference vs champion with Newey–West(5) se, weekly block bootstrap, leave-one-week-out, MSE, Mincer–Zarnowitz, stratified QLIKE, coverage (`eval/rsi/ruler.py`) | a proper scoring rule robust to the noisy RV proxy (Patton) |
| data split | lockbox from 2025-07; CPCV inside the public window | research 2010-06-01..2023-12-29 in whole ISO weeks, seeded interleave explore / decide / gate 35 / 30 / 35, stratified (event weeks, high-VIX weeks, quiet), ordered frozen lists; test tail 2024-01-02..2025-06-30 run once (RAN.json); lockbox unchanged (`eval/rsi/splits.py`) | the agent sees explore only; decide and gate are out of its search |
| held-out instruments | — | none (single-index universe); compensated by the larger gate zone and the time-ordered test tail | known H1 weakness, an audit question |
| data interface | `Store.as_of(T)` with any T | `ctx.data` bound to the sample cutoff, no date argument; perturbation test (garbage after the cutoff, outputs unchanged) (`eval/rsi/api.py`) | look-ahead blocked by structure, not by prompt |
| benchmarks | none at the information layer | v001 HAR-RV (champion 0), IV², r-level (HAR × c), r-bar (w HAR + (1 − w) IV², × k on FOMC/CPI/NFP next days) (`eval/rsi/benchmarks.py`; player copies in `rsi/versions/`) | candidates must beat the market and a mechanical bar; r-level blocks "just raise the level" |
| acceptance | Rubric D gates | identical (≥ 5 % changed in target strata), early elimination (explore first 60, d/se ≥ −1.5), explore (no threshold), decide (first 200 then all, d/se ≥ 1.0 and > 0 vs r-bar and r-level), rerun (≤ 100, cache off, ≥ 60 % kept), gate (judge user, first 150 then all, d/se ≥ 1.0, > 0 vs baseline, r-bar, IV²) (`eval/rsi/accept.py`) | no non-inferiority rule; nothing decided on explore |
| noise floor | — | A/A (cache off rerun) per sample size in `rsi/noise.json`, every comparison printed as difference / A/A se | docs/10: measure the noise before iterating |
| agent permissions | worker with a shell, writes anywhere in its worktree | writes only `rsi/versions/<id>/`; lint (imports, no file / process / network / env, no research-period year literals); runner run by the coordinator; no `ctx.llm` in H1 | isolation by code |
| records | TRIAL_LEDGER (N counts every trial) | `rsi/journal.jsonl` (every round), this file, a TRIAL_LEDGER `note` per round (no N); audit AUDIT-RSI-* every 8 rounds | rejected versions are evidence |
| monetisation | the selector | after the gate only: delta-hedged straddle or VX/ES vol timing on h − IV², through the existing Rubric D preregistration + lockbox | PnL answers "can the edge be monetised", not "is it better" |
| cost | — | one round at a time, gate queue ≤ 3 | docs/10 cost control |

### Commits

* Player repo: `44cafc4` (docs 10 and 11), `0fb556a` (TASKS: H1 adopted, build tasks dispatched); PLAYER-RSI-001 on
  branch `player-rsi-001` (rsi/ layout, v001, r-level, r-bar, fake_api, tests; hashes in the merge note).
* Judge repo (`~/quant/harness-eval-dev`): JUDGE-RSI-001 (problem / labels / benchmarks / splits / ruler) and
  JUDGE-RSI-002 (api / lint / runner / accept / gate / test_zone / skills) — pending; frozen by the human's judge_sync.

### Rounds and acceptances under H1

| rounds run | accepted | champion |
|---|---|---|
| 0 | 0 | v001 |

### H1 note — PLAYER-RSI-002: reference versions reproduce the harness benchmarks (2026-11-16)

Not a new revision: no ruler, zone, rule, skill or sampling changes. The player-side reference versions are aligned
with the judge's benchmark conventions (`eval/rsi/benchmarks.py`, rulings R1, R6, R7 of docs/rsi/DECISIONS-001), so
that **champion v001 == benchmarks `har`** (and r-level == `r_level`, r-bar == `r_bar`) up to numerical noise. Without
this, "beats v001" and "beats the HAR benchmark" would be two different claims, and the HAR benchmark's level fit
(B) would sit outside the champion.

| what | before (PLAYER-RSI-001) | after (PLAYER-RSI-002) | why |
|---|---|---|---|
| v001 RV series | own 5-minute grid, sessions with >= 150 bars, first RTH bar's open | the harness label `rv_rth` (labels.py: 09:30 open bar, scheduled close incl. early closes, NaN when sparse / holed) on every session | the HAR regressors must be the labels |
| v001 HAR regressors | ln of the 5- and 22-session mean RV | mean of ln RV (R6), NaN labels carried forward | R6 |
| v001 refit | pairs with target before the ISO week's Monday | pairs with target at or before the week's first session (the harness refits at the first origin of the week), `fit_cache(..., refit="W")` | R6 |
| v001 bias | Duan smearing | `ctx.params["bias"]` = ln B (explore log-bias) when written, else Duan | R6: har = exp(x'b) · B |
| r-bar IV2 | vendor IV, calendar-day τ, bracketing interpolation, latest visible chain | ATM-forward Black straddle total variance, NYSE session clock, nearest expiry with clock >= 1 (PM before AM), D 16:00 chain | R7 |
| r-bar RTH share | none | iv2_rth = (1 − phi) iv2_cc, `phi` from params.json | R7b |
| r-bar event | event_ts on the next weekday | event_ts in (cutoff, next session's RTH close] | the harness `event` stratum |
| cutoff (fake_api) | 20:00:00 ET | 20:00:01 ET | R1 |
| lint | AST stand-in only | the judge's `eval.rsi lint` passes for all three | the runner refuses lint failures |

Measured on 50 random research sessions: max |Δ har_log| = 7.1e-15, max |Δ IV2| = 7.2e-16, identical label series and
IV2 methods. Known residual: 3 research samples next to unscheduled exchange closures, where the harness's
realised-calendar session clock differs from the version's rule calendar (one of them uses a closure announced after
the sample's cutoff). Rounds run under H1: still 0.

### H1 note — PLAYER-RSI-003: reference versions use the harness's cutoff-aware calendar (2026-11-16)

Not a new revision: no ruler, zone, rule, skill or sampling changes. The judge added `ctx.sessions(start)` /
`ctx.next_session()` (JUDGE-RSI-003 R15, harness-eval-dev 513dd27): the NYSE sessions known at the cutoff, i.e. the
realised sessions plus every unscheduled closure announced after D (`problem.sessions_known_at`, R14). The judge's IV²
clock now uses the same calendar (`benchmarks.clock_sessions`).

| what | before (PLAYER-RSI-002) | after (PLAYER-RSI-003) |
|---|---|---|
| past sessions (labels, HAR, weekly refit origin) | days with SPX RTH bars | `ctx.sessions()` up to D (a session without bars gets NaN labels) |
| r-bar IV² clock | own NYSE holiday rules (`nyse_sessions`) | `ctx.sessions(D)` |
| r-bar event window | first rule-calendar session after D | `ctx.next_session()` |
| holiday rules in versions | `nyse_holidays`, `nyse_sessions`, `# judge:allow-year` Juneteenth constant | none (deleted); only the early-close rule remains (ctx.sessions has no close times) |
| fake_api | no calendar | `Calendar` / `sessions()` / `next_session()` copied from eval/rsi/api.py + problem.py (UNSCHEDULED_CLOSURES with `# source:`) |

The 3 research samples of the PLAYER-RSI-002 residual (2012-10-26, 2018-12-03, 2018-12-04) now match the judge: the
2018 pair because the closure was announced before both cutoffs (the rule calendar did not know it), 2012-10-26
because the judge no longer counts a closure announced after the cutoff. Results in the PLAYER-RSI-003 worker report.

---

## H1.1 — robust decide, point-in-time fitting, calibrated references, closed label channel (2026-11-17)

**Status:** adopted by the human on 2026-11-17 (reply "1 2 3 4 全部" to the ranked proposals of
`docs/rsi-audits/AUDIT-RSI-001.md` §2(5): all ten proposals, plus the three rulings left open since round 1:
DECISIONS-003 R2 `instruments()` PIT index, R12 label P0, DECISIONS-004 addendum rerun edge case). Being built: judge
side JUDGE-RSI-006 (rules, labels, references, scan), player side PLAYER-RSI-004 (versions follow the label and
reference changes), realisation trial RSI-MONET-001 (proposal 8). In force from the human's `judge_sync rsi-v4-h1.1`.

Under H1: **8 rounds run** (v002…v009), **2 accepted** (v002 round 1, v006 round 5), champion **v006**; v003, v004,
v005, v007 rejected at decide, v008 eliminated early, v009 gap-only (rejected by construction, see rule 7). All H1
verdicts stand; nothing is re-judged. The auditor verified that rule 1 below leaves the H1 accept/reject history
unchanged.

### Trigger

AUDIT-RSI-001 (independent auditor, after 8 rounds): the ruler computes correctly and every journal number reproduces;
both acceptances are real information (IV² information, semivariance asymmetry) and survive a constant rescale; but
(i) one decide sample (D = 2015-08-21, rv/h ≈ 21) is 27–104 % of every decide Σd and drove the "high-vol" lessons;
(ii) all eight explore t's are partly in-sample because versions inherit v002's explore-fitted constants; (iii) the
coordinator's briefs carried rules ("d ≥ 0.01", "explore t ≥ 4", "target high-vol") that belong to the outer loop;
(iv) the label channel is convention only (round-3 disclosure, round-8 rebuild of rv to 2025-06-30); (v) the SPX 09:30
open is stale before 2017 (MEASUREMENT.md §3.1), which makes gap2 near-degenerate and leaks the overnight gap into
rv_rth's first return.

### Rules (before → after)

| # | component | H1 | H1.1 | comparability |
|---|---|---|---|---|
| 1 | decide / gate rule | d/se ≥ 1.0 (NW(5)) | d/se ≥ 1.0 **and** t without the largest-\|d\| ISO week ≥ 1.0 (`t_ex_top_week`); `lowo_min`, `lowo_max` and `t_ex_top_week` printed on every decide/gate line and per stratum; journal lessons and briefs quote stratum numbers from the ex-top-week version only | preserved (H1 history unchanged under the new rule, verified by the auditor) |
| 2 | fitting protocol | constants may be fitted on explore and written to params.json | no explore-fitted constant in the forecast path: every constant is fitted point in time inside the version (expanding window, `ctx.fit_cache`, weekly refit at the latest) or cited from pre-2010 literature with `# source:`; lint: a `params.json` value must carry a source of the form `harness:<measure file>` (the judge's reference constants) or `literature:<pre-2010 citation>`, nothing fitted by the agent; the first H1.1 round re-expresses v006's inherited `lc_*` point in time (v010, judged as an ordinary candidate) | preserved (rule on inputs, not on the ruler) |
| 3 | briefs and steering | coordinator wrote per-round "SPECIFICS" | briefs come from the fixed template `rsi/BRIEF_TEMPLATE.md` (champion, parent, journal pointer, hard rules, last 8 journal records) and nothing else; every rule lives in the judge's skills; skill 25-lessons gains "a decide stratum number can be one day; read lowo / t_ex_top_week before believing it"; **soft high-vol moratorium:** no high-vol-conditional change until rule 1 is frozen, and then only with an explore high-vol effect shown in a week-blocked 2-fold split | preserved |
| 4 | references | r-level = HAR × c, r-bar = w HAR + (1−w) IV²_rth (× k on event days) | r-level := **champion** × c (c = explore QLIKE-optimal scale of the champion); r-bar-c := r-bar × c_bar (c_bar on explore); decide and gate require d > 0 vs r-level and vs **r-bar-c** (gate also vs baseline and IV²); the H1 r-level/r-bar lines keep printing for comparison with H1 journal lines; reference constants re-measured per champion and written to `benchmarks_<sid>.json` | changes the bar (the audit calls it H2-level); the human adopted it as H1.1 with the H1 lines kept; no H1 verdict is re-judged |
| 5 | label channel | convention (agents told not to read non-explore labels); readable caches under `~/quant/ext/rsi-measure-h1s1` | (c) JUDGE-RSI-005 merged: decide/gate/test caches sealed under `~/quant/rsi-archive/h1s1` (judge-owned, `privroot`), decide run through `scripts/rsi_decide.sh` as the judge user; (b) `eval.rsi scan-transcript` runs on every agent transcript after the round and flags any read of bars/labels/`rv`/`gap2` on non-explore dates (verdict in the journal); (a) "agent gets no Store shell" deferred to H2 as a tool build; H2 candidate: decide/gate as time blocks after explore | preserved |
| 6 | zones after the contamination | h1s1 explore / decide / gate; test tail one-shot | unchanged; the test tail stays one-shot and is labelled **"exposed (pooled weekday means; computed in agent scratch; model memory)"** in `RAN.json` and in every test-zone output | preserved |
| 7 | targets | h_rth judged; h_gap carried along; gap2 P0 = 09:30 open | **labels:** P0 := the 09:30 bar's close (`close_0930`) for gap2 **and** rv_rth (R12 §3.1: the stale open leaks 20–43 % of pre-2017 rv_rth into the first return); **h_gap becomes a second, separately judged target:** the champion is a pair (h_rth champion, h_gap champion; both v006/v001 at the start), gap-only versions are judged by the same decide/gate rules on gap QLIKE, the identical rule counts the declared target only; v009 is re-judgeable as the first gap candidate | **labels change numbers:** before round 9 the judge re-measures v001, v002, v006 and the references under the new labels and journals one "re-baseline" record per zone; H1 journal lines stay as H1 numbers |
| 8 | realisation layer | after the gate, unscheduled | **trigger:** the champion goes to one pre-registered Rubric D monetisation trial (counts in N) when its cumulative gate gain vs IV² is established and no inner acceptance happened for 4 rounds; v006 qualifies now (gate d_iv2 0.03; rounds 6–8 rejected) → RSI-MONET-001 runs once, before round 9 | n/a (realisation layer) |
| 9 | rerun, A/A, critic | rerun ≤ 100 samples cache off, keep ≥ 60 %; A/A floor from `rsi/noise.json`; critic = blind A/B visibility | rerun = determinism check on 20 decide samples (cache off; byte-equal outputs → PASS; a seeded stochastic version keeps the H1 keep rule, and when d_decide ≤ 0 it is kept in full iff d_rerun ≥ d_decide — the round-1 edge case); A/A floor replaced by a split-half (explore, week-blocked) noise figure printed on every line; the critic checks the declared `expected_change` against the diff and flags any explore-fitted constant; blind A/B retired unless `ctx.llm` is ever allowed | preserved |
| 10 | journal hygiene | one changed share | overall and target-stratum changed shares recorded separately; `constants: inherited N / new M / pit K` on every record; one clock (UTC) in TASKS and the journal | preserved |
| 11 | `instruments()` (R2) | cutoff-independent listing (metadata look-ahead) | harness-built first-visible index per (table, instrument), cached per snapshot; `ctx.data.instruments(table)` lists only ids visible at the cutoff | preserved |
| 12 | open runner questions (round 2) | `kind=hour` on 2020-06-30 (not a Friday); n_ref 17–18 instead of 22 | resolved and documented by JUDGE-RSI-006 (DECISIONS-006) | — |

### Build and freeze

* Judge: JUDGE-RSI-006 on `~/quant/harness-eval-dev` (branch `judge-d-agent/judge-rsi-006` from the master that contains
  JUDGE-RSI-005): rules 1, 2 (lint), 4, 5(b), 6, 7 (labels + gap ruler + pair champion), 9, 10 (journal keys), 11, 12,
  skills text for rule 3. Suite green, then the human's `sudo bash ~/quant/harness-eval-dev/scripts/judge_sync.sh rsi-v4-h1.1`.
* Human runbook (TASKS 2026-11-17 06:10, steps 1–3) before the first H1.1 decide: cache migration to
  `~/quant/rsi-archive/h1s1`, `rsi/runs` group judge 2775, sudoers for `scripts/rsi_decide.sh`.
* Player: PLAYER-RSI-004 after JUDGE-RSI-006: reference versions and v006's label replication follow `close_0930`;
  params.json re-synced to the re-measured constants with `harness:` sources; `rsi/BRIEF_TEMPLATE.md` (rule 3).
* Realisation: RSI-MONET-001 (rule 8), player repo, Rubric D prereg by the coordinator, frozen D gate.
* Then round 9 = v010 (v006's constants point in time, rule 2), champion pair (v006, v001).

### Rounds and acceptances under H1.1

| rounds run | accepted | champion (h_rth, h_gap) |
|---|---|---|
| 0 | 0 | (v006, v001) |

### H1.1 freeze record

In force from the human's `judge_sync rsi-v4-h1.1` on 2026-11-19 03:09 UTC: frozen judge `~/quant/harness-eval` at
`447d86b` (tag `rsi-v4-h1.1`; code = dev `6f2dcf8` + `ec7079f`; frozen suite 651 passed, 44 skipped). The first attempt
(2026-11-18 17:33 UTC) failed in `freeze.sh` on five `tests/test_rsi_seal_005.py` checks that assume a non-judge uid;
they now skip when the suite runs as the judge user. Player side at `5ebc9e8` (PLAYER-RSI-004 merged `4591bb3`).
Champion pair at the start of H1.1: (v006, v001). Rounds run under H1.1 before this freeze: 0 (v010 built and
critic-checked, measured after it).

### H1.2 freeze record

Not a new revision: no ruler, zone, rule, skill or sampling change. In force from the human's `judge_sync rsi-v4-h1.2`
on 2026-11-21 06:13 UTC (started 05:52 UTC): frozen judge `~/quant/harness-eval` at `88815d2` (tag `rsi-v4-h1.2`; freeze
commit over dev `a29b672` = code `b0affa6`: JUDGE-RSI-007 judge-private stage / fit / PitIndex cache through the
runner's broker with the per-command policy of DECISIONS-007 R3, progress lines and FAILED summaries on a budget kill,
2775 run dirs; JUDGE-D-OPTIONS-002 D2 cumulative cost comparison and D12 run-declared mark source; the D1
`safe.directory` fix; frozen suite 680 passed, 44 skipped). Dev repo fast-forwarded to `88815d2`. Player side at
`59ee0d7`. Champion pair unchanged: (v006, v001). Rounds run under H1.1 at this freeze: 2 in flight (v010 round 9,
v011 round 10: both past explore on the dev judge, decide pending). Transcript scans (rule 5(b)) run on this freeze:
round 9 `scan FLAG n=7` (every flag = a shell command naming `~/quant/ext/rsi-measure-h1s1`, the agent-readable
explore cache), round 10 `scan FLAG n=1` (a `bars` read dated 2015-03-04, a non-explore date); both decides are held
for the human's reading, as rule 5(b) prescribes.

---

## H2 — strategy candidate scored on net return after costs (2026-11-21)

**Status:** adopted by the human on 2026-11-21. Spark (coordinator) put two questions to the owner on the refocus item:
(1) "Adopt the proposed rule change so strategies are scored on net return, and start the first strategy trials?" —
the item text said a "yes" covers: strategies may be registered as scored return trials on their own card; rule 8
deleted and the docs/11 §8 pause lifted; the VIX-gated pre-FOMC book may be registered once more with the 2024-25
meetings added; the short VX carry book may be registered with D9 reported rather than pre-killed; and the transitional
rule (no screening tier, every GRID member in N at full weight) until the H2 judge code is frozen; (2) "Approve a
one-time 149 USD purchase of 2020 to 2025 option end-of-day data for the option strategies?". The owner's reply,
verbatim: **"yes to both, start the trials"** (2026-11-21). Part (a) below (rule text) is in force from this record;
part (b) (judge code) is NOT built and is deferred; the transitional rule is in force until (b) is frozen.

### Trigger

The owner's refocus of 2026-11-20 (a profitable volatility strategy is the only goal; every piece of code must serve
it) and the research deliverable `research/2026-11-21-refocus/` (merged 4a8e674): `05-H2-PROPOSAL.md` §1 P1-P10 — the
H1/H1.1 protocol selects forecasts (P1-P2), kills strategies before a score (P3-P4, P7-P8) and has no explore tier
for strategies (P9); 10 rounds, 2 acceptances, 1 realisation trial (RSI-R-000001, net Sharpe −3.07), N = 1.

### Rules — part (a), enacted now (before → after)

| # | component | H1.1 | H2 | comparability |
|---|---|---|---|---|
| 1 | unit of the inner loop | forecast version `rsi/versions/<id>/` on paired QLIKE | **strategy candidate** `src/strategies/<id>/` + config + card (docs/07 §3.2) + pre-registered cost version, scored on net return after costs through the frozen engine: CPCV median net Sharpe at 1×/2×/3× (D2) primary; D9/D10/D12/D13 reported on every run; D3/D4/D6/D7 from the ledger N | H1/H1.1 journal numbers stand; no forecast verdict is re-judged |
| 2 | rule 8 (realisation trigger) | a Rubric D trial only for the forecast champion after an established gate gain vs IV² and 4 rounds without acceptance | **deleted**: a strategy whose edge is not a forecast is registered on its own card; a forecast champion's outputs may be registered as point-in-time features a candidate uses | — |
| 3 | docs/11 §8 pause on PnL-first panels | "F2-000012（基差择时）等 PnL 优先的 panel 暂停" | **lifted** | — |
| 4 | tiers | none for strategies | T0 research card (free) → T1 explore screen (Implementer, explore block, pre-committed K-lines, unscored, screen ledger) → T2 frozen gate (counts in N) | T1 not run under the transitional rule |
| 5 | zones | h1s1 interleaved ISO weeks | time blocks: explore 2010-06..2017-12, decide 2018-01..2021-12, gate = the full public window 2010-06..2025-06 under CPCV on the frozen judge, lockbox 2025-07.. one shot (D8); a RULE on the Implementer's `Store.as_of` (T ≤ 2017-12-31 23:59:59 UTC in T1) until judge-side enforcement exists | the gate is what the frozen Rubric D already does |
| 6 | concurrency | one round at a time, gate queue ≤ 3 | ≤ 3 T1 screens in parallel, 1 T2 gate at a time (INFRA gates share the queue) | — |
| 7 | kill clauses | bind every successor (docs/07 §3.3) | bind; a clause naming data the owner declined is marked `DATA-DECLINED` and does not block a different expression on owned data | — |
| 8 | family budgets (ledger bookkeeping) | F1 30 / F2 25 / F3 30 / F4 15 | {F3 carry/RV 30, F3-options 20, F2 events 10, F5 relative value 15} of the 100 total, screens at half weight | the judge's frozen `families` list is unchanged until (b)(i); see the transitional rule |
| 9 | risk budget | D9 = max DD ≤ 15 % at 10 % vol | **D9 stays frozen**; the owner will declare a deployment risk budget (vol target, DD cap) later as a decision note, applied only after D8/D14; none declared yet | nothing lowered inside the gate |
| 10 | forecast loop | the loop | a feature supplier: no round 11; rounds 9 (v010) and 10 (v011) stay held at decide until the owner rules on their rule-5(b) scan FLAGs (the owner has not read the scans) | — |

What stays (05 §2.2): prereg before any scored PnL (D1); N counts every T2 run (and every T1 screen once (b) exists);
DSR/PBO/HLZ/MinBTL unchanged (D3/D4/D6/D7); one logical change per trial, GRID ≤ 3 pre-registered; D13, B3, A/B/C full
marks before any D number is believed; the lockbox never read; H1's test tail stays "exposed" and unused.

### Part (b) — needs judge code, deferred to a later human freeze

(i) `families` in `rubrics/rubric_d_strategy.yaml` += `F5_relative_value`; (ii) screen-ledger record kind and the
half-weight, correlation-adjusted N in D3/D7; (iii) judge-side zone enforcement for T1 screens. Player side, not a
freeze: a `Store.as_of` cutoff wrapper for T1 (an INFRA-A trial); the rule-5(b) transcript scan already exists. Adopted
in principle under the blanket yes; nothing is built, nothing is frozen.

### Transitional rule (in force until (b) is frozen)

Until the H2 judge code is frozen: no T1 screen is run; a candidate goes from its T0 card (with the panel evidence
already on record) straight to a T2 prereg on the full public window; every GRID member counts in N at full weight; F5
candidates register under `F3_carry_vx` with payload `subfamily: F5_relative_value`; isolation = D1 prereg-before-PnL,
D13, B3 and the rule-5(b) transcript scan of the Implementer session (verdict in the card); kill clauses are read under
rulings 11 and 4 below.

### The 15 rulings of 05-H2-PROPOSAL.md §3

The owner was asked explicitly about rulings **1, 2, 4 (as the transitional reading for T4), 11** and **10**; the other
rulings are **adopted under the blanket yes** per the Researcher's recommendation, with the notes below.

| # | ruling | recorded as |
|---|---|---|
| 1 | adopt H2 | **yes** (explicit) |
| 2 | delete rule 8 | **yes** (explicit) |
| 3 | rounds 9/10 | adopted under the blanket yes as A (finish after the scans), with the note: **no round 11; rounds 9 and 10 stay held at decide until the owner rules on the two scan FLAGs** (not yet read) |
| 4 | Implementer explore screens | **yes** (explicit, as the transitional reading for T4: F3-000002's reopen clause is read with D9 reported rather than as a kill; no T1 screen runs until (b)) |
| 5 | zones | A time blocks, adopted under the blanket yes |
| 6 | screens in N at half weight | adopted in principle under the blanket yes; waits for (b)(ii) — full weight meanwhile |
| 7 | risk budget | adopted under the blanket yes as B in principle: **D9 stays frozen; the owner will declare a deployment risk budget later; none declared yet** |
| 8 | fund the INFRA-B held-roll fix | adopted under the blanket yes; already open as INFRA-B-000012 (prereg 227) |
| 9 | fund quote fills, VIXO, SPXW settle | adopted in principle under the blanket yes, in that order; none opened (SPXW PM settlement already in the engine; the gap is data + quote fills) |
| 10 | 149 USD DiscountOptionData 2020-25 | **approved** (explicit); **the purchase is made by the owner personally; nothing bought yet; the second purchase (cbbo minute windows) is NOT approved** |
| 11 | re-register the VIX-gated pre-FOMC card once with the 2024-25 meetings | **yes** (explicit) → F2-000012 (T3) |
| 12 | put-write: option leg only in N | adopted under the blanket yes |
| 13 | open family F5 relative value | adopted in principle under the blanket yes; waits for (b)(i); transitional F3 registration with `subfamily` |
| 14 | budgets {F3 30, F3-options 20, F2 10, F5 15} | adopted under the blanket yes as ledger bookkeeping |
| 15 | concurrency 3 screens / 1 gate | adopted under the blanket yes |

### First trials under H2

T3 = F2-000012 (VIX-gated pre-FOMC long ES, branch f2-prefomc-vix-gate) and T4 = F3-000015 (short VX carry, ES-hedged,
premium-state exit, hard cap, branch f3-vx-carry-capped), briefs in the coordinator worker catshark's report of
2026-11-21 (task_1be3d37da62e); T1 (VX vs option-implied forward variance) after INFRA-B-000012, the A12 feature and the
149 USD data. Rounds run under H2: n/a (no forecast rounds). Trials under H2: 0 (N = 1 from H1.1).

---

## H2.1 — D3 deflation on the zero-skill variance; multi-line books; T1 stopped on its K0 line (2026-11-22)

**Status:** adopted by the owner on 2026-11-21 PST. Spark put three questions to the owner on the coordinator's notes
`research/2026-11-21-refocus/07-GATE-ARITHMETIC.md` and `08-T1-READINESS.md` (each with the coordinator's recommended
option): (1) "Fix the multiple-testing check so one failed trial no longer blocks every strategy, for all future trials?"
— recommended "Yes, use the published method's zero-skill variance" (07 §7 ruling 1, option D); (2) "Allow a combined
book of several strategies to be scored as one candidate, with the pre-FOMC line as a component?" — recommended "Yes,
allow the book" (07 §7 ruling 2; ruling 5's clause follows); (3) "The top-ranked relative value trial failed its own
entry test. Stop it and design a successor, or run it anyway?" — recommended "Stop it; design a successor for the book"
(07 §7 ruling 7, option A). The item told the owner that (1) needs a judge code change and one more freeze run by the
owner. The owner's reply, verbatim: **"你建议的3项都可以同意做吧"** (all three recommendations agreed, go ahead).

**In force vs adopted.** Rules 2 and 3 below are in force from this record (no judge code). **Rule 1 is ADOPTED but NOT
IN FORCE until the owner freezes the judge code** (`judge_sync.sh`, tag `rsi-v4-h2.1`). Until that freeze: **no new
strategy prereg is made** (so no trial is registered under a rule about to change), and **F2-000012's frozen D gate runs
on the current tag rsi-v4-h1.2 under the current D3 rule** and stays scored under it (07 §3: a rule changed after a result
is not applied to that result; the card may state the number under the new rule).

### Trigger

The first H2 trial, F2-000012 (dev judge D 8/13), showed that D3 as frozen pools every daily series the judge holds into
V[SR] (3.10 with RSI-R-000001's net Sharpe −3.07), giving SR₀ 2.10 at N_eff 4.5: a standalone line needs net SR 2.5+ on
15 years to pass D3, 2.7–3.8 as N grows, against shortlist priors of 0.4–0.9 (07 §2). The pooled V[SR] is a judge
implementation choice, not the Bailey–López de Prado within-search variance (07 §3). INFRA-A-000020's K0 facts showed T1's
pre-committed persistence line failed (08 §1).

### Rules (before → after)

| # | component | H2 | H2.1 | comparability |
|---|---|---|---|---|
| 1 | D3 V[SR] (`eval/checks/d_strategy.n_info` → `dsr`) | sample variance of the annualised Sharpe across every series the judge holds (candidate, grid, archived trials of every non-INFRA family); prior 0.5 below 2 series | **V[SR] = 1/years of the candidate's own sample** (the zero-skill sampling variance of an annualised Sharpe estimate over T = years × 252 daily observations; the null the paper's SR₀ is defined under), candidate-independent; N_eff, ρ̄, the archive and M unchanged and still reported; SR₀ = √(1/years) · E[max of ⌈N_eff⌉]; D6's haircut and D7 consume N_eff only and are untouched | every D3 verdict before the freeze stands as scored; F2-000012 (frozen gate on rsi-v4-h1.2) is scored under H2's rule; its card may quote the H2.1 number |
| 2 | candidate object | one strategy package = one line | a **book** — one package trading k pre-registered lines with pre-committed risk weights and rebalancing — is a candidate like any other: its own card, GRID, prereg, n_configs, N; D12 attribution per line reported; its lines' own registrations stay in N; a line whose own gate FAILED may be a pre-registered component **verbatim** (constants as registered; no re-tuning), the book's card quoting the line's frozen record, with the book-minus-line as a GRID alternative so D4/D12 measure whether the line earns its place; the book registers under one frozen family where its lines allow (F2_event or F3_carry_vx), else under F3_carry_vx with `subfamily` until the F5 line is frozen | — |
| 3 | pre-committed screen lines under the transitional rule | "no T1 screen is run" | a pre-committed STOP line that has in fact been measured (as INFRA-A-000020 measured T1's K0) binds: **T1 is NOT registered**, stopped on "AR(1) of weekly dev ≥ 0.5" (0.299 on 2013-05..2017-12 for the traded contract; coverage 0.983 passes); a successor is a new T0 card whose lines are written before any further number; the T1-tier *computation* stays suspended until (b) | — |
| 4 | `families` in `rubrics/rubric_d_strategy.yaml` | F1_har_rv_baseline, F2_event, F3_carry_vx, F4_ml | + `F5_relative_value` (part (b)(i) of H2, adopted in principle 2026-11-21; one rubric line, no code; in the same freeze as rule 1) | until the freeze F5 candidates register under F3_carry_vx with `subfamily` (transitional rule) |

Coordinator conventions recorded with this revision (not owner rulings; Spark did not put them to the owner as separate
questions): (i) grid design (07 §7 ruling 3): every H2 card states the expected Sharpe lead of each GRID alternative before
any number; a 2–3 member grid is the default; when no honest alternative exists the card registers one member and reports
D4's FAIL-by-rule; a grid of expected ties is not registered. (ii) D4's conditional band (0.05, 0.10] keeps its lockbox-PASS
requirement (07 §7 ruling 4): no change. (iii) The 149 USD DiscountOptionData purchase (07 §7 ruling 6) was approved by the
owner on 2026-11-21 and deferred by Spark the same day because owned data covers the current trials; still not bought.

### Build and freeze

* Judge: **JUDGE-D-DSR-001** on `~/quant/harness-eval-dev` (brief: `docs/decisions/2026-11-22-h2.1-judge-d-dsr-001-brief.md`
  on the player master): rule 1 (code + tests + rubric text) and rule 4 (one yaml line), rubric D version 2.2 → 2.3,
  interface doc rows, ADR; nothing else (no half-weight N, no screen ledger, no zone enforcement). Tests first; the full
  judge suite; no merge by the worker; the coordinator merges; the owner freezes with
  `sudo bash ~/quant/harness-eval-dev/scripts/judge_sync.sh rsi-v4-h2.1` (≈ 25 min).
* Order on the box (one heavy job): INFRA-B-000012 merged-master suite → adopt; INFRA-A-000020 frozen A gate → adopt,
  merge; **F2-000012 frozen D gate on rsi-v4-h1.2** → gate record, close-out; only then is the owner asked to freeze.
* After the freeze: frozen suite count in the freeze record; `eval.sh --component D` on the INFRA-D toy worktree reproduces
  D3 with the new SR₀ line (`var_sr` = 1/years printed in the metrics); B8 anchors unchanged (`tests/test_stats_anchors.py`);
  the player `tests/test_infra_d_toy_contract.py` and any test reading D3 metrics still green; then the first H2.1 prereg.
* Research (Spark, in parallel): T0 cards for the book and the T1 successor with pre-committed lines; the coordinator
  reviews them against the record before any registration.

Trials under H2 at this record: 1 registered (F2-000012, frozen D pending), N_raw 5. Rounds: none.

### H2.1 freeze record

In force from the owner's `judge_sync rsi-v4-h2.1` on 2026-11-22 (log `/tmp/judge_sync.log`, finished 15:43 UTC):
frozen judge `~/quant/harness-eval` at `06ebc7d` (tag `rsi-v4-h2.1`; freeze commit over dev `8fd13e4` = code `b0e6bc5`:
JUDGE-D-DSR-001 — D3 V[SR] = 1/years of the candidate's own sample (`var_sr_rule zero_skill_1_over_years`;
`var_sr_sample` reported, never used; `var_sr_prior` gone; D6/D7 and `eval/stats` untouched), rubric D v2.2 → v2.3 with
`families` += F5_relative_value, F6_book; frozen suite 690 passed, 44 skipped; MANIFEST.sha256 89 files). Dev repo
fast-forwarded to `06ebc7d` (tag present). Player side at `a0f7d87`. Re-verification through the wrapper on the toy
candidate (the main workspace, no root CANDIDATE.yaml; `--component D --only D3`, 16:37–16:46 UTC, 571.5 s):
`integrity: ok (89 files match MANIFEST.sha256)`, evaluator VERIFIED, rubric v2.3, D3 line
`V[SR] 1/years = 1.0161 (zero-skill)` on the toy's T 248 (years 0.984), SR₀ 1.311 at N_eff 5.5 of N_raw 6 (the ledger's
5 plus the toy's own unregistered grid), `var_sr_sample` 2.62 reported and unused; record
`docs/audits/gates/2026-11-22_H2.1-D3-reverify_toy_D3_frozen-06ebc7d.{json,log}`. Player `tests/test_infra_d_toy_contract.py`
green (with `tests/test_engine_lookahead.py`: 30 passed). Rules in force from this freeze: rule 1 (D3) and rule 4
(families); rules 2 (books) and 3 (T1 stopped) were in force from adoption. The adoption record's "no new strategy
prereg until the freeze" hold is lifted. Trials under H2 at this freeze: F2-000012 scored under the H2 rule and killed
standalone (gate seq 241; carried as L1 of BOOK-000001; its card may quote the H2.1 number); N_raw 5; no H2.1 prereg
yet — the first is BOOK-000001 (family F6_book), after INFRA-B-000014 (`ctx.instruments`, the L2 module's strike
listing) and the owner's ruling (a) or the default sequence of `docs/decisions/2026-11-22-book-package-brief.md`.

### Owner rulings of 2026-11-22 (PST) on BOOK-000001: ruling (a) GRANTED; W2/W3 confirmed for the scored trial

Spark put two questions to the owner (2026-11-22 ≈ 21:00 PST), each with the coordinator's recommendation: (1) "May line
2 take its entry test before the book is registered, stopping if it fails?" — recommended yes; (2) "Keep the equal-risk
sizing for the scored trial, or cap the pre-FOMC line's event-day exposure first?" — recommended keep it as designed.
The owner's reply, verbatim: **"yes to all your recommendations, continue"** (2026-11-22, PST).

**Ruling (a) — the transitional rule gains the component-screen clause, exactly as recommended
(`docs/decisions/2026-11-22-book-design-review.md` §3 (a)):** a pre-committed component screen of a book line (the line's
card §K, written before any number) MAY run on the explore block before the book registers, under these conditions and
no others: (i) `Store.as_of` with T ≤ 2017-12-31 23:59:59 UTC in every call of the screen session, as a RULE in the
worker's brief (no judge-side enforcement exists); (ii) the rule-5(b) transcript scan of the screen session, verdict
recorded; (iii) every screened line counts at full weight in the book's prereg `n_configs` (so in N), pass or fail;
(iv) STOP is binding: a failed line gets a failure-library entry with `do_not_retry_unless` and leaves the book; a book
whose remaining lines cannot register is shelved; (v) a ledger note per screen (opened and closed), appended by the
coordinator. Nothing else of the transitional rule changes: no T1 screen of a standalone candidate is run (H2.1 rule 3
stands), GRID members still count at full weight, the gate is still the full public window. First application:
COMP-L2 (BOOK-000001 line L2; `docs/decisions/2026-11-23-comp-l2-brief.md`).

**Ruling (2) — W2/W3 confirmed for the scored trial; the event-day exposure disclosed to the owner beforehand.** The
book's equal-risk rule (W1), its point-in-time inverse-volatility annual reset (W2) and the sparse line's calendar-time
budget (W3) stand as written in `research/2026-11-22-book/cards/hypothesis_BOOK-000001.md` for the registered object;
the owner was told, before ruling, the arithmetic of `docs/decisions/2026-11-23-book-package-review.md` §4: at the
2016 resets of the order-only smoke L1 traded 36 ES (39 set for 2017) on a 1 M book — 36 × 50 USD × 2,012–2,098 =
3.6–3.8 M USD of notional, about 3.6–3.8× equity, for the one-day pre-FOMC window of each gated meeting; a 1 % adverse
move costs about 3.7 % of equity, a 5 % gap 18–20 %, per event; the 10× cap (40 lots) sits at 90–98 %. A cap on the
event-day exposure may still be applied later, when the owner sets the deployment risk budget (H2 ruling 7B); it is not
part of the scored object, and changing W2/W3 after seeing lots would be a new card.

Not covered by this reply and not recorded as ruled: the 149 USD DiscountOptionData purchase (to be put to the owner if
the screen passes), the deployment risk budget, anything else.

### Owner declaration of 2026-11-23 (PST): deployment risk budget = 15 % annual volatility (H2 ruling 7B)

Spark asked the owner, before any frozen score of F6-000001 existed, "What volatility would you run a validated book at?"
with the options 10 % (design prior at the central Sharpe 0.85: about 8.5 % a year, drawdown about 20 %), **15 % (about
13 % a year, drawdown about 30 %; recommended)**, 20 % (about 17 % a year, drawdown about 40 %), or "decide after the
score"; the item said the declaration fixes the line the drawdown result is read against. The owner's reply, verbatim:
**"yes to your recommendation, continue"** (2026-11-23, PST). Recorded 2026-11-23 18:14 UTC, **after the registration of F6-000001
(prereg seq 254, 2026-11-23 17:46 UTC) and before any dev or frozen Rubric D result of it was known to the owner, to
Spark or to the coordinator** (the Implementer's dev judge D was running; the frozen gate had not been launched).

**What it changes:** nothing inside the gate. D9 (max drawdown ≤ 15 % at the judge's 10 % volatility rescale; the
in-market ES97.5 line; the short-vol skew rule) and every other frozen threshold stand; the gate verdict is the judge's.
The declaration fixes **in advance** the scale at which the owner will read the book's drawdown and return for
deployment, so that scale cannot be chosen after the numbers are seen. **Arithmetic rule applied to the gate's
numbers:** the judge reports the book's net series rescaled to 10 % annual volatility; the deployment reading is that
rescaled drawdown and that rescaled annual return **multiplied by 1.5** (15 / 10; both scale linearly with the
volatility multiplier), and nothing else — no re-estimation, no other scale. The raw-scale figures (1,000,000 equity,
the card's lots) are reported beside them for information only. The design figures above are priors at the central
Sharpe, not results.

**What stays open:** the event-day exposure cap for deployment (the L1 pre-FOMC notional of ≈ 3.6–3.9× equity at the
2016–17 reset lots, disclosed before ruling (2)) is not declared; the owner may set it after the gate without touching
the scored object. D14 (paper trading) remains the human gate.
