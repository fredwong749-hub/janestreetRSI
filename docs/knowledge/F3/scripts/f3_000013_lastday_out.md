# F3-000013 R3 output — last-day SPXW put premium (task RSI-PANEL-006 Part A)

Snapshot `20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c` (asserted in Store.snapshots()), Store.as_of only, as-of 2025-06-30 23:59:59+00:00. Rules: R1 451243e, R2 7027838. UNVALIDATED (rule 6).
SPX sessions 2009-12-01..2024-01-31 (3565); SPXW expiries 1553; AM-monthly dates 188; eligible nights 1135 (D+1 = AM-monthly date, excluded: 168).
options_eod rows read (needed SPXW expiries, strikes in [0.93, 1.04] x X_D): 4,576,171

## K0

| year | eligible nights | covered | coverage | median puts / night |
|---|---|---|---|---|
| 2010 | 40 | 36 | 0.900 | 1 |
| 2011 | 41 | 41 | 1.000 | 5 |
| 2012 | 39 | 39 | 1.000 | 6 |
| 2013 | 39 | 39 | 1.000 | 7 |
| 2014 | 40 | 39 | 0.975 | 8 |
| 2015 | 43 | 43 | 1.000 | 8 |
| 2016 | 85 | 85 | 1.000 | 9 |
| 2017 | 95 | 95 | 1.000 | 10 |
| 2018 | 91 | 91 | 1.000 | 11 |
| 2019 | 94 | 93 | 0.989 | 12 |
| 2020 | 95 | 95 | 1.000 | 13 |
| 2021 | 94 | 91 | 0.968 | 17 |
| 2022 | 155 | 155 | 1.000 | 16 |
| 2023 | 184 | 183 | 0.995 | 17 |
| **all** | 1135 | 1125 | **0.991** | 12 |

Eligible nights by era × weekday of E: {('1:2010-16', 'Fri'): 225, ('1:2010-16', 'Thu'): 14, ('1:2010-16', 'Tue'): 4, ('1:2010-16', 'Wed'): 4, ('2:2016-22', 'Fri'): 234, ('2:2016-22', 'Thu'): 20, ('2:2016-22', 'Tue'): 15, ('2:2016-22', 'Wed'): 317, ('3:2022-23', 'Fri'): 63, ('3:2022-23', 'Thu'): 83, ('3:2022-23', 'Tue'): 72, ('3:2022-23', 'Wed'): 84}
Uncovered reasons: {'no_chain_on_D': 7, 'no_put_bid_in_band': 3}
K0-a coverage 2010-2023 = 0.991 -> ok; 2017-2023 = 0.994
K0-b causality: asserted on every read (no row after cutoff; every EOD row visible >= 1 day after its session) -> ok
K0-c settlement rule: X_E = close of the last rth SPX bar on E; label 16:00 on 0.9938, 13:00 on 0.0053, other 0.0009 of covered nights -> ok
  X_E − und_E (bp), source historicaldata.options_eod: n 93, p50 +0.11, p50|.| 0.36, p95|.| 2.08, max|.| 6.8
  X_E − und_E (bp), source optionsdx.options_eod: n 989, p50 +0.00, p50|.| 0.62, p95|.| 3.19, max|.| 32.6
  E-expiry rows dated E missing (und_E nan) on 43 nights
K0-d lag diagnostic e_D = S_D − X_D (chain underlying_close minus the last rth SPX bar on D), index points:
  all: on ES 15:54->15:59 move slope +0.024 (NW t +4.5, R² 0.054, n 1108); on SPX 15:54->close move slope +0.022 (t +3.9, R² 0.042); |e_D| p50 0.57 bp, p95 2.90 bp
  historicaldata.options_eod: on ES 15:54->15:59 move slope -0.021 (NW t -2.6, R² 0.046, n 93); on SPX 15:54->close move slope -0.018 (t -1.9, R² 0.031); |e_D| p50 0.37 bp, p95 1.40 bp
  optionsdx.options_eod: on ES 15:54->15:59 move slope +0.030 (NW t +4.8, R² 0.082, n 1015); on SPX 15:54->close move slope +0.028 (t +4.5, R² 0.066); |e_D| p50 0.60 bp, p95 2.91 bp
K0-d (F2-000010 object) parity basis F_par − S_D at the ATM strike of the expiring chain, index points:
  all: F_par − S_D on ES 15:54->15:59 move slope -0.188 (NW t -7.2, R² 0.134, n 1108); F_par − X_D slope -0.164 (t -6.2, R² 0.106)
  historicaldata.options_eod: F_par − S_D on ES 15:54->15:59 move slope -0.051 (NW t -0.5, R² 0.003, n 93); F_par − X_D slope -0.072 (t -0.7, R² 0.005)
  optionsdx.options_eod: F_par − S_D on ES 15:54->15:59 move slope -0.205 (NW t -8.1, R² 0.253, n 1015); F_par − X_D slope -0.175 (t -6.7, R² 0.199)
K0-e delta fallback: 72 of 13518 sold puts (0.0053) -> ok; ask missing on 0 puts (1-tick half spread)
H-ES available on 1101 of 1125 covered nights (ES.c.0 starts 2010-06-07; roll nights 0)

## K1 / K2 (G0, one lot per strike; ratios over Σ bid; t = NW(5) t of the per-night dollar mean)

| sample | nights | Σ bid (pts) | **R H-chain (t)** | R H-ES (t) | R unhedged (t) | stale term / Σbid | equal-wt (t) | m0 = Σg/Σc | net_1 / Σbid (t) |
|---|---|---|---|---|---|---|---|---|---|
| 2010-2023 | 1125 | 69,943 | **+0.0210 (+0.47)** | +0.0240 (+0.52, n 1101) | +0.0649 (+0.79) | -0.0028 | +0.0325 (+0.36) | 0.89 | -0.0059 (-0.13) |
| 2017-2023 | 803 | 65,726 | **+0.0145 (+0.31)** | +0.0161 (+0.33, n 799) | +0.0568 (+0.65) | -0.0031 | +0.0152 (+0.15) | 0.80 | -0.0098 (-0.21) |
| 2020-2023 (clause reading) | 524 | 58,379 | **+0.0202 (+0.40)** | +0.0199 (+0.38, n 523) | +0.0554 (+0.59) | -0.0031 | +0.0784 (+0.97) | 0.97 | -0.0013 (-0.02) |
| 2022-2023 (clause reading) | 338 | 40,287 | **+0.0122 (+0.18)** | +0.0150 (+0.22, n 338) | +0.0042 (+0.03) | -0.0049 | +0.1139 (+1.09) | 0.74 | -0.0088 (-0.13) |
| ex-2020 | 1030 | 58,566 | **+0.0157 (+0.31)** | +0.0223 (+0.42, n 1007) | +0.0580 (+0.62) | -0.0037 | +0.0462 (+0.47) | 0.76 | -0.0127 (-0.25) |
| ex-2022 | 970 | 43,737 | **+0.0654 (+1.39)** | +0.0734 (+1.54, n 946) | +0.1795 (+2.41) | -0.0018 | +0.0456 (+0.44) | 1.48 | +0.0326 (+0.70) |
| ex-seam | 1032 | 55,816 | **+0.0191 (+0.42)** | +0.0189 (+0.40, n 1008) | +0.0680 (+0.75) | -0.0040 | +0.0192 (+0.20) | 0.83 | -0.0103 (-0.22) |
| era 2010-01..2016-02 | 242 | 2,947 | **+0.1422 (+1.73)** | +0.1738 (+1.99, n 222) | +0.1984 (+1.69) | +0.0029 | +0.1154 (+0.67) | 1.49 | +0.0746 (+0.91) |
| era 2016-02..2022-05 | 582 | 34,018 | **+0.0166 (+0.28)** | +0.0116 (+0.19, n 578) | +0.0659 (+0.54) | -0.0026 | -0.0719 (-0.48) | 0.82 | -0.0116 (-0.20) |
| era 2022-05..2023 | 301 | 32,979 | **+0.0147 (+0.19)** | +0.0237 (+0.30, n 301) | +0.0521 (+0.43) | -0.0035 | +0.1677 (+1.66) | 0.80 | -0.0071 (-0.09) |
| release nights (E = FOMC/CPI/NFP) | 277 | 20,150 | **+0.1322 (+1.05)** | +0.1411 (+1.13, n 272) | +0.2266 (+1.19) | -0.0031 | +0.1826 (+1.53) | 3.37 | +0.1087 (+0.87) |
| non-release nights | 848 | 49,793 | **-0.0240 (-0.47)** | -0.0235 (-0.44, n 829) | -0.0005 (-0.00) | -0.0027 | -0.0165 (-0.14) | 0.08 | -0.0522 (-1.01) |

Cost split 2010-2023 (pts, one lot per strike, all nights): gross at mid Σg 3,351.5; half spread 1,883.2, sourced fees 192.7 (costs-1.3.0 1.30 USD: 175.7), ES round trip 1,685.5; Σ bid 69,943.3; mean bid per put 5.174, mean half spread per put 0.139
m0 with costs-1.3.0 fee 1.30 instead of sourced, 2010-2023: 0.90; m0 without the ES leg: 1.61
m0 with costs-1.3.0 fee 1.30 instead of sourced, 2017-2023: 0.80; m0 without the ES leg: 1.46
Deeper 1-day band [0.95, 0.98) H-chain (R2 reported line, no verdict; cost / tail sub-lines added by the Lead after R3), 2010-2023: R +0.4708 (t +3.64, nights 1123, Σ bid 12,367.6, mean bid/put 0.646, mean half spread/put 0.056); m0 4.28; net_1 Σ +5279.5 pts (t +3.32); net_1 / Σbid +0.4269; skew +2.75; DD10 16.2 %
Deeper 1-day band [0.95, 0.98) H-chain (R2 reported line, no verdict; cost / tail sub-lines added by the Lead after R3), 2017-2023: R +0.4554 (t +3.36, nights 803, Σ bid 11,695.6, mean bid/put 0.724, mean half spread/put 0.055); m0 4.58; net_1 Σ +4863.1 pts (t +3.09); net_1 / Σbid +0.4158; skew +2.47; DD10 11.9 %
Deeper band robustness (H-chain R at the bid (t) | net_1 / Σbid (t)):
  ex-2020: R +0.4832 (+3.56) | net_1 +0.4265 (+3.16), nights 1028
  ex-2022: R +0.5783 (+3.86) | net_1 +0.5291 (+3.57), nights 968
  ex-2020-02..04: R +0.4532 (+3.77) | net_1 +0.3992 (+3.34), nights 1098
  era 2010-01..2016-02: R +0.8432 (+3.79) | net_1 +0.7113 (+3.27), nights 240
  era 2016-02..2022-05: R +0.5328 (+3.25) | net_1 +0.4954 (+3.05), nights 582
  era 2022-05..2023: R +0.3163 (+1.27) | net_1 +0.2695 (+1.08), nights 301
  2020-2023: R +0.4457 (+3.07) | net_1 +0.4107 (+2.84), nights 524
  2022-2023: R +0.3816 (+2.02) | net_1 +0.3384 (+1.80), nights 338
  non-release nights: R +0.4337 (+3.04) | net_1 +0.3877 (+2.74), nights 846
  2010-2023: unhedged R +0.5309 (+4.35); H-ES R +0.4625 (+3.83, n 1101); SR net_1/2/3 +0.96 / +0.76 / +0.55; median puts/night 16
  2017-2023: unhedged R +0.5173 (+4.07); H-ES R +0.4461 (+3.53, n 799); SR net_1/2/3 +1.03 / +0.86 / +0.69; median puts/night 22
  top-5 nights' share of Σ net_1 (2010-2023): 0.33; years positive at net_1 13 of 14; by year: 2010 +14, 2011 +133, 2012 +28, 2013 -1, 2014 +61, 2015 +84, 2016 +97, 2017 +49, 2018 +405, 2019 +28, 2020 +1817, 2021 +726, 2022 +832, 2023 +1006

## K3–K5 (G0 per-night r_D = net_1 per put in bp of S_D)

**2010-2023** (1125 nights, 80.4/yr): skew -1.85, DD10 27.8 %, SR 0x/1x/2x/3x +0.41 / -0.01 / -0.24 / -0.47; net_3 mean -3.712 pts/night; D6 NW t of net_1 -0.13; years positive at net_1 8 of 14
**2017-2023** (803 nights, 114.7/yr): skew -1.74, DD10 21.7 %, SR 0x/1x/2x/3x +0.31 / -0.03 / -0.22 / -0.40; net_3 mean -4.651 pts/night; D6 NW t of net_1 -0.21; years positive at net_1 3 of 7

Stress nights (2010-2023 vol-target scale; r in bp of S per put, % = share of vol-target capital):

| D → E | X_E/S−1 | puts | n (pts) | r (bp) | % capital |
|---|---|---|---|---|---|
| 2020-02-25 → 2020-02-26 | -0.38 % | 12 | +211.58 | +55.7 | +2.49 % |
| 2020-02-27 → 2020-02-28 | -0.78 % | 12 | +360.42 | +99.8 | +4.47 % |
| 2020-03-03 → 2020-03-04 | +4.24 % | 12 | -285.96 | -80.2 | -3.59 % |
| 2020-03-05 → 2020-03-06 | -1.70 % | 12 | +235.91 | +64.2 | +2.87 % |
| 2020-03-10 → 2020-03-11 | -4.88 % | 12 | -148.99 | -44.1 | -1.97 % |
| 2020-03-12 → 2020-03-13 | +9.22 % | 9 | -397.36 | -179.2 | -8.02 % |
| 2020-03-17 → 2020-03-18 | -5.15 % | 10 | +193.44 | +75.1 | +3.36 % |
| 2020-03-24 → 2020-03-25 | +1.16 % | 7 | +213.13 | +123.4 | +5.52 % |
| 2020-03-26 → 2020-03-27 | -3.27 % | 11 | +144.60 | +49.0 | +2.19 % |
| 2020-03-30 → 2020-03-31 | -1.61 % | 11 | +275.02 | +94.2 | +4.22 % |
| 2020-03-31 → 2020-04-01 | -4.41 % | 10 | -105.25 | -41.8 | -1.87 % |
| 2022-09-12 → 2022-09-13 | -4.33 % | 17 | -1199.49 | -172.1 | -7.70 % |
| 2022-09-13 → 2022-09-14 | +0.34 % | 16 | +111.40 | +17.3 | +0.77 % |
| 2022-11-09 → 2022-11-10 | +5.53 % | 15 | -701.21 | -125.3 | -5.61 % |
| 2022-11-10 → 2022-11-11 | +0.93 % | 16 | +12.00 | +1.5 | +0.07 % |
| 2018-02-05 | not an eligible night as D or E (weekday / expiry grid) | | | | |

Worst 5 nights (2010-2023): 2020-03-12→2020-03-13 r -179.2 bp (-8.0 %), move +9.22 %; 2022-09-12→2022-09-13 r -172.1 bp (-7.7 %), move -4.33 %; 2018-10-09→2018-10-10 r -164.2 bp (-7.4 %), move -3.28 %; 2022-05-17→2022-05-18 r -156.8 bp (-7.0 %), move -4.04 %; 2010-06-03→2010-06-04 r -147.2 bp (-6.6 %), move -3.45 %

| year | nights | Σ n H-chain (pts) | Σ net_1 (pts) | Σ bid | R |
|---|---|---|---|---|---|
| 2010 | 36 | -7.0 | -17.7 | 85.6 | -0.0821 |
| 2011 | 41 | +148.6 | +114.7 | 564.3 | +0.2633 |
| 2012 | 39 | +59.2 | +29.4 | 340.3 | +0.1739 |
| 2013 | 39 | +44.9 | +12.9 | 361.7 | +0.1241 |
| 2014 | 39 | +63.2 | +26.2 | 496.9 | +0.1272 |
| 2015 | 43 | +193.3 | +144.9 | 869.9 | +0.2222 |
| 2016 | 85 | +10.0 | -77.8 | 1499.0 | +0.0067 |
| 2017 | 95 | +179.9 | +97.5 | 810.6 | +0.2219 |
| 2018 | 91 | -201.6 | -332.4 | 3534.3 | -0.0570 |
| 2019 | 93 | -200.8 | -334.5 | 3001.9 | -0.0669 |
| 2020 | 95 | +546.7 | +335.8 | 11377.2 | +0.0480 |
| 2021 | 91 | +141.5 | -54.4 | 6714.3 | +0.0211 |
| 2022 | 155 | -1393.1 | -1836.8 | 26205.9 | -0.0532 |
| 2023 | 183 | +1883.6 | +1482.2 | 14081.4 | +0.1338 |

## G1 (straddle) / G2 (0.97 same-expiry wing), reported (R2: cannot rescue a G0 K1 failure)
- G1 2010-2023: nights 1125, R (n / Σ short bid) -0.0145 (t -0.36), m0 0.37, net_1 Σ -2647.3 pts (t -0.50), skew -1.79, DD10 34.9 %
- G1 2017-2023: nights 803, R (n / Σ short bid) -0.0195 (t -0.46), m0 0.13, net_1 Σ -3023.6 pts (t -0.58), skew -1.84, DD10 25.1 %
- G2 2010-2023: nights 1113, R (n / Σ short bid) -0.0724 (t -1.72), m0 -0.52, net_1 Σ -6906.4 pts (t -2.35), skew -2.16, DD10 114.7 %
- G2 2017-2023: nights 803, R (n / Σ short bid) -0.0754 (t -1.70), m0 -0.71, net_1 Σ -6524.4 pts (t -2.24), skew -2.03, DD10 69.1 %

Wall 29 s, peak RSS 3.06 GB. Per-night table: `f3_000013_nights.csv`.
