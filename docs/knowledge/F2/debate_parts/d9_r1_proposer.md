# R1 — Proposer statement — F2 debate 9 (2026-11-12): card F2-000009, weekly ES timing on CFTC dealer net-positioning extremes

Authored by the F2 Lead in the Proposer role (task F2-PANEL-005: no helper agents). Read: panel brief, F2 README,
killed/F2-000001..7, F1/F3 killed, docs/infra/store.md "INFRA-A-000007" (`positioning_weekly`: Tuesday positions
visible only from the Friday 15:30 ET release, later after federal holidays and the 2013 / 2018–19 shutdown backlogs),
engine.md, judge interface §9, docs/07 §3, R-Papers-006, R-Costs-001. Primary source [S1] read in full text (NBER WP
26773, 96 pages, pypdf extraction 2026-11-12). **No return statistic is in this statement**; coverage facts from
`scripts/f2_state_panel.py` → `f2_state_panel_coverage_out.txt`.

## 0. Verification of the Researcher's pre-screen (R-Papers-006) against the full text — one correction

1. Mechanism [S1 §1, §3]: futures dealers meet end-user demand for index exposure, hedge in the spot market and face
   holding (balance-sheet) costs that scale with their aggregate inventory; the futures–spot basis prices those costs,
   and because liquidity providers in the spot market must be compensated, "the basis negatively predicts subsequent
   futures returns and spot returns (with the same sign)" (Prediction 3). **Corollary (the positioning version):
   "Dealers futures positions positively predict subsequent futures returns and spot returns, and customer futures
   positions negatively predict"** [S1 p. 11]. Who pays: end-users demanding futures exposure (institutional / asset
   managers and hedge funds), through the basis, to dealers and to the spot liquidity providers [S1 §1, §3].
2. Positioning evidence [S1 Table 3, Table 5 Panel B; CFTC Traders in Financial Futures, weekly]: a one-sd rise in
   dealer net positioning lowers the basis by 28.9 bp (t −3.74; 10 bp with fixed effects); next-week returns on the
   US indices: **dealer +6.11 bp per sd (t 3.52) in futures, +5.66 (3.48) in spot; hedge funds −6.72 (−3.45) / −6.50
   (−3.30); institutional −3.59 (−1.72) / −3.24 (−1.58); other +1.93 (1.17)** — "the average weekly futures return for
   US indices is about 20 bps". **Correction to R-Papers-006**: the dealer coefficient is POSITIVE (the note's "a one-sd
   rise in dealer net positioning ⇒ −15 bp" is wrong in sign and magnitude); the negative coefficient belongs to hedge
   funds. **Caveat the Proposer states up front:** Table 5 Panel B is a panel of the US indices only (2,879 index-weeks)
   with *time and entity fixed effects*, so it identifies within-week differences across US indices, not the
   time-series timing of the market; the paper's time-series timing evidence is on the BASIS (Eq. 20: short an index
   whose basis is above its own expanding mean, long below; SR 0.68 in futures across 18 indices 2000–2017, monthly
   0.39; lagging the signal one week drops the SR to 0.29, two weeks 0.39 [S1 §4.2–4.3, Figure 3]). The positioning
   rule is therefore the model's corollary applied in the time series, with the published cross-index sign.
3. The basis itself needs a risk-free rate and expected dividends (not in the store; R-Papers-006); the ES calendar
   spread reduced form is a separate card (R-Papers-010 territory). This card is the positioning reduced form the task
   asked for.

## 1. The card (candidate; GRID below)

**hypothesis_id:** F2-000009 — weekly ES timing on dealer net-positioning extremes: s_t = (dealer long − dealer short)
/ open interest of the latest CFTC.ES (E-mini S&P 500, TFF futures-only) report visible at time t; z_t = (s_t −
mean) / sd over the 104 reports visible before it; position for the week after a release = +1 ES.c.0 (4 lots at
`STRATEGY()` default) if z_t ≥ +1 (dealers unusually net long = end-users unusually net short), −1 if z_t ≤ −1, flat
otherwise; held from the release day's close to the next release day's close.

**mechanism (PRIMARY only):** futures dealers take the other side of end-user futures demand, hedge in spot and bear
balance-sheet costs that rise with their inventory; the compensation is a liquidity premium that shows up as negative
return predictability of the basis and, by the paper's corollary, positive predictability of dealer net positions:
+6.1 bp per sd next week in US index futures (t 3.52) [S1 Table 5 Panel B], with hedge-fund positions carrying the
mirror sign (−6.7 bp, t −3.45); dealer positions co-move negatively with the basis (t −3.74) [S1 Table 3]; the basis
timing strategy earns SR 0.68 (futures, 18 indices, 2000–2017) [S1 Table 6]. Who pays: end-users demanding index
exposure through futures. Identification caveat as in §0.2 (cross-index fixed effects).

**exact_change (ONE candidate):**
- *Signal.* On each RTH bar the strategy reads `ctx.as_of(["CFTC.ES"], [dealer long, dealer short, open interest],
  table="positioning_weekly", lookback=800 d)`; the newest row arrives at 15:30 ET on the release day (Friday, or the
  Monday after a federal holiday, or the backlog date). The 104-report trailing mean and sd use only rows visible at
  that time (first signal 2008-06; the ES window 2010-06..2025-06 is fully covered: 787 releases, 771 on NYSE days,
  the 16 others — Good Fridays — become usable at the next session). Only `available_ts` governs visibility; the
  Tuesday `event_time` is never used for timing.
- *Fill.* Signal on the 15:57 bar of the release day → **15:59 open** (rth_close); the position is held settle-to-settle
  to the next release day's 15:59 fill (≈ 5 NYSE days; longer across holidays / backlogs). On the 70 release days
  that are quarterly expiry Fridays (ES.c.0 has no RTH bars) the fill lands on the Monday. Positions held across the
  vendor roll pay two roll legs.
- *Turnover and cost (costs-1.0.0):* G0 changes state only when z crosses ±1 (positioning is persistent: [S1 §1
  "persistence of bases and dealer net positions … on the order of weeks to months"); expected ≈ 10–20 sides/yr ⇒
  ≤ $285/yr + ≈ 2 held rolls ($57) ⇒ **< 0.25 % of a 2014–25 median lot per year**; the fixed round trip ($28.42,
  ≈ 2 bp) against an expected weekly move of ≈ 40 bp is 5 %. The per-round-trip edge line (≥ 10 bp on 2014+ futures)
  is binding by the paper's own number: 6.1 bp per sd-week ⇒ ≈ 9 bp per week at |z| = 1.5, and a state held 3 weeks
  earns ≈ 27 bp per round trip — the R1 cost line is therefore "≥ 10 bp per round trip on 2014–25".
- *Activity:* |z| ≥ 1 ≈ 32 % of weeks under normality (reported) ⇒ ≈ 80 in-market days/yr; G1 100 %.
- *tail_hedge:* none (two-sided state book). *exposure* `directional`; *attribution* `delta_one`;
  `intended_size_mult` 1; `fits_in_sample` false (window 104 and threshold 1 are registered constants, not fitted:
  104 = two years of weekly reports, the paper's "weeks to months" persistence; 1 sd = the paper's unit).
- *GRID (n_configs 3):* **G0** = the candidate (dealer, |z| ≥ 1); **G1** = always-in sign(z) on the dealer series
  (the Eq. 20 form applied to positioning); **G2** = leveraged-fund net/OI with the sign reversed (short ES when hedge
  funds are unusually net long, |z| ≥ 1; the paper's strongest negative coefficient). Diagnostics (not on the grid):
  asset-manager net/OI (sign reversed; the weakest published coefficient), CFTC.ES_CONS (from 2010-06, 104-week
  warm-up ⇒ 2012-06), a 52-week window, the **4-week-lagged signal** (the task's no-mechanism control), the
  same-week Tuesday-position "look-ahead" version (what a backtest that ignored the Friday release would see;
  reported only to size the availability rule, never a candidate).
  Diff estimate ≈ 200 lines (`src/strategies/f2_state/`, `configs/f2_state.yaml`, tests, CANDIDATE.yaml).

**expected_rubric_move:** D2/D6 at the published level: 6.1 bp per sd-week on active weeks (|z| ≥ 1, mean |z| ≈ 1.5)
⇒ ≈ 9 bp/week ≈ 4.7 %/yr on the active third of the year, i.e. ≈ 1.5 %/yr of a lot against a ≈ 7 %/yr vol of a
one-third-time ES book ⇒ **SR ≈ 0.2–0.3 if the published cross-index coefficient is also the time-series one**; D6
(0.773) needs ≈ 3× the published effect. D9: at the 10 % rescale k ≈ 10 lots (one-third-time book), DD ≤ 15 % needs
a high hit rate; the 2024–25 regime is the risk (dealer net/OI −0.32 in 2024–25 vs a −0.14 long-run mean ⇒ z strongly
negative ⇒ the book is SHORT ES through the 2024 rally and 2025-04: R-Papers-006's warning now has the sign the paper
gives it). D10: ≈ 1,200 active days ⇒ Gaussian null ≈ 20–25 % at SR 0.5; years positive need 10/16. Data: published
sample 2000–2017; 2018–25 is out of sample and is reported as its own era with 2010–17.

**falsification:** Critic's R2 (b). Proposer's own pre-commitments (any one ⇒ KILL):
1. **Predictive sign:** the HAC(5) coefficient of the next-week ES return on z_t (dealer, visible at the release) is
   not positive with t ≥ 2 on 2014–25 AND on 2010–25 ⇒ KILL (the published sign, time-series version).
2. **Lag control:** the 4-week-lagged signal's coefficient is within one HAC standard error of the current one (t of the
   difference < 2) ⇒ the "timing" is a slow state, not a weekly mechanism ⇒ KILL.
3. **Cost bound:** G0's gross edge per round trip < 10 bp of notional on 2014–25 ⇒ KILL.
4. **Beta bound:** G0's daily PnL on the ES day return: α HAC t < 2 on 2014–25 or 2010–25 ⇒ KILL.
5. **Era:** the 2018–25 coefficient has the wrong sign ⇒ KILL (out-of-sample decay).
6. D9 DD at the 10 % rescale > 15 % ⇒ KILL.

**cost_version:** costs-1.0.0; ledger label configs@dcd585004f7a1dc6.

**budget:** 3 (default); 0 spent; none requested.

**prior_art:** failure library: F2-000002 (month-end calendar; its reopen clause asked for "a sourced flow series" —
CFTC positioning is one, and the rule is a state, not a calendar); F2-000005 (clock windows; the kill demanded a
state signal with ≥ 10 bp per round trip on 2014+ futures — line 3 here); F2-000007 (calendar on/off long-ES book
fails D9: this book is two-sided and flat two-thirds of the time); F1-000001 (constant long ES = beta: line 4); F3
VX books: a CFTC.VX version of this rule is NOT proposed — a weekly VX rule pays ≈ 100 bp of notional per round trip
(R-Costs-001) and belongs to F3's failure constraints, so CFTC.VX stays a diagnostic series for F3, not an F2 card.
Nearest alive: none. Published: [S1] (full text).

## 2. Coverage facts (from `f2_state_panel_coverage_out.txt`, no PnL)

CFTC.ES 994 reports 2006-06-13..2025-06-24, all released 15:30 ET: 923 Fridays, 71 Mondays (holiday weeks and the two
shutdown backlogs, max delay 81.8 days); 787 reports with as-of dates in 2010-06..2025-06, 771 released on NYSE days,
701 with a 15:31 ES RTH bar (the rest are expiry Fridays); 0 releases on early-close days; dealer net/OI mean −0.143,
sd 0.114, range −0.444..+0.158; asset managers +0.261 (sd 0.095); leveraged funds −0.106 (sd 0.053). Availability
self-test: the 2012-05-01 report is invisible at Wednesday 16:00 ET (the accessor returns 2012-04-24) and visible at
its Friday 15:30 ET release.

## Sources

- [S1] Hazelkorn, Moskowitz & Vasudevan, "Beyond Basis Basics: Liquidity Demand and Deviations from the Law of One Price", NBER WP 26773 (JF 78(1), 2023), https://www.nber.org/system/files/working_papers/w26773/w26773.pdf (full text, 96 pp.). PRIMARY. §1, §3 (Predictions 1–3 and corollaries), Table 3, Table 5 Panels A–B, §4.2 Eq. (20), §4.3 Table 6, Figure 3.
- R-Papers-006, R-Costs-001 (research notes); docs/infra/store.md (`positioning_weekly` release rule); judge interface §9.
