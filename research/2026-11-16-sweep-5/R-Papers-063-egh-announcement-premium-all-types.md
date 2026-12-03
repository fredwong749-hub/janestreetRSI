note_id: R-Papers-063
claim: Over January 1990 to June 2018 (CRSP value-weighted market, 21 monthly US macro series + FOMC), the "announcement-day premium" is an artefact of selecting announcement types ex post and of the day-of-month calendar. With day-of-month fixed effects, only FOMC remains individually significant (8.6× an average day's excess return). The joint F-test across all 21 types is p = 0.28. The per-type coefficients, in units of the average day's premium, are: retail sales −0.01, CPI −0.64, personal consumption −0.86, PPI 1.66, housing starts 2.19, consumer confidence 1.07, UMich final 0.94 / preliminary −3.85, NAPM/ISM −15.38. All announcement days together carry 13.2 % of the equity premium on 61.6 % of days (geometric, purged). The day-purged Sharpe ratio on all announcement days is 0.011 per day, i.e. Sharpe is the same on announcement and non-announcement days.
source: Ernst, R., Gilbert, T. and Hrdlicka, C., "More than 100% of the equity premium: How much is really earned on macroeconomic announcement days?", working paper 2021-07-31 (AEA 2022 preliminary programme), https://www.aeaweb.org/conference/2022/preliminary/paper/ktNibY2Y : abstract; Table 1 (prior-literature days 1990-2018, 149 %); Table 8 Panel A text p. 26 ("Only the FOMC announcement remains statistically significant", F-test p 0.2804); Table 9 (columns 2 and 7-8); Table 10 (Sharpe ratios); §4.4 pp. 32-33. Retrieved 2026-11-16 (full text). The F2 panel already used this paper in debate 4 (F2-000004 sources [S5]); this note records the per-type numbers that bear on the new calendars.
grade: PRIMARY (unrefereed working paper, full text read).
relevance: F2-000003 (b) "dilute the book: more scheduled events per year (GDP/PCE/PPI/retail/claims/UMich/housing)"; F2-000002 / F2-000007 beta bounds.
usable_as: 证伪证据 (the strongest single source against the dilution route). The release types now added to `macro_events` carry no premium beyond the day-of-month calendar, so adding them to a pre-FOMC book adds days at roughly the all-day Sharpe. That is the beta that F2-000002 (i) and F2-000007 (ii) already killed.

## Consequence for the D10 v2.2 dilution arithmetic (scripts/arithmetic_out.txt)
* The Gaussian-null rule makes D10's top-5 line RELATIVE: line = max(25 %, 1.5 × null).
  * At 60 events/yr on 14 years the null median top-5 share is 0.26 (SR 0.5) / 0.17 (SR 0.8), so the line is ≈ 25 %.
  * At 8-16 events/yr it is 37-55 %.
  * Dilution therefore does not make the v2.2 top-5 line easier; a near-Gaussian book passes it at any event count.
* Dilution only helped under the OLD fixed 25 % line: the annual SR needed falls from 0.93 at 16 events/yr to 0.52 at 60 (14 y).
  * F2-000011 already showed that, under v2.2, top-5 passes (58 % vs 61 %) and the binding lines are D6 (net SR ≥ 0.815) and positive years.
* Adding k zero-premium release events to an 8-meeting FOMC book with per-event Sharpe s gives annual SR = 8s / √(8 + k), assuming equal per-event volatility (DERIVED).
  * Against the FOMC-only 8s / √8, k = 52 (≈ 60 events/yr) multiplies the SR by √(8/60) = 0.37.
  * F2-000011's gated net ≈ 0.78 would fall to ≈ 0.29.
  * The positive-year count improves; D6 gets worse.
