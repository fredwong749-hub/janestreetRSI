# F3-000004 falsification (Store.as_of only; R1 card 0b6041d; R2 rules d05b8b5). All numbers UNVALIDATED stand-ins.

SPX RTH sessions with RV: 4365 (2008-01-02..2025-06-30); HAR forecasts from 2012-01-31; RSS 2.03 GB.
Calendar 2009-09-18..2025-06-30 (3993 dates); regressor rows complete: new 3969, B2 3397.
First forecast date (h = 20): new 2012-10-05, B2 2015-02-23; pairs in the window at the last date: new 1500, B2 1500.

VX sample 2013-05-20..2025-06-27; ES daily 2010-06-07..2025-06-30; RSS 4.80 GB.

## Held-contract rows (V1 convention): 3035 dates; the new forecast, B1 and the SOQ available from **2013-05-20** (full and 2014- are different samples); B2 (the F1 HAR forecast needs its own 1,000-session rolling window after the HAR start) available from **2015-02-20** — later than 2014-01-02, so every B2 line is read on that ONE sample; median h 22.

### Forecast descriptives (held contract)

|  | count | mean | std | min | 25% | 50% | 75% | max |
|---|---|---|---|---|---|---|---|---|
| P_new | 3034.000 | 1.132 | 2.178 | -2.403 | -0.027 | 0.621 | 1.667 | 30.569 |
| P_b1 | 3035.000 | 0.819 | 1.701 | -13.099 | 0.035 | 0.765 | 1.661 | 10.531 |
| P_b2 | 2591.000 | 1.645 | 2.710 | -5.912 | -0.051 | 1.205 | 2.537 | 35.014 |
| z_new | 3034.000 | 0.220 | 0.351 | -0.493 | -0.008 | 0.178 | 0.389 | 3.327 |
| s_new | 3035.000 | 0.226 | 0.033 | 0.164 | 0.201 | 0.219 | 0.254 | 0.305 |
| s_b1 | 3035.000 | 0.196 | 0.020 | 0.147 | 0.180 | 0.197 | 0.212 | 0.239 |
| s_b2 | 2591.000 | 0.227 | 0.039 | 0.147 | 0.194 | 0.224 | 0.262 | 0.304 |
| slope | 3035.000 | 1.043 | 2.339 | -29.645 | 0.439 | 1.425 | 2.180 | 8.755 |

Share of days z_new >= +0.33: 0.317; z_new <= 0: 0.263; z_new <= -0.67: 0.000.
Coefficient paths at h = 20 (median [IQR] over 2012-10-05..): const +0.610 [+0.494, +0.834]; lnVIX +0.767 [+0.698, +0.804]; ln3M/VIX +0.618 [+0.516, +0.693]; lnSigM-lnVIX +0.037 [-0.025, +0.072]; lnSigW-lnSigM +0.003 [-0.063, +0.023].

## T1 — forecast encompassing (y = ln SOQ_T − ln VIX_D on [1, f_new − ln VIX_D, f_B − ln VIX_D]; HAC lag = median h)

| sample | benchmark | n | const (t) | λ_new (t) | λ_B (t) |
|---|---|---|---|---|---|
| full | B1 | 3028 | -0.013 (-0.89) | 0.568 (1.72) | 0.638 (0.91) |
| full | B2 | 2584 | -0.000 (-0.02) | 0.485 (1.22) | 0.283 (0.82) |
| full | B1 + B2 | 2584 | -0.009 (-0.56) | 0.405 (0.93) | B1 0.623 (0.80), B2 0.133 (0.37) |
| 2014- | B1 | 2871 | -0.012 (-0.80) | 0.558 (1.68) | 0.641 (0.90) |
| 2014- | B2 | 2584 | -0.000 (-0.02) | 0.485 (1.22) | 0.283 (0.82) |
| 2014- | B1 + B2 | 2584 | -0.009 (-0.56) | 0.405 (0.93) | B1 0.623 (0.80), B2 0.133 (0.37) |

## T2 — Diebold–Mariano on squared OOS log errors (d = loss_B − loss_new; positive = new better; HAC lag = median h) and OOS log-RMSE

| sample | forecast | n | log-RMSE | DM vs new (mean d, t) |
|---|---|---|---|---|
| full | new | 3028 | 0.2304 | — |
| full | B1 | 3028 | 0.2367 | +0.00296 (+0.86) |
| full | B2 | 2584 | 0.2417 | +0.00141 (+0.70) |
| full | random walk (ln VIX_D) | 3028 | 0.2547 | +0.01179 (+2.78) |
| 2014- | new | 2871 | 0.2342 | — |
| 2014- | B1 | 2871 | 0.2403 | +0.00286 (+0.79) |
| 2014- | B2 | 2584 | 0.2417 | +0.00141 (+0.70) |
| 2014- | random walk (ln VIX_D) | 2871 | 0.2583 | +0.01186 (+2.66) |

## T3 — the to-expiry line: settle_D − SOQ_T = a + b·P (HAC lag = median h); T4 — 5-day line (HAC 5); T5 — Mincer–Zarnowitz of the log forecasts

| sample | line | n | intercept (t) | slope (t) |
|---|---|---|---|---|
| full | T3 to-expiry on P_new | 3028 | 0.464 (1.28) | 0.605 (5.34) |
| full | T3 to-expiry on P_b1 | 3029 | 0.711 (1.25) | 0.537 (1.77) |
| full | T3 to-expiry on P_b2 | 2585 | 0.321 (0.65) | 0.570 (6.51) |
| full | T4 5-day change on P_new | 3034 | -0.048 (-0.45) | -0.133 (-1.18) |
| full | T4 5-day change on P_b1 | 3035 | -0.013 (-0.09) | -0.227 (-1.81) |
| full | T4' unit-slope form on P_new·5/h | 3034 | -0.012 (-0.12) | -0.722 (-1.58) |
| full | next-day change on P_new (diagnostic) | 3034 | -0.002 (-0.07) | -0.031 (-0.90) |
| full | T5 MZ: y_log on fc_new (ideal 0, 1) | 3028 | -0.005 (-0.34) | 0.801 (6.63) |
| full | T5 MZ: y_log on fc_b1 (ideal 0, 1) | 3029 | -0.026 (-1.62) | 1.845 (8.45) |
| full | T5 MZ: y_log on fc_b2 (ideal 0, 1) | 2585 | 0.005 (0.31) | 0.708 (7.32) |
| 2014- | T3 to-expiry on P_new | 2871 | 0.441 (1.14) | 0.612 (5.42) |
| 2014- | T3 to-expiry on P_b1 | 2872 | 0.720 (1.20) | 0.548 (1.77) |
| 2014- | T3 to-expiry on P_b2 | 2585 | 0.321 (0.65) | 0.570 (6.51) |
| 2014- | T4 5-day change on P_new | 2877 | -0.029 (-0.24) | -0.137 (-1.20) |
| 2014- | T4 5-day change on P_b1 | 2878 | 0.001 (0.01) | -0.231 (-1.82) |
| 2014- | T4' unit-slope form on P_new·5/h | 2877 | 0.012 (0.10) | -0.744 (-1.61) |
| 2014- | next-day change on P_new (diagnostic) | 2877 | 0.002 (0.05) | -0.032 (-0.91) |
| 2014- | T5 MZ: y_log on fc_new (ideal 0, 1) | 2871 | -0.004 (-0.27) | 0.794 (6.52) |
| 2014- | T5 MZ: y_log on fc_b1 (ideal 0, 1) | 2872 | -0.026 (-1.53) | 1.823 (8.25) |
| 2014- | T5 MZ: y_log on fc_b2 (ideal 0, 1) | 2585 | 0.005 (0.31) | 0.708 (7.32) |

### Lead diagnostic (added after the first run; not a rule): the to-expiry and 5-day lines without the 2020-02-19..2020-04-03 window, and with P winsorised at the 1st/99th percentiles

| sample | line | n | intercept (t) | slope (t) |
|---|---|---|---|---|
| full | T3 ex-2020-03 on P_new | 2995 | 0.602 (1.94) | 0.643 (5.10) |
| full | T3 winsorised P_new | 3028 | 0.466 (1.33) | 0.628 (3.93) |
| full | T4 ex-2020-03 on P_new | 3001 | -0.087 (-1.24) | -0.160 (-3.72) |
| full | T3 ex-2020-03 on P_b1 | 2996 | 1.053 (2.92) | 0.244 (1.50) |
| full | T3 winsorised P_b1 | 3029 | 0.679 (1.16) | 0.566 (1.81) |
| full | T4 ex-2020-03 on P_b1 | 3002 | -0.249 (-3.01) | -0.003 (-0.06) |
| full | T1 encompassing vs B1 ex-2020-03: λ_new | 2995 | -0.014 (-0.98) | λ_new 0.835 (3.37), λ_B 0.240 (0.42) |
| 2014- | T3 ex-2020-03 on P_new | 2838 | 0.586 (1.76) | 0.649 (5.03) |
| 2014- | T3 winsorised P_new | 2871 | 0.440 (1.17) | 0.636 (3.98) |
| 2014- | T4 ex-2020-03 on P_new | 2844 | -0.068 (-0.90) | -0.165 (-3.74) |
| 2014- | T3 ex-2020-03 on P_b1 | 2839 | 1.079 (2.83) | 0.250 (1.51) |
| 2014- | T3 winsorised P_b1 | 2872 | 0.686 (1.11) | 0.578 (1.80) |
| 2014- | T4 ex-2020-03 on P_b1 | 2845 | -0.247 (-2.83) | -0.004 (-0.08) |
| 2014- | T1 encompassing vs B1 ex-2020-03: λ_new | 2838 | -0.013 (-0.87) | λ_new 0.827 (3.31), λ_B 0.237 (0.41) |

Rank IC of P_new: 1-day -0.110, 5-day -0.158 (n 3034); P_b1: 1-day -0.038, 5-day -0.034.

## T6 — prior art

corr(P_new, P_b1) +0.324 (rank +0.460); corr(P_new, slope) -0.273; corr(P_new, P_b2) +0.925; corr(P_new, F1 z) +0.119 (n 3008); corr(E_new − E_b1, VIX − E_b1) -0.823.

## T7 — declared diagnostics: CFTC.VX dealer net / open interest (latest report with available_ts <= D+1 08:00 America/Chicago)

Reports matched: 3035 of 3035 dates; staleness (decision − report as-of) median 8 days, max 87. Dealer net/OI mean +0.084 sd 0.099; leveraged-funds net/OI mean -0.160.

| sample | regression | n | intercept (t) | slope (t) |
|---|---|---|---|---|
| full | P_new on dealer_net_oi | 3034 | 1.395 (9.43) | -3.132 (-3.56) |
| full | settle_D − SOQ_T on dealer_net_oi | 3029 | 1.570 (3.71) | -4.991 (-1.55) |
| full | settle_D − SOQ_T on P_new + dealer_net_oi | 3028 | 0.752 (1.84) | P 0.585 (4.75), x -3.154 (-0.97) |
| full | P_new on lev_net_oi | 3034 | 0.521 (4.57) | -3.828 (-6.26) |
| full | settle_D − SOQ_T on lev_net_oi | 3029 | 0.613 (1.11) | -3.361 (-1.43) |
| full | settle_D − SOQ_T on P_new + lev_net_oi | 3028 | 0.303 (0.57) | P 0.594 (5.34), x -1.090 (-0.51) |
| 2014- | P_new on dealer_net_oi | 2877 | 1.396 (9.33) | -2.398 (-2.51) |
| 2014- | settle_D − SOQ_T on dealer_net_oi | 2872 | 1.576 (3.70) | -5.131 (-1.34) |
| 2014- | settle_D − SOQ_T on P_new + dealer_net_oi | 2871 | 0.743 (1.79) | P 0.595 (4.96), x -3.698 (-0.98) |
| 2014- | P_new on lev_net_oi | 2877 | 0.443 (3.87) | -5.047 (-7.87) |
| 2014- | settle_D − SOQ_T on lev_net_oi | 2872 | 0.557 (1.00) | -4.104 (-1.61) |
| 2014- | settle_D − SOQ_T on P_new + lev_net_oi | 2871 | 0.291 (0.55) | P 0.598 (5.44), x -1.092 (-0.46) |

### Stress dates (debate-3 T0 list) and the non-spike window: the premium under each forecast

| D | VIX | contract | h | settle | E_b1 | P_b1 | E_new | P_new | z_new | s_new |
|---|---|---|---|---|---|---|---|---|---|---|
| 2018-01-26 | 11.08 | VX.F.2018-02-14 | 13 | 12.32 | 11.84 | +0.48 | 12.47 | -0.14 | -0.07 | 0.171 |
| 2018-01-29 | 13.84 | VX.F.2018-02-14 | 12 | 13.53 | 14.40 | -0.88 | 13.42 | +0.11 | +0.05 | 0.169 |
| 2018-02-01 | 13.47 | VX.F.2018-03-21 | 33 | 13.43 | 14.62 | -1.19 | 13.18 | +0.25 | +0.10 | 0.196 |
| 2018-02-02 | 17.31 | VX.F.2018-03-21 | 32 | 14.97 | 17.83 | -2.85 | 13.82 | +1.15 | +0.43 | 0.196 |
| 2018-02-05 | 37.32 | VX.F.2018-03-21 | 31 | 27.98 | 32.91 | -4.94 | 16.89 | +11.08 | +3.33 | 0.197 |
| 2020-02-14 | 13.68 | VX.F.2020-03-18 | 22 | 15.43 | 14.63 | +0.80 | 14.31 | +1.12 | +0.37 | 0.214 |
| 2020-02-19 | 14.38 | VX.F.2020-03-18 | 20 | 15.38 | 15.18 | +0.19 | 14.36 | +1.01 | +0.33 | 0.210 |
| 2020-02-21 | 17.08 | VX.F.2020-03-18 | 18 | 16.93 | 17.49 | -0.57 | 15.47 | +1.45 | +0.46 | 0.206 |
| 2020-02-24 | 25.03 | VX.F.2020-03-18 | 17 | 20.07 | 24.20 | -4.12 | 17.99 | +2.09 | +0.57 | 0.204 |
| 2020-02-25 | 27.85 | VX.F.2020-03-18 | 16 | 22.23 | 26.55 | -4.33 | 19.49 | +2.74 | +0.69 | 0.202 |
| 2020-02-27 | 39.16 | VX.F.2020-03-18 | 14 | 26.27 | 35.84 | -9.57 | 23.56 | +2.71 | +0.58 | 0.200 |
| 2020-02-28 | 40.11 | VX.F.2020-03-18 | 13 | 26.32 | 36.76 | -10.44 | 24.82 | +1.51 | +0.31 | 0.199 |
| 2020-03-06 | 41.94 | VX.F.2020-04-15 | 27 | 30.32 | 35.95 | -5.62 | 22.00 | +8.33 | +1.62 | 0.234 |
| 2022-01-03 | 16.60 | VX.F.2022-02-16 | 31 | 21.41 | 17.43 | +3.98 | 18.99 | +2.42 | +0.45 | 0.284 |
| 2022-01-21 | 28.85 | VX.F.2022-02-16 | 18 | 27.31 | 27.21 | +0.10 | 25.44 | +1.86 | +0.30 | 0.244 |
| 2024-07-26 | 16.39 | VX.F.2024-08-21 | 18 | 16.18 | 17.00 | -0.82 | 16.64 | -0.47 | -0.12 | 0.230 |
| 2024-08-02 | 23.39 | VX.F.2024-08-21 | 13 | 21.85 | 22.96 | -1.11 | 22.11 | -0.26 | -0.06 | 0.206 |
| 2024-08-05 | 38.57 | VX.F.2024-08-21 | 12 | 32.10 | 35.56 | -3.46 | 32.72 | -0.62 | -0.09 | 0.201 |
| 2025-03-28 | 21.65 | VX.F.2025-04-16 | 13 | 20.98 | 21.47 | -0.49 | 21.45 | -0.47 | -0.11 | 0.208 |
| 2025-04-03 | 30.02 | VX.F.2025-05-21 | 33 | 24.19 | 27.09 | -2.90 | 23.38 | +0.81 | +0.13 | 0.263 |
| 2025-04-04 | 45.31 | VX.F.2025-05-21 | 32 | 28.52 | 36.87 | -8.35 | 28.06 | +0.46 | +0.06 | 0.264 |
| 2025-04-08 | 52.33 | VX.F.2025-05-21 | 30 | 31.43 | 41.40 | -9.97 | 30.51 | +0.93 | +0.11 | 0.264 |

Non-spike window 2021-09-02..2022-03-07 (128 dates): P_b1 mean +1.76 (share > 0: 0.88, share >= 1: 0.76); P_new mean +1.99 (share > 0: 1.00); z_new mean +0.37 (share >= 0.33: 0.65, share <= 0: 0.00); realised settle_D − SOQ_T mean +1.07.
| month | VIX | P_b1 | P_new | z_new | y_exp |
|---|---|---|---|---|---|
| 2021-09 | +20.01 | +1.48 | +1.46 | +0.28 | +6.22 |
| 2021-10 | +17.87 | +2.18 | +1.93 | +0.41 | +4.19 |
| 2021-11 | +18.50 | +2.08 | +1.48 | +0.29 | +0.35 |
| 2021-12 | +21.35 | +1.95 | +1.84 | +0.36 | +0.68 |
| 2022-01 | +23.18 | +1.43 | +2.15 | +0.40 | -2.23 |
| 2022-02 | +25.75 | +1.45 | +2.55 | +0.43 | -5.51 |
| 2022-03 | +32.59 | +1.53 | +4.42 | +0.59 | +10.18 |

## Stage-1 rules (Critic R2 (d), applied verbatim)

| rule | line | values | result |
|---|---|---|---|
| S1-1 | λ_new vs B1, t >= 2 | full: λ 0.568 t 1.72, 2014-: λ 0.558 t 1.68 | FAIL |
| S1-2 | λ_new vs B2, t >= 2 | 2014- (B2 sample 2015-02-20-): λ 0.485 t 1.22 | FAIL |
| S1-3 | DM >= 0 vs B1 and B2 | full: B1 +0.00296 (t +0.86), 2014-: B1 +0.00286 (t +0.79); 2014-: B2 +0.00141 (t +0.70) | PASS |
| S1-4 | to-expiry b in [0.5, 1.5], t >= 2 | full: b 0.605 t 5.34, 2014-: b 0.612 t 5.42 | PASS |
| S1-5 | 5-day slope < 0, t <= -2 | full: b -0.133 t -1.18, 2014-: b -0.137 t -1.20 | FAIL |
| S1-6 | corr(P_new, P_b1) < 0.95 | 0.324 | PASS |

**Stage 1 FAIL — the debate ends here (KILL, forecast-fails); Stage 2 is not run.** RSS 4.80 GB.

