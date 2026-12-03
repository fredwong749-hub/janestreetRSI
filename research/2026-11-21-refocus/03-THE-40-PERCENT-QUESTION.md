# 03 — The 40 % question (2026-11-21)

Owner's goal (docs/decisions/2026-11-20-owner-goal-40pct.md): 40 % PnL per year on deployed capital. This note gives the
arithmetic, what the shortlist can plausibly deliver, and a realistic target range. Pure arithmetic; no data read.
Script: `scripts/dd_arith.py` → `scripts/dd_arith_out.txt` (4,000 Gaussian paths of 15 years per cell, plus a
short-vol mixture with two 8-sigma crash days a year, skew ≈ −4; drawdowns in units of starting capital at constant
dollar risk, so values above 100 % mean the account is gone).

## 1. What 40 %/yr requires

| vol target | net Sharpe needed for 40 %/yr | median 15-y max DD at that Sharpe (Gaussian) | p95 max DD | comment |
|---|---|---|---|---|
| 10 % | **4.0** | 7 % | 11 % | three times the top of the docs' credible band (0.8-1.5); above the D13 "too good" trigger (SR ≥ 3); Medallion's audited record is ≈ 2 (docs/03 §0) |
| 15 % | 2.7 | ≈ 10 % | ≈ 15 % | still above anything in the volatility literature net of costs |
| 20 % | 2.0 | 24 % | 37 % | the best single short-vol lines in the record are gross 1.2, net 0.3-0.5 |
| 30 % | 1.33 | ≈ 40 % | ≈ 65 % | |
| 40 % | 1.0 | 74 % | 124 % | i.e. ruin is the median outcome over 15 years |

Two facts frame every row:

1. **Net Sharpe above ≈ 1 is not available from any family in the record.** The best recorded gross line is P1 at 1.22
   (t 3.83) before costs; the best net lines are 0.76 (gated pre-FOMC ES, 4 gated meetings a year) and 0.47 (naked
   short VX, DD 34 %). Published net figures for the families: PUT 0.65, VX carry 0.5-0.8 with timing, Van Tassel RV
   ≈ 0.5, straddle/variance strategies "attractive if properly designed" with crisis losses of several months' premium.
2. **Drawdown scales with vol, Sharpe does not.** Leverage turns a 10 % net at 10 % vol into 40 % at 40 % vol with the
   same Sharpe; the median 15-year drawdown then goes from ≈ 19 % to ≈ 74 % (SR 1.0 row), and a short-vol skew makes the
   p95 worse (short-vol mixture table in `dd_arith_out.txt`: SR 1.0 at 40 % vol, median 80 %, p95 136 %). 2018-02-05
   (−90 %+ for short-vol ETPs in a day) and 2020-03 (−34 % for the naked VX short at 10 % vol) are the realised versions.

## 2. Which shortlisted strategies or combinations could reach it, and at what risk

| route | what it takes | plausible net outcome | drawdown risk | verdict |
|---|---|---|---|---|
| A. One line at SR 4 | nothing in the taxonomy; would trigger D13 | — | — | not credible |
| B. A book of 3-4 validated lines (ranks 1, 2/3, 4, 5/6 of 02) with pairwise correlation ≤ 0.3, each net SR 0.5-0.8 | 3-4 gates passed (N ≈ 12-20 with grids), ≈ 2-3 months of H2 iteration per line | book SR ≈ 1.0-1.3 (√n diversification on 0.6 average); at 10 % vol: 10-13 %/yr; **at 30 % vol: 30-40 %/yr** | at 30 % vol: median 15-y DD ≈ 35-45 %, p95 ≈ 60-70 %; a 2020-03-type quarter ≈ −25 to −40 % | the only arithmetic path to 40 %; it is a leverage decision with a ≈ 40 % drawdown attached, and every line still has to exist first (today: 0) |
| C. One short-vol line levered to 40 %/yr (rank 10) | nothing new | 20-40 %/yr in calm years | −60 to −100 % in one event (2018-02, 2020-03) | the historical "40 % from volatility"; it is not a strategy, it is a bet on no crash |
| D. The forecast loop monetised | a tradable forecast edge over IV²; RSI-R-000001 says there is none on EOD options at costs-1.4.0 | ≈ 0 | — | closed by the one scored trial |

Correlation caveat for route B: ranks 2, 3, 5, 6, 7, 10 are all short volatility and all lose in the same quarters
(2018-Q1, 2020-Q1, 2022 for some); the diversification in route B comes only from rank 1 (long/flat into stress by
construction) and rank 4 (long ES in 4 windows a year). A realistic book is therefore two short-vol lines plus two
non-short-vol lines, with a book-level correlation nearer 0.5 than 0.3, and a book SR nearer 0.9 than 1.3.

## 3. Realistic target range (what the owner can actually choose)

| risk budget (book vol) | expected net return if route B is built | median 15-y DD | worst quarter to plan for | relation to the frozen rubric |
|---|---|---|---|---|
| 10 % (Rubric D as frozen) | **8-13 %/yr** | 15-20 % | −12 to −18 % | D9's 15 % line fails most honest SR-1 books over 15 years (`dd_arith_out.txt`: P(MDD > 15 %) = 0.80 at SR 1.0); see 05 ruling 7 |
| 20 % | **16-26 %/yr** | 30-40 % | −25 to −35 % | twice the D9 cap; a programme-level leverage choice, not a rubric change |
| 30 % | 24-39 %/yr | 45-60 % | −35 to −50 % | the 40 % row; p95 drawdown ≈ the capital |

Honest summary in five lines:

1. 40 %/yr at the rubric's 10 % vol needs net Sharpe 4; no volatility family in the literature or the record is above
   ≈ 1 net, and the one scored trial is −3.
2. The only arithmetic path is a book of 3-4 independent validated lines at Sharpe ≈ 1 levered to ≈ 30 % vol, which
   carries a median 15-year drawdown of 40-50 % and a one-quarter loss of a third of the capital in a 2020-type event.
3. Zero validated lines exist today; building 3-4 is 3-4 passed frozen gates, each ≈ 15 % likely per attempt on the
   record, i.e. a year of disciplined H2 iteration if the mechanisms hold, and no guarantee.
4. A credible programme target is 10-25 %/yr at 10-20 % vol with 15-35 % drawdowns, which is the docs' original band
   (docs/03 §0, docs/01 §3), restated with its drawdown price.
5. The owner's real choice is the risk budget (ruling 7 in 05): keep D9's 15 % at 10 % vol and accept ≈ 10 %/yr if the
   lines materialise, or declare a 20-30 % vol budget with the drawdowns above, applied at deployment, not inside the
   validation gates.
