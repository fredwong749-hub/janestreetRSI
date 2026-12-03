# F2-000006 falsification output (Lead, debate 6 R3; run 2026-11-11; Store.as_of only; UNVALIDATED stand-ins)

KILL rule (copied before the run, Critic R2 commit 693e4db): KILL(G0) = ANY of: (1) mean(G0, 2014-25) < 10 bp per event; (2) mean(r_night, 2014-25) <= 0 OR mean(r_morn, 2014-25) >= 0; (3) t_delta_night(2014-25) < 2.0 OR t_delta_night(2010-25) < 2.0 [event night minus control-(i) night, HAC(5) dummy regression]; (4) t(G0_event - G0_control(ii), 2010-25) < 2.0; (5) SR_net1 < 0.773; (6) SR_net2 < 0.3 OR SR_net3 <= 0; (7) DD10 > 0.15; (8) ES97.5(Fridays) > 3.0 * sd(Fridays); (9) top5 > 0.25 OR pos_years < 10 of 16; (10) mean(G0, 2019-25) < 0.5 * max(mean(G0, 2010-18), 0); (11) DSR_judge(G0) < 0.95 at N = 3. REVISE = KILL(G0) AND some V in {G1 (quarterly only), G2 (close exit)} clears every clause of KILL(V) on its own series AND DSR_judge(V) >= 0.95. PASS = KILL(G0) false.

## 0. Coverage

NYSE days 3790 (2010-06-07..2025-06-30); Thursday->Friday pairs 766; events 181 (quarterly 61, moved to Thursday 4: ['2014-04-17', '2019-04-18', '2022-04-14', '2025-04-17']); control (i) pairs 585; control (ii) second/fourth Fridays 354; contracts used 62
events with a missing fill price (o16_eve / o0930 / o1200 / o1559): 0 / 0 / 0 / 0; fill-label slips (16:00 fill not at 16:00: 0; 09:30 fill not at 09:30: 0; 12:00 fill not at 12:00: 0); events on an early close (n_rth < 390): 0
control pairs with a missing price: 7; quarterly events whose expiring contract last bar is not 09:29: 2 of 61

## 1. Legs by era: events vs controls (bp per period; HAC(5) t; sd; hit rate)

| era | group | leg | n | mean_bp | t | sd_bp | hit |
|---|---|---|---|---|---|---|---|
| 2010-13 | event | r_night | 43.00 | 15.73 | 2.27 | 53.33 | 0.70 |
| 2010-13 | event | r_morn | 43.00 | -16.46 | -2.09 | 51.20 | 0.33 |
| 2010-13 | event | r_day | 43.00 | -15.68 | -1.94 | 59.78 | 0.42 |
| 2010-13 | event | G0 | 43.00 | 32.19 | 3.28 | 81.99 | 0.70 |
| 2010-13 | event | G2 | 43.00 | 31.41 | 2.97 | 79.08 | 0.58 |
| 2010-13 | event quarterly | r_night | 15.00 | 29.66 | 1.88 | 60.46 | 0.80 |
| 2010-13 | event quarterly | r_morn | 15.00 | -20.88 | -3.73 | 41.43 | 0.27 |
| 2010-13 | event quarterly | r_day | 15.00 | -17.67 | -2.52 | 46.93 | 0.33 |
| 2010-13 | event quarterly | G0 | 15.00 | 50.54 | 2.84 | 87.68 | 0.73 |
| 2010-13 | event quarterly | G2 | 15.00 | 47.32 | 2.21 | 95.99 | 0.67 |
| 2010-13 | event off-quarterly | r_night | 28.00 | 8.28 | 1.80 | 48.62 | 0.64 |
| 2010-13 | event off-quarterly | r_morn | 28.00 | -14.08 | -1.13 | 56.31 | 0.36 |
| 2010-13 | event off-quarterly | r_day | 28.00 | -14.61 | -1.08 | 66.43 | 0.46 |
| 2010-13 | event off-quarterly | G0 | 28.00 | 22.36 | 1.84 | 78.63 | 0.68 |
| 2010-13 | event off-quarterly | G2 | 28.00 | 22.89 | 1.77 | 68.81 | 0.54 |
| 2010-13 | control (i) all other pairs | r_night | 138.00 | 0.05 | 0.01 | 62.28 | 0.54 |
| 2010-13 | control (i) all other pairs | r_morn | 139.00 | 3.92 | 1.12 | 59.02 | 0.57 |
| 2010-13 | control (i) all other pairs | r_day | 139.00 | 12.29 | 2.12 | 65.63 | 0.65 |
| 2010-13 | control (i) all other pairs | G0 | 138.00 | -3.96 | -0.70 | 91.72 | 0.54 |
| 2010-13 | control (i) all other pairs | G2 | 138.00 | -12.12 | -1.74 | 90.71 | 0.47 |
| 2010-13 | control (ii) 2nd/4th Fri | r_night | 84.00 | -3.76 | -0.88 | 48.03 | 0.49 |
| 2010-13 | control (ii) 2nd/4th Fri | r_morn | 84.00 | 11.77 | 2.44 | 51.45 | 0.60 |
| 2010-13 | control (ii) 2nd/4th Fri | r_day | 84.00 | 23.23 | 2.93 | 65.62 | 0.71 |
| 2010-13 | control (ii) 2nd/4th Fri | G0 | 84.00 | -15.53 | -2.84 | 69.56 | 0.50 |
| 2010-13 | control (ii) 2nd/4th Fri | G2 | 84.00 | -27.00 | -3.45 | 78.56 | 0.40 |
| 2014-18 | event | r_night | 60.00 | -2.52 | -0.28 | 55.20 | 0.53 |
| 2014-18 | event | r_morn | 60.00 | 1.69 | 0.58 | 34.60 | 0.55 |
| 2014-18 | event | r_day | 60.00 | -6.11 | -0.86 | 58.97 | 0.47 |
| 2014-18 | event | G0 | 60.00 | -4.21 | -0.45 | 68.20 | 0.55 |
| 2014-18 | event | G2 | 60.00 | 3.59 | 0.42 | 81.75 | 0.60 |
| 2014-18 | event quarterly | r_night | 20.00 | 3.60 | 0.33 | 48.02 | 0.65 |
| 2014-18 | event quarterly | r_morn | 20.00 | -5.32 | -1.11 | 32.24 | 0.35 |
| 2014-18 | event quarterly | r_day | 20.00 | -26.40 | -2.29 | 62.46 | 0.35 |
| 2014-18 | event quarterly | G0 | 20.00 | 8.92 | 0.74 | 63.79 | 0.80 |
| 2014-18 | event quarterly | G2 | 20.00 | 29.99 | 1.91 | 78.16 | 0.80 |
| 2014-18 | event off-quarterly | r_night | 40.00 | -5.58 | -0.59 | 58.80 | 0.47 |
| 2014-18 | event off-quarterly | r_morn | 40.00 | 5.20 | 1.39 | 35.59 | 0.65 |
| 2014-18 | event off-quarterly | r_day | 40.00 | 4.03 | 0.67 | 55.17 | 0.53 |
| 2014-18 | event off-quarterly | G0 | 40.00 | -10.78 | -1.09 | 70.15 | 0.42 |
| 2014-18 | event off-quarterly | G2 | 40.00 | -9.61 | -1.24 | 81.23 | 0.50 |
| 2014-18 | control (i) all other pairs | r_night | 189.00 | 1.33 | 0.35 | 54.14 | 0.53 |
| 2014-18 | control (i) all other pairs | r_morn | 192.00 | -1.19 | -0.38 | 42.25 | 0.55 |
| 2014-18 | control (i) all other pairs | r_day | 192.00 | -2.00 | -0.46 | 65.63 | 0.53 |
| 2014-18 | control (i) all other pairs | G0 | 189.00 | 2.24 | 0.44 | 72.98 | 0.46 |
| 2014-18 | control (i) all other pairs | G2 | 189.00 | 3.51 | 0.65 | 81.83 | 0.48 |
| 2014-18 | control (ii) 2nd/4th Fri | r_night | 114.00 | 3.17 | 0.52 | 59.84 | 0.54 |
| 2014-18 | control (ii) 2nd/4th Fri | r_morn | 116.00 | -3.05 | -0.92 | 36.23 | 0.53 |
| 2014-18 | control (ii) 2nd/4th Fri | r_day | 116.00 | -6.43 | -1.38 | 56.23 | 0.53 |
| 2014-18 | control (ii) 2nd/4th Fri | G0 | 114.00 | 6.39 | 0.82 | 74.78 | 0.44 |
| 2014-18 | control (ii) 2nd/4th Fri | G2 | 114.00 | 10.33 | 1.47 | 73.53 | 0.50 |
| 2019-25 | event | r_night | 78.00 | 4.70 | 0.82 | 56.05 | 0.51 |
| 2019-25 | event | r_morn | 78.00 | -11.63 | -1.93 | 56.19 | 0.37 |
| 2019-25 | event | r_day | 78.00 | -16.44 | -1.89 | 95.43 | 0.45 |
| 2019-25 | event | G0 | 78.00 | 16.32 | 1.71 | 87.08 | 0.60 |
| 2019-25 | event | G2 | 78.00 | 21.14 | 1.70 | 119.57 | 0.58 |
| 2019-25 | event quarterly | r_night | 26.00 | -13.89 | -0.85 | 55.50 | 0.35 |
| 2019-25 | event quarterly | r_morn | 26.00 | -17.04 | -1.21 | 66.98 | 0.38 |
| 2019-25 | event quarterly | r_day | 26.00 | -35.28 | -1.22 | 125.90 | 0.38 |
| 2019-25 | event quarterly | G0 | 26.00 | 3.15 | 0.12 | 101.08 | 0.50 |
| 2019-25 | event quarterly | G2 | 26.00 | 21.39 | 0.49 | 165.03 | 0.42 |
| 2019-25 | event off-quarterly | r_night | 52.00 | 13.99 | 2.69 | 54.48 | 0.60 |
| 2019-25 | event off-quarterly | r_morn | 52.00 | -8.92 | -1.44 | 50.45 | 0.37 |
| 2019-25 | event off-quarterly | r_day | 52.00 | -7.01 | -0.69 | 75.55 | 0.48 |
| 2019-25 | event off-quarterly | G0 | 52.00 | 22.91 | 2.65 | 79.43 | 0.65 |
| 2019-25 | event off-quarterly | G2 | 52.00 | 21.01 | 1.97 | 90.74 | 0.65 |
| 2019-25 | control (i) all other pairs | r_night | 251.00 | 2.37 | 0.63 | 79.94 | 0.56 |
| 2019-25 | control (i) all other pairs | r_morn | 253.00 | -1.64 | -0.37 | 69.16 | 0.57 |
| 2019-25 | control (i) all other pairs | r_day | 253.00 | 9.70 | 1.70 | 92.13 | 0.62 |
| 2019-25 | control (i) all other pairs | G0 | 251.00 | 4.11 | 0.74 | 110.69 | 0.52 |
| 2019-25 | control (i) all other pairs | G2 | 251.00 | -7.11 | -1.01 | 112.86 | 0.46 |
| 2019-25 | control (ii) 2nd/4th Fri | r_night | 153.00 | 4.81 | 1.06 | 79.41 | 0.56 |
| 2019-25 | control (ii) 2nd/4th Fri | r_morn | 153.00 | -0.32 | -0.06 | 69.71 | 0.56 |
| 2019-25 | control (ii) 2nd/4th Fri | r_day | 153.00 | 11.57 | 1.84 | 93.49 | 0.62 |
| 2019-25 | control (ii) 2nd/4th Fri | G0 | 153.00 | 5.14 | 0.65 | 117.51 | 0.54 |
| 2019-25 | control (ii) 2nd/4th Fri | G2 | 153.00 | -6.76 | -0.86 | 115.89 | 0.44 |
| 2014-25 | event | r_night | 138.00 | 1.56 | 0.31 | 55.59 | 0.52 |
| 2014-25 | event | r_morn | 138.00 | -5.84 | -1.50 | 48.31 | 0.45 |
| 2014-25 | event | r_day | 138.00 | -11.95 | -2.06 | 81.50 | 0.46 |
| 2014-25 | event | G0 | 138.00 | 7.40 | 1.05 | 79.81 | 0.58 |
| 2014-25 | event | G2 | 138.00 | 13.51 | 1.65 | 104.83 | 0.59 |
| 2014-25 | event quarterly | r_night | 46.00 | -6.29 | -0.58 | 52.55 | 0.48 |
| 2014-25 | event quarterly | r_morn | 46.00 | -11.95 | -1.40 | 54.46 | 0.37 |
| 2014-25 | event quarterly | r_day | 46.00 | -31.42 | -1.81 | 102.34 | 0.37 |
| 2014-25 | event quarterly | G0 | 46.00 | 5.66 | 0.36 | 86.04 | 0.63 |
| 2014-25 | event quarterly | G2 | 46.00 | 25.13 | 0.97 | 133.15 | 0.59 |
| 2014-25 | event off-quarterly | r_night | 92.00 | 5.48 | 1.01 | 56.92 | 0.54 |
| 2014-25 | event off-quarterly | r_morn | 92.00 | -2.78 | -0.63 | 44.93 | 0.49 |
| 2014-25 | event off-quarterly | r_day | 92.00 | -2.21 | -0.34 | 67.33 | 0.50 |
| 2014-25 | event off-quarterly | G0 | 92.00 | 8.26 | 1.08 | 76.98 | 0.55 |
| 2014-25 | event off-quarterly | G2 | 92.00 | 7.69 | 0.99 | 87.61 | 0.59 |
| 2014-25 | control (i) all other pairs | r_night | 440.00 | 1.92 | 0.72 | 69.96 | 0.55 |
| 2014-25 | control (i) all other pairs | r_morn | 445.00 | -1.45 | -0.52 | 59.01 | 0.56 |
| 2014-25 | control (i) all other pairs | r_day | 445.00 | 4.65 | 1.25 | 81.88 | 0.58 |
| 2014-25 | control (i) all other pairs | G0 | 440.00 | 3.30 | 0.86 | 96.23 | 0.49 |
| 2014-25 | control (i) all other pairs | G2 | 440.00 | -2.55 | -0.55 | 100.74 | 0.47 |
| 2014-25 | control (ii) 2nd/4th Fri | r_night | 267.00 | 4.11 | 1.12 | 71.59 | 0.55 |
| 2014-25 | control (ii) 2nd/4th Fri | r_morn | 269.00 | -1.50 | -0.45 | 57.63 | 0.55 |
| 2014-25 | control (ii) 2nd/4th Fri | r_day | 269.00 | 3.80 | 0.90 | 79.96 | 0.58 |
| 2014-25 | control (ii) 2nd/4th Fri | G0 | 267.00 | 5.67 | 1.01 | 101.32 | 0.49 |
| 2014-25 | control (ii) 2nd/4th Fri | G2 | 267.00 | 0.54 | 0.10 | 100.22 | 0.46 |
| 2010-25 | event | r_night | 181.00 | 4.93 | 1.13 | 55.25 | 0.56 |
| 2010-25 | event | r_morn | 181.00 | -8.36 | -2.32 | 49.07 | 0.42 |
| 2010-25 | event | r_day | 181.00 | -12.83 | -2.67 | 76.76 | 0.45 |
| 2010-25 | event | G0 | 181.00 | 13.29 | 2.15 | 80.80 | 0.61 |
| 2010-25 | event | G2 | 181.00 | 17.76 | 2.59 | 99.41 | 0.59 |
| 2010-25 | event quarterly | r_night | 61.00 | 2.55 | 0.25 | 56.28 | 0.56 |
| 2010-25 | event quarterly | r_morn | 61.00 | -14.14 | -2.11 | 51.38 | 0.34 |
| 2010-25 | event quarterly | r_day | 61.00 | -28.04 | -2.10 | 91.68 | 0.36 |
| 2010-25 | event quarterly | G0 | 61.00 | 16.69 | 1.21 | 87.89 | 0.66 |
| 2010-25 | event quarterly | G2 | 61.00 | 30.59 | 1.49 | 124.66 | 0.61 |
| 2010-25 | event off-quarterly | r_night | 120.00 | 6.13 | 1.42 | 54.92 | 0.57 |
| 2010-25 | event off-quarterly | r_morn | 120.00 | -5.42 | -1.20 | 47.81 | 0.46 |
| 2010-25 | event off-quarterly | r_day | 120.00 | -5.10 | -0.85 | 67.05 | 0.49 |
| 2010-25 | event off-quarterly | G0 | 120.00 | 11.55 | 1.75 | 77.27 | 0.58 |
| 2010-25 | event off-quarterly | G2 | 120.00 | 11.24 | 1.65 | 83.58 | 0.57 |
| 2010-25 | control (i) all other pairs | r_night | 578.00 | 1.47 | 0.61 | 68.16 | 0.55 |
| 2010-25 | control (i) all other pairs | r_morn | 584.00 | -0.17 | -0.07 | 59.01 | 0.56 |
| 2010-25 | control (i) all other pairs | r_day | 584.00 | 6.47 | 2.04 | 78.33 | 0.60 |
| 2010-25 | control (i) all other pairs | G0 | 578.00 | 1.57 | 0.48 | 95.14 | 0.51 |
| 2010-25 | control (i) all other pairs | G2 | 578.00 | -4.83 | -1.22 | 98.45 | 0.47 |
| 2010-25 | control (ii) 2nd/4th Fri | r_night | 351.00 | 2.23 | 0.74 | 66.74 | 0.53 |
| 2010-25 | control (ii) 2nd/4th Fri | r_morn | 353.00 | 1.66 | 0.57 | 56.44 | 0.56 |
| 2010-25 | control (ii) 2nd/4th Fri | r_day | 353.00 | 8.43 | 2.17 | 77.15 | 0.61 |
| 2010-25 | control (ii) 2nd/4th Fri | G0 | 351.00 | 0.60 | 0.13 | 95.04 | 0.50 |
| 2010-25 | control (ii) 2nd/4th Fri | G2 | 351.00 | -6.05 | -1.25 | 96.10 | 0.45 |

## 2. Beta bound and no-mechanism control (HAC(5) dummy regressions on the union of events and controls)

| era | leg | delta_vs_ctrl_i_bp | t_i | n_ev | n_ctrl_i | delta_vs_ctrl_ii_bp | t_ii | n_ctrl_ii | delta_quarterly_bp | t_q | delta_offq_bp | t_offq |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2010-13 | r_night | 15.69 | 1.71 | 43.00 | 138.00 | 19.50 | 2.29 | 84.00 | 29.61 | 1.86 | 8.23 | 0.83 |
| 2010-13 | r_morn | -20.37 | -2.31 | 43.00 | 139.00 | -28.22 | -3.15 | 84.00 | -24.80 | -2.21 | -18.00 | -1.61 |
| 2010-13 | G0 | 36.15 | 2.66 | 43.00 | 138.00 | 47.72 | 3.90 | 84.00 | 54.50 | 2.39 | 26.32 | 1.76 |
| 2010-13 | G2 | 43.53 | 3.31 | 43.00 | 138.00 | 58.41 | 4.39 | 84.00 | 59.44 | 2.43 | 35.01 | 2.51 |
| 2014-18 | r_night | -3.85 | -0.44 | 60.00 | 189.00 | -5.69 | -0.50 | 114.00 | 2.26 | 0.21 | -6.91 | -0.66 |
| 2014-18 | r_morn | 2.88 | 0.52 | 60.00 | 192.00 | 4.74 | 0.87 | 116.00 | -4.13 | -0.55 | 6.39 | 0.95 |
| 2014-18 | G0 | -6.45 | -0.60 | 60.00 | 189.00 | -10.60 | -0.76 | 114.00 | 6.68 | 0.47 | -13.02 | -1.01 |
| 2014-18 | G2 | 0.08 | 0.01 | 60.00 | 189.00 | -6.74 | -0.49 | 114.00 | 26.48 | 1.62 | -13.13 | -0.88 |
| 2019-25 | r_night | 2.33 | 0.31 | 78.00 | 251.00 | -0.11 | -0.02 | 153.00 | -16.26 | -1.50 | 11.63 | 1.39 |
| 2019-25 | r_morn | -9.98 | -1.25 | 78.00 | 253.00 | -11.30 | -1.29 | 153.00 | -15.40 | -1.12 | -7.28 | -0.87 |
| 2019-25 | G0 | 12.22 | 1.06 | 78.00 | 251.00 | 11.19 | 0.93 | 153.00 | -0.96 | -0.05 | 18.80 | 1.55 |
| 2019-25 | G2 | 28.25 | 1.75 | 78.00 | 251.00 | 27.89 | 1.75 | 153.00 | 28.51 | 0.84 | 28.12 | 1.97 |
| 2014-25 | r_night | -0.36 | -0.06 | 138.00 | 440.00 | -2.55 | -0.40 | 267.00 | -8.21 | -1.05 | 3.56 | 0.54 |
| 2014-25 | r_morn | -4.39 | -0.85 | 138.00 | 445.00 | -4.33 | -0.77 | 269.00 | -10.50 | -1.24 | -1.33 | -0.24 |
| 2014-25 | G0 | 4.09 | 0.50 | 138.00 | 440.00 | 1.72 | 0.19 | 267.00 | 2.35 | 0.18 | 4.96 | 0.55 |
| 2014-25 | G2 | 16.06 | 1.52 | 138.00 | 440.00 | 12.97 | 1.17 | 267.00 | 27.68 | 1.36 | 10.24 | 0.97 |
| 2010-25 | r_night | 3.45 | 0.71 | 181.00 | 578.00 | 2.70 | 0.50 | 351.00 | 1.08 | 0.15 | 4.66 | 0.83 |
| 2010-25 | r_morn | -8.19 | -1.82 | 181.00 | 584.00 | -10.01 | -2.04 | 353.00 | -13.97 | -1.99 | -5.25 | -1.03 |
| 2010-25 | G0 | 11.72 | 1.65 | 181.00 | 578.00 | 12.69 | 1.61 | 351.00 | 15.13 | 1.31 | 9.98 | 1.28 |
| 2010-25 | G2 | 22.59 | 2.59 | 181.00 | 578.00 | 23.81 | 2.57 | 351.00 | 35.42 | 2.13 | 16.07 | 1.83 |

## 3. Book stand-ins (1 lot, costs-1.0.0 sides, NYSE-day series 2010-06-07..2025-06-30)

| book | events | active_days/yr | gross_$/yr | cost1_$/yr | SR_gross | SR_net1 | SR_net2 | SR_net3 | net1_total_$ | top5_share | pos_years | n_years |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 | 181.000 | 24.070 | 1718.786 | 759.037 | 0.392 | 0.219 | 0.046 | -0.128 | 14434.330 | 1.288 | 11.000 | 16.000 |
| G1 | 61.000 | 8.112 | 154.591 | 255.808 | 0.051 | -0.033 | -0.117 | -0.200 | -1522.270 | inf | 10.000 | 16.000 |
| G2 | 181.000 | 24.070 | 2454.340 | 796.645 | 0.453 | 0.307 | 0.160 | 0.012 | 24931.205 | 0.954 | 11.000 | 16.000 |

### D9 (whole-series 10 % rescale on $1 M; ES97.5 on Fridays = basis (i) and on eve + Friday = basis (ii), ruling 12)

| book | k_lots | DD10 | n_fri | sd_fri | ES975_fri | ES975_over_sd_fri | skew_fri | n_eve+fri | sd_eve+fri | ES975_eve+fri | ES975_over_sd_eve+fri | skew_eve+fri | worst5_%equity |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| G0 | 22.868 | 0.329 | 181 | 0.029 | 0.088 | 3.038 | -0.957 | 362 | 0.020 | 0.069 | 3.388 | -1.146 | 2024-12-20 -17.9%, 2023-08-18 -7.1%, 2016-01-15 -6.5%, 2022-10-21 -6.2%, 2025-03-21 -6.1% |
| G1 | 32.679 | 0.596 | 61 | 0.050 | 0.172 | 3.433 | -2.125 | 122 | 0.035 | 0.124 | 3.522 | -2.954 | 2024-12-20 -25.6%, 2025-03-21 -8.7%, 2022-09-16 -7.7%, 2015-09-18 -7.6%, 2022-03-18 -6.3% |
| G2 | 18.514 | 0.247 | 181 | 0.029 | 0.086 | 2.981 | 0.066 | 362 | 0.020 | 0.068 | 3.352 | 0.327 | 2024-12-20 -10.6%, 2025-03-21 -9.8%, 2022-10-21 -8.8%, 2022-03-18 -7.5%, 2022-09-16 -6.1% |

### D10 (top-5 share of net 1x; Gaussian null = median top-5 share of 400 Gaussian draws with the book's active-day count, mean and sd; seed 0)

- G0 eve+fri (judge): n_active 362, mean $40, sd $892, observed top-5 share 1.288, Gaussian null 0.666
- G0 fri only: n_active 181, mean $97, sd $1260, observed top-5 share 1.288, Gaussian null 0.696
- G1 eve+fri (judge): n_active 122, mean $-12, sd $1079, observed top-5 share inf, Gaussian null 1.491
- G1 fri only: n_active 61, mean $-8, sd $1532, observed top-5 share inf, Gaussian null 1.687
- G2 eve+fri (judge): n_active 362, mean $69, sd $1100, observed top-5 share 0.954, Gaussian null 0.535
- G2 fri only: n_active 181, mean $155, sd $1554, observed top-5 share 0.954, Gaussian null 0.607

### DSR (judge formula over the three GRID net-1x series; prior-0.5 version at M = 3)

| book | rho_bar | N_eff | V[SR]_ann | SR0_ann | SR_ann | DSR | DSR_prior0.5 |
|---|---|---|---|---|---|---|---|
| G0 | 0.727 | 1.547 | 0.031 | 0.045 | 0.219 | 0.745 | 0.074 |
| G1 | 0.727 | 1.547 | 0.031 | 0.045 | -0.033 | 0.380 | 0.006 |
| G2 | 0.727 | 1.547 | 0.031 | 0.045 | 0.307 | 0.847 | 0.124 |

## 4. Calendar years (G0: events, gross $, net 1x $; G2 net 1x $)

| year | events | G0_gross_$ | G0_net1_$ | G2_net1_$ | G1_net1_$ |
|---|---|---|---|---|---|
| 2010 | 7 | 2375 | 1934 | 1212 | 523 |
| 2011 | 12 | 3400 | 2643 | 3718 | 2560 |
| 2012 | 12 | 1412 | 656 | 1218 | -427 |
| 2013 | 12 | 1900 | 1143 | -444 | 1373 |
| 2014 | 12 | 4550 | 3793 | 4168 | 1410 |
| 2015 | 12 | -2775 | -3532 | -2082 | -2165 |
| 2016 | 12 | -2800 | -3557 | -3994 | 360 |
| 2017 | 12 | -825 | -1582 | -932 | 98 |
| 2018 | 12 | -862 | -1619 | 1468 | 1285 |
| 2019 | 12 | 862 | 106 | 1918 | -115 |
| 2020 | 12 | 12800 | 12043 | 15843 | 8723 |
| 2021 | 12 | 1275 | 518 | 3893 | -3152 |
| 2022 | 12 | 7438 | 6681 | 743 | -3727 |
| 2023 | 12 | 2438 | 1681 | 1156 | 2348 |
| 2024 | 12 | -10825 | -11582 | -8132 | -10990 |
| 2025 | 6 | 5488 | 5109 | 5178 | 374 |

## 5. Stress windows (G0 and G2; net 1x $ per lot; DD inside the window at the 10 % rescale)

### G0

|  | active_days | gross_$ | net1x_$ | worst_day_$ | DD_in_window_10% |
|---|---|---|---|---|---|
| 2018-02 Volmageddon | 2.000 | -1550.000 | -1613.070 | -1595.740 | 0.037 |
| 2020-03 Covid | 4.000 | 2750.000 | 2623.860 | -220.740 | 0.006 |
| 2022 bear | 24.000 | 7437.500 | 6680.660 | -2695.740 | 0.123 |
| 2024-08 carry unwind | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2025-04 tariff | 2.000 | 1287.500 | 1224.430 | -17.330 | 0.000 |
| 2011-08 downgrade | 2.000 | -1637.500 | -1700.570 | -1683.240 | 0.039 |

### G2

|  | active_days | gross_$ | net1x_$ | worst_day_$ | DD_in_window_10% |
|---|---|---|---|---|---|
| 2018-02 Volmageddon | 2.000 | -1000.000 | -1066.195 | -1048.865 | 0.020 |
| 2020-03 Covid | 4.000 | 7812.500 | 7680.110 | -17.330 | 0.000 |
| 2022 bear | 24.000 | 1537.500 | 743.160 | -4761.365 | 0.154 |
| 2024-08 carry unwind | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 2025-04 tariff | 2.000 | 1425.000 | 1358.805 | -17.330 | 0.000 |
| 2011-08 downgrade | 2.000 | -600.000 | -666.195 | -648.865 | 0.012 |

### Pre-committed dated events (G0 legs in bp; net 1x $)

| F | contract | quarterly | r_night | r_morn | r_day | G0 | net1_$ |
|---|---|---|---|---|---|---|---|
| 2011-08-19 | ES.F.2011-09-16 | False | -143.5 | 145.7 | -37.9 | -289.3 | -1683.2 |
| 2018-02-16 | ES.F.2018-03-16 | False | -28.4 | 85.0 | 44.9 | -113.4 | -1595.7 |
| 2020-03-20 | ES.F.2020-06-19 | True | 93.4 | -149.8 | -538.9 | 243.2 | 2879.3 |
| 2022-01-21 | ES.F.2022-03-18 | False | -26.9 | -25.2 | -131.4 | -1.6 | -83.2 |
| 2022-03-18 | ES.F.2022-06-17 | True | -39.2 | 46.0 | 141.4 | -85.3 | -1920.7 |
| 2022-06-17 | ES.F.2022-09-16 | True | -3.4 | -17.7 | 17.0 | 14.3 | 216.8 |
| 2022-09-16 | ES.F.2022-12-16 | True | -115.5 | 3.2 | 51.5 | -118.7 | -2358.2 |
| 2022-12-16 | ES.F.2023-03-17 | True | -72.8 | -96.7 | -42.4 | 23.8 | 404.3 |
| 2024-08-16 | ES.F.2024-09-20 | False | -34.6 | 35.5 | 47.2 | -70.2 | -1995.7 |
| 2025-04-17 | ES.F.2025-06-20 | False | 32.9 | -15.5 | -20.7 | 48.4 | 1241.8 |

## 6. Decay and the quarterly / off-quarterly split (G0 bp per event, HAC t)

- 2010-18: all 10.98 (t 1.36, n 103); quarterly 26.75 (t 1.96, n 35); off-quarterly 2.87 (t 0.33, n 68)
- 2019-25: all 16.32 (t 1.71, n 78); quarterly 3.15 (t 0.12, n 26); off-quarterly 22.91 (t 2.65, n 52)
- 2010-13: all 32.19 (t 3.28, n 43); quarterly 50.54 (t 2.84, n 15); off-quarterly 22.36 (t 1.84, n 28)
- 2014-18: all -4.21 (t -0.45, n 60); quarterly 8.92 (t 0.74, n 20); off-quarterly -10.78 (t -1.09, n 40)
- 2019-25: all 16.32 (t 1.71, n 78); quarterly 3.15 (t 0.12, n 26); off-quarterly 22.91 (t 2.65, n 52)

## 7. Diagnostics: quarterly events, expiring vs next contract

- expiring-contract night (eve 16:00 -> 09:29 last print): 9.11 bp (t 0.78, n 61); next-contract night (the traded leg): 2.55 bp (t 0.25); next-contract 09:30 open vs expiring 09:29 close, median spread -29.0 bp
- eve-16:00 bar volume on quarterly eves: next contract median 23271, expiring contract median 2178; off-quarterly eves, front contract median 21631
- Friday PnL beta on the ES day return (G0 Friday net 1x $ vs ln(o1559/o16_eve) of the same event; OLS): 
  beta 0.055 (t 0.53), alpha 13.81 bp/event (t 2.36), n 181

## 8. KILL evaluation (Critic R2 (b), commit 693e4db)

### G0: KILL (9 of 11 true)

inputs: mean_2014-25_bp 7.395, night_2014-25_bp 1.560, morn_2014-25_bp -5.836, t_dnight_2014-25 -0.064, t_dnight_2010-25 0.706, t_vs_ctrl2_2010-25 1.608, SR_net1 0.219, SR_net2 0.046, SR_net3 -0.128, DD10 0.329, ES975_over_sd_fri 3.038, top5_share 1.288, pos_years 11.000, mean_2019-25_bp 16.325, mean_2010-18_bp 10.984, DSR 0.745
- 1 mean(2014-25) < 10 bp: TRUE
- 2 wrong-signed leg 2014-25: false
- 3 t_delta_night < 2 (2014-25 or 2010-25): TRUE
- 4 t(event - control ii) < 2 (2010-25): TRUE
- 5 SR_net1 < 0.773: TRUE
- 6 SR_net2 < 0.3 or SR_net3 <= 0: TRUE
- 7 DD10 > 15%: TRUE
- 8 ES97.5(Fridays) > 3 sd: TRUE
- 9 top5 > 25% or pos_years < 10: TRUE
- 10 decay 2019-25 < 0.5*max(2010-18, 0): false
- 11 DSR < 0.95: TRUE

### G1: KILL (11 of 11 true)

inputs: mean_2014-25_bp 5.658, night_2014-25_bp -6.288, morn_2014-25_bp -11.946, t_dnight_2014-25 -1.053, t_dnight_2010-25 0.147, t_vs_ctrl2_2010-25 1.339, SR_net1 -0.033, SR_net2 -0.117, SR_net3 -0.200, DD10 0.596, ES975_over_sd_fri 3.433, top5_share inf, pos_years 10.000, mean_2019-25_bp 3.153, mean_2010-18_bp 26.755, DSR 0.380
- 1 mean(2014-25) < 10 bp: TRUE
- 2 wrong-signed leg 2014-25: TRUE
- 3 t_delta_night < 2 (2014-25 or 2010-25): TRUE
- 4 t(event - control ii) < 2 (2010-25): TRUE
- 5 SR_net1 < 0.773: TRUE
- 6 SR_net2 < 0.3 or SR_net3 <= 0: TRUE
- 7 DD10 > 15%: TRUE
- 8 ES97.5(Fridays) > 3 sd: TRUE
- 9 top5 > 25% or pos_years < 10: TRUE
- 10 decay 2019-25 < 0.5*max(2010-18, 0): TRUE
- 11 DSR < 0.95: TRUE

### G2: KILL (6 of 11 true)

inputs: mean_2014-25_bp 13.506, night_2014-25_bp 1.560, morn_2014-25_bp -11.946, t_dnight_2014-25 -0.064, t_dnight_2010-25 0.706, t_vs_ctrl2_2010-25 2.573, SR_net1 0.307, SR_net2 0.160, SR_net3 0.012, DD10 0.247, ES975_over_sd_fri 2.981, top5_share 0.954, pos_years 11.000, mean_2019-25_bp 21.135, mean_2010-18_bp 15.203, DSR 0.847
- 1 mean(2014-25) < 10 bp: false
- 2 wrong-signed leg 2014-25: false
- 3 t_delta_night < 2 (2014-25 or 2010-25): TRUE
- 4 t(event - control ii) < 2 (2010-25): false
- 5 SR_net1 < 0.773: TRUE
- 6 SR_net2 < 0.3 or SR_net3 <= 0: TRUE
- 7 DD10 > 15%: TRUE
- 8 ES97.5(Fridays) > 3 sd: false
- 9 top5 > 25% or pos_years < 10: TRUE
- 10 decay 2019-25 < 0.5*max(2010-18, 0): false
- 11 DSR < 0.95: TRUE

**Verdict by the pre-committed rule: KILL.** (G1 and G2 lines evaluated on their own series; REVISE needs a variant with every clause false and DSR >= 0.95.)

maxrss 0.71 GB, wall 6s
