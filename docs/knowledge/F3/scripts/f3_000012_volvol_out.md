# F3-000012 R3 output — HSST Table 6B put line on owned VIX-root chains (Store.as_of, snapshot 20163b17e003)

UNVALIDATED (CLAUDE.md rule 6). Seller sign. r_idx = seller gain / VIX_t0 (HSST % of index); r_prem = / put mid.
NW 2 lags on the monthly series. Line H = VX-delta-hedged at daily settles (Black-76, entry IV fixed).

## K0

Cycles (monthly expiries 2010-02..2023-12): 167; entry session found within 3 sessions: 166 (late by 1/2 sessions: 1/4).
- K0-a U whole 2010-23: cycles 167, with >= 1 quoted band put 0.982, marked 164 (0.982) -> ok; K0-e ok
- K0-a U POST: cycles 83, with >= 1 quoted band put 0.988, marked 82 (0.988) -> ok; K0-e ok
- K0-a H whole 2013-05+: cycles 127, with >= 1 quoted band put 0.984, marked 125 (0.984) -> ok; K0-e ok
- K0-a H POST: cycles 83, with >= 1 quoted band put 0.988, marked 82 (0.988) -> ok; K0-e ok
- band size (puts per marked cycle): mean 2.15, median 2, max 4
- K0-b settlement stand-in: |VIX open on E - VRO| over 128 cycles: median 0.345, mean 0.522, p90 1.201 -> U whole sample kept; stand-in-settled cycles 38
- K0-d forward: |F_parity,t0 - VX settle_t0| over 127 cycles: median 0.050, p90 0.325, mean signed -0.056 -> ok
- K0-c causality: every read asserted available_ts <= 2025-06-30 23:59:59 UTC; entry rows asserted visible at t0+1 00:00:01 UTC

## Descriptives (marked U cycles)

VIX_t0 mean 18.77; F_parity mean 19.88; band put mid mean 0.600 pts; strike mean 16.89; put IV mean 0.748; DTE median 27; share of band puts finishing ITM 0.386; quoted half spread 0.033 pts = 0.110 of mid; hedge cost (H) 0.0898 pts per put per cycle

## K1 (gross) / K2 (net, 1x cost) — mean | NW t | n | share > 0

| line | sample | r_idx gross | r_idx net | r_prem gross | r_prem net |
|---|---|---|---|---|---|
| U | whole | -0.0084 | -2.09 | 164 | 0.65 | -0.0111 | -2.75 | 164 | 0.64 | -0.2154 | -1.29 | 164 | 0.66 | -0.3749 | -2.25 | 164 | 0.66 |
| U | POST 2017-23 | -0.0048 | -0.88 | 82 | 0.63 | -0.0074 | -1.35 | 82 | 0.62 | -0.1443 | -0.72 | 82 | 0.65 | -0.2765 | -1.38 | 82 | 0.65 |
| U | 2010-16 | -0.0120 | -2.06 | 82 | 0.67 | -0.0148 | -2.54 | 82 | 0.66 | -0.2865 | -1.07 | 82 | 0.68 | -0.4733 | -1.78 | 82 | 0.68 |
| H | whole | +0.0060 | +2.92 | 125 | 0.59 | -0.0020 | -0.93 | 125 | 0.43 | +0.1485 | +1.53 | 125 | 0.58 | -0.2944 | -2.59 | 125 | 0.43 |
| H | POST 2017-23 | +0.0098 | +4.15 | 82 | 0.67 | +0.0021 | +0.91 | 82 | 0.51 | +0.3475 | +3.29 | 82 | 0.67 | -0.0144 | -0.13 | 82 | 0.51 |
| H | 2013-16 | -0.0013 | -0.41 | 43 | 0.44 | -0.0099 | -3.00 | 43 | 0.28 | -0.2310 | -1.53 | 43 | 0.42 | -0.8285 | -4.42 | 43 | 0.28 |

HSST reference (buyer, 2006-16): -0.0244 of the index (t -3.24), -0.673 of the price (t -3.07) -> seller +0.0244 / +0.673.

- line U: K1 FAIL, K2 FAIL; m0 = sum gross / sum cost = -3.13; net 2x -0.0138 | -3.42 | 164 | 0.61; net 3x -0.0165 | -4.08 | 164 | 0.57
- line H: K1 PASS, K2 FAIL; m0 = sum gross / sum cost = 0.75; net 2x -0.0100 | -4.45 | 125 | 0.34; net 3x -0.0179 | -7.54 | 125 | 0.22

## Secondary (no verdict): band on m_spot = K / VIX_t0 in [0.80, 0.90], gross r_idx

- U whole: -0.0092 | -1.86 | 115 | 0.68
- U POST: -0.0043 | -0.74 | 69 | 0.68
- H whole: +0.0078 | +4.06 | 87 | 0.66
- H POST: +0.0092 | +5.06 | 69 | 0.68

## K3 D9 (10 % vol, net r_idx, additive equity) / K4 D10 / K5 D6 — computed for both lines, binding only on alive lines

- U: DD10 95.4 % (peak 2010-01-21 -> trough 2023-11-16); top-5 share nan; SR -0.69; NW t -2.75
  years positive 5/14: 2010 -11.9, 2011 -13.3, 2012 -47.0, 2013 -6.6, 2014 +2.6, 2015 +7.7, 2016 -52.6, 2017 -24.1, 2018 +21.0, 2019 -28.3, 2020 +10.9, 2021 +12.4, 2022 -4.3, 2023 -48.1
  W1 2016-03..2017-12: n 21, scaled sum -34.9 %, window DD 34.9 %
  W2 2019-01..2019-12: n 12, scaled sum -14.7 %, window DD 15.6 %
  W3 2023-01..2023-12: n 11, scaled sum -24.9 %, window DD 26.5 %
  W4 2010-07..2011-06: n 11, scaled sum -11.3 %, window DD 15.8 %
  spike 2018-02: n 1, scaled sum +2.4 %, window DD 0.0 %
  spike 2020-02..04: n 3, scaled sum -2.1 %, window DD 3.3 %
  2022: n 12, scaled sum -2.2 %, window DD 7.6 %
  worst cycles (net r_idx): 2016-07-20 -0.239, 2011-04-20 -0.209, 2012-03-21 -0.198, 2016-04-20 -0.175, 2023-06-21 -0.167
- H: DD10 59.4 % (peak 2013-06-20 -> trough 2017-04-20); top-5 share nan; SR -0.28; NW t -0.93
  years positive 6/11: 2013 +0.4, 2014 -6.3, 2015 -17.1, 2016 -19.5, 2017 +4.7, 2018 -6.2, 2019 +4.6, 2020 +8.4, 2021 -1.6, 2022 +1.4, 2023 +6.3
  W1 2016-03..2017-12: n 21, scaled sum -17.5 %, window DD 30.5 %
  W2 2019-01..2019-12: n 12, scaled sum +5.4 %, window DD 4.0 %
  W3 2023-01..2023-12: n 11, scaled sum +7.5 %, window DD 2.1 %
  spike 2018-02: n 1, scaled sum +1.5 %, window DD 0.0 %
  spike 2020-02..04: n 3, scaled sum +0.2 %, window DD 2.9 %
  2022: n 12, scaled sum +1.6 %, window DD 5.7 %
  worst cycles (net r_idx): 2016-07-20 -0.081, 2021-12-22 -0.077, 2020-06-17 -0.075, 2016-11-16 -0.061, 2017-05-17 -0.060

## Mechanism sanity (no verdict): gross r_idx by VX term-structure state at t0 (contango = F_parity > VIX_t0)

- U: contango -0.0077 | -1.77 | 134 | 0.67; backwardation -0.0115 | -1.02 | 30 | 0.57; difference of means +0.0038
- H: contango +0.0044 | +1.88 | 104 | 0.57; backwardation +0.0141 | +2.82 | 21 | 0.71; difference of means -0.0097
- hedge sign check: corr(g_U, S - F0) +0.413, corr(g_H, S - F0) -0.251 -> ok

Wall time 9.2 s; peak RSS 1.54 GB (< 8 GB budget).
