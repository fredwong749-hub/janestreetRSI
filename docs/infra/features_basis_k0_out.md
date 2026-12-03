# INFRA-A-000019 K0 facts: es_basis_full_bpw / es_calspread_minus_r_bpw / es_basis_full_bpw_chg4

Store /home/fredw/quant/quant-vol-rsi/data/canonical as of 2025-06-30 23:59:59+00:00; Store.as_of only; same code path as the registered features (src/features/basis.py). Weekly D = last NYSE session (SPX RTH bar) of each calendar week. NOT a backtest; no payoff, no verdict.

## Coverage of the strict 15:59 ET bars on weekly D

| window | weeks | SPX 15:59 | ES front 15:59 | both (b^w defined) | ES next 15:59 (c^w defined) |
|---|---|---|---|---|---|
| 2010-06..2023-12 | 708 | 0.976 | 0.975 | 0.975 | 0.758 |
| 2010-06..2025-06 | 787 | 0.977 | 0.976 | 0.976 | 0.757 |
| 2014-01..2025-06 | 601 | 0.977 | 0.975 | 0.975 | 0.779 |

2010-06..2023-12 weeks without b^w: 18 (2010-11-26, 2011-11-25, 2012-11-23, 2013-11-29, 2014-06-13, 2014-07-03, 2014-11-28, 2015-11-27, 2015-12-24, 2016-11-25, 2017-11-24, 2018-11-23 ...); reason: no SPX 15:59 bar 17 (half days), no ES front 15:59 bar 1.

Next-contract (c^w) weekly coverage by year: 2010 0.60, 2011 0.48, 2012 0.85, 2013 0.79, 2014 0.77, 2015 0.81, 2016 0.79, 2017 0.88, 2018 0.75, 2019 0.83, 2020 0.75, 2021 0.65, 2022 0.83, 2023 0.77, 2024 0.69, 2025 0.85
Next-contract weekly coverage by front tau (days, 2010-06..2023-12): (14, 35] 0.93 (n 148), (35, 63] 0.85 (n 212), (63, 91] 0.84 (n 220), (91, 120] 0.31 (n 111)

## Distribution and persistence of weekly b^w (bp of spot per week)

| window | n | mean | sd | AR(1) b^w | AR(1) c^w | corr(b^w, c^w) | AR(1) b^w ex-date q-hat (diagnostic) | sd ex-date variant |
|---|---|---|---|---|---|---|---|---|
| 2010-06..2023-12 | 689 | -0.105 | 0.946 | 0.378 | 0.862 | 0.132 (n 537) | 0.717 | 2.953 |
| 2014-01..2023-12 | 507 | -0.026 | 0.960 | 0.377 | 0.838 | 0.091 (n 409) | 0.690 | 2.817 |
| 2014-01..2025-06 | 585 | 0.057 | 0.981 | 0.436 | 0.859 | 0.158 (n 468) | 0.745 | 3.041 |
| 2010-06..2025-06 | 767 | -0.033 | 0.969 | 0.431 | 0.881 | 0.194 (n 596) | 0.752 | 3.106 |
| 2024-01..2025-06 | 77 | 0.597 | 0.949 | 0.619 | 0.721 | 0.189 (n 59) | 0.804 | 2.967 |

Level form (bp of spot, b^w x tau weeks) 2014-01..2025-06: mean 1.84, sd 7.86, AR(1) 0.642.
Weekly 4-week change (panel analogue of es_basis_full_bpw_chg4) 2014-01..2025-06: sd 1.212, AR(1) 0.291.

Ex-date variant = q-hat from whole SPY distributions with ex-dates in (d-365, E1-365] (the literal reading of the brief). It counts 0 or 1 quarterly distribution depending on where last year's third Friday falls, so b^w jumps by up to ~20 bp/week when tau is short; the registered feature accrues each distribution over its quarter instead.

By year (weekly b^w): 2010 mean -0.24 sd 0.51, 2011 mean -0.46 sd 0.87, 2012 mean -0.54 sd 0.72, 2013 mean -0.02 sd 1.08, 2014 mean -0.05 sd 0.82, 2015 mean -0.33 sd 0.61, 2016 mean -0.18 sd 0.90, 2017 mean +0.43 sd 0.69, 2018 mean -0.05 sd 0.91, 2019 mean -0.28 sd 0.86, 2020 mean +0.22 sd 1.77, 2021 mean +0.33 sd 0.54, 2022 mean -0.43 sd 0.81, 2023 mean +0.08 sd 0.79, 2024 mean +0.87 sd 0.97, 2025 mean +0.09 sd 0.67

Registry check: runtime.offline at D 16:00:01 ET == panel value on 40/40 random weeks (b^w and c^w).

wall 30 s
