# F3-000011 R3 output — event-spanning SPXW calendar (task RSI-PANEL-003)

Snapshot `20163b17e0035423256c282adf51e7f5882429c817f5760f480e396e0b36285c`, Store.as_of only, as-of 2025-06-30 23:59:59+00:00. Rules: R1 a9485a4, R2 bf09d37. UNVALIDATED (rule 6).
SPX sessions 2009-12-01..2024-01-31 (3565); SPXW expiries in store 1553, dropped as non-session dates 1 (['2018-12-05']); pre-2016 Friday set 234, 2016+ set 1290.
Windows built: 2618 ({'placebo': 2288, 'event': 175, 'nfp': 155})
options_eod rows read (SPXW, needed expiries only): 17,462,100; (expiry, session) cells kept 6,210

## K0 — coverage, causality, IV, structure

| kind | era | in structure | marked | coverage | not marked: entry not quoted / exit not quoted / no SPX close |
|---|---|---|---|---|---|
| event | pre-2016 | 27 | 21 | 0.778 | 2 / 4 / 0 |
| event | 2016+ | 148 | 145 | 0.980 | 1 / 2 / 0 |
| event | all | 175 | 166 | 0.949 | 3 / 6 / 0 |
| placebo | pre-2016 | 607 | 515 | 0.848 | 55 / 37 / 0 |
| placebo | 2016+ | 1681 | 1623 | 0.965 | 27 / 31 / 0 |
| placebo | all | 2288 | 2138 | 0.934 | 82 / 68 / 0 |
| nfp | pre-2016 | 63 | 55 | 0.873 | 8 / 0 / 0 |
| nfp | 2016+ | 92 | 91 | 0.989 | 1 / 0 / 0 |
| nfp | all | 155 | 146 | 0.942 | 9 / 0 / 0 |

Structure drops (K0-e, before coverage): event 2016+: in_structure 148; event pre-2016: gap_gt_7 93, in_structure 27; nfp 2016+: in_structure 92; nfp pre-2016: no_expiry 1, gap_gt_7 7, in_structure 63; placebo 2016+: gap_gt_7 4, in_structure 1681, release_in_window 51; placebo pre-2016: no_expiry 4, gap_gt_7 703, in_structure 607, release_in_window 39
Primary releases in 2010-01-04..2023-12-29: 270; not an SPX session: 2
K0-a event coverage 0.949 (ok); K0-b placebo coverage 0.934, n 2138 (ok); K0-c causality asserted per read (ok); K0-d E2 IV not finite 0.000% (ok)

## K1 / K2 — event − placebo, OLS with hold-length FE, NW(5); r and cost in bp of X_Q

| sample | n ev / pl | r event / placebo mean | **r: ev − pl (t), FE** | no-FE (t) | c₁ (1× quoted RT) | 2·c₁ | K1 | K2 |
|---|---|---|---|---|---|---|---|---|
| whole 2010-2023 | 166 / 2138 | +4.06 / +0.60 | **+3.50 (+0.56)** | +3.46 (+0.57) | 8.24 | 16.48 | KILL | KILL |
| ex-2022 | 146 / 1930 | +11.96 / +1.62 | **+10.62 (+2.21)** | +10.34 (+2.19) | 8.81 | 17.62 | PASS | KILL |
| 2016-2023 | 145 / 1623 | +2.24 / -0.58 | **+3.32 (+0.47)** | +2.82 (+0.41) | 6.32 | 12.64 | PASS | — |
| 2010-2015 (no verdict) | 21 / 515 | +16.62 / +4.34 | **+12.37 (+1.11)** | +12.28 (+1.18) | 21.51 | 43.01 | — | — |
| 2022 alone (no verdict) | 20 / 208 | -53.60 / -8.81 | **-44.34 (-1.23)** | -44.79 (-1.25) | 4.08 | 8.16 | — | — |
| ex-2022-H2 seam (no verdict) | 156 / 2027 | +10.27 / +0.51 | **+10.03 (+2.11)** | +9.76 (+2.09) | 8.62 | 17.25 | — | — |

Reported lines (no verdict), whole sample unless stated, FE regression:

| line | n ev / pl | ev − pl (t) |
|---|---|---|
| r, FOMC (scheduled) only | 77 / 2138 | +10.32 (+1.44) |
| r, CPI only | 96 / 2138 | +0.20 (+0.02) |
| r, adjacent-release events dropped | 162 / 2138 | +3.95 (+0.62) |
| r, NFP secondary, whole 2010-2023 | 146 / 2138 | -2.35 (-0.37) |
| r, NFP secondary, ex-2022 | 134 / 1930 | -6.61 (-1.01) |
| r_unc (short E2 only), whole 2010-2023 | 166 / 2138 | +4.55 (+0.69) |
| r_unc (short E2 only), ex-2022 | 146 / 1930 | +9.70 (+1.99) |
| r, era pre-2016 | 21 / 515 | +12.37 (+1.11) |
| r, era 2016+ | 145 / 1623 | +3.32 (+0.47) |

Event cost split (whole, bp of X_Q, mean): quoted half spreads 6.72, fees + ES 1.52; E2 premium 132.9 bp, E1 premium 71.2 bp; E2 bought back on 51 of 166 events; hold sessions (E1→exit) distribution {1: 69, 2: 73, 3: 18, 4: 1, 5: 5}.

## K3–K6 — event-only book (one calendar per marked FOMC/CPI event, bp of X_Q), whole sample

Events 166 over 13.98 yr = 11.9/yr. Mean net 0×/1×/2×/3×: +2.54 / -4.18 / -10.90 / -17.62 bp.
- K3 (D2): SR 0×/1×/2×/3× +0.12 / -0.19 / -0.50 / -0.80 → KILL
- K4 (D6): NW(5) t of net_1 mean -0.65 (mean -4.18 bp) → KILL
- K5 (D9): at 10 % vol target max drawdown 56.9 %, skew -2.61 → KILL. CPI shocks in vol-target %: {'2022-09-13': -17.66, '2022-11-10': -15.99}; worst 5 events (bp): 2022-09-13 CPI -450.7, 2022-11-10 CPI -408.0, 2021-01-27 FOMC -266.3, 2023-11-14 CPI -171.7, 2022-05-04 FOMC -169.4
- K6 (D10): top-5 share nan, positive years 9 of 14, SR 1× -0.19 → KILL
  Year sums net_1 (bp): 2010 -176, 2011 +8, 2012 +32, 2013 -93, 2014 +50, 2015 +4, 2016 +56, 2017 -58, 2018 +30, 2019 +33, 2020 +198, 2021 -5, 2022 -1154, 2023 +379

## Data-honesty lines (no verdict)

1. Seam: marked windows with a snapshot in 2022-07-01..2022-12-30: 129 (events 10); K1 ex-2022-H2 is in the K1 table. |underlying_close − X_Q| on the E2 entry call row, bp: OptionsDX p50 0.62 / p95 2.88; historicaldata.net p50 0.36 / p95 1.74.
2. Londono–Samadi replication (forward vol of (E1, E2] at t₇, E1 7–13 days out; event − placebo, FE, NW 5):
   - whole 2010-2023: n 161 / 1961, event +19.13 vs placebo +15.03 vol pts, gap +4.24 (t +5.40)
   - ex-2022: n 141 / 1756, event +17.06 vs placebo +14.11 vol pts, gap +2.87 (t +4.24)
   - 2016-2023: n 145 / 1598, event +19.69 vs placebo +15.45 vol pts, gap +4.36 (t +4.99)
   - 2010-2015 (no verdict): n 16 / 363, event +14.00 vs placebo +13.18 vol pts, gap +0.81 (t +0.85)
   - FOMC only, whole: n 75 / 1961, gap +4.55 (t +4.19)
   - CPI only, whole: n 93 / 1961, gap +3.66 (t +3.83)
3. Vendor-missing / unquoted windows are the K0 'not marked' counts; non-session SPXW expiries dropped 1.

## Verdict lines (R2 (e), applied mechanically)
K0 ok; K1 KILL; K2 KILL; K3 KILL; K4 KILL; K5 KILL; K6 KILL

Wall 83 s; peak RSS 1.64 GB.
