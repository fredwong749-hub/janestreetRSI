# R2 — Critic — F2 debate 9 (2026-11-12): audit of card F2-000009 (weekly ES timing on CFTC dealer net-positioning extremes)

Authored by the F2 Lead in the Critic role (task F2-PANEL-005: no helper agents). Read: R1 (`d9_r1_proposer.md`,
commit 8e70085), the brief, F2 README, killed/F2-000001..7, F1/F3 killed, store.md (`positioning_weekly` release
rule), engine.md, judge interface §9, [S1] full text. **No return statistic has been computed; no number below is
measured.** The KILL boolean in (b) is committed before any script exists in run form (Red Team P3).

## (a) Rubric items at risk, by number

1. **The published coefficient is not a time-series coefficient.** [S1] Table 5 Panel B carries time AND entity fixed
   effects on the US indices (2,879 index-weeks): +6.1 bp per sd of dealer positioning is identified from the
   cross-section of US indices within a week (ES vs Nasdaq vs Dow vs Russell), with the common market week absorbed.
   The time-series version of the claim — dealer positioning in the S&P 500 contract times the S&P 500 — is the model's
   corollary, untested in the paper for a single index. The paper's own time-series evidence (Eq. 20, SR 0.68) is on
   the basis across 18 indices, and the Internet Appendix figure cited in the text shows the basis sign holds in 14 of
   18 indices individually. Expectation: the single-index positioning coefficient has t well below 2 (the Proposer's
   SR arithmetic of 0.2–0.3 assumes the published size carries over, which is the optimistic case).
2. **Persistence turns a "weekly timing" rule into a multi-month state bet.** Dealer net/OI is a slow series (the
   authors: "weeks to months"); a 104-week trailing z stays beyond ±1 for long runs, so G0 is a few long episodes per
   decade, not 50 weekly bets. The 4-week-lagged control is designed to show exactly this: if z_{k−4} predicts next
   week's return as well as z_k, the rule is not timing anything at the weekly horizon and the D10 / D9 properties are
   those of a handful of directional episodes. The decisive mechanism line is t(b − b_lag4).
3. **Secular drift of the state.** Dealer net/OI fell from ≈ −0.11 (2010) to −0.32 (2024–25) while asset managers rose
   to +0.44: the trailing z is persistently negative in 2024–25 ⇒ G0 is short ES through 2024 and 2025-04 (then flat
   or short into the rebound). D9's DD ≤ 15 % at the 10 % rescale (k ≈ 10 lots for a one-third-time book) is the
   expected killer in the 2018–25 era; the 2010–17 era (the published sample) is where any sign should appear.
4. **Beta bound.** A two-sided state book has no structural beta, but if the state spends more time at z ≤ −1 than at
   z ≥ +1 (a downward-drifting series against a trailing mean does), the book is net short in a bull market: α on the
   ES day return (HAC t ≥ 2 on 2014–25 and 2010–25) is mandatory; the predictive regression (line 1) nets the drift out
   through its intercept.
5. **Free choices / D4.** Window (104 vs 52 vs expanding as in Eq. 20), threshold (1 sd vs always-in), normalisation
   (net/OI vs raw contracts vs the paper's standardised net position), contract (CFTC.ES vs ES_CONS), group (dealer /
   leveraged / asset manager). The grid holds three; the diagnostics report the rest so the Lead can see whether the
   candidate is the best of a flat family (straw-man check, ruling 17). None of the diagnostics can rescue the card:
   REVISE needs a grid member to clear every line.
6. **Availability (B3, the point of the table).** Only `avail_ts` ≤ the signal time may be used; the Tuesday position
   is 3 days stale at the Friday release and the engine's `ctx.as_of` enforces it. The script must (i) take the latest
   row by avail_ts for each release-day close, (ii) build the trailing window from rows visible at that time, and
   (iii) report the LOOK-AHEAD variant (Tuesday as-of used on the Tuesday close) as a diagnostic only, to size what a
   careless backtest would have claimed. Delayed releases (71 Mondays, the two shutdown backlogs with up to 81.8 days of
   staleness) are handled by avail_ts automatically; during the backlogs the state is stale and the book keeps its last
   position (the rule as written) — reported.
7. **Fill / B11.** Release 15:30:00 ET; the 15:29 bar is processed at 15:30:01 ⇒ the earliest fill is the 15:31 open
   (rth_close phase from 15:30 ✓); the card uses the 15:57 → 15:59 fill (conservative, 28 minutes later; same cost
   phase). On the 70 release days that are quarterly expiry Fridays (no ES.c.0 RTH bars) the fill lands on the
   Monday ✓ (stand-in carry). Good-Friday releases (16) become usable at the next session ✓.
8. **D10.** G0 ≈ 1,200 active days ⇒ Gaussian null ≈ 20–25 % at SR 0.5; G1 full-time, non-binding; years 10/16.
9. **Costs** are not the question at this turnover; the per-round-trip edge line (≥ 10 bp of notional on 2014–25)
   is the family's F2-000005 bound and is reported per state episode (gross $ per round trip / notional).
10. **VX.** Not on the card ✓ (R-Costs-001); CFTC.VX stays an F3 diagnostic.

## (b) Falsification (Lead, one script on the state panel, Store.as_of only; thresholds pre-committed here)

Definitions. Releases k = CFTC.ES rows with as-of dates in 2008-06..2025-06, indexed by avail_ts a_k; signal day
D_k = the first NYSE day with a 15:59 close at or after a_k (the release day itself when a_k ≤ 15:30 ET of a NYSE day).
State s_k = dealer_net_oi of row k; z_k = (s_k − mean_{104 prior visible rows}) / sd_{104}; defined once 104 rows are
visible. Weekly forward return R_k = Σ r_es over NYSE days D_k+1 .. D_{k+1} (the week the book holds; roll-adjusted
settle-to-settle, expiry Fridays carried). Regressions (HAC 5 on the release series): R_k = a + b z_k; R_k = a + b z_k
+ b4 z_{k−4} (difference test on b − b4); eras by D_k: 2010–17, 2018–25, 2014–25, 2010–25. Books (1 lot, PV 50, sides
$14.21, roll legs 2 × $14.21; pos(d) = the state as of the previous NYSE day's close): G0 = +1 if z ≥ 1, −1 if z ≤ −1,
else 0; G1 = sign(z); G2 = −(+1 if z_lev ≥ 1, −1 if z_lev ≤ −1) on lev_money_net_oi; controls: LAG4 = G0 on z_{k−4};
AM = G0 on asset_mgr_net_oi with the sign reversed; LA = G0 using the Tuesday as-of date as the signal day (look-ahead,
diagnostic only); W52 = G0 with a 52-week window; EXP = G1 with the expanding mean (Eq. 20 form); CONS = G0 on
CFTC.ES_CONS. Daily NYSE series 2010-06-08..2025-06-30.

Tables. (i) **Predictive regressions** by era for dealer / lev / asset-manager z: b (bp per sd), HAC t, n, plus the
joint z & z_lag4 regression with t(b − b4), and the look-ahead variant's b. (ii) **Conditional means**: mean sign(z)·R
on |z| ≥ 1 weeks and on all weeks, by era, with HAC t; share of weeks with |z| ≥ 1; mean |z| when active; number of
state episodes and mean episode length. (iii) **Stand-ins** for all books: pooled $/yr, sides/yr, round trips/yr,
gross $ per round trip and in bp of notional (2014–25 and 2010–25), SR gross / net 1×/2×/3×, top-5, positive years;
α, β of daily PnL/notional on r_es (HAC 5) on 2014–25 and 2010–25. (iv) **D9**: k, DD10, ES97.5/σ in-market, skew,
worst 5 dated, stress windows (brief (d) + 2011-08), yearly table, the 2024-01..2025-06 position path. (v) **D10**
observed vs Gaussian null (400 draws, seed 0). (vi) **DSR** judge formula over G0/G1/G2. (vii) **Availability
accounting**: median staleness of the state at the signal (days from as-of to D_k), rows used during the backlogs,
and the self-test that no row is used before its avail_ts (assert in code).

**KILL(G0) = ANY of:**
1. b(dealer z, 2014–25) ≤ 0 OR t < 2.0, OR b(2010–25) ≤ 0 OR t < 2.0 [published sign, time-series form; R1 line 1];
2. t(b − b4, 2010–25) < 2.0 [4-week-lag control; R1 line 2];
3. gross $ per round trip of G0 on 2014–25 < 10 bp of the median lot notional [F2-000005 bound; R1 line 3];
4. book α (daily net-1× PnL / notional on r_es, HAC 5): t < 2.0 on 2014–25 OR on 2010–25 [beta bound];
5. b(dealer z, 2018–25) ≤ 0 [out-of-sample sign; R1 line 5];
6. SR_net1(G0) < 0.773 [D6];
7. SR_net2 < 0.3 OR SR_net3 ≤ 0 [D2];
8. DD10 > 15 % [D9];
9. ES97.5(active) > 3.0 σ(active) [D9 in-market basis];
10. top-5 share of net 1× > 25 % OR positive years < 10 of 16 [D10];
11. DSR_judge(G0) < 0.95 at N = 3.
Decisive by expectation: lines 1–2 (single-index coefficient; persistence) and 8 (the 2024–25 short episode).
**REVISE** = KILL(G0) AND some V ∈ {G1 (lines 1–2 on the same dealer b; its own book for 3–11), G2 (lines 1–2 on the
lev-fund z with the reversed sign, i.e. b < 0 with |t| ≥ 2; its own book)} has every clause false AND DSR_judge(V)
≥ 0.95; one return to R1. **PASS** = KILL(G0) false ⇒ SUBMIT with the (c) edits.

## (c) Card audit (to apply on SUBMIT; none affects the boolean)

8 fields present; the identification caveat is in the mechanism field ✓ (keep it). exact_change: the state must be
computed from the rows returned by `ctx.as_of(..., table="positioning_weekly")` at the bar's time — never from a
precomputed series; `lookback` must cover 104 reports plus the longest backlog (≥ 2 years + 82 days ⇒ 850 d);
`instruments: [ES.c.0, CFTC.ES]`; the registered feature `cftc_dealer_net_es` (A12) may be reused for the raw net
position but the z-score must be in the strategy (no fitted parameter). Tests: golden on a synthetic release
schedule (Friday, holiday-Monday, backlog), the Tuesday-row-invisible-on-Wednesday assertion at the strategy level,
an expiry-Friday release, a held roll, determinism.

## Provisional vote

**KILL unless the run clears the boolean; REVISE only if G1 or G2 clears every line on its own.** Expectation: line 1
fails on the single-index series (t ≈ 1 at best), line 2 fails because the state is persistent, line 8 fails on the
2024–25 short episode; the look-ahead diagnostic will show a larger (still insignificant) coefficient, which is the
table's point.
