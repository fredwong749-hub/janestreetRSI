# F1-000002 stability output (as-of 2025-06-30 23:59:59+00:00, store /home/fredw/quant/quant-vol-rsi/data/canonical)

## Sensitivity of the rolling log-HAR4 (window 1000 unless stated) to the fixed-rule choices
|  | n | first_oos | QLIKE_fc | QLIKE_rw | QLIKE_vix_adj | years_beat_rw | MZ_slope | DM_t_vs_vix_adj | DM_t_vs_rw |
|---|---|---|---|---|---|---|---|---|---|
| baseline (NaN on missing 10:00, early close unscaled, s2/2 on) | 3306 | 2012-05-04 | 0.2557 | 0.4024 | 0.3260 | 14/14 | 0.8514 | -3.9854 | -10.5291 |
| bridge missing 10:00 bar | 3377 | 2012-01-24 | 0.2542 | 0.4016 | 0.3240 | 14/14 | 0.8516 | -4.0398 | -10.7872 |
| rescale early-close windows | 3306 | 2012-05-04 | 0.2550 | 0.4002 | 0.3248 | 14/14 | 0.8557 | -3.9877 | -10.6484 |
| s2/2 correction off | 3306 | 2012-05-04 | 0.2905 | 0.4024 | 0.3260 | 14/14 | 1.0570 | -2.0281 | -8.5063 |
| window 750 | 3556 | 2011-04-04 | 0.2484 | 0.3945 | 0.3171 | 15/15 | 0.8035 | -4.1913 | -10.8256 |
| window 1250 | 3056 | 2013-05-06 | 0.2642 | 0.4154 | 0.3386 | 13/13 | 0.9251 | -3.9287 | -10.0797 |

## Lookback sufficiency: calendar days spanned by the last 1000 complete (d, d+1) pairs plus the 22-session components
min 1480, median 1484, max 1496 days over 3368 decision sessions; registry lookback 1,500 days covers the maximum: yes

## NaN frequency in the ES window (2010-06-07..2025-06-30)
sessions 3790; Y NaN 2; O NaN 0; sessions without a 10:00 bar 1: 2011-08-08

## S4 (Critic R2): wall time of ONE online-style evaluation of the forecast (Lead's reference implementation, upper bound)
`time_one_call` in `f1_000002_stability.py`: Store.as_of fetch of the lookback window + chain build (incl. the per-session
registered `rv_rth_30m` calls) + rolling-1000 log OLS + forecast.

| T | fetch_s | chain_s | ols_s | total_s | n_sessions | n_pairs | forecast (daily variance) |
|---|---|---|---|---|---|---|---|
| 2024-06-14 14:01:01Z | 0.731 | 2.216 | 0.003 | 2.950 | 1105 | 1082 | 3.0e-05 |
| 2020-03-16 14:01:01Z | 0.641 | 1.814 | 0.002 | 2.456 | 1101 | 1077 | 8.0e-03 |

The chain build is dominated by the Python loop over sessions calling `rv_rth_30m` (vectorisable: the B6 twin computes the
same windows for all sessions in milliseconds). The Store fetch alone is 0.64-0.73 s, so an A12 parity run of 10,000
samples costs 2-3 hours even with a fast function.
