note_id: R-Papers-002
claim: Since 1994 the US equity premium has been earned entirely in "even weeks" of FOMC cycle time (week 0 = days −1..3 around the scheduled announcement, then days 9–13, 19–23, 29–33): 5-day excess returns 0.57 / 0.30 / 0.42 / 0.61 % in weeks 0/2/4/6 vs ≈ 0 / −0.17 / −0.17 / −0.12 % in weeks −1/1/3/5; per day, +13.6 bp (week 0) and +10 bp (weeks 2/4/6) above odd-week days, both significant at 1 % (1994–2013); a strategy that holds the market only in even weeks has Sharpe 0.8 vs 0.4 for buy-and-hold; a long-even/short-odd version has a higher mean but a lower Sharpe.
source: Cieslak, Morse & Vissing-Jorgensen, "Stock Returns over the FOMC Cycle", Journal of Finance 74(5), 2019, 2201–2248 ( https://econpapers.repec.org/RePEc:bla:jfinan:v:74:y:2019:i:5:p:2201-2248 ); numbers quoted from the authors' 2014 draft (NYU Stern copy, http://www.stern.nyu.edu/sites/default/files/assets/documents/cycle_paper_cieslak_morse_vissingjorgensen.pdf , §2a–2c and §2f "Economic significance", Table 1 and Table 3). Retrieved 2026-11-11. The published version extends to 2016 and states the pattern "holds up in the 2014–2016 sample following the first draft" (per the search summary of the JF abstract; the JF text itself is paywalled).
grade: PRIMARY (peer-reviewed journal article; the working-paper numbers are the authors' own).
relevance: F2 (event: FOMC calendar; the state is `days_to_next_fomc` / days since the last decision, both derivable from `macro_events`).
usable_as: mechanism 证据 (bi-weekly information flow from the Fed: Board meetings, discount-rate requests, fed-funds volatility peaks in even weeks, §3–4 of the paper; the premium is a compensation for Fed-news risk that arrives on a bi-weekly schedule) + 成本数字 for the activity level.

## Published effect size and sample

Sample 1994–2013 (draft; 1994–2016 published), CRSP value-weighted excess return from Ken French's library; 160 scheduled meetings. Daily regression on week dummies: +13.6 bp/day in week 0, +10 bp/day in weeks 2/4/6 relative to odd weeks (robust SE, 1 % level; individually weeks 2/4/6 at 5 %/5 %/10 %). Sub-periods 1994–2000, 2001–2007, 2008–2013 each show the four bi-weekly peaks (Figure 2A). Strategy table (Table 3, 1994–2013): A buy-and-hold 8.5 % excess, sd ≈ 20 %, SR ≈ 0.4; B "out of the market in odd weeks" SR 0.8 (+3 pp mean, sd down by a third); D long-even/short-odd: higher mean, worse Sharpe than B. Implied-volatility rises into even weeks and higher IV predicts higher even-week returns (§2e). **No out-of-sample evidence after 2016 was found in this sweep** (searched 2026-11-11; the only post-draft check is the authors' 2014–16 extension). The F2-000003 falsification script already used an even-week dummy as a *control* in the beta-bound regressions (`f2_000003_falsify_out.md`), so the panel has the plumbing.

## Conversion to the family bounds

- **Cost.** Strategy B trades ≈ 26 round trips a year (in at the start of each even week, out at its end), each $31 ⇒ ≈ 55 bp of notional a year at 2014–25 costs against a published gross of ≈ 11–12 % a year (B's mean); cost ≈ 5 % of the gross: clears the F2-000001 bound by holding period (5 trading days per round trip, expected move ≈ 40–60 bp per week vs 2.1 bp cost).
- **Activity.** ≈ 50 % of trading days (weeks 0/2/4/6 of a 6–8 week cycle) ⇒ ≈ 125 in-market days a year: **not sparse**; the D10 Gaussian null needs SR ≈ 0.35 at 125 days/yr (`scripts/d10_null_out.md`), far below D6's 0.773, so D10 is not the binding line; D9 is.
- **Beta by construction.** Strategy B is long ES on half the days: beta ≈ 0.5 to the ES day return, so the beta bound of F1-000001 / F2-000002 / F2-000003 binds in full: the card must show the even-week alpha over the unconditional same-horizon drift (HAC t ≥ 2 on 2014–25 and on 2010–25). The paper's own statistic is exactly that (even minus odd per-day return); the panel re-measures it on ES. The long/short Strategy D is beta-neutral on average and is the no-beta variant to carry as G1, at the price the paper reports (lower Sharpe).
- **D9.** A half-time long-ES book at a 10 % whole-series rescale is a 2× levered ES book on its active days: the constant-fraction ES benchmark has a 24.4 % DD at 10 % vol (F1-000001 F-m3) and the 2022 grind is the test; the paper's "sd down by a third" suggests the even-week book's DD is lower than buy-and-hold but gives no number. The in-market ES97.5 basis is unproblematic (125 days/yr, Gaussian 2.34×). **DD ≤ 15 % is the line most likely to kill this card**; the card must give the dated DD at the rescale before debate (F2 constraint list).
- **Data in the store.** `macro_events` MACRO.FOMC (`scheduled=true` rows visible 60 calendar days ahead; cycle days up to day 33 need the *next* meeting date only for week −1, which is excluded from the trade); SPX / ES.c.0 for returns. **Nothing new needed.** The 7 unscheduled statements (`scheduled=false`) must not reset the cycle (paper: scheduled meetings only).

## Check against the nine killed cards

| killed card | clause | cleared? |
|---|---|---|
| F2-000003 (pre-FOMC 24 h) | successor must be keyed to the uncertainty state, or dilute the book, with a D10 ruling and DD arithmetic | different claim: a 50 %-of-days calendar book whose week-0 leg contains the killed window but whose weeks 2/4/6 (the published 10 bp/day) are new; D10 is not binding at 125 days/yr; the DD arithmetic is required. The paper's mechanism (bi-weekly Fed information flow) is sourced; the killed card's "same calendar-only window on all meetings is a duplicate" clause does not cover weeks 2/4/6 |
| F2-000002 (month-end calendar) | no calendar-only ES position keyed to the month end; long leg = beta | different calendar; the "long leg is beta" lesson applies in full → the beta bound and the long/short G1 variant are mandatory |
| F1-000001 (vol-managed long ES) | mapping must not be delta-one scaling | not a forecast mapping; a calendar on/off, but still a conditional long-ES book: the F1 drawdown numbers (24.4 % DD for constant ES) are the D9 prior |
| F2-000004 / F2-000005 | NFP/CPI nights; clock windows | not keyed to data releases or clock hours |
| F2-000001 | sign-of-return rule | n/a |
| F1-000002, F3-000001, F3-000002 | n/a | n/a |

Nearest dead hypothesis for `prior_art`: F2-000003 (its week-0 leg); the difference is the three further weeks and the 50 % activity.

## Verdict: POOL-READY (rank 2), with D9 (drawdown) and the post-2016 decay as the two kill lines

Pre-debate falsification (Store.as_of): even-minus-odd per-day ES excess return 2010–25 and 2014–25 with HAC t; yearly table; DD at the 10 % rescale for B and for the long/short D; the 2022 and 2020-03 windows; placebo cycles (shift the cycle start by 1–3 weeks). KILL if the 2014–25 even–odd difference has t < 2 or B's DD at the rescale exceeds 15 % with no hedge design.

## Card sketch

`F2-000007` — mechanism: the equity premium is compensation for Fed-news risk that arrives bi-weekly in FOMC cycle time (Board meetings / discount-rate decisions; fed-funds volatility peaks in even weeks: CMVJ 2019 §3–4). exact_change: `toy_fixed` calendar strategy: long 1 ES.c.0 from the 15:59 ET bar of day −2 to the 15:59 bar of day 3 of each scheduled FOMC cycle, and in days 9–13, 19–23, 29–33 (NYSE days; cycle reset only on `scheduled=true` decisions); flat otherwise; GRID {G0 long-only, G1 long even / short odd}. expected_rubric_move: D2 positive if the even–odd gap survives on ES; D9 DD is the binding line; D10 non-binding; beta bound mandatory. budget: 3. prior_art: F2-000003 (week-0 leg), F2-000002 (calendar-only long = beta lesson).
