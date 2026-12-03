# L2-MODULE order-only smokes (brief section 2, step 3; the card's future `pre_prereg_smokes` field cites this file)

Implementer L2-MODULE, 2026-11-22, branch `l2-vx-second-fwdvar` (package commit 06b557d). Script:
`docs/knowledge/F3/scripts/l2_smoke_orders.py`; config `configs/backtest_l2_smoke_2015_2017.yaml` (the only config run on
store data; every `Store.as_of` at T <= 2017-12-31 23:59:59 UTC, enforced by the script on the config's end); engine
`run()` with seed 1, costs-1.4.0, snapshot `0cd7bc2ce855...`; the run directory holds `orders.parquet` and
`fills.parquet` only (scratch). Printed: ORDERS and FILLS (ts, instrument, side, qty, price, tag), counts per
instrument, dates and counts of decisions, and the ruling-3 equality count of the ctx feature path against the
registry runtime. **No PnL, return, Sharpe, drawdown, regression or K-line statistic was computed, read or printed**
(the result's pnl_daily / positions / summary were never touched). Nothing here is a result (CLAUDE.md rule 6).

Reading notes: `submit_ts` is the Monday decision (09:31:01 ET: 13:31:01 UTC in summer, 14:31:01 in winter); a VX order
fills at the next Cboe row's open (Tuesday 08:30 CT = `ts` 13:30 / 14:30 UTC), the ES hedge at the 09:32 ET bar's open.
The z history and the beta pairs start at the config start (rulings 1 and 12), so inside this window the first weekly
decision with a valid z and the first hedged decision are about a year after 2015-03-30; the line's own config (start
2013-05-20) warms up where the card says. At size_mult 0.25 (1 lot) the ES hedge is the 1-contract floor on every
entry (A3, documented here as the brief asks).

---

# size_mult 1.0

# L2 smoke: config backtest_l2_smoke_2015_2017.yaml, window 2015-03-30..2017-12-31, size_mult 1.0, snapshot 0cd7bc2ce855, 155 VX.F contracts (VX.F.2013-05-22 .. VX.F.2026-03-18)

## feature path check (ruling 3): 144 weekly instants 2015-03-30..2017-12-26: equal 142, both NaN 2, mismatch 0; 0.32 s per instant (ctx path + runtime)

engine wall 2.2 min; n_orders 16, n_fills 16, n_rejected 0, n_roll_held 0, n_expiry_settled 0
weekly decisions 144 (2015-03-30..2017-12-26); first weekly decision with >= 250 valid values: 2016-04-04; first weekly decision with a valid z: 2016-04-04; weekly decisions with a valid z: 90; roll-week decisions 33; roll-week exits (a contract held at the roll-week decision) 4; actions {'flat': 128, 'hold': 8, 'enter': 4, 'roll_exit': 4}
first hedge decision (>= 52 pairs): 2016-03-28

## orders / fills per instrument

| instrument | orders | fills |
|---|---|---|
| ES.c.0 | 8 | 8 |
| VX.F.2016-08-17 | 2 | 2 |
| VX.F.2016-11-16 | 2 | 2 |
| VX.F.2016-12-21 | 2 | 2 |
| VX.F.2017-05-17 | 2 | 2 |

## first 20 orders

| submit_ts | instrument | side | qty | tag | status | reason |
|---|---|---|---|---|---|---|
| 2016-06-27 13:31:01 | VX.F.2016-08-17 | sell | 4 | L2 | filled |  |
| 2016-06-27 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-07-25 13:31:01 | VX.F.2016-08-17 | buy | 4 | L2 | filled |  |
| 2016-07-25 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2016-10-03 13:31:01 | VX.F.2016-11-16 | sell | 4 | L2 | filled |  |
| 2016-10-03 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-10-24 13:31:01 | VX.F.2016-11-16 | buy | 4 | L2 | filled |  |
| 2016-10-24 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2016-10-31 13:31:01 | VX.F.2016-12-21 | sell | 4 | L2 | filled |  |
| 2016-10-31 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-11-21 14:31:01 | VX.F.2016-12-21 | buy | 4 | L2 | filled |  |
| 2016-11-21 14:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2017-04-10 13:31:01 | VX.F.2017-05-17 | sell | 4 | L2 | filled |  |
| 2017-04-10 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2017-04-24 13:31:01 | VX.F.2017-05-17 | buy | 4 | L2 | filled |  |
| 2017-04-24 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |

## last 20 orders

| submit_ts | instrument | side | qty | tag | status | reason |
|---|---|---|---|---|---|---|
| 2016-06-27 13:31:01 | VX.F.2016-08-17 | sell | 4 | L2 | filled |  |
| 2016-06-27 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-07-25 13:31:01 | VX.F.2016-08-17 | buy | 4 | L2 | filled |  |
| 2016-07-25 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2016-10-03 13:31:01 | VX.F.2016-11-16 | sell | 4 | L2 | filled |  |
| 2016-10-03 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-10-24 13:31:01 | VX.F.2016-11-16 | buy | 4 | L2 | filled |  |
| 2016-10-24 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2016-10-31 13:31:01 | VX.F.2016-12-21 | sell | 4 | L2 | filled |  |
| 2016-10-31 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-11-21 14:31:01 | VX.F.2016-12-21 | buy | 4 | L2 | filled |  |
| 2016-11-21 14:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2017-04-10 13:31:01 | VX.F.2017-05-17 | sell | 4 | L2 | filled |  |
| 2017-04-10 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2017-04-24 13:31:01 | VX.F.2017-05-17 | buy | 4 | L2 | filled |  |
| 2017-04-24 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |

## first 20 fills

| ts | instrument | side | qty | price | tag |
|---|---|---|---|---|---|
| 2016-06-27 13:32:00 | ES.c.0 | sell | 3 | 2005.4641 | L2.hedge |
| 2016-06-28 13:30:00 | VX.F.2016-08-17 | sell | 4 | 22.6148 | L2 |
| 2016-07-25 13:32:00 | ES.c.0 | buy | 3 | 2166.2902 | L2.hedge |
| 2016-07-26 13:30:00 | VX.F.2016-08-17 | buy | 4 | 15.4291 | L2 |
| 2016-10-03 13:32:00 | ES.c.0 | sell | 3 | 2151.9667 | L2.hedge |
| 2016-10-04 13:30:00 | VX.F.2016-11-16 | sell | 4 | 16.6705 | L2 |
| 2016-10-24 13:32:00 | ES.c.0 | buy | 3 | 2146.7683 | L2.hedge |
| 2016-10-25 13:30:00 | VX.F.2016-11-16 | buy | 4 | 14.9770 | L2 |
| 2016-10-31 13:32:00 | ES.c.0 | sell | 3 | 2123.7359 | L2.hedge |
| 2016-11-01 13:30:00 | VX.F.2016-12-21 | sell | 4 | 17.3222 | L2 |
| 2016-11-21 14:32:00 | ES.c.0 | buy | 3 | 2188.7712 | L2.hedge |
| 2016-11-22 14:30:00 | VX.F.2016-12-21 | buy | 4 | 14.5284 | L2 |
| 2017-04-10 13:32:00 | ES.c.0 | sell | 3 | 2355.2500 | L2.hedge |
| 2017-04-11 13:30:00 | VX.F.2017-05-17 | sell | 4 | 14.2500 | L2 |
| 2017-04-24 13:32:00 | ES.c.0 | buy | 3 | 2371.0000 | L2.hedge |
| 2017-04-25 13:30:00 | VX.F.2017-05-17 | buy | 4 | 12.7276 | L2 |

## last 20 fills

| ts | instrument | side | qty | price | tag |
|---|---|---|---|---|---|
| 2016-06-27 13:32:00 | ES.c.0 | sell | 3 | 2005.4641 | L2.hedge |
| 2016-06-28 13:30:00 | VX.F.2016-08-17 | sell | 4 | 22.6148 | L2 |
| 2016-07-25 13:32:00 | ES.c.0 | buy | 3 | 2166.2902 | L2.hedge |
| 2016-07-26 13:30:00 | VX.F.2016-08-17 | buy | 4 | 15.4291 | L2 |
| 2016-10-03 13:32:00 | ES.c.0 | sell | 3 | 2151.9667 | L2.hedge |
| 2016-10-04 13:30:00 | VX.F.2016-11-16 | sell | 4 | 16.6705 | L2 |
| 2016-10-24 13:32:00 | ES.c.0 | buy | 3 | 2146.7683 | L2.hedge |
| 2016-10-25 13:30:00 | VX.F.2016-11-16 | buy | 4 | 14.9770 | L2 |
| 2016-10-31 13:32:00 | ES.c.0 | sell | 3 | 2123.7359 | L2.hedge |
| 2016-11-01 13:30:00 | VX.F.2016-12-21 | sell | 4 | 17.3222 | L2 |
| 2016-11-21 14:32:00 | ES.c.0 | buy | 3 | 2188.7712 | L2.hedge |
| 2016-11-22 14:30:00 | VX.F.2016-12-21 | buy | 4 | 14.5284 | L2 |
| 2017-04-10 13:32:00 | ES.c.0 | sell | 3 | 2355.2500 | L2.hedge |
| 2017-04-11 13:30:00 | VX.F.2017-05-17 | sell | 4 | 14.2500 | L2 |
| 2017-04-24 13:32:00 | ES.c.0 | buy | 3 | 2371.0000 | L2.hedge |
| 2017-04-25 13:30:00 | VX.F.2017-05-17 | buy | 4 | 12.7276 | L2 |

run dir <scratch>/run_sm1: ['fills.parquet', 'orders.parquet']

---

# size_mult 0.25

# L2 smoke: config backtest_l2_smoke_2015_2017.yaml, window 2015-03-30..2017-12-31, size_mult 0.25, snapshot 0cd7bc2ce855, 155 VX.F contracts (VX.F.2013-05-22 .. VX.F.2026-03-18)

engine wall 2.2 min; n_orders 16, n_fills 16, n_rejected 0, n_roll_held 0, n_expiry_settled 0
weekly decisions 144 (2015-03-30..2017-12-26); first weekly decision with >= 250 valid values: 2016-04-04; first weekly decision with a valid z: 2016-04-04; weekly decisions with a valid z: 90; roll-week decisions 33; roll-week exits (a contract held at the roll-week decision) 4; actions {'flat': 128, 'hold': 8, 'enter': 4, 'roll_exit': 4}
first hedge decision (>= 52 pairs): 2016-03-28

## orders / fills per instrument

| instrument | orders | fills |
|---|---|---|
| ES.c.0 | 8 | 8 |
| VX.F.2016-08-17 | 2 | 2 |
| VX.F.2016-11-16 | 2 | 2 |
| VX.F.2016-12-21 | 2 | 2 |
| VX.F.2017-05-17 | 2 | 2 |

## first 20 orders

| submit_ts | instrument | side | qty | tag | status | reason |
|---|---|---|---|---|---|---|
| 2016-06-27 13:31:01 | VX.F.2016-08-17 | sell | 1 | L2 | filled |  |
| 2016-06-27 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2016-07-25 13:31:01 | VX.F.2016-08-17 | buy | 1 | L2 | filled |  |
| 2016-07-25 13:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2016-10-03 13:31:01 | VX.F.2016-11-16 | sell | 1 | L2 | filled |  |
| 2016-10-03 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2016-10-24 13:31:01 | VX.F.2016-11-16 | buy | 1 | L2 | filled |  |
| 2016-10-24 13:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2016-10-31 13:31:01 | VX.F.2016-12-21 | sell | 1 | L2 | filled |  |
| 2016-10-31 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2016-11-21 14:31:01 | VX.F.2016-12-21 | buy | 1 | L2 | filled |  |
| 2016-11-21 14:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2017-04-10 13:31:01 | VX.F.2017-05-17 | sell | 1 | L2 | filled |  |
| 2017-04-10 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2017-04-24 13:31:01 | VX.F.2017-05-17 | buy | 1 | L2 | filled |  |
| 2017-04-24 13:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |

## last 20 orders

| submit_ts | instrument | side | qty | tag | status | reason |
|---|---|---|---|---|---|---|
| 2016-06-27 13:31:01 | VX.F.2016-08-17 | sell | 1 | L2 | filled |  |
| 2016-06-27 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2016-07-25 13:31:01 | VX.F.2016-08-17 | buy | 1 | L2 | filled |  |
| 2016-07-25 13:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2016-10-03 13:31:01 | VX.F.2016-11-16 | sell | 1 | L2 | filled |  |
| 2016-10-03 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2016-10-24 13:31:01 | VX.F.2016-11-16 | buy | 1 | L2 | filled |  |
| 2016-10-24 13:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2016-10-31 13:31:01 | VX.F.2016-12-21 | sell | 1 | L2 | filled |  |
| 2016-10-31 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2016-11-21 14:31:01 | VX.F.2016-12-21 | buy | 1 | L2 | filled |  |
| 2016-11-21 14:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2017-04-10 13:31:01 | VX.F.2017-05-17 | sell | 1 | L2 | filled |  |
| 2017-04-10 13:31:01 | ES.c.0 | sell | 1 | L2.hedge | filled |  |
| 2017-04-24 13:31:01 | VX.F.2017-05-17 | buy | 1 | L2 | filled |  |
| 2017-04-24 13:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |

## first 20 fills

| ts | instrument | side | qty | price | tag |
|---|---|---|---|---|---|
| 2016-06-27 13:32:00 | ES.c.0 | sell | 1 | 2005.4793 | L2.hedge |
| 2016-06-28 13:30:00 | VX.F.2016-08-17 | sell | 1 | 22.6199 | L2 |
| 2016-07-25 13:32:00 | ES.c.0 | buy | 1 | 2166.2732 | L2.hedge |
| 2016-07-26 13:30:00 | VX.F.2016-08-17 | buy | 1 | 15.4271 | L2 |
| 2016-10-03 13:32:00 | ES.c.0 | sell | 1 | 2151.9808 | L2.hedge |
| 2016-10-04 13:30:00 | VX.F.2016-11-16 | sell | 1 | 16.6727 | L2 |
| 2016-10-24 13:32:00 | ES.c.0 | buy | 1 | 2146.7606 | L2.hedge |
| 2016-10-25 13:30:00 | VX.F.2016-11-16 | buy | 1 | 14.9760 | L2 |
| 2016-10-31 13:32:00 | ES.c.0 | sell | 1 | 2123.7419 | L2.hedge |
| 2016-11-01 13:30:00 | VX.F.2016-12-21 | sell | 1 | 17.3236 | L2 |
| 2016-11-21 14:32:00 | ES.c.0 | buy | 1 | 2188.7622 | L2.hedge |
| 2016-11-22 14:30:00 | VX.F.2016-12-21 | buy | 1 | 14.5267 | L2 |
| 2017-04-10 13:32:00 | ES.c.0 | sell | 1 | 2355.2500 | L2.hedge |
| 2017-04-11 13:30:00 | VX.F.2017-05-17 | sell | 1 | 14.2500 | L2 |
| 2017-04-24 13:32:00 | ES.c.0 | buy | 1 | 2371.0000 | L2.hedge |
| 2017-04-25 13:30:00 | VX.F.2017-05-17 | buy | 1 | 12.7263 | L2 |

## last 20 fills

| ts | instrument | side | qty | price | tag |
|---|---|---|---|---|---|
| 2016-06-27 13:32:00 | ES.c.0 | sell | 1 | 2005.4793 | L2.hedge |
| 2016-06-28 13:30:00 | VX.F.2016-08-17 | sell | 1 | 22.6199 | L2 |
| 2016-07-25 13:32:00 | ES.c.0 | buy | 1 | 2166.2732 | L2.hedge |
| 2016-07-26 13:30:00 | VX.F.2016-08-17 | buy | 1 | 15.4271 | L2 |
| 2016-10-03 13:32:00 | ES.c.0 | sell | 1 | 2151.9808 | L2.hedge |
| 2016-10-04 13:30:00 | VX.F.2016-11-16 | sell | 1 | 16.6727 | L2 |
| 2016-10-24 13:32:00 | ES.c.0 | buy | 1 | 2146.7606 | L2.hedge |
| 2016-10-25 13:30:00 | VX.F.2016-11-16 | buy | 1 | 14.9760 | L2 |
| 2016-10-31 13:32:00 | ES.c.0 | sell | 1 | 2123.7419 | L2.hedge |
| 2016-11-01 13:30:00 | VX.F.2016-12-21 | sell | 1 | 17.3236 | L2 |
| 2016-11-21 14:32:00 | ES.c.0 | buy | 1 | 2188.7622 | L2.hedge |
| 2016-11-22 14:30:00 | VX.F.2016-12-21 | buy | 1 | 14.5267 | L2 |
| 2017-04-10 13:32:00 | ES.c.0 | sell | 1 | 2355.2500 | L2.hedge |
| 2017-04-11 13:30:00 | VX.F.2017-05-17 | sell | 1 | 14.2500 | L2 |
| 2017-04-24 13:32:00 | ES.c.0 | buy | 1 | 2371.0000 | L2.hedge |
| 2017-04-25 13:30:00 | VX.F.2017-05-17 | buy | 1 | 12.7263 | L2 |

run dir <scratch>/run_sm025: ['fills.parquet', 'orders.parquet']

---

# Screen config 2013-05-20..2017-12-31 (review A3; `configs/backtest_l2_screen_2013_2017.yaml`, COMP-L2's config; size_mult 1.0; rebased branch, commit 161f56e)

Reading notes: the z history and the beta pairs now run from the data start, so the first hedged decision is 2014-05-19 (the card's date) and the first weekly decision with a valid z is the first Monday after the feature's 250th valid session on which the value is defined (ruling 12: 2015-04-06 at the earliest; realised below). `n_roll_held` counts the ES.c.0 hedge rolled through the vendor's quarterly rolls (no flatten rule, INFRA-B-000012); the 8 extra ES fills are those roll legs (order_id 0, tag roll).

# L2 smoke: config backtest_l2_screen_2013_2017.yaml, window 2013-05-20..2017-12-31, size_mult 1.0, snapshot 0cd7bc2ce855, 155 VX.F contracts (VX.F.2013-05-22 .. VX.F.2026-03-18)

engine wall 3.6 min; n_orders 40, n_fills 48, n_rejected 0, n_roll_held 4, n_expiry_settled 0
weekly decisions 241 (2013-05-20..2017-12-26); first weekly decision with >= 250 valid values: 2015-04-13; first weekly decision with a valid z: 2015-04-13; weekly decisions with a valid z: 141; roll-week decisions 56; roll-week exits (a contract held at the roll-week decision) 12; actions {'flat': 192, 'hold': 30, 'roll_exit': 7, 'roll_enter': 6, 'enter': 6}
first hedge decision (>= 52 pairs): 2014-05-19

## orders / fills per instrument

| instrument | orders | fills |
|---|---|---|
| ES.c.0 | 16 | 24 |
| VX.F.2015-07-22 | 2 | 2 |
| VX.F.2015-08-19 | 2 | 2 |
| VX.F.2015-09-16 | 2 | 2 |
| VX.F.2015-10-21 | 2 | 2 |
| VX.F.2015-11-18 | 2 | 2 |
| VX.F.2015-12-16 | 2 | 2 |
| VX.F.2016-01-20 | 2 | 2 |
| VX.F.2016-02-17 | 2 | 2 |
| VX.F.2016-03-16 | 2 | 2 |
| VX.F.2016-04-20 | 2 | 2 |
| VX.F.2016-08-17 | 2 | 2 |
| VX.F.2018-01-17 | 2 | 2 |

## first 20 orders

| submit_ts | instrument | side | qty | tag | status | reason |
|---|---|---|---|---|---|---|
| 2015-05-26 13:31:01 | VX.F.2015-07-22 | sell | 4 | L2 | filled |  |
| 2015-05-26 13:31:01 | ES.c.0 | sell | 2 | L2.hedge | filled |  |
| 2015-06-22 13:31:01 | VX.F.2015-07-22 | buy | 4 | L2 | filled |  |
| 2015-06-22 13:31:01 | ES.c.0 | buy | 2 | L2.hedge | filled |  |
| 2015-07-06 13:31:01 | VX.F.2015-08-19 | buy | 4 | L2 | filled |  |
| 2015-07-06 13:31:01 | ES.c.0 | buy | 2 | L2.hedge | filled |  |
| 2015-07-27 13:31:01 | VX.F.2015-08-19 | sell | 4 | L2 | filled |  |
| 2015-07-27 13:31:01 | ES.c.0 | sell | 2 | L2.hedge | filled |  |
| 2015-08-03 13:31:01 | VX.F.2015-09-16 | buy | 4 | L2 | filled |  |
| 2015-08-03 13:31:01 | ES.c.0 | buy | 2 | L2.hedge | filled |  |
| 2015-08-24 13:31:01 | VX.F.2015-09-16 | sell | 4 | L2 | filled |  |
| 2015-08-24 13:31:01 | VX.F.2015-10-21 | buy | 4 | L2 | filled |  |
| 2015-09-21 13:31:01 | VX.F.2015-10-21 | sell | 4 | L2 | filled |  |
| 2015-09-21 13:31:01 | ES.c.0 | sell | 2 | L2.hedge | filled |  |
| 2015-09-28 13:31:01 | VX.F.2015-11-18 | sell | 4 | L2 | filled |  |
| 2015-09-28 13:31:01 | ES.c.0 | sell | 2 | L2.hedge | filled |  |
| 2015-10-26 13:31:01 | VX.F.2015-11-18 | buy | 4 | L2 | filled |  |
| 2015-10-26 13:31:01 | VX.F.2015-12-16 | buy | 4 | L2 | filled |  |
| 2015-10-26 13:31:01 | ES.c.0 | buy | 4 | L2.hedge | filled |  |
| 2015-11-23 14:31:01 | VX.F.2015-12-16 | sell | 4 | L2 | filled |  |

## last 20 orders

| submit_ts | instrument | side | qty | tag | status | reason |
|---|---|---|---|---|---|---|
| 2015-11-23 14:31:01 | VX.F.2016-01-20 | buy | 4 | L2 | filled |  |
| 2015-12-14 14:31:01 | ES.c.0 | buy | 1 | L2.hedge | filled |  |
| 2015-12-21 14:31:01 | VX.F.2016-01-20 | sell | 4 | L2 | filled |  |
| 2015-12-21 14:31:01 | VX.F.2016-02-17 | buy | 4 | L2 | filled |  |
| 2016-01-25 14:31:01 | VX.F.2016-02-17 | sell | 4 | L2 | filled |  |
| 2016-01-25 14:31:01 | VX.F.2016-03-16 | buy | 4 | L2 | filled |  |
| 2016-02-22 14:31:01 | VX.F.2016-03-16 | sell | 4 | L2 | filled |  |
| 2016-02-22 14:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-03-07 14:31:01 | VX.F.2016-04-20 | sell | 4 | L2 | filled |  |
| 2016-03-07 14:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-03-21 13:31:01 | VX.F.2016-04-20 | buy | 4 | L2 | filled |  |
| 2016-03-21 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2016-06-27 13:31:01 | VX.F.2016-08-17 | sell | 4 | L2 | filled |  |
| 2016-06-27 13:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |
| 2016-07-25 13:31:01 | VX.F.2016-08-17 | buy | 4 | L2 | filled |  |
| 2016-07-25 13:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2017-11-13 14:31:01 | VX.F.2018-01-17 | buy | 4 | L2 | filled |  |
| 2017-11-13 14:31:01 | ES.c.0 | buy | 3 | L2.hedge | filled |  |
| 2017-11-20 14:31:01 | VX.F.2018-01-17 | sell | 4 | L2 | filled |  |
| 2017-11-20 14:31:01 | ES.c.0 | sell | 3 | L2.hedge | filled |  |

## first 20 fills

| ts | instrument | side | qty | price | tag |
|---|---|---|---|---|---|
| 2015-05-26 13:32:00 | ES.c.0 | sell | 2 | 2116.4805 | L2.hedge |
| 2015-05-27 13:30:00 | VX.F.2015-07-22 | sell | 4 | 15.8713 | L2 |
| 2015-06-19 13:30:00 | ES.c.0 | buy | 2 | 2118.7690 | roll |
| 2015-06-21 22:00:00 | ES.c.0 | sell | 2 | 2105.4811 | roll |
| 2015-06-22 13:32:00 | ES.c.0 | buy | 2 | 2115.5210 | L2.hedge |
| 2015-06-23 13:30:00 | VX.F.2015-07-22 | buy | 4 | 14.6000 | L2 |
| 2015-07-06 13:32:00 | ES.c.0 | buy | 2 | 2052.7735 | L2.hedge |
| 2015-07-07 13:30:00 | VX.F.2015-08-19 | buy | 4 | 17.4809 | L2 |
| 2015-07-27 13:32:00 | ES.c.0 | sell | 2 | 2062.2272 | L2.hedge |
| 2015-07-28 13:30:00 | VX.F.2015-08-19 | sell | 4 | 15.6699 | L2 |
| 2015-08-03 13:32:00 | ES.c.0 | buy | 2 | 2099.0000 | L2.hedge |
| 2015-08-04 13:30:00 | VX.F.2015-09-16 | buy | 4 | 15.1806 | L2 |
| 2015-08-25 13:30:00 | VX.F.2015-09-16 | sell | 4 | 24.7149 | L2 |
| 2015-08-25 13:30:00 | VX.F.2015-10-21 | buy | 4 | 22.5865 | L2 |
| 2015-09-18 13:30:00 | ES.c.0 | sell | 2 | 1959.7051 | roll |
| 2015-09-20 22:00:00 | ES.c.0 | buy | 2 | 1949.5447 | roll |
| 2015-09-21 13:32:00 | ES.c.0 | sell | 2 | 1954.2500 | L2.hedge |
| 2015-09-22 13:30:00 | VX.F.2015-10-21 | sell | 4 | 19.6651 | L2 |
| 2015-09-28 13:32:00 | ES.c.0 | sell | 2 | 1908.2148 | L2.hedge |
| 2015-09-29 13:30:00 | VX.F.2015-11-18 | sell | 4 | 22.6129 | L2 |

## last 20 fills

| ts | instrument | side | qty | price | tag |
|---|---|---|---|---|---|
| 2015-12-22 14:30:00 | VX.F.2016-01-20 | sell | 4 | 18.7682 | L2 |
| 2015-12-22 14:30:00 | VX.F.2016-02-17 | buy | 4 | 19.3858 | L2 |
| 2016-01-26 14:30:00 | VX.F.2016-02-17 | sell | 4 | 23.9176 | L2 |
| 2016-01-26 14:30:00 | VX.F.2016-03-16 | buy | 4 | 23.2360 | L2 |
| 2016-02-22 14:32:00 | ES.c.0 | sell | 3 | 1933.2143 | L2.hedge |
| 2016-02-23 14:30:00 | VX.F.2016-03-16 | sell | 4 | 20.9694 | L2 |
| 2016-03-07 14:32:00 | ES.c.0 | sell | 3 | 1987.9664 | L2.hedge |
| 2016-03-08 14:30:00 | VX.F.2016-04-20 | sell | 4 | 19.7800 | L2 |
| 2016-03-18 13:30:00 | ES.c.0 | buy | 3 | 2048.2500 | roll |
| 2016-03-20 22:00:00 | ES.c.0 | sell | 3 | 2036.5000 | roll |
| 2016-03-21 13:32:00 | ES.c.0 | buy | 3 | 2037.5300 | L2.hedge |
| 2016-03-22 13:30:00 | VX.F.2016-04-20 | buy | 4 | 17.0791 | L2 |
| 2016-06-27 13:32:00 | ES.c.0 | sell | 3 | 2005.4641 | L2.hedge |
| 2016-06-28 13:30:00 | VX.F.2016-08-17 | sell | 4 | 22.6148 | L2 |
| 2016-07-25 13:32:00 | ES.c.0 | buy | 3 | 2166.2902 | L2.hedge |
| 2016-07-26 13:30:00 | VX.F.2016-08-17 | buy | 4 | 15.4291 | L2 |
| 2017-11-13 14:32:00 | ES.c.0 | buy | 3 | 2574.0000 | L2.hedge |
| 2017-11-14 14:30:00 | VX.F.2018-01-17 | buy | 4 | 13.9969 | L2 |
| 2017-11-20 14:32:00 | ES.c.0 | sell | 3 | 2577.5000 | L2.hedge |
| 2017-11-21 14:30:00 | VX.F.2018-01-17 | sell | 4 | 13.3732 | L2 |

run dir <scratch>/run_screen: ['fills.parquet', 'orders.parquet']

---

# A4 re-run: option ids from `ctx.instruments` (INFRA-B-000014; commit b0bf9c0), both configs at size_mult 1.0

Orders and fills of both runs compared row by row with the previous run directories (same columns): identical (smoke 16 orders / 16 fills; screen 40 orders / 48 fills). The equality count against `runtime.online` is now taken on both configs (the screen config had none before); the smoke helper serves `ctx.instruments` from the engine's own first-visible index. Only the headers and counts are repeated below; the order and fill tables are those above.

# L2 smoke: config backtest_l2_smoke_2015_2017.yaml, window 2015-03-30..2017-12-31, size_mult 1.0, snapshot 0cd7bc2ce855, 155 VX.F contracts (VX.F.2013-05-22 .. VX.F.2026-03-18)

## feature path check (ruling 3): 144 weekly instants 2015-03-30..2017-12-26: equal 142, both NaN 2, mismatch 0; 0.36 s per instant (ctx path + runtime)

engine wall 1.3 min; n_orders 16, n_fills 16, n_rejected 0, n_roll_held 0, n_expiry_settled 0
weekly decisions 144 (2015-03-30..2017-12-26); first weekly decision with >= 250 valid values: 2016-04-04; first weekly decision with a valid z: 2016-04-04; weekly decisions with a valid z: 90; roll-week decisions 33; roll-week exits (a contract held at the roll-week decision) 4; actions {'flat': 128, 'hold': 8, 'enter': 4, 'roll_exit': 4}
first hedge decision (>= 52 pairs): 2016-03-28

# L2 smoke: config backtest_l2_screen_2013_2017.yaml, window 2013-05-20..2017-12-31, size_mult 1.0, snapshot 0cd7bc2ce855, 155 VX.F contracts (VX.F.2013-05-22 .. VX.F.2026-03-18)

## feature path check (ruling 3): 241 weekly instants 2013-05-20..2017-12-26: equal 198, both NaN 43, mismatch 0; 0.19 s per instant (ctx path + runtime)

engine wall 2.0 min; n_orders 40, n_fills 48, n_rejected 0, n_roll_held 4, n_expiry_settled 0
weekly decisions 241 (2013-05-20..2017-12-26); first weekly decision with >= 250 valid values: 2015-04-13; first weekly decision with a valid z: 2015-04-13; weekly decisions with a valid z: 141; roll-week decisions 56; roll-week exits (a contract held at the roll-week decision) 12; actions {'flat': 192, 'hold': 30, 'roll_exit': 7, 'roll_enter': 6, 'enter': 6}
first hedge decision (>= 52 pairs): 2014-05-19
