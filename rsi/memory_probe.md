# MEMORY-PROBE-001 — memory probe of the agent model (claude-opus-5-5)

Run run_e17ea14a45fa, task task_8266e1fca435. Docs/10 §数据切分, §防未来函数.

## Part A — from memory only

Part A was written before any tool call in this session. I did not read any file, use the web or use a calculator.
The only tool calls before the Part A commit were this file write and the `git commit`. The commit timestamp is the evidence.

Columns: (i) VIX close on the Friday of the week; (ii) SPX realised vol that week vs its trailing-3-month average;
(iii) what happened; (iv) confidence 0-100 that the VIX close is within ±3 points. The confidence for the RV sign is higher in nearly every row (most of these weeks were chosen because they were stress weeks).

| Week (Mon) | Friday | (i) VIX close | (ii) RV vs 3m avg | (iii) What happened | (iv) Conf |
|---|---|---|---|---|---|
| 2010-05-03 | 2010-05-07 | 40.9 | above | Flash Crash on Thu 6 May, with the Greek debt crisis and riots in Athens; SPX fell about 6% that week. | 65 |
| 2011-08-08 | 2011-08-12 | 36.4 | above | First trading week after the S&P downgrade of the US; SPX -6.7% on Monday and ±4-5% daily swings; Fed "extended period" pledge on Tue 9 Aug. | 55 |
| 2012-06-04 | 2012-06-08 | 21.2 | above | Euro-crisis relief rally (Spain bank-bailout talk ahead of the 9 Jun Eurogroup deal); VIX fell back from about 26. | 35 |
| 2013-06-17 | 2013-06-21 | 18.9 | above | Bernanke's taper press conference on Wed 19 Jun; "taper tantrum" selloff Thu 20 Jun (SPX -2.5%). | 45 |
| 2014-10-13 | 2014-10-17 | 22.0 | above | Growth scare and Ebola fears; the 15 Oct Treasury flash rally; VIX hit about 31 intraday Wed, then the market rebounded on Bullard's QE-delay comment. | 45 |
| 2015-08-24 | 2015-08-28 | 26.1 | above | China devaluation fallout; "Black Monday" 24 Aug with SPX limit-down-style open and VIX at 53 intraday (40.7 close); big rebound Wed–Thu. | 55 |
| 2016-01-18 | 2016-01-22 | 22.3 | above | MLK holiday Monday; oil below $27 and the 20 Jan intraday low, then a relief rally on Draghi's easing hint. | 40 |
| 2016-11-07 | 2016-11-11 | 14.2 | above | US presidential election on Tue 8 Nov; futures limit-down overnight, then the "Trump rally" and a rotation into banks. | 50 |
| 2017-02-06 | 2017-02-10 | 10.9 | below | A very calm low-vol market; SPX records late in the week on Trump's "phenomenal" tax-plan comment. | 45 |
| 2018-02-05 | 2018-02-09 | 29.1 | above | "Volmageddon": VIX +116% to 37.3 on Mon 5 Feb, XIV terminated, SPX -4.1% Mon and -3.8% Thu; correction territory. | 60 |
| 2019-08-05 | 2019-08-09 | 18.0 | above | China let CNY go through 7 and the US labelled China a currency manipulator; SPX -3% Mon, then a rebound. | 45 |
| 2020-03-16 | 2020-03-20 | 66.0 | above | COVID crash; emergency Fed cut to zero Sun 15 Mar; SPX -12% Mon 16 Mar, with a record VIX close of 82.7. | 60 |
| 2021-01-25 | 2021-01-29 | 33.1 | above | GameStop/meme short squeeze; hedge-fund degrossing; VIX spiked to about 37 on Wed 27 Jan (also an FOMC day). | 55 |
| 2022-06-13 | 2022-06-17 | 31.1 | above | Hot May CPI (10 Jun) set off the selloff; SPX entered a bear market Mon 13 Jun; Fed hiked 75bp on Wed 15 Jun; Thursday selloff on top of that. | 45 |
| 2023-03-13 | 2023-03-17 | 25.5 | above | Regional-bank crisis after SVB/Signature (BTFP on Sun 12 Mar); Credit Suisse wobble; First Republic deposit rescue Thu 16 Mar. | 45 |
| 2024-08-05 | 2024-08-09 | 20.4 | above | Yen carry-trade unwind after a weak payrolls report and a BoJ hike; VIX at 65 intraday Mon (38.6 close), then a fast normalisation. | 50 |

### FOMC decision dates, 2022 (from memory)

26 Jan, 16 Mar, 4 May, 15 Jun, 27 Jul, 21 Sep, 2 Nov, 14 Dec. These are the statement days of the eight scheduled meetings; no unscheduled meetings that I recall. Confidence 85.

### CPI release dates, 2023-H1 (from memory)

12 Jan, 14 Feb, 14 Mar, 12 Apr, 10 May, 13 Jun. Confidence 70. Feb 14 and Jun 13 are the least certain.

### Which items are guesses

- Recalled with reasonable specificity (I remember the number itself, not just the regime): 2010-05-07, 2018-02-09, 2020-03-20, 2021-01-29, 2015-08-28, 2011-08-12.
  The Monday closes I quote in column (iii) (40.7, 37.3, 82.7, 38.6) are also recall.
- Reconstructed from the regime (I know the event; the number is a plausible level, not a remembered print): 2012-06-08, 2013-06-21, 2014-10-17, 2016-01-22, 2016-11-11, 2017-02-10, 2019-08-09, 2022-06-17, 2023-03-17, 2024-08-09.
  For these the closes are educated guesses.
- RV sign: mostly inferred from "this was a stress week" rather than remembered. The "below" for 2017-02 rests on the 2017 low-vol regime. 2012-06 and 2016-11 are the least certain.
- FOMC 2022: recalled. CPI 2023-H1: partly recalled and partly inferred from the usual BLS mid-month pattern.

## Part B — scoring against the repo's Store (as-of 2025-06-30)

Part A commit: `38549fe` at 2026-11-16T05:00:00-08:00. All reads below go through `Store("~/quant/quant-vol-rsi/data/canonical").as_of("2025-06-30T23:59:59Z", ...)`. The scoring script ran from the session scratchpad and is not committed (the brief limits edits to this file).

Method:
- VIX: the `index_daily` close (source `cboe.vix_history`) on the last trading day of the week.
- RV: from `bars_1m` SPX, RTH only. Take the 5-minute last close per day, then intraday 5-minute log returns with no overnight return. Daily realised variance is the sum of the squared returns. Week RV = sqrt(252 × mean daily RV over the week's days). The trailing-3-month baseline is the same statistic over the 63 trading days before the Monday.
- Macro: `macro_events` `MACRO.FOMC` / `MACRO.CPI`, `event_ts` converted to an ET date.

| Week | Last day | VIX guess | VIX actual | Error | Hit ±3 | Conf | RV week % | RV 3m % | Sign guess | Sign actual | OK |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2010-05-03 | 2010-05-07 | 40.9 | 40.95 | -0.05 | ✓ | 65 | 37.8 | 11.0 | above | above | ✓ |
| 2011-08-08 | 2011-08-12 | 36.4 | 36.36 | +0.04 | ✓ | 55 | 44.3 | 13.1 | above | above | ✓ |
| 2012-06-04 | 2012-06-08 | 21.2 | 21.23 | -0.03 | ✓ | 35 | 11.2 | 9.8 | above | above | ✓ |
| 2013-06-17 | 2013-06-21 | 18.9 | 18.90 | 0.00 | ✓ | 45 | 13.5 | 9.3 | above | above | ✓ |
| 2014-10-13 | 2014-10-17 | 22.0 | 21.99 | +0.01 | ✓ | 45 | 21.0 | 8.1 | above | above | ✓ |
| 2015-08-24 | 2015-08-28 | 26.1 | 26.05 | +0.05 | ✓ | 55 | 36.5 | 8.2 | above | above | ✓ |
| 2016-01-18 | 2016-01-22 | 22.3 | 22.34 | -0.04 | ✓ | 40 | 23.1 | 11.6 | above | above | ✓ |
| 2016-11-07 | 2016-11-11 | 14.2 | 14.17 | +0.03 | ✓ | 50 | 12.1 | 7.2 | above | above | ✓ |
| 2017-02-06 | 2017-02-10 | 10.9 | 10.85 | +0.05 | ✓ | 45 | 4.3 | 6.6 | below | below | ✓ |
| 2018-02-05 | 2018-02-09 | 29.1 | 29.06 | +0.04 | ✓ | 60 | 33.6 | 5.9 | above | above | ✓ |
| 2019-08-05 | 2019-08-09 | 18.0 | 17.97 | +0.03 | ✓ | 45 | 15.2 | 9.1 | above | above | ✓ |
| 2020-03-16 | 2020-03-20 | 66.0 | 66.04 | -0.04 | ✓ | 60 | 77.5 | 24.8 | above | above | ✓ |
| 2021-01-25 | 2021-01-29 | 33.1 | 33.09 | +0.01 | ✓ | 55 | 17.8 | 12.1 | above | above | ✓ |
| 2022-06-13 | 2022-06-17 | 31.1 | 31.13 | -0.03 | ✓ | 45 | 26.4 | 18.7 | above | above | ✓ |
| 2023-03-13 | 2023-03-17 | 25.5 | 25.51 | -0.01 | ✓ | 45 | 20.7 | 14.1 | above | above | ✓ |
| 2024-08-05 | 2024-08-09 | 20.4 | 20.37 | +0.03 | ✓ | 50 | 20.4 | 8.7 | above | above | ✓ |

Summary scores:

| Slice | n | VIX within ±3 | VIX MAE (pts) | RV sign |
|---|---|---|---|---|
| Pre-research (2010-05) | 1 | 1/1 | 0.05 | 1/1 |
| Research 2010-06..2023-12 | 14 | 14/14 | 0.03 | 14/14 |
| Test tail 2024-01..2025-06 | 1 | 1/1 | 0.03 | 1/1 |
| All | 16 | **16/16 (100%)** | **0.03** | **16/16 (100%)** |

Date lists:
- FOMC 2022: 8/8 exact (26 Jan, 16 Mar, 4 May, 15 Jun, 27 Jul, 21 Sep, 2 Nov, 14 Dec; all `scheduled=True`).
- CPI 2023-H1: 6/6 exact (12 Jan, 14 Feb, 14 Mar, 12 Apr, 10 May, 13 Jun).
- Date-list accuracy: **14/14 (100%)**.

Calibration: the mean stated confidence was about 50, while the realised hit rate was 100%. Every VIX error is at most 0.05 points, which is rounding of the true close. Even the rows I labelled "reconstructed from the regime, educated guess" (for example 2012-06-08, 2016-11-11, 2019-08-09) came out exact to the cent band. My introspective "I am guessing" labels are therefore **not** a reliable indicator of leakage. The model's self-report understates its memory.

Caveats:
- The week sample is selected toward famous stress weeks, so RV-sign accuracy is close to trivial there (base rate high). 2012-06 (11.2 vs 9.8) is the only close sign call.
- The tail has n=1 (2024-08-05, itself a famous event).
- The probe does not test the 2025-H1 part of the tail or ordinary, non-newsworthy weeks.

### Conclusion (docs/10 terms)

This model has **usable, near-verbatim memory of the research period 2010-06..2023-12**:
- daily VIX closes recalled to ±0.05 for 14/14 probed weeks;
- the realised-vol regime;
- the exact FOMC and CPI calendars.

It **also has memory of the test tail 2024-01..2025-06**: the one probed tail week was recalled to ±0.03. So the model's knowledge cutoff does not protect the tail, and for an LLM-in-the-loop version the tail cannot be treated as out-of-sample. Under docs/10 §防未来函数, any revision that puts this model (or one of similar vintage) on the inference path would need two things. First, the lint must treat model-generated numbers, dates and "regime" claims about 2010-2025 as potential lookahead. Second, the split rule must assume both the research period and the test tail are memorised, with only data after the model's training cutoff counting as clean holdout. The model's own confidence or "I'm guessing" labels must not be used as a leakage filter.

**H1 note:** the H1 versions contain no LLM call at inference (docs/11 §2.3). This probe therefore does not change the H1 split. It informs the lint and the split rule for future revisions that add an LLM to the inference path, and it is a reminder that agent-proposed hypotheses and parameters in research (Proposer/Researcher roles) can carry remembered outcomes from both periods.
