# Hypothesis card F2-000009 (final, after debate 9, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000009.md`).** Debate record: `debate_2026-11-12_F2-000009.md`
(R1 commit 8e70085, R2 rules commit e7cdd08, R3 run commit 2accff5). Falsification: `scripts/f2_000009_falsify.py` →
`scripts/f2_000009_falsify_out.md`. No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000009 — weekly ES timing on CFTC dealer net-positioning extremes: s_t = dealer (long − short) /
open interest of the latest CFTC.ES TFF report visible at t (Friday 15:30 ET release or later; `available_ts` only);
z_t = (s_t − mean) / sd of the 104 reports visible before it; +1 ES.c.0 for the week after the release if z_t ≥ +1, −1 if
z_t ≤ −1, flat otherwise; fills at the release day's 15:59 bar, held settle-to-settle to the next release.

**mechanism (PRIMARY only, as audited in R2):** futures dealers absorb end-user demand for index exposure, hedge in spot
and bear inventory (balance-sheet) costs; the compensation is a liquidity premium: the basis negatively predicts next-
week futures returns (−5.1 bp per bp/week, t −3.4; 18 indices 2000–2017) and, by the corollary, dealer net positions
predict them positively (+6.1 bp per sd, t 3.52; hedge funds −6.7, t −3.45; US indices, time + entity fixed effects) [S1
Table 5]; dealer positions co-move negatively with the basis (t −3.74) [S1 Table 3]; basis timing SR 0.68 (futures) [S1
Table 6]. Who pays: end-users demanding futures exposure. Caveat (kept per R2 (c)): the positioning coefficient is
identified across US indices within the week; the paper's time-series timing evidence is on the basis, not positioning.

**exact_change (ONE candidate):** `src/strategies/f2_state/strategy.py`, `configs/f2_state.yaml` (`instruments: [ES.c.0,
CFTC.ES]`, `table: bars_1m`, `positioning_weekly` through `ctx.as_of(..., table="positioning_weekly", lookback=850 d)`
— 104 reports plus the longest backlog —, `strategy_phases [rth]`, `tradable_phases [rth]`, `history_days 850`,
`max_wait_bars 5`, `risk.max_abs_position 4`, `initial_cash 1000000`, 2010-06-07..2025-06-30), tests, `CANDIDATE.yaml`
(family F2_state, exposure directional, fits_in_sample false, attribution delta_one, tail_hedge null,
intended_size_mult 1). The z-score is computed inside the strategy from the rows returned at the bar's time (never a
precomputed series; the registered feature `cftc_dealer_net_es` may supply the raw net position); target ±4 lots or 0
applied on the 15:57 bar of the release day; ≈ 10 sides/yr (< $140/yr/lot at 1×) + held rolls; ≈ 132 position days/yr;
GRID n_configs 3: G0 dealer |z| ≥ 1, G1 dealer sign(z) always-in, G2 leveraged-fund −sign at |z| ≥ 1. Window 104 and
threshold 1 are registered constants (two years of reports; one published sd). Diff ≈ 200 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: SR ≈ 0.2–0.3 if the published 6.1 bp/sd carried over;
D9 at risk in 2024–25. Free test (ES 2010-06..2025-06): b +6.8 bp/sd (t 1.02) on 2014–25, +6.0 (t 1.02) on 2010–25,
+14.0 (t 1.25) on 2018–25; t(b − b_lag4) 0.77; extremes signed week +7 bp (t 0.46); G0 gross −$245/yr, −1.8 bp per round
trip, net SR −0.02 / −0.03 / −0.03; α t 0.47; DD 52.1 % (short 237 days of 2024, −$37.3k); ES97.5 2.98 σ; 9/16 years; DSR
0.45. G1 net −0.03 (DD 39 %); G2 net −0.08 (DD 33 %, wrong sign). Nothing moves to PASS.

**falsification (Critic R2 (b), commit e7cdd08; run by the Lead in R3):** KILL(G0) = b ≤ 0 or t < 2 on 2014–25 or 2010–25
OR t(b − b4) < 2 OR < 10 bp per round trip OR α t < 2 on 2014–25 or 2010–25 OR b(2018–25) ≤ 0 OR SR_net1 < 0.773 OR
SR_net2 < 0.3 or SR_net3 ≤ 0 OR DD10 > 15 % OR ES97.5 > 3 σ OR top-5 > 25 % or pos_years < 10 OR DSR < 0.95. Result: G0 9
of 11 true; G1 10 of 11; G2 10 of 11. REVISE clause not met. KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6 (unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000002 (reopen clause: a sourced flow series — this is one, and it carries nothing at
the weekly horizon), F2-000005 (state signal with ≥ 10 bp per round trip: −1.8 bp here), F2-000007 (calendar long-ES D9
bound: the same DD failure appears for a positioning regime book), F1-000001 (beta bound). A CFTC.VX version is not
proposed (≈ 100 bp per VX round trip, R-Costs-001). Published: [S1] (full text).

## Verdict

Panel vote (R3): KILL by the pre-committed rule (Proposer's own lines met; Critic KILL 9/11; Lead KILL). Cause:
forecast-fails + D9-tail + D10-concentration. See `killed/F2-000009.md`.

## Implementation plan (NOT dispatched; what a SUBMIT would have handed to the Implementer)

1. `CANDIDATE.yaml`: `trial_id: F2-000009`, `family: F2_state`, `strategy: src.strategies.f2_state`, `config:
   configs/f2_state.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`,
   `attribution: delta_one`.
2. `configs/f2_state.yaml`: `instruments: [ES.c.0, CFTC.ES]`, `table: bars_1m`, `start: 2010-06-07`, `end: 2025-06-30`,
   `costs: {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject,
   latency_bars: 1, max_wait_bars: 5}`, `risk: {max_abs_position: 4, max_order_qty: 4}`, `initial_cash: 1000000`,
   `strategy_phases: [rth]`, `tradable_phases: [rth]`, `history_days: 850`.
3. `src/strategies/f2_state/strategy.py`: `CANDIDATE = {"group": "dealer", "window": 104, "thr": 1.0, "flip": 1}`, `GRID =
   [CANDIDATE, {..., "thr": 0.0}, {"group": "lev_money", "window": 104, "thr": 1.0, "flip": -1}]`; `on_bar` reads the
   visible rows through `ctx.as_of(["CFTC.ES"], [long, short, open_interest], table="positioning_weekly", lookback=850 d)`
   once per bar on release days, computes net/OI, the trailing mean / sd over the 104 rows preceding the newest, the z and
   the target, and submits p* − own target on the 15:57 bar; reconciles against `ctx.position("ES.c.0")` at each session
   start.
4. Tests: golden on a synthetic release schedule (Friday, holiday-Monday, backlog), the Tuesday-row-invisible-on-Wednesday
   assertion at the strategy level, an expiry-Friday release, a held roll, determinism. ≈ 200 lines.
5. Expected evaluator movement if it were ever run: none to PASS (free test).
