# vrp_proxy_arith.py output (Store.as_of only; run 2026-11-12; as-of 2025-06-30 23:59:59 UTC)

## D7: MinBTL(N, SR) years (Bailey et al. 2014 exact form, src/backtest/stats/minbtl.py) and max N per sample length

| N | E[max_N] | MinBTL yrs @SR 0.5 | @SR 0.8 | @SR 1.0 |
|---|---|---|---|---|
| 2 | 0.520 | 1.08 | 0.42 | 0.27 |
| 3 | 0.853 | 2.91 | 1.14 | 0.73 |
| 4 | 1.052 | 4.43 | 1.73 | 1.11 |
| 5 | 1.193 | 5.69 | 2.22 | 1.42 |
| 6 | 1.300 | 6.76 | 2.64 | 1.69 |
| 8 | 1.459 | 8.51 | 3.33 | 2.13 |
| 10 | 1.575 | 9.92 | 3.87 | 2.48 |
| 14 | 1.738 | 12.09 | 4.72 | 3.02 |
| 20 | 1.901 | 14.45 | 5.64 | 3.61 |
| 33 | 2.112 | 17.85 | 6.97 | 4.46 |

| sample (years) | max N @SR 0.5 | @SR 0.8 | @SR 1.0 | @SR 1.4 |
|---|---|---|---|---|
| 2023-01..2025-06 OPRA (2.5 y) | 2 | 5 | 10 | 42 |
| 2020-01..2025-06 OPRA (5.5 y) | 4 | 18 | 59 | 1104 |
| VX settles 2013-05..2025-06 (12.1 y) | 14 | 210 | 2245 | 1010410 |
| ES 2010-06..2025-06 (15.1 y) | 22 | 603 | 11089 | 10000000 |
| SPX/VIX 2008-01..2025-06 (17.5 y) | 31 | 1385 | 39322 | 10000000 |

MinTRL (Bailey-LdP 2012; SR* = 0 per the judge's D7 reading; alpha 0.05; Gaussian) in years for a claimed annual SR:
- SR 0.5: daily periods 10.83 y; monthly periods 11.02 y
- SR 0.8: daily periods 4.24 y; monthly periods 4.42 y
- SR 1.0: daily periods 2.71 y; monthly periods 2.90 y
- SR 1.4: daily periods 1.39 y; monthly periods 1.58 y

SPX sessions used 4401 (2008-01-02..2025-06-30); median daily RV 130.7 %^2 (vol 11.4)
peak RSS after SPX load 1.42 GB

## Free proxy of the direct VRP instrument: short 30-day variance struck at VIX^2 vs next-month SPX RV (monthly, percent^2)

Mean/std/worst in percent^2 per month (BTZ 2009 Table 1 reports 18.30 mean on 1990-2007); SR annualised from monthly; t = Newey-West(3) t of the mean; dd10 = max drawdown at a 10 % annual-vol scaling (fraction of base); top5 = share of total PnL from the 5 best months; ypos = share of calendar years positive; rho_spx = correlation with the SPX monthly log return; alpha_t = t of the intercept on SPX; log_vrp = mean ln(RV/IV^2) (Carr-Wu SPX 1996-2003: -0.594).

                                 n     mean      std     sr      t   skew   dd10   top5   ypos     worst  worst_m  rho_spx    alpha  alpha_t  log_vrp  share_2020_03
label                                                                                                                                                               
full 2008-02..2025-06          209  145.812  568.578  0.888  3.640 -6.056 -0.292  0.214  0.778 -5398.307  2020-03    0.537   98.094    2.950   -0.684         -0.177
2014-01..2025-06               138   96.610  541.288  0.618  2.289 -7.778 -0.306  0.338  0.750 -5398.307  2020-03    0.514   39.399    0.993   -0.636         -0.405
OPRA 2020-01..2025-06 (5.5 y)   66   98.511  768.305  0.444  1.136 -5.820 -0.216  0.694  0.667 -5398.307  2020-03    0.526   20.953    0.259   -0.529         -0.830
OPRA 2023-01..2025-06 (2.5 y)   30   49.907  316.490  0.546  0.977 -4.441 -0.140  0.912  0.667 -1520.645  2025-04    0.292    9.892    0.176   -0.450          0.000
ex 2020-03 (5.5 y)              65  183.078  346.617  1.830  3.839 -0.875 -0.128  0.379  0.833 -1520.645  2025-04    0.513  138.958    3.735   -0.559          0.000

## By year (percent^2): mean VRP, SR of the year, worst month, VIX^2 mean, RV mean

      vrp_mean  vrp_std   worst     iv2      rv   n    sr
2008     -97.0   1372.4 -3818.0  1143.6  1240.6  11  -0.2
2009     600.6    251.7   376.0  1176.4   575.8  12   8.3
2010     312.6    380.7  -731.4   605.8   293.2  12   2.8
2011     247.6    408.5  -479.4   602.5   355.0  12   2.1
2012     219.0    100.3   102.1   348.2   129.3  12   7.6
2013     137.7     62.9    53.6   232.1    94.4  12   7.6
2014     108.8     67.1    18.8   202.6    93.8  12   5.6
2015     149.7    241.7  -476.7   333.2   183.5  12   2.1
2016     100.3    121.6  -200.0   251.3   151.0  12   2.9
2017      82.7     25.4    49.0   129.2    46.5  12  11.3
2018      -3.5    227.5  -432.9   258.6   262.1  12  -0.1
2019     131.3    123.2   -92.9   274.6   143.2  12   3.7
2020     -62.0   1743.1 -5398.3   977.4  1039.4  12  -0.1
2021     316.9    219.9   100.3   482.6   165.7  12   5.0
2022     162.1    214.8  -266.9   674.0   511.9  12   2.6
2023     124.0     72.8    47.0   296.0   172.0  12   5.9
2024      75.5    141.8  -215.2   232.0   156.6  12   1.8
2025    -149.4    680.2 -1520.6   401.3   550.6   6  -0.8

## Stress months (percent^2): the months a short-variance book must survive

- 2008-10: VIX_prev 39.4, IV^2 1552, RV 5370, VRP -3818
- 2011-08: VIX_prev 25.2, IV^2 638, RV 1117, VRP -479
- 2015-08: VIX_prev 12.1, IV^2 147, RV 624, VRP -477
- 2018-02: VIX_prev 13.5, IV^2 183, RV 616, VRP -433
- 2020-03: VIX_prev 40.1, IV^2 1609, RV 7007, VRP -5398
- 2020-04: VIX_prev 53.5, IV^2 2867, RV 1450, VRP +1416
- 2022-01: VIX_prev 17.2, IV^2 297, RV 563, VRP -267
- 2022-06: VIX_prev 26.2, IV^2 686, RV 727, VRP -41
- 2024-08: VIX_prev 16.4, IV^2 268, RV 483, VRP -215
- 2025-04: VIX_prev 22.3, IV^2 496, RV 2017, VRP -1521

## Cost line (ASSUMED, for the notes): one VIX^2 point of monthly variance notional = 1/12 of an annual point; a $1 per %^2 short at VIX 18 carries 324 %^2 of annual implied = 27 %^2 monthly strike; the proxy's mean here is the gross before any option bid/ask.

peak RSS 1.43 GB
