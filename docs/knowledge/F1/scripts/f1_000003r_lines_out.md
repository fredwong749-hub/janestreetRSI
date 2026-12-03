# F1-000003r R3 — engine runs, K0, Stage 2 (rules 59e9b9f on card d286e63)

Engine `run()` 1.3.0, snapshot `c596a2d136de…`, store `/home/fredw/quant/quant-vol-rsi/data/canonical` (as-of <= 2025-06-30), costs-1.2.0 (file unedited), quote fills on every option leg, seed 0, start 2020-01-02, end 2025-06-20; S = 4 contracts per leg. Sessions 2020-01-21 .. 2025-06-20 (1362). UNVALIDATED (CLAUDE.md rule 6). Cost ladder: the engine's cost columns scaled post hoc (exact; costs are not a decision input). ES hedge decided on the 15:57 ET bar, filled at the 15:59 ET bar open (labelled deviation from 16:02 ET: ES bars from 16:00 ET are `eth`).

| run | cycles | instruments | wall s | peak RSS GB | config_hash | digest |
|---|---|---|---|---|---|---|
| U | 65 | 196 | 30 | 5.57 | `e2d38db3e8af…` | `d0b67c7dd7ce…` |
| L | 65 | 131 | 27 | 5.47 | `343654a6b3d5…` | `9b7d26134688…` |
| G0 | 65 | 180 | 29 | 5.51 | `d3b6b283b26b…` | `73a49d22529a…` |
| G2 | 46 | 139 | 24 | 5.20 | `685749b2fb22…` | `c3ec355e90c4…` |

Composition check (R2 §(d)): max |G0 composed from U/L - G0 direct| per day = 1.16e-10 USD (ok).

## K0

| line | value | STOP if | status |
|---|---|---|---|
| K0-a coverage | cycles without an ATM pair / put: 0 / 0 | > 10 % | ok |
| K0-b marks U | straddle legs carried 223/2594 = 0.086; put 104/1297 = 0.080 | > 5 % / > 10 % | STOP |
| K0-h b12 U | cbbo fills 195, bad 0, sells at bid 0 0; cbbo marks 2231, bad 0 | any bad | ok |
| K0-p proxy fills U | 0 of 195 option fills; orders rejected 0, cancelled 0 | > 0 flag | ok |
| K0-b marks L | straddle legs carried 223/2594 = 0.086; put 0/0 = 0.000 | > 5 % / > 10 % | STOP |
| K0-h b12 L | cbbo fills 130, bad 0, sells at bid 0 0; cbbo marks 1508, bad 0 | any bad | ok |
| K0-p proxy fills L | 0 of 130 option fills; orders rejected 0, cancelled 0 | > 0 flag | ok |
| K0-b marks G0 | straddle legs carried 223/2594 = 0.086; put 72/981 = 0.073 | > 5 % / > 10 % | STOP |
| K0-h b12 G0 | cbbo fills 179, bad 0, sells at bid 0 0; cbbo marks 2075, bad 0 | any bad | ok |
| K0-p proxy fills G0 | 0 of 179 option fills; orders rejected 0, cancelled 0 | > 0 flag | ok |
| K0-b marks G2 | straddle legs carried 147/1834 = 0.080; put 52/917 = 0.057 | > 5 % / > 10 % | STOP |
| K0-h b12 G2 | cbbo fills 138, bad 0, sells at bid 0 0; cbbo marks 1493, bad 0 | any bad | ok |
| K0-p proxy fills G2 | 0 of 138 option fills; orders rejected 0, cancelled 0 | > 0 flag | ok |
| K0-c SET | cycles without SPX.SET 0 | > 2 | ok |
| K0-d recon | corr(sigma_ATM,D mids, VIX_D) 0.988 | < 0.90 | ok |
| K0-e causality | decisions from D_k close samples (asserted <= D+1 00:00:01 UTC), HAR forecast made at D_k 10:00, ADV rows dated <= D_k; fills at E_k 09:31 (b12) | any | ok (asserted) |
| K0-f HAR at D_k | NaN forecasts 0 | > 3 | ok |
| K0-s state plumbing | sign(g_k) at mids vs the record's trade closes differs in 2/65 cycles (2020-06-19, 2022-06-17) | > 20 % | ok |
| info | states short 49, long 16; G2 q: {0: 19, 1: 12, 2: 10, 3: 6, 4: 7, 5: 5, 6: 4, 7: 2}; ATM ADV steps > 0 in 19 cycles | | |

## Stage 2 (engine 1x = costs-1.2.0 quote fills incl. sqrt impact)

| rule | G0 (sign) | G1 (one-sided, composed) | G2 (size) | U (always short) | L (always long, reported) | KILL unless |
|---|---|---|---|---|---|---|
| S2-1 net SR 0x / 1x / 2x / 3x | -0.069 / -0.278 / -0.484 / -0.684 | -0.226 / -0.421 / -0.612 / -0.797 | -0.137 / -0.287 / -0.435 / -0.580 | -0.117 / -0.304 / -0.490 / -0.672 | -0.028 / -0.225 / -0.420 / -0.610 | 0.70 / 0.3 / > 0 |
| S2-1 gross / cost = m0; stress-5x SR | -80,049 / 243,278 = -0.33; -0.505 | -197,280 / 170,828 = -1.15; -0.600 | -106,637 / 116,514 = -0.92; -0.388 | -157,055 / 253,455 = -0.62; -0.514 | -29,914 / 213,768 = -0.14; -0.441 | m0 >= 3; >= 0.5 |
| S2-1 cycle SR 0x / 1x / 2x / 3x (mark-free) | -0.244 / -1.001 / -1.754 / -2.465 | -0.801 / -1.455 / -2.017 / -2.468 | -0.609 / -1.254 / -1.803 / -2.222 | -0.245 / -0.634 / -1.011 / -1.372 | -0.081 / -0.662 / -1.239 / -1.792 | 1x >= 0.70, 3x > 0 |
| S2-i 2022-25: daily SR 0x / 1x / 3x; cycle mean 0x / 1x / 3x (USD) | -0.140 / -0.370 / -0.815; -2,332 / -6,198 / -13,929 | -0.259 / -0.437 / -0.783; -3,919 / -6,645 / -12,095 | -0.173 / -0.293 / -0.527; -2,095 / -3,544 / -6,441 | -0.393 / -0.617 / -1.049; -6,950 / -10,949 / -18,948 | 0.165 / -0.068 / -0.525; 2,448 / -976 / -7,822 | 3x > 0 both |
| S2-i 2022-25 alpha t: weekly (1x) / cycle (1x, mark-free) | -1.55 / -2.43 (41 cycles) | -2.22 / -3.72 (41 cycles) | -1.71 / -3.48 (41 cycles) | -3.14 / -4.47 (41 cycles) | -0.17 / 0.18 (41 cycles) | >= 2 both |
| S2-2 SR - SR(U) at 1x | +0.026 | -0.117 | +0.017 | +0.000 | +0.079 | > 0 |
| S2-3 shuffle (G0, 200 composed permutations, seed 0) | p = 0.510; perm p95 -0.111 | G2 permutations not computed (q not linear) | | | | G0 above p95 |
| S2-4 weekly alpha t 2020-25 / 2022-25; ES net (t), share | -1.38 / -1.55; -491,398 (-1.25), 1.52 | -2.54 / -2.22; -199,599 (-0.67), 0.54 | -1.83 / -1.71; -157,324 (-0.72), 0.71 | -1.17 / -3.14; 77,852 (0.20), -0.19 | -0.94 / -0.17; -133,623 (-0.34), 0.55 | >= 2 both |
| S2-4 cycle alpha t 2020-25 (mark-free) | -2.07 | -3.58 | -3.05 | -0.39 | -1.05 | >= 2 |
| S2-5 MinTRL (adj) vs n; MinBTL(6) | inf vs 1362; inf y | inf vs 1362; inf y | inf vs 1362; inf y | inf vs 1362; inf y | inf vs 1362; inf y | <= n; <= 5.5 y |
| S2-6 DD10; trigger; put on worst-2.5 % / main loss | 0.225; False; -18,196 / 1,298,672 | 0.258; True; -33,108 / 850,846 | 0.195; True; -54,347 / 819,770 | 0.306; True; 25,548 / 1,453,876 | 0.204; False; 0 / 1,307,694 | DD10 <= 15 %; (trigger and put fails) = KILL |
| S2-7 top-5 share; years positive | inf; 1/6 | inf; 0/6 | inf; 0/6 | inf; 1/6 | inf; 2/6 | <= 25 %; >= 4/6 |
| S2-8 stress DD10 (2020 / 2024-08 / 2025-04 / 2022) | 0.070 / 0.029 / 0.037 / 0.080 | 0.000 / 0.039 / 0.023 / 0.098 | 0.000 / 0.011 / 0.016 / 0.066 | 0.077 / 0.025 / 0.057 / 0.071 | 0.076 / 0.007 / 0.031 / 0.065 | 15 / 15 / 15 / 10 % |
| S2-9 era SR 2020-21 / 2022-25; cycle mean (1x) | -0.145 / -0.370; -2,885 / -6,198 | -0.403 / -0.437; -3,986 / -6,645 | -0.277 / -0.293; -3,244 / -3,544 | 0.067 / -0.617; 1,601 / -10,949 | -0.434 / -0.068; -8,487 / -976 | > 0 both |
| S2-10 option / ES sides a year | 132 / 333 | 109 / 252 | 78 / 190 | 144 / 333 | 96 / 333 | flag > 160 / > 350 |

Year net (USD, 1x):

| year | G0 | G1 | G2 | U | L |
|---|---|---|---|---|---|
| 2020 | -7,859 | -58,143 | -3,739 | 111,509 | -63,198 |
| 2021 | -59,995 | -37,531 | -74,122 | -71,407 | -139,112 |
| 2022 | -71,636 | -84,427 | -38,250 | -154,835 | 35,098 |
| 2023 | -36,665 | -27,292 | -45,458 | -49,149 | -91,082 |
| 2024 | -163,660 | -131,053 | -40,082 | -144,638 | -16,984 |
| 2025 | 16,489 | -29,660 | -21,500 | -101,989 | 31,597 |

G0 attribution (USD, 1x): short straddles 326,032; long straddles 401,856; tail put -344,424; ES hedge -463,513; option costs -215,393; ES costs -27,886; net -323,327

G0 option cost split (USD): half spread 38,960, impact 175,502, fees 931; record (proxy B, F1-000003 R3): option costs 98,485.

## Mechanical reading (verdict rule of 59e9b9f)

- G0: first failing S2-1 (cost-dominated); all failing ['S2-1', 'S2-i', 'S2-3', 'S2-4', 'S2-5', 'S2-6', 'S2-7', 'S2-9']; mark-free KILL lines failing ['S2-1 cycle', 'S2-i cycle', 'S2-4 cycle', 'S2-9 cycle']
- G1: first failing S2-1 (cost-dominated); all failing ['S2-1', 'S2-i', 'S2-2', 'S2-4', 'S2-5', 'S2-6', 'S2-7', 'S2-9']; mark-free KILL lines failing ['S2-1 cycle', 'S2-i cycle', 'S2-4 cycle', 'S2-9 cycle']
- G2: first failing S2-1 (cost-dominated); all failing ['S2-1', 'S2-i', 'S2-4', 'S2-5', 'S2-6', 'S2-7', 'S2-9']; mark-free KILL lines failing ['S2-1 cycle', 'S2-i cycle', 'S2-4 cycle', 'S2-9 cycle']

Peak RSS of this read-out 1.60 GB.
