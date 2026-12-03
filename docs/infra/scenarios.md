# Scenarios: vectorized twin vs event-driven (B6) and engine scenario tests (B11)

Task INFRA-B-000003. Code: `src/backtest/scenarios.py`, `src/strategies/toy_fixed/vectorized.py`.
Tests: `tests/test_vec_vs_event.py`, `tests/test_scenarios_b11.py`. All PnL here is `UNVALIDATED`.

## B6: `vec_vs_event`

```python
from src.backtest.scenarios import vec_vs_event
r = vec_vs_event(snapshot_id, "configs/backtest_toy.yaml", seed=1, store=None)   # store=None: engine's default store
r["pnl_event"], r["pnl_vec"], r["rel_dev"], r["sharpe_event"], r["sharpe_vec"], r["abs_sharpe_dev"], r["pass"]
```

It runs `event_driven.run(ToyFixed(), ...)`, then the twin through `vectorized.screen` with the **same** cost model
(`load_cost_model(cfg)`; `.frictionless()` when the config says so). Sharpe is computed for both from New York daily
PnL (engine: settlement-based `pnl_daily`; vec: per-bar PnL summed per NY date) on the engine's trading dates,
annualised by sqrt(252). `rel_dev = |pnl_vec - pnl_event| / |pnl_event|`. Diagnostics: `n_signal_mismatch` (engine
orders `(submit_ts, side)` vs twin target changes, symmetric difference), `n_lag_mismatch` (target changes whose
engine fill bar is not `k + lag`), `n_spx_late_rows` (SPX rows a decision would use but that were not yet visible),
gross / cost / trade counts both ways, `pnl_vec_off_trading_days`.

### Result: configs/backtest_toy.yaml, 2024 ES, snapshot b350d721…, seed 1

| | event-driven | vectorized | deviation | threshold |
|---|---|---|---|---|
| net PnL (USD) | -24,329.369851 | -24,329.369851 | rel 6.8e-13 | <= 5 % |
| Sharpe (daily, ann.) | -1.528836 | -1.528836 | abs 2.5e-14 | <= 0.1 |
| gross PnL | 7,525.00 | 7,525.00 | | |
| costs | 31,854.37 | 31,854.37 | | |
| trades | 2,942 fills | 2,942 | 0 signal mismatches, 0 lag mismatches, 0 rejects | |

Both run in ~40 s each. The deviation is float summation order only.

### Why there is no systematic gap (and when there would be)

The twin reproduces each engine convention explicitly instead of approximating it:

* **Signal**: `rv_rth_30m` is evaluated with the same arithmetic as the registered pure function (same values summed
  by `np.sum` in the same order), so the target series is bit-identical (`test_rv_twin_is_bit_identical_to_the_pure_feature`).
  Decisions use the engine clock `now = available_ts` and only SPX rows with `available_ts <= now` (counted, 0).
* **Latency**: the engine fills a signal of bar k at the first bar opening at or after `available_ts + (L-1)*60 s`;
  with the 61 s data delay and `latency_bars: 1` that is bar k+2. The twin passes `lag=2` to `screen` (derived from the
  data by `eligibility_lag`, not hard-coded). The screener's default `lag=max(1, latency_bars)=1` ignores the data
  delay and would be one bar early: do not use the default for event-driven comparisons.
* **Fill price**: `screen` books `pos * price.shift(1) * pv * returns`. The twin feeds `price = close` (the price the
  engine's cost quote uses) and `returns[j] = (open[j+1] - open[j]) / close[j-1]`, i.e. next-open execution: the PnL of
  the position held from open[j] to open[j+1]; the last bar is marked at its close, like the engine.
* **Costs**: same `CostModel.quote` at the fill bar's timestamp (same rth_open/mid/close bucket), causal ADV and sigma
  recomputed with the engine's rules (`causal_adv_sigma`). `screen` charges `half_spread + max(Y1, Almgren) + fees`,
  the engine `half_spread + Y1 + fees`; for 1 lot against ADV ~ 1e6 Y1 > Almgren, so they coincide. A large order
  (participation where Almgren > Y1) would make the twin more expensive than the engine.
* **Fill-in-range cash cost**: the engine clips the fill price to [low, high] and books the remainder as cash; the
  total cost is unchanged, so PnL matches. Only the split price/cash differs.
* **Cap rejects / max_wait expiries / risk rejects**: the twin cannot see them. The toy trades 1 lot (no cap reject:
  `n_rejected_event = 0`) and only in RTH. If a strategy got rejects, `ToyFixed.target` would also diverge from its
  real position; `n_signal_mismatch` / `n_rejected_event` flag that case.
* **Missing bars**: the screener shifts by rows, the engine by time. `n_lag_mismatch` counts trades where this
  differs (0 in 2024 RTH).

## B6, mixed book: `vec_vs_event_mixed` (INFRA-B-000006)

```python
from src.backtest.scenarios import vec_vs_event_mixed
r = vec_vs_event_mixed(snapshot_id, "configs/backtest_toy_mixed.yaml", seed=1, store=None)
r["pnl_event"], r["pnl_vec"], r["rel_dev"], r["pnl_event_by_instrument"], r["pnl_vec_es"], r["pnl_vec_vx"], r["rel_dev_vx"]
```

`ToyMixed` (`src/strategies/toy_mixed/`, a test toy: ToyFixed on ES.c.0 1-minute bars run on the ES RTH events, plus
a fixed short 1 `VX.c.0` daily leg entered on the first VX daily event and held, rolled by the engine at every contract
change) event-driven over one merged clock, vs two twins with the same cost model: the ToyFixed twin for the ES leg and
`src/strategies/toy_mixed/vectorized.py` (`vx_leg_frame`, `vx_leg_pnl`) for the VX leg, which reproduces the engine's
daily-row conventions explicitly (entry at the open of the first row labelled >= the decision clock, every row settled
on itself at `settle` else `close`, rolls as close leg at the outgoing close / open leg at the incoming open, costs from
`CostModel.quote` in the `rth_open` / `rth_close` buckets with the engine's causal ADV / sigma over rows). Daily PnL of
the twin = ES per-bar PnL by New York date + VX per-row PnL by UTC date, aligned on the engine's settlement dates.

### Result: configs/backtest_toy_mixed.yaml, 2024 ES + VX.c.0 daily (pub105), snapshot 4bee91f8…, seed 1

| | event-driven | vectorized | deviation |
|---|---|---|---|
| net PnL (USD) | -23,508.190137 | -23,508.190137 | rel 7.3e-13 |
| ES.c.0 leg | -24,329.369851 | -24,329.369851 | rel 7.2e-15 (= the single-table B6 number: the ES leg is unchanged by the VX leg) |
| VX.c.0 leg | 821.179715 | 821.179715 | rel 2.2e-15 |
| Sharpe (daily, ann.) | -0.852570 | -0.852570 | abs 1.4e-14 |
| gross / costs | 10,325.00 / 33,833.19 | 10,325.00 / 33,833.19 | |
| fills | 2,967 (12 held rolls = 24 legs) | 2,967 (12 rolls) | 0 signal / lag mismatches, 0 rejects |
| settlement dates | 312 (ES trading dates + the Databento UTC-day Sunday rows of VX.c.0) | | |

Engine wall 42.9 s for the ES year with the daily VX leg (B12-style budget 120 s); twins ~2 s.
Test: `tests/test_vec_vs_event_mixed.py` (synthetic mixed store with a second VX feed and a contract change; the real
2024 run asserts `rel_dev <= 1e-12`, `rel_dev_vx <= 1e-12`, `abs_sharpe_dev <= 1e-9`, wall < 120 s).

## B11: scenarios

```python
from src.backtest.scenarios import list_scenarios, run_scenario
list_scenarios()   # ['vx_monthly_roll', 'vx_expiry_soq', 'es_quarterly_roll', 'opening_auction', 'trading_halt', 'cme_early_close', 'mixed_es_vx_daily']
r = run_scenario(name, tmp_dir)   # {"expected": {...}, "actual": {...}, "match": bool, "actual_full": {...}}
```

Each scenario builds a tiny Store under `tmp_dir/<name>/canonical` (synthetic 1-minute bars generated in code, phases
from `sessions.classify_sessions` except explicit halt bars, 61 s data delay), runs `event_driven.run` with a
scripted strategy (orders keyed by `ctx.now`) and compares the expected keys (floats abs 1e-8). Nothing outside
`tmp_dir` is read or written; the fixtures are code, not files (no file reads in `src/`, B3), so
`tests/fixtures/scenarios/` is not needed. Expected values are hand-computed; the arithmetic is in each scenario's
docstring and again in `tests/test_scenarios_b11.py`, which also checks that the module's expectation equals the
hand numbers.

| scenario | situation | expected (hand) | engine | match |
|---|---|---|---|---|
| vx_monthly_roll | long 1 VX.c.0 through the Mar->Apr 2024 roll, F2 1.30 above F1 | (15.00-14.60)*1000 + (16.50-16.30)*1000 = 600, pos 1 | 600 since INFRA-B-000004 (was 1900: booked the 1.30 spread jump) | yes |
| vx_expiry_soq | long 1 VX.F.2024-03-20 into final settlement, SOQ 15.35 | (15.35-14.60)*1000 = 750, pos 0; settlement fill sell 1 @ 15.35 at the end of the last bar (11:03) | 750 since INFRA-B-000005 (was 450, pos 1: marked at the last print 15.05, never settled) | yes |
| es_quarterly_roll | long 1 ES.c.0 through ESH4->ESM4, +53 pts | (5162-5152)*50 + (5220-5215)*50 = 750, pos 1 | 750 since INFRA-B-000004 (was 3400: booked the 53-pt jump) | yes |
| opening_auction | buy on an ETH bar, fills on the 09:30 opening print; real costs | buy 5105.30106, sell 5109.69891, fees 4.66, pnl 215.2325 | same | yes |
| trading_halt | 5-min no-bar halt, then 12 'halt' bars with max_wait_bars 10 | buy fills at reopen 15:08 @5095, sell expires, pnl -100 | same | yes |
| cme_early_close | 2024-11-29, RTH ends 13:00 ET, CME to 13:15 | settle 6005 at the 12:59 bar, pnl_daily {11-29: 150, 12-02: 1000} | same | yes |
| mixed_es_vx_daily (INFRA-B-000006) | one book: ES.c.0 1-minute bars + VX.F.2024-11-20 daily rows (Cboe-style, visible next day 14:00 UTC); a VX decision from an ES 1-minute event, an ES decision from a VX daily event, the VX expiry while ES is long, the 11-29 early close | VX buy decided 11-18 14:31:01 fills at the 11-19 row's open 16.50 (ts 11-19 14:30 UTC, booked 11-20 14:00), settles 16.70: 200; ES buy decided on the VX event (11-20 14:00) fills at the 14:30 bar 5950; expiry SOQ 17.00 at 11-20 21:00 UTC: 300 + ES 250 = 550; 11-21 350; early close settles at the 17:59 bar 5975: 650; 12-02 1000; net 2750 = VX 500 + ES 2250; orders [filled, filled, expired] | same | yes |

### Engine gaps found (reported by INFRA-B-000003; open ones are `xfail(strict=True)`)

1. **Held roll on a continuous series** (`vx_monthly_roll`, `es_quarterly_roll`): FIXED in INFRA-B-000004. The engine
   closes the old contract at its last print and opens the new one at its first print (two roll fills, order_id 0,
   tag `roll`, costed unless frictionless); rule in `docs/infra/engine.md` 'Rolls', tests `tests/test_engine_rolls.py`.
2. **No expiry / final settlement** (`vx_expiry_soq`): FIXED in INFRA-B-000005. After the last bar of a dated contract
   on its expiry date the position is cash-settled at the `futures_daily` `settle` of that date (Cboe VX: the SOQ;
   ES: its own expiry-date settle, no SPX SOQ series exists in the store) by one costless settlement fill (order_id 0,
   tag `expiry`), a `settlements` row of kind `expiry` is written and the position is 0; a missing settle price with
   a position open raises `ExpiryError`. Rule in `docs/infra/engine.md` 'Expiry', tests `tests/test_engine_expiry.py`.

### Open questions for the orchestrator

* `max_wait_bars` counts bars of the instrument. A halt with no bars at all never advances the count, so a market order
  sent before a long no-bar halt fills at the reopening print however long the halt was (realistic for CME, where
  resting orders join the reopening auction). The `trading_halt` fixture keeps the no-bar gap (5 min) shorter than
  `max_wait_bars` so both readings agree; if the intended semantics is wall-clock, that is an engine change.
* An intraday `rth -> halt` transition triggers the engine's daily settlement (at the last RTH close before the halt);
  totals are unaffected (pnl_daily keeps the last settlement of the date), but `settlements` gets an extra row.
* `ToyFixed` goes flat from 15:45 ET only; on early-close days (RTH ends 13:00 ET) it can carry a position overnight.
  Not an engine issue; the toy is frozen.

## Options (INFRA-B-000007)

Code: `tests/fixtures/options_scenarios.py` (`OPTION_SCENARIOS`, `run_option_scenario(name, tmp)`), tests
`tests/test_engine_options.py`. They live under `tests/` (not in `src/backtest/scenarios.py`'s `list_scenarios()`)
because they need an `options_daily` TableSpec, which `src/data/schema.py` (INFRA-A-000011) owns: the fixture module
registers a test-only spec that copies the shared contract (`TABLES.setdefault`, so the real spec wins after the
merge). Fixture rows: `options_daily` (event 00:00 UTC, visible next day 00:00:01, columns per the contract, no
`session_phase` / `contract_id`), `index_daily` `SPX.SET` (06-20 6010.25 and 05-16 5950.00, visible 14:30 UTC = 10:30
EDT) and `SPX` (06-16 6030.00, 06-17 6000.00, 06-18 5980.50, visible 20:15 UTC). Times below are UTC; EDT = UTC−4,
so the nominal option open 09:30 ET = 13:30 UTC and the settle 16:15 ET = 20:15 UTC. All PnL is `UNVALIDATED`.

Option rows (date: open / high / low / close / volume):

* `SPXO.SPX.2025-06-20.C.6000` (AM, last trade 06-18: 06-19 is a holiday and AM options stop the day before expiry):
  06-12 28.00/29.00/27.00/28.50/800, 06-13 29.00/31.50/28.50/31.00/1200, 06-16 32.00/36.00/31.50/35.00/2000,
  06-17 34.00/35.00/25.00/26.00/1500, 06-18 25.00/27.00/20.00/22.00/3000.
* `SPXO.SPXW.2025-06-18.P.6000`: 06-13 9.00/10.00/8.50/9.50/4000, 06-16 12.00/13.00/9.50/10.00/5000,
  06-17 11.00/16.00/10.50/15.00/6000, 06-18 14.00/25.00/5.00/19.00/9000.
* `SPXO.SPXW.2025-06-18.C.6100`: 06-13 3.50/3.80/3.00/3.20/3000, 06-16 3.00/3.20/2.40/2.50/4000,
  06-17 2.40/2.60/1.10/1.20/5000, 06-18 1.00/1.10/0.05/0.05/8000.
* `ES.c.0` (hedge scenario, 1-minute RTH bars, open→close): 06-13 13:30 6060→6061, 13:31 6061→6062; 06-16 13:30
  6050→6051, 13:31 6051→6052; 06-17 13:30 6040→6038, 13:31 6038→6035; 06-18 13:30 6030→6025, 13:31 6025→6020.

Every decision is sent on the 06-13 row event, clock 06-14 00:00:01 (Saturday), so the first row
labelled at or after it is Monday 06-16's.

| scenario | book | fills (ts, side, qty, price) | settlements (ts, price, kind) | pnl_daily (hand) | net | match |
|---|---|---|---|---|---|---|
| `spx_call_am_expiry` | buy 1 AM call, **real costs** (costs-1.1.0), run 06-12..06-20 | 06-16 13:30 buy 1 @ 32.00 + (70.00 + 5.533985905294664)/100 = **32.75533985905295** (spread max(0.10, 0.02·35.00)·100 = 70.00; impact 0.05·√(1/1000)·35.00·100, ADV (800+1200)/2 = 1000, sigma 0.01 floored to 0.05; fees 1.30); 06-20 20:15 sell 1 @ **10.25** (expiry, synthetic event 06-21 00:00:01) | 06-12 28.50, 06-13 31.00, 06-16 35.00, 06-17 26.00, 06-18 22.00 daily (20:15); 06-20 20:15 10.25 expiry = max(6010.25 − 6000, 0) | 06-12 0; 06-13 0; 06-16 (35.00 − 32.75533985905295)·100 − 1.30 = 223.166014094705; 06-17 (26 − 35)·100 = −900; 06-18 (22 − 26)·100 = −400; 06-20 (10.25 − 22)·100 = −1175 | (10.25 − 32.75533985905295)·100 − 1.30 = **−2251.833985905295**; costs 76.83398590529466 | yes |
| `spxw_put_pm_expiry` | short 1 PM put, frictionless, run 06-13..06-19 (the expiry row, visible 06-19 00:00:01, is streamed) | 06-16 13:30 sell 1 @ 12.00; 06-18 20:15 buy 1 @ **19.50** (expiry) | 06-13 9.50, 06-16 10.00, 06-17 15.00 daily; 06-18 19.50 expiry = max(6000 − 5980.50, 0) (SPX close, not the row's UTC-day close 19.00) | 06-13 0; 06-16 −(10 − 12)·100 = +200; 06-17 −(15 − 10)·100 = −500; 06-18 −(19.50 − 15)·100 = −450 | (12.00 − 19.50)·100 = **−750** | yes |
| `option_with_es_hedge` | long 1 PM put + long 1 ES.c.0 (both sent on the option event 06-14 00:00:01), frictionless, run 06-13..06-19 | 06-16 13:30 ES buy @ 6050 (booked 13:31:01); 06-16 13:30 option buy @ 12.00 (booked 06-17 00:00:01, stable after ES); 06-18 20:15 option sell @ 19.50 (expiry) | 06-13 13:31 ES 6062, 06-13 20:15 opt 9.50, 06-16 13:31 ES 6052, 06-16 20:15 opt 10.00, 06-17 13:31 ES 6035, 06-17 20:15 opt 15.00, 06-18 13:31 ES 6020 (run end), 06-18 20:15 opt 19.50 expiry | 06-13 0; 06-16 ES (6052 − 6050)·50 = +100, opt (10 − 12)·100 = −200 → −100; 06-17 ES (6035 − 6052)·50 = −850, opt +500 → −350; 06-18 ES (6020 − 6035)·50 = −750, opt (19.50 − 15)·100 = +450 → −300 | **−750** = option 750 + ES −1500; ES still long 1 | yes |
| `option_zero_payoff` | long 1 PM call that expires worthless, frictionless, run 06-13..06-18 (end = expiry date: the 06-18 row is not streamed, the synthetic event settles) | 06-16 13:30 buy @ 3.00; 06-18 20:15 sell @ **0.00** (expiry) | 06-13 3.20, 06-16 2.50, 06-17 1.20 daily; 06-18 0.00 expiry = max(5980.50 − 6100, 0) | 06-13 0; 06-16 (2.50 − 3.00)·100 = −50; 06-17 (1.20 − 2.50)·100 = −130; 06-18 (0 − 1.20)·100 = −120 | **−300** = the premium | yes |
| `option_missing_set` | the AM call of the first row, frictionless, `SPX.SET` has 05-16 only | 06-16 13:30 buy @ 32.00; no expiry fill | — | — | **`ExpiryError`** (no SET on 2025-06-20; no fallback) | yes |

B4 identities (`pnl_by_instrument`, `gross_by_instrument`, `costs_by_instrument` sum to `net_pnl`, `gross_pnl`,
`costs_paid`; `Σ pnl_daily + pnl_after_last_settlement = net_pnl`) and the expiry fill shape (one `order_id 0`
`expiry` fill with zero costs, one `expiry` settlement row) are asserted on the four settling scenarios.

**B6 (option twin).** `src/backtest/option_twin.py::option_leg_pnl` vs the engine on the same four scenarios: leg
totals identical (max abs diff 0.0); daily PnL max abs diff 3.1e-13 (`spx_call_am_expiry`, the costed one; 0.0 on the
frictionless three; the hedge scenario compares engine `pnl_daily` with twin option leg + the hand ES column above);
twin costs = engine `costs_paid` to 1e-12.

## Options: quote fills (INFRA-B-000008)

Code: `tests/fixtures/quote_scenarios.py` (`QUOTE_SCENARIOS`, `run_quote_scenario(name, tmp)`), tests
`tests/test_engine_quotes.py`. Under `tests/` for the same reason as the option scenarios: the fixture registers a
test-only `options_quotes_marks` TableSpec copying the shared contract (`TABLES.setdefault`; INFRA-A-000012 owns the
real one). Dates are May 2025, EDT = UTC−4: open sample 09:31 ET = 13:31 UTC, close sample 16:15 ET = 20:15 UTC,
daily-row fill stamp 09:30 ET = 13:30 UTC (an off-grid open / close row, 2025 amendment, is covered by
`test_off_grid_sample_times_amendment`). Quoted (purchased) dates: 05-16 (May SET Friday), 05-19 (entry Monday),
06-20 (June expiry date, ignored for the AM option). `index_daily` as in the option scenarios (SET 06-20 6010.25).
All PnL is `UNVALIDATED`.

Fixture rows (daily: open / high / low / close / volume; quotes: bid / ask):

* `SPXO.SPX.2025-06-20.C.6000`: 05-15 60/62/58/61/900, 05-16 62/66/61/65/1100, 05-19 64/70/63/68/1500,
  05-20 67/69/60/62/1200, 05-21 61/63/55/56/800, 06-18 20/24/18/22/3000. Quotes: 05-16 open 63.40/64.20, close
  64.60/65.40; 05-19 open 66.10/66.90, close 67.50/68.30; 06-20 open 9.80/10.60, close 9.90/10.70 (ignored).
* `SPXO.SPX.2025-06-20.C.6800` (wing): 05-15 0.20/0.25/0.15/0.20/50, 05-16 0.15/0.20/0.10/0.15/40,
  05-19 0.10/0.10/0.05/0.05/20, 05-20 0.10/0.15/0.05/0.10/30. Quotes: 05-16 open and close 0.05/0.15; 05-19 open and
  close **0.00**/0.10 (no bid).
* `ES.c.0` (hedge scenario): 05-16 13:30 5950→5952, 13:31 5952→5955; 05-19 13:30 5960→5962, 13:31 5962→5964;
  05-20 13:30 5940→5935, 13:31 5935→5930.

Hand cost numbers of the 05-19 09:31 quote buy (costs-1.2.0): mid 66.50; half spread (66.90 − 66.10)/2·100 = 40.00;
ADV (900 + 1100)/2 = 1000 (rows dated before 05-19), sigma fallback 0.01 floored at 0.05: impact
0.05·√(1/1000)·66.50·100 = 10.514573; fees 1.30; want 66.50 + (40.00 + 10.51)/100 = 67.005 > ask → **price 66.90**,
impact as `cost_as_cash`.

| scenario | book | fills (ts UTC, side, price, quote_source) | settlements (date, price, mark_source) | pnl_daily (hand) | net | match |
|---|---|---|---|---|---|---|
| `option_quote_fill_am_expiry` | buy 1 C6000 decided 05-17 00:00:01 (on the 05-16 row), real costs, run 05-15..06-20 | 05-19 13:31 buy **66.90** cbbo (spread 40.00, impact 10.514573 cash, fees 1.30); 06-20 20:15 sell **10.25** expiry | 05-15 61.00 trade_close; 05-16 65.00 cbbo; 05-19 67.90 cbbo; 05-20 62.00, 05-21 56.00, 06-18 22.00 trade_close; 06-20 10.25 payoff (06-20 samples ignored) | 05-15 0; 05-16 0; 05-19 (67.90 − 66.90)·100 − 1.30 − 10.514573 = 88.185427; 05-20 −590; 05-21 −600; 06-18 −3400; 06-20 (10.25 − 22)·100 = −1175 | (10.25 − 66.90)·100 − 1.30 − 10.514573 = **−5676.814573**; costs 51.814573 | yes |
| `option_quote_no_bid` | wing C6800, frictionless; buy decided 05-16 00:00:01, sell decided 05-17 00:00:01 | 05-16 13:31 buy **0.15** cbbo (ask); the sell meets bid 0.00 at the 05-19 open sample → waits (`n_no_bid_waits` 1) → 05-20 13:30 sell **0.10** proxy (05-20 row open) | 05-15 0.20 trade_close; 05-16 0.10 cbbo; 05-19 **0.05** cbbo (ask/2, no bid); 05-20 0.10 trade_close | 05-15 0; 05-16 (0.10 − 0.15)·100 = −5; 05-19 (0.05 − 0.10)·100 = −5; 05-20 (0.10 − 0.05)·100 = +5 | **−5**; costs 0 (frictionless) | yes |
| `option_quote_mixed_days` | C6000, real costs; buy as row 1, sell decided 05-20 00:00:01 (on the 05-19 row), run 05-15..05-22 | 05-19 13:31 buy 66.90 cbbo; 05-21 13:30 sell **61.00 − (112.00 + 0.05·√(1/1175)·56·100)/100 = 59.798315** proxy (05-20 row labelled before the decision; spread max(0.10, 0.02·56)·100 = 112.00, ADV (900+1100+1500+1200)/4 = 1175) | 05-15 61 tc; 05-16 65 cbbo; 05-19 67.90 cbbo; 05-20 62 tc; 05-21 56 tc | 05-15 0; 05-16 0; 05-19 88.185427; 05-20 −590; 05-21 (59.798315 − 62)·100 − 1.30 | (59.798315 − 66.90)·100 − 2.60 − 10.514573; spread cost cbbo 40.00, proxy 112.00 | yes |
| `option_quote_with_es_hedge` | ES.c.0 (listed first) + C6000, frictionless, both decided 05-17 00:00:01, run 05-15..05-21 | 05-19 13:30 ES buy 5960 (bar); 05-19 13:31 option buy 66.90 cbbo — both visible 05-19 13:31:01, tie → config order, ES first | option 05-15 61 tc, 05-16 65 cbbo, 05-19 67.90 cbbo, 05-20 62 tc; ES 05-16 5955, 05-19 5964, 05-20 5930 (bar) | 05-15 0; 05-16 0; 05-19 ES +200, option +100 → 300; 05-20 ES −1700, option −590 → −2290 | **−1990** = ES −1500 + option −490; both still long | yes |

B4 identities, one settlement per (instrument, New York date), the counts adding up to the fills / settlements and
the judge rule (cbbo fill = open-sample ask / bid, spread cost, cbbo mark = close mid, no trade_close mark on a
close-sample date except expiry, no proxy fill past a fillable open sample) are asserted on all four.

**B6 (quote twin).** `option_twin.option_leg_pnl_quotes` vs the engine on the four scenarios: leg totals max abs
diff 4.5e-13, daily PnL max abs diff 4.5e-13 (hedge scenario: twin option leg + the hand ES column 05-16 0, 05-19
+200, 05-20 −1700), costs and fill prices identical, quote sources identical.

## Evaluator

B6 and B11 are judge-owned (`eval/checks/b_scen.py`): B6 runs ToyFixed on `configs/backtest_toy.yaml` against the ToyFixed
twin and the judge's own replay; B11 runs the judge's six fixtures. Both are unchanged by INFRA-B-000006 (the six
player scenarios above still match their hand numbers bit-for-bit; the single-table ToyFixed numbers are unchanged).
The mixed-book coverage (`vec_vs_event_mixed`, scenario `mixed_es_vx_daily`) lives on the player side; a judge-owned
mixed fixture / mixed B6 leg is an open item for the judge.
