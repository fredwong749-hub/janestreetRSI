# Hypothesis card F3-000001 (final, after debate 2026-11-11)

**Status: KILLED in debate (R3, 0 trials spent). No trial_request was sent.**
Debate record: `debate_2026-11-11_F3-000001.md`. Failure entry: `killed/F3-000001.md`. Falsification:
`scripts/f3_000001_falsify.py` → `scripts/f3_000001_falsify_out.md`; Lead pilot `scripts/f3_pilot_carry_ceiling.py`
→ `_out.md`. Shared data plumbing `scripts/f3_lib.py`.

## The 8 fields (docs/07 §3.2; the Proposer's R1 text as audited by the Critic's R2 and the Lead's R3)

**hypothesis_id:** F3-000001

**mechanism (PRIMARY only, at abstract/full-text wording; the Critic's audit applied):** Buyers of index variance pay
a premium: on SPX options 1996–2003 the mean of 100·(RV − SW) is −2.279 (NW t −7.19) and variance buyers "are willing
to suffer a negative average excess return to hedge away upward movements in the index return variance" (Carr & Wu
2009, RFS 22(3) 1311–1341, full text; PRIMARY). VIX futures, ETNs and variance swaps carry "substantial negative
return premia"; constant-maturity one-month VIX futures lose about 30 %/yr over 2006–2013 (Eraker & Wu 2017, JFE
125(1) 72–98, abstract; PRIMARY; the abstract names neither a payer nor costs). Ex-ante VX premiums "fall or stay
flat when ex ante measures of risk rise" and predict ex-post VX returns with a coefficient near one (Cheng 2019, RFS
32(1) 180–227, abstract; PRIMARY). The slope of the VIX futures curve summarises nearly all term-structure
information and predicts VX, variance-swap and straddle excess returns (Johnson 2017, JFQA 52(6); abstract; PRIMARY).
Struck by the Critic as inferences (recorded as background, not mechanism): "VX futures carry the same premium" as
the SPX variance swap, "(gross, pre-cost)" on Eraker–Wu, "hedging demand" as Cheng's wording, "hence the front-ish
contract" from Dew-Becker et al. 2017, and Whaley 2013 (SECONDARY as used). The R3 decile table falsified the
operational claim that the slope ranks the premium at a weekly horizon on 2013–2025.

**exact_change (as proposed in R1):** strategy `src/strategies/f3_carry/`; dated Cboe `VX.F.<expiry>`; target =
nearest contract with ≥ 10 trading days from the fill to expiry; feature `vx_daily_roll` r = (settle − VIX)/trading
days to expiry (Cboe D+1 08:00 CT availability; aligned on the latest common trade date per the Critic); weekly
Friday decision, Monday-open fill; position −N if r > θ else 0, θ ∈ {0, 0.05, 0.10} the single family; feature
`vx_contract_sigma20` (20-day same-contract log-settle sigma); N = floor(0.10·1e6/√252/(σ̂·settle·1000)); config A
naked; config B = A plus a 1:1 long in the next-later contract (the tail-hedge branch); ≈ 560 diff lines; engine
daily-table path (B6 twin, B11 scenario) as an INFRA-B dependency.

**expected_rubric_move (R1 expectation vs what the free test showed):** R1 expected D9 to be the likely failure (it
was: A 21–40 % DD at 10 % vol, skew −2.0 to −2.5; B 140 % because the calendar book's realised vol is 3–5 % and the
rescale multiplies a cost-dominated series), D2 borderline (it was far below: best net 0.00 at $80, 0.09 at $52; B
−1.1), D3/D5/D7 at risk (not reached), D10 at risk (6/13 positive years), D12 computable as an identity (the Critic
ruled the identity tautological; the judge's contract requires an `attribute()` function for a VX book). Not in R1
and decisive: K3, the θ rule subtracts from the unconditional short in 11/13 years.

**falsification (Critic R2 (b), executed by the Lead in R3; thresholds pre-committed before the numbers):** K1 D9 →
FAIL (every B); K2 D2 → FAIL (every book); K3 beta-not-signal → FAIL; K4 D10 → FAIL; K5 D12 share → degenerate
(static-curve carry accrued $3.06 M vs spot −$2.98 M on $0.55 M gross); K6 two-sided → PASS as a Sharpe test (long in
backwardation −0.18 net) but positive in all six stress windows; K7 sizing → PASS. Full table in the debate record.

**cost_version:** costs-1.0.0; `configs/costs.yaml` sha256 c7ccbadc3ce60b25…; ledger label configs@dcd585004f7a1dc6
(would change when config files are added). Costs applied in the stand-in: $80 (rth_open) and $52 (rth_mid) per
contract-side.

**budget:** 3 trials proposed (B at θ = 0, 0.10, 0.05); 0 spent; none requested. Under the judge's contract the three
θ values would have been GRID entries, n_configs = 3 counted into the project-wide N (Critic: 12.1 years support at
most 14 independent trials at SR 0.5).

**prior_art:** docs/knowledge/F1/killed/F1-000001 (delta-one ES scaling; beta, not forecast) and F1-000002 (closure;
dead daily VX-direction pilot, rank IC −0.075, whose contrarian sign = "short vol after spikes" is exactly what the
θ > 0 filter removes). Published: Carr & Wu 2009 (PRIMARY, full text), Eraker & Wu 2017, Cheng 2019, Dew-Becker et
al. 2017, Johnson 2017, Alexander & Korovilas 2012, Bollerslev–Tauchen–Zhou 2009 (PRIMARY abstracts); Simon &
Campasano 2014 and Whaley 2013 (SECONDARY as used: primary copies unreachable on 2026-11-11; CXO's summary says S&C's
hedge was ES at regression ratios ≈ 1, their long trades in backwardation earned more per contract than the shorts,
and unhedged runs had higher profits but lower Sortinos). Claimed difference: VX instrument with a computable premium,
weekly cadence, declared θ, calendar hedge. The calendar hedge had no prior art (Critic).

## Verdict

Panel vote (R3): Proposer KILL (own pre-commitment), Critic KILL (K1–K3), Lead KILL. Cause: D9-tail + cost-dominated
+ the θ filter is "beta minus a filter that subtracts" (anti-selective at a weekly horizon). The unconditional fixed-size
short's ceiling (gross 0.54–0.59, net 0.48–0.50 at $80 on switches only, DD 31–34 % at 10 % vol, skew −1.7 to −2.1)
and the long-in-backwardation overlay are carried to debate 2.

## Implementation plan (for the record; written to the judge's Rubric D player contract, `rubric_d_player_interface.md`)

Had the card survived, the Implementer's single logical change would have been:
1. `CANDIDATE.yaml`: trial_id F3-000001, family F3_carry_vx, strategy `src.strategies.f3_carry`, config
   `configs/f3_carry_calendar.yaml` (engine keys only: instruments = the dated VX contracts in the window, table
   futures_daily, bar_seconds 86400, start 2013-05-20, end 2025-06-27, costs costs-1.0.0, fill next_open sqrt_Y1
   latency_bars 1, risk max_abs_position per contract, initial_cash 1e6, history_days ≥ 60), fits_in_sample false,
   exposure short_vol, tail_hedge {instrument: the next-later VX.F contract, tag: "hedge", rule: "long N in the
   next-later contract whenever the short is on"}, intended_size_mult 1.0, attribution {module:
   src.strategies.f3_carry.attribution, function: attribute}.
2. `src/strategies/f3_carry/strategy.py`: CANDIDATE = {theta: 0.0}; GRID = [{theta: 0.0}, {theta: 0.05}, {theta: 0.10}]
   (n_configs 3); STRATEGY(params=None, *, size_mult=1.0, train=None) returning the engine strategy (train ignored,
   no in-sample fit); every order quantity scaled by size_mult (ceil, ≥ 1); hedge orders tagged "hedge"; naked config
   = same module with tail_hedge null (a second CANDIDATE.yaml, never scored before the hedged one passes D9).
3. `src/strategies/f3_carry/attribution.py`: attribute(result_dir) → implied_paid = Σ over held days of
   (settle − VIX)/days-to-expiry × position × 1000 (static-curve roll-down accrued, from the judge's fills/positions and
   Store.as_of VIX/settle), realized_harvested = −Σ position × 1000 × ΔVIX (spot leg), hedge_cost = Σ PnL of fills
   tagged "hedge", spread_fees = Σ (half_spread + impact + fees + cost_as_cash) of fills, with the curve-reshaping
   remainder folded into realized_harvested so the identity holds to the judge's net within 1 % of gross (the R3
   decomposition shows this remainder is not small: +$0.47 M on $0.55 M gross, so the "implied paid" label would
   have had to be reported with its static-curve caveat).
4. Features registered in `features/registry.yaml` with `available_at_rule` = the Cboe rule (next calendar day 08:00
   America/Chicago, ASSUMED) and the VIX row aligned on the latest common trade date: `vx_daily_roll` (lookback
   864,000 s), `vx_contract_sigma20` (lookback 3,456,000 s; NaN → N = 0).
5. INFRA-B dependencies (blockers before any slot): a B6 twin and a B11 scenario for the daily-table path (dated VX
   orders filling at the next daily open under the Cboe rule; session_phase of a daily open fill; two-order switch;
   the costless SOQ path is never exercised by this rule).
6. D1 prereg payload (verbatim for the Orchestrator): counterparty "buyers of index variance / long-VIX hedgers (Carr &
   Wu 2009; Eraker & Wu 2017; Cheng 2019)", rules = this card's exact_change, cost_version costs-1.0.0, thresholds
   "D v2.1", trial_budget 3, n_configs 3, strategy src.strategies.f3_carry, run_config configs/f3_carry_calendar.yaml.
Estimated diff: strategy 150 + attribution 90 + features 80 + registry 30 + two configs 80 + CANDIDATE.yaml 15 +
tests 250 ≈ 700 lines (the Proposer's 560 omitted the attribution module and CANDIDATE.yaml).
