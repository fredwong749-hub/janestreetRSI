# Hypothesis card F2-000002 (final, after debate 2, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000002.md`).** Debate record: `debate_2026-11-12_F2-000002.md`.
Falsification: `scripts/f2_000002_falsify.py` → `scripts/f2_000002_falsify_out.md` (+ `f2_000002_crosscheck_out.md`).
No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000002 — ES month-end liquidity cycle: short over the institutional selling window, long over the
reversal window, flat otherwise (calendar-only).

**mechanism (PRIMARY only, as audited in R2):** Pensions and dividends are repeated payments clustered around the turn
of the month, creating a systemic month-end liquidity demand; under T+3 settlement an institution needing cash on the
morning of T must sell by the close of T-4, so institutions (ANcerno, 1999–2013) are net sellers over T-8..T-4 and the
market reverses over T-3..T-1; the authors estimate the price-impact cost of these trades at ≈ $30.6 bn/yr and
attribute its persistence to agency problems borne by the clients (Etula, Rinne, Suominen & Vaittinen 2020, RFS 33(1)
75–111, full text [S1]: S&P 500 Jul-1995..Dec-2013 mean daily return −0.04 % T-8..T-4, +0.11 % T-3..T-1, +0.13 %
T+1..T+3; window correlation −0.38, −0.54 in 2003–13; EU T+3→T+2 move in 2014 shifted the pattern, DiD −0.78, t −3.7).
Priors: standardized month-end payments produce a turn-of-month return surge 1969–86 (Ogden 1990, JF 45(4), abstract
[S4]); the T..T+3 premium in S&P 500 futures disappears after 1990 (Maberly & Waggoner 2000, FRB Atlanta WP 2000-11,
abstract [S5]) — which contradicts [S1] Table 1's +13 bp/day on T+1..T+3 in 1995–2013; the candidate excluded that
leg and G1 restored it. Tagged unverified (R2 (c)): "supply the liquidity in futures"; "more pronounced over time" as
post-2013 evidence; "payment dates are contractual" as the persistence mechanism ([S1] says agency problems).

**exact_change (ONE candidate, as corrected in R2):** `src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml`
(ES.c.0 only, `strategy_phases [rth]`, `tradable_phases [rth, eth]`, `history_days 0`, `initial_cash 1000000`,
start 2010-06-07, end 2025-06-30, `max_wait_bars 5`), tests, `CANDIDATE.yaml` (family F2_event, exposure directional,
fits_in_sample false, attribution delta_one, tail_hedge null, intended_size_mult 1, "features: none; calendar:
src/etl/sessions.py"). Calendar-only: k(d) = position of NYSE session d relative to T = last NYSE trading day of its
month. Target position p*(k) = −1 lot on k ∈ {−8..−4}, +1 on {−3..−1}, 0 otherwise (flat ≈ 62 % of sessions). On each
session's 15:57 ET bar (visible 15:58:01 ET = 20:58:01 UTC EST / 19:58:01 UTC EDT, phase rth; 12:57 → 12:59 on early
closes) submit p*(k_next) − position, filling at the 15:59 ET bar open (20:59 / 19:59 UTC, bucket rth_close); on each
session's first on_bar, if position ≠ p*(k_today), submit the difference (idempotent; covers expiry Fridays with no RTH
bars and expired orders). A held vendor roll (every quarterly short window) pays the engine's two roll legs. Turnover
≈ 48 sides + ≈ 8 roll legs per year ≈ $0.9k / $1.8k / $2.7k at 1× / 2× / 3× per lot. tail_hedge: none (two-sided,
net −2 day-equivalents of drift per month; no in-set instrument hedges an overnight ES leg; the Critic's D9 arithmetic
showed the ES97.5 line fails at an in-market fraction of 0.38 before any data). GRID n_configs 2: G0 (candidate), G1
= G0 + long T+1..T+3. Diff ≈ 250 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: costs not binding; D2 1× passes only at the undecayed
published size; D3/D6 fail at the published size (HLZ t 2.3 < 3); D9 ES97.5 a structural fail at f = 0.38; D10 at risk
from 2020-03. Free test: gross SR 0.20, net 0.15 / 0.09 / 0.03; DD 28 %, ES97.5 2.25 %; top-5 108 %, 9/16 years;
indicative DSR 0.73. Nothing moves to PASS.

**falsification (Critic R2 (b), run by the Lead in R3; thresholds pre-committed):** KILL(G0) = SR1 < 0.773 OR SR2 <
0.3 OR SR3 ≤ 0 OR t_HAC(α_cal | SPX 2014–25) < 2.0 OR corr(2014–25) ≥ 0 OR DD10 > 15 % OR ES975 > 1.89 % OR top5 > 25 %
OR pos_years < 10 OR gross SR late < 0.5 × early OR DSR_judge(G0) < 0.95 at N = 2. Result: 8 of 11 clauses true for G0
(the correlation and decay clauses pass; the pattern is weak rather than reversed); every neighbour fails its own
lines; REVISE clause not met. KILL.

**cost_version:** costs-1.0.0; `configs/costs.yaml` sha256 c7ccbadc3ce60b25…; ledger label configs@dcd585004f7a1dc6
(unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000001 (killed today; intraday momentum absent post-2013, cost-dominated — here
48 sides/yr and costs are 0.3–1.5 % of notional), F1-000001 (vol-managed long ES = beta; here flat 62 % of days with a
short leg — but the test showed the short leg pays nothing and the long legs are the premium), F3-000002 (short VX =
beta). Published: [S1] Etula et al. 2020 (full text), [S2] McConnell & Xu 2008 (SECONDARY via [S1]; 403), [S3]
Lakonishok & Smidt 1988 (not retrieved), [S4] Ogden 1990, [S5] Maberly & Waggoner 2000, [S6] McLean & Pontiff 2016.
Full list with URLs and access dates in the debate record R1.

## Verdict

Panel vote (R3): Proposer KILL, Critic KILL, Lead KILL (unanimous). Cause: forecast-fails + D9-tail + mostly-beta.
See `killed/F2-000002.md` for the bound on successors and the family-level ES97.5 constraint.

## Implementation plan (NOT dispatched; the judge-contract mapping for any calendar-keyed F2 successor)

1. `CANDIDATE.yaml`: `trial_id: F2-00000N`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null` (or a tagged design),
   `intended_size_mult: 1`, `attribution: delta_one`.
2. `configs/f2_event.yaml`: `instruments: [ES.c.0]`, `start: 2010-06-07`, `end: 2025-06-30`, `table: bars_1m`, `costs:
   {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open, impact: sqrt_Y1, on_cap: reject,
   latency_bars: 1, max_wait_bars: 5}`, `risk: {max_abs_position: 1, max_order_qty: 2}` (the T-4 flip is a 2-lot order
   at 1×; scale with size_mult), `initial_cash: 1000000`, `strategy_phases: [rth]`, `tradable_phases: [rth, eth]`,
   `history_days: 0`, `adv: {days: 20, fallback: 1000000}`.
3. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"short": [-8, -4], "long": [-3, -1], "post": None}`, `GRID =
   [CANDIDATE, {..., "post": [1, 3]}]`; `STRATEGY(params=None, *, size_mult=1.0, train=None)` → `F2MonthEnd(params,
   lots=max(1, round(size_mult)))`; `on_bar` computes k from `src.etl.sessions.trading_days` (rule-generated calendar,
   no data; Lead to confirm with the judge side that a strategy may import `sessions`), keeps its own target, submits the
   difference at 15:57 ET and at the session's first bar; never reads `contract_id`.
4. Tests: golden on a synthetic month (labels, flip at T-4 as one 2-lot order, flat on T, early-close path, expiry-Friday
   path with the Monday catch-up), determinism, B11 roll inside a held window on the engine's synthetic roll fixture.
   Estimated diff ≈ 250 lines.
5. Expected evaluator movement if it were ever run: none to PASS (free test).
