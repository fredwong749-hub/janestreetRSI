# VX futures calendar and continuous series (Rubric A8, A9)

Code: `src/data/futures_calendar.py`. Tests: `tests/test_futures_calendar.py`. Trial: INFRA-A-000004.

## `vx_expiry(year, month) -> date`

Final settlement date of the monthly VX future of contract month `year-month`. It is rule-based; no dates are hard-coded.

> The Wednesday that is 30 days prior to the third Friday of the calendar month immediately following the contract month. If that Friday is a Cboe holiday, use the Wednesday 30 days before the business day immediately preceding that Friday. If that Wednesday is a holiday, the final settlement date is the business day immediately preceding it.

Source: Cboe VIX futures contract specifications, https://www.cboe.com/tradable_products/vix/vix_futures/specifications/ (cited 2026-11-10; **not re-fetched this session**, no network use). The same rule is in `docs/infra/bars.md` §VX.

Business days: `exchange_calendars` XNYS through `src.etl.sessions.vx_expiry` (single implementation; Cboe holidays follow NYSE). Supported range is the session calendar range, 2005–2026 (`ValueError` outside it). `contract_month(expiry)` is the inverse.

Validation: every raw file name `~/quant/data/raw/cboe/VX_contracts/VX_<expiry>.csv` (159 contracts, 2013-01 .. 2026-03) equals `vx_expiry` of its contract month; a rule test covers 2022-03-15 (Good Friday) and months with no file.

## `continuous_series(root='VX', n=0, method, as_of=T) -> DataFrame`

Columns `[event_time, contract_id, close, settle, adj_settle]`. Input: only `Store.as_of(T, table='futures_daily')`, Cboe rows (`source` starts with `cboe`, instrument `VX.F.<expiry>`); Databento `VX.c.n` rows are not used. `splice(rows, n, method)` is the pure function underneath.

* Roll rule: on trade date D the eligible contracts are those with expiry > D, sorted by expiry; `VX.c.n` is the n-th. A contract is therefore no longer eligible on its expiry date, and days with fewer than n+1 eligible contracts are absent.
* Adjustment at each roll (contract change between consecutive rows i-1 -> i; `new = settle_i`, `old = settle_{i-1}`, i.e. the previous day's settle of the old contract):
  * `unadjusted`: `adj_settle = settle`.
  * `absolute`: add `new - old` to every earlier `adj_settle`.
  * `ratio`: multiply every earlier `adj_settle` by `new / old`.
* Missing data: vendor `0` settle is stored as null. Rows with a null settle stay in the series (null `settle`/`adj_settle`). A roll with a null `new` or `old` (or `old == 0`) applies no adjustment. 852 Cboe rows have a null settle, concentrated in 2013.
* Ratio adjustment compounds over ~150 rolls, so early `adj_settle` values are far from the raw price scale (sum 1.14e8 over 3,145 rows). This is the specified definition, not a bug.
* Default store: `$EVAL_WS/data/canonical` if set, else the repo's `data/canonical`; pass `store=` to override.

Tests: a 3-contract synthetic fixture with hand-computed splices for all three methods (two rolls), `n=1`, a null-settle roll, and a cross-check against an independent loop implementation on real rows.

## A9 (contract universe PIT)

`tests/test_futures_calendar.py::test_contract_universe_pit_complete_at_40_random_dates` samples 40 trade dates and checks that `as_of(T=D 23:00 UTC, None, [], table='futures_daily')` contains every contract whose first Cboe row is at least 2 days before T and whose expiry is after D. Ingest is untouched.


---

# ES quarterly calendar, dated contracts and the point-in-time universe (INFRA-A-000006)

Code: `src/data/futures_calendar.py` (ES section), `src/etl/sessions.py` (`es_quarterly_expiry`, `es_previous_expiry`,
`es_next_expiry`, `es_expiries`, `es_front_window`, `es_symbol_expiry`). Tests: `tests/test_es_dated.py`.

## Calendar

| function | rule |
|---|---|
| `es_expiry(year, month)` | ES expiry = final settlement day of the quarterly contract (3, 6, 9, 12): the third Friday, or the preceding NYSE business day if that Friday is a holiday. Source: CME E-mini S&P 500 contract specifications (termination of trading), https://www.cmegroup.com/markets/equities/sp/e-mini-sandp500.contractSpecs.html . Rule-based (`sessions.es_quarterly_expiry`); `es_contract_month` is the inverse; `es_expiry_calendar(start, end)` lists them. **Verified against the vendor file: every one of the 61 contracts expired by the cutoff has its last daily row exactly on this date** (`test_read_es_fut_daily_raw`). |
| `es_last_trading_day(id)` | the expiry day: trading in the expiring contract terminates at the 09:30 ET cash open, when the final settlement price (the S&P 500 Special Opening Quotation) is computed. `es_soq_time(id)` is that instant in UTC (DST-aware). |
| `es_final_trade(id, as_of=T)` | the last 1-minute bar of the contract labelled before the SOQ on the expiry day, read through `Store.as_of(T, [id], ..., table='bars_1m')`: `{contract_id, expiry, soq_time, last_bar_time, close, volume}`; `None` if nothing is visible at `T`. On every expired contract the close equals the `futures_daily` UTC-day bar of the expiry date (that bar ends at the SOQ). It is the last **trade**, not the exchange SOQ value: that is `es_final_settlement`. |
| `es_final_settlement(expiry, as_of=None, store=None)` | **the exchange final settlement price** of the ES contract expiring on `expiry` (a `date`, an ISO string or an `ES.F.<expiry>` id): the S&P 500 Special Opening Quotation, published by Cboe as the SPX SET of that date and stored as `index_daily` instrument `SPX.SET` (INFRA-A-000009, `docs/infra/store.md`). Read through `Store.as_of(as_of, ['SPX.SET'], ['close', 'event'], table='index_daily')`; `as_of` defaults to the next UTC midnight after the expiry date (the row is ASSUMED visible from 10:30 ET on the expiration date, so `as_of='<expiry> 14:29Z'` in summer returns `None`). Returns a float, `None` when no row is visible (expiry after the data set, or `as_of` too early), `ValueError` for a date that is not an ES final settlement date or when several distinct values are visible. On the public layer every one of the 61 contracts expired by the cutoff has a SET, within 2% of `es_final_trade`'s close (`tests/test_spx_set.py`). |
| `es_vendor_front_contract(day)` | the contract Databento's calendar-rolled `ES.c.0` holds on New-York date `day`: the earliest expiry **on or after** `day` (the expiring contract is kept through its expiry Friday; the roll takes effect on the next trade date). Verified on all 3,797 ES.c.0 trade dates (`recon`, below). |
| `es_front_window(id)` | `[previous expiry, expiry)`: the dates on which the contract is the RTH-expected contract (A5 rule, `docs/infra/bars.md`). |
| `es_symbol_contract(symbol, date)` | CME outright symbol -> `ES.F.<expiry>` (month code + single year digit resolved against the date; spreads raise). |
| `universe(root, as_of=T)` | point-in-time contract universe for `root` in `{'ES', 'VX'}`: every `<root>.F.<expiry>` with at least one `futures_daily` row visible at `T` (listed and traded by then) and expiry after the New-York date of `T`. A contract is out of the universe on its expiry date (same convention as A9's VX rule and the `splice` roll rule); its rows stay readable. |

`expiry_of` now accepts both `VX.F.<expiry>` and `ES.F.<expiry>`. `continuous_series` is unchanged (VX only): the ES
daily rows carry no settlement, and the ES continuous series the project uses is the vendor's `ES.c.0`, which the
reconciliation below ties to the dated table.

## ES.c.0 vs the dated table (A10 third pair)

`src/validate/recon.py::reconcile_es_dated`: on every New-York date the contract `ES.c.0` holds (its `contract_id`)
must be `es_vendor_front_contract(date)`, and every `ES.c.0` bar must equal, to the tick (0.25), the bar of that dated
contract with the same label; a bar present on one side only is a break (`missing_in_dated` / `missing_in_c0`), a
wrong contract is a `roll_calendar` break. Result on this snapshot: 65 contracts, 4,673 New-York dates with bars (3,797 trade dates plus
Sunday evenings), **5,209,544 bars compared, 0 breaks** (every ES.c.0 bar is byte-equal in close and volume to the dated bar). The 120 dated bars of Sunday
2010-06-06 22:00-23:59 UTC precede the first ES.c.0 bar (the ES.c.0 pull starts 2010-06-07 00:00 UTC) and are
reported as `secondary_bars_outside_primary_window`, not compared.
