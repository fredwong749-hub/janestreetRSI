# R2 — Critic — F2 debate 10 (2026-11-15): audit of card F2-000010 (weekly ES timing on the option-implied futures basis)

Authored by the panel worker in the Critic role (task RSI-PANEL-005: no helper agents). Read: R1 (`d10_r1_proposer.md`,
commit 9a25e99), the task card, killed/F2-000009 and debate 9, R-Papers-006, store.md INFRA-A-000006 / -000014, bars.md.
**No number from the store has been computed; nothing below is measured.** The KILL boolean in (b) is committed before
any script exists (Red Team P3). The panel may sharpen the task card's rules, not loosen them; the sharpenings are marked
[S].

## (a) Risks, by rubric line

1. **The option forward removes the common financing premium.** The paper's basis is futures vs (spot, benchmark rate,
   dividend forecast). F_opt is a synthetic futures; box spreads price leverage too (R-Papers-006, CME 2025: box-implied
   convenience yield 0–110 bp, explaining 89 % of roll-cost changes). If futures and synthetic forwards are priced off
   the same dealer balance sheet, b_t = ES − F_opt nets most of the liquidity-demand state out and leaves noise plus
   a venue-specific residual. Expectation: a small state with a low signal-to-noise ratio; the decisive line is K1.
2. **Measurement noise.** ES tick 0.25 pt ≈ 0.6 bp of SPX at 4,000 (1.1 bp at 2,200); SPX quarterly mids carry half
   spreads of ≈ 0.3–1 pt (UNVERIFIED for 2010–13 long-dated quarterlies); the "16:00" OptionsDX snapshot second is
   undocumented and ES moves ≈ 1 pt per minute near the close ⇒ asynchrony error of the order of the state itself. Errors
   in the regressor attenuate b toward 0 (against the card). They cannot manufacture a negative b in the primary
   regression because R starts at the Monday open, not at the measured ES price; they DO manufacture one in the look-ahead
   diagnostic (Friday 16:00 → Friday 16:00 starts at the same ES print: bid-ask / asynchrony bounce) — that diagnostic's
   coefficient is uninterpretable as evidence and is reported for scale only.
3. **Convergence floor.** b → 0 at T mechanically; in b^w units one week of linear convergence is a coefficient of −1
   with zero premium. A negative b between 0 and −1 is not the mechanism (R-Papers-006 usable_as). [S] K1 adds b ≤ −1.
4. **The τ saw-tooth.** b^w = level / τ_w with τ from 15 to ≈ 98 days; the same level reads 6× larger three weeks before
   expiry than three months before. The 52-week z spans four contract cycles, so it is not a regime artefact of one
   contract, but heteroskedasticity across τ is real: HAC(5) covers autocorrelation, not this; the raw-level diagnostic
   is the check. A result that appears only in b^w and not in the level (or the reverse) is reported, not decisive.
5. **Bridge contaminated by the policy rate.** c_t (annualised calendar spread) = (r − q) + premium term structure. r
   moved ≈ 0 → 5.3 % in 2022–23 and was ≈ 0 in 2010–15 and 2020–21: a 52-week z of c_t will be dominated by Fed policy,
   not by liquidity demand. Expectation: the agreement test fails on 2010–2023 (especially 2022). Consequence ruled here
   [S]: **if the bridge fails the agreement test, the 2024-01..2025-06 path is NOT observable, bound (ii) of F2-000009 is
   not met, and the card cannot reach SUBMIT whatever K1 says**; K3 is then evaluated on 2011–2023 only and labelled
   incomplete.
6. **The 2022-H2 seam.** 127 sessions of historicaldata.net 16:15 closing quotes vs the OptionsDX 16:00 snapshot
   elsewhere; R1 matches the ES bar (16:14) but the quote source, the snapshot definition and the strike coverage
   change. A level shift of b inside 2022-H2 would enter the 52-week z for a year. [S] K1 is also run ex-2022-H2; the
   verdict uses the STRICTER outcome (neither including nor excluding the seam may rescue the card).
7. **Print vs quote.** The vendor `close` is the last trade and can be days old (store.md); the forward must use bid/ask
   mids only (R1 ✓). `underlying_close` is the vendor's 16:00 index value (OptionsDX) or the official close (2022-H2
   hdn); it is used only for the band and the bp conversion — reported as a data line, not a test.
8. **Persistence ⇒ regime bet (F2-000009 bound (ii)).** If b is persistently positive (e.g. futures structurally rich vs
   box-financed synthetics), G2 is a near-permanent short ES and G0's trailing z produces multi-month episodes. Episode
   lengths and the 2024 path come first in R3, before any book statistic.
9. **Beta (F1-000001).** G2 short most of the time ⇒ β < 0 in a bull market; α HAC t on daily book PnL is mandatory.
10. **D10 / D4.** Weekly, always in market (G1/G2) ⇒ the Gaussian top-5 null is small (≈ 0.25 SR suffices); G0 is
    in-market about a third of the time. Free choices: window, threshold, unit, roll rule, band, pair count, ES minute;
    the grid holds three; the rest are fixed in R1.
11. **Costs.** ≤ 52 rebalances/yr × $17.33 × 2 sides; the family bound (≥ 10 bp gross per round trip, F2-000005) binds
    only if the rule flips often.

## (b) Falsification (one script, Store.as_of only; thresholds pre-committed here)

Definitions as in R1 (week = last NYSE session of the calendar week with a valid forward; T, b^w, z52, G0/G1/G2, bridge).
R_{w+1} = ln(ES.F.<T_w> open at the first RTH bar of the session after the state session) → the same contract's open at
the first RTH bar after the NEXT state session (one held week). Regressions OLS with Newey–West (Bartlett, 5 lags) t on
the weekly series; eras by state date: 2014–2023 (decisive), 2010–2023, 2018–2023.

**Order of evaluation (cheapest first).** K0 → K1. **K2–K5 (the books) are computed only if K1 passes**; whatever K1
says, R3 reports the state's coverage, distribution, persistence, the G0 episode lengths, the bridge agreement and the
2023–2025 position path (bound (ii) asks for them before any return statistic).

**K0 (gate) =** share of 2014–2023 weeks with a valid forward (≥ 4 two-sided pairs within ±2 % of F0, DF in [0.85, 1.02])
AND the ES bar at 15:59 (16:14 in 2022-H2) present < 0.80 ⇒ verdict NOT TESTABLE on this data (no mechanism verdict;
recorded as a data finding, not a KILL).

**KILL = K1 true, OR (K1 false AND any of K2–K5 true for G0 with no REVISE).**

**K1 (the clause line; state-level, applies to every grid member) = ANY of:**
- K1-a: b(b^w → R_{w+1}, 2014–2023) ≥ 0 OR its HAC t > −2.0;
- K1-b: the lag-1-week signal NOT distinguishable on 2014–2023: in R_{w+1} = a + b·x_w + c·x_{w−1}, NEITHER t(b − c) ≤ −2.0
  NOR t(b | c) ≤ −2.0 (the brief's "t(b − b_lag) ≥ 2 or the joint test", signed in the paper's direction);
- K1-c [S]: b(2014–2023) > −1.0 (convergence floor; a convergence-only coefficient is not the mechanism);
- K1-d [S]: b(2018–2023) ≥ 0 (post-paper sign);
- K1-e [S]: K1-a..d evaluated ex-2022-H2 as well; K1 is true if it is true in EITHER version.
Diagnostics (not decisive): 2010–2023; raw level; z52 as regressor; F_opt next-week return on b^w; look-ahead and
contemporaneous variants.

**K2 (G0 book, costs-1.3.0, 1 lot, $17.33 per side, roll legs) = ANY of:** net-1× mean ≤ 0 on 2011–2023; gross per round
trip < 10 bp of the median lot notional on 2014–2023; SR_net1 < 0.773 (D6); SR_net2 < 0.3; DSR (judge formula, N = 3)
< 0.95.

**K3 (D9) = ANY of:** DD at the 10 % rescale > 15 % on 2011-01..2025-06 (bridge positions from 2024-01 if the bridge
passed; otherwise K3 is "incomplete" and SUBMIT is barred, (a) 5); ES97.5(active) > 3.0 σ(active).

**K4 (D10) = ANY of:** top-5 days > 25 % of the net-1× total; positive years < 2/3 of years.

**K5 (beta) =** α (daily net-1× PnL / notional on the ES day return, HAC 5) t < 2.0 on 2014–2023.

**Bridge acceptance (pre-committed, 2011–2023 weekly):** corr(bridge-z52, basis-z52) ≥ 0.50 AND sign agreement of the G0
positions on weeks where either is non-zero ≥ 0.70 AND sign agreement of the G1 positions ≥ 0.70. Otherwise the bridge is
rejected (consequence in (a) 5).

**Data-honesty lines (reported, not KILL lines):** b^w and the raw level in 2022-H2 vs 2022-H1 and 2023-H1 (seam jump);
the share of weeks using the ES fallback minute; the share of state sessions not on Friday; the 35 missing OptionsDX
sessions hit; the spread of the forward regression (residual sd, DF distribution); `close` never read.

**REVISE =** K1 false AND G0 fails K2–K5 AND G1 or G2 clears K2–K5 on its own with DSR ≥ 0.95 (one return to R1).
**SUBMIT =** K0 passes, K1 false, G0 clears K2–K5, and the bridge passed (the 2024 path is shown).

## (c) Card audit (none affects the boolean)

8 fields present; the mapping caveat (option forward ≠ benchmark-rate value) is in the mechanism field ✓; the
convergence floor is stated ✓; G1/G2 definitions are the Proposer's ruling (G1 = Eq. 20, G2 = raw level) ✓. On SUBMIT the
card must add: the forward helper as a registered pure feature (`features/registry.yaml`, A12) with its own
availability rule; the 2022-H2 16:15 source handled explicitly; a test that the Friday options row is invisible at the
Friday close.

## Provisional vote

**KILL unless the run clears K1.** Expectation: K1-a fails (small, noisy residual state after the option forward nets
out the common premium; |t| < 2), K1-c fails even if the sign is right (convergence-size coefficient), and the bridge
fails the agreement test (policy-rate contamination), so the 2024 path is not observable from the store.
