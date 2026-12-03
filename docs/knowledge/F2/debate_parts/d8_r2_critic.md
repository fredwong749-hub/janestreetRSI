# R2 — Critic — F2 debate 8 (2026-11-12): audit of card F2-000008 (post-FOMC monetary momentum, ES, signed by the Bauer–Swanson surprise)

Authored by the F2 Lead in the Critic role (task F2-PANEL-005: no helper agents). Read: R1 (`d8_r1_proposer.md`,
commit 8e70085), the brief, F2 README, killed/F2-000001..7, F1/F3 killed, store.md (`macro_surprises` availability and
vintage caveat), engine.md, judge interface §9 rulings 10–22, [S1] full text. **No return statistic has been computed;
no number below is measured.** The KILL boolean in (b) is committed before any script exists in run form (Red Team P3).

## (a) Rubric items at risk, by number

1. **Beta bound is the whole question, and the raw book is anti-beta.** 79 of 108 surprises are positive, so the book is
   short ES on 73 % of its in-market days in a sample where ES earned ≈ 5.6 bp/day. The Proposer's own arithmetic puts
   the raw SR at ≈ 0.25 even if the published 73 bp/event is fully present: D2 (0.5) and D6 (0.773) fail by
   construction unless the drift is ≈ 2× the published one. The honest mechanism test is [S1] eq. (3) out of sample
   (β1 on D_exp over the 15-day window: differential, so the drift nets out) and the book's α on the ES day return.
   A positive β1 with a failing D2 is a REVISE-to-nothing: there is no sizing or hedge that turns an anti-beta
   two-sided book into a D6 pass without making it the all-long calendar book F2-000007 already killed.
2. **The ZLB era is 42 % of the sample and the paper excluded it on purpose.** 2010–15: 45 meetings, |mps| median
   0.012 (half the pre-2010 median); the signed rule on near-zero surprises is noise with a 73 % short tilt. The
   2016–23 split (63 meetings) is the paper's claim on tradable surprises; it is the decisive era line.
3. **Vintage look-ahead on the sign (B3-type, mild).** `mps` is a principal component whose loadings were re-estimated
   on the full 1988–2023 sample at the 2024-10-11 vintage; the overlap check in store.md shows `mps` differs between
   vintages by up to 0.048 — larger than the window median |mps| 0.0156. The SIGN can flip on small surprises between
   vintages. Required diagnostics: sign(ed4) and sign(ff1) (raw 30-minute changes, vintage-free) and the agreement
   rate of sign(mps) with sign(ed4) in the window; G2 (ff1) is on the grid for this reason. Not a boolean line
   (the live computation of ed1–ed4 is public), but a SUBMIT must register the raw-change rule, not the PCA.
4. **D1 / D8: a SUBMIT cannot be scored on the lockbox.** The series ends 2023-12-13; 2024-01..2025-06 is flat and the
   lockbox period is flat. The judge's D8 would score a zero series. A SUBMIT therefore needs INFRA to extend the
   source (FRBSF vintage or an in-store computation from ED/SOFR and fed-funds futures — DATA.md rule 3) first;
   the free test can still kill or keep the mechanism.
5. **D9.** k ≈ 5–6 lots at the 10 % rescale (two-sided, 46 % in-market); DD ≤ 15 % over 15 years needs SR ≳ 0.8 on
   the rescaled series; the book is flat in 2020-03 (helps) but is in market after 2018-01-31 (02-01..02-22: short
   if mps > 0 — the Volmageddon window is a short-ES window in that case, a gain), after 2022's eight decisions
   (mostly short in a bear year: gains) and after 2020-06..2021 (short into the rally: losses). ES97.5 in-market
   basis: two-sided, ordinary days, expected ≈ 2.5–2.9 σ; gated at 3.0.
6. **D10.** n_active ≈ 1,840 ⇒ Gaussian null ≈ 20–25 % at SR 0.5; calendar years: 2024, 2025 are zero (not positive)
   ⇒ 10 of the 14 live years must be positive for the 60 % line. Reported.
7. **Fill / B11.** Row visible 15:00:00 ET; the 14:59 bar closes 15:00:00 and is processed at 15:00:01 ≥ available_ts
   ⇒ order on bar 14:59 ⇒ fill at the open of bar 15:01 ✓ (`es_o1501`, present on all 108 days; rth_mid phase per
   costs.yaml: 15:01 is inside 10:00–15:30 ✓). Exit: 15:57 bar → 15:59 open ✓. The 2011-04-27 / 12:30 ET press-
   conference meetings also have available_ts 15:00 (the store's max rule) ✓ — the candidate must not enter before
   15:00 on those days; a 13:01 entry would be a look-ahead by the store's own rule.
8. **Controls the Proposer must not be allowed to skip:** (i) sign-shuffle permutation (2,000 draws, seed 0) of the
   mean signed 15-day return; (ii) the +20-day shifted window (days +21..+35: no decision inside, by the ≥ 29-weekday
   spacing) with the same sign; (iii) the ALL-LONG 15-day book (sign +1 after every meeting = F2-000007's week 0–2 on
   the post side) and the ALL-SHORT one: if either unsigned book's net SR ≥ G0's, the sign carries nothing; (iv) the
   sp500_emini-sign placebo (intraday momentum reading); (v) the published close-to-close window (day-0 close → +15).
9. **Decision-day morning overlap with debate 3:** none (entry 15:01 is after the 13:59 morning window). The 15:01 →
   15:59 leg of day 0 is reported separately so the Critic can see whether any "post" drift is the last hour of day 0.
10. **Costs** are not the question ($284/yr vs a published gross of ≈ $8.7k/yr on a $150k lot); the 2×/3× legs are
    D2's level gate again.

## (b) Falsification (Lead, one script on the state panel, Store.as_of only; thresholds pre-committed here)

Definitions. Events E = the 108 scheduled decisions with an `mps` row, 2010-06-23..2023-12-13. For event e on NYSE day
d0: entry fill o1501(d0); r_day0 = ln(c1559(d0)/o1501(d0)); r_win(e) = r_day0 + Σ_{j=1..15} r_es(d0+j) (r_es = the
roll-adjusted settle-to-settle log return of the daily panel, expiry Fridays carried); S(e) = −sign(mps) · r_win(e).
Shifted control: r_shift(e) = Σ_{j=21..35} r_es(d0+j), S_shift = −sign(mps) · r_shift. D_exp = 1{mps < 0}. Eras:
2010–15, 2016–19, 2020–23, 2014–23, 2016–23, 2010–23 (by d0). HAC(5) on daily series; across events (non-overlapping
windows) HAC(1). Books (1 lot, PV 50; entry side $11.08, exit side $14.21, roll legs 2 × $14.21): G0 −sign(mps) all;
G1 −sign(mps) if |mps| ≥ 0.011 else flat; G2 −sign(ff1), flat if ff1 = 0; controls L (+1 every meeting), Sh (−1 every
meeting), P (−sign(sp500_emini)... i.e. +sign: long after a positive 30-minute equity move), O (−sign(mps_orth), flat
when null), E4 (−sign(ed4)). Day-0 PnL = pos · 50 · (c1559(d0) − o1501(d0)); days 1..15 settle-to-settle; the NYSE-day
series runs 2010-06-08..2025-06-30 (zeros after 2023-12 included in SR / DD / years, as the judge would see them).

Tables. (i) **Event table** by era: n, mean r_win for mps > 0 and mps < 0, mean S (bp, HAC t, sd), β1 and β0 of
r_win = β0 + β1 D_exp (robust t), the continuous slope of r_win on mps (bp per 0.01), mean r_day0 signed, the
published close-to-close window, the 5- and 10-day exits, S_shift and the paired t(S − S_shift). (ii) **Permutation**:
2,000 sign shuffles (seed 0) of S on 2010–23 and 2016–23; p = share of |mean| ≥ observed. (iii) **Sign agreement**:
sign(mps) vs sign(ed4), sign(ff1) (and the zero count of ff1), sign(mps_orth); the signed mean under each. (iv)
**Stand-ins** G0/G1/G2/L/Sh/P/O/E4: pooled $/yr, SR gross / net 1×/2×/3×, top-5, positive years (of 16; 2024–25 are
zeros), α and β of the daily PnL/notional on r_es (HAC 5) on 2014–23 and 2010–23. (v) **D9**: k, DD10, ES97.5/σ
in-market, skew, worst 5 dated, stress windows (brief (d) + 2011-08), yearly table. (vi) **D10** observed vs Gaussian
null (400 draws, seed 0). (vii) **DSR** judge formula over G0/G1/G2. (viii) Decay: 2010–15 / 2016–19 / 2020–23 means
of S with HAC 95 % CIs.

**KILL(G0) = ANY of:**
1. mean S(2014–23) < 10 bp per event [cost bound, R1 line 1];
2. β1 on D_exp (r_win, robust t): t < 2.0 on 2010–23 OR t < 2.0 on 2014–23 [S1 eq. (3) out of sample; the beta
   bound in event form];
3. book α (daily net-1× PnL / notional on r_es, HAC 5): t < 2.0 on 2014–23 OR on 2010–23 [family beta bound];
4. permutation p(2010–23) > 0.05;
5. control: paired t(S − S_shift, 2010–23) < 2.0 OR max(SR_net1(L), SR_net1(Sh)) ≥ SR_net1(G0);
6. era: mean S(2016–23) < 30 bp OR HAC t(2016–23) < 2.0 [R1 line 4];
7. SR_net1(G0) < 0.773 [D6];
8. SR_net2 < 0.3 OR SR_net3 ≤ 0 [D2];
9. DD10 > 15 % [D9];
10. ES97.5(active) > 3.0 σ(active) [D9 in-market basis];
11. top-5 share of net 1× > 25 % OR positive years < 10 of 16 [D10];
12. DSR_judge(G0) < 0.95 at N = 3.
Decisive by expectation: lines 2–3 (the mechanism out of sample) and 7 (the anti-beta level). **REVISE** = KILL(G0)
AND some V ∈ {G1, G2} has every clause of KILL(V) false on its own event set and series (lines 1–6 on V's own signed
returns; 7–12 on its book) AND DSR_judge(V) ≥ 0.95; one return to R1. **PASS** = KILL(G0) false ⇒ SUBMIT with the
(c) edits and the D8 blocker escalated first.

## (c) Card audit (to apply on SUBMIT; none affects the boolean)

8 fields present. Mechanism field: "slow incorporation" is the authors' description ✓; who-pays tagged UNVERIFIED ✓.
exact_change: register the sign on the RAW 30-minute change the strategy can compute live (ed4 or ff1), not on the
PCA `mps` whose loadings are a research vintage; `history_days 30` suffices (the row is read on the decision day);
`instruments: [ES.c.0, MPS.FOMC]`; never read `vintage`; never type dates. Tests: golden on a synthetic decision day
(12:30 and 14:00 announcements, both visible 15:00), a window spanning a roll, an expiry Friday inside the window,
the series end (flat after the last row), determinism. The D8 blocker (series end) goes to the Orchestrator as an
`ask` before any trial_request.

## Provisional vote

**KILL unless the run clears the boolean; REVISE only if G1 (|mps| ≥ 0.011) or G2 (ff1) clears every line on its own.**
Expectation: line 2 is the real test and is a coin flip on 108 events (a 73 bp differential with a 15-day return sd of
≈ 4 % needs n ≈ 115 for t ≈ 2 even if fully present); line 7 fails by the anti-beta arithmetic; lines 9 and 11 follow.
