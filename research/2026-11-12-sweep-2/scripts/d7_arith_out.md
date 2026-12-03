# d7_arith.py output (pure arithmetic; run 2026-11-12)

| sample | years | min annual SR for MinTRL <= L (daily) | (monthly) | max independent trials N at SR 0.5 (MinBTL) | at SR 0.8 | at SR 1.0 |
|---|---|---|---|---|---|---|
| OPRA 2023-01..2025-06 | 2.5 | 1.04 | 1.08 | 2 | 5 | 10 |
| OPRA 2020-01..2025-06 | 5.5 | 0.70 | 0.71 | 4 | 18 | 59 |
| OPRA 2013-04..2025-06 (catalog start) | 12.25 | 0.47 | 0.47 | 14 | 222 | 2433 |
| VX settles 2013-05..2025-06 | 12.1 | 0.47 | 0.48 | 14 | 210 | 2245 |
| ES 2010-06..2025-06 | 15.1 | 0.42 | 0.43 | 22 | 603 | 11089 |
| SPX/VIX 2008-01..2025-06 | 17.5 | 0.39 | 0.40 | 31 | 1385 | 39322 |

MinBTL(N=3, SR) years (one hypothesis, default budget 3 trials): SR 0.5: 2.91, SR 0.7: 1.48, SR 0.8: 1.14, SR 1.0: 0.73, SR 1.4: 0.37
MinBTL(N=1, SR) = 0 by construction (E[max_1] = 0): a single pre-registered trial is bound by MinTRL only.
