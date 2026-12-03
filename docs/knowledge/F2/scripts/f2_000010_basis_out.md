# F2-000010 falsification output (debate 10 R3; run 2026-11-15; Store.as_of only; UNVALIDATED stand-ins)

KILL rule (copied before the first run from debate_parts/d10_r2_critic.md, commit f4c933d): K0 (gate) = share of 2014-2023 weeks with a valid forward (>= 4 two-sided pairs within +-2 % of F0, DF in [0.85, 1.02]) AND the ES bar at 15:59 (16:14 in 2022-H2) present < 0.80 => NOT TESTABLE. KILL = K1 true, OR (K1 false AND any of K2-K5 true for G0 with no REVISE). K1 = ANY of: K1-a b(b^w -> R_{w+1}, 2014-2023) >= 0 OR HAC t > -2.0; K1-b in R = a + b x_w + c x_{w-1} on 2014-2023 NEITHER t(b - c) <= -2.0 NOR t(b | c) <= -2.0; K1-c b(2014-2023) > -1.0 (convergence floor); K1-d b(2018-2023) >= 0; K1-e K1-a..d also ex-2022-H2, K1 true if true in EITHER version. K2 (G0, costs-1.3.0) = net-1x mean <= 0 on 2011-2023 OR gross per round trip < 10 bp of median lot notional on 2014-2023 OR SR_net1 < 0.773 OR SR_net2 < 0.3 OR DSR(N = 3) < 0.95. K3 = DD10 > 15 % on 2011-01..2025-06 (bridge from 2024-01 if accepted, else incomplete and SUBMIT barred) OR ES97.5(active) > 3.0 sd(active). K4 = top-5 days > 25 % of net-1x total OR positive years < 2/3. K5 = alpha t < 2.0 on 2014-2023. Bridge accepted iff corr(bridge-z52, basis-z52) >= 0.50 AND G0 sign agreement (weeks where either is non-zero) >= 0.70 AND G1 sign agreement >= 0.70 on 2011-2023. Order: K0 -> K1; books (K2-K5) only if K1 passes.

Store /home/fredw/quant/quant-vol-rsi/data/canonical; newest snapshot 20163b17e003... (asserted 20163b17e003); as-of 2025-06-30 23:59:59+00:00.

ES.F contracts in bars_1m 65; quarterly expiries with an SPX-root chain and an ES contract used for forwards: 57 (2010-06-18 .. 2024-06-21)

options_eod rows read (SPX root, 57 quarterly expiries): 6,034,574
forward cells (expiry x session, 15..200 days) 7,111; valid 6,134; ES contract-days 13,096; elapsed 19 s, peak RSS 1.15 GB

## 0. K0 coverage and data-honesty lines

| era | weeks | K0 share (last session strict) | weeks with a state (fallbacks allowed) | state not on last session | ES fallback minute on state session | median pairs within 2 % | median DF | median forward resid sd (pts) |
|---|---|---|---|---|---|---|---|---|
| 2014-2023 | 522 | 0.96 | 1.00 | 20 | 0 | 22.00 | 1.00 | 0.25 |
| 2010-2023 | 708 | 0.96 | 1.00 | 28 | 0 | 18.50 | 1.00 | 0.21 |
| 2018-2023 | 313 | 0.96 | 1.00 | 13 | 0 | 27.00 | 1.00 | 0.34 |

**K0 (2014-2023) = 0.962** (gate 0.80) -> PASS
sessions 2010-06-07..2023-12-29 without a valid front state: 68 (no forward cell: 42, of which pairs<4: 42; ES price missing: 28)
vendor `close` (last) never read: fields requested = bid, ask, strike, cp_flag, underlying_close.

State distribution by period (b^w in bp/week; level in bp of spot; points):

| period | weeks | mean b^w | sd b^w | mean level bp | sd level bp | mean pts | share b>0 | mean tau d |
|---|---|---|---|---|---|---|---|---|
| 2010-13 | 186 | 0.02 | 0.72 | 0.04 | 4.95 | 0.01 | 0.56 | 62.87 |
| 2014-17 | 209 | 0.00 | 0.56 | -0.25 | 3.63 | -0.05 | 0.48 | 62.73 |
| 2018-21 | 209 | 0.01 | 1.70 | -0.41 | 7.98 | -0.15 | 0.46 | 62.46 |
| 2022-H1 | 25 | 0.20 | 0.83 | 1.09 | 6.60 | 0.43 | 0.52 | 62.56 |
| 2022-H2 (hdn 16:15 seam) | 27 | 0.19 | 0.74 | 1.18 | 5.45 | 0.44 | 0.59 | 63.59 |
| 2023-H1 | 26 | 0.08 | 0.61 | 1.16 | 4.14 | 0.47 | 0.65 | 63.04 |
| 2023-H2 | 26 | 0.19 | 0.79 | 1.10 | 4.49 | 0.49 | 0.65 | 63.08 |

persistence: corr(b^w_w, b^w_w-1) = 0.030; corr(level_w, level_w-1) = 0.029; corr(z_w, z_w-1) = 0.001; share of weeks |z| >= 1 = 0.186

## 1. K1 — next-week ES.F return on the basis (bp of return per unit of regressor; NW(5) t)

| sample | era | n | b (bp per bp/wk) | t | joint b | t(b|c) | joint c (lag1) | t(c) | t(b-c) |
|---|---|---|---|---|---|---|---|---|---|
| all | 2014-2023 | 522 | -27.41 | -1.95 | -26.90 | -1.96 | -14.07 | -0.70 | -0.82 |
| all | 2010-2023 | 708 | -28.12 | -2.24 | -27.69 | -2.26 | -11.08 | -0.58 | -1.09 |
| all | 2018-2023 | 313 | -28.37 | -1.92 | -27.80 | -1.92 | -16.35 | -0.79 | -0.70 |
| ex-2022-H2 | 2014-2023 | 495 | -25.33 | -1.67 | -24.67 | -1.67 | -16.03 | -0.82 | -0.58 |
| ex-2022-H2 | 2010-2023 | 681 | -26.29 | -1.97 | -25.75 | -1.97 | -12.72 | -0.68 | -0.89 |
| ex-2022-H2 | 2018-2023 | 286 | -26.11 | -1.63 | -25.36 | -1.61 | -18.55 | -0.92 | -0.44 |

Diagnostics (not decisive; added after the first run, before the verdict was written; they cannot change the R2 boolean):

| era | regression | n | b | t |
|---|---|---|---|---|
| 2014-2023 | level bp -> R | 522 | -5.02 | -1.16 |
| 2014-2023 | 4-week mean b^w (slow component) -> R | 522 | -35.25 | -0.91 |
| 2014-2023 | z52 -> R | 522 | -18.89 | -1.68 |
| 2014-2023 | b^w -> F_opt return (spot-leg analogue) | 481 | -4.47 | -0.16 |
| 2014-2023 | b^w -> R look-ahead Fri16:00->Fri16:00 (bounce-biased) | 521 | -5.67 | -0.64 |
| 2014-2023 | b^w -> same-week R (contemporaneous) | 521 | -29.24 | -1.69 |
| 2010-2023 | level bp -> R | 708 | -5.14 | -1.46 |
| 2010-2023 | 4-week mean b^w (slow component) -> R | 705 | -34.96 | -0.99 |
| 2010-2023 | z52 -> R | 656 | -17.92 | -1.69 |
| 2010-2023 | b^w -> F_opt return (spot-leg analogue) | 653 | -10.25 | -0.47 |
| 2010-2023 | b^w -> R look-ahead Fri16:00->Fri16:00 (bounce-biased) | 707 | -7.53 | -0.92 |
| 2010-2023 | b^w -> same-week R (contemporaneous) | 706 | -18.92 | -0.94 |
| 2018-2023 | level bp -> R | 313 | -5.69 | -1.17 |
| 2018-2023 | 4-week mean b^w (slow component) -> R | 313 | -38.37 | -0.92 |
| 2018-2023 | z52 -> R | 313 | -21.19 | -1.61 |
| 2018-2023 | b^w -> F_opt return (spot-leg analogue) | 288 | -5.28 | -0.15 |
| 2018-2023 | b^w -> R look-ahead Fri16:00->Fri16:00 (bounce-biased) | 312 | -6.12 | -0.64 |
| 2018-2023 | b^w -> same-week R (contemporaneous) | 312 | -38.23 | -2.67 |

K1 lines (all weeks): {'K1-a': True, 'K1-b': True, 'K1-c': False, 'K1-d': False}; (ex-2022-H2): {'K1-a': True, 'K1-b': True, 'K1-c': False, 'K1-d': False}  =>  **K1 TRUE (KILL)**


Asynchrony check (2010-2023 state sessions, n 708): corr(b points, ES move over the last 5 minutes 15:55->16:00 close) = 0.586; b_pts = 0.03 + 0.256 x move (t 8.2); sd of b 1.66 pts, sd of the 5-minute move 3.79 pts. A slope near 1 means the option snapshot is earlier than the 16:00 ES print.

Signed next-week ES return of the grid rules (gross, bp per week, NW t; diagnostic, not a book):

| era | rule | active weeks | mean bp | t |
|---|---|---|---|---|
| 2014-2023 | G0 | 118 | 23.01 | 1.07 |
| 2014-2023 | G1 | 522 | 3.62 | 0.33 |
| 2014-2023 | G2 | 522 | 2.79 | 0.25 |
| 2014-2023 | long every week | 522 | 19.45 | 2.07 |
| 2010-2023 | G0 | 146 | 20.13 | 1.02 |
| 2010-2023 | G1 | 656 | 1.80 | 0.18 |
| 2010-2023 | G2 | 708 | 4.06 | 0.42 |
| 2010-2023 | long every week | 708 | 22.60 | 2.93 |
| 2018-2023 | G0 | 66 | 28.49 | 0.77 |
| 2018-2023 | G1 | 313 | 7.93 | 0.46 |
| 2018-2023 | G2 | 313 | 6.89 | 0.40 |
| 2018-2023 | long every week | 313 | 18.33 | 1.28 |

## 2. Bridge (ES calendar spread, annualised bp/yr) vs the option-implied basis, 2011-2023

corr(bridge-z52, basis-z52) = -0.158 (n 623); G0 sign agreement (weeks where either is non-zero) = 0.095 (n 377); G1 sign agreement = 0.469 (n 655); corr(levels c_bridge, b^w) = 0.026
decomposition (annualised bp/yr, n 510): c_bridge = c_opt_fwd (option-implied r - q between T1 and T2) + c_opt_basis (b_T2 - b_T1 annualised): sd c_bridge 175.2, sd c_opt_fwd 174.9, sd c_opt_basis 18.7; corr(c_bridge, c_opt_fwd) 0.994, corr(c_bridge, c_opt_basis) 0.063
| year | mean c_bridge | mean c_opt_fwd | mean b^w | mean z | mean bridge-z | corr z,bz |
|---|---|---|---|---|---|---|
| 2011 | -179.28 | -180.11 | -0.06 | -0.00 | nan | nan |
| 2012 | -195.40 | -190.58 | 0.05 | -0.11 | -0.24 | -0.19 |
| 2013 | -155.56 | -153.15 | 0.05 | 0.06 | 0.90 | 0.08 |
| 2014 | -155.17 | -158.36 | 0.05 | 0.09 | 0.01 | -0.45 |
| 2015 | -141.70 | -148.49 | -0.21 | -0.21 | 0.28 | -0.26 |
| 2016 | -137.33 | -149.39 | 0.09 | 0.25 | 0.31 | -0.43 |
| 2017 | -33.85 | -30.71 | 0.08 | 0.01 | 1.63 | -0.42 |
| 2018 | 75.94 | 72.83 | -0.16 | -0.20 | 1.29 | -0.09 |
| 2019 | 40.58 | 40.39 | 0.12 | 0.19 | -0.90 | -0.02 |
| 2020 | -98.92 | -100.03 | 0.19 | 0.19 | -1.32 | -0.29 |
| 2021 | -81.97 | -84.99 | -0.10 | 0.12 | 0.96 | -0.08 |
| 2022 | 143.25 | 143.18 | 0.20 | 0.22 | 1.93 | -0.02 |
| 2023 | 399.78 | 400.39 | 0.13 | -0.08 | 1.13 | -0.10 |

**Bridge REJECTED** (needs corr >= 0.50 and both agreements >= 0.70).

## 3. Episode lengths and the 2023-2025 position path (state-level; bound (ii) of F2-000009)

G0 (option basis, weekly, 2011-06-10..2023-12): 122 episodes (61 long, 61 short), mean 1.2 weeks, median 1, max 4 (2017-10-13..2017-11-03, sign -1); episodes >= 13 weeks: 0; share of weeks in market 0.223; share short 0.114
G1 (option basis, weekly, 2011-06-10..2023-12): 316 episodes (158 long, 158 short), mean 2.1 weeks, median 1, max 12 (2015-05-01..2015-07-17, sign +1); episodes >= 13 weeks: 0; share of weeks in market 1.000; share short 0.497
G2 (option basis, weekly, 2010-06-11..2023-12): 348 episodes (174 long, 174 short), mean 2.0 weeks, median 1, max 9 (2020-08-21..2020-10-16, sign +1); episodes >= 13 weeks: 0; share of weeks in market 1.000; share short 0.514
BG0 (bridge, weekly, all years): 92 episodes, mean 3.9 weeks, max 48
BG1 (bridge, weekly, all years): 66 episodes, mean 11.1 weeks, max 211

Quarterly path 2023-01..2025-06 (weeks long / short / flat; 2023 = option basis, 2024+ = bridge (REJECTED: shown for information only, not a valid 2024 path); G2 has no bridge):

| quarter | G0 | G1 | G2 | mean b^w | BG0 | BG1 | mean c_bridge | ES wk ret sum % |
|---|---|---|---|---|---|---|---|---|
| 2023Q1 | 0/0/13 | 5/8/0 | 5/8/0 | 0.10 | 0/10/3 | 0/13/0 | 351.99 | 3.22 |
| 2023Q2 | 2/1/10 | 4/9/0 | 4/9/0 | 0.05 | 0/7/6 | 0/13/0 | 384.77 | 6.61 |
| 2023Q3 | 1/2/10 | 4/9/0 | 4/9/0 | 0.46 | 0/12/1 | 0/13/0 | 434.14 | -3.56 |
| 2023Q4 | 2/0/11 | 5/8/0 | 5/8/0 | -0.08 | 0/6/7 | 0/13/0 | 428.22 | 8.03 |
| 2024Q1 |  |  |  |  | 0/0/13 | 0/13/0 | 422.10 | nan |
| 2024Q2 |  |  |  |  | 0/8/5 | 0/13/0 | 459.81 | nan |
| 2024Q3 |  |  |  |  | 5/0/8 | 0/13/0 | 410.56 | nan |
| 2024Q4 |  |  |  |  | 6/0/7 | 0/13/0 | 401.53 | nan |
| 2025Q1 |  |  |  |  | 9/0/4 | 0/13/0 | 372.88 | nan |
| 2025Q2 |  |  |  |  | 9/0/5 | 0/14/0 | 338.63 | nan |

## 4. KILL evaluation

K0 0.962; K1 True (all {'K1-a': True, 'K1-b': True, 'K1-c': False, 'K1-d': False}; ex-seam {'K1-a': True, 'K1-b': True, 'K1-c': False, 'K1-d': False}); bridge rejected.  **Verdict by rule: KILL (K1; books K2-K5 not computed per the R2 order).**

Wall time 20 s; peak RSS 1.15 GB.
