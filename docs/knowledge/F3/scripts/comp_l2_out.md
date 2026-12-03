# COMP-L2 component screen of BOOK-000001 line L2: output

Script `docs/knowledge/F3/scripts/comp_l2_screen.py` (header = the card's section K verbatim, committed before the first store read); brief `docs/decisions/2026-11-23-comp-l2-brief.md`; opening ledger note seq 250. Snapshot 0cd7bc2ce8551492551d64275733b4917ee3560b13ac86c1a4ddfdbe905ff4eb. Every Store.as_of of this script at T = D + 1 day 15:00 UTC (feature, D <= 2017-12-29) or T = 2017-12-31 23:59:59+00:00 (futures_daily, bars_1m), guarded by CappedStore (refuses T >= 2018-01-01 00:00:00+00:00); the order-only engine run of `backtest_l2_screen_2013_2017.yaml` (2013-05-20..2017-12-31, seed 1, size_mult 1.0) reads at its own end instant 2017-12-31 23:59:59.999999 UTC. Wall time 3.0 min (engine 2.0 min).

| line | definition as read | sample size | measured value | threshold | verdict |
|---|---|---|---|---|---|
| K0-c asynchrony | OLS R^2 of weekly d(dev_second) (adjacent ISO weeks, both valid) on the ES.c.0 move of D = close of the bars_1m bar labelled 15:59 ET (the 16:00 ET print; bars are labelled by their open minute) minus open of the bar labelled 15:15 ET, 2013-05-20..2017-12-31 | 168 weeks (ES bar pair missing on 27 weeks) | R^2 = 0.0005 | < 0.2 | PASS |
| K1 mechanism | OLS of dF = F(D+4w) - F(D) (the contract designated second on D; F = Cboe settle, null -> close; D+4w = the D of the ISO week four weeks later; no settle at D+4w -> dropped) on dev_second(D), NW(4) t of the slope, 2013-05-20..2017-12-31 | 196 weeks (4 valid weeks dropped) | slope -0.8762, t = -5.378 | t <= -2 | PASS |
| K1-b long leg | weeks 2015-03-30..2017-12-31 with dev_second(D) <= expanding mean - 1 expanding sd (valid daily values up to and including D, sample sd, defined from the 250th valid value = 2015-03-30): NW(4) mean of dF (same dF as K1) | 17 low weeks of 143 valid | mean dF = +1.4588 VIX pt (t +2.684) | > 0 | PASS (reported; not a STOP line) |
| K2 cost | per L2 VX entry decision 2015-03-30..2017-12-31 with its closing decision inside the window: -sign(z) x [open of the first Cboe row dated after the closing decision date - open of the first Cboe row dated after the entry decision date] x 1000 x 4 lots, USD; NW(4) mean | 12 entries (0 without a closing decision in the window dropped) | mean = +8,426.67 USD (t +5.319) | >= 1,920 USD | PASS |
| K3 tail signs | cumulative signed VX quantity of the L2 orders with submit_ts < 09:30 ET of the date | 2 dates | 2015-08-24: +4; 2016-06-27: +0 | STOP iff SHORT on both | PASS |

**Screen verdict: PASS** (PASS iff K0-c PASS and K1 PASS and K2 PASS and K3 PASS; K1-b does not bind).

## Reported, no verdict

- beta_hat at the last weekly decision of 2017 (2017-12-26): +0.6434 per lot (1-lot slope; n_pairs 240).
- weekly decisions 2015-03-30..2017-12-31: 144; with a valid z: 141 (0.979); in market: 42 (0.292).
- roll-week exits (a contract held at the roll-week decision, whole run): 12.
- per-week table: `docs/knowledge/F3/scripts/comp_l2_weekly.csv` (241 rows: D, dev_second, z, contract, F_D, dF_4w, in_market (1/0; -1 = no weekly decision record), action).

## K3 detail

- 2015-08-24: net +4 lots; by contract {'VX.F.2015-09-16': 4}
- 2016-06-27: net +0 lots; by contract (flat)

## K2 detail: the opens read (Store.as_of T = 2017-12-31 23:59:59 UTC, futures_daily, Cboe rows, field open)

| contract | side | entry decision | entry open date | entry open | close decision | close open date | close open | captured USD |
|---|---|---|---|---|---|---|---|---|
| VX.F.2015-07-22 | short | 2015-05-26 | 2015-05-27 | 15.9500 | 2015-06-22 | 2015-06-23 | 14.5500 | +5,600.00 |
| VX.F.2015-08-19 | long | 2015-07-06 | 2015-07-07 | 17.4000 | 2015-07-27 | 2015-07-28 | 15.7500 | -6,600.00 |
| VX.F.2015-09-16 | long | 2015-08-03 | 2015-08-04 | 15.1000 | 2015-08-24 | 2015-08-25 | 24.8000 | +38,800.00 |
| VX.F.2015-10-21 | long | 2015-08-24 | 2015-08-25 | 22.5000 | 2015-09-21 | 2015-09-22 | 19.7500 | -11,000.00 |
| VX.F.2015-11-18 | short | 2015-09-28 | 2015-09-29 | 22.7000 | 2015-10-26 | 2015-10-27 | 16.9000 | +23,200.00 |
| VX.F.2015-12-16 | long | 2015-10-26 | 2015-10-27 | 17.5500 | 2015-11-23 | 2015-11-24 | 17.0500 | -2,000.00 |
| VX.F.2016-01-20 | long | 2015-11-23 | 2015-11-24 | 17.8500 | 2015-12-21 | 2015-12-22 | 18.8500 | +4,000.00 |
| VX.F.2016-02-17 | long | 2015-12-21 | 2015-12-22 | 19.3000 | 2016-01-25 | 2016-01-26 | 24.0000 | +18,800.00 |
| VX.F.2016-03-16 | long | 2016-01-25 | 2016-01-26 | 23.1500 | 2016-02-22 | 2016-02-23 | 21.0500 | -8,400.00 |
| VX.F.2016-04-20 | short | 2016-03-07 | 2016-03-08 | 19.8000 | 2016-03-21 | 2016-03-22 | 17.0000 | +11,200.00 |
| VX.F.2016-08-17 | short | 2016-06-27 | 2016-06-28 | 22.7000 | 2016-07-25 | 2016-07-26 | 15.3500 | +29,400.00 |
| VX.F.2018-01-17 | long | 2017-11-13 | 2017-11-14 | 13.9200 | 2017-11-20 | 2017-11-21 | 13.4500 | -1,880.00 |

## Run and log

- order-only run dir files: ['fills.parquet', 'orders.parquet']; n_orders 40, n_fills 48, n_rejected 0; L2 VX orders 24 (status {'filled': 24}).

```
feature vx_fwdvar_dev_second through src/features/runtime.offline at T = D + 1 day 15:00 UTC on 1164 sessions 2013-05-20..2017-12-29 (last T 2017-12-30 15:00:00+00:00): 927 valid; 55 s
expanding moments defined from the 250th valid value: first session 2015-03-30
futures_daily Cboe rows read at T = 2017-12-31 23:59:59+00:00 for 155 VX.F contracts: 11055 rows 2013-01-02..2017-12-29
bars_1m ES.c.0 read at T = 2017-12-31 23:59:59+00:00: 2589211 bars; bars labelled 15:15:00 ET: 1853, 15:59:00 ET: 1854
weekly sample: 241 ISO weeks 2013-05-24..2017-12-29, valid dev_second 200
K0-c: n 168 (adjacent valid weeks with an ES bar pair; weeks without the 15:15/15:59 ET bars: 27); R^2 0.0005; threshold < 0.2; PASS
K1: n 196 (valid weeks with a settle at D+4w; valid weeks dropped for no settle at D+4w: 4); slope -0.8762 VIX pt per pt of dev, NW(4) t -5.378; threshold t <= -2.0; PASS
K1-b: low weeks 17 of 143 valid weeks 2015-03-30..2017-12-31, with dF 17; NW(4) mean dF +1.4588 VIX pt (t +2.684); threshold > 0; PASS (reported, not a STOP line)
order-only run: config backtest_l2_screen_2013_2017.yaml (2013-05-20..2017-12-31), seed 1, size_mult 1.0, snapshot 0cd7bc2ce8551492551d64275733b4917ee3560b13ac86c1a4ddfdbe905ff4eb; engine wall 2.0 min; n_orders 40, n_fills 48, n_rejected 0; run dir files: ['fills.parquet', 'orders.parquet']
VX orders tagged L2: 24 (status {'filled': 24}); fills tagged L2: 24, hedge fills tagged L2.hedge: 16
K2: entries 12 (entry decisions 2015-03-30..2017-12-31 with a closing decision inside the window; entries without a closing decision inside the window: 0; without a readable open: 0); NW(4) mean captured +8,426.67 USD per 4-lot trip (t +5.319); threshold >= 1,920 USD; PASS
K2 round trip read from configs/costs.yaml (costs-1.4.0): per side per contract at rth_open = half spread 1.5 ticks x 0.05 x 1000 = 75.00 USD + fees 1.51 + 0.1 + 0.85 = 2.46 USD -> 77.46 USD (impact excluded: sqrt_Y1 is order/ADV dependent, not a constant); 4-lot round trip = 8 sides x 77.46 = 619.68 USD; 3 x = 1,859.04 USD; the card's pre-committed threshold is 1,920 USD (8 sides x about 80 USD x 3)
K3: VX position at the open of 2015-08-24: net +4 lots {'VX.F.2015-09-16': 4}; VX position at the open of 2016-06-27: net +0 lots (flat); STOP iff SHORT on both; PASS
reported: beta_hat at the last weekly decision of 2017 (2017-12-26): +0.6434 per lot (n_pairs 240); weekly decisions 2015-03-30..2017-12-31: 144, with a valid z 141 (0.979), in market 42 (0.292); roll-week exits (whole run) 12
```
