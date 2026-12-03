# F3-000010 R3 output — `Store.as_of` only, snapshot `c8932b486a63…`, as-of 2025-06-30 23:59:59+00:00; UNVALIDATED

## Part A — K0 (front SPX-root monthly, `options_daily` close prints)

| line | value | status |
|---|---|---|
| events in window (FOMC scheduled + CPI, distinct days) | 109 rows; in shape (D = P + 1 day) 106; dropped 1 | |
| K0-a event coverage | 103 / 106 = 0.972 | ok |
| K0-b control coverage | 884 / 911 = 0.970 | ok |
| K0-c causality | asserted (rows ≤ cutoff; releases visible at P 16:00 ET; P/D rows only) | ok |
| K0-d IV | 0 not finite (0.000%) | ok |

Unmarked: no strike within ±2 % 0, no D print on a leg 30. Dropped events: 2020-04-10 CPI (not a session)

## K1 / K2 — event − control (OLS on a constant and an event dummy, NW 2 lags, windows in date order)

| sample | n ev / ctrl | r: event mean | r: control mean | **r: event − control (t)** | g pts: event − control (t) | c₁ pts (1× round trip, event mean) | 2·c₁ | K2 |
|---|---|---|---|---|---|---|---|---|
| 2020–25 | 103 / 884 | +0.0011 | +0.0086 | **-0.0075 (-0.47)** | -2.425 (-1.05) | 14.816 | 29.632 | KILL |
| 2022–25 | 67 / 554 | -0.0002 | +0.0067 | **-0.0068 (-0.31)** | -2.693 (-0.82) | 16.489 | 32.978 | KILL |

By release type (2020–25, vs the same controls):

| type | n | r event mean | r: event − control (t) | g pts: event − control (t) | event-only mean r NW t | crush leg pts (mean) | gamma+rest pts (mean) |
|---|---|---|---|---|---|---|---|
| FOMC | 40 | -0.0184 | -0.0270 (-1.14) | -3.855 (-1.05) | -0.92 | +0.887 | -3.290 |
| CPI | 65 | +0.0145 | +0.0059 (0.30) | -1.401 (-0.50) | 0.81 | +3.692 | -3.641 |
| all | 103 | +0.0011 | -0.0075 (-0.47) | -2.425 (-1.05) | 0.08 | +2.585 | -3.558 |

Controls: crush leg mean +1.850 pts, gamma+rest -0.397 pts; premium (event mean) 140.37 pts, DTE median 16; event c₁ split: half spread 5.640, impact 9.109, fees 0.052, ES 0.015 pts.

## K3–K5 — event-only book (1 straddle, sell P close print, buy D close print, SPX-close hedge), USD per event

Σ gross -10,020 USD, Σ cost 152,602 USD, m₀ -0.066; events/yr 18.8.

| rule | value | line | status |
|---|---|---|---|
| K3 D2 SR 0×/1×/2×/3× | -0.185 / -2.465 / -3.735 / -4.412 | 0.5 / 0.3 / > 0 | KILL |
| K4 D6 NW t (net 1×) | -5.67 | ≥ 3.0 | KILL |
| K5 D10 top-5 share / years + / SR 1× | nan / 0 of 6 / -2.465 | ≤ 0.25 / ≥ 4 / ≥ 0.8 | KILL |

Net 1× by year (USD): 2020 -20,802, 2021 -21,399, 2022 -51,122, 2023 -16,271, 2024 -24,772, 2025 -28,256

Worst 5: 2025-04-10 CPI -17,161 (r -0.469); 2024-12-18 FOMC -12,618 (r -0.696); 2022-11-10 CPI -9,677 (r -0.670); 2022-09-13 CPI -7,280 (r -0.172); 2021-01-27 FOMC -6,537 (r -0.349)

Best 5: 2023-01-12 CPI +2,379 (r +0.333); 2024-07-11 CPI +2,049 (r +0.355); 2020-07-14 CPI +1,952 (r +0.184); 2025-03-12 CPI +1,813 (r +0.158); 2023-10-12 CPI +1,492 (r +0.289)

## SPXW evidence line (R2 d) — `options_eod` SPXW 2022-07..12, EOD mids, Q-entry calendar E₂(D) − E₁(P)

Pairs with consecutive daily expiries (D = P + 1 day): 99; marked 99 (events 16: 2022-07-08 NFP, 2022-07-13 CPI, 2022-07-27 FOMC, 2022-08-05 NFP, 2022-08-10 CPI, 2022-09-02 NFP, 2022-09-13 CPI, 2022-09-21 FOMC, 2022-10-07 NFP, 2022-10-13 CPI, 2022-11-02 FOMC, 2022-11-04 NFP, 2022-11-10 CPI, 2022-12-02 NFP, 2022-12-13 CPI, 2022-12-14 FOMC); skipped [].

| line | sample | n ev / placebo | event mean | placebo mean | event − placebo (NW t) |
|---|---|---|---|---|---|
| r_cal | all releases | 16 / 83 | -0.2911 | -0.0464 | -0.2447 (-1.07) |
| g_cal | all releases | 16 / 83 | -20.2927 | -2.3292 | -17.9635 (-1.06) |
| r_unc | all releases | 16 / 83 | -0.1749 | -0.0586 | -0.1163 (-0.45) |
| g_unc | all releases | 16 / 83 | -11.9547 | -2.9414 | -9.0133 (-0.48) |
| r_cal | FOMC + CPI only | 10 / 83 | -0.5443 | -0.0464 | -0.4979 (-1.47) |
| g_cal | FOMC + CPI only | 10 / 83 | -37.0956 | -2.3292 | -34.7664 (-1.36) |
| r_unc | FOMC + CPI only | 10 / 83 | -0.5199 | -0.0586 | -0.4614 (-1.28) |
| g_unc | FOMC + CPI only | 10 / 83 | -32.9380 | -2.9414 | -29.9966 (-1.05) |
| r_cal | all, adjacent-release pairs dropped | 15 / 74 | -0.3346 | -0.0629 | -0.2716 (-1.18) |
| g_cal | all, adjacent-release pairs dropped | 15 / 74 | -24.5303 | -3.4841 | -21.0463 (-1.27) |
| r_unc | all, adjacent-release pairs dropped | 15 / 74 | -0.2443 | -0.0277 | -0.2166 (-0.78) |
| g_unc | all, adjacent-release pairs dropped | 15 / 74 | -19.6755 | -0.4294 | -19.2462 (-1.00) |

Cost per calendar (4 legs, one side, held to cash settlement), event mean: costs-1.3.0 proxy 8.786 pts (half spread 2.332, impact 6.166, fees 0.052, ES 0.237); QUOTED half spread (ask − bid)/2 × 4 legs 0.575 pts. Uncut short E₂ straddle: proxy half spread 1.478, quoted 0.294 pts; E₂ premium mean 73.92 pts, E₁ 42.66.

K2-shaped comparison (evidence, no verdict): event − placebo g_cal -17.964 pts (t -1.06) vs 2 × proxy 1× cost 17.573 pts, vs 2 × quoted cost 1.728 pts.

Per-release rows (pts): 2022-07-08 NFP: g_cal +23.69, g_unc +11.76, iv2−iv1 +2.1 vp; 2022-07-13 CPI: g_cal +20.88, g_unc +15.06, iv2−iv1 +6.6 vp; 2022-07-27 FOMC: g_cal -37.62, g_unc -55.96, iv2−iv1 +6.9 vp; 2022-08-05 NFP: g_cal +13.66, g_unc +45.35, iv2−iv1 +1.2 vp; 2022-08-10 CPI: g_cal -48.22, g_unc -35.03, iv2−iv1 +5.7 vp; 2022-09-02 NFP: g_cal -11.55, g_unc +24.38, iv2−iv1 +1.5 vp; 2022-09-13 CPI: g_cal -190.42, g_unc -198.68, iv2−iv1 +6.1 vp; 2022-09-21 FOMC: g_cal +6.88, g_unc -0.52, iv2−iv1 +10.4 vp; 2022-10-07 NFP: g_cal -22.40, g_unc -25.64, iv2−iv1 +2.9 vp; 2022-10-13 CPI: g_cal -31.51, g_unc +5.24, iv2−iv1 +11.9 vp; 2022-11-02 FOMC: g_cal -36.84, g_unc -19.21, iv2−iv1 +10.4 vp; 2022-11-04 NFP: g_cal +26.62, g_unc +33.47, iv2−iv1 +4.5 vp; 2022-11-10 CPI: g_cal -147.07, g_unc -171.98, iv2−iv1 +10.5 vp; 2022-12-02 NFP: g_cal +16.24, g_unc +48.78, iv2−iv1 +2.6 vp; 2022-12-13 CPI: g_cal +49.70, g_unc +27.85, iv2−iv1 +16.4 vp; 2022-12-14 FOMC: g_cal +43.27, g_unc +103.86, iv2−iv1 -6.0 vp

Placebo distribution g_cal: mean -2.329, sd 29.492, n 83.


Peak RSS 3.47 GB
