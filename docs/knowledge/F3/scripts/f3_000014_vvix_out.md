# F3-000014 R3 output — VVIX state → next-week same-contract VX return (Stage 1; Store.as_of, snapshot 20163b17e003)

Rules: R1 79c8fec, R2 6f6dc2d (both before this script). Calendar = VX settle dates 2013-05-20..2025-06-27 (3049 sessions). Weekly D = last VX session of each ISO week; y = settle(D+6)/settle(D+1) − 1 of the nearest VX.F with ≥ 10 sessions in (D+1, T]. NW lags 4. UNVALIDATED (CLAUDE.md rule 6).

## K0

| rule | value | status |
|---|---|---|
| K0-d calendar | VX sessions with no VVIX or VIX row: 3 / 3049 = 0.0010; VIX rows on non-VX dates in range: 23 (2022-05-30, 2022-06-20, 2022-07-04, 2022-09-05, 2022-11-24, 2023-01-16, 2023-02-20, 2023-05-29 …); VVIX rows on non-VX dates: 0 | ok |
| K0-a coverage A 2013-05..2023-12 | valid weeks 553 / 554 = 0.998 | ok |
| K0-a coverage B 2016..2023 | valid weeks 417 / 417 = 1.000 | ok |
| K0-a coverage C 2013-05..2025-06 | valid weeks 628 / 630 = 0.997 | ok |
| K0-b causality | all index reads available_ts ≤ cutoff (asserted); regressors dated D; B1 pairs t+h ≤ D (F3-000003 construction); S1-b fits on weeks with exit ≤ D (asserted below) | ok |
| K0-c size B | 417 valid weeks | ok |

Descriptives (A, valid weeks): y mean -0.0083, sd 0.1247; VVIX mean 96.8, sd 17.29; corr(VVIX, lnVIX) 0.72, corr(VVIX, P) -0.09, corr(lnVIX, P) -0.00; median h 22 sessions.

## S1-c — the state on the stress dates (cheapest line)

| spike | date (VX session used) | VVIX | VIX | P_D | e (VVIX resid.) | med_raw | med_res | G_raw | G_res |
|---|---|---|---|---|---|---|---|---|---|
| 2018-02 | 2018-02-01 (2018-02-01) | 105.77 | 13.47 | -1.19 | +18.15 | 91.22 | +16.29 | SHORT | SHORT |
| 2020-02 | 2020-02-21 (2020-02-21) | 104.86 | 17.08 | -0.57 | +7.91 | 92.80 | +1.74 | SHORT | SHORT |
| 2020-02 | 2020-02-24 (2020-02-24) | 112.72 | 25.03 | -4.12 | +2.33 | 92.90 | +1.75 | SHORT | SHORT |
| 2024-08 | 2024-08-02 (2024-08-02) | 136.81 | 23.39 | -1.11 | +27.86 | 84.62 | -4.92 | SHORT | SHORT |
| 2025-04 | 2025-04-03 (2025-04-03) | 119.48 | 30.02 | -2.90 | +0.43 | 98.12 | +2.13 | SHORT | long |

Spikes on which the gate says SHORT VX: G_raw 4/4 (2018-02, 2020-02, 2024-08, 2025-04); G_res 3/4 (2018-02, 2020-02, 2024-08). **S1-c FAIL** (KILL if either gate ≥ 2).

Non-spike window 2021-09-02..2022-03-07 (128 VX sessions): G_raw short 0.62 of sessions, G_res short 0.60; mean VVIX 120.1 (whole-calendar mean 96.9), mean e +11.84.

Path around the spikes (descriptive): VVIX / G_raw / G_res on the sessions D−5..D+5 of each spike date

- 2018-02: 2018-01-25 102 SS; 2018-01-26 99 SS; 2018-01-29 110 SS; 2018-01-30 113 SS; 2018-01-31 108 SS; 2018-02-01 106 SS; 2018-02-02 126 SS; 2018-02-05 177 SS; 2018-02-06 161 SS; 2018-02-07 159 SS; 2018-02-08 181 SS
- 2020-02: 2020-02-14 98 SS; 2020-02-18 101 SS; 2020-02-19 96 SS; 2020-02-20 99 SS; 2020-02-21 105 SS; 2020-02-24 113 SS; 2020-02-25 121 SS; 2020-02-26 113 Sl; 2020-02-27 118 Sl; 2020-02-28 126 Sl; 2020-03-02 115 Sl
- 2024-08: 2024-07-26 95 SS; 2024-07-29 94 SS; 2024-07-30 100 SS; 2024-07-31 94 SS; 2024-08-01 111 SS; 2024-08-02 137 SS; 2024-08-05 173 SS; 2024-08-06 150 SS; 2024-08-07 151 SS; 2024-08-08 134 SS; 2024-08-09 115 SS
- 2025-04: 2025-03-27 90 ll; 2025-03-28 102 Sl; 2025-03-31 99 Sl; 2025-04-01 98 ll; 2025-04-02 118 SS; 2025-04-03 119 Sl; 2025-04-04 147 SS; 2025-04-07 153 SS; 2025-04-08 171 SS; 2025-04-09 142 SS; 2025-04-10 157 SS

## S1-a — y on [1, VVIX_D, ln VIX_D, P_D] (NW t, 4 lags)

| sample | n | b_VVIX (t) | per-sd b_VVIX | b_lnVIX (t) | b_P (t) | const (t) |
|---|---|---|---|---|---|---|
| A 2013-05..2023-12 | 553 | -0.00001 (-0.02) | -0.0001 | -0.0284 (-0.84) | -0.0053 (-0.69) | +0.0782 (+1.27) |
| B 2016..2023 | 417 | -0.00008 (-0.17) | -0.0013 | -0.0160 (-0.45) | -0.0074 (-0.82) | +0.0541 (+0.84) |
| C 2013-05..2025-06 | 628 | -0.00017 (-0.41) | -0.0030 | -0.0267 (-0.83) | -0.0051 (-0.78) | +0.0905 (+1.59) |

**S1-a FAIL** (needs t ≤ −2 on A AND B).

Variants (reported, no verdict): b_VVIX (t)

| sample | VVIX only | VVIX + lnVIX | ex-2020-02-19..04-03 | y winsorised 1/99 % | target in VX points | 1-session y (D+1→D+2) | second contract |
|---|---|---|---|---|---|---|---|
| A 2013-05..2023-12 | -0.00036 (-1.27) | +0.00007 (+0.19) | +0.00019 (+0.50) | -0.00011 (-0.34) | -0.00759 (-0.81) | -0.00012 (-0.91) | +0.00010 (+0.34) |
| B 2016..2023 | -0.00027 (-0.74) | +0.00007 (+0.17) | +0.00020 (+0.46) | -0.00013 (-0.37) | -0.01125 (-0.94) | -0.00017 (-1.20) | +0.00008 (+0.24) |
| C 2013-05..2025-06 | -0.00049 (-1.72) | -0.00009 (-0.22) | +0.00003 (+0.07) | -0.00020 (-0.62) | -0.01155 (-1.15) | -0.00018 (-1.38) | -0.00007 (-0.21) |

## S1-d — beta line

Contemporaneous hedge ratio on A: y on r_ES slope β = -3.899 (t -7.36), corr -0.73, n 553.

| sample | (i) r_ES on regressors: b_VVIX (t), per-sd | (ii) y_h = y − β r_ES: b_VVIX (t) [binding] | y_h causal β: b_VVIX (t) | r_ES: b_lnVIX (t), b_P (t) |
|---|---|---|---|---|
| A 2013-05..2023-12 | +0.000148 (+1.23), +0.0026 | +0.00057 (+1.46) n 553 | +0.00089 (+1.45) n 500 | +0.0032 (+0.50), +0.00116 (+0.61) |
| B 2016..2023 | +0.000185 (+1.12), +0.0032 | +0.00065 (+1.31) n 417 | +0.00085 (+1.26) n 417 | +0.0002 (+0.03), +0.00206 (+0.96) |
| C 2013-05..2025-06 | +0.000140 (+1.20), +0.0024 | +0.00037 (+0.96) n 628 | +0.00060 (+1.03) n 575 | +0.0046 (+0.75), +0.00080 (+0.46) |

**S1-d FAIL** (needs b_VVIX t ≤ −2 on y_h on A AND B).

## S1-b — encompassing vs B1 (expanding OOS forecasts, fits on weeks with exit ≤ D, min 26 weeks)

First OOS week 2013-11-29.

| sample | n | λ_new (t) | λ_B1 (t) | variant vs [1, lnVIX, P]: λ_new (t) | OOS R² f_new | OOS R² f_B1 | OOS R² f_B1v |
|---|---|---|---|---|---|---|---|
| full (OOS to 2025-06) | 601 | +0.561 (+3.52) | -1.827 (-1.86) | -0.924 (-0.94) | -0.0293 | -0.0200 | -0.0195 |
| 2014-25 | 596 | +0.580 (+3.54) | -1.890 (-1.91) | -0.941 (-0.96) | -0.0289 | -0.0196 | -0.0190 |
| A | 526 | +0.531 (+3.28) | -2.035 (-1.90) | -0.907 (-0.92) | -0.0381 | -0.0239 | -0.0260 |
| B | 417 | +0.546 (+2.48) | -2.472 (-1.81) | -1.638 (-1.35) | -0.0467 | -0.0223 | -0.0307 |

(OOS R² against the expanding historical mean of y; NaN-first weeks excluded.)

**S1-b PASS** (needs λ_new t ≥ 2 on full AND 2014-25).

## Secondary — VIX-option IV slope (R-Papers-029; sign NOT read; descriptive, two-sided, no verdict)

Coverage: 395 / 553 A-weeks to 2023-12-29 (0.71); read time 7.0 s; slope mean -0.001, corr(slope, VVIX) +0.01.

| sample (to 2023-12) | b_slope alone (t) | b_slope with VVIX, lnVIX, P (t) | b_VVIX in that regression (t) |
|---|---|---|---|
| A 2013-05..2023-12 (n 395) | -0.0056 (-1.23) | -0.0053 (-1.33) | -0.00018 (-0.43) |
| B 2016..2023 (n 299) | -0.0047 (-0.76) | -0.0058 (-1.05) | -0.00039 (-0.73) |

## Rule table

| rule | result | status |
|---|---|---|
| K0 | K0-d 0.0010; K0-a A 0.998 / B 1.000; K0-c B 417 | ok |
| S1-c | G_raw 4/4, G_res 3/4 spikes short | FAIL |
| S1-a | A t -0.02, B t -0.17 (C -0.41) | FAIL |
| S1-d | y_h A t +1.46, B t +1.31 | FAIL |
| S1-b | λ_new full t +3.52, 2014-25 t +3.54 | PASS |

**Verdict by the R2 rule: KILL — first failing rule S1-c (all failing: S1-c, S1-a, S1-d)**

Wall time 16.2 s; peak RSS 2.54 GB.
