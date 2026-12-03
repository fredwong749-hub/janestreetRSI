# R2 — Critic — F2 debate 6 (2026-11-12): audit of card F2-000006 (third-Friday SOQ spike, two-leg book on dated ES contracts)

Authored by the F2 Lead in the Critic role (task F2-PANEL-004: no helper agents). Read: R1 (`d6_r1_proposer.md`, commit
2b1f71d), the brief incl. the F2-PANEL-004 update, F2 README, killed/F2-000001..5, F1/F3 killed, engine.md (expiry,
multi-table), bars.md, futures.md, judge interface §9, [S1] full text. **No data, engine or evaluator run; no Store
call; no number below is measured** — published, the brief's coverage, or my arithmetic. The KILL boolean in (b) is
committed before the Lead's script exists in any run form (Red Team P3).

## (a) Rubric items at risk, by number

1. **Post-2014 level is undocumented (D2/D6 ladder).** [S1]'s 0.90/0.80 SR is 2003–21 and the authors say the highest
   Sharpe ratios are in the early part of the sample; 2013 and 2016 were losing years. Whole-series SR of a 12-event
   book = √12 · μ_e/σ_e; D6 (HLZ t ≥ 3 at 15.07 years) needs net SR ≥ 0.773 ⇒ μ_e ≥ 0.223 σ_e ≈ **22 bp net per event**
   at σ_e ≈ 100 bp, i.e. ≈ 26 bp gross at 1× ($63 ≈ 4.3 bp). The published full-sample gross is 27.5 with the close
   exit; a noon exit has no published mean. D2 at 1× (≥ 0.5) needs ≈ 14 bp net; 3× (> 0) needs gross > 12.8 bp.
   **The R1 kill line (10 bp gross on 2014–25) is therefore below every D-gate**: a book that just passes it still
   fails D2 at 2× and D6. I add the gate levels as lines.
2. **Beta and the hours asymmetry.** 17.5 h long vs 2.5 h short per event: in lot-hours the book is +15 h long, so the
   "neutral by construction" claim holds only on the dollar PnL if the overnight sd (60 bp) and the morning sd (≈ 50 bp
   for 2.5 h) are what [S1] prints. [S1]'s own regression gives beta −0.32 for the close-exit version (the 6.5 h short
   dominates). The family's beta bound binds on the long leg: δ_night = event night mean − control night mean must
   have HAC t ≥ 2 on 2014–25 AND on 2010–25. Published: 14.3 vs 2.7 bp with sd 60 bp ⇒ at n = 138 (2014–25) the
   expected t is (11.6/60)·√138 ≈ 2.3 if the full-sample effect holds; at n = 181, 2.6. **A halved effect fails the
   line** (t ≈ 1.1) — exactly the F2-000003 situation; the Proposer pre-committed on it.
3. **D10 is structural and the convention matters only for the null, not the observed share.** PnL lives on 12 Fridays
   a year (the eve carries a fill and ≈ 0 PnL), so the top-5 share of net PnL is that of a 181-event series regardless
   of `n_active_days`. For a Gaussian event series with per-event SR 0.26 (annual 0.9) the median top-5 share over 181
   events is ≈ (5·(μ + 1.6σ))/(181 μ) ≈ 5(1 + 1.6/0.26)/181 ≈ **20 %** — passes with little margin; at annual SR 0.6
   (per-event 0.17) it is ≈ 29 %: fails. The reported null uses n = 24/yr (≈ 360 days with half of them zeros), which
   lowers the null's share below the event-level number; the line is the observed 25 %. ≥ 60 % positive years: with
   12 events/yr at per-event SR 0.26, P(year > 0) = Φ(0.9) ≈ 0.82 ⇒ expect 13/16; fine unless the effect has decayed.
4. **D9.** Active-day basis: eve days have zero PnL and inflate the ES97.5/σ ratio if they enter σ_active as zeros
   (ruling 12 counts them: "any fill"). Two bases must be reported: (i) Fridays only (the PnL days), (ii) eve + Friday
   (the judge's). With Gaussian legs the ratio is 2.34 on (i); on (ii) the zeros halve σ² and the ratio rises to
   ≈ 3.3 — **a structural fail on the judge's basis with no fat tail**, the eve-day problem of F2-000004 again. I gate
   on basis (i) and report (ii) for the Orchestrator (judge-side question, not a relaxation). DD at the 10 % rescale:
   k ≈ 19 lots (card); a −3 % event (2020-03-20 was a quarterly expiry inside the Covid window; 2008-type events are
   outside the ES window) is −8.5 %; two consecutive losses ≈ −15 %: DD ≤ 15 % is a coin flip at SR 0.8 and a fail
   below it.
5. **D4 / free choices.** The noon exit is the Proposer's choice from Figure 1 (the published strategy exits at the
   close): G0 and G2 are both legitimate but the candidate is the one without a printed number, so D4 (PBO over the
   grid) will see the candidate/G2 pair as nearly the same series. G1 (quarterly only) is a 4-event/yr book that cannot
   clear D10 (needs SR ≈ 1.8) — it is in the grid as the alternative considered, never a REVISE target unless it
   clears every line on its own series. The contract rule (next contract on quarterlies) is forced by the engine (null
   settle), not a free choice ✓.
6. **Engine / B11 timing.** Eve: signal on the 15:58 RTH bar (visible 15:59:01); the 15:59 bar opened at 15:59:00 <
   15:59:01 so it is not eligible; the 16:00 eth bar is ✓ (the 15:59 → 16:00 gap: on sessions where the 16:00 bar is
   missing, the fill slips to 16:01+; count n_slip). Friday: signal on the 09:28 eth bar (visible 09:29:01) → the 09:29
   bar is ineligible, the 09:30 RTH bar fills ✓ (on a quarterly Friday C(F) has the 09:30 bar ✓; the expiring contract
   does not, which is why it is not traded). Exit: signal 11:58 → 12:00 open ✓. On the 4 Thursday expirations the
   "eve" is Wednesday and F is Thursday; the rule is calendar-derived ✓; ES is closed on Good Friday itself (no NFP
   session in those 4 years — unverified for 2025-04-18; the Lead's coverage counts bars). **Thursday-evening liquidity
   of the next contract on quarterly eves**: by the Thursday before a quarterly expiry most open interest has rolled
   (CME roll convention; unverified claim, not in the mechanism field) — the Lead reports the eve-16:00 volume of C(F)
   on quarterly eves vs the expiring contract as a diagnostic; a fill at open + 1 tick is the same either way.
7. **Costs** at 1×: $63/event = 4.3 bp of the 2014–25 median lot, 9.4 bp of a 2010–13 lot: in 2010–13 the cost alone is
   ≈ the published off-quarterly night. The judge's max(sqrt_Y1, Almgren) at 1–4 lots is < $3/side; the 09:30 bar
   is the most volatile minute and the fill is clipped to [low, high] — the engine's cost is the quote, not the
   realised slippage; the stand-in's open + 1 tick is the brief's convention.
8. **Data.** Returns in [S1] are 5-minute VWAPs; ours are bar opens. The 16:00 → 09:30 window on the dated front
   equals `ES.c.0` on non-quarterly weeks (0 breaks), so the control nights can be taken from the same per-contract
   reads. Nothing new is needed ✓. B3: the strategy reads only `ctx.as_of` bars and the session calendar ✓. A12: no
   feature ✓. A13: 61 s ASSUMED delay ✓.

## (b) Falsification (Lead, one script, Store.as_of only, per-contract reads for the needed dates; thresholds pre-committed here)

Definitions. Events: F = third Friday (or the preceding NYSE day if a holiday), eve = previous NYSE day, 2010-06..2025-06
(181). C(F) = ES.F.<es_next_expiry(F + 1 day)>. Prices from C(F)'s bars: o16_eve = open of the first bar labelled
≥ 16:00 ET on the eve (within [16:00, 16:05], else NaN → n_slip), o0930 = open of the first RTH bar of F labelled in
[09:30, 09:35], o1200 = open of the first bar in [12:00, 12:05], o1559 = open of the 15:59 bar (early close: the last
RTH bar). r_night = ln(o0930/o16_eve), r_morn = ln(o1200/o0930), r_day = ln(o1559/o0930), two-leg G0 = r_night −
r_morn, G2 = r_night − r_day. Controls: the same quantities on (i) every other Thursday→Friday pair (Friday not an
event; contract = the one whose front window contains that Friday) and (ii) the second- and fourth-Friday subset. Eras:
2010-06..2013-12, 2014–18, 2019–25-06; pooled 2014-01..2025-06 and 2010-06..2025-06. HAC(5) t throughout (events do
not overlap; 5 is conservative). Stand-in: 1 lot, PV 50, sides $17.33 (eth, rth_open) / $11.08 (rth_mid) / $14.21
(rth_close), × 1/2/3; daily $ series on all ES sessions (zeros when flat; the eve carries the entry side's cost on F
since the fill follows the eve settlement); SR = mean/sd·√252 on the whole series; D9 whole-series 10 % rescale on
BASE $1 M; ES97.5/σ on basis (i) Fridays and (ii) eve + Friday; top-5 share of net 1× (FAIL if total ≤ 0); positive
calendar years of 16 (2010 H2 and 2025 H1 count); stress windows (brief (d) + the dated events 2011-08-19, 2018-02-16,
2020-03-20, 2022 all, 2024-08-16, 2025-04-17); DSR by the judge formula over the three GRID net-1× series (ρ̄, N_eff,
sample V[SR]); yearly table; quarterly vs off-quarterly split by era; expiring-contract night (eve 16:00 → its 09:29
last print) on quarterlies as a diagnostic; eve-16:00 volume of C(F) vs the expiring contract on quarterly eves.

**KILL(G0) = ANY of:**
1. mean(G0, 2014–25) < 10 bp per event [R1 line 1];
2. mean(r_night, 2014–25) ≤ 0 OR mean(r_morn, 2014–25) ≥ 0 [R1 line 1, sign];
3. t_δ,night(2014–25) < 2.0 OR t_δ,night(2010–25) < 2.0, where δ_night = event night mean − control-(i) night mean of the
   same era (HAC(5) two-sample regression y = μ + δ·1[event]) [beta bound, R1 line 2];
4. t(G0_event − G0_control(ii), 2010–25) < 2.0 [no-mechanism control, R1 line 2];
5. SR_net1×(G0) < 0.773 [D6; subsumes D2 1× and D7];
6. SR_net2× < 0.3 OR SR_net3× ≤ 0 [D2];
7. DD10 > 15 % [D9];
8. ES97.5(Fridays) > 3.0 · σ(Fridays) [D9, basis (i); basis (ii) reported];
9. top-5 share of net 1× > 25 % OR positive years < 10 of 16 [D10];
10. decay: mean(G0, 2019–25) < 0.5 · max(mean(G0, 2010–18), 0) [the [S1] "present until 2021" claim, tested on 2019–25];
11. DSR_judge(G0) < 0.95 at N = 3 (sample V[SR] over the three GRID series; prior-0.5 version reported).
Decisive by expectation: lines 1, 3 and 5 (one bet: that 2014–25 futures kept ≈ 25 bp gross per event).
**REVISE** = KILL(G0) AND some V ∈ {G1, G2} has every clause of KILL(V) false on its own series (G1's lines on its 4
events/yr incl. line 9 and the D10 null at 8 active days/yr; G2 with r_day in place of r_morn) AND DSR_judge(V) ≥ 0.95;
one return to R1. **PASS** = KILL(G0) false ⇒ SUBMIT with the (c) edits. Line 3 on quarterly events only (n ≈ 46) is
reported, not gated (R1 line 3's "monthly-only < 5 bp with t < 1" is gated as part of the REVISE assessment: if it holds,
G1 is the only REVISE target).

## (c) Card audit (to apply on SUBMIT; none affects the boolean)

8 fields present. Mechanism: the "$4 bn/yr transfer" is an options-market estimate — keep it as context, not as "who
pays" on the futures leg (the futures counterparty is whoever sells into the overnight pressure and buys the open);
"possible manipulation" is the authors' hypothesis — tag as such. exposure: `directional` is the honest label (net
long lot-hours); `neutral` only if the Critic's hours objection is answered by the measured PnL beta (|β| ≤ 0.1 on
the Friday PnL vs the ES day return). CANDIDATE.yaml: instruments = the dated contracts the strategy may trade
(all `ES.F.<E>` with E in the run window plus the one after `end`), `table: bars_1m`, `strategy_phases [rth, eth]`,
`tradable_phases [rth, eth]`, `max_wait_bars 10`, `history_days 10`, `risk.max_abs_position 8` (2 × 4 lots during the
reversal), `initial_cash 1000000`. The strategy derives F and C(F) from `src.etl.sessions` (NYSE days, `es_next_expiry`),
never from typed dates; it never reads `futures_daily`. Tests: golden on a synthetic non-quarterly event, a quarterly
event (next contract), a Thursday expiration, a missing 16:00 bar, the reversal order qty, and that no `ES.F` position
exists at any contract's last bar.

## Provisional vote

**KILL unless the run clears the boolean; REVISE to G2 (close exit) only if it clears every clause; G1 is not a
realistic REVISE target (4 events/yr).** Expectation: lines 1–2 plausibly pass (a 14 bp night is large relative to
any post-2014 decay we have seen in this family), line 3 is the coin flip (t ≈ 2.3 expected if the full effect
persists, ≈ 1.1 if halved), line 5 fails unless the morning reversal is also intact after 2014, lines 7–9 depend on
2020-03-20 and the concentration of a 181-event series.
