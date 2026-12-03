# F1-000003 Phase 2 output — K0, Stage 1 (S1-1..S1-5), Stage 2 gate (rules d6c21aa on card 3823015)

Store.as_of stand-in, main-checkout canonical store `/home/fredw/quant/quant-vol-rsi/data/canonical` (snapshot `07f15f015d78…`), as-of 2025-06-30 23:59:59+00:00. UNVALIDATED (CLAUDE.md rule 6). Instrument contract and data plumbing shared with F3-000005 (`vrp_options_lib.py`).

## K0 data lines (F3-000005 K0-a..e on the straddle and put legs, + K0-f)

| line | value | STOP if | status |
|---|---|---|---|
| K0-a coverage | skipped share {G0 short-state legs: 0.000, G0 long-state legs: 0.000, U (F3 G1): 0.000} | > 10 % | ok |
| K0-b flagged marks | (short-or-long straddle legs, put) carried share {G0 short-state legs: (0.095, 0.083), G0 long-state legs: (0.157, 0.000), U (F3 G1): (0.112, 0.097)} | > 5 % / > 15 % | STOP for the straddle book (Stage 2 data) |
| K0-c settlement | cycles without SPX.SET 0 | > 2 | ok |
| K0-d recon | corr(sigma_ATM^2, VIX^2) 0.987; median VIX - sigma_ATM 3.21 | < 0.90; outside [-1, 5] | ok |
| K0-e causality | asserted (as F3-000005) | any | ok |
| K0-f HAR available on every D_k | NaN forecasts at D_k: 0 of 65 | > 3 | ok |

## Stage 1 — the forecast, no book

Options sample: 1364 of 1364 sessions D 2020-01-02..2025-06-05 with sigma_ATM (T(D) = nearest SPX-root expiry with >= 10 sessions after D); median horizon 20 sessions (= NW lag).

| rule | sample | n | beta on ln implied (t) | lambda on ln V_hat (t) | KILL if | status |
|---|---|---|---|---|---|---|
| S1-1 | options 2020-25, ln RV(D,T] on ln sigma_ATM^2, ln V_hat | 1364 | 0.714 (7.10) | 0.177 (2.29) | t_lambda < 2 | pass |
| S1-2 | long 2012-05-04..2025-05-28, ln RV21 on ln VIX^2, ln V_hat | 3285 | 0.667 (7.57) | 0.282 (4.91) | t_lambda < 2 | pass |
| S1-3 | options, D in 2020-21 | 505 | 0.701 (2.53) | 0.189 (0.92) | lambda <= 0 | pass |
| S1-3 | options, D in 2022-25 | 859 | 0.779 (7.72) | 0.131 (1.98) | lambda <= 0 | pass |
| S1-4 | per cycle: corr(g_k, ln sigma_ATM^2 - ln RV22_k) | 65 | | 0.293 | >= 0.95 | pass |
| S1-5 | sign variation: cycles g_k < 0 = 18; g_k <= 0.297 = 36 | 65 | | | g<0 on <= 2 -> G0/G1 = U, G2 only | G0, G1, G2 distinct |

Reported (not rules):

- Mincer-Zarnowitz RV(D,T] on V_hat: a 0.0276, b 0.378, R2 0.177; on sigma_ATM^2: a 0.0078, b 0.919, R2 0.197
- per cycle pi_k = sigma_ATM^2 - RV(E,T] on g_k: a -0.0066 (t -0.50), b 0.0127 (t 0.66), 65 cycles
- mean ln(RV/V_hat) on the options sample 0.052; mean ln(RV/sigma_ATM^2) -0.212; mean g_k 0.250 (sd 0.418)
- g_k on the named cycles (F-e under-reaction bound: flat/long AFTER the spike?):

| E | sigma_atm | har_fc | rv_cycle | g | pi |
|---|---|---|---|---|---|
| 2020-02-24 | 0.1423 | 0.0238 | 0.6590 | -0.1605 | -0.6387 |
| 2020-03-23 | 0.6751 | 0.8063 | 0.2703 | -0.5705 | 0.1854 |
| 2024-07-22 | 0.1336 | 0.0151 | 0.0574 | 0.1662 | -0.0396 |
| 2025-03-24 | 0.1727 | 0.0365 | 0.1981 | -0.2025 | -0.1683 |
| 2025-04-21 | 0.2706 | 0.0530 | 0.0478 | 0.3234 | 0.0254 |

- g_k by cycle (state: + short, - long):

2020-01-21:+0.62 2020-02-24:-0.16 2020-03-23:-0.57 2020-04-20:+0.04 2020-05-18:-0.07 2020-06-22:+0.48 2020-07-20:+0.71 2020-08-24:+0.79 2020-09-21:+0.17 2020-10-19:+0.87 2020-11-23:+0.88 2020-12-21:+0.73 2021-01-19:+1.05 2021-02-22:+0.89 2021-03-22:-0.49 2021-04-19:+0.89 2021-05-24:+0.51 2021-06-21:-0.07 2021-07-19:+1.02 2021-08-23:+0.14 2021-09-20:+0.59 2021-10-18:+0.34 2021-11-22:+0.62 2021-12-20:-0.54 2022-01-24:+0.10 2022-02-22:+0.37 2022-03-21:+0.15 2022-04-18:+0.51 2022-05-23:-0.04 2022-06-21:-0.16 2022-07-18:-0.67 2022-08-22:+0.42 2022-09-19:+0.28 2022-10-24:-0.43 2022-11-21:+0.25 2022-12-19:-0.14 2023-01-23:+0.37 2023-02-21:+0.16 2023-03-20:+0.07 2023-04-24:+0.43 2023-05-22:+0.89 2023-06-20:-0.28 2023-07-24:+0.63 2023-08-21:+0.33 2023-09-18:+0.12 2023-10-23:+0.26 2023-11-20:+0.34 2023-12-18:-0.01 2024-01-22:+0.33 2024-02-20:+0.30 2024-03-18:-0.21 2024-04-22:+0.30 2024-05-20:+0.59 2024-06-24:-0.16 2024-07-22:+0.17 2024-08-19:+0.09 2024-09-23:+0.15 2024-10-21:+0.84 2024-11-18:+0.13 2024-12-23:-0.29 2025-01-21:-0.34 2025-02-24:+0.68 2025-03-24:-0.20 2025-04-21:+0.32 2025-05-19:+0.17

- U (= F3-000005 G1, same code path) net SR 1x proxy B -0.206

## Stage 2 — the book (Stage 1 passed)

States: short 47, long 18 of 65 cycles; G2 q distribution {0: 20, 1: 11, 2: 10, 3: 7, 4: 5, 5: 4, 6: 6, 7: 2}. Cost proxies on G0 (1x, option + ES): A 59,918, B 116,629 USD -> lines on **B**.

### G0 sign (short straddle+put / long straddle) (proxy B, 1x)

| rule | measured | KILL unless | status |
|---|---|---|---|
| S2-1 cost | SR 0x/1x/2x/3x = 0.234 / 0.137 / 0.039 / -0.058; stress-5x 0.038; m0 2.403, m0.5 0.000; gross 280,309, cost 116,629, net 163,681 USD | 1x>=0.70, 2x>=0.3, 3x>0, m0>=3, stress>=0.5 | KILL |
| S2-2 vs U | net SR 0.137 vs U -0.206 (diff 0.343); weekly (book - U) intercept t 2.206 (2020-25), 1.484 (2022-25) | SR > SR(U) | pass |
| S2-3 shuffle | 200 permutations (seed 0) of the +/-1 state vector: p 0.005, p95 0.034, median -0.165 | p < 0.05 | pass |
| S2-4 beta | weekly alpha 807 USD/wk t 1.222 (2020-25, 282 wks); 2022-25 t 0.044; slope -103,242 USD per unit log ret; ES leg net -195,706 USD, NW t -0.529, share -1.196 | t>=2 both; ES not >0 at t>=2, share<=0.5 | KILL |
| S2-5 D7 | daily SR 0.137, skew 2.504, kurt 43.875; MinTRL adj 35653.009 vs n 1362 (Gaussian 36411.153); MinBTL N=6 (rule) 90.268 y, N=6 90.268 y; DSR N=3 0.539, N=6 0.492 | MinTRL<=n, MinBTL(6)<=5.5 | KILL |
| S2-6 D9 | DD10 0.093; skew ex-put 2.240; ES97.5/sigma in-market 2.847 (main 2.908); put on main's worst-2.5% days 99,148 vs main loss 1,413,710 (share 0.070) | DD10<=15%; not(trigger and put fails) | pass |
| S2-7 D10 | top-5 share 3.599 (Gaussian null 0.440, reported only); years positive 4/6 {2020: 151381.0, 2021: 43245.0, 2022: -31364.0, 2023: 12401.0, 2024: -69984.0, 2025: 58001.0}; n_active 1362 | top5<=25%, >=4/6 | KILL |
| S2-8 stress | 2020-02-19..2020-04-03: DD10 0.070 (<= 0.15); 2024-07-31..2024-08-09: DD10 0.021 (<= 0.15); 2025-04-01..2025-04-30: DD10 0.018 (<= 0.15); 2022-01-03..2022-10-31: DD10 0.064 (<= 0.1) | all within | pass |
| S2-9 era | net SR 2020-21 0.414, 2022-25 -0.043; book - U USD 209,408 / 192,063 | > 0 both | KILL |
| S2-10 turnover | option sides/yr 130.996, ES sides/yr 310.837 | <=160, <=350 | pass |

Counts: {'cycles': 65, 'flag_put': 74, 'cap_violation': 27, 'legdays_short': 2460, 'flag_short': 275, 'flat': 0, 'legdays_put': 892}

Diagnostic (labelled, mark-free): SR on 65 cycle totals, proxy B 1x/2x/3x 0.464 / 0.133 / -0.198; NW(2) t of the mean cycle P&L at 1x 1.11

Proxy A: net SR 0x/1x/2x/3x 0.234 / 0.184 / 0.134 / 0.084

Proxy Bi (diagnostic): net SR 0x/1x/2x/3x 0.234 / -0.083 / -0.392 / -0.684

### G1 one-sided (short if g>0 else flat) (proxy B, 1x)

| rule | measured | KILL unless | status |
|---|---|---|---|
| S2-1 cost | SR 0x/1x/2x/3x = 0.045 / -0.057 / -0.159 / -0.261; stress-5x -0.137; m0 0.441, m0.5 0.000; gross 37,011, cost 83,900, net -46,889 USD | 1x>=0.70, 2x>=0.3, 3x>0, m0>=3, stress>=0.5 | KILL |
| S2-2 vs U | net SR -0.057 vs U -0.206 (diff 0.149); weekly (book - U) intercept t 2.017 (2020-25), 1.442 (2022-25) | SR > SR(U) | pass |
| S2-3 shuffle | 200 permutations (seed 0) of the +/-1 state vector: p 0.005, p95 -0.083, median -0.181 | p < 0.05 | pass |
| S2-4 beta | weekly alpha -197 USD/wk t -0.481 (2020-25, 282 wks); 2022-25 t -1.446; slope 18,905 USD per unit log ret; ES leg net -2,510 USD, NW t -0.010, share 0.054 | t>=2 both; ES not >0 at t>=2, share<=0.5 | KILL |
| S2-5 D7 | daily SR -0.057, skew -0.156, kurt 30.207; MinTRL adj inf vs n 1362 (Gaussian inf); MinBTL N=6 (rule) inf y, N=6 inf y; DSR N=3 nan, N=6 nan | MinTRL<=n, MinBTL(6)<=5.5 | KILL |
| S2-6 D9 | DD10 0.153; skew ex-put -0.991; ES97.5/sigma in-market 3.254 (main 3.360); put on main's worst-2.5% days 115,008 vs main loss 935,619 (share 0.123) | DD10<=15%; not(trigger and put fails) | KILL |
| S2-7 D10 | top-5 share n/a (net <= 0) (Gaussian null 0.669, reported only); years positive 3/6 {2020: 45538.0, 2021: 40150.0, 2022: -75265.0, 2023: 18207.0, 2024: -57484.0, 2025: -18036.0}; n_active 987 | top5<=25%, >=4/6 | KILL |
| S2-8 stress | 2020-02-19..2020-04-03: DD10 0.000 (<= 0.15); 2024-07-31..2024-08-09: DD10 0.031 (<= 0.15); 2025-04-01..2025-04-30: DD10 0.027 (<= 0.15); 2022-01-03..2022-10-31: DD10 0.089 (<= 0.1) | all within | pass |
| S2-9 era | net SR 2020-21 0.488, 2022-25 -0.217; book - U USD 100,469 / 90,432 | > 0 both | KILL |
| S2-10 turnover | option sides/yr 104.352, ES sides/yr 213.885 | <=160, <=350 | pass |

Counts: {'cycles': 47, 'flat': 18, 'cap_violation': 20, 'legdays_short': 1786, 'legdays_put': 892, 'flag_put': 74, 'flag_short': 169}

Diagnostic (labelled, mark-free): SR on 65 cycle totals, proxy B 1x/2x/3x -0.204 / -0.563 / -0.911; NW(2) t of the mean cycle P&L at 1x -0.47

Proxy A: net SR 0x/1x/2x/3x 0.045 / -0.008 / -0.061 / -0.114

Proxy Bi (diagnostic): net SR 0x/1x/2x/3x 0.045 / -0.266 / -0.564 / -0.837

### G2 size q = round(4 clip(g/0.594, 0, 2)) (proxy B, 1x)

| rule | measured | KILL unless | status |
|---|---|---|---|
| S2-1 cost | SR 0x/1x/2x/3x = 0.072 / -0.022 / -0.117 / -0.211; stress-5x -0.076; m0 0.764, m0.5 0.000; gross 47,011, cost 61,512, net -14,501 USD | 1x>=0.70, 2x>=0.3, 3x>0, m0>=3, stress>=0.5 | KILL |
| S2-2 vs U | net SR -0.022 vs U -0.206 (diff 0.184); weekly (book - U) intercept t 2.125 (2020-25), 1.715 (2022-25) | SR > SR(U) | pass |
| S2-3 shuffle | 200 permutations (seed 0) of the q state vector: p 0.045, p95 -0.027, median -0.160 | p < 0.05 | pass |
| S2-4 beta | weekly alpha -66 USD/wk t -0.190 (2020-25, 282 wks); 2022-25 t -1.235; slope 11,235 USD per unit log ret; ES leg net 28,538 USD, NW t 0.158, share -1.968 | t>=2 both; ES not >0 at t>=2, share<=0.5 | KILL |
| S2-5 D7 | daily SR -0.022, skew 0.230, kurt 21.688; MinTRL adj inf vs n 1362 (Gaussian inf); MinBTL N=6 (rule) inf y, N=6 inf y; DSR N=3 nan, N=6 nan | MinTRL<=n, MinBTL(6)<=5.5 | KILL |
| S2-6 D9 | DD10 0.159; skew ex-put -0.567; ES97.5/sigma in-market 3.436 (main 3.569); put on main's worst-2.5% days 169,743 vs main loss 757,730 (share 0.224) | DD10<=15%; not(trigger and put fails) | KILL |
| S2-7 D10 | top-5 share n/a (net <= 0) (Gaussian null 0.650, reported only); years positive 2/6 {2020: 55844.0, 2021: 19314.0, 2022: -53570.0, 2023: -7754.0, 2024: -4675.0, 2025: -23659.0}; n_active 943 | top5<=25%, >=4/6 | KILL |
| S2-8 stress | 2020-02-19..2020-04-03: DD10 0.000 (<= 0.15); 2024-07-31..2024-08-09: DD10 0.006 (<= 0.15); 2025-04-01..2025-04-30: DD10 0.017 (<= 0.15); 2022-01-03..2022-10-31: DD10 0.087 (<= 0.1) | all within | pass |
| S2-9 era | net SR 2020-21 0.349, 2022-25 -0.207; book - U USD 89,939 / 133,350 | > 0 both | KILL |
| S2-10 turnover | option sides/yr 78.819, ES sides/yr 160.599 | <=160, <=350 | pass |

Counts: {'cycles': 45, 'flat': 20, 'cap_violation': 13, 'legdays_short': 1706, 'legdays_put': 853, 'flag_put': 66, 'flag_short': 158}

Diagnostic (labelled, mark-free): SR on 65 cycle totals, proxy B 1x/2x/3x -0.075 / -0.392 / -0.704; NW(2) t of the mean cycle P&L at 1x -0.16

Proxy A: net SR 0x/1x/2x/3x 0.072 / 0.024 / -0.023 / -0.071

Proxy Bi (diagnostic): net SR 0x/1x/2x/3x 0.072 / -0.169 / -0.403 / -0.623

### U always short (F3-000005 G1) (proxy B, 1x)

| rule | measured | KILL unless | status |
|---|---|---|---|
| S2-1 cost | SR 0x/1x/2x/3x = -0.103 / -0.206 / -0.309 / -0.411; stress-5x -0.311; m0 -0.996, m0.5 0.000; gross -118,634, cost 119,157, net -237,790 USD | 1x>=0.70, 2x>=0.3, 3x>0, m0>=3, stress>=0.5 | KILL |
| S2-4 beta | weekly alpha -1,222 USD/wk t -1.849 (2020-25, 282 wks); 2022-25 t -2.050; slope 184,147 USD per unit log ret; ES leg net 104,680 USD, NW t 0.336, share -0.440 | t>=2 both; ES not >0 at t>=2, share<=0.5 | KILL |
| S2-5 D7 | daily SR -0.206, skew -1.227, kurt 23.003; MinTRL adj inf vs n 1362 (Gaussian inf); MinBTL N=6 (rule) inf y, N=6 inf y; DSR N=3 nan, N=6 nan | MinTRL<=n, MinBTL(6)<=5.5 | KILL |
| S2-6 D9 | DD10 0.207; skew ex-put -0.763; ES97.5/sigma in-market 3.450 (main 3.556); put on main's worst-2.5% days 269,604 vs main loss 1,779,134 (share 0.152) | DD10<=15%; not(trigger and put fails) | KILL |
| S2-7 D10 | top-5 share n/a (net <= 0) (Gaussian null 0.697, reported only); years positive 2/6 {2020: -31943.0, 2021: 17161.0, 2022: -152525.0, 2023: 15647.0, 2024: -67424.0, 2025: -18706.0}; n_active 1362 | top5<=25%, >=4/6 | KILL |
| S2-8 stress | 2020-02-19..2020-04-03: DD10 0.078 (<= 0.15); 2024-07-31..2024-08-09: DD10 0.022 (<= 0.15); 2025-04-01..2025-04-30: DD10 0.032 (<= 0.15); 2022-01-03..2022-10-31: DD10 0.088 (<= 0.1) | all within | pass |
| S2-9 era | net SR 2020-21 -0.035, 2022-25 -0.304; book - U USD 0 / 0 | > 0 both | KILL |
| S2-10 turnover | option sides/yr 144.317, ES sides/yr 301.216 | <=160, <=350 | pass |

Counts: {'cycles': 65, 'flat': 0, 'cap_violation': 30, 'legdays_short': 2460, 'legdays_put': 1230, 'flag_short': 275, 'flag_put': 119}

Diagnostic (labelled, mark-free): SR on 65 cycle totals, proxy B 1x/2x/3x -0.799 / -1.190 / -1.573; NW(2) t of the mean cycle P&L at 1x -1.82

Proxy A: net SR 0x/1x/2x/3x -0.103 / -0.158 / -0.213 / -0.268

Proxy Bi (diagnostic): net SR 0x/1x/2x/3x -0.103 / -0.440 / -0.763 / -1.063

### Attribution (USD, proxy B 1x)

| component | G0 sign (short straddle+put / long straddle) | G1 one-sided (short if g>0 else flat) | G2 size q = round(4 clip(g/0.594, 0, 2)) | U always short (F3-000005 G1) |
|---|---|---|---|---|
| straddle legs (short) | 335,404 | 335,404 | 226,024 | -95,432 |
| straddle legs (long) | 430,836 | 0 | 0 | 0 |
| tail put | -308,368 | -308,368 | -216,925 | -145,464 |
| ES hedge | -177,562 | 9,975 | 37,912 | 122,262 |
| option costs | -98,485 | -71,415 | -52,138 | -101,574 |
| ES costs | -18,144 | -12,485 | -9,374 | -17,582 |

### Year table (net USD)

| year | G0 sign (short straddle+put / long straddle) | G1 one-sided (short if g>0 else flat) | G2 size q = round(4 clip(g/0.594, 0, 2)) | U always short (F3-000005 G1) |
|---|---|---|---|---|
| 2020 | 151,381 | 45,538 | 55,844 | -31,943 |
| 2021 | 43,245 | 40,150 | 19,314 | 17,161 |
| 2022 | -31,364 | -75,265 | -53,570 | -152,525 |
| 2023 | 12,401 | 18,207 | -7,754 | 15,647 |
| 2024 | -69,984 | -57,484 | -4,675 | -67,424 |
| 2025 | 58,001 | -18,036 | -23,659 | -18,706 |

### Long-state cycles (gross USD; option legs + ES hedge)

| T | E | g | pi | opt_pnl | es_pnl | total |
|---|---|---|---|---|---|---|
| 2020-03-20 | 2020-02-24 | -0.161 | -0.639 | 301288.000 | -247387.500 | 53900.500 |
| 2020-04-17 | 2020-03-23 | -0.571 | 0.185 | 110356.000 | -69712.500 | 40643.500 |
| 2020-06-19 | 2020-05-18 | -0.074 | -0.005 | 37256.000 | -20112.500 | 17143.500 |
| 2021-04-16 | 2021-03-22 | -0.491 | 0.014 | 59660.000 | -53637.500 | 6022.500 |
| 2021-07-16 | 2021-06-21 | -0.069 | 0.017 | 29156.000 | -30300.000 | -1144.000 |
| 2022-01-21 | 2021-12-20 | -0.540 | 0.013 | -20868.000 | 19425.000 | -1443.000 |
| 2022-06-17 | 2022-05-23 | -0.041 | 0.003 | -12.000 | 36650.000 | 36638.000 |
| 2022-07-15 | 2022-06-21 | -0.160 | 0.029 | -22120.000 | 24987.500 | 2867.500 |
| 2022-08-19 | 2022-07-18 | -0.670 | 0.024 | 69996.000 | -80700.000 | -10704.000 |
| 2022-11-18 | 2022-10-24 | -0.431 | 0.015 | -13520.000 | 45837.500 | 32317.500 |
| 2023-01-20 | 2022-12-19 | -0.135 | 0.019 | -48384.000 | 38687.500 | -9696.500 |
| 2023-07-21 | 2023-06-20 | -0.280 | 0.004 | 10640.000 | -6025.000 | 4615.000 |
| 2024-01-19 | 2023-12-18 | -0.014 | 0.002 | -17388.000 | 21737.500 | 4349.500 |
| 2024-04-19 | 2024-03-18 | -0.210 | 0.002 | -39276.000 | 44000.000 | 4724.000 |
| 2024-07-19 | 2024-06-24 | -0.157 | 0.004 | -15832.000 | 4500.000 | -11332.000 |
| 2025-01-17 | 2024-12-23 | -0.292 | -0.001 | -40936.000 | 50512.500 | 9576.500 |
| 2025-02-21 | 2025-01-21 | -0.338 | -0.003 | -26628.000 | 11500.000 | -15128.000 |
| 2025-04-17 | 2025-03-24 | -0.203 | -0.168 | 57448.000 | 22500.000 | 79948.000 |

First failing Stage-2 rule: G0: S2-1, G1: S2-1, G2: S2-1

## Mechanical verdict

**STOP — BLOCKED (data): K0-b fails on the straddle legs (verdict rule: K0 fails -> STOP, no verdict); Stage 1 passes; the Stage-2 numbers above are computed on carried marks and would give: KILL — G0 first fails S2-1 (cost-dominated); G1 S2-1, G2 S2-1**

peak RSS 0.22 GB
