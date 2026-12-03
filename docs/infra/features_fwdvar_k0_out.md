# INFRA-A-000020 K0 facts: vx_fwdvar_dev_front / vx_fwdvar_dev_second

Store.as_of through src/features/runtime.py; weekly D = last NYSE session of the ISO week, evaluated at D + 1 day 15:00 UTC; 554 weeks 2013-05-20..2023-12-29. No strategy, no payoff, no verdict.

## Weekly coverage (share of weeks with a finite value)

| window | feature | weeks | valid | share |
|---|---|---|---|---|
| 2013-05-20..2017-12-31 (spec K0) | vx_fwdvar_dev_front | 241 | 237 | 0.983 |
| 2013-05-20..2017-12-31 (spec K0) | vx_fwdvar_dev_second | 241 | 200 | 0.830 |
| 2013-05-20..2023-12-29 | vx_fwdvar_dev_front | 554 | 542 | 0.978 |
| 2013-05-20..2023-12-29 | vx_fwdvar_dev_second | 554 | 467 | 0.843 |
| 2018-01-01..2023-12-29 | vx_fwdvar_dev_front | 313 | 305 | 0.974 |
| 2018-01-01..2023-12-29 | vx_fwdvar_dev_second | 313 | 267 | 0.853 |

## Weekly dev: distribution and AR(1)

| window | feature | n | mean | sd | AR(1) | pairs |
|---|---|---|---|---|---|---|
| 2013-05..2017-12 | vx_fwdvar_dev_front | 237 | -0.416 | 0.697 | 0.299 | 232 |
| 2013-05..2017-12 | vx_fwdvar_dev_second | 200 | -1.209 | 0.943 | 0.545 | 187 |
| 2013-05-20..2023-12-29 | vx_fwdvar_dev_front | 542 | -0.763 | 0.909 | 0.518 | 530 |
| 2013-05-20..2023-12-29 | vx_fwdvar_dev_second | 467 | -1.408 | 1.032 | 0.610 | 424 |
| 2018-01..2023-12-29 | vx_fwdvar_dev_front | 305 | -1.033 | 0.961 | 0.522 | 297 |
| 2018-01..2023-12-29 | vx_fwdvar_dev_second | 267 | -1.557 | 1.071 | 0.637 | 236 |

## Per year (weekly)

| year | weeks | front valid | front mean | second valid | second mean |
|---|---|---|---|---|---|
| 2013 | 32 | 29 | -0.073 | 4 | -0.347 |
| 2014 | 52 | 51 | -0.054 | 40 | -0.880 |
| 2015 | 53 | 53 | -0.639 | 53 | -1.549 |
| 2016 | 52 | 52 | -0.604 | 51 | -1.253 |
| 2017 | 52 | 52 | -0.545 | 52 | -1.139 |
| 2018 | 52 | 52 | -1.095 | 52 | -1.545 |
| 2019 | 52 | 49 | -0.529 | 47 | -0.749 |
| 2020 | 53 | 51 | -1.785 | 43 | -2.394 |
| 2021 | 52 | 51 | -1.320 | 41 | -1.987 |
| 2022 | 52 | 50 | -0.962 | 39 | -1.644 |
| 2023 | 52 | 52 | -0.495 | 45 | -1.150 |

## Daily history (tradable start)

- vx_fwdvar_dev_front: 445 valid of the first 469 sessions from 2013-05-20; the 250th valid session is **2014-06-17** (first date a 250-session history of valid dev exists).
- vx_fwdvar_dev_second: 250 valid of the first 469 sessions from 2013-05-20; the 250th valid session is **2015-03-30** (first date a 250-session history of valid dev exists).
- front undefined on 24 of these sessions: first ones ['2013-07-09', '2013-07-10', '2013-07-11', '2013-07-12', '2013-07-15', '2013-07-16', '2013-07-17', '2013-10-08', '2013-10-09', '2013-10-10', '2013-10-11', '2013-10-14']

## Reconciliation of the strip against the VIX close (tests/test_features_fwdvar.py::test_strip_reproduces_vix_close)

- 40 VX final settlement dates 2014-2023 (seed 20261121), 40 defined: median |100 sqrt(FwdVar) - VIX| / VIX = **0.0041**, p90 = **0.0195**, max = 0.0277.

Run time 127 s.
