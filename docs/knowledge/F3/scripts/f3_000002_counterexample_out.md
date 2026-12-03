# F3-000002 counterexample test (Store.as_of only; sample 2013-05-20..2025-06-27; decisions at settle D act at the open of D+2; S = 2 short lots; $80/VX side, $10.8/ES side)

All numbers UNVALIDATED stand-ins. ES daily from ES.c.0 RTH bars (2010-06-07..2025-06-30, 61 rolls).

## D2 / D9 / D10 per variant (net at 1x; dd10 = max drawdown at a 10 % vol target; spike windows 2018-01-29..03-02 and 2020-02-19..04-03)

|  | gross_SR | net1x | net2x | net3x | SR_se | dd10 | dd10_2018-02 | dd10_2020-03 | skew | es975 | top5 | pos_yrs13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V1 base_k0 | 0.572 | 0.465 | 0.359 | 0.253 | 0.303 | 0.341 | 0.088 | 0.339 | -2.191 | 0.009 | 0.360 | 10.000 |
| V2 base_k2 | 0.507 | 0.444 | 0.382 | 0.319 | 0.301 | 0.353 | 0.069 | 0.344 | -2.309 | 0.007 | 0.394 | 10.000 |
| V3 H1_bw_k1 | 0.596 | 0.303 | 0.010 | -0.280 | 0.294 | 0.232 | 0.027 | 0.044 | -1.977 | 0.006 | 0.436 | 8.000 |
| V4 H2b_es_beta | 0.120 | -0.039 | -0.197 | -0.354 | 0.288 | 0.422 | 0.088 | 0.302 | -0.264 | 0.005 |  | 6.000 |
| V5 H2c_es_halfbeta | 0.421 | 0.282 | 0.144 | 0.006 | 0.293 | 0.380 | 0.095 | 0.350 | -1.755 | 0.006 | 0.711 | 8.000 |
| V6 H3_vix_le20 | 0.078 | -0.155 | -0.386 | -0.614 | 0.289 | 0.536 | 0.147 | 0.063 | -3.787 | 0.006 |  | 5.000 |
| V7 H3_vix_gt20 | 0.666 | 0.555 | 0.444 | 0.332 | 0.309 | 0.382 | 0.012 | 0.380 | -1.528 | 0.012 | 0.341 | 10.000 |
| V8 H4_k2_es_beta | -0.002 | -0.093 | -0.184 | -0.274 | 0.288 | 0.513 | 0.066 | 0.322 | 0.220 | 0.004 |  | 6.000 |
| x base_k4 | 0.482 | 0.442 | 0.401 | 0.360 | 0.301 | 0.297 | 0.038 | 0.282 | -1.314 | 0.006 | 0.377 | 10.000 |
| x H1_bw_k0.5 | 0.640 | 0.444 | 0.247 | 0.051 | 0.301 | 0.255 | 0.060 | 0.248 | -1.850 | 0.006 | 0.309 | 10.000 |
| x H2_es_fixed | 0.008 | -0.155 | -0.316 | -0.475 | 0.289 | 0.464 | 0.089 | 0.307 | 0.130 | 0.005 |  | 6.000 |
| x H3b_vix_pct | 0.591 | 0.223 | -0.143 | -0.502 | 0.291 | 0.198 | 0.000 | 0.027 | -1.499 | 0.004 | 0.658 | 6.000 |
| x H4_k2_es_fixed | -0.208 | -0.300 | -0.392 | -0.483 | 0.294 | 0.582 | 0.058 | 0.303 | 0.938 | 0.005 |  | 4.000 |
| x IV_es_long | 0.704 | 0.636 | 0.568 | 0.500 | 0.315 | 0.293 | 0.074 | 0.293 | -1.935 | 0.013 | 0.225 | 10.000 |
| x V_rebuild | 0.396 | 0.255 | 0.114 | -0.026 | 0.292 | 0.284 | 0.126 | 0.243 | -3.884 | 0.006 | 0.580 | 8.000 |

## Pass table against the pre-committed thresholds (D2: net >= 0.5 / 0.3 / > 0; D9: dd10 <= 0.15 pooled AND in both spike windows, skew >= -2; D10: top5 <= 0.25, pos years >= 8)

|  | D2 | D9_dd | D9_skew | D10 | ALL |
|---|---|---|---|---|---|
| V1 base_k0 | False | False | False | False | False |
| V2 base_k2 | False | False | False | False | False |
| V3 H1_bw_k1 | False | False | True | False | False |
| V4 H2b_es_beta | False | False | True | False | False |
| V5 H2c_es_halfbeta | False | False | True | False | False |
| V6 H3_vix_le20 | False | False | False | False | False |
| V7 H3_vix_gt20 | True | False | True | False | False |
| V8 H4_k2_es_beta | False | False | True | False | False |
| x base_k4 | False | False | True | False | False |
| x H1_bw_k0.5 | False | False | True | False | False |
| x H2_es_fixed | False | False | True | False | False |
| x H3b_vix_pct | False | False | True | False | False |
| x H4_k2_es_fixed | False | False | True | False | False |
| x IV_es_long | True | False | True | True | False |
| x V_rebuild | False | False | False | False | False |

## Activity and money (USD per year; vol = annualised USD vol of net)

|  | vol_ann_usd | gross_usd_yr | cost_usd_yr | vx_sides_yr | es_sides_yr | on_share |
|---|---|---|---|---|---|---|
| V1 base_k0 | 36454.72 | 20804.25 | 3846.65 | 48.08 | 0.00 | 1.00 |
| V2 base_k2 | 31446.14 | 15905.02 | 1943.15 | 24.29 | 0.00 | 1.00 |
| V3 H1_bw_k1 | 22979.30 | 13690.92 | 6728.33 | 84.10 | 0.00 | 0.81 |
| V4 H2b_es_beta | 24949.53 | 2988.01 | 3961.93 | 48.08 | 10.67 | 1.00 |
| V5 H2c_es_halfbeta | 28323.73 | 11896.13 | 3904.29 | 48.08 | 5.34 | 1.00 |
| V6 H3_vix_le20 | 21730.72 | 1696.57 | 5062.77 | 63.28 | 0.00 | 0.73 |
| V7 H3_vix_gt20 | 29096.51 | 19368.74 | 3225.37 | 40.32 | 0.00 | 0.27 |
| V8 H4_k2_es_beta | 22252.87 | -33.74 | 2036.06 | 24.29 | 8.60 | 1.00 |
| x base_k4 | 24485.42 | 11798.54 | 991.40 | 12.39 | 0.00 | 1.00 |
| x H1_bw_k0.5 | 26977.69 | 17247.58 | 5287.49 | 66.09 | 0.00 | 1.00 |
| x H2_es_fixed | 24422.94 | 182.94 | 3964.73 | 48.08 | 10.93 | 1.00 |
| x H3b_vix_pct | 14262.59 | 8410.42 | 5234.62 | 65.43 | 0.00 | 0.50 |
| x H4_k2_es_fixed | 22234.18 | -4617.65 | 2059.94 | 24.29 | 10.81 | 1.00 |
| x IV_es_long | 58948.46 | 41425.55 | 3964.73 | 48.08 | 10.93 | 1.00 |
| x V_rebuild | 25446.98 | 10067.52 | 3575.67 | 44.70 | 0.00 | 1.00 |

## Stress windows at a 10 % vol target (window PnL, fraction of base)

|  | w10_2015-08 | w10_2018-02 | w10_2020-03 | w10_2022 be | w10_2024-08 | w10_2025-04 |
|---|---|---|---|---|---|---|
| V1 base_k0 | -0.069 | -0.044 | -0.204 | 0.038 | -0.017 | -0.046 |
| V2 base_k2 | -0.063 | -0.035 | -0.209 | 0.054 | -0.034 | -0.025 |
| V3 H1_bw_k1 | -0.043 | -0.037 | -0.040 | -0.059 | 0.000 | -0.002 |
| V4 H2b_es_beta | -0.052 | -0.020 | -0.124 | 0.251 | -0.018 | -0.059 |
| V5 H2c_es_halfbeta | -0.067 | -0.037 | -0.186 | 0.135 | -0.018 | -0.055 |
| V6 H3_vix_le20 | -0.090 | -0.121 | -0.058 | -0.107 | -0.131 | -0.003 |
| V7 H3_vix_gt20 | -0.020 | 0.031 | -0.214 | 0.111 | 0.076 | -0.056 |
| V8 H4_k2_es_beta | -0.044 | -0.014 | -0.136 | 0.267 | -0.050 | -0.028 |
| x base_k4 | -0.081 | -0.036 | -0.171 | 0.017 | -0.016 | -0.026 |
| x H1_bw_k0.5 | -0.065 | -0.046 | -0.155 | 0.000 | -0.011 | -0.032 |
| x H2_es_fixed | -0.049 | -0.022 | -0.135 | 0.207 | -0.012 | -0.065 |
| x H3b_vix_pct | -0.031 | 0.000 | -0.021 | -0.036 | 0.000 | 0.000 |
| x H4_k2_es_fixed | -0.031 | -0.002 | -0.109 | 0.242 | -0.035 | -0.027 |
| x IV_es_long | -0.065 | -0.045 | -0.197 | -0.039 | -0.015 | -0.030 |
| x V_rebuild | -0.069 | -0.096 | -0.146 | 0.020 | -0.068 | -0.033 |

## ES diagnostics (2013-05-20..2025-06-27): close-to-close log return (roll gaps dropped) annualised 0.1241, vol 0.1746; USD per contract per year 19,687

Weekly regression of 1-lot short-VX USD PnL on 1-contract ES USD PnL (full sample, 632 weeks): beta-hat 0.406 ES contracts per VX lot (= 126,341 USD notional at the last ES price), rho 0.732, alpha-hat 2,399 USD/yr per lot, residual SR 0.223 (gross, before the hedge's own equity drag and fills)

Indicative D3/D7 for the best gating variant (V7 H3_vix_gt20, net SR 0.555, T 904 days, skew -2.54, kurt 59.0): rho-bar of the 8 nets 0.629, N_eff 3.59, SR dispersion sd 0.278, SR0 0.272 ann., DSR 0.695 (>= 0.95 needed); MinTRL days at SR* = 0: 2,450, at SR* = 0.5 ann.: 249,034 (T = 904). The judge's own computation decides; this is the contract's formula applied to stand-in series.
Gating-variant net SRs: {'V1 base_k0': 0.465, 'V2 base_k2': 0.444, 'V3 H1_bw_k1': 0.303, 'V4 H2b_es_beta': -0.039, 'V5 H2c_es_halfbeta': 0.282, 'V6 H3_vix_le20': -0.155, 'V7 H3_vix_gt20': 0.555, 'V8 H4_k2_es_beta': -0.093}
