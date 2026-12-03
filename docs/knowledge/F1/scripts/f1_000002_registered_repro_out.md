# F1-000002 reproduction with the registered har4_log_fc_1d (as-of 2025-06-30 23:59:59+00:00, store data/canonical)

Registered function evaluated at 10:01:01 ET of every session (O_d point-in-time: 29 returns, labels 09:31-10:00;
the F1 script's O_d also counted the 10:00->10:01 return). Thresholds from f1_000002_stability_out.md (baseline row).

| n | first_oos | last | QLIKE_fc | QLIKE_rw | QLIKE_vix_adj | years_beat_rw | MZ_slope | DM_t_vs_vix_adj | DM_t_vs_rw |
|---|---|---|---|---|---|---|---|---|---|
| 3306 | 2012-05-04 | 2025-06-27 | 0.2564 | 0.4024 | 0.3260 | 14/14 | 0.8481 | -3.9588 | -10.4393 |

- QLIKE within 0.2557 +- 0.002: PASS
- beats rw every year: PASS
- MZ slope in [0.7, 1.3]: PASS
- DM t vs vix_adj <= -3: PASS

4401 evaluations in 513 s (117 ms per call incl. the shared fetch).
