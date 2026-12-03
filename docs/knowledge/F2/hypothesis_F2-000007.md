# Hypothesis card F2-000007 (final, after debate 7, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000007.md`).** Debate record: `debate_2026-11-12_F2-000007.md`
(R1 commit eb4513f, R2 rules commit 77ce66b, R3 run commit 69d6bc6). Falsification: `scripts/f2_000007_falsify.py` →
`scripts/f2_000007_falsify_out.md`. No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000007 — FOMC-cycle even weeks: long 1 ES.c.0 on every NYSE trading day in an even week of FOMC
cycle time (weeks 0, 2, 4, 6 = days −1..3, 9–13, 19–23, 29–33 in weekdays from the scheduled decision day in
`macro_events`; the six weekdays before the next decision are −6..−1), flat in odd weeks; no parameter.

**mechanism (PRIMARY only, as audited in R2):** the US equity premium since 1994 has been earned in even weeks of the
FOMC cycle: +13.6 bp/day in week 0 and +10 bp/day in weeks 2/4/6 over odd-week days (1 % level, robust SE, 1994–2013,
160 meetings; day-of-week and day-of-month effects leave the coefficients unchanged), holding in 1994–2016 (Cieslak,
Morse & Vissing-Jorgensen 2014 draft [S1] Table 1, §4b; JF 2019 [S1b] abstract). Proposed source: bi-weekly Fed
information flow — Board of Governors meetings and discount-rate decisions cluster bi-weekly, fed-funds volatility peaks
in even weeks, the even-week return is concentrated on days after Board meetings, implied volatility rises into even
weeks and predicts even-week returns [S1 §2e, §3–5]. The authors' conjecture on who pays (selling pressure in odd weeks
by investors trading out ahead of even-week news, §2f) is tagged as such. Strategy B (even weeks only): 11.58 %/yr,
sd 13.9 %, SR 0.83 vs 0.42 buy-and-hold; Strategy D (long even / short odd) SR 0.65 [S1 Table 3].

**exact_change (ONE candidate):** `src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml` (`instruments: [ES.c.0,
MACRO.FOMC]`, `table: bars_1m`, macro_events through `ctx.as_of(..., table="macro_events", lookback=70 d)`,
`strategy_phases [rth]`, `tradable_phases [rth]`, `history_days 70`, `max_wait_bars 5`, `risk.max_abs_position 4`,
`initial_cash 1000000`, 2010-06-07..2025-06-30), tests, `CANDIDATE.yaml` (family F2_event, exposure directional,
fits_in_sample false, attribution delta_one, tail_hedge null, intended_size_mult 1). Target +4 lots on day d iff
Even(d) with s = weekdays since the last scheduled decision ≤ d, n = weekdays to the next visible decision: Even =
(n = 1) OR s ∈ 0..3 OR s ∈ 9..13 OR s ∈ 19..23 OR (s ∈ 29..33 AND n > 6); the weekday counter is a pure function of
the decision dates visible at T and T; unscheduled rows never reset; `time_et` never read; no typed dates. Fills:
signal on the 15:57 ET bar of the NYSE day before the block (visible 15:58:01) → open of the 15:59 bar (rth_close,
19:59 UTC EDT / 20:59 EST); exit signal on the 15:57 bar of the block's last even day → its 15:59 open; early closes
use the bar two before the last RTH bar. Positions held across the `ES.c.0` vendor roll pay the engine's two roll
legs. Turnover ≈ 25 blocks/yr = 50 sides at $14.21 + ≈ 2 held rolls: $710–770 / $1,420 / $2,130 per lot-year at
1×/2×/3× (≈ 0.5 % of a 2014–25 median lot vs 11.6 % published gross). tail_hedge: none (conditional long-ES book; the
D9 DD line and the beta bound are the tests; no in-set instrument hedges a 5-day ES leg). GRID n_configs 3: G0
(candidate, Strategy B), G1 (long even / short odd, Strategy D), G2 (weeks 2/4/6 only). Diff ≈ 240 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: D2/D6 at the published level (SR ≈ 0.8) only if the
post-2013 gap is ≥ 75 % of the published; D9 DD likely to fail on 2020-03 (days 29–33 of the stretched cycle are even);
D10 non-binding at 115 days/yr. Free test (ES 2010-06..2025-06): even − odd δ −1.8 bp/day (t −0.43) on 2014–25, −0.5 (t
−0.14) on 2010–25, +10.9 (t 2.2) on 2010–16, −9.3 (t −1.8) on 2017–25; SPX 2008–25 +4.2 (t 1.1); G0 gross SR 0.34, net
0.30 / 0.26 / 0.22; DD 27.5 %; ES97.5 3.61 σ_active, skew −1.75; top-5 50 % (null 26 %); 12/16 years; DSR 0.79; β 0.48 on
the ES day return with α −0.2 bp/day. G1 net SR −0.18; G2 net 0.28, DD 37 %. Odd-week and shifted-cycle controls: net
SR 0.47 and 0.51. Nothing moves to PASS.

**falsification (Critic R2 (b), commit 77ce66b; run by the Lead in R3):** KILL(G0) = t_δ(ES 2014–25) < 2 OR t_δ(ES
2010–25) < 2 OR t_δ(SPX 2008–25) < 2 OR t(δ − δ_shift) < 2 OR δ(2017–25) < 0.5·max(δ(2010–16), 0) OR SR_net1 < 0.773 OR
SR_net2 < 0.3 OR SR_net3 ≤ 0 OR DD10 > 15 % OR ES97.5(active) > 3 σ OR top-5 > 25 % OR pos_years < 10 OR DSR < 0.95.
Result: G0 10 of 10 true; G1 10 of 10; G2 10 of 10. REVISE clause not met. KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6 (unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000003 (pre-FOMC 24 h ⊂ week 0: here week 0 shows nothing on ES in any era, and the
new weeks 2/4/6 reversed after 2016), F2-000002 (calendar-only long = beta: β 0.48, α ≈ 0 here), F1-000001 (constant
long ES: DD 24.4 % at 10 % vol is the floor this book sits above), F2-000006 (killed today: calendar key without a
post-2014 edge). Published: [S1] (full text), [S1b] (abstract); R-Regime-001's decay literature for week 0.

## Verdict

Panel vote (R3): KILL by the pre-committed rule (Proposer's own beta, decay and DD lines met; Critic KILL 10/10; Lead
KILL). Cause: forecast-fails (sign reversal after the published sample) + mostly-beta + D9-tail. See `killed/F2-000007.md`.

## Implementation plan (NOT dispatched; what a SUBMIT would have handed to the Implementer)

1. `CANDIDATE.yaml`: `trial_id: F2-000007`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`,
   `attribution: delta_one`.
2. `configs/f2_event.yaml`: `instruments: [ES.c.0, MACRO.FOMC]`, `table: bars_1m`, `start: 2010-06-07`, `end: 2025-06-30`,
   `costs: {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject,
   latency_bars: 1, max_wait_bars: 5}`, `risk: {max_abs_position: 4, max_order_qty: 4}`, `initial_cash: 1000000`,
   `strategy_phases: [rth]`, `tradable_phases: [rth]`, `history_days: 70`.
3. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"weeks": [0, 2, 4, 6], "short_odd": False}`, `GRID = [CANDIDATE,
   {"weeks": [0, 2, 4, 6], "short_odd": True}, {"weeks": [2, 4, 6], "short_odd": False}]`; `STRATEGY(params=None, *,
   size_mult=1.0, train=None)` → `F2FomcCycle(params, lots=max(1, round(4 * size_mult)))`; `on_bar` reads the scheduled
   decisions through `ctx.as_of(["MACRO.FOMC"], ["event_ts", "scheduled"], table="macro_events", lookback=70 d)` once per
   session, computes (s, n) with a weekday counter, applies the Even rule for the NEXT NYSE day on the 15:57 bar, and
   submits p* − own target; reconciles against `ctx.position("ES.c.0")` at each session start.
4. Tests: golden on a synthetic 30-weekday cycle, a 35-weekday cycle (the −6..−1 override), the cancelled-meeting gap
   (week 7+ flat), a held roll, an early close, determinism. ≈ 240 lines.
5. Expected evaluator movement if it were ever run: none to PASS (free test).
