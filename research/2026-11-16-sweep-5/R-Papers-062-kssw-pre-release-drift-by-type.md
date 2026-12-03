note_id: R-Papers-062
claim: On E-mini S&P 500 and 10-year T-note futures, January 2008 to March 2014, 18 of 30 US macro releases move prices. Seven show a significant pre-release drift in the window [t − 30 min, t − 5 s]: ISM non-manufacturing, pending home sales, ISM manufacturing, existing home sales, Conference Board consumer confidence, GDP preliminary and industrial production. The drift runs in the direction of the release SURPRISE, i.e. it is a slope on the surprise, not an unconditional mean, and averages about half of the total adjustment (≈ 40 % in the published version). The pre-window regression has no significant surprise slope for CPI (γ −0.005), PPI, GDP advance, retail sales, initial claims, NFP (0.040, 10 % level only), UMich preliminary or durable goods. The pre-window intercept is significant only for initial claims (stocks), CPI (bonds) and NFP (both); its sign is not tabled.
source: Kurov, A., Sancetta, A., Strasser, G. and Wolfe, M. H., "Price Drift before U.S. Macroeconomic News: Private Information about Public Announcements?", Journal of Financial and Quantitative Analysis 54(1), 2019, 449-479 (record https://econpapers.repec.org/RePEc:cup:jfinqa:v:54:y:2019:i:01:p:449-479_00 ; abstract "about 40 %" from the published-version listing). Numbers come from the full working-paper draft of 2015-05-01, https://pages.stern.nyu.edu/~jh4/SternMicroMtg/Old/SternMicroMtg2015/Papers/Preannouncement_042015Strasser.pdf : abstract; §1 p. 2; Table 1 (30 releases, agencies, release times); Table 2 (impact over [t − 30, t + 30], 18 market-moving); Table 3 (pre-window [t − 30 min, t − 5 s], joint p-values, intercept note p. 13); footnote 1 p. 4 (Lucca-Moench find no unconditional pre-drift for nine other macro releases). Retrieved 2026-11-16.
grade: PRIMARY (peer-reviewed; numbers from the authors' full working-paper text, the 2015 draft; the published tables may differ slightly).
relevance: F2-000003 (b) "dilute the book" route; F2-000004 (surprise-series clause); F2-000001 (sub-hour bound). Beat (a) of RESEARCH-SWEEP-005.
usable_as: 证伪证据. Across release types, the published ES pre-release effect is (i) signed by the surprise, so a dates-only book cannot capture it; (ii) 30 minutes long; (iii) strongest in releases the store does not hold (ISM, NAR home sales, Conference Board). The pre-window has no surprise slope for CPI, PPI, GDP advance, retail sales, claims or UMich preliminary.

## What it means for the new ALFRED calendars (INFRA-A-000016)

| release in `macro_events` after INFRA-A-000016 | KSSW Table 3 (pre-window, ES γ) | usable as a dates-only F2 window? |
|---|---|---|
| GDP (advance / preliminary / final undistinguished in ALFRED dates) | advance 0.024 (ns); preliminary 0.146** | no: the sign needs the surprise; ALFRED does not label vintage type in the event row |
| PCE (Personal Income and Outlays) | personal income: not market-moving in Table 2 (0.011, ns) | no |
| PPI | −0.043 (ns) | no |
| retail sales | 0.009 (ns) | no |
| INDPRO (09:15 ET) | 0.066*** | needs the surprise (no consensus series in the store, F2-000004 clause) |
| claims (weekly) | −0.009 (ns); intercept significant, sign untabled | no (52/yr would dilute, but no premium is documented) |
| UMich | preliminary −0.023 (ns) | no |
| housing starts | 0.000 (ns) | no |
| JOLTS, M3 | not in the 30 | no evidence |

## Bound it sets
A pre-release ES card keyed to these calendars must be signed by a surprise forecast (KSSW §5: forecastable surprises from public data reprocessing and private data collection). That needs a consensus series, which is new data under DATA.md rule 3, exactly F2-000004's do_not_retry_unless. The window is 30 minutes, so F2-000001's sub-hour bound applies: ≥ 10 bp per trade after 2014 against a $28-31 round trip. The paper's ES slopes are 0.07-0.15 % per 1-sd surprise on the seven drifting releases, and only if the sign is known. A dates-only window earns the intercept, which is not significant for the store's new release types except claims.
