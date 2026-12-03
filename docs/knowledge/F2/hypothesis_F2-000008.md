# Hypothesis card F2-000008 (final, after debate 8, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000008.md`).** Debate record: `debate_2026-11-12_F2-000008.md`
(R1 commit 8e70085, R2 rules commit e7cdd08, R3 run commit 2accff5). Falsification: `scripts/f2_000008_falsify.py` →
`scripts/f2_000008_falsify_out.md`. No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000008 — post-FOMC monetary momentum: on each scheduled FOMC decision day d0 with a Bauer–Swanson
surprise row (`macro_surprises`, MPS.FOMC, `unscheduled` false), hold −sign(mps) × 1 ES.c.0 from the 15:01 ET fill on d0
(the row is visible at 15:00 ET) to the 15:59 fill on NYSE day d0 + 15; flat otherwise, flat on mps = 0 and after the
series' end (2023-12-13).

**mechanism (PRIMARY only, as audited in R2):** slow incorporation of monetary-policy surprises into equity prices: the
expansionary-minus-contractionary cumulative return differential rises from 1.46 % on the decision day to 2.92 % at +15
(robust t 1.78 → 2.32; every post-meeting estimate significant at 5 %; 129 scheduled decisions 1994–2009, CRSP VW) [S1
Table 3 Panel A]; the real-time version (15-day long after a negative surprise) has SR 0.52 vs 0.13 for buy-and-hold over
the same windows [S1 Table 7 cols 5–6]. Surprise: Bauer–Swanson `mps` (first PC of the 30-minute ED1–ED4 changes) in
place of the paper's current-month fed-funds surprise, which is ≈ 0 through the ZLB. Who pays: UNVERIFIED (underreaction
interpretation; no counterparty identified by the authors).

**exact_change (ONE candidate):** `src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml` (`instruments: [ES.c.0,
MPS.FOMC]`, `table: bars_1m`, `macro_surprises` through `ctx.as_of(..., table="macro_surprises")`, `strategy_phases
[rth]`, `tradable_phases [rth]`, `history_days 30`, `max_wait_bars 5`, `risk.max_abs_position 4`, `initial_cash 1000000`,
2010-06-07..2025-06-30), tests, `CANDIDATE.yaml` (family F2_event, exposure directional, fits_in_sample false,
attribution delta_one, tail_hedge null, intended_size_mult 1). Target −sign(x) × 4 lots from the 15:01 bar of d0 (order
on the 14:59 bar, the first bar processed after available_ts 15:00:00) to the 15:59 bar of d0 + 15 (NYSE-day counter on
the session index); per the Critic's (c): x = the raw 30-minute change (ed4 or ff1) a live system can compute, never the
PCA `mps` or its `vintage`; never type dates. Costs ≈ $35.5 per event incl. the roll share ($255–284/yr/lot at 1×);
≈ 108 position days/yr to 2023, 0 after. GRID n_configs 3: G0 sign(mps), G1 |mps| ≥ 0.011 (pre-2010 lower quartile,
registered constant), G2 sign(ff1) flat on zero. Diff ≈ 220 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: raw SR ≈ 0.25 at the published edge (anti-beta book);
D2/D6 FAIL expected even with the mechanism; the mechanism test is the beta-adjusted α. Free test (ES 2010-06..2023-12,
108 events): β1 on D_exp +20 bp (t 0.28) vs a published +146 bp; signed 15-day return −27 bp/event (t −0.91); 2014–23 −20
(t −0.57); 2016–23 −20 (t −0.48); permutation p 0.62; all-long control +75 bp (t 2.8). G0 gross SR −0.17, net −0.18 /
−0.20 / −0.22; β −0.17 (t −3.7), α 0.07 bp/day (t 0.06); DD 76.8 %; ES97.5 2.96 σ_active; top-5 undefined; 5/16 years;
DSR 0.15. G1 net 0.06 (DD 43 %); G2 net 0.03 (DD 36 %). Nothing moves to PASS.

**falsification (Critic R2 (b), commit e7cdd08; run by the Lead in R3):** KILL(G0) = S(2014–23) < 10 bp OR t_β1 < 2 on
2010–23 or 2014–23 OR α t < 2 on 2014–23 or 2010–23 OR permutation p > 0.05 OR t(S − S_shift) < 2 or an unsigned control
SR ≥ G0 OR S(2016–23) < 30 bp or t < 2 OR SR_net1 < 0.773 OR SR_net2 < 0.3 or SR_net3 ≤ 0 OR DD10 > 15 % OR ES97.5 > 3 σ
OR top-5 > 25 % or pos_years < 10 OR DSR < 0.95. Result: G0 11 of 12 true; G1 11 of 12; G2 11 of 12. REVISE clause not
met. KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6 (unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000003 (pre-FOMC calendar long; its reopen clause named a surprise series — this is
that series, and the post-decision window shows nothing), F2-000004 (post-release continuation cost bound), F2-000007
(unsigned FOMC-cycle weeks: the all-long control here is that book on days 1–15 and it is beta), F2-000002 / F1-000001
(beta bound). Published: [S1] (full text), [S2] (series definition via store.md); R-Regime-001.

## Verdict

Panel vote (R3): KILL by the pre-committed rule (Proposer's own lines met; Critic KILL 11/12; Lead KILL). Cause:
no-mechanism + mostly-beta + D9-tail. See `killed/F2-000008.md`.

## Implementation plan (NOT dispatched; what a SUBMIT would have handed to the Implementer)

1. Blocker first: `ask` the Orchestrator for an extended surprise source (FRBSF vintage past 2023-12 or an in-store
   raw-change computation from ED/SOFR + fed-funds futures: DATA.md rule 3); without it D8 scores a flat lockbox.
2. `CANDIDATE.yaml`: `trial_id: F2-000008`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`,
   `attribution: delta_one`.
3. `configs/f2_event.yaml`: `instruments: [ES.c.0, MPS.FOMC]`, `table: bars_1m`, `start: 2010-06-07`, `end: 2025-06-30`,
   `costs: {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject,
   latency_bars: 1, max_wait_bars: 5}`, `risk: {max_abs_position: 4, max_order_qty: 4}`, `initial_cash: 1000000`,
   `strategy_phases: [rth]`, `tradable_phases: [rth]`, `history_days: 30`.
4. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"sign_col": "ed4", "min_abs": 0.0, "hold_days": 15}`, `GRID =
   [CANDIDATE, {..., "min_abs": 0.011}, {..., "sign_col": "ff1"}]`; `on_bar` reads the surprise rows through `ctx.as_of(
   ["MPS.FOMC"], [sign_col, "unscheduled"], table="macro_surprises")` on each RTH bar of a decision day (visible from
   15:00 ET), submits −sign × 4 lots on the first bar that sees the row, counts NYSE days on the session index and exits
   on the 15:57 bar of day +15; reconciles against `ctx.position("ES.c.0")` at each session start.
5. Tests: golden on a synthetic 14:00 and 12:30 decision day (both visible 15:00), a window spanning a roll, an expiry
   Friday inside the window, the series end (flat after the last row), determinism. ≈ 220 lines.
6. Expected evaluator movement if it were ever run: none to PASS (free test).
