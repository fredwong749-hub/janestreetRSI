# F2-000008 falsification output (Lead, debate 8 R3; run 2026-11-12; Store.as_of only; UNVALIDATED stand-ins)

KILL rule (copied before the run, Critic R2 commit e7cdd08): KILL(G0) = ANY of: (1) mean S(2014-23) < 10 bp per event; (2) beta1 on D_exp (r_win, robust t): t < 2.0 on 2010-23 OR on 2014-23; (3) book alpha (daily net-1x PnL / notional on r_es, HAC 5): t < 2.0 on 2014-23 OR on 2010-23; (4) permutation p(2010-23) > 0.05; (5) paired t(S - S_shift, 2010-23) < 2.0 OR max(SR_net1(L), SR_net1(Sh)) >= SR_net1(G0); (6) mean S(2016-23) < 30 bp OR HAC t(2016-23) < 2.0; (7) SR_net1 < 0.773; (8) SR_net2 < 0.3 OR SR_net3 <= 0; (9) DD10 > 15 %; (10) ES97.5(active) > 3.0 sd(active); (11) top-5 > 25 % OR positive years < 10 of 16; (12) DSR_judge < 0.95 at N = 3. REVISE = KILL(G0) AND some V in {G1, G2} has every clause false on its own event set and series AND DSR(V) >= 0.95. PASS = KILL(G0) false.

## 0. Coverage

NYSE days in the ES window 3789; events with a surprise 108 (2010-06-23..2023-12-13); sign(mps) > 0: 79, < 0: 29; ff1 = 0 on 38 events; mps_orth null on 6; windows spanning a roll 39; sign agreement with sign(mps): ed4 0.731, ff1 (non-zero) 0.614, mps_orth (non-null) 0.784, sp500_emini 0.537 (share where the equity move has the sign the rule trades)
maxrss after the panel 5.27 GB

## 1. Event table by era (bp per event; HAC(1) t across events; the rule's signed return S = -sign(mps) x window return)

| era | n | n_exp | r_win|contr_bp | r_win|exp_bp | S_bp | t_S | S_day0_bp | t_S_day0 | S_cc(pub)_bp | t_S_cc(pub) | S_5d_bp | t_S_5d | S_10d_bp | t_S_10d | S_shift_bp | t_S_shift | S_pre15_bp | t_S_pre15 | sd_S_bp | beta1_Dexp_bp | t_beta1 | beta0_bp | slope_per_0.01mps_bp | t_slope | t(S-S_shift) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2010-15 | 45.00 | 13.00 | 73.86 | 53.41 | -37.09 | -0.93 | 11.46 | 0.73 | -48.56 | -1.31 | -7.21 | -0.24 | -44.29 | -1.42 | -35.81 | -0.74 | -65.30 | -1.24 | 315.50 | -20.45 | -0.20 | 73.86 | 5.30 | 0.43 | -0.02 |
| 2016-19 | 32.00 | 11.00 | 35.71 | 94.17 | 8.94 | 0.22 | -1.72 | -0.28 | 10.66 | 0.25 | 17.97 | 0.54 | 62.07 | 1.44 | -0.62 | -0.02 | -55.29 | -1.17 | 255.37 | 58.47 | 0.80 | 35.71 | -5.16 | -0.59 | 0.17 |
| 2020-23 | 31.00 | 5.00 | 92.84 | 173.81 | -49.84 | -0.68 | 6.05 | 0.54 | -55.89 | -0.75 | -0.11 | -0.00 | -40.10 | -0.60 | -14.63 | -0.17 | -89.97 | -1.19 | 358.05 | 80.96 | 0.35 | 92.84 | -20.54 | -1.27 | -0.31 |
| 2014-23 | 79.00 | 22.00 | 65.36 | 96.14 | -20.39 | -0.57 | -1.36 | -0.24 | -19.03 | -0.51 | 5.34 | 0.22 | -3.03 | -0.09 | -9.00 | -0.23 | -70.02 | -1.89 | 297.96 | 30.77 | 0.40 | 65.36 | -11.21 | -1.10 | -0.21 |
| 2016-23 | 63.00 | 16.00 | 67.31 | 119.06 | -19.98 | -0.48 | 2.11 | 0.33 | -22.09 | -0.51 | 9.07 | 0.32 | 11.79 | 0.29 | -7.51 | -0.16 | -72.36 | -1.63 | 309.05 | 51.74 | 0.56 | 67.31 | -13.76 | -1.20 | -0.19 |
| 2010-23 | 108.00 | 29.00 | 69.97 | 89.63 | -27.11 | -0.91 | 6.00 | 0.80 | -33.12 | -1.11 | 2.29 | 0.11 | -11.57 | -0.42 | -19.30 | -0.57 | -69.42 | -2.05 | 310.40 | 19.66 | 0.28 | 69.97 | -10.22 | -1.03 | -0.17 |

### Decay of the signed 15-day return S (bp per event, HAC 95 % CI)

- 2010-15: n 45, S -37.1 [-115.4, 41.2]; after contractionary (short) -73.9 (n 32), after expansionary (long) 53.4 (n 13); unconditional 15-day window mean 68.0
- 2016-19: n 32, S 8.9 [-70.8, 88.7]; after contractionary (short) -35.7 (n 21), after expansionary (long) 94.2 (n 11); unconditional 15-day window mean 55.8
- 2020-23: n 31, S -49.8 [-192.5, 92.8]; after contractionary (short) -92.8 (n 26), after expansionary (long) 173.8 (n 5); unconditional 15-day window mean 105.9
- 2016-23: n 63, S -20.0 [-102.0, 62.0]; after contractionary (short) -67.3 (n 47), after expansionary (long) 119.1 (n 16); unconditional 15-day window mean 80.5
- 2014-23: n 79, S -20.4 [-90.9, 50.1]; after contractionary (short) -65.4 (n 57), after expansionary (long) 96.1 (n 22); unconditional 15-day window mean 73.9
- 2010-23: n 108, S -27.1 [-85.5, 31.3]; after contractionary (short) -70.0 (n 79), after expansionary (long) 89.6 (n 29); unconditional 15-day window mean 75.2

### Permutation test (2,000 sign shuffles across events, seed 0): p = share of |mean S*| >= |mean S|

- 2010-23: observed -27.1 bp, permutation sd 25.7 bp, two-sided p 0.619
- 2016-23: observed -20.0 bp, permutation sd 32.4 bp, two-sided p 0.755
- 2014-23: observed -20.4 bp, permutation sd 29.7 bp, two-sided p 0.693

### Alternative sign sources (signed 15-day window mean, bp per event, HAC t; 2010-23 / 2016-23 / 2014-23)

- mps (G0): 2010-23 -27.1 (t -0.91, n 108); 2016-23 -20.0 (t -0.48, n 63); 2014-23 -20.4 (t -0.57, n 79)
- |mps|>=0.011 (G1): 2010-23 4.6 (t 0.12, n 68); 2016-23 26.5 (t 0.51, n 41); 2014-23 20.5 (t 0.47, n 52)
- ff1 (G2): 2010-23 7.4 (t 0.20, n 70); 2016-23 29.4 (t 0.79, n 48); 2014-23 33.2 (t 0.94, n 56)
- ed4: 2010-23 38.7 (t 1.28, n 102); 2016-23 58.3 (t 1.42, n 60); 2014-23 56.7 (t 1.63, n 76)
- mps_orth: 2010-23 13.2 (t 0.45, n 102); 2016-23 11.0 (t 0.26, n 57); 2014-23 0.7 (t 0.02, n 73)
- sp500_emini (momentum placebo): 2010-23 21.4 (t 0.74, n 107); 2016-23 64.3 (t 1.70, n 63); 2014-23 27.1 (t 0.79, n 79)
- all long (L): 2010-23 75.2 (t 2.80, n 108); 2016-23 80.5 (t 2.47, n 63); 2014-23 73.9 (t 2.56, n 79)
- all short (Sh): 2010-23 -75.2 (t -2.80, n 108); 2016-23 -80.5 (t -2.47, n 63); 2014-23 -73.9 (t -2.56, n 79)

## 2. Book stand-ins (1 lot; entry $11.08 at 15:01, exit $14.21 at 15:59, roll legs $28.42; NYSE-day series 2010-06-08..2025-06-30, zeros after 2023-12)

| book | active_days/yr | pos_days/yr | sides/yr | gross_$/yr | cost1_$/yr | SR_gross | SR_net1 | SR_net2 | SR_net3 | net1_total_$ | top5_share | pos_years | n_years |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 | 114.926 | 107.743 | 14.366 | -2435.036 | 255.310 | -0.166 | -0.183 | -0.201 | -0.218 | -40451.270 | inf | 5.000 | 16.000 |
| G1 | 72.361 | 67.838 | 9.045 | 805.582 | 169.149 | 0.070 | 0.055 | 0.040 | 0.026 | 9569.230 | 3.379 | 6.000 | 16.000 |
| G2 | 74.489 | 69.834 | 9.311 | 526.247 | 168.733 | 0.041 | 0.028 | 0.015 | 0.002 | 5375.480 | 6.148 | 6.000 | 16.000 |
| L | 114.926 | 107.743 | 14.366 | 7125.534 | 255.310 | 0.486 | 0.468 | 0.451 | 0.433 | 103298.730 | 0.340 | 9.000 | 16.000 |
| Sh | 114.926 | 107.743 | 14.366 | -7125.534 | 255.310 | -0.486 | -0.503 | -0.520 | -0.538 | -110976.270 | inf | 4.000 | 16.000 |
| P_spx | 113.862 | 106.746 | 14.233 | 3625.534 | 251.739 | 0.247 | 0.230 | 0.213 | 0.196 | 50727.425 | 0.787 | 8.000 | 16.000 |
| O_orth | 108.542 | 101.758 | 13.568 | 720.784 | 239.552 | 0.053 | 0.035 | 0.018 | 0.000 | 7235.670 | 4.507 | 7.000 | 16.000 |
| E4 | 108.542 | 101.758 | 13.568 | 4365.439 | 243.331 | 0.306 | 0.289 | 0.272 | 0.255 | 61978.850 | 0.560 | 8.000 | 16.000 |

### Alpha / beta of the daily net-1x PnL / notional on the ES day return (HAC 5)

| book | alpha_2014-23_bp/d | t_a_2014-23 | beta_2014-23 | t_b_2014-23 | alpha_2010-23_bp/d | t_a_2010-23 | beta_2010-23 | t_b_2010-23 |
|---|---|---|---|---|---|---|---|---|
| G0 | 0.070 | 0.056 | -0.168 | -3.658 | -0.116 | -0.107 | -0.162 | -3.755 |
| G1 | 0.663 | 0.647 | -0.049 | -1.521 | 0.369 | 0.398 | -0.059 | -1.717 |
| G2 | 0.450 | 0.402 | 0.073 | 2.066 | -0.138 | -0.142 | 0.056 | 1.633 |
| L | 0.751 | 0.684 | 0.369 | 5.872 | 0.379 | 0.387 | 0.400 | 7.571 |
| Sh | -0.920 | -0.837 | -0.369 | -5.873 | -0.587 | -0.599 | -0.400 | -7.572 |
| P_spx | 0.659 | 0.520 | 0.041 | 1.000 | 0.728 | 0.646 | -0.020 | -0.511 |
| O_orth | 0.361 | 0.306 | -0.085 | -2.258 | 0.626 | 0.585 | -0.055 | -1.494 |
| E4 | 1.534 | 1.246 | 0.043 | 1.093 | 0.989 | 0.902 | 0.027 | 0.729 |

### D9 (whole-series 10 % rescale on $1 M; ES97.5 on active days = position or fill, ruling 12)

| book | k_lots | DD10 | n_active | sd_active | ES975_active | ES975_over_sd | skew_active | worst5_%equity |
|---|---|---|---|---|---|---|---|---|
| G0 | 6.811 | 0.768 | 1728 | 0.009 | 0.028 | 2.961 | 0.258 | 2022-05-18 -5.5%, 2022-05-05 -5.2%, 2020-06-22 -5.0%, 2022-05-09 -4.5%, 2022-06-24 -4.1% |
| G1 | 8.648 | 0.429 | 1088 | 0.012 | 0.036 | 3.094 | 0.061 | 2022-05-18 -7.0%, 2022-05-05 -6.6%, 2022-05-09 -5.7%, 2022-06-24 -5.2%, 2018-12-26 -5.0% |
| G2 | 7.807 | 0.361 | 1120 | 0.012 | 0.035 | 3.008 | 0.070 | 2022-05-18 -6.3%, 2022-05-05 -6.0%, 2022-05-09 -5.1%, 2022-06-24 -4.7%, 2018-12-26 -4.5% |
| L | 6.814 | 0.203 | 1728 | 0.009 | 0.030 | 3.221 | -0.322 | 2020-06-11 -6.3%, 2022-05-18 -5.5%, 2022-05-05 -5.2%, 2022-05-09 -4.5%, 2022-06-16 -4.1% |
| Sh | 6.813 | 0.834 | 1728 | 0.009 | 0.027 | 2.897 | 0.323 | 2022-11-10 -7.0%, 2020-06-22 -5.0%, 2022-06-24 -4.1%, 2018-12-26 -4.0%, 2022-10-04 -3.9% |
| P_spx | 6.812 | 0.241 | 1712 | 0.009 | 0.028 | 2.979 | 0.320 | 2020-06-11 -6.3%, 2022-06-24 -4.1%, 2018-12-26 -4.0%, 2022-10-04 -3.9%, 2022-01-28 -3.6% |
| O_orth | 7.296 | 0.366 | 1632 | 0.010 | 0.030 | 3.120 | 0.036 | 2022-05-18 -5.9%, 2022-05-05 -5.6%, 2022-05-09 -4.8%, 2022-06-24 -4.4%, 2018-12-26 -4.2% |
| E4 | 7.017 | 0.346 | 1632 | 0.010 | 0.031 | 3.198 | -0.145 | 2020-06-11 -6.5%, 2022-05-18 -5.7%, 2022-05-05 -5.4%, 2022-05-09 -4.6%, 2022-06-24 -4.2% |

### D10 (observed top-5 share of net 1x vs the Gaussian null; 400 draws, seed 0)

- G0: n_active 1728, mean $-23, sd $1370, observed inf, Gaussian null 0.737
- G1: n_active 1088, mean $9, sd $1360, observed 3.379, Gaussian null 0.573
- G2: n_active 1120, mean $5, sd $1485, observed 6.148, Gaussian null 0.591
- L: n_active 1728, mean $60, sd $1368, observed 0.340, Gaussian null 0.199
- Sh: n_active 1728, mean $-64, sd $1368, observed inf, Gaussian null inf
- P_spx: n_active 1712, mean $30, sd $1376, observed 0.787, Gaussian null 0.307
- O_orth: n_active 1632, mean $4, sd $1316, observed 4.507, Gaussian null 0.486
- E4: n_active 1632, mean $38, sd $1368, observed 0.560, Gaussian null 0.284

### DSR (judge formula over the three GRID net-1x series G0/G1/G2)

| book | rho_bar | N_eff | V[SR]_ann | SR0_ann | SR_ann | DSR | DSR_prior0.5 |
|---|---|---|---|---|---|---|---|
| G0 | 0.385 | 2.230 | 0.017 | 0.080 | -0.183 | 0.154 | 0.001 |
| G1 | 0.385 | 2.230 | 0.017 | 0.080 | 0.055 | 0.461 | 0.017 |
| G2 | 0.385 | 2.230 | 0.017 | 0.080 | 0.028 | 0.419 | 0.013 |

## 3. Calendar years (net 1x $ per lot; 2024-25 are zero by construction)

| year | events | n_short | G0 | G1 | G2 | L | Sh | P_spx | O_orth | E4 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2010 | 5 | 3 | -3466 | -3888 | 2735 | -1441 | 1159 | -2401 | -1866 | -1866 |
| 2011 | 8 | 5 | 2341 | 1881 | -2167 | 10191 | -10709 | -2920 | 4191 | 4191 |
| 2012 | 8 | 7 | 2225 | -785 | -7037 | -525 | -50 | 2625 | 975 | -1400 |
| 2013 | 8 | 7 | -13463 | -3765 | -4664 | 7112 | -7688 | 4962 | 5337 | -5724 |
| 2014 | 8 | 7 | -5653 | -1078 | 3635 | 13147 | -13778 | -3953 | -3428 | 2847 |
| 2015 | 8 | 3 | -3928 | -5490 | -6103 | -703 | 72 | -9828 | -9128 | -2003 |
| 2016 | 8 | 4 | 5537 | 5537 | 13854 | 387 | -963 | -3813 | 5537 | 5537 |
| 2017 | 8 | 5 | -2050 | -2110 | 9179 | 7100 | -7675 | 725 | -3025 | -3025 |
| 2018 | 8 | 8 | 6066 | 7344 | 11429 | -6584 | 6066 | 4166 | 12441 | 11429 |
| 2019 | 8 | 4 | -300 | 977 | -6898 | 12525 | -13100 | 8925 | -300 | 2125 |
| 2020 | 7 | 7 | -26612 | -4438 | -206 | 26088 | -26612 | 18413 | -4677 | 13490 |
| 2021 | 8 | 8 | -29488 | -16168 | -8110 | 28912 | -29488 | -9438 | -6961 | -3436 |
| 2022 | 8 | 6 | -6463 | 12563 | -5773 | -488 | -88 | 39512 | 5012 | 5012 |
| 2023 | 8 | 5 | 38978 | 23166 | 9679 | 11753 | -12272 | 7928 | 7303 | 38978 |
| 2024 | 0 | 0 | -4177 | -4177 | -4177 | -4177 | 4148 | -4177 | -4177 | -4177 |
| 2025 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## 4. Stress windows (net 1x $ per lot; DD inside the window at the 10 % rescale)

### G0

|  | pos_days | gross_$ | net1x_$ | worst_day_$ | DD_in_window_10% |
|---|---|---|---|---|---|
| 2018-02 Volmageddon | 15.000 | 5775.000 | 5749.715 | -2475.000 | 0.053 |
| 2020-03 Covid | 2.000 | -100.000 | -114.205 | -812.500 | 0.000 |
| 2022 bear | 120.000 | -6175.000 | -6462.510 | -8125.000 | 0.313 |
| 2024-08 carry unwind | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2025-04 tariff | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2011-08 downgrade | 13.000 | 3237.500 | 3226.420 | -2637.500 | 0.027 |

### G1

|  | pos_days | gross_$ | net1x_$ | worst_day_$ | DD_in_window_10% |
|---|---|---|---|---|---|
| 2018-02 Volmageddon | 15.000 | 5775.000 | 5749.715 | -2475.000 | 0.067 |
| 2020-03 Covid | 2.000 | -100.000 | -114.205 | -812.500 | 0.000 |
| 2022 bear | 90.000 | 12800.000 | 12563.060 | -8125.000 | 0.211 |
| 2024-08 carry unwind | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2025-04 tariff | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2011-08 downgrade | 13.000 | 3237.500 | 3226.420 | -2637.500 | 0.035 |

### G2

|  | pos_days | gross_$ | net1x_$ | worst_day_$ | DD_in_window_10% |
|---|---|---|---|---|---|
| 2018-02 Volmageddon | 15.000 | 5775.000 | 5749.715 | -2475.000 | 0.060 |
| 2020-03 Covid | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2022 bear | 116.000 | -5500.000 | -5773.305 | -8125.000 | 0.259 |
| 2024-08 carry unwind | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2025-04 tariff | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2011-08 downgrade | 13.000 | 3237.500 | 3226.420 | -2637.500 | 0.031 |

### Events inside / adjacent to the stress windows (G0 position, mps, S bp)

- 2018-01-31: mps +0.0162 -> G0 short, S 418 bp, window return -418 bp
- 2020-01-29: mps +0.0136 -> G0 short, S -265 bp, window return 265 bp
- 2022-01-26: mps +0.0024 -> G0 short, S -260 bp, window return 260 bp
- 2022-03-16: mps +0.1381 -> G0 short, S -258 bp, window return 258 bp
- 2022-06-15: mps +0.0936 -> G0 short, S -230 bp, window return 230 bp
- 2022-09-21: mps +0.1346 -> G0 short, S 835 bp, window return -835 bp
- 2022-11-02: mps -0.0788 -> G0 long, S 518 bp, window return 518 bp
- 2022-12-14: mps +0.0907 -> G0 short, S 206 bp, window return -206 bp

## 5. Largest |S| events (G0, bp per event)

- 2011-08-09: mps -0.0115, long, S +876 bp
- 2022-09-21: mps +0.1346, short, S +835 bp
- 2023-11-01: mps -0.0062, long, S +719 bp
- 2010-08-10: mps -0.0162, long, S -669 bp
- 2022-05-04: mps -0.0231, long, S -651 bp
- 2022-07-27: mps +0.0101, short, S -639 bp
- 2015-12-16: mps +0.0287, short, S +611 bp
- 2011-11-02: mps +0.0233, short, S +594 bp

## 6. KILL evaluation (Critic R2 (b), commit e7cdd08)

### G0: KILL (11 of 12 true)

inputs: S_2014-23 -20.388, t_b1_2010-23 0.279, t_b1_2014-23 0.402, t_a_2014-23 0.056, t_a_2010-23 -0.107, p_perm 0.619, t_vs_shift -0.170, SR_ctrl_max 0.468, S_2016-23 -19.982, t_2016-23 -0.478, SR_net1 -0.183, SR_net2 -0.201, SR_net3 -0.218, DD10 0.768, ES975_over_sd 2.961, top5_share inf, pos_years 5.000, DSR 0.154
- 1 mean S(2014-23) < 10 bp: TRUE
- 2 t_beta1(2010-23) < 2 or t_beta1(2014-23) < 2: TRUE
- 3 alpha t(2014-23) < 2 or alpha t(2010-23) < 2: TRUE
- 4 permutation p(2010-23) > 0.05: TRUE
- 5 t(S - S_shift) < 2 or an unsigned control SR >= G0: TRUE
- 6 mean S(2016-23) < 30 bp or t < 2: TRUE
- 7 SR_net1 < 0.773: TRUE
- 8 SR_net2 < 0.3 or SR_net3 <= 0: TRUE
- 9 DD10 > 15%: TRUE
- 10 ES97.5(active) > 3 sd(active): false
- 11 top5 > 25% or pos_years < 10: TRUE
- 12 DSR < 0.95: TRUE

### G1: KILL (11 of 12 true)

inputs: S_2014-23 20.477, t_b1_2010-23 0.522, t_b1_2014-23 0.702, t_a_2014-23 0.647, t_a_2010-23 0.398, p_perm 0.902, t_vs_shift 0.120, SR_ctrl_max 0.468, S_2016-23 26.538, t_2016-23 0.515, SR_net1 0.055, SR_net2 0.040, SR_net3 0.026, DD10 0.429, ES975_over_sd 3.094, top5_share 3.379, pos_years 6.000, DSR 0.461
- 1 mean S(2014-23) < 10 bp: false
- 2 t_beta1(2010-23) < 2 or t_beta1(2014-23) < 2: TRUE
- 3 alpha t(2014-23) < 2 or alpha t(2010-23) < 2: TRUE
- 4 permutation p(2010-23) > 0.05: TRUE
- 5 t(S - S_shift) < 2 or an unsigned control SR >= G0: TRUE
- 6 mean S(2016-23) < 30 bp or t < 2: TRUE
- 7 SR_net1 < 0.773: TRUE
- 8 SR_net2 < 0.3 or SR_net3 <= 0: TRUE
- 9 DD10 > 15%: TRUE
- 10 ES97.5(active) > 3 sd(active): TRUE
- 11 top5 > 25% or pos_years < 10: TRUE
- 12 DSR < 0.95: TRUE

### G2: KILL (11 of 12 true)

inputs: S_2014-23 33.187, t_b1_2010-23 -0.145, t_b1_2014-23 0.193, t_a_2014-23 0.402, t_a_2010-23 -0.142, p_perm 0.845, t_vs_shift 0.628, SR_ctrl_max 0.468, S_2016-23 29.357, t_2016-23 0.785, SR_net1 0.028, SR_net2 0.015, SR_net3 0.002, DD10 0.361, ES975_over_sd 3.008, top5_share 6.148, pos_years 6.000, DSR 0.419
- 1 mean S(2014-23) < 10 bp: false
- 2 t_beta1(2010-23) < 2 or t_beta1(2014-23) < 2: TRUE
- 3 alpha t(2014-23) < 2 or alpha t(2010-23) < 2: TRUE
- 4 permutation p(2010-23) > 0.05: TRUE
- 5 t(S - S_shift) < 2 or an unsigned control SR >= G0: TRUE
- 6 mean S(2016-23) < 30 bp or t < 2: TRUE
- 7 SR_net1 < 0.773: TRUE
- 8 SR_net2 < 0.3 or SR_net3 <= 0: TRUE
- 9 DD10 > 15%: TRUE
- 10 ES97.5(active) > 3 sd(active): TRUE
- 11 top5 > 25% or pos_years < 10: TRUE
- 12 DSR < 0.95: TRUE

**Verdict by the pre-committed rule: KILL.**

maxrss 5.27 GB, wall 6s
