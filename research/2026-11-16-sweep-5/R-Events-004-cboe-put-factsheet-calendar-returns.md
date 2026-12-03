note_id: R-Events-004
claim: Cboe's PUT factsheet gives calendar-year total returns, 2011-2024 (pre-cutoff years only):

| year | PUT | S&P 500 TR |
|---|---|---|
| 2011 | 6.2 | 2.1 |
| 2012 | 8.1 | 16.0 |
| 2013 | 12.3 | 32.4 |
| 2014 | 6.4 | 13.7 |
| 2015 | 6.4 | 1.4 |
| 2016 | 7.8 | 12.0 |
| 2017 | 10.8 | 21.8 |
| 2018 | −5.9 | −4.4 |
| 2019 | 13.5 | 31.5 |
| 2020 | 2.1 | 18.4 |
| 2021 | 21.8 | 28.7 |
| 2022 | −7.7 | −18.1 |
| 2023 | 14.3 | 26.3 |
| 2024 | 17.8 | 25.0 |

On these annual points (DERIVED, scripts/put_factsheet_out.txt):
* 2011-2023: PUT 7.11 %/yr vs SPXTR 12.98 %/yr; annual-OLS beta 0.45, intercept +1.06 pp. The intercept includes (1 − β) × the T-bill yield, about 0.5 pp at a ~1 % average bill rate.
* PUT beat SPXTR in 3 of 13 years. The post-2016 beta is 0.53, intercept −0.68 pp.
* PUT lost less than SPXTR in 2022 (−7.7 vs −18.1) and less than its beta implied in 2018. It earned far less than beta in 2020 (2.1 vs 18.4): the March-2020 crash and V-shaped rebound hit a monthly ATM put seller twice.
source: Cboe Global Indices, "Cboe S&P 500 PutWrite Index (PUT)" factsheet, as of 2026-10-31, https://cdn.cboe.com/resources/indices/factsheet/CboeGlobalIndices_PUT-Index.pdf , page 1 "Calendar Year Returns". Retrieved 2026-11-16. **Lockbox handling:** the sheet also prints 2025 and trailing 1/3/5/10-year figures that include post-2025-06-30 data. They were NOT copied into this repository and enter nothing (CLAUDE.md iron rule 5). Only the 2011-2024 calendar years are used.
grade: PRIMARY (index provider's publication; index values back-tested before the 2007 launch, not relevant to 2011+).
relevance: beat (e): benchmark for the vol agent's payoff lines; F3-000002 "mostly beta"; R-Peer-002 (WPUT, the weekly sibling).
usable_as: 仅背景 + benchmark numbers (annual, n = 13; no t-statistic is meaningful):
* A fully funded monthly ATM put-write earned roughly a 0.45-beta share of the equity premium plus at most ≈ 0.5 pp/yr on 2011-2023, BEFORE the trading costs an engine fill would pay. That is the same "mostly beta" finding as F3-000002 (short VX).
* Any vol-agent EXP short-put or straddle line whose hedged option-leg gross is not clearly above zero should be read against this public record.
* The record does not, by itself, contradict a delta-hedged premium: the index is unhedged.
