# Event-driven backtest engine (Rubric B1–B4, B12, B13; groundwork B6, B11)

Task INFRA-B-000001 (rolls: INFRA-B-000004; expiry: INFRA-B-000005; multi-table books: INFRA-B-000006; SPX index options: INFRA-B-000007; quote fills: INFRA-B-000008). Code: `src/backtest/{event_driven,fills,accounting,strategy_api}.py`, cost model `src/backtest/costs.py` (INFRA-B-000002, `configs/costs.yaml`, costs-1.2.0 since INFRA-B-000008 (1.1.0 since INFRA-B-000007, 1.0.0 before; ES/VX blocks unchanged); `src/backtest/costs_stub.py` is a test double selected by `kind: stub`), toy strategies `src/strategies/toy_fixed/` (single table) and `src/strategies/toy_mixed/` (ES 1-minute + VX daily, a test toy). Tests: `tests/test_engine_*.py`. Configs: `configs/backtest_toy.yaml`, `configs/backtest_toy_mixed.yaml`.

## Run it

```sh
uv run python -m src.backtest.event_driven --strategy toy_fixed --config configs/backtest_toy.yaml --seed 1 --out <dir>
#   [--snapshot <id>]                  default: newest manifest of the store
#   [--stop-after K --checkpoint F]    stop after K events, write a checkpoint
#   [--resume --checkpoint F]          continue from it (same config/snapshot/seed required)
```

`<dir>` receives `fills|pnl_daily|positions|orders|settlements.parquet` (uncompressed) and `summary.json` (digest, config_hash, snapshot_id, seed, engine_version, stats, wall time). `--strategy X` imports `src.strategies.X` and calls its `STRATEGY()`. From Python:

```python
from src.backtest.event_driven import run          # run(strategy, snapshot_id, config, seed, *, store=None, stop_after=None, resume=None)
res = run(strategy, snapshot_id, config_dict_or_yaml_path, seed)   # -> Result  (or Checkpoint when stop_after is set)
res.digest()   # sha256 of canonical parquet bytes (fills, then pnl_daily)
```

The store is `Store(config.store_root)` if given, else `$EVAL_WS/data/canonical`, else the repo's `data/canonical`. `snapshot_id` must be a manifest id of that store (`Store.snapshots()`), unless `allow_unregistered_snapshot: true` (tests).

## Strategy API (B3)

`ctx.submit` takes an `Order` or a mapping of its fields (`instrument`, `side`, `qty`, `type`, `limit_price`, `ttl_bars`, `tag`); unknown keys raise `TypeError`. A `store_root`/`canonical_root` override moves where data is read; snapshot ids resolve against that root's sibling `snapshots/` if it has manifests, else against the workspace registry. Result writes and the cost-config read carry `# judge:allow <reason>` (the marker the judge's B3 scan honours); the player's own scan caps these at 10.

```python
class MyStrategy:
    def on_start(self, seed, config): ...      # optional
    def on_bar(self, ctx): ...                 # required; picklable object, deterministic
```

`ctx` has exactly: `ctx.now` (UTC, = the event's `available_ts`), `ctx.as_of(instruments, fields, table=None, lookback=None)`, `ctx.instruments(table, prefix=None)` (INFRA-B-000014, below), `ctx.position(instrument)`, `ctx.submit(Order)`, `ctx.cancel(order_id)`. It is a `__slots__` object holding only closures: no Store, no path, no frame of bars, no future bar. `ctx.as_of(...)` without `lookback` is literally `Store.as_of(ctx.now, ...)`. With `lookback` it returns the same rows (`event_time >= now - lookback`) from a point-in-time window of one `Store.as_of(T_end)` fetch made by the engine (`available_ts <= now`, `event_time <= now`): a full-history `as_of` copy costs ~0.3 s on 5 M ES rows, a window costs ~1 ms. `tests/test_engine_lookahead.py` asserts both paths return identical frames at every event. If a table holds late corrections/restatements the window path is switched off automatically (falls back to the store); a *streamed* instrument with restated bars is refused. `lookback` is limited to `history_days` (default 10) before `start`.

**Instrument listing (INFRA-B-000014).** `ctx.instruments(table, prefix=None) -> list[str]` is the sorted ids of `table` (any table the Store holds, streamed or not) that start with `prefix` **and have at least one row visible at `ctx.now`** (`available_ts <= now`; the Store's own rule `max(event_time, available_ts, valid_from, knowledge_from) <= now`): exactly the ids for which `ctx.as_of(ids, ..., table=table)` could return a row now. An id whose rows are all available after `now` is absent; no dates, rows or fields are returned (`prefix=None` or `""` lists every id; a table the Store does not hold raises `ValueError`). It is point in time by construction: the engine builds a per-(table, id) **first-visible** index once per table per run (on the first call, from the Store's own slices through its loader, never a raw read and never per call) and compares it with the clock at every call. Once an id is listed it stays listed (its first row stays visible; a row closed later by `valid_to` / `knowledge_to` is a correction, whose replacement is visible), so the listing is monotone in `now`. Why not a bare listing: the undated listing of an expiry's strikes grows as the index moves, so a raw listing read at T would reveal strikes added after T; the PIT form hands the strategy nothing it could not learn from `ctx.as_of` (docs/decisions/2026-11-22-l2-module-review.md §2 (v)). Cost: the table's load — `options_eod` (728,928 ids, 35 M rows) ≈ 25 s and ≈ 5.5 GB peak RSS through the slice cache, `bars_1m` ≈ 3 s, synthetic test stores milliseconds — paid once per table per run; for a run on a **registered** snapshot the index is cached under `$HARNESS_CTX_INDEX_DIR` (default `$XDG_CACHE_HOME` or `~/.cache`, then `quant-vol-rsi/ctx_instruments/<snapshot_id>/<table>.<n_ids>.v1.pkl`, written atomically, keyed by the table's id count, re-read in well under a second; an unreadable or unwritable cache only costs the rebuild; an unregistered snapshot never writes). The index lives in the engine's closure, not in the checkpoint: a resumed run rebuilds or re-reads it, and a strategy keeping the returned lists stays picklable. A strategy must not call the Store (B3): the listing is the engine's. Tests `tests/test_engine_ctx_instruments.py` (PIT clock on a synthetic table, prefix, ValueError, future rows appended after a run change nothing before their `available_ts`, equality with `Store.as_of` at every event on an instrument-partitioned and a series-partitioned table, Context shape, checkpoint/resume, the cache). The judge's D13 look-ahead probe and B3 scan are unchanged: nothing new is read by the strategy.

`Order(instrument, side, qty, type='market'|'limit', limit_price=None, ttl_bars=1, tag='')`. `ctx.submit` returns an order id even when the order is rejected (see `orders.status/reason`). Strategies cannot see orders in flight; keep your own target (see `toy_fixed`).

## Multi-table books (INFRA-B-000006)

One strategy can hold instruments that live in different tables and bar sizes in one book, e.g. `ES.c.0` from `bars_1m` (60 s) with `VX.F.<expiry>` / `VX.c.0` from `futures_daily` (86 400 s). Config schema:

```yaml
instruments:
  - ES.c.0                                                   # a name: the run-level table / bar_seconds apply
  - {name: VX.F.2024-11-20, table: futures_daily, bar_seconds: 86400}
  - {name: VX.c.0, table: futures_daily, bar_seconds: 86400, source: databento.xcbf.vx_ohlcv_1d.pub105,
     session: {tz: America/Chicago, open: "08:30", settle: "15:00"}}   # session: optional, daily rows only
table: bars_1m          # run-level defaults (unchanged meaning)
bar_seconds: 60
```

Entry keys: `name` (or `instrument`), `table`, `bar_seconds`, `source` (exact value of the store's `source` column; a streamed instrument must have ONE print per bar, so a table that carries several feeds per date — Databento `VX.c.0` daily has `pub105` and `pub106` — needs it, otherwise `ConfigError`), `session` (keys `tz`, `open`, `settle`, local wall-clock `HH:MM`; defaults by root: VX and ES `America/Chicago` 08:30 / 15:00, anything else `America/New_York` 09:30 / 16:00). A bare `{name: X}` is the name `X` (same config hash); unknown keys, duplicate names, `bar_seconds <= 0` or a bad time are `ConfigError`. `instrument_names(cfg)` / `instrument_spec(cfg, name)` (`event_driven.py`) resolve the entries; `Result.stats['instruments']` records the resolved specs. The order of the entries is the tie-break order of the clock (below).

**Daily rows** (`bar_seconds >= 86400`; the store's daily tables carry `event_time` = trade date 00:00 UTC, `session_phase` `rth`): one row is one whole session.

* **Clock.** The row is processed at its `available_ts` like any bar (Cboe `VX.F.*`: next calendar day 08:00 America/Chicago, ASSUMED; Databento `VX.c.*`: same day 16:01 CT). Its trade date is its UTC date (ADV / sigma bookkeeping, expiry detection).
* **Eligibility.** Unchanged, in the instrument's own bars: an order submitted at clock `t` is eligible from the first row with `event_time >= t + (L-1) * 86400 s`. Since a row is labelled at 00:00 UTC of its date, a decision made at any time of date D (from a 1-minute event or from a daily event) is eligible from the row of **D+1**, never from D's own row (which was already trading); with `latency_bars: 2` from D+2.
* **Fill.** At the eligible row's `open` (market; limit rules as usual against the row's `[low, high]`), costed through the cost model in the `rth_open` bucket, booked when the row is processed; fill `ts` = the session open of the row's trade date (`session.open`, default 08:30 CT), `order_ts` = the clock of the decision. So `ts > order_ts` always holds, but a daily fill is *booked* after intraday fills with a later `ts` (a Cboe row of D+1 is processed on D+2); `fills` and `settlements` are therefore returned in `ts` order (stable), not in booking order.
* **Settlement.** The row settles on itself: variation margin at `settle` when the row carries one (Cboe VX: the exchange settlement value), else at `close`; `ts` = the session settle time of the trade date (`session.settle`, default 15:00 CT), `settlements.kind` `daily`, position carried (marked) at that price; `last_rth_close` of the instrument (sigma) is the settlement price. A row with position 0 still writes a settlement row (so `pnl_daily` has the date with 0.0, as the 1-minute path does). The expiry row of a dated contract is not settled daily: the final settlement (**Expiry**) replaces it, with `ts` = the session settle time of the expiry date.
* **Rolls** (`VX.c.0` daily, contract change while a position is open): close leg at the outgoing row's `close` with `ts` = its session settle time (quoted in the `rth_close` bucket), open leg at the incoming row's `open` with `ts` = its session open; everything else as in **Rolls**.
* **Order gate.** An order for an instrument none of whose rows is visible yet is rejected `no_bars_yet` (so a VX order on the first morning of a run needs a VX row from before `start`: `history_days` covers it only for `ctx.as_of`, the stream starts at `start`).
* **Databento UTC-day rows** (`VX.c.n`): the vendor buckets by UTC day, so Sunday evenings are rows of their own and settle (at their close) on the Sunday date; `pnl_daily` then carries Sunday entries. Cboe per-contract rows are trade dates. Prefer `VX.F.<expiry>` for a dated book; `VX.c.0` daily is usable with `source`.

**Worked example** (scenario `mixed_es_vx_daily`, `docs/infra/scenarios.md`): ES bar 11-18 09:30 ET is visible 14:31:01 UTC and the strategy buys 1 `VX.F.2024-11-20`. The first VX row labelled ≥ 11-18 14:31:01 is the 11-19 row (label 11-19 00:00 UTC). It becomes visible 11-20 14:00 UTC (08:00 CST) and the order fills then at its open 16.50 with `ts` 11-19 14:30 UTC (08:30 CST); the row settles at its `settle` 16.70 with `ts` 11-19 21:00 UTC: VM = (16.70 − 16.50) × 1000 = 200 in `pnl_daily[2024-11-19]`. On that same VX event (clock 11-20 14:00 UTC) the strategy buys 1 ES: eligible from the first ES bar labelled ≥ 14:00 UTC, the 09:30 ET bar (14:30 UTC) → fills at 5950 with `ts` 14:30, booked at 14:31:01. The 11-20 VX row is the expiry row: a sell sent on it expires `contract_expired`, the final settlement sells 1 at the SOQ 17.00 with `ts` 11-20 21:00 UTC (VM 300), while ES stays long and settles 5955 the same date: `pnl_daily[2024-11-20]` = 550.

**pnl_daily** of a mixed book is the sum, by New York date of the settlement instant, of the per-settlement changes of the settled pnl (`vm_account − fees`) of every instrument (a date with one settlement is exactly the old cumulative difference, so single-table results are unchanged); `settlements` carries the instrument and kind of every row. **B4 identities** of the mixed book: `stats.pnl_by_instrument` (`−Σ side·qty·price·pv − Σ (fees + cost_as_cash) + pos·mark·pv` per instrument from the fills frame), `gross_by_instrument` and `costs_by_instrument` (`Σ half_spread + impact + fees` of the instrument's fills) sum to `net_pnl`, `gross_pnl` and `costs_paid`; `Account.check()` and `verify_against_fills` run across instruments as before. `ctx.as_of(..., lookback=...)` with `table=None` answers from the instrument's own streamed table (pass `table=` for anything else). Checkpoints and `Result.digest()` cover the mixed stream (tests at several K). `ENGINE_VERSION` 1.1.0 (1.2.0 since INFRA-B-000007, **Options**).

## Event ordering

One event per bar, sorted by `(available_ts, instrument order in config, event_time)`. A bar with open label `t` becomes visible at its `available_ts` (ES/SPX: `t + 61 s`, ASSUMED vendor delay, see `store.md`; daily rows: see **Multi-table books**). For each event, in this order:

1. `ctx.now := available_ts`.
2. Settlement: if the instrument's previous bar was `rth` and this one is not (or the gap is > 12 h), book variation margin at the last RTH close (settlement proxy).
3. Fills for orders that are eligible, executed against THIS bar.
4. Mark at the bar close; append positions / cash / equity rows.
5. `strategy.on_bar(ctx)` if the bar's phase is in `strategy_phases` (default `rth`).
6. Expiry: if this is the last bar of a dated contract on its expiry date, final cash settlement (see **Expiry**).

**Eligibility / latency.** An order submitted at clock `t` is eligible from the first bar of its instrument with `event_time >= t + (max(latency_bars, 1) - 1) * bar_seconds`. `latency_bars >= 0` (`fill.latency_bars`; a top-level `latency_bars` key is accepted as an alias, as is `canonical_root` for `store_root`; default 1; 0 means no extra latency and gives the same earliest fill as 1 — there is never a fill on the signal bar or on a bar that opened before the signal was visible; negative is a config error; `stats.effective_latency_bars` records what was applied). So a signal on bar `k` (visible at `t_k + 61 s`) can never fill on bar `k` and not on bar `k+1` either (that bar opened 1 s before the signal was visible): the earliest fill is the open of bar `k+2` (default). Latency is a timing parameter; there is no bp constant. Fills carry `ts` (bar open = execution time) and `order_ts` (= `signal_ts`, clock at submission); `ts > order_ts` always.

## Fill rules (`fills.py`)

* **Market**: `open + side * (half_spread + impact) / (qty * point_value)` per unit, from `CostModel.quote(order, bar, session_phase, adv, sigma=sigma)`. `sigma` is the daily log-return vol of the last `sigma.days` (20) RTH closes before the fill date (causal; `sigma.fallback` 0.01 until `sigma.min_days` + 1 closes exist). The impact in the price is `fill.impact` (`sqrt_Y1` default = scoring gate, `sqrt_Y05`, `almgren`); all three are recorded on every fill, plus `fees` (cash) and `total_expensive`. Money fields of `CostBreakdown` are **USD for the whole order** (the interface the engine assumes; see open questions in the worker report). The fill price is then clipped to the fill bar's `[low, high]` (and to the limit for marketable limits): a fill is always at a price the bar traded at. Any half spread + impact that does not fit inside the price is booked as cash in the fill's `cost_as_cash` column (with `fees`), so the total cost is unchanged.
* **Limit** (conservative): buy limit `L` is marketable if `open <= L` (fills at `min(open + costs, L)`); otherwise it fills passively at `L` only if the bar trades strictly through it (`low < L`; touching is not a fill). Passive fills pay fees only. Sell is mirrored. A limit order stays live `ttl_bars` eligible bars, then expires.
* **Participation cap**: `qty > floor(cap * ADV)` → `on_cap: reject` (default) rejects the order, `split` fills `floor(cap*ADV)` per bar and carries the rest. ADV = mean RTH volume of the previous `adv.days` New York dates (causal), `adv.fallback` until one day of history exists. In frictionless mode there is no cost model and so no cap.
* **Non-tradable** bars (`session_phase` not in `tradable_phases`, default `rth`): orders wait; after `max_wait_bars` they expire.
* **No tradable print**: indices (SPX, VIX) are rejected; a generic option id (`OPT.*`, `SPX.C.*`) can only fill when the bar carries `bid`/`ask`, at bid (sell) / ask (buy); never a mid. SPX index options from `options_daily` (`SPXO.*`) are trade prints and fill like a daily future, see **Options**.
* **Costs = 0** only with `frictionless: true` (stamps `Result.stats['frictionless'] = True`); otherwise a zero-cost quote raises `CostError`.
* **Risk** (at submission): `risk.max_order_qty`, `risk.max_abs_position` (int, or `{instrument: n, default: n}`) counting orders in flight.

## Accounting and invariants (`accounting.py`)

Futures with point values (ES $50, VX $1000; `config.point_value` overrides). Full-notional cash: `cash_t = cash_0 - Σ side·qty·price·pv - Σ fees` (slippage is inside the price). After EVERY fill and settlement `Account.check()` verifies:

1. `Σ fills.qty by instrument == position` (against an independent ledger);
2. `cash_t == cash_0 - Σ notional - Σ fees`;
3. `pnl_total == (cash - cash_0) + Σ pos·mark·pv`, and equals both the average-cost decomposition (`realized + unrealized - fees`) and the variation-margin decomposition (`vm_account + Σ pos·(mark - lot_ref)·pv - fees`).

`run` additionally recomputes (1) and (2) from the final fills frame (`verify_against_fills`). Variation margin: `lot_ref` is the price at which a position is carried in the margin account (fill price, reset to the settlement price by the daily settlement); closing fills realise their VM leg immediately. Settlement proxy = last RTH bar close of the session (`settlements.parquet`). A held contract roll is two fills, see **Rolls**.

## Rolls

A continuous series (`ES.c.0`, `VX.c.0`) is unadjusted: at the vendor's calendar roll the `contract_id` of the bars changes and the price jumps by the calendar spread. A position in the continuous instrument is a position in the outgoing contract until the roll and in the incoming contract after it, so the jump is never PnL. Rule, applied at the first bar of the instrument whose `contract_id` differs from the previous bar's while the position `p != 0` (before that bar's order fills, after its settlement check):

1. **Close leg**: `|p|` contracts against the position, at the outgoing contract's *last tradable print* = the close of the previous bar of this instrument when its `session_phase` is tradable (not in `costs.NON_TRADABLE`), else the close of the outgoing contract's last bar whose phase is not in `NON_TRADABLE` (same `contract_id`). INFRA-B-000012: Databento `ES.c.0` holds the expiring contract's 08:30 CT SOQ final-settlement print on **2018-06-15** and **2023-06-16** (phase `closed`, volume 6 / 1, docs/infra/bars.md "ES_c0 only"); that print stays a mark / settlement input and is never filled. The leg is costed by the fill model against the priced bar: price moved against the trader by half spread + impact, clipped to that bar's `[low, high]`, remainder booked as `cost_as_cash`, plus fees. Fill `ts` = end of that bar (`event_time + bar_seconds`) when it is the outgoing contract's last print; otherwise the last second of the bar the leg is priced on (`event_time + bar_seconds − 1 s`, so `ts.floor('min')` is the priced bar and never the settlement print's label); `contract_id` = the outgoing contract. No tradable print of the outgoing contract in the run raises `RollError` (never carried silently).
2. **Open leg**: the same signed `|p|` in the incoming contract at its *first print* = the open of the current bar, costed the same way against the current bar; `ts` = the bar's `event_time`, `contract_id` = the incoming contract.

Both legs carry `order_id 0` (they are not orders and do not appear in `orders`), `liquidity 'roll'`, `tag 'roll'`, `signal_ts = order_ts` = the `event_time` of the bar the close leg is priced on (the outgoing contract's last bar; its last tradable bar after a settlement print, with the close leg's `ts` the last second of that bar, so `ts > order_ts` holds for every fill); they count in `n_fills`, `turnover`, `costs_paid` and `fees`, and `stats['n_roll_held']` counts the rolls. The close leg realises the variation margin of the outgoing contract (`vm_account`, so it lands in that date's `pnl_daily`), the open leg re-bases `lot_ref`/`avg` to the incoming print. `Account.check()` runs after each leg, so Σ fills = position (the legs net to zero) and the cash identity hold across the roll. No settlement row is written for a roll; the daily settlement rule is unchanged.

* **Frictionless** (`frictionless: true`): both legs at the raw prints, zero spread / impact / fees. Then PnL across the roll is exactly `p · (last_print_old − entry) · pv + p · (mark − first_print_new) · pv`.
* **Participation cap**: a leg larger than `floor(cap · ADV)` is booked in cap-sized fills at the same print (like `on_cap: split`); if even one contract exceeds the cap the real cost model raises `ParticipationCapExceeded` (a roll can not be rejected). ADV and sigma are the same causal values an order filling on that bar would get.
* **Gap at the boundary**: the roll is detected only when the incoming contract prints, so if its first bar comes days after the outgoing contract's last bar the position is carried (and marked, and settled) at the outgoing contract's last print until then; the close leg is still at that last (tradable) print. Each leg is quoted by the cost model in the `session_phase` of the bar it is priced on; a non-tradable last print of the outgoing contract (`costs.NON_TRADABLE`: `closed` / `halt` / `post_close` / `pre_open`) is skipped for its last tradable print by rule 1 (INFRA-B-000012), so the close leg never raises `NonTradablePhase`. The incoming contract's first print is a session open on vendor rolls and is costed as is.
* **Interleaved contracts**: every `contract_id` change of the stream with a position open is a roll (an old contract printing again after the new one started would roll back). Databento `c.0` rolls once per calendar roll.
* A strategy that goes flat before the roll never sees one (`ToyFixed`: the 2024 B6 numbers are unchanged).

## Expiry

Only an explicit dated contract expires: `VX.F.<expiry>` and `ES.F.<expiry>` (`expiry_date()` in `event_driven.py`; the date in the id is validated against the calendar rule, `futures_calendar.vx_expiry` through `contract_month` for VX and `sessions.es_quarterly_expiry` for ES, else `ConfigError`). A continuous series (`.c.N`) never expires: its vendor roll happens before the front contract's expiry and is handled by **Rolls**; indices are untouched; SPX index options `SPXO.*` expire by the rule below with the payoff and source rules of **Options**. Rule, applied as the last step of the contract's **last bar on or before its expiry date** (after that bar's fills, mark, record and `on_bar`), and only when the run's `end` is on or after the expiry date (a run that ends earlier carries the position, marked at the last print, because the contract has not expired yet):

1. Pending orders in the contract get status `expired`, reason `contract_expired`; any later `ctx.submit` for it is rejected with the same reason (bars printed after the expiry date are a data error and carry no position).
2. If the position `p` is 0, nothing else happens (no settle price is read, no settlement row).
3. Otherwise the **final settlement price** is read and the position is cash-settled by one **settlement fill**: `|p|` contracts against the position at that price, `order_id 0`, `liquidity 'expiry'`, `tag 'expiry'`, zero half spread / impact / fees / `cost_as_cash` (no expiry fee exists in `configs/costs.yaml` today; if one is added it belongs here), `ts` = the end of the last bar (`event_time + bar_seconds`), `signal_ts = order_ts` = that bar's label, `contract_id` = the bar's. It counts in `n_fills` and `turnover`, not in `costs_paid`. The closing fill realises the variation margin of the contract (`vm_account`), so it lands in the expiry date's `pnl_daily`; a `settlements` row of `kind 'expiry'` (`settle_price`, `variation_margin` = `p · (settle − lot_ref) · pv`, `position 0`) is written and an extra `positions` row (position 0, mark = settle price, cash after settlement) is recorded; `stats['n_expiry_settled']` counts the settlements. No daily settlement follows the final one.

**Final settlement price.** Read from the engine's own `Store.as_of(T_end, instrument, table=...)` fetches (the ones every table goes through), by root:

* **VX**: the `futures_daily` row of the contract whose `event_time` date is the expiry date, field `settle`: the Cboe per-contract file's last row (`VX.F.<expiry>`, trade date = expiry date) carries the final settlement value (VIX SOQ) in `settle`.
* **ES** (INFRA-A-000009): the exchange settles the expiring contract at the S&P 500 Special Opening Quotation, which Cboe publishes as the SPX **SET** of that date. The store holds it as `index_daily` instrument `SPX.SET` (one flat row per expiration date, value in `close`, label `event` = `SPX_SET_QUARTERLY` on the ES dates; `docs/infra/store.md`), so the final settlement price is the `SPX.SET` `close` whose `event_time` date is the expiry date (`futures_calendar.es_final_settlement` reads the same row for A8). When the store has **no** `SPX.SET` row on that date (a store built without the Cboe settlement file, or a synthetic test store) the engine falls back to the contract's own expiry-date `futures_daily` `settle` and logs a warning (`logging` logger `src.backtest.event_driven`: `<contract>: no SPX.SET value on <date> ...documented substitute`). The substitute is the UTC-day bar's last price and is **not** the exchange settlement; a run that logged it is not settled at the SOQ.

**Missing price**: no SET row (ES) or no `futures_daily` row (VX / ES substitute) on the expiry date, a null value, or more than one distinct value on that date (several SET rows, or several settle rows) raises `ExpiryError` (the run fails; a position is never carried silently past expiry). Causality: the price row's `available_ts` is later than the contract's last bar (Cboe VX rows: ASSUMED next day 13:00 UTC; `SPX.SET`: ASSUMED 10:30 ET on the expiration date, an hour after the 09:30 ET SOQ that ends trading in the ES contract), so the settlement is booked at a time when a live account would not yet know the exact value; no decision can depend on it (the contract has no further bars, `ctx` exposes neither cash nor PnL, and `ctx.as_of` releases the row only at its `available_ts`), and this way the PnL lands on the expiry date rather than a day late. The daily settlement rule is unchanged for every other instrument.

* **Flat before expiry**: nothing happens (no `futures_daily` / `SPX.SET` row needed). `ToyFixed` trades `ES.c.0` only: the 2024 B6 numbers are unchanged.
* **Gap at the end**: if the contract's last bar in the window is before the expiry date (no bars on the expiry date itself), the settlement is booked after that last bar, with that bar's end as `ts` (its date receives the PnL).

## Options (INFRA-B-000007)

European, cash-settled SPX index options from the `options_daily` table (INFRA-A-000011; one row per contract and UTC
date with a trade: open/high/low/close/volume + `option_root`, `expiry_date`, `cp_flag`, `strike`, `days_to_expiry`;
`event_time` = UTC date 00:00, `available_ts` = next UTC day 00:00:01, ASSUMED). Code: `src/backtest/options.py`
(ids, payoff), `event_driven.py`, `fills.py`, `costs.py`; twin `src/backtest/option_twin.py`; tests
`tests/test_engine_options.py`, fixtures `tests/fixtures/options_scenarios.py` (which registers a test-only
`options_daily` TableSpec mirroring the shared contract with `TABLES.setdefault`; INFRA-A-000011 owns the real one).

```yaml
instruments:
  - {name: SPXO.SPX.2025-06-20.C.5000, table: options_daily, bar_seconds: 86400}   # AM-settled monthly
  - {name: SPXO.SPXW.2025-06-18.P.5900, table: options_daily, bar_seconds: 86400}  # PM-settled
  - ES.c.0                                                                          # optional hedge leg, 1-minute
```

* **Ids.** `SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>`, root `SPX` (AM, third Friday) or `SPXW` (PM), strike in index
  points printed as the shortest decimal (`5000`, `5002.5`; `5000.0`, `05000`, `5e3` are not ids). A malformed `SPXO.*`
  id (bad root / flag / date / strike) is a `ConfigError` at `load_config`. Root `SPXO`: point value 100
  (`accounting.POINT_VALUE`), session defaults `America/New_York` open 09:30, settle 16:15 (Cboe SPX options close),
  kind `index_option` (`fills.instrument_kind`). `expiry_date(id)` returns the id's date; when the stream is loaded
  every row's `expiry_date`, `option_root`, `cp_flag`, `strike` must equal the id's and `days_to_expiry` must equal
  expiry − row date, else **`ConfigError`** (a row of another contract under this id is a data error the run must not
  absorb). The table has no `session_phase` / `contract_id` (shared contract): a daily row is phase `rth`, an option is
  one contract for its life (contract id −1, never a roll).
* **Clock, eligibility, fill.** As every daily row (**Multi-table books**): processed at its `available_ts`; an order
  decided at clock `t` is eligible from the first row labelled ≥ `t + (L−1)·86400 s`. A decision taken on row D's
  event (clock D+1 00:00:01 UTC) is therefore eligible from the row of **D+2** (the D+1 row is labelled 00:00, before
  the decision); after a Friday row that is Monday's row. Fill at the eligible row's `open`, `ts` = 09:30 ET of that
  date, costed in the `rth_open` bucket.
* **What the prices are.** The row is a UTC-day aggregate of electronic trades including GTH: `open` = the first trade
  of the UTC day (for SPX/SPXW often a GTH print from ~20:15 ET the evening before, not the 09:30 ET opening print),
  `close` = the last trade of the UTC day (a curb/GTH print after 16:15 ET when there is one, otherwise the last RTH
  trade, which for an illiquid strike can be hours before the close). Neither is a Cboe settlement or a quote, and a
  16:15 ET daily settlement at the "close" is therefore an approximation whose timing error is largest for illiquid
  strikes. The engine stamps fills 09:30 ET and daily settlements 16:15 ET (nominal session times) and quotes the
  spread proxy on top of the trade print. A strike with no trade on a date has no row: the position is carried at the
  previous close and that date gets no option settlement row.
* **Daily settlement.** Every row except the expiry row settles on itself at its `close` (no `settle` column),
  `settlements.kind` `daily`, `ts` = 16:15 ET of the row date; `pnl_daily` lands on that New York date.
* **Premium / accounting rule.** The engine's full-notional cash identity is applied unchanged: a buy books
  `−qty·price·100` (the premium, paid up front) plus fees into cash, a sell receives it; the position is valued at
  `pos·mark·100`. `vm_account` for an option is the *settled mark-to-market ledger* (daily `pos·(close − lot_ref)·100`
  plus the realisation on closing fills): an exchange does not variation-margin a long option, but this ledger makes
  `pnl_daily` the settlement-to-settlement change of `vm_account − fees` exactly as for futures, and `Account.check()`
  (cash, average-cost and VM decompositions) holds after every event. `pnl_by_instrument` uses the same formula
  (`−Σ side·qty·price·pv − Σ (fees + cost_as_cash) + pos·mark·pv`). Held to expiry a long option nets
  `(payoff − premium)·qty·100 − costs`, a short `(premium − payoff)·qty·100 − costs`. No margin, financing or exercise
  modelling (European, cash-settled). The final settlement fill may be at price **0** (worthless expiry):
  `Account.apply_fill` accepts `price >= 0` (negative / NaN still raise).
* **Expiry.** At the last row on or before `expiry_date`, when the run's `end` is on or after it (step 6, as futures):
  pending orders expire `contract_expired`, later submits are rejected, and an open position is cash-settled by one
  settlement fill at the **payoff** `max(SET − K, 0)` (call) / `max(K − SET, 0)` (put): `order_id 0`, `liquidity` /
  `tag` `expiry`, zero half spread / impact / fees / `cost_as_cash`, `ts` = 16:15 ET of the expiry date, `settlements`
  row `kind 'expiry'` with `settle_price` = the payoff (not the index level), counted in `n_expiry_settled`. A zero
  payoff still writes the fill (price 0) and the settlement row and closes the position. Settlement value, read from
  the engine's `Store.as_of(T_end)` fetch of `index_daily`, by root:
  * `SPX` (AM-settled): the `SPX.SET` `close` whose `event_time` date is the expiry date (the row ES uses);
  * `SPXW` (PM-settled): the official SPX close of the expiry date = `index_daily` instrument `SPX`, field `close`.

  **No fallback for options**: no row, a null, a non-positive or more than one distinct value raises `ExpiryError`
  (unlike the logged ES substitute). **Open item**: today's store has **no `index_daily` `SPX` instrument** (SPX is
  only in `bars_1m`), so an SPXW position held to expiry raises `ExpiryError` on real data until a daily SPX close
  series is stored (or the coordinator rules another source); SPX (AM) options settle from the existing `SPX.SET`
  rows. Pre-2015 SPX standard expirations were listed on the Saturday after the third Friday; such an id would find no
  SET row on its date and raise (out of the 2020+ sample).
  * **Synthetic expiry event** (options only): an AM-settled SPX option stops trading the business day before expiry,
    and any strike may simply not trade on its last days, so the last row is often *before* the expiry date. The
    futures rule (settle right after that last row, **Expiry** 'Gap at the end') would book the payoff days early and
    show the strategy a zero position before expiry. For an option the engine instead adds one clock event at the
    time the expiry date's row would have been processed (expiry 00:00 UTC + the contract's row delay = next day
    00:00:01 UTC): the position is carried at the last close until then; the event runs step 6 only (no fill, mark or
    `on_bar`; `n_bars` counts it). The same event settles a run whose `end` is the expiry date itself (the expiry-date
    row becomes visible the next day and is not streamed): the result equals a longer run that streams the row
    (`test_end_on_expiry_date_equals_end_after`). Futures keep their rule.
  * Causality: the settlement value (SET ASSUMED 10:30 ET, SPX close after 16:00 ET of the expiry date) is visible
    before the event is processed (00:00:01 UTC the next day), and no decision can depend on it.
* **Costs** (`configs/costs.yaml` **costs-1.1.0**, block `SPXO`, `match: ["SPXO."]`; the ES and VX blocks are
  byte-identical to costs-1.0.0, so every ES / VX cost is unchanged, but `config_hash` changes with the file).
  `ohlcv-1d` has no bid/ask (R-Options-001 §4), so the half spread is a PROXY, ASSUMED and uncalibrated:
  `half_spread = qty · max(2 ticks, 2% · premium) · 100` in `rth_open` (the bucket of every daily-row fill; the floor
  is 2 ticks since costs-1.3.0 / INFRA-B-000009, 1 tick before; 1.5% mid, 2% close, max(2 ticks, 4%) eth), tick 0.05 below a 3.00 premium and 0.10 at or above (Cboe SPX contract specs),
  premium = the quoted row's `close` (the engine's quote-price convention). Fees per contract per side 1.53 (costs-1.4.0 /
  INFRA-B-000010; 1.30 before) = Cboe SPX customer fee 0.45 + index licence surcharge 0.17 + SPX execution surcharge 0.21
  = 0.83 (SOURCED, SR-CBOE-2020-011, see costs.md "costs-1.4.0"; 0.60 ASSUMED before) + OCC clearing / ORF 0.05 + broker
  0.65 (ASSUMED). Impact: the same `sqrt_toth` (gate) / Almgren formulas with ADV = the
  contract's own causal volume (mean of its previous streamed rows, no `adv.fallback`) and sigma = the premium's own
  daily log-return vol (engine rule) floored at 0.05 (`impact_sigma_floor`, ASSUMED: premiums move 5–15 % a day, the
  0.01 fallback is an index number). Example (scenario `spx_call_am_expiry`): 1 lot at premium 35.00, ADV 1000:
  spread 70.00 + impact 5.53 + fees 1.53 = 77.06 USD (2.2 % of the 3,500 premium).
  **Liquidity rule** (with a cost model): ADV 0 (every previous row of the contract had zero volume) → rejected
  `no_adv`; `qty > floor(0.10 · ADV)` → `participation_cap` (a 1-lot needs ADV ≥ 10); an order is only accepted once
  the contract has streamed a row (`no_bars_yet`), so the eligible row always has ≥ 1 row of history. A zero-volume
  row is never fillable (no trade printed): the order waits like a non-tradable bar (`max_wait_bars`). Frictionless
  runs skip the ADV rule. Latency unchanged: 1 bar = the next daily row. **Risk of the proxy**: SPX wing spreads widen
  3–10× on stress days, exactly when tail hedges are traded, and ADV over traded days only overstates the liquidity
  of a strike that does not trade every day; calibrate from a `cbbo-1m` pull and read options PnL only with the D2
  2×/3× cost legs.
* **B6 twin.** `option_twin.option_leg_pnl(store, cfg, inst, decisions, cost_model)` recomputes the option leg from
  one `as_of(T_end)` fetch with its own mark-to-market arithmetic (cash + pos·value per row), the same eligibility,
  cost quote, causal ADV / sigma, clipping and payoff rules; on the four settling scenarios the leg totals are
  identical (abs diff 0.0) and the daily max abs difference is 3.1e-13 (`test_twin_equals_engine`, tolerance 1e-12
  relative).
* **B2.** Determinism and checkpoint/resume at several K (including across the synthetic expiry event) are tested on
  an option-only and a mixed option + ES book; `Result.digest()` covers the option fills (with the expiry fill) and the
  option dates of `pnl_daily` (a different SET changes it).

## Options: quote fills (INFRA-B-000008)

Real NBBO quotes replace the half-spread proxy on the days the store holds them. Data (shared contract with INFRA-A-000012 and
JUDGE-QUOTES): Databento OPRA `cbbo-1m` for SPX (root `SPX`, AM monthlies) on the 132 purchased **cycle days** (the 66 SET expiry
Fridays 2020-01-17..2025-06-20 plus the next trading day of each); every other date has **no** quote rows. The engine
reads table `options_quotes_marks` (at most two rows per contract and purchased date: `sample` `open` = the 09:31 ET
sample, `close` = the 16:15 ET sample; `bid`, `ask`, sizes, last; `event_time` = the sample minute, `available_ts` =
+1 s ASSUMED; same `instrument_id` and option columns as `options_daily`). **Contract amendment (coordinator, final
raw file):** the full 405-minute grid holds on the 122 cycle days 2020-01-17..2025-01-21; from 2025-02-21 (10 days) the
vendor samples only some minutes, so `open` = the FIRST sample in 09:31–09:35 ET and `close` = the LAST sample in
16:00–16:15 ET. The engine uses each marks row as it is: the fill `ts` is the open row's `event_time` (09:31, or e.g.
09:34), the mark `ts` the close row's (16:15, or e.g. 16:00); every "09:31" / "16:15" below means "the open / close
row's time" (`test_off_grid_sample_times_amendment`). Code: `event_driven.py` (`_quote_stream`,
`_quote_event`), `fills.FillModel.quote_fill`, `costs.CostModel.quote_half_spread_mult`, twin
`option_twin.option_leg_pnl_quotes`; tests `tests/test_engine_quotes.py`, fixtures `tests/fixtures/quote_scenarios.py`
(which registers a test-only `options_quotes_marks` TableSpec with `TABLES.setdefault`; INFRA-A-000012 owns the real
one in `src/data/schema.py`).

```yaml
instruments:
  - {name: SPXO.SPX.2025-06-20.C.5000, table: options_daily, bar_seconds: 86400, quotes: options_quotes_marks}
```

`quotes` is optional and only allowed on a daily `SPXO.*` instrument (else `ConfigError`). **Absent = ENGINE_VERSION 1.2.0
behaviour byte for byte**: no new events, no `quote_source` / `mark_source` columns, no `stats['quotes']`, the same
`Result.digest()` (asserted against digests captured before the change for the four option scenarios and the seven B11
scenarios, `test_without_quotes_byte_identical`, `test_b11_scenarios_byte_identical`).

* **Clock / event ordering.** The instrument streams its daily rows AND its quote samples, all in the one clock
  sorted by `(available_ts, instrument order in config, event_time, kind, row)` (kind 0 = daily row / synthetic expiry,
  1 = quote sample; a run without quotes has kind 0 everywhere, so its order is unchanged). For a quoted date D the
  instrument's events are: the daily row of D−1 at D 00:00:01 UTC, then the `open` sample (09:31 ET, visible 09:31:01),
  then the `close` sample (16:15 ET, visible 16:15:01); D's own daily row follows at D+1 00:00:01. A tie with another
  instrument (e.g. the ES 09:30 ET bar, also visible 09:31:01) is broken by config order (`test_event_ordering_on_a_quoted_day`,
  scenario `option_quote_with_es_hedge`). Each quote event: (1) fills on an `open` sample, (2) settlement on a `close`
  sample, (3) a positions row, (4) `strategy.on_bar` (phase `rth`). A sample with a malformed quote (ask ≤ 0,
  bid < 0, bid > ask, NaN), an unknown `sample` value or two rows for one (date, sample) is a `ConfigError` (A6
  quarantines such rows before they reach the table).
* **Fill opportunities.** A quoted instrument's order indices count *fill opportunities*, merged in event-time order:
  the `open` sample of every date that has one, and the daily row of every date that has **no** open sample (that row
  fills through the proxy exactly as before). The daily row of a date with an open sample is not an opportunity (the
  quote replaces the trade print). Samples dated **on or after an AM-settled option's expiry date** (SPX root: trading
  ended the business day before; the SET settles it) and after a PM option's expiry date are ignored: no fill, no mark.
* **Eligibility.** An order decided at clock `t` is eligible from the first opportunity labelled ≥ `t + (L−1)·86400 s`
  (an open sample: its event time, strictly after the threshold; a daily row: its 00:00 UTC label, as before). Hence:
  * **next date IS quoted**: a decision on daily row D's event (clock D+1 00:00:01 UTC) with D+1 quoted fills at the
    **09:31 ET open sample of D+1** (the D+1 row is not an opportunity); a decision on the 05-16 row (clock Sat 05-17
    00:00:01) fills at Monday 05-19 09:31 when 05-19 is quoted;
  * **next date NOT quoted**: the **next daily row as today**: a decision at clock D+1 00:00:01 waits for the row of
    D+2 (the D+1 row is labelled before the decision) unless an open sample of a quoted date comes first; a decision
    at a quoted date's close sample (16:15:01) fills on the next date's row if that date is not quoted.
  * A decision taken on an open sample event (09:31:01) never fills on that sample (B4: no signal-bar fill; latency ≥ 1
    event). `fills.ts > order_ts` holds for every fill. `latency_bars: 2` adds one day to the threshold.
  (`test_eligibility_both_cases`, five cases.)
* **Quote fill** (`FillModel.quote_fill`, coordinator ruling): `ref = mid = (bid + ask)/2`;
  `half_spread = quote_half_spread_mult · (ask − bid)/2 · 100 · qty` (no proxy); impact = the `sqrt_toth` / Almgren
  formulas of costs-1.2.0 on the mid premium with ADV = mean volume of the contract's last `adv.days` daily rows dated
  **before the fill date** (the same rule as a daily-row fill) and sigma from their closes (floored at
  `impact_sigma_floor`); fees per contract per side as before; `price = ref + side·(half_spread + impact)/(qty·100)`
  **clipped to [bid, ask]**, so a buy fills at exactly the ask and a sell at exactly the bid; everything that does not
  fit inside the clip (the (mult − 1) part of the spread and all of the impact) is `cost_as_cash`, so total cost =
  half_spread + impact + fees and the D2 2×/3× legs (which scale `quote_half_spread_mult`, the fee and impact
  numbers) stay linear. Fill `ts` = the sample time (09:31 ET), `liquidity 'quote'` (`'marketable_limit'` for a limit),
  `quote_source 'cbbo'`. Frictionless: price still at the ask / bid (never a mid fill), every cost field 0. Liquidity
  rule as the proxy: `no_adv` (no volume history), participation cap on ADV; the quoted size is not a cap. Limits: a buy
  limit L fills only when ask ≤ L, a sell when bid ≥ L (no passive fill against a one-minute snapshot); `ttl_bars`
  counts opportunities.
* **No bid.** A **sell** facing `bid = 0` is not fillable (`no_bid`): it waits like a non-tradable bar, counts in
  `stats.quotes.n_no_bid_waits`, and expires `no_bid_within_max_wait` after `max_wait_bars` opportunities; the next
  opportunity may be an unquoted date's daily row, which then fills through the proxy (legal under the coordinator's
  amended judge rule). A buy with bid 0 fills at the ask.
* **Proxy days.** Opportunities on unquoted dates use the INFRA-B-000007 daily-row fill unchanged, `quote_source 'proxy'`.
* **Marks.** On a quoted date before the expiry date the daily settlement is the `close` sample: price = mid
  `(bid + ask)/2`, or **ask/2 when bid = 0** (ASSUMED), `ts` = the sample time (16:15 ET), `kind 'daily'`,
  `mark_source 'cbbo'`. The date's daily row (processed later, at D+1 00:00:01) then writes **no** settlement (one
  settlement per instrument and date); the position stays marked at the mid, and the row's trade close still feeds
  sigma and its volume ADV. A quoted date on which the contract did not trade (no daily row) is still settled at the
  mid. Other dates: the daily row's trade close as before, `mark_source 'trade_close'`. **Expiry unchanged**: the expiry
  date's close sample never settles; the final settlement at the SET payoff owns that date (`mark_source 'payoff'`).
  `pnl_daily` lands on the New York date of the settlement instant. `Account.check()` and the B4 identities hold after
  every event (`test_b4_identities`).
* **Result.** Only in a run with a quoted instrument: `fills.quote_source` (`cbbo` / `proxy` for option order fills,
  `expiry` for settlement fills, `bar` for futures fills and roll legs), `settlements.mark_source` (`cbbo`,
  `trade_close`, `payoff`, `final_settle`, `bar`), and `stats['quotes']` = `Result.quote_counts` =
  `{fills_by_quote_source, settlements_by_mark_source, spread_cost_by_quote_source (Σ half_spread), n_no_bid_waits}`.
  `Result.digest()` then also hashes the settlements (ts, instrument, price, kind, mark_source) and the canonical
  JSON of the counts (`test_digest_covers_quote_marks`). Checkpoint / resume reproduces the digest at every K across
  quote events (`test_determinism_and_resume_across_quote_events`).
* **Judge rule** (JUDGE-QUOTES, b12): every `cbbo` fill = the store's open-sample ask (buy) / bid (sell) of its date
  (abs tol 1e-9) with spread cost (ask − bid)/2·100·qty on costed runs; no cbbo sell at bid 0; every `cbbo`
  settlement = the close-sample mid; no `trade_close` settlement on a date with a close sample (expiry date exempt);
  no proxy fill when a fillable open sample existed strictly after `order_ts` and before the fill. The player-side test
  `test_judge_rule_against_store` checks exactly that on the four scenarios.
* **B6 twin.** `option_twin.option_leg_pnl` dispatches to `option_leg_pnl_quotes` for a quoted instrument (own
  opportunity list, ADV / sigma from rows dated before the fill date, own valuation per date). On the four quote
  scenarios: leg totals max abs diff 4.5e-13, daily PnL max abs diff 4.5e-13, costs and fill prices identical
  (`test_twin_equals_engine`, tolerance 1e-12 relative).
* **Costs** `configs/costs.yaml` **costs-1.2.0**: SPXO gains `quote_half_spread_mult: {value: 1.0}` and a `quote_fill`
  block documenting the rule; the proxy numbers stay for unquoted days; ES / VX blocks byte-identical (`test_costs_120_blocks`).
* **Traced-run cost (B13).** CPython 3.12 stores each instruction's line as an int8 delta
  `line − co_firstlineno − offset/16`; an instruction outside it pays a linear line-table scan on every traced line
  event. The first cut of this change pushed `run()`'s event loop past that cliff (max delta 153): untraced runs were
  unaffected, but under `--cov` (the judge's B13) the mixed toy took 184–192 s against its 120 s budget
  (`test_b6_mixed_toy_2024_matches_to_1e12_and_runs_under_two_minutes`; 1.2.0: 83–128 s). Fix: `final_settle`,
  `adv_sigma_quote` and the quote-multiplier lookup are module-level helpers (`_final_settle`, `_adv_sigma_quote`,
  `_quote_mults`, bound with `functools.partial`; no behaviour change, golden digests unchanged); max delta 95; guard
  `tests/test_engine_trace_cost.py` (max ≤ 110). Keep bulky helpers and long comments out of `run()`.
* **Open items.** The A-side table (`options_quotes_marks`, INFRA-A-000012) is not merged yet; the engine was built on
  the contract fixture. The dev judge's D2 scaler did not scale `half_spread_premium_frac` (the proxy) — approved judge
  fix per the coordinator. `ENGINE_VERSION` 1.3.0.

## Result

`pnl_daily` (net, settlement to settlement: the change in settled pnl `vm_account - fees` at each daily RTH settlement and at a final (expiry) settlement, indexed by New York trading date; `sum(pnl_daily) + stats.pnl_after_last_settlement == stats.net_pnl`; `stats.pnl_daily_basis = 'settlement'`), `fills` (order fills plus roll legs and expiry settlement fills with `order_id 0`, see **Rolls** / **Expiry**), `positions` (one row per event: ts, instrument, position, mark, cash, pnl_total), `cash`, `orders` (status: filled / partial / rejected / cancelled / expired / open_at_end, reason), `settlements` (`kind` `daily` / `expiry`), `config_hash`, `snapshot_id`, `seed`, `engine_version`, `stats` (net/gross pnl, costs_paid, fees, turnover, n_fills, n_orders, n_rejected, n_bars, frictionless, final_positions, realized_pnl, variation_margin, n_roll_held, n_expiry_settled, cost model, latency). `config_hash` = sha256 of the normalised config (without `store_root`) plus the costs file bytes.

## Determinism (B2)

No wall clock, no unseeded randomness; floats are accumulated in a fixed order; `Result.digest()` hashes uncompressed, metadata-free parquet bytes. Checkpoint = pickle of the whole run state (account, orders in flight, records, ADV state, the strategy object) after event K; `resume` must match `(config_hash, snapshot_id, seed)` and reproduces the uninterrupted digest (tests for K = 1, 3, 5, 9 and through the CLI).

## Toy strategy

`toy_fixed`: every 5 minutes, long 1 ES.c.0 if SPX `rv_rth_30m` (registered pure function `src.features.rv.rv_rth_30m`, applied to `ctx.as_of` data) is below its value 30 minutes earlier, else flat; flat from 15:45 ET. No parameters. It reads signals through `ctx` only (the feature runtime `src.features.runtime` has its own Store handle, so the pure function is called directly).
