# R2 — Critic — F2 debate 11 (2026-11-15): KILL rules for F2-000011 (committed before any store number)

Read: the R1 card (02f3996), `killed/F2-000003.md` + its R2/R3 and `f2_000003_falsify_out.md`, `killed/F2-000007/8`,
`killed/F3-000011.md` + `f3_000011_calendar.py`, store.md INFRA-A-000014, the judge's D10 code (`top5_gaussian_null`,
read-only), and the F3-000014 Critic's OOS-R² recommendation. No Store call was made.

## (a) Audit of the card (none of this changes the boolean)

1. **The gap is a VIX proxy until shown otherwise.** gap is measured in vol points and both legs scale with the level of
   vol, so a high-VIX meeting has a high gap even with zero FOMC-specific premium. A trailing-median gate on a level-like
   series behaves like F2-000003 G2's trailing-median gate on VIX. K3 is therefore the decisive line. The ratio form
   (gap / ordinary-session vol) is reported only; it may not replace the candidate after the run.
2. **The placebo interval (E2, E3] is not release-free.** After a late-month meeting it holds the first-Friday NFP.
   Before a mid-month meeting, CPI can sit in (s, E2]. R3 reports how many meetings have a CPI/NFP/other scheduled release
   in either interval, and the K1 line without them. Neither enters the boolean.
3. **Era break in the expiry grid** (Fridays before 2016-02-23, Mon/Wed/Fri from 2016, every weekday from 2022). n(s, E2]
   falls from ≈ 4 to ≈ 2 sessions, so the trailing median will lag around 2016 and 2022. Accepted as declared; R3 reports
   the gap series by era.
4. **Sample length versus D6.** The card's zero-padding argument is correct: a scored run is flat for 2024-01..2025-06.
   I adopt its 0.815 line.
5. **The window is F2-000003's G0, and only the decision-day morning carried the drift.** Not a defect (the window is
   fixed by the successor clause); the r_pre / r_dec split is reported for the gated meetings.

## (b) Pre-committed definitions and KILL rules (R3 copies these into the script before the first statistic)

Definitions. Meetings = scheduled FOMC decisions in `macro_events` with d in 2010-06-07..2023-12-29 (ES window). r_w =
ln(es_o{m−1}(d) / es_o{m+1}(d−1)) from F2-000003's `event_table`. G = the card's gap gate (warm-up and unknown → 0).
V = F2-000003's `vix_gate` (VIX(t−2) ≥ its trailing-252-session median). "Eligible" = not in warm-up. NW = Newey–West,
5 lags, on meetings in date order. Samples: W = 2010-06..2023-12, L = 2016-01..2023-12, X = W without 2020.
Stand-in = F2-000003's `stand_in` (1 lot, $11.08 per side, × 0/1/2/3) over every ES session 2010-06-07..2023-12-29.

**K0 (data; failing it is KILL "untestable on owned data").** Gap known on ≥ 80 % of meetings in W and on ≥ 70 % of
meetings before 2016-02-23. Every state read must assert available_ts ≤ the entry fill time and event_time ≤ cutoff.

**K1 (forecast).** KILL if any of:
- (a) gated mean r_w has NW t < 2.0 on W;
- (b) gated mean r_w has NW t < 2.0 on L;
- (c) gated mean r_w has NW t < 2.0 on X;
- (d) in r_w = a + b·G over the eligible meetings in W, NW t(b) < 2.0. This is the gated − ungated difference: the state
  must add to the calendar.

**K2 (beta bound on gated meetings only).** This is F2-000003's `control_series` frame on ES: the same-horizon 24 h
es_c839 return on every NYSE day pair, with roll pairs dropped and the window return substituted on FOMC end days. Only
GATED meetings are dummied; ungated windows keep their return with dummy 0. Regressors: δ·1[gated window] + post-FOMC
(d+1) + Wednesday + even-week (window days excluded), NW(5). KILL if t(δ) < 2.0 on W or on L.

**K3 (the state must beat VIX(t−2)).** KILL if any of:
- (a) **encompassing**: in r_w = a + b_G·G + b_V·V over the eligible meetings in W, NW t(b_G) < 2.0;
- (b) **pre-stated horse race**: the gated mean of G on W ≤ the gated mean of V on the same eligible meetings;
- (c) **OOS R²** (the F3-000014 Critic's recommendation). Expanding-window forecasts for each eligible meeting from the
  25th onward, fitted on earlier eligible meetings only: f_V from r_w on [1, V], f_GV from r_w on [1, G, V]. KILL if
  OOS R²_gain = 1 − Σ(r − f_GV)² / Σ(r − f_V)² ≤ 0.

**K4 (D10, v2.2 adopted 2026-11-15).** On the net-1× stand-in, the active days are the days with nonzero gross or cost.
null = the judge's `top5_gaussian_null` (2000 Gaussian books with the active-day count, mean and sd; seed 0; median top-5
share conditional on a positive total; undefined below 40 active days, where the fixed 25 % applies).
- KILL if top-5 share > max(25 %, 1.5 × null), or if the total is ≤ 0.
- KILL if the fraction of positive years among years with ≥ 60 sessions in the series is < 0.60 (2010..2023 is 14 years,
  so ≥ 9 must be positive).
- The v2.1 fixed verdict (top-5 > 25 %) is REPORTED, not gated (the human's 2026-11-15 decision).

**K5 (D9, Sharpe).** On the net-1× stand-in, with the whole-series rescale to 10 % a year, KILL if any of:
- DD10 > 15 %;
- ES97.5(active) > 3 σ(active) (the 2026-11-12 in-market basis);
- net SR at 1× < 0.815 (D6's 0.773 zero-padded to the 15.07-year judge window);
- net SR at 2× < 0.3, or at 3× ≤ 0.

Reported, not gated: SR at 0× and the straight 0.773 comparison.

**Data-honesty lines (reported, not gated):**
- K1 (a)/(b) excluding the four 2022-H2 meetings (the historicaldata.net 16:15 seam);
- the number of meetings with no SPXW E2/E3 pair before 2016;
- the gap's correlation with VIX(t−2) and with the level of σ3;
- the ratio-form gate's K1 (a);
- the r_pre / r_dec split;
- releases inside the two intervals;
- the C0 / C1 control books on the same sample.

**Verdict rule.** KILL = K0 fails OR any clause of K1–K5 is true. SUBMIT-READY = all clauses false. The payload then
carries the single-change spec and the feature proposal, plus the v2.2-freeze and options-extension notes. REVISE is not
available: budget 1, no GRID, and the constants are pre-registered.

## Provisional vote

KILL expected on K3. The gap in vol points is mostly the vol level, and F2-000003 G2 already used the vol level. If the
gate survives K3, D6 (0.815) and DD10 are the next lines, at roughly even odds by the card's own table.
