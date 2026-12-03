# Hypothesis card F1-000001 (final, after debate 2026-11-11)

**Status: KILLED as a scored trial (debate R3, 0 trials spent). Forecast component VALIDATED on free evidence.**
Debate record: `debate_2026-11-11_F1-000001.md`. Failure entry: `killed/F1-000001.md`. Falsification:
`scripts/f1_000001_falsify.py` -> `scripts/f1_000001_falsify_out.md`. No trial_request was sent for this card.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F1-000001

**mechanism (PRIMARY only; the Proposer's R1 text as corrected by the Critic's R2 audit):**
Forecast side. SPX realized variance is persistent and well described by a linear combination of daily, weekly and
monthly realized-variance components (Corsi 2009, J. Financial Econometrics 7(2) 174–196, DOI 10.1093/jfinec/nbp001,
§2–§4; PRIMARY). Intraday variance has a deterministic time-of-day cycle (Andersen & Bollerslev 1997, J. Empirical
Finance 4(2–3) 115–158, DOI 10.1016/S0927-5398(97)00004-2, abstract/§1; PRIMARY). A forecast made at a fixed clock time
(10:01 ET) with the just-completed opening 30 minutes as its own regressor conditions on that cycle. (The Critic's audit:
"one coefficient absorbs the diurnal factor" is an inference, not AB97's claim; it is recorded here as the design
rationale, and the falsification measured it directly: b_open NW t = 5.0.)
Mapping side. Moreira & Muir (2017, J. Finance 72(4) 1611–1644, DOI 10.1111/jofi.12513; NBER w22208 abstract
https://www.nber.org/papers/w22208, retrieved 2026-11-11; PRIMARY for the abstract's claims only): portfolios that take
less risk when volatility is high earn higher Sharpe ratios because volatility changes are not offset by proportional
changes in expected returns. Counter-evidence: Cederburg, O'Doherty, Wang & Yan (2020, J. Financial Economics 138(1)
95–117, DOI 10.1016/j.jfineco.2020.04.015; PRIMARY): volatility-managed portfolios do not systematically outperform the
unmanaged ones in real-time direct comparisons. The R1 sentence "the rest of the holders absorb that variance and are
under-compensated" was struck by the Critic as an unsourced inference and is NOT part of the mechanism.

**exact_change (as proposed in R1; the Critic found it was more than one change, see the debate record):**
New pure features `rv_1010_1d`, `rv_1010_5d`, `rv_1010_22d` (SPX 1-minute RTH closes along the 10:00->10:00 chain, the
overnight gap as one return) + the existing `rv_rth_30m` at T = 10:01:01 ET; level HAR4 ŷ = b0 + b1·rv_1010_1d +
b2·rv_1010_5d + b3·rv_1010_22d + b4·rv_rth_30m, expanding OLS refit each session; one decision per session at the first ES
RTH bar with ctx.now ≥ 10:01 ET; target lots n = clip(round(0.10·1e6 / (F·50·sqrt(252·ŷ))), 0, floor(2e6/(F·50)));
trade only when n changes; hold overnight. Strategy `src/strategies/f1_harrv/`, config `configs/backtest_f1_harrv.yaml`,
estimated ≈580 diff lines (the Critic: underestimated, the B6 twin needs roll legs). Parameter family for the 3-trial
budget: HAR functional form only (T1 levels, T2 log, T3 signed semivariance).

**expected_rubric_move (R1 expectation vs what the free test showed):**
R1 expected D2 0.5–0.9 (dominated by the long-ES premium), D6 the likely failing item, D9 at risk, D12 not computable
for delta-one ES. Free test: the absolute Sharpe (0.908) would clear D2, but D9 fails at 10% rescaled vol (19.2%
drawdown in 2022; the constant benchmark 24.4%), D12 has no implied leg, and the strategy's Sharpe is not
distinguishable from constant exposure (alpha t 0.99), so a D2 pass would measure beta.

**falsification (Critic R2, executed by the Lead in R3; thresholds pre-committed before the numbers):**
Forecast: F-a HAR4 beats the random walk in QLIKE in ≥80% of years → 16/16 PASS. F-b HAR4 beats HAR3 with DM t ≥ 2 and
b_open HAC t ≥ 3 → DM −5.8, t 5.0 PASS. F-c MZ slope in [0.7, 1.3], intercept not significant → 0.884, t 1.47 PASS.
F-d HAR4 not significantly worse than bias-adjusted VIX → DM −4.1 (HAR4 better) PASS. F-e HAR4 loses to the random walk
in at most 2 of 5 stress windows → 4/5 FAIL (forecast 3–10× too low on spike days; it still beats m22 and bias-adjusted
VIX in those windows). Mapping: F-m1 managed − constant > 0 pooled AND ≥ 9/14 years → +0.03 pooled but 1/14 FAIL.
F-m2 alpha HAC t ≥ 2 → 0.99 FAIL. F-m3 10%-rescaled max DD ≤ 15% → 19.2% FAIL. F-m4 (lot grid implementable) → 72% of
2019–25 sessions with n ≤ 4, PASS.

**cost_version:** costs-1.0.0; configs/costs.yaml sha256 c7ccbadc3ce60b25…; ledger label configs@dcd585004f7a1dc6
(sha256 of the concatenated configs/ files; changes when a config file is added).

**budget:** 3 trials proposed; 0 spent; none requested.

**prior_art:** failure library docs/knowledge/F1/ was empty (first F1 debate); TRIAL_LEDGER.jsonl holds INFRA-A/B/C
families only (N = 0). Published: Corsi 2009 (forecast), Moreira & Muir 2017 (mapping), Cederburg et al. 2020 (mapping
counter-evidence), Patton 2011 (QLIKE; verified this session only through a summary, so SECONDARY as used), Patton &
Sheppard 2015 (T3 only). Difference claimed in R1: fixed 10:00 ET clock, opening-window regressor, 10:00->10:00 horizon,
integer-lot ES, event-driven full costs.

## Verdict

Panel vote (R3): Proposer KILL, Critic KILL, Lead KILL (unanimous). The hypothesis as a scored trial is killed with
cause "beta-not-forecast + D9-tail"; the forecast component is recorded as validated on free evidence:
rolling-1000-session log-HAR4 on the 10:00->10:00 chain with the opening-window regressor, pooled OOS QLIKE 0.256 vs
random walk 0.402, 22-day mean 0.404, bias-adjusted VIX²/252 0.326; beats the random walk in 14/14 years; DM t vs
bias-adjusted VIX −4.0. Its edge over the option market exists at 1–5 session horizons; at 22 sessions the
bias-adjusted VIX wins (Lead pre-check, appendix of the output file). Its weakness is under-reaction inside volatility
spikes (F-e).

## Implementation plan for the Implementer (what survives; an INFRA-type task, not a scored trial)

The Orchestrator decides whether to dispatch this. It registers the validated forecast as shared pure features so that
F2 (sizing) and F3 (gating) can consume them under A12, and it makes the strategy skeleton available for a Phase-1 loop
proof if the Orchestrator wants one without spending scored N (ledger family INFRA, not F1).

1. New pure features in `src/features/rv.py`, registered in `features/registry.yaml` (owner f1-lead, version 1, all
   inputs `{table: bars_1m, instrument: SPX, fields: [close, session_phase]}`):
   - `rv_1010_1d`: sum of squared log returns of SPX RTH closes along the chain from the bar labelled 10:00 ET of the
     previous NYSE session to the latest bar labelled 10:00 ET ≤ T; consecutive-minute returns inside a session plus
     the overnight return (last RTH close of the previous session → first RTH close of the session) as ONE return. NaN if
     either session lacks a 10:00 bar (no bridging). Early-close sessions: the chain is shorter (211 + 30 returns), kept
     as is and flagged by the Implementer in the docstring. `lookback_seconds` 6 days;
     `available_at_rule`: "bar label t usable iff t + 61 s ≤ T (ASSUMED vendor delay, as rv_rth_30m); the window ends
     at the last 10:00-labelled bar ≤ T".
   - `rv_1010_5d`, `rv_1010_22d`: mean of the last 5 / 22 completed `rv_1010_1d` windows (NaN windows excluded only if
     ≤ 1 missing; else NaN). `lookback_seconds` 14 days / 45 days (22 sessions ≤ 33 calendar days incl. holidays).
   - `har_log_1010_roll1000` (the forecast itself, A12-registrable because the window is finite): OLS of
     ln rv_1010_1d(d+1) on [1, ln rv_1010_1d(d), ln rv_1010_5d(d), ln rv_1010_22d(d), ln rv_rth_30m(10:01:01 ET of d)]
     over the last 1,000 completed sessions, returning exp(ŷ + s²/2). `lookback_seconds` ≈ 1,500 days
     (1,000 sessions + the 22-day components + margin). Deterministic: numpy lstsq in a fixed row order.
     Free-parameter inventory for D1: window 1,000 sessions (fixed by the falsification; not to be varied), the
     three HAR horizons (Corsi), the opening window (existing feature). The level form is NOT to be registered (it
     produced non-positive forecasts in 2020).
2. Tests to extend: `tests/test_features.py` (registry schema, hand-computed values on synthetic bars with an overnight
   gap, an early close and a missing 10:00 bar; offline/online parity at 10,000 samples per the judge's A12 parameter,
   not the current 1,000; perturbation probe). Golden test of the forecast on a synthetic HAR process.
3. Strategy skeleton `src/strategies/f1_harrv/` (only if the Orchestrator wants a loop proof): `strategy.py` with the
   R1 rules, config `configs/backtest_f1_harrv.yaml` (instruments [ES.c.0], start 2010-06-07, end 2025-06-30,
   history_days ≥ 1,600, risk max_abs_position 40, max_order_qty 40, initial_cash 1e6), vectorized twin WITH the two
   costed roll legs per ES roll (61 rolls in the window; `toy_fixed/vectorized.py` has no roll code). Estimated diff:
   features 120 + registry 40 + runtime 10 + tests 220 (+ strategy 300 + twin 250 + config 25 if the skeleton is built).
4. Open question for the judge side (raised by the Critic, needs an Orchestrator `blocker` before any delta-one ES
   trial is ever registered): does `d12_pnl_attribution` have an N/A path for a futures-only position?
