# Hypothesis card F2-000006 (final, after debate 6, 2026-11-12)

**Status: KILLED in debate (R3, 0 trials spent; `killed/F2-000006.md`).** Debate record: `debate_2026-11-12_F2-000006.md`
(R1 commit 2b1f71d, R2 rules commit 693e4db, R3 run commit 20c6589). Falsification: `scripts/f2_000006_falsify.py` →
`scripts/f2_000006_falsify_out.md`. No trial_request was sent. The Critic's R2 (c) edits are applied below.

## The 8 fields (docs/07 §3.2)

**hypothesis_id:** F2-000006 — third-Friday SOQ price spike: a two-leg book on the dated ES contracts around every
monthly a.m. SPX option expiration (third Friday, or the preceding NYSE day if a holiday): long 1 lot from the eve's
16:00 ET bar to the 09:30 ET open, short 1 lot from the 09:30 open to the 12:00 open, flat otherwise; no parameter.

**mechanism (PRIMARY only, as audited in R2):** option market-makers and index arbitrageurs carry a.m.-settled SPX/ES
positions into the 09:30 SOQ; in the illiquid overnight period their hedging — and, as the authors' hypothesis, possible
manipulation by holders of expiring positions — pushes S&P 500 prices up ≈ 14 bp from the Thursday close to the Friday
open, and the pressure reverts by noon once the settlement print is fixed; present only since overnight equity trading
became material (2003), only around a.m. settlement (not p.m., not the weekend), stronger on triple-witching days,
visible in order imbalances and in market-maker positions before expiry (Baltussen, Terstegge & Whelan 2024 [S1] §I,
§IV–VI, Tables II–V, VII–VIII). ES 2003–21: +14.30 bp (t 3.54) Thursday close → Friday open, −12.89 bp (t −2.40) open →
close; strategy 27.48 bp/event gross (t 3.94, SR 0.90), 24.19 net (SR 0.80); 0.07 bp on other days (Table V). The
futures counterparty is whoever sells into the overnight pressure and buys the open; the "$4 bn/yr" transfer is the
authors' options-market estimate, context only.

**exact_change (ONE candidate):** `src/strategies/f2_event/strategy.py`, `configs/f2_event.yaml` (instruments = the
dated contracts `ES.F.<E>` of the run window plus the one after `end`, `table: bars_1m`, `strategy_phases [rth, eth]`,
`tradable_phases [rth, eth]`, `max_wait_bars 10`, `history_days 10`, `risk.max_abs_position 8`, `initial_cash
1000000`), tests, `CANDIDATE.yaml` (family F2_event, exposure directional, fits_in_sample false, attribution delta_one,
tail_hedge null, intended_size_mult 1). Event F and contract C(F) = `ES.F.<es_next_expiry(F + 1 day)>` derived from
`src.etl.sessions` (NYSE days, `third_friday`, `es_next_expiry`); the book never holds a contract on its own expiry
date (`futures_daily.settle` is null for ES: an open position at a contract's last bar aborts the run). Fills: BUY 1
C(F) signalled on the eve's 15:58 bar → open of the 16:00 eth bar (20:00 UTC EDT / 21:00 EST); SELL 2 signalled on the
09:28 eth bar → open of the 09:30 RTH bar (13:30 / 14:30 UTC); BUY 1 signalled on the 11:58 bar → 12:00 open (16:00 /
17:00 UTC). Turnover 48 sides/yr/lot, $63 / $126 / $189 per event at 1×/2×/3× ($757 / $1,514 / $2,271 per lot-year).
tail_hedge none (two-sided inside the event; the in-market D9 line is the test). GRID n_configs 3: G0 (noon exit),
G1 (quarterly expirations only), G2 (close exit at the 15:59 open). Diff ≈ 280 lines.

**expected_rubric_move (R1 expectation vs the free test):** R1: D2/D6 pass only at the published 24–27 bp level;
D10 on the line at SR 0.8–0.9; D9 DD a coin flip at k ≈ 19–23. Free test (2010-06..2025-06, 181 events): 2014–25
two-leg mean 7.4 bp (t 1.05), night leg 1.6 bp (t 0.3) vs 1.9 bp control; G0 gross SR 0.39, net 0.22 / 0.05 / −0.13;
DD 32.9 %; ES97.5/σ 3.04 (Fridays) / 3.39 (eve + Friday); top-5 129 % of a $14.4k net; 11/16 years; DSR 0.745. G2:
net 0.31 / 0.16 / 0.01, DD 24.7 %, top-5 95 %. Nothing moves to PASS.

**falsification (Critic R2 (b), commit 693e4db; run by the Lead in R3):** KILL(G0) = mean(2014–25) < 10 bp OR a
wrong-signed leg OR t_δ,night < 2 (2014–25 or 2010–25) OR t(event − 2nd/4th-Friday control) < 2 OR SR_net1 < 0.773 OR
SR_net2 < 0.3 OR SR_net3 ≤ 0 OR DD10 > 15 % OR ES97.5(Fri) > 3 σ OR top-5 > 25 % OR pos_years < 10 OR decay OR DSR <
0.95. Result: G0 9 of 11 true; G1 11 of 11; G2 6 of 11. REVISE clause not met. KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6 (unchanged by this card).

**budget:** 3 proposed; 0 spent; none requested.

**prior_art:** failure library: F2-000005 (overnight drift, cost-killed: here the calendar-conditioned night earns
1.6 bp on 2014–25, no better than the drift it was meant to multiply), F2-000004 (dates-only ETH book: here the key is
the expiry calendar with a published futures number, and the number is gone after 2013), F2-000002 (calendar long =
beta: the long leg here is beta-free, β 0.055, and alpha-free after 2013), F2-000001 (sub-hour ES rule under 10 bp: the
surviving morning reversal is −5.8 bp). Published: [S1] (full text), [S2] Stoll & Whaley 1991 (abstract).

## Verdict

Panel vote (R3): KILL by the pre-committed rule (Proposer's own first line met; Critic KILL; Lead KILL). Cause:
forecast-fails (night leg absent on ES after 2013) + cost-dominated at the measured level + D9-tail + D10-concentration.
See `killed/F2-000006.md`.

## Implementation plan (NOT dispatched; what a SUBMIT would have handed to the Implementer)

1. `CANDIDATE.yaml`: `trial_id: F2-000006`, `family: F2_event`, `strategy: src.strategies.f2_event`, `config:
   configs/f2_event.yaml`, `fits_in_sample: false`, `exposure: directional`, `tail_hedge: null`, `intended_size_mult: 1`,
   `attribution: delta_one`.
2. `configs/f2_event.yaml`: `instruments: [ES.F.2010-09-17, …, ES.F.2025-09-19]` (every dated contract whose front window
   intersects start..end plus the next one; bare names, run-level `table: bars_1m`, `bar_seconds: 60`), `start:
   2010-06-07`, `end: 2025-06-30`, `costs: {path: configs/costs.yaml, version: costs-1.0.0}`, `fill: {model: next_open,
   impact: sqrt_Y1, on_cap: reject, latency_bars: 1, max_wait_bars: 10}`, `risk: {max_abs_position: 8, max_order_qty:
   8}`, `initial_cash: 1000000`, `strategy_phases: [rth, eth]`, `tradable_phases: [rth, eth]`, `history_days: 10`.
3. `src/strategies/f2_event/strategy.py`: `CANDIDATE = {"exit": "noon", "expiries": "all"}`, `GRID = [CANDIDATE,
   {"exit": "noon", "expiries": "quarterly"}, {"exit": "close", "expiries": "all"}]`; `STRATEGY(params=None, *,
   size_mult=1.0, train=None)` → `F2ThirdFriday(params, lots=max(1, round(4 * size_mult)))`; `on_bar` computes (F, eve,
   C(F)) for the current NY date from `sessions` once per session, keeps its own target per instrument, submits
   `Order(C(F), "buy", lots)` on the eve's 15:58 bar, `Order(C(F), "sell", 2·lots)` on the 09:28 bar, `Order(C(F),
   "buy", lots)` on the 11:58 (or 15:57) bar; reconciles against `ctx.position(C(F))` at each session start; never reads
   `futures_daily` or `contract_id`.
4. Tests: golden on a synthetic off-quarterly event, a quarterly event (next contract, no position at the expiring
   contract's last bar), a Thursday expiration, a missing 16:00 bar, the 2-lot reversal, determinism. ≈ 280 lines.
5. Expected evaluator movement if it were ever run: none to PASS (free test).
