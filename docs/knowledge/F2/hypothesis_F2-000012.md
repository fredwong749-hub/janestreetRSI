# Hypothesis card F2-000012 — VIX-gated pre-FOMC long ES (refocus trial T3; SCORED, counts in N)

Family **F2_event**, trial id **F2-000012**, task F2-TRIAL-012 (run `run_e17ea14a45fa`), branch `f2-prefomc-vix-gate`
from master fedea54. **The first scored strategy line under H2** (`rsi/HARNESS_REVISIONS.md` §H2, adopted by the owner
2026-11-21, "yes to both, start the trials"; ruling 11: "re-register the VIX-gated pre-FOMC card once with the 2024-25
meetings — yes"). Spec: `research/2026-11-21-refocus/trials/T3-prefomc-vix-gated-es.md`. Strategy
`src.strategies.f2_prefomc_vix_gate`, run config `configs/backtest_f2_prefomc_vix_gate.yaml`, candidate handle
`CANDIDATE.yaml`, costs **costs-1.4.0**, thresholds **Rubric D v2.2** (frozen judge rsi-v4-h1.2), budget **2**
(CANDIDATE + G1), `n_configs` 2. Prereg payload: `docs/knowledge/F2/F2-000012.PREREG.json`.

**Coordinator amendment before registration (Spark, 2026-11-21, after checking commit c206973).** The owner approved
exactly "the VIX(t−2)-gated pre-FOMC ES book registered once, with the 2024-01..2025-06 meetings added": the object on
record plus more meetings. The T3 spec had drifted from the record (entry at 15:59 on d−2, a "previous 8 meetings"
median, and the d−2 entry made the d−2 VIX close invisible). The CANDIDATE is therefore **the record's object
reproduced in engine terms** — F2-000003 GRID member G2 = F2-000011 control C1 (`killed/F2-000003.md`;
`scripts/f2_000003_falsify.py` `event_table`, `vix_gate`, `stand_in`; `hypothesis_F2-000011.md` C1 reuses the same
`vix_gate`) — and **the only difference from the record is the sample**: 2010-06-01..2025-06-30 with the 12 scheduled
meetings of 2024-01..2025-06 added. The earlier ruling R1 (a staler d−3 close) is dropped: it is not needed, because the
record's entry on d−1 sees the d−2 VIX close (available 16:30 ET of d−2). The first prereg (c206973) was never
registered and is superseded by this card and payload.

This card, the package, the config, the tests and the prereg payload are committed **before any PnL number of this
candidate exists** (REDTEAM P3). The only engine runs before the commit were smokes that printed orders and fills
(no PnL): 2021-03-01..2021-05-31 at CANDIDATE (gate closed on both meetings, 0 orders) and 2022-06-01..2022-07-31 at
G1 (2 meetings, 4 orders, fills at the 14:01 ET bar open of d−1 and the 13:59 ET bar open of d, as the record), plus
the gate values (V, 252-session median) of those four meetings printed off-engine (R10).

## Question

Does the record's VIX(t−2)-gated pre-FOMC long-ES book earn a net return that passes Rubric D on
2010-06-01..2025-06-30 at costs-1.4.0, now that the 2024-25 meetings are added and it is scored on the engine? **A FAIL
on D6 or D10 is a valid, wanted result.** Everything numeric that follows the prereg is UNVALIDATED until A/B/C are at
full marks in the same evaluator run (CLAUDE.md rule 6).

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000012. Long 4 ES.c.0 inside F2-000003's G0 window (from the open of bar m+1 on the NYSE day
before a scheduled FOMC decision to the open of bar m−1 on the decision day, m = the release minute) only on meetings
whose VIX close two sessions before the decision day is at or above its trailing-252-session median (F2-000003 G2 /
F2-000011 C1); flat otherwise.

**mechanism** (spec and record): Lucca-Moench 2015 pre-FOMC drift (49 bp/meeting 1994-2011) concentrated in
high-uncertainty meetings (Hu, Pan, Wang & Zhu 2022 JFE). On the store the ungated drift is absent on 2010-25
(F2-000003 G0: −2.2 bp on 2010-15, 22.3 bp t 2.80 on 2016-25) but the VIX(t−2)-gated version is real: 30.1 bp/meeting
t 2.87 on 59 gated meetings 2010-25 (F2-000003 G2), 37.9 bp t 3.18 on the 88 eligible meetings 2010-23 (F2-000011
control C1), net SR 0.76 / ≈ 0.78, DD 9.6 %, gated-meeting beta bound passes (δ t 2.37-3.35 in F2-000003, 2.7-3.5 in
F2-000011). It was killed by its own pre-committed rule on D6 (t ≥ 3 / SR 0.773) and D10, not on mechanism or cost.
**Counterparty** (as in F2-000003 R2 (c) and F2-000011): unidentified; a premium hypothesis (compensation for
uncertainty about the announcement, resolved before the release), not a flow story. No sell-side argument is claimed.

**exact_change (ONE candidate = the record's object; the spec's rules as amended by the coordinator):**
* Meetings: `macro_events` MACRO.FOMC with `scheduled = true` (every scheduled row has `time_known = true`; the
  strategy filters both). Decision day d = the New York date of `event_ts`, release minute m = 14:00 / 14:15 /
  12:30 ET by era (the record's `fomc_m`).
* Gate (F2-000003 `vix_gate`, verbatim): "VIX close two sessions before the decision day >= its trailing-252-session
  median (visible 16:30 ET on t-2, i.e. before the pre-day's entry). Rank gate, no free threshold." Engine form: V =
  the `index_daily` VIX close of NYSE session t2 = d−2 (keyed on the UTC date of `event_time`, as the record's panel);
  reference = pandas `rolling(252, min_periods=252).median()` of the VIX-close-per-NYSE-session series at t2
  (inclusive); V ≥ reference opens the gate; a NaN V or a NaN reference (a missing close inside the 252 sessions)
  leaves the meeting flat — exactly the record's NaN handling.
* Position (F2-000003 G0 window, verbatim): "long 1 ES.c.0 (4 lots at STRATEGY() default) inside the 24-hour window
  ending one minute before each scheduled FOMC decision (entry at the open of bar m+1 on the NYSE day before, exit at
  the open of bar m−1 on the decision day)". Engine form: BUY 4 ES.c.0 signalled on the bar labelled m−1 of d−1
  (visible m + 61 s) → fill at the open of bar m+1 (14:01 ET in the 14:00 era; 14:16 / 12:31 in the 14:15 / 12:30
  eras); SELL signalled on bar m−3 of d → fill at the open of bar m−1 (13:59 / 14:14 / 12:29 ET). Market orders,
  1-bar latency, RTH bars, equity (initial_cash) 1,000,000. Two in-market days per gated meeting (the d−1
  settlement splits the window), as in the record's stand-in.
* Never held through a quarterly ES expiry (asserted in the strategy, rule 5 below).
* GRID G1 (spec): gate = VIX(t−2) > 20 (the level switch) with the same window; nothing else varies.

Engine form: `src/strategies/f2_prefomc_vix_gate/strategy.py` (≈ 300 lines incl. docstrings, new package, no edit
outside it except the config, `CANDIDATE.yaml`, this card, the prereg payload and `tests/test_f2_prefomc_vix_gate.py`).
`CANDIDATE = {"gate": "median", "window": 252}`, `GRID = [CANDIDATE, {"gate": "level", "level": 20.0}]`.
Rubric D contract: exposure `directional`, tail_hedge null, intended_size_mult 1.0, attribution `delta_one`,
fits_in_sample false; config start 2010-06-01, end 2025-06-30, instruments ES.c.0 (bars_1m), `index_daily` VIX and
`macro_events` MACRO.FOMC read through `ctx.as_of` only; risk caps 4 / 4; snapshot_id
`0cd7bc2ce8551492551d64275733b4917ee3560b13ac86c1a4ddfdbe905ff4eb` (master's newest manifest).

**Remaining differences from the record, stated plainly:** (i) the sample adds 2024-01..2025-06 (12 meetings; the
record's ES sample ended 2025-06-30 for G2 but the F2-000011 control ended 2023-12); (ii) the record was an off-engine
stand-in priced at bar opens with a flat $11.08 per contract-side; here the frozen engine fills at the bar open plus
half spread + sqrt impact clipped to the bar's range, charges costs-1.4.0 fees, and settles daily — the same
convention, now scored; (iii) the record's "n_late" convention (exit signal bar missing → fill at the release bar) is
the engine's natural behaviour (the SELL fires on the next bar); the record had n_late = 0; (iv) the F2-000011 control
was restricted to its 88 "eligible" meetings (those with a measured options gap); here every scheduled meeting is in
the sample, as in F2-000003 G2 (120 meetings, 59 gated on the record). No rule, constant or threshold differs.

**sample:** every scheduled, time-known FOMC decision with a decision date in 2010-06-01..2025-06-30: **120**
decisions (2010-06-23 .. 2025-06-18; 8 a year, 7 in 2020, 5 in 2010 from June, 4 in 2025 to the cutoff; release
minute 14:00 × 98, 14:15 × 14, 12:30 × 8), counted through `Store.as_of` at the cutoff (R7) — the record's "120 ES
meetings". The 4 unscheduled statements (2010-05-09 before the window; 2019-10-11, 2020-03-03, 2020-03-15) are
excluded by the `scheduled` flag. No decision falls on a non-NYSE day and no entry session is an NYSE early close.

**expected_rubric_move (arithmetic before any number; sources F2-000003 / F2-000011 / the spec):**
* *Costs.* ES, costs-1.4.0, both fills in the `rth_mid` bucket: half spread 0.5 tick = $6.25 + fees $2.33 + sqrt
  impact ≈ $2.5 (the record's $11.08 per contract-side) → ≈ $22 per contract round trip, ≈ $90 per gated meeting for 4
  lots, ≈ $350-450 a year at ≈ 4 gated meetings. Against 30-38 bp × $1 M ≈ $3,000-3,800 gross per gated meeting this
  is ≈ 2-3 %: not binding; 2× / 3× pass if 1× passes D2 (the record: net 0.76 / 0.73 / 0.70 at 1× / 2× / 3×).
* *D2* (CPCV median net SR ≥ 0.5; `fits_in_sample: false` → the 5 paths are the base series, degenerate): the record
  is net SR 0.76 (G2 on 2010-25) / ≈ 0.78 (C1 2010-23). PASS expected.
* *D6* (HLZ t ≥ 3): t = SR_ann × √15.08 ≥ 3 needs **net SR ≥ 0.773**; the record is 0.76-0.78 — **a coin flip**; the
  12 new meetings move it either way. The Bonferroni haircut uses N_eff: ledger N_raw = 3 (RSI-R-000001) + 2 (this
  grid) = 5.
* *D3* (DSR ≥ 0.95): at risk. With the prior V[SR] = 0.5 (fewer than 2 archived series) F2-000003 reported DSR 0.52
  for G0 at N = 3 (0.997 with the sample V[SR] over its three GRID series); the judge now holds RSI-R-000001's series,
  so V[SR] may be the sample variance across the archived series plus this grid. Reported either way.
* *D4* (PBO on a 2-member grid): the level gate and the median gate select overlapping meetings; if their daily
  series correlate > 0.98 the judge counts G1 as a near-duplicate and D4 FAILs "fewer than 2 distinct entries"
  (contract §3). On the smoke meetings they differ (2021-03-17: level only), so a correlation below 0.98 is expected,
  not certain.
* *D5*: degenerate paths = the base series; PASS iff net SR > 0.
* *D7*: 15.08 y of ES supports N_max ≈ 22 at SR 0.5 (spec); MinTRL at SR* = 0 passes at any SR near the record.
* *D8*: not run (human lockbox).
* *D9*: DD 9.6 % at the 10 % rescale on the record (G2; worst rescaled day 2024-04-30 −7.4 %); in-market ES97.5
  passes with active-day skew +1.6 / +1.7. PASS expected. 2025-04 (the F2-000007 killer) has no scheduled decision
  inside a window (2025-03-19, 2025-05-07): the book is flat there by construction.
* *D10* (v2.2): top-5 share 54 % (G2) / 58 % (C1) vs the Gaussian-null line ≈ 61 % on the record — a narrow PASS;
  **positive years ≥ 60 % is the risk line**: G2 had 11 / 16 positive years with the 0-active years 2012 and 2017
  counted as not positive; 2010 (5 meetings) and 2025 (4) are counted if they have ≥ 60 trading days (both do).
* *D11*: 4 lots vs ES ADV ≈ 1-2 M contracts; the 0.25×-4× curve is flat in cost terms; PASS expected.
* *D12*: delta-one reconciliation; PASS expected. *D13*: SR < 3 and daily mean ≪ 0.4 %: not triggered.
* Weak points (spec): 2016-25 concentration (the drift is a post-2016 phenomenon on ES); a sparse book (≈ 4 windows a
  year) whose Sharpe standard error over 15 years is ≈ 0.26 — the true SR could be 0.3 or 1.3.

**falsification:** the frozen judge. D6 and D10 are the binding lines; FAIL on either is the expected, wanted
answer. No explore screen (K1-K3 of the spec) is run: transitional rule, below.

**cost_version:** costs-1.4.0 (`configs/costs.yaml`; ES block unchanged since 1.0.0).

**budget:** 2 (CANDIDATE + G1); both count in N at full weight (transitional rule); 0 spent before this prereg.

**prior_art:** the CANDIDATE **is** `killed/F2-000003.md` GRID member G2 (VIX(t−2) ≥ trailing-252-session median on
F2-000003's G0 window: n 59 of 120, 30.1 bp t 2.87; stand-in net SR 0.76 / 0.73 / 0.70 at 1× / 2× / 3×; DD 9.6 %;
top-5 54 %; 11 / 16 positive years; killed only on SR_net1 < 0.773 and the then-fixed top-5 line) = `hypothesis_F2-
000011.md` control C1 (the same `vix_gate` on the 88 eligible meetings 2010-23: 37.9 bp t 3.18; net ≈ 0.78; top-5
58 % vs 61 % under v2.2), on an extended sample. Nearest dead: itself; the human's ruling 11 is the single allowed
re-registration. F2-000011 (the options-gap gate) lost to this control and is not retried.

## Kill-clause clearance (spec, verbatim)

F2-000003: killed by its pre-committed rule; re-registering a near-duplicate of a killed GRID member is the open
human ruling (F2 README after debate 11; ../05 ruling 11). F2-000011 (a)-(b) concern the options gate, not this one.
The beta bound (F1-000001 / F2-000002) applies on gated meetings and passed in F2-000011.

Read under H2 ruling 11 (explicit "yes": the VIX-gated pre-FOMC card may be registered once more with the 2024-25
meetings added) and the transitional rule ("kill clauses are read under rulings 11 and 4"). F2-000003's
`do_not_retry_unless` (a) the uncertainty state is the CANDIDATE with pre-registered constants and the beta bound on
gated meetings only (met: the VIX state is the only book; its two declared constants, 252 sessions and the rank
median, are the record's; the gated beta bound passed in F2-000003 on ES 2014-25 and in F2-000011), (b) the judge
side has ruled on D10's top-5 line for sparse books (met: v2.2 `gaussian_null` in force since 2026-11-15), (c) a
drawdown argument at the whole-series 10 % rescale (met: F2-000011 clause (c): positive active-day skew keeps gated
books at DD10 8-13 %; F2-000003 G2 9.6 %).

## Rulings made while turning the record into engine code (recorded before any number)

* **R1 — dropped.** The first draft entered at 15:59 on d−2 and had to read a d−3 VIX close to stay point in time.
  The coordinator ruled the candidate must be the record's object; with the record's d−1 entry the d−2 close
  (available 16:30 ET of d−2) is visible at the entry decision, so no staleness ruling is needed.
* **R2 — entry mechanics.** Engine latency: a signal on bar k (visible at k + 61 s) fills no earlier than the open of
  bar k + 2 (docs/infra/engine.md "Eligibility / latency"), which is exactly the record's "entry signal on bar m−1,
  visible m+0:01, fill at the open of bar m+1". Verified on the engine (synthetic store test; the 2022-06 smoke:
  order_ts 14:00:01, fill ts 14:01:00 ET on d−1), `rth_mid` cost bucket.
* **R3 — exit.** The SELL is signalled on bar m−3 of d and fills at the open of bar m−1 (the record's "exit signal on
  bar m−3, visible m−2+0:01"). Verified: order_ts 13:58:01, fill 13:59:00 ET on d. In the 14:15 era the exit is the
  14:14 bar, in the 12:30 era the 12:29 bar (the record's era-correct minute; no 14:00 cap).
* **R4 — gate arithmetic** = `vix_gate` of f2_000003_falsify.py reproduced with the same pandas call on the same
  per-NYSE-session series (`src.etl.sessions.trading_days("SPX")`, the record's panel index), `>=`, NaN → flat.
  `tests/test_f2_prefomc_vix_gate.py::test_gate_value_is_the_d2_close_and_the_252_session_median` checks the window
  (252 sessions ending at t2 inclusive), the equality case, a hole inside the window and a short history.
* **R5 — expiry assertion.** `src.etl.sessions.es_expiries(d−1, d)` non-empty ⇒ logged (`logging` warning) and the
  meeting is skipped (the only sessions before the expiry Friday inside [d−1, d] would be d−1 itself) — "go flat at
  the prior session's 15:59 bar" degenerates to no trade when the window is one day; the exit-at-15:59 branch exists
  for completeness. `test_real_calendar_never_fires_the_expiry_assertion` checks every quarterly expiry 2010-2025 (it
  fires only for a decision on the expiry Friday or the session after; no FOMC is). INFRA-B-000012 is not required: the
  record's coverage check found no decision day that is a roll-in day; `n_roll_held` is reported from the run.
* **R6 — gaps.** A missing entry signal bar (m−1 on d−1) → no entry, logged; a missing exit signal bar → SELL on the
  first later bar of d (fill at the release bar: the record's n_late convention), logged; a position still open after
  d → SELL on the next bar seen, logged. Expected count of each: 0 (the record: n_late = 0).
* **R7 — sample** = every `scheduled = true`, `time_known = true` MACRO.FOMC row whose decision date is in
  2010-06-01..2025-06-30 (120). The 60-day schedule lead (store.md INFRA-A-000005) makes every row visible before its
  entry session.
* **R8 — size.** 4 contracts fixed at size_mult 1 (the record's "4 lots at STRATEGY() default"); `max(1, round(4 ×
  size_mult))` for D11; risk caps 4 / 4 in the config (the judge scales them with size_mult).
* **R9 — sessions.** NYSE sessions from `src.etl.sessions` (rule-generated XNYS calendar, no data read; the record's
  panel used the same `trading_days("SPX")`). The strategy holds the 2007-01..2026-06 session list.
* **R10 — pre-prereg smoke.** Two short engine runs printed orders and fills only (above); the gate values (V and
  the 252-session median) of the four smoke meetings were printed off-engine. No PnL, no daily series, no Sharpe was
  computed or seen, for this candidate or for the superseded first draft.
* **R11 — commit structure.** The package, config, candidate handle, tests and this card are one commit; the prereg
  payload (which pins that commit as `code_sha`) is the next commit; both precede every PnL number (the brief's "one
  commit before numbers" is read as "before numbers", the RSI-R-000001 precedent). The superseded first draft
  (db3db26 + c206973) stays in the branch history, unregistered.

## Transitional-rule note (H2, in force until the judge code (b) is frozen)

No T1 explore screen is run (the spec's K1-K3 lines are not computed); the candidate goes from this T0 card straight
to the T2 prereg on the full public window; **both GRID members count in N at full weight** (N_raw 3 → 5); isolation =
D1 prereg-before-PnL, D13, B3 and the rule-5(b) transcript scan of this Implementer session (verdict to be recorded
here by the coordinator). The explore / decide time blocks of H2 are not used.

## What is reported after the run (unscored economics, honest)

Gross and net SR; per-meeting table (decision, V, 252-session median, gated / flat under both gates, window return,
cost); cost anatomy (half spread / impact / fees); the same run at 0× (`frictionless`) and 2× costs as diagnostics;
the 2010-23 vs 2024-25 split; D10 top-5 and positive-years lines; the gated-meeting count against the record's 59 of
120; `n_roll_held`, R6 counts; dev judge D lines with status, elapsed and peak RSS.

## Result (added after the frozen gate; everything above is unchanged from the prereg commit dd9f444 / seq 230)

**Answer: no — the standalone line is rejected at the frozen gate (8/13 PASS).** The record reproduced exactly on the engine (59 of 120 meetings gated, net Sharpe 0.762, top-5
54 %) and the frozen judge's verdict is REJECTED: 8/13 PASS, FAIL D3, D4, D6, D8, D10 (gate record seq 241). Full numbers, per-meeting tables and
the unscored 0×/2× economics: `F2-000012.RESULT.md` (dev run of 2026-11-21, which the frozen run reproduces line for line
unless stated below).

### Frozen judge D (rsi-v4-h1.2 = 88815d2, VERIFIED, judge user; worktree prawn @ a85af46, code_sha dd9f444; run
2026-11-22 07:34:21 UTC → 07:58:36 UTC, 24 min wall; the JUDGE-D-DSR-001 worker's judge-dev pytest overlapped the first minutes and was
stopped by its owner at ≈ 07:36 UTC — elapsed times of the first items carry that overlap, no verdict does)

| item | status | elapsed s | peak RSS MB | detail |
|---|---|---|---|---|
| D1 | PASS | 1.1 | 170.6 | trial F2-000012 pre-registered at seq 230 (2026-11-21T08:03:48+00:00) before every result record; all D fields present / ledger append-only (chattr +a): SET |
| D2 | PASS | 1171.1 | 7715.6 | CPCV median net Sharpe 1x 0.762 / 2x 0.733 / 3x 0.703 (expensive convention) / 2x costs verified against a real 2x run (2x-cost linearity rule: cumulative /sum(judge-derived 2x - real 2x)/ <= tol + the 2x cost of fill-range-clamp  |
| D3 | FAIL | 1268.0 | 7715.6 | DSR 0.0000 < 0.95 (SR 0.762, N_eff 4.5 of N_raw 5, SR0 2.101) |
| D4 | FAIL | 93.4 | 6816.1 | PBO 0.384 > 0.1: killed |
| D5 | PASS | 0.0 | 4747.8 | 5 paths: min 0.762 median 0.762 max 0.762, 100% positive (degenerate: fits_in_sample false, every path is the base series) |
| D6 | FAIL | 0.0 | 4747.8 | t = 2.93 < 3.0 |
| D7 | PASS | 0.0 | 4747.8 | 14.77y >= MinBTL 2.448y and T 3723 >= MinTRL 658.8 days (SR* 0.0; MinTRL at SR* 0: 658.8, at SR* 0.5: 5561.0) |
| D8 | FAIL | 0.0 | 4747.8 | lockbox acceptance not run: one-shot, human-triggered (EVAL_LOCKBOX=1); lockbox store absent at /home/fredw/quant/harness-eval/lockbox/canonical |
| D9 | PASS | 0.0 | 4747.8 | DD 9.5% at 10% vol, ES97.5 5.53% (controlled), skew 12.11 |
| D10 | FAIL | 1.4 | 4747.8 | top-5 days 54% of total PnL > max(25%, 1.5 x Gaussian-null 35.7%) = 54% (n_active_days 118) |
| D11 | PASS | 181.5 | 6842.7 | curve 0.25x..4x Sharpe [0.77, 0.76, 0.76, 0.76, 0.75], halving size 4.0x, intended 1x, no cap rejections |
| D12 | PASS | 0.3 | 4747.8 | delta-one reconciliation: judge net 130770 = engine net 130770, gross 136250, costs 5480 (residual <= 1%) |
| D13 | PASS | 0.0 | 4747.8 | not triggered: daily mean 0.0035% < 0.40% and Sharpe 0.76 < 3; look-ahead probe clean: future_rows identical, in_window identical, prefix_invariance identical (90 orders, 90 fills, 2977 days before 2022-06-22; extra run 49.4s) |
| D14 | NOT_IMPLEMENTED | 0.0 | 4747.8 | human gate: paper trading through the production OMS path for >= 20 trading days with realised costs/slippage within 2x of the model, signed off by a person; never scored by code |

### Rule-5(b) transcript scan of the Implementer session (frozen judge `eval.rsi scan-transcript`, split h1s1)

FLAG n=22 of 155 tool calls in the main session (`d46b31e4…`), all `label_date` (3 also `rv_after_cutoff`): every date is the
trial's own registered window 2010-06-01..2025-06-30, a FOMC decision date or the two pre-prereg smoke windows the card
discloses (2021-03..05, 2022-06..07), inside the package, tests, card, PREREG payload and the econ scripts; no sealed
path; no forecast-loop label, rv or gap2 read; the second (Windows-path) session `877b9860…`: PASS n=0. Coordinator's
read: false positives under H2 (the gate is the full public window by rule 5; the h1s1 explore zones are the forecast
loop's); recorded for the owner's look as rule 5(b) prescribes; verdict files `docs/audits/gates/2026-11-22_F2-000012_scan_*.json`.

### Under the H2.1 rule (not applied; for the record)

With V[SR] = 1/years (H2.1 rule 1, adopted, not in force at this gate) D3 would read DSR ≈ 0.99 (SR₀ 0.31 at N_eff 4.5);
D6 (t 2.93 < 3), D10 (54.0 % vs 53.5 %) and D4 (PBO 0.38 on a 2-member grid with a 0.19 lead) are unchanged. The verdict
above is the record; this line is informational.

### What this means (07-GATE-ARITHMETIC §6; H2.1 rule 2)

The line is worth ≈ +0.3 Sharpe to a book (in market 3.2 % of days, ρ ≈ 0 to daily lines): it is pre-registered verbatim as
line L1 of BOOK-000001 (research/2026-11-22-book), whose registration follows the H2.1 freeze. Standalone it is closed
(killed card `killed/F2-000012.md`, clause (a)).
