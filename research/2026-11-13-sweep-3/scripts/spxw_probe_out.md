# SPXW probe output — `Store.as_of` only, snapshot `c8932b486a63…`, as-of 2025-06-30 23:59:59+00:00; UNVALIDATED

## (1) Coverage of the SPXW chain, 2022-07-01 .. 2022-12-30

- Sessions 127; SPXW expiries inside the window 127; per week: 1×1, 4×4, 5×22 (count × weeks); weekdays of expiry: Friday 27, Tuesday 26, Wednesday 26, Thursday 25, Monday 23.
- Sessions without an SPXW expiry: 0 ().
- Strikes listed per expiry (max over sessions, expiries in window): median 167, p10 145, p90 268; all expiries in the table: 163 (last 2023-12-29).
- Strikes within ±5 % of spot with bid > 0 on BOTH sides on the session before expiry (DTE 1): median 76 per expiry.

| DTE bucket | rows | share bid > 0 | share bid > 0, |K/S − 1| ≤ 5 % | median (ask − bid) / mid, ATM ±1 % | share OI > 0 | median OI, ATM ±2 % | median volume, ATM ±2 % |
|---|---|---|---|---|---|---|---|
| 0 (expiry day) | 49,098 | 0.504 | 0.508 | 0.388 | 0.855 | 662 | 10,068 |
| 1 | 38,610 | 0.747 | 0.954 | 0.016 | 0.829 | 242 | 1,510 |
| 2–7 | 186,018 | 0.873 | 0.996 | 0.010 | 0.816 | 112 | 124 |
| 8–30 | 552,244 | 0.949 | 1.000 | 0.007 | 0.730 | 23 | 8 |
| 31–90 | 432,076 | 0.974 | 1.000 | 0.005 | 0.765 | 47 | 3 |
| > 90 | 362,506 | 0.986 | 1.000 | 0.005 | 0.654 | 18 | 0 |

- Total SPXW rows read 1,620,552; share bid > 0 0.937; share with both bid and ask > 0 0.937.
- `settlement_time` values: SPXW {'PM': 1620552}; SPX root {'AM': 822399}. Expiry-day rows (date = expiry) for SPXW: 49,098 (3.030% of SPXW rows); with bid > 0 0.504.
- Third Fridays in the window: ['2022-07-15', '2022-08-19', '2022-09-16', '2022-10-21', '2022-11-18', '2022-12-16']; SPXW PM expiry on each: True; SPX-root AM expiry on each: True.

## (2) Londono–Samadi treatment − control implied-variance gap (EOD mids, 7–21 days before the control expiry)

Pairs (P, D) of consecutive daily SPXW expiries with D = P + 1 day: 99; with ≥ 1 measurement date: 96; releases among them 15: 2022-07-13 CPI, 2022-07-27 FOMC, 2022-08-05 NFP, 2022-08-10 CPI, 2022-09-02 NFP, 2022-09-13 CPI, 2022-09-21 FOMC, 2022-10-07 NFP, 2022-10-13 CPI, 2022-11-02 FOMC, 2022-11-04 NFP, 2022-11-10 CPI, 2022-12-02 NFP, 2022-12-13 CPI, 2022-12-14 FOMC.

| sample | n ev / placebo | gap σ(E₂) − σ(E₁), event mean (vol pts) | placebo mean | **event − placebo (NW t)** | fwd-day vol event / placebo | fwd-day variance ratio event / placebo |
|---|---|---|---|---|---|---|
| all releases | 15 / 81 | +1.39 | +0.23 | **+1.16 (5.53)** | 35.9 / 25.4 | 2.01 |
| FOMC | 4 / 81 | +1.72 | +0.23 | **+1.49 (12.63)** | 39.4 / 25.4 | 2.36 |
| CPI | 6 / 81 | +1.87 | +0.23 | **+1.63 (5.76)** | 38.8 / 25.4 | 2.32 |
| NFP | 5 / 81 | +0.57 | +0.23 | **+0.34 (2.43)** | 29.5 / 25.4 | 1.35 |
| all, adjacent-release pairs dropped | 14 / 72 | +1.37 | +0.23 | **+1.13 (5.31)** | 35.7 / 25.1 | 2.04 |

Per release: 2022-07-13 CPI gap +1.71 vp, fwd 36.6 % (n_t 2); 2022-07-27 FOMC gap +2.03 vp, fwd 40.1 % (n_t 7); 2022-08-05 NFP gap +0.28 vp, fwd 23.8 % (n_t 7); 2022-08-10 CPI gap +1.11 vp, fwd 29.5 % (n_t 7); 2022-09-02 NFP gap +0.36 vp, fwd 22.8 % (n_t 7); 2022-09-13 CPI gap +1.59 vp, fwd 36.4 % (n_t 5); 2022-09-21 FOMC gap +1.38 vp, fwd 35.2 % (n_t 7); 2022-10-07 NFP gap +0.40 vp, fwd 33.5 % (n_t 7); 2022-10-13 CPI gap +1.79 vp, fwd 42.5 % (n_t 6); 2022-11-02 FOMC gap +1.69 vp, fwd 44.6 % (n_t 11); 2022-11-04 NFP gap +0.69 vp, fwd 36.8 % (n_t 11); 2022-11-10 CPI gap +1.69 vp, fwd 45.0 % (n_t 11); 2022-12-02 NFP gap +1.11 vp, fwd 30.4 % (n_t 10); 2022-12-13 CPI gap +3.30 vp, fwd 43.1 % (n_t 10); 2022-12-14 FOMC gap +1.79 vp, fwd 37.9 % (n_t 10)

## (3) MinBTL arithmetic (Bailey et al. exact E[max_N], `src.backtest.stats.minbtl`)

- T = 3.0 y: N_max at SR 0.5 = 3
- T = 5.45 y: N_max at SR 0.5 = 4
- MinBTL(N = 3, SR 0.5) = 2.91 y
- MinBTL(N = 3, SR 0.8) = 1.14 y
- MinBTL(N = 1, SR 0.5) = 0.00 y

Peak RSS 3.45 GB
