# F3-000006r R3 step 2 — engine runs, K0-b/c/h/p, K1 on the engine's sales, K2-K9 (rules 59e9b9f, card d286e63)

Engine `run()` 1.3.0, snapshot `c596a2d136de…`, store `/home/fredw/quant/quant-vol-rsi/data/canonical` (as-of <= 2025-06-30), costs-1.2.0 (`configs/costs.yaml` unedited; config_hash per run below), quote fills on every option leg (`quotes: options_quotes_marks`), seed 0, start 2020-01-02, end 2025-06-20. Sample sessions 2020-01-21 .. 2025-06-20 (1362). UNVALIDATED (CLAUDE.md rule 6). Cost ladder = the engine's cost columns (half spread + impact + fees, option and ES) scaled post hoc (the engine reads `quote_half_spread_mult` from the costs file only; costs are not a decision input, so the scaling is exact). ES hedge decided on the 15:57 ET bar and filled at the 15:59 ET bar open (labelled deviation from the card's 16:02 ET: ES bars from 16:00 ET are `eth`).

| member | cycles traded | instruments | wall s | peak RSS GB | config_hash | Result digest |
|---|---|---|---|---|---|---|
| G0 | 65 | 3851 | 283 | 6.35 | `df6db8e098fd…` | `0ecd920ce885…` |
| G1 | 65 | 4546 | 343 | 6.53 | `3bd8985aaaa9…` | `5eb32bc0559e…` |
| G2 | 54 | 3225 | 228 | 6.07 | `566444c132ee…` | `e88e3e5e70d5…` |

## K1 — premium on the strikes G0 actually sold in the engine (decides; stand-in prediction in `f3_000006r_k1_out.md`)

Sold legs (engine): 2266 strikes over 65 cycles; median sig2_sold(engine) / sig2_sold(predicted) 1.0000.

| object | 2020-25 mean (t) | 2022-25 mean (t) | ex-2020-03 mean (t) | rule |
|---|---|---|---|---|
| (1) sig2_sold(engine sales, E open mids) - RV(E,T] | 0.0070 (0.75) | 0.0086 (1.78) | 0.0166 (3.93) | FAIL |
| (2) sig2_sold(engine sales) - RV_cc(E,T] | 0.0011 (0.09) | 0.0050 (0.88) | 0.0127 (2.83) | FAIL |
| (3) sig2_band,D(D close mids) - RV(E,T] | 0.0026 (0.26) | 0.0057 (1.22) | 0.0125 (3.27) | FAIL |
| ATM control sigma_ATM,D^2 - RV(E,T] | -0.0050 (-0.53) | -0.0001 (-0.03) | 0.0049 (1.34) | t < 2 required |

**K1 KILL (no-mechanism)** (inputs: E_k open / D_k close quote mids, SPX bars, SET; no intermediate-day mark).

## K0 lines from the engine runs (per member)

| line | G0 | G1 | G2 | STOP if |
|---|---|---|---|---|
| K0-b short orders not filled | 0.0013 (3/2272) | 0.0013 (3/2272) | 0.0016 (3/1887) | > 5 % |
| K0-b tail incomplete (cycles) | 0.000 | 0.000 | 0.000 | > 10 % |
| K0-c carried leg-days short | 0.239 (10823/45215) | 0.239 (10823/45215) | 0.233 (8780/37656) | > 10 % |
| K0-c carried leg-days tail | 0.438 (13814/31556) | 0.464 (21049/45398) | 0.445 (11909/26751) | > 30 % |
| K0-h b12 (cbbo fills / bad fill / cbbo sell at bid 0 / cbbo marks / bad mark) | 3847 / 0 / 0 / 57227 / 0 | 4542 / 0 / 0 / 73440 / 0 | 3221 / 0 / 0 / 48975 / 0 | any bad |
| K0-p proxy option fills | 0 of 3847 | 0 of 4542 | 0 of 3221 | > 0 flag |
| engine: option orders rejected (reason) / cancelled after E_k open | {} / 3 | {} / 3 | {} / 3 | |
| engine quote counts | {'fills_by_quote_source': {'bar': 1058, 'cbbo': 3847, 'expiry': 3847}, 'spread_cost_by_quote_source': {'bar': 26540.625, 'cbbo': 79657.5, 'expiry': 0.0}, 'settlements_by_mark_source': {'bar': 1352, 'cbbo': 57227, 'payoff': 3847, 'trade_close': 289085}, 'n_no_bid_waits': 3} | {'fills_by_quote_source': {'bar': 1058, 'cbbo': 4542, 'expiry': 4542}, 'spread_cost_by_quote_source': {'bar': 26540.625, 'cbbo': 94355.0, 'expiry': 0.0}, 'settlements_by_mark_source': {'bar': 1352, 'cbbo': 73440, 'payoff': 4542, 'trade_close': 351354}, 'n_no_bid_waits': 3} | {'fills_by_quote_source': {'bar': 873, 'cbbo': 3221, 'expiry': 3221}, 'spread_cost_by_quote_source': {'bar': 21671.875, 'cbbo': 58045.0, 'expiry': 0.0}, 'settlements_by_mark_source': {'bar': 1352, 'cbbo': 48975, 'payoff': 3221, 'trade_close': 247935}, 'n_no_bid_waits': 3} | |

## K2-K9 (engine 1x = costs-1.2.0 quote fills incl. sqrt impact; m x scales every cost term)

| rule | G0 | G1 | G2 | KILL unless |
|---|---|---|---|---|
| K2 net SR 0x / 1x / 2x / 3x (daily) | -0.027 / -0.125 / -0.223 / -0.320 | -0.060 / -0.159 / -0.257 / -0.354 | 0.094 / 0.018 / -0.058 / -0.135 | 1x >= 0.70, 2x >= 0.3, 3x > 0 |
| K2 m0 = gross / cost; stress-5x SR | gross -84,374 / cost 308,402 = -0.27; -0.275 | gross -204,127 / cost 333,106 = -0.61; -0.307 | gross 282,276 / cost 228,880 = 1.23; -0.080 | m0 >= 3; >= 0.5 |
| K2 cycle SR 0x / 1x / 2x / 3x (mark-free) | -0.079 / -0.361 / -0.628 / -0.879 | -0.190 / -0.488 / -0.766 / -1.024 | 0.537 / 0.100 / -0.322 / -0.720 | 1x >= 0.70, 3x > 0 |
| K2 cost split: option half spread / impact / fees; ES | 79,658 / 174,679 / 5,147; 48,918 (impact/spread 2.19) | 94,355 / 182,489 / 7,344; 48,918 (impact/spread 1.93) | 58,045 / 127,906 / 4,274; 38,655 (impact/spread 2.20) | reported |
| K3 weekly alpha t 2020-25 / 2022-25; ES leg net (t), share | -0.52 / -0.74; -241,731 (-0.21), 0.62 | -0.76 / -0.89; -241,731 (-0.21), 0.45 | 0.15 / -0.20; 172,258 (0.18), 3.23 | >= 2 both; ES not > 0 at t >= 2 |
| K3 cycle alpha t 2020-25 / 2022-25 (mark-free) | -1.00 / -1.03 | -1.22 / -1.17 | -0.34 / -0.37 | >= 2 both |
| K4 MinTRL (adj) vs n; skew, kurt; MinBTL(3) | inf vs 1362; 0.87, 279; inf y | inf vs 1362; 0.33, 281; inf y | 2144678 vs 1362; 1.59, 333; 2291.6 y | <= n; <= 5.5 y |
| K5 DD10; trigger (skew main, ES97.5/sigma) | 0.125; False (0.31, 2.59/2.95) | 0.147; False (0.31, 2.52/2.95) | 0.116; False (1.06, 2.31/2.61) | <= 15 % |
| K5 tail effect test: tail on main's worst-2.5 % days / main loss (share) | -256,320 / 2,998,390 (-0.085) | -368,755 / 2,998,390 (-0.123) | -232,441 / 2,264,212 (-0.103) | > 0 and >= 25 % |
| K5 worst days SPX-up: n; tail on up / down days | 18 of 35; -399,027 / 142,707 | 18 of 35; -543,942 / 175,187 | 13 of 29; -315,552 / 83,111 | reported |
| K6 top-5 share; years positive | inf; 3/6 | inf; 2/6 | 28.91; 2/6 | <= 25 %; >= 4/6 |
| K8 stress DD10 (2020 / 2024-08 / 2025-04 / 2022 / non-spike) | 0.111 / 0.014 / 0.077 / 0.025 / 0.008 | 0.114 / 0.012 / 0.070 / 0.024 / 0.007 | 0.116 / 0.015 / 0.014 / 0.029 / 0.009 | 15/15/15/10/10 % |
| K9 option / ES sides a year; option rejects share | 733 / 524; 0.0000 | 1045 / 524; 0.0000 | 608 / 428; 0.0000 | flag > 900 / > 700; KILL > 1 % |
| era SR 2020-21 / 2022-25 (daily, 1x); cycle mean 2022-25 0x / 1x / 3x | -0.037 / -0.390; -3,991 / -8,276 / -16,845 | -0.073 / -0.466; -5,361 / -9,939 / -19,095 | 0.051 / -0.079; 2,947 / -1,127 / -9,275 | reported |

## Attribution (USD over the sample, 1x) and year net

| component | G0 | G1 | G2 |
|---|---|---|---|
| short strip | 337,427 | 337,427 | 200,607 |
| tail strip | -228,988 | -348,741 | -129,244 |
| ES hedge | -192,813 | -192,813 | 210,912 |
| option costs short | -225,090 | -225,090 | -165,776 |
| option costs tail | -34,393 | -59,097 | -24,450 |
| ES costs | -48,918 | -48,918 | -38,655 |
| net | -392,776 | -537,232 | 53,396 |

| year | G0 | G1 | G2 |
|---|---|---|---|
| 2020 | -220,317 | -270,665 | -49,651 |
| 2021 | 155,072 | 129,733 | 140,234 |
| 2022 | -36,671 | -63,595 | -38,972 |
| 2023 | 129,595 | 117,863 | 105,529 |
| 2024 | 5,327 | -10,472 | -14,448 |
| 2025 | -425,781 | -440,096 | -89,296 |

Stress windows (G0, USD):

| window | dd10 | bound | net_usd | tail_usd | es_usd |
|---|---|---|---|---|---|
| 2020-02-19..2020-04-03 | 0.111 | 0.150 | -241,471.247 | 63,402.287 | 918,798.011 |
| 2024-07-31..2024-08-09 | 0.014 | 0.150 | -53,410.791 | 70.000 | -37,894.791 |
| 2025-04-01..2025-04-30 | 0.077 | 0.150 | -398,652.258 | -17,530.640 | -333,274.231 |
| 2022-01-03..2022-10-31 | 0.025 | 0.100 | -2,721.014 | -70,879.844 | -69,082.209 |
| 2021-09-02..2022-03-07 (non-spike) | 0.008 | 0.100 | 124,571.170 | -56,266.762 | -210,618.200 |

## Mechanical reading per member (verdict rule of 59e9b9f)

- G0: K0-b ok, K0-c STOP, K0-h ok; first failing rule K1 (no-mechanism); mark-free KILL lines failing: ['K1', 'K2-cycle', 'K3-cycle']; failing: K1, K2, K3, K4, K5, K6
- G1: K0-b ok, K0-c STOP, K0-h ok; first failing rule K1 (no-mechanism); mark-free KILL lines failing: ['K1', 'K2-cycle', 'K3-cycle']; failing: K1, K2, K3, K4, K5, K6
- G2: K0-b ok, K0-c STOP, K0-h ok; first failing rule K1 (no-mechanism); mark-free KILL lines failing: ['K1', 'K2-cycle', 'K3-cycle']; failing: K1, K2, K3, K4, K5, K6

K7 (random bands, mark-free twin): see `f3_000006r_k7_out.md`.

Peak RSS of this read-out 1.72 GB.
