# Hypothesis card F1-000002 (final, after debate 2026-11-11, debate 2)

**Status: F1 mapping CLOSED (no scored trial; `killed/F1-000002.md`). The forecast registration is SUBMITTED to the
Orchestrator as an unscored INFRA-A task (ledger family INFRA, not counted in N), not as an F1 queue item.**
Debate record: `debate_2026-11-11_F1-000002.md`. Stability run: `scripts/f1_000002_stability.py` ->
`scripts/f1_000002_stability_out.md`. The Critic's three R2 edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F1-000002

**mechanism (PRIMARY only, reworded to abstract level per the Critic's audit):** Nobody pays an F1 forecast directly in
the tradable set. (1) The instrument whose payoff is realized variance is a variance swap synthesised from index options;
the variance risk premium is defined as realized variance minus that synthetic swap rate (Carr & Wu 2009, RFS 22(3)
1311–1341, abstract; PRIMARY). Options are not in the tradable set before F3 (docs/05 decision 2). The sign of index
premiums and who pays them are not in the abstract as fetched: "negative, paid by hedgers" is tagged *unverified claim*
pending the RFS page citation and stays out of this field. (2) VIX² decomposes into the conditional variance of returns
and the variance premium; the premium predicts stock returns while the conditional variance predicts economic activity
(Bekaert & Hoerova 2014, J. Econometrics 183(2) 181–192, abstract; PRIMARY). That a delta-one ES position has no
conditional-mean edge from a variance forecast is therefore an inference, tested directly here: managed beats constant
in 1/14 years, alpha t 0.99 (debate 1), consistent with Cederburg et al. 2020 (JFE 138(1) 95–117, abstract; PRIMARY).
(3) The forecast's edge over the option market is at 1–5 session horizons (debate 1, F-d; at 22 sessions bias-adjusted
VIX wins) and carries no next-day VX direction (Lead pilot, rank IC −0.075). Hence F1's role is to supply the
short-horizon conditional-variance leg to consumer families; F3 cannot use it as its 22-session E[RV] leg without its own
definition (Critic R2).

**exact_change (ONE change, ≈430 diff lines, one code region):** new module `src/features/har.py` with four registered
pure functions f(events, T) on SPX `bars_1m` close (RTH bars), all rolling (A12-registrable, finite lookback):
- `rv_1010_1d`: chain variance from the previous session's 10:00 ET bar to the last 10:00-labelled bar ≤ T − 61 s;
  consecutive-minute squared log returns plus the overnight gap as ONE squared return. Fixed rules (identical to
  `scripts/f1_000001_falsify.py::chain_1010`): a session without a 10:00 bar → NaN for that window and the next (never a
  2-session window); missing 16:00 print → the overnight return starts at the last available bar; early close → the
  shorter chain, not rescaled. `lookback_seconds` 518,400 (6 days).
- `rv_1010_5d`, `rv_1010_22d`: STRICT rolling means of the last 5 / 22 windows (NaN if any window is NaN; the script's
  convention, Critic edit 1). `lookback_seconds` 1,209,600 / 3,888,000.
- `har4_log_fc_1d`: log-space OLS with intercept of ln Y_{d+1} on [ln Y_d, ln rv_1010_5d, ln rv_1010_22d, ln O_d], O_d =
  registered `rv_rth_30m` at 10:01:01 ET of d, over the last 1,000 complete pairs visible at T; forecast exp(x′b + s²/2)
  with s² the training residual variance; NaN below 1,000 pairs; numpy lstsq in a fixed column order.
  `lookback_seconds` 138,240,000 (1,600 calendar days, Critic edit 2; the maximum span of 1,022 complete sessions
  2008–2025 is 1,496 days). Declared fixed D1 choices with the stability evidence: the log form (chosen after the level
  form produced non-positive forecasts in 2020, post hoc by positivity); the s²/2 correction (load-bearing: without it
  QLIKE 0.291 vs 0.256 and the edge over bias-adjusted VIX falls to DM −2.0); the 1,000-session window (load-bearing at
  ±0.005: 750 → 0.248, 1,250 → 0.264); the 1/5/22 horizons (Corsi) and the 30-minute opening window (existing feature).
  The chain rules are innocuous (bridging a missing 10:00 bar: 0.254; rescaling early closes: 0.255).
  `configs/` unchanged → ledger label configs@dcd585004f7a1dc6 unchanged. No strategy, no config, no engine change.
  Per-call gate (Critic edit 2): the Implementer measures one online call before registering; ≤ 1 s required, else a
  `blocker` to the Orchestrator (the Lead's reference implementation takes 2.5–3.0 s, 1.8–2.2 s of it a vectorisable
  per-session loop; the Store fetch alone is 0.65 s).

**expected_rubric_move:** D2–D13: none (nothing is scored; D12 not applicable). A12: +4 registrable features, each must
pass offline == online at the judge's 10,000 samples; risk: parity wall-clock (≈ 2–3 h per feature even with a fast
function because each sample fetches ~0.65 s; whether `n_samples` is per feature or total is unknown → A could go ERROR
on wall-clock; Orchestrator to confirm with the judge side). A14: `src/features` coverage must stay ≥ 90 % with ~180 new
lines. A13: unchanged (inherits the 61 s rule). B3: unchanged (no Store import in `har.py`). Consumers: `history_days`
≥ 1,600 or `ctx.as_of` without `lookback`. Lock (docs/07 F-4): `runtime._fetch` is an if-chain shared with any F2/F3
feature work; keep this task to one change and file a separate INFRA-A note for registry-driven dispatch.

**falsification (Critic R2 (c), run by the Lead in R3; thresholds committed before the numbers):** S1 rule invariance
(within ±0.005 QLIKE, ≥ 12/14 years, DM ≤ −2.5, MZ in [0.7, 1.3]): chain rules PASS, window and s²/2 correction
load-bearing → declared fixed (done above). S2 lookback: max span 1,496 days → 1,600 days (done). S3 NaN frequency ≤ 2 %
of ES-window sessions: 2/3,790 PASS. S4 per-call ≤ 1 s: reference implementation 2.5–3.0 s → Implementer gate, not a
tonight blocker (the loop is vectorisable). Reproduction target for the Implementer (pre-committed, from
`f1_000002_stability_out.md` baseline): pooled OOS QLIKE 0.2557 ± 0.002 on the common sample 2012-05-04..2025-06-27
(n 3,306), beats the random walk 14/14 years, MZ slope 0.851 in [0.7, 1.3], DM t vs bias-adjusted VIX ≤ −3 (−3.99).
Failing it means the registered definition is not the validated one: REVISE the function, not the thresholds.

**cost_version:** costs-1.0.0; configs/costs.yaml sha256 c7ccbadc3ce60b25…; ledger label configs@dcd585004f7a1dc6
(unchanged by this card).

**budget:** 0 scored trials (every candidate mapping is dead on free evidence; a scored run would raise the project-wide
N against F2/F3). F1 trials spent to date: 0 of 30. Consumer gate trials (F3 at h = 5, F2 sizing) are charged to those
families.

**prior_art:** `killed/F1-000001.md` (mapping killed: beta-not-forecast, D9; forecast validated), Lead VX pilot
(`scripts/f1_pilot_vx_signal_out.md`), debate-2 R1 candidate list and R2 counterexample attempt (seven candidates, none
survives). Published: Bekaert & Hoerova 2014; Carr & Wu 2009; Cederburg et al. 2020; Corsi 2009; Bollerslev, Patton &
Quaedvlieg 2016 (HARQ, deferred refinement); Harvey et al. 2018 (background only, verified via aggregators); Fung & Hsieh
2001 (the Critic's variance-replication candidate, cited from memory, unverified as used).

## Verdict

Panel vote (R3): Proposer SUBMIT-as-INFRA-A, Critic SUBMIT-as-INFRA-A, Lead SUBMIT-as-INFRA-A (unanimous). F1 mapping closed; the forecast registration goes to the
Orchestrator as an unscored INFRA-A task with the spec below.

## Implementation plan for the Implementer / Infra Agent A (unscored INFRA-A task; the Orchestrator decides)

1. `src/features/har.py` (~180 lines): `_sessions(events)` builds, from visible SPX RTH closes, one row per NYSE session
   (10:00 label present?, chain variance Y_d under the fixed rules, O_d via `src.features.rv.rv_rth_30m(events,
   10:01:01 ET)`, vectorised like `src/strategies/toy_fixed/vectorized.py::_RV`); `rv_1010_1d/5d/22d` read that table;
   `har4_log_fc_1d` forms pairs (d, d+1), takes the last 1,000 whose target is visible at T, fits `np.linalg.lstsq` in log
   space with a fixed column order and returns exp(x′b + s²/2) for the row at the last 10:00 bar ≤ T − 61 s. Row-window
   masking first, so extra history changes nothing (the `rv_rth_30m` convention).
2. `features/registry.yaml` (+45): four entries, owner f1-lead, version 1, `inputs` SPX `bars_1m` [close, session_phase],
   `available_at_rule` = the 61 s bar rule, `lookback_seconds` 518400 / 1209600 / 3888000 / 138240000, `output` text
   carrying the NaN rules and the fixed D1 choices verbatim. `src/features/runtime.py` (+8): `_fetch` branch for the module.
   `docs/infra/features.md` (+25): consumer note (full-history `ctx.as_of` or `history_days ≥ 1600`; measured per-call time).
3. Tests (`tests/test_features.py`, +~170): synthetic-bar goldens for the overnight gap, a missing 10:00 bar (→ NaN for two
   windows), a missing closing print, an early close; log-OLS golden against hand numpy on synthetic HAR data; parity at
   10,000 samples per feature (the judge's A12 parameter; the current test uses 1,000); determinism (same events, same T,
   same bytes); per-call timing assertion ≤ 1 s on the reference machine.
4. Reproduction check (not a test; a script run by the Implementer before `worker_done`): evaluate `har4_log_fc_1d` at
   10:01:01 ET on every session 2012-05-04..2025-06-27 and compare with the baseline row of
   `scripts/f1_000002_stability_out.md` (thresholds in the falsification field).
5. Nothing under `src/strategies/`, `configs/`, `src/backtest/`. Expected evaluator movement: A12 stays PASS with four more
   entries (risk: wall-clock); no D item changes.
