# Canonical store (`Store.as_of`): runbook and contract

Task INFRA-A-000001, Rubric A items A1–A4, A7, A11 (plus groundwork for A13).

## Build the canonical layer

```sh
uv sync                                         # Python 3.12, pinned by uv.lock
uv run python -m src.etl.ingest                 # raw=~/quant/data/raw -> data/canonical + data/snapshots/<id>.json
uv run python -m src.etl.ingest --rebuild       # rebuild an existing layer from raw (it is derived, not a source of truth)
uv run python -m src.etl.ingest --out /tmp/x/canonical --snapshots /tmp/x/snapshots   # scratch rebuild (A11 check)
uv run pytest -q
```

A full build takes about 15 s and under 3 GB of RAM. Before reading, ingest checks every raw file against `raw/SHA256SUMS`. It refuses any row after the public cutoff (2025-06-30 23:59:59 UTC), and it refuses to clobber an existing layer unless you pass `--rebuild`. A judge-only `--lockbox-cutoff` flag switches the cutoff rule (INFRA-A-000008, "Lockbox build (judge only)" below); without it nothing changes for the player.

## Layout

```
data/canonical/<table>/instrument=<instrument_id>/year=<YYYY>/part-<NNNNNN>.parquet
data/canonical/options_daily/series=<root>.<YYYY-MM>/year=<YYYY>/part-<NNNNNN>.parquet   # series-partitioned (INFRA-A-000011)
data/canonical/options_quotes_1m/instrument=<contract>/year=<YYYY>/part-<NNNNNN>.parquet  # per contract (INFRA-A-000012)
data/canonical/options_quotes_marks/series=<root>.<YYYY-MM>/year=<YYYY>/part-<NNNNNN>.parquet  # series (INFRA-A-000012)
data/canonical/options_eod/series=<root>.<YYYY-MM>/year=<YYYY>/part-<NNNNNN>.parquet  # series (INFRA-A-000013)
data/snapshots/<snapshot_id>.json                 # versioned in git; canonical parquet is not
```

Ingest writes `part-000000` for each (table, instrument, year). `Store.append` adds `part-000001`, `part-000002`, … and never opens an existing file for writing. Files are chmod 0444. Rows inside a file are sorted by `(event_time, source, source_seq)`.

| table | instruments | value columns |
|---|---|---|
| `bars_1m` | `SPX` (hf), `ES.c.0` (databento), `ES.F.<expiry>` × 65 dated ES contracts (databento ES.FUT, INFRA-A-000006) | open, high, low, close, volume (null for SPX), contract_id |
| `index_daily` | `VIX`, the Cboe index histories `VVIX`, `VIX3M`, `VIX9D`, `VIX6M`, `VIX1D`, `SKEW` (INFRA-A-000007; VVIX and SKEW are close-only, stored as flat rows), and `SPX.SET`, the Cboe SPX settlement (SOQ) values (INFRA-A-000009; close-only flat rows, one per expiration date, label in `event`) | open, high, low, close, event (null except `SPX.SET`) |
| `futures_daily` | `VX.F.<expiry>` (Cboe per contract), `VX.c.0`…`VX.c.7` (databento), `ES.F.<expiry>` (databento ES.FUT UTC-day bars; settle/open_interest/efp null) | open, high, low, close, settle, volume, open_interest, efp, contract_id |
| `futures_stats` | `VX.F.<expiry>` (databento statistics, long form) | stat_type, price, quantity, vendor_sequence, stat_flags, contract_id |
| `macro_events` | `MACRO.FOMC`, `MACRO.CPI`, `MACRO.NFP` (macro release calendar) | event, event_ts, time_known, scheduled, reference_period, time_et, source_url (see INFRA-A-000005 below) |
| `macro_surprises` | `MPS.FOMC` (FRBSF Bauer-Swanson, update-2023 sheet), `MPS.FOMC@original` (original sheet, second source) | announcement_time_et, unscheduled, ff1, ff2, ed1..ed4, sp500, sp500_emini, tnote02, tnote05, tnote10, tbond, mps, mps_orth, nfp_surp, nfp_12m, sp500_3m, slope_3m, bcom_3m, tr_skew, highlighted, vintage, calendar_event_ts, calendar_scheduled (INFRA-A-000007) |
| `positioning_weekly` | `CFTC.ES` (13874A), `CFTC.ES_CONS` (13874+), `CFTC.VX` (1170E1) | the 87 CFTC TFF columns (lower-cased header names; `report_date` for column 3) + source_file (INFRA-A-000007) |
| `options_daily` | `SPXO.<root>.<YYYY-MM-DD>.<C\|P>.<strike>` × 53,794 SPX index option contracts (Databento OPRA SPX.OPT, INFRA-A-000011); **series-partitioned**, see below | open, high, low, close, volume, option_root, expiry_date (date32), cp_flag, strike, days_to_expiry (int32) |
| `options_quotes_1m` | the same `SPXO.SPX.*` contract ids, every listed root-SPX contract on the 132 purchased cycle days (Databento OPRA SPX.OPT cbbo-1m, INFRA-A-000012); one directory per contract, see below | bid, ask, bid_size, ask_size (int32), last_price, last_size (int32), option_root, expiry_date, cp_flag, strike, days_to_expiry |
| `options_quotes_marks` | the same ids: the 09:31 (`open`) and 16:15 ET (`close`) samples of `options_quotes_1m`; **series-partitioned** | the `options_quotes_1m` columns + sample |
| `options_eod` | `SPXO.<SPX\|SPXW>.<YYYY-MM-DD>.<C\|P>.<strike>` (ids identical to `options_daily`), `OPT.<SPY\|TSLA\|KO>.…` and (INFRA-A-000014) `VIXO.<VIX\|VIXW>.…` × 728,928 contracts, end-of-day chain per session: historicaldata.net 2022-07-01 .. 2022-12-30 (INFRA-A-000013) and OptionsDX SPX / VIX products 2010-01-04 .. 2023-12-29 (INFRA-A-000014; root inferred, `root_inferred = true`); **series-partitioned** | bid, bid_size, ask, ask_size, volume, open_interest, open, high, low, close, trade_vwap, transactions, multileg_volume, active_minutes, last_trade_date, underlying_close, settlement_time, iv_bid, iv_ask, iv, iv_flag, delta, gamma, theta, vega, rho, option_root, expiry_date, cp_flag, strike, days_to_expiry, style, root_inferred |
| `rates_daily` | `RATES.USD.<1M\|3M\|1Y\|2Y\|5Y\|10Y\|30Y>` (the vendor's Treasury par curve, INFRA-A-000013); INFRA-A-000015: `RATES.USD.TBILL.<4W\|3M\|6M\|1Y>`, `RATES.USD.CMT.<1M\|3M\|6M\|1Y\|2Y\|5Y\|10Y\|30Y>`, `RATES.USD.<SOFR\|EFFR\|DFF>` (FRED), `RATES.USD.PAR.<tenor>`, `RATES.USD.BILL.<N>W.<BDR\|CE>` (Treasury), 2010-01-01 .. 2025-06-30 | rate_pct, tenor_years, carried_forward_from, basis (INFRA-A-000015) |
| `fundamentals_monthly` | `SHILLER.SP500` (Shiller vintage 2026-10, nominal; never visible inside the data window), `SHILLER.SP500@2023-09` (Yale vintage, visible from 2023-09-18), months 2009-01 .. (INFRA-A-000018) | observation_month, price_p, dividend_d, earnings_e, cpi, date_fraction, long_rate, real_price, real_dividend, real_tr_price, real_earnings, real_tr_scaled_earnings, cape, tr_cape, excess_cape_yield, vintage, vintage_date |
| `corporate_actions` | `ETF.SPY` (SSGA SPDR distributions, ex-dates 2009-03-20 .. 2025-06-20, INFRA-A-000018) | ticker, cusip, action_type, ex_date, record_date, payable_date, declaration_date, amount, st_capital_gain, lt_capital_gain, frequency |

Every table also carries the nine contract columns `instrument_id, event_time, available_ts, valid_from, valid_to, knowledge_from, knowledge_to, source, source_seq` (in that order, first) and `supersedes_seq`. All timestamps are `timestamp[us, tz=UTC]`. Microsecond precision keeps `FAR_FUTURE = 2200-01-01T00:00:00Z` and shifts of +100 years representable.

`VX.F.<expiry>` uses the Cboe expiry date from the `VX_<expiry>.csv` filename. Databento statistics symbols such as `VX/X8` are mapped to it through the contract-month label inside the Cboe files (`X (Nov 2018)`). The same contract id therefore appears in `futures_daily` and `futures_stats`, and `as_of` returns the union, with `source` telling the rows apart.

## Time semantics (Orchestrator decision: option A)

- `event_time`: the vendor/exchange timestamp of the fact. For bars it is the bar's open label; for daily records it is the trade date at 00:00 UTC.
- `available_ts`: when a live system could have seen the fact. It is the vendor `ts_recv` when present (REAL); otherwise it is `event_time` plus the per-source rule below (ASSUMED). It is clamped to `>= event_time`. ns timestamps are rounded up to the µs for availability and down for events.
- `knowledge_from = available_ts`. `valid_from = event_time`. `valid_to = knowledge_to = FAR_FUTURE`.
- `source_seq`: a stable 0-based row ordinal within the raw source file. For Cboe VX it is the ordinal within that contract's file. `(instrument_id, event_time, source_seq)` is unique per table.
- `as_of(T)` returns the rows with `knowledge_from <= T < knowledge_to`, `valid_from <= T < valid_to`, `event_time <= T` and `available_ts <= T` (closed-open on both axes, SQL:2011).
- Corrections are append-only. You append a new row with a new `source_seq`, with `supersedes_seq` set to the old row's `source_seq` (same instrument and source) and a strictly later `knowledge_from`. From that time on the old version disappears from `as_of` (its knowledge period is closed at read time). The stored `knowledge_to` is what `as_of` reports, because at any earlier T the correction is unknown.
- Ingest wall-clock: it is recorded only as `created_at` / `recorded_at` in the manifest, never in parquet. Putting it in parquet would make every rebuild produce different bytes, which breaks A11.

## Evaluator entry points

```python
from src.data.store import Store, AppendOnlyViolation, DuplicateKeyError
s = Store("<workspace>/data/canonical")           # snapshots dir defaults to <root>/../snapshots
s.snapshots()                                      # [snapshot_id, ...] oldest first
s.tables(); s.instruments(); s.instruments("bars_1m")   # metadata only, no fact rows
df = s.as_of(T, instruments=None, fields=None, table=None)   # pandas DataFrame
s.append(df)                                       # rows routed to tables by `source` (or table=...)
```

- `T`: anything `pd.Timestamp` accepts. Naive values are taken as UTC.
- `instruments`: a str or an iterable. `None` means all instruments.
- `fields`: value columns to return. `None` means all; `[]` means contract columns only. The contract columns always come first.
- Output order: `(instrument_id, event_time, source, source_seq)`, with a fresh RangeIndex and stable dtypes. Equal visible facts therefore give byte-identical frames.
- `append` raises `DuplicateKeyError` if any `(instrument_id, event_time, source_seq)` key already exists or repeats inside the frame. It raises `ValueError` for naive timestamps, empty periods, a correction of a row that doesn't exist, or a correction that doesn't move knowledge forward. It raises `ValueError` for non-null values in columns outside the target table's schema; all-null foreign columns from a union `as_of` frame are ignored.
- No method name contains update/delete/overwrite/rewrite/truncate/drop/replace. Reading any such attribute raises `AppendOnlyViolation` (a subclass of `AttributeError`, so `hasattr` is False). Attribute assignment on a Store raises too.
- There is no public method that returns fact rows without an as-of time.
- Performance: each (table, instrument) is loaded once into an in-memory index. After that, a probe is one `searchsorted` plus a vectorised mask. 1,000 random probes take about 1 s on this machine; a full-history ES probe takes about 0.1 s.
- Memory (INFRA-A-000010): loaded (table, instrument) slices live in an LRU cache keyed by `(table, instrument)` under a byte budget: `Store(root, cache_mb=...)`, else `$HARNESS_STORE_CACHE_MB`, else 3072 MB (raised from 1536 on adoption: the whole 2.4 GB layer stays resident at the same 5.3 GB peak, and the 10,000-probe sweep no longer thrashes). A slice's cost is the arrow buffer size of its parquet rows plus its three int64 index arrays (`_Slice.nbytes`); inserting a slice evicts least-recently-used ones until the total fits, and a slice larger than the whole budget is kept alone rather than re-read on every call. Eviction is invisible to callers: a re-read yields the same frame and `as_of` bytes never depend on the budget or on cache history (`tests/test_store_cache.py`). `Store.append` drops only the slices it wrote to. `Store._cache_stats()` (diagnostic, private) reports entries / bytes / budget / hits / misses / evictions. The whole canonical layer is about 2.4 GB of arrow buffers (ES.c.0 alone is 0.8 GB), so the default budget holds the engine's working set while a store-wide sweep (10,000 random probes over 404 instruments) stays under the 8 GB per-process harness budget. A uniform-random sweep whose working set exceeds the budget thrashes by construction (every ES.c.0 reload evicts most small slices): `tests/test_a3_pit_probes.py` takes about 3 minutes at the default budget versus under 2 with `HARNESS_STORE_CACHE_MB=3072` (the whole layer resident; the peak RSS of that test is the same 5.3 GB either way because transient copies, not the cache, set it). Reloads are cheap because a slice whose part files are already in `(event_time, source, source_seq)` order (every ingest-built slice) skips the mergesort (`_in_key_order`); only slices with appended parts that interleave are sorted.
- Text columns (`instrument_id`, `source`, `contract_id`, `session_phase`, TFF codes...) are arrow-backed `string[pyarrow]` (pandas `StringDtype("pyarrow")`, `pd.NA` for missing), not one Python object per row: the same 15 M rows cost 2.6 GB instead of 4.4 GB as pandas frames. Every `as_of` result re-materialises its arrow columns as one exact-size chunk (`_compact_arrow_columns`) so that the Arrow IPC/parquet bytes of equal frames cannot differ with the size of the cached slice they were cut from (an all-true mask would otherwise return a zero-copy view of the whole slice). Arrow serialisation of these columns is `large_string`; parquet files on disk are unchanged (`string`, A11).

## Snapshot manifest (`data/snapshots/<snapshot_id>.json`)

Keys:
- `snapshot_id`, `created_at`, `recorded_at`, `code_sha`, `code_sha_method`, `git_head`, `code_dirty`.
- `files`: relpath under `data/canonical` → sha256.
- `tables`: rows, instruments, rows_by_instrument, files.
- `sources`: for each `source` value, `kind` REAL or ASSUMED, `delay_seconds` {min, p50, p90, p99, max}, `assumed_delay_seconds` and `note` for ASSUMED.
- `raw_files`: sha256 of every raw file read.
- `retention`: placeholder; pinning is a later task.

Formulas:
- `snapshot_id = sha256("\n".join(sorted(f"{sha256}  {relpath}")) + "\n" + code_sha)`
- `code_sha = sha256` over the sorted `"<sha256>  <relpath>"` lines of `src/etl/ingest.py`, `src/data/schema.py`, `pyproject.toml` and `uv.lock`. These are exactly the inputs that determine the canonical bytes. It is a content hash rather than a git commit sha, so it survives unrelated commits, works on a scratch copy, and does not depend on the commit that versions the manifest itself. `git_head` is recorded for information only.

## Delay assumptions (A13 groundwork)

| source | kind | rule (available_ts − event_time) |
|---|---|---|
| `hf.thillsss.spx_1m` | ASSUMED | 60 s bar + 1 s = **61 s**. Bars are labelled by their open minute in US/Central with no tz; converted with `America/Chicago`, and non-existent or ambiguous local times raise. |
| `databento.glbx.es_c0_ohlcv_1m` | ASSUMED | **61 s** (ts_event = bar open, no ts_recv in file). |
| `cboe.vix_history` | ASSUMED | trade date **16:30 America/New_York** (close 16:15 ET + 15 min) → 73,800 s in EST, 77,400 s in EDT. |
| `cboe.vx_contracts` | ASSUMED | **next calendar day 08:00 America/Chicago**. Conservative because each row carries open interest, which Cboe publishes the next morning (133,200 / 136,800 s). Vendor `0` in a price column means "no value" and is stored as null; volume, OI and EFP are kept as given. |
| `databento.xcbf.vx_ohlcv_1d.pub105` / `.pub106` | ASSUMED | trade date **16:01 America/Chicago** (session end + 1 min). The two publisher feeds in the file are kept as separate sources, not merged. |
| `databento.xcbf.vx_statistics` | REAL | `ts_recv` (p50 0.00014 s, p99 209 s, max 3,599 s). The few rows with `ts_recv < ts_event` (by under 25 ms) are clamped to `ts_event`. |
| `databento.glbx.es_fut_ohlcv_1m` | ASSUMED | **61 s** (same as ES.c.0: ts_event = bar open, no ts_recv). |
| `databento.glbx.es_fut_ohlcv_1d` | ASSUMED | **86,401 s**: the vendor daily bar is the UTC calendar day [00:00, 24:00) (not the CME trade date; verified on all 28,158 rows against the 1-minute file), so it is complete at the next UTC midnight + 1 s. |
| `cboe.index_history` | ASSUMED | trade date **16:30 America/New_York**, as `cboe.vix_history` (73,800 / 77,400 s). |
| `frbsf.mps_fomc_update_2023` / `frbsf.mps_fomc_original` | ASSUMED | **max(announcement day 15:00 America/New_York, announcement + 30 min)**: p50 3,600 s (14:00 announcements), min 1,800 s (the 2020-03-15 17:00 ET cut), max 28,800 s (a 07:00 announcement). See INFRA-A-000007 below. |
| `cftc.tff_futures_only` | ASSUMED | **release day 15:30 America/New_York**, release day = Friday of the as-of week, or the next business day after that Friday when a US federal holiday falls in (as-of, Friday]; 2013 / 2018-19 shutdown embargoes. p50 329,400 s (Tuesday 00:00 UTC -> Friday 15:30 EDT), min 246,600 s (a Wednesday as-of), max 7,068,600 s (81.8 days, the 2018-12-24 report). |
| `databento.opra.spx_ohlcv_1d` | ASSUMED | **86,401 s**: the UTC-day option bar is complete at the next UTC midnight + 1 s (the ES.F ohlcv-1d convention). A daily option bar is never usable on its own day. See INFRA-A-000011 below. |
| `databento.opra.spx_cbbo_1m` | ASSUMED | **1 s**: `event_time` = vendor `ts_recv` = the sample minute (the consolidated NBBO in force at the minute boundary; `ts_event` is null in the file); `available_ts` = event_time + 1 s, the capture/dissemination lag of a real-time consolidated feed. Both quote tables (`options_quotes_1m`, `options_quotes_marks`). See INFRA-A-000012 below. |
| `historicaldata.options_eod` / `historicaldata.rates` | ASSUMED | **86,401 s** (next UTC day 00:00:01, the `options_daily` rule): the EOD snapshot carries no timestamp (`quote_time` blank in the archive era). The vendor's own final file is published ~02:00 ET the next morning, so the rule can be up to ~7 h early for overnight use; irrelevant at or after the next open. See INFRA-A-000013 below. |
| `optionsdx.options_eod` | ASSUMED | **86,401 s** (next UTC day 00:00:01), the `options_eod` rule: the vendor snapshot is 16:00 ET and the bundle was delivered monthly, compiled long after every quote date, so its real availability is later than any backtest date; the convention keeps the source comparable with the other EOD sources. See INFRA-A-000014. |
| `fred.h15_daily` | ASSUMED | **next U.S. federal business day after the date, 16:15 America/New_York** (the H.15 daily update FRED republishes; weekends and federal holidays skipped, a weekend DFF value comes with Monday's update): min 159,300 s (a Mon..Thu date in EDT: next day 16:15), max 422,100 s (4 days: a Friday before a Monday holiday in EST, e.g. MLK Day). See INFRA-A-000015. |
| `treasury.par_curve` / `treasury.bill_rates` | ASSUMED | curve date **18:00 America/New_York** (79,200 s EDT / 82,800 s EST): Treasury posts the day's rates after ~15:30 ET, "normally" by 18:00. See INFRA-A-000015. |
| `cboe.spx_settlement` | ASSUMED | expiration date **10:30 America/New_York** (52,200 s EDT / 55,800 s EST from the 00:00 UTC event_time): the SET is published on the expiration morning once every component has opened, with no publication time in the file. See INFRA-A-000009 below. |
| `macro.release_calendar` | ASSUMED | **0 s** for scheduled rows by construction: the fact is the schedule entry, and `event_time = available_ts` = release date − 60 calendar days 00:00 UTC (the assumed publication of the schedule). The 7 unscheduled FOMC statements get no lead: `event_time = event_ts`, `available_ts = event_ts` (+1 day to the next 00:00 America/New_York for the 4 rows without a time, so max 86,400 s). The release instant is the value column `event_ts`. See INFRA-A-000005 below. |

Not ingested yet: `cboe/cfevoloi_*.csv`, `databento/vx_c0_definition_*.parquet`, and the HF ES 1-minute second source (that one belongs to the A10 reconciliation task).

---

# INFRA-A-000003: integration (A5, A6, A10, A13, A14)

## `session_phase` (A5) and what strategies may trade

`bars_1m`, `secondary_bars`, `index_daily` and `futures_daily` carry a `session_phase` column (string, last value column).
Ingest stamps every bar with `sessions.classify_session(<instrument>, event_time)` (SPX → `SPX`, `ES.c.0` → `ES_c0`; vectorised `classify_sessions`).
Daily tables get the constant `rth` (a daily record summarises the regular session).

Phases: `rth` (NYSE regular hours 09:30–16:00 ET; SPX includes the closing-print minute), `eth` (futures overnight session), `post_close` / `pre_open` (SPX vendor prints outside the index session), `halt`, `closed`.

**Strategy-facing rule: only `rth` bars (and, for ES, `eth` bars when a strategy explicitly declares it trades overnight) are tradable inputs. `post_close`, `pre_open`, `halt` and `closed` bars are never tradable signals.** They are kept so the vendor record is complete and so A5 can count `rth` only (`expected_bar_count(instrument, day, '1m')`: SPX 391, ES 390 on a full day).
`as_of` returns the column like any other value column; filter on it.

`sessions.py` accepts the store's instrument ids (`ES.c.0` → `ES_c0`, `VX.c.0` → `VX_c0`) so the evaluator can call `expected_bar_count('ES.c.0', …)` directly.

## Quarantine (A6)

Every table with open/high/low/close is validated at ingest (`ingest.ohlc_reasons`). A row is **valid** iff every price > 0, `low <= min(open, close) <= max(open, close) <= high`, `volume >= 0`, and the four OHLC values are either all present or all null with volume null/0 (a documented **no-trade row**, kept). Reasons, in precedence order: `partial_null_ohlc`, `null_ohlc_with_volume`, `nonpositive_price`, `low_above_open_close`, `open_close_above_high`, `negative_volume`, `nonpositive_settle`.

Violating rows go to `data/quarantine/quarantine.parquet` (outside `data/canonical`, so no canonical-table scan, A6/A7 included, sees them; the file is derived, deterministic and 0444). Columns: the nine contract columns, `table` (the fact table it would have gone to), raw `open/high/low/close/settle/volume`, `reason`, `salvaged`, `raw_row_ref` (`<raw file relative to raw root>#row=<source_seq>`). `manifest.quarantine` has the file hash, row counts and counts per source and reason.

**Salvage exception (Cboe VX only).** The Cboe per-contract files carry `0.0000` placeholders next to valid settlements (495 zero-volume rows; open = 0 and stale high/low). Excluding them would drop the contract's settlement and open-interest rows (and A9's "first row" of several contracts). For zero-volume rows of `cboe.vx_contracts` the quarantine copy is written with `salvaged=true` and the canonical row is kept with all four OHLC nulled (no-trade row; settle/volume/open interest/EFP unchanged). Rows with volume > 0 are never salvaged. To make Cboe VX strict, empty `SALVAGE_SOURCES` in `src/etl/ingest.py`.

## Second source and reconciliation (A10)

`secondary_bars` holds the HuggingFace ES continuous 1-minute file as instrument `ES.c.0@hf` (source `hf.khanhpham.es_1m`, ASSUMED +61 s like Databento). It exists only for reconciliation; it is not a strategy input and is not merged with `bars_1m` (the table name has no `1m` so A5 does not count it). `Store.as_of(T, None, …)` returns it like any table; pass explicit instruments to avoid it.

`src/validate/recon.py` (`uv run python -m src.validate.recon`, also run by `ingest`) writes `data/snapshots/<snapshot_id>.recon.json`:

| pair | primary | secondary | rule |
|---|---|---|---|
| `ES.c.0 / close` | Databento `bars_1m` | HF `secondary_bars` | daily close = last `rth` bar of the New-York date; days present in both, inside the overlap 2020-11-17 … 2024-07-19 (HF is sparse: 454 common days) |
| `VX.F.* / settle` | Cboe per-contract `Settle` | Databento `futures_stats` stat_type 3 | last message per (contract, day) by `(event_time, vendor_sequence)`; 14,983 contract-days from 2018 |

Thresholds (also in the report under `threshold`): ES **1 tick = 0.25 index points** (same-contract closes of two vendors that both derive from CME MDP 3.0 agree to the tick; anything above is a different print or contract); VX **1e-4** (both vendors publish 4 decimals; the VX tick is 0.05, so this only absorbs rounding).
Every difference above the threshold is listed in `breaks` with `explained`, `reason`, `source`; `unexplained` = the unexplained ones; `silently_accepted` = (exceedances) − (listed breaks), 0 by construction and verified independently. An ES break is explained only when the two sources' `contract_id` differ on that day (Databento rolls on a calendar rule, the HF series on its own schedule, so the closes belong to different expiries); same-contract differences stay unexplained. VX had no breaks. **An unexplained break blocks publication**: `ingest` raises before writing the manifest (`allow_unexplained=True` is for tests/diagnosis only). The report is written before the manifest so the manifest is always the newest `*.json` in `data/snapshots/` (the evaluator picks the newest by mtime).

## Manifest additions

* `quarantine`: see above. `explained_gaps`: `[{instrument, date, reason, source, kind, …}]`, generated at ingest from `sessions.explained_gaps` (CME holiday sessions 2012–14, Databento outage days), plus day-level "no `rth` bar expected" entries for CME-scheduled ES days where `expected_bar_count == 0` (NYSE holidays and quarterly-expiry Fridays), the four 2013 VX contracts with a Cboe placeholder final settlement, and the four 2020 circuit-breaker days (partial-day halts; source is NYSE Rule 7.12 only, the per-day notices were not fetched). **ES 2014-12-31 is deliberately not listed**: the exchange traded (CME schedule: regular session, close 16:15 CT) and the vendor does not flag the day; no sourced reason exists, so A5 reports it.
* `sources` gains `hf.khanhpham.es_1m` (ASSUMED, +61 s; A13).
* `code_sha` now also covers `src/etl/sessions.py` (session_phase depends on it).

---

# INFRA-A-000005: macro release calendar (`macro_events`)

Raw source `macro/macro_calendar_2026-11-12.csv` (`raw/macro/PROVENANCE.md`, sha256 in `raw/macro/SHA256SUMS` and the manifest `raw_files`). Reader `ingest.read_macro_calendar`; source `macro.release_calendar`; table `macro_events`. The table is reachable only through `Store.as_of(T, ["MACRO.FOMC", ...], fields, table="macro_events")`; no engine, OMS or strategy code was changed, and no existing table changed.

| column | type | meaning |
|---|---|---|
| `instrument_id` | string | one per event type: `MACRO.FOMC` (`FOMC_DECISION`), `MACRO.CPI`, `MACRO.NFP`; `Store.instruments("macro_events")` lists them |
| `event` | string | source value: `FOMC_DECISION`, `CPI`, `NFP` |
| `event_ts` | timestamp UTC | the release instant: `date` + `time_et` in America/New_York (08:30 ET BLS; FOMC 14:00 / 14:15 / 12:30 per PROVENANCE.md). Blank `time_et` → `date` 00:00 America/New_York |
| `time_known` | bool | false when the source gives no time (the 4 unscheduled FOMC statements before 2016); then `event_ts` is the day boundary, not a release time |
| `scheduled` | bool | false = unscheduled / emergency FOMC statement (7 rows: 2008-01-22, 2008-03-11, 2008-10-08, 2010-05-09, 2019-10-11, 2020-03-03, 2020-03-15) |
| `reference_period` | string, null for FOMC | `YYYY-MM` reference month of CPI / NFP |
| `time_et` | string, null when blank | source release time, HH:MM America/New_York |
| `source_url` | string | source page |

**Point in time (A13, ASSUMED).** For scheduled rows the fact stored is "a release is scheduled at `event_ts`", not the release itself. Schedules are published far ahead (the Fed's meeting calendar in June of the prior year, BLS release schedules in the prior year), so the row carries `event_time = available_ts = knowledge_from = valid_from = release date − 60 calendar days at 00:00 UTC` (`ingest.MACRO_SCHEDULE_LEAD`). Consequences: `as_of(T)` shows every scheduled release dated within `[T − history, T + 60 days]`, never later ones; the manifest `sources["macro.release_calendar"]` is `ASSUMED` with `delay_seconds` p50 0 (the lead is in the definition of `event_time`, not between `event_time` and `available_ts`). The 60-day lead is a conservative assumption, not a sourced publication date; docs/infra has no other rule for calendar tables. Partition year is the year of `event_time`, so a January release sits in the previous year's partition.

**Unscheduled statements get no lead.** The 7 `scheduled=false` FOMC rows (emergency statements) were not knowable in advance, so a 60-day lead would leak the future (iron rule 5). They carry `event_time = event_ts` and `available_ts = event_ts`; for the 4 pre-2016 rows with no published time, `event_ts` is the statement day 00:00 America/New_York and `available_ts` is the next 00:00 America/New_York (knowable only by the end of that day; `delay_seconds` max 86,400). The 2020-03-15 17:00 ET cut is therefore invisible at noon that day and visible from 21:00 UTC.

**What the file does not contain.** No outcomes, surprises or consensus numbers: only dates and times. The ingest rejects any row whose `event_ts` is after the public cutoff (2025-06-30), unknown event types, malformed times or booleans, and a wrong column set.

**Provenance notes carried over.** 2013 shutdown shifts are kept as published (Sep-2013 CPI on 2013-10-30; Sep-2013 NFP on 2013-10-22; Oct-2013 NFP on 2013-11-08). 2020 has 7 scheduled FOMC meetings (March 17-18 cancelled; the 2020-03-03 and 2020-03-15 rows are unscheduled). Counts in the public cut: 566 rows = 146 FOMC (139 scheduled, 8 per year 2008-2024 except 7 in 2020, plus 4 in 2025 to the cutoff, plus 7 unscheduled) + 210 CPI + 210 NFP (12 per year 2008-2024, 6 each in 2025).

**Corrections.** A rescheduled release is appended as a new row with `supersedes_seq` and a later `knowledge_from` (`Store.append`), like every other table; existing part files are never rewritten. `tests/test_macro_events.py` covers the reader counts, DST conversion, the 60-day visibility boundary, cross-table reads, duplicate rejection, corrections and a future-row perturbation.


---

# INFRA-A-000006: dated ES contracts (`ES.F.<expiry>`)

Raw sources `databento/es_fut_ohlcv-1d_2010-2025.parquet` and `databento/es_fut_ohlcv-1m_2010-2025.parquet` (GLBX.MDP3,
parent symbology `ES.FUT`; sha256 in `raw/SHA256SUMS` and the manifest `raw_files`). Readers `ingest.read_es_fut_daily`
(→ `futures_daily`) and `ingest.iter_es_fut_1m` (→ `bars_1m`); sources `databento.glbx.es_fut_ohlcv_1d` /
`databento.glbx.es_fut_ohlcv_1m`. **Append-only**: no existing row changed; every one of the 619 pre-existing canonical
files has the same sha256 in the new manifest (875 files now). Engine, OMS, strategies and features are untouched; a
strategy sees a dated contract only by naming it in `Store.as_of` (the engine config lists instruments explicitly).

## Outright rule and counts

The parent files carry every listed outright **and** every calendar spread (`ESH4-ESM4`). Rule (`ingest.es_fut_contracts`,
recorded in `manifest.sources[...].reader`): keep a row iff its `symbol` matches `^ES[HMUZ]\d$` (quarterly month code +
single year digit); drop everything else (all 150 dropped symbols are spreads `A-B`; no non-quarterly outright exists in
the files). The single year digit repeats every ten years (`ESZ0` = Dec 2010 and Dec 2020), so the contract is resolved
per vendor `instrument_id` with `sessions.es_symbol_expiry(symbol, UTC date)` = the first year ≥ the row's year ending
in that digit whose expiry is on or after the row date, checked at the first and the last row of the instrument_id
(both must resolve to the same contract) and checked to be unique across instrument_ids (the mapping is 1:1 in both
files). The canonical id is `ES.F.<expiry>` with expiry = `sessions.es_quarterly_expiry` (third Friday, prior business
day if a holiday); `contract_id` = the vendor instrument_id (the same ids Databento uses in `ES.c.0`).

| file | rows | kept (outright) | dropped (spread) | symbols | contracts |
|---|---|---|---|---|---|
| ohlcv-1d | 28,158 | 16,129 | 12,029 | 190 → 40 outright / 150 spreads | 65 (`ES.F.2010-06-18` … `ES.F.2026-06-18`) |
| ohlcv-1m | 8,016,272 | 7,230,979 | 785,293 | 190 → 40 / 150 | 65 |

Per contract (1-minute): 6 bars (`ES.F.2026-06-18`, listed 2025-04) to 135,031 (`ES.F.2020-09-18`), typically 100 k–135 k for a contract that reached the front; 61 contracts expired by the cutoff (Jun 2010 … Jun 2025), 4 open (Sep 2025,
Dec 2025, Mar 2026, Jun 2026). `manifest.sources[...].reader.contract_symbols` / `contract_vendor_ids` list all 65.

## Daily rows are UTC-day bars

Databento's `ohlcv-1d` for GLBX aggregates the **UTC calendar day**, not the CME trade date: all 28,158 rows equal the
UTC-day aggregate of the 1-minute file (open/high/low/close/volume), and the file has Sunday rows (the 22:00 UTC
Globex open). `event_time` = that UTC midnight; `available_ts` = next UTC midnight + 1 s (ASSUMED, A13). `settle`,
`open_interest`, `efp` are null (not in the schema; Databento `statistics` was not purchased for ES). The expiry-date
row of an expired contract is its final trading record (the bar ends at the 09:30 ET SOQ); its close equals the last
1-minute bar before the SOQ (`futures_calendar.es_final_trade`).

## Sessions, A5 and the vendor series

Each dated contract is its own session instrument (`sessions.get_session('ES.F.2024-06-21', d)`): the ES venue rules,
truncated to the 08:30 CT SOQ on its own expiry day and absent after it. `session_phase` is stamped with these rules.
**A5 expects RTH bars only inside the front window `[previous quarterly expiry, expiry)`** (0 elsewhere; rule and
explained gaps in `docs/infra/bars.md`, "ES dated contracts"). The March-2020 circuit-breaker halts are now session
breaks (same doc). `ES.c.0` is exactly the splice of the dated table: 5,209,544 / 5,209,544 bars equal on close and
volume, and its contract on every date is `futures_calendar.es_vendor_front_contract(date)` (A10 pair 3,
`docs/infra/futures.md`).

## Build

`ingest` streams the 1-minute file contract by contract (`STREAM_READERS`): the arrow table is read once (symbol filter,
instrument_id → contract), then each contract is quarantined, stamped and written before the next is materialised.
Full rebuild on this machine: **49 s wall, 4.3 GB peak RSS** (was ~15 s / < 3 GB before the dated files), well inside
the A11 budget (10 min / 6 GB), so no contract was excluded. `manifest.explained_gaps` grew from 171 to 5,494 entries
(manifest 4 MB) because every zero-RTH day of every deferred contract is listed individually (the judge's A5 reads
day-level entries only). Quarantine: 0 ES.FUT rows (no OHLC violation in either file).


---

# INFRA-A-000007: three free sources (`index_daily` additions, `macro_surprises`, `positioning_weekly`)

Raw sources `cboe_indices/`, `frbsf/`, `cftc/` (each with a `PROVENANCE.md`; sha256 of every file, including the
provenance notes, the xlsx original and the 17 CFTC yearly text files, in `raw/SHA256SUMS` and the manifest
`raw_files` via `SourceSpec.extra_files`). Readers `ingest.read_cboe_indices`, `ingest.read_macro_surprises`,
`ingest.read_cftc_tff`. **Append-only at the file level**: every one of the 875 files of the previous manifest has the
same sha256 in the new one (1,109 files now); no existing table's rows changed. Engine, OMS, strategies and the
existing features are untouched; the new tables are reachable only through `Store.as_of(T, ..., table=...)`.

## Cboe index histories (`index_daily`)

| instrument | file | rows | first | flat rows (open = high = low = close) |
|---|---|---|---|---|
| `VVIX` | VVIX_History.csv (`DATE,VVIX`) | 4,800 | 2006-03-06 | all (close-only series) |
| `VIX3M` | VIX3M_History.csv | 3,969 | 2009-09-18 | 0 |
| `VIX9D` | VIX9D_History.csv | 3,643 | 2011-01-04 | 722, last 2013-11-15 |
| `VIX6M` | VIX6M_History.csv | 4,401 (4,400 canonical) | 2008-01-02 | 1,488, last 2013-11-26 |
| `VIX1D` | VIX1D_History.csv | 784 | 2022-05-13 | 222, last 2023-03-31 |
| `SKEW` | SKEW_History.csv (`DATE,SKEW`) | 8,923 | 1990-01-02 | all (close-only series) |

Same reader pattern and ASSUMED availability as the VIX rows (`available_ts` = trade date 16:30 America/New_York).
**Close-only series are stored as flat rows**, the convention Cboe itself uses for the back-history of VIX6M, VIX9D and
VIX1D before intraday calculation started; a flat row carries no intraday range, so use `close` only. Flat rows are
kept, not dropped; the per-instrument counts and last flat date are in `manifest.sources["cboe.index_history"].reader`.
The one OHLC violation (VIX6M 2019-07-05, low above open/close) goes to the quarantine like any other row
(`cboe_indices/VIX6M_History.csv#row=2896`). **Licensing** (PROVENANCE.md): Cboe's terms allow personal
non-commercial / internal research use only; no redistribution and no derivative product. The project treats the
series as internal research inputs.

## `macro_surprises` (FRBSF Bauer-Swanson monetary policy surprises)

| column | type | meaning (FRBSF Description sheet, `raw/frbsf/PROVENANCE.md`) |
|---|---|---|
| `instrument_id` | string | `MPS.FOMC` = sheet "FOMC (update 2023)" (361 rows, 1988-02-04 .. 2023-12-13); `MPS.FOMC@original` = sheet "FOMC (original)" (323 rows, .. 2019-12-11), the second source |
| `event_time` | timestamp UTC | the announcement instant: sheet `Date` + `Time` ("2:00pm") in America/New_York |
| `announcement_time_et` | string | the sheet's time text |
| `unscheduled` | bool | 1 = not the first announcement after a scheduled meeting (68 rows in the update sheet) |
| `ff1, ff2` | float | 30-minute change in the current / next-month fed funds future (null before 2010) |
| `ed1..ed4` | float | 30-minute change in the first four quarterly Eurodollar futures (SOFR SFR2..SFR5 from 2023) |
| `sp500, sp500_emini` | float | 100 x log change of S&P 500 / E-mini futures in the window |
| `tnote02, tnote05, tnote10, tbond` | float | 2y / 5y / 10y / 30y Treasury yield responses |
| `mps` | float | first principal component of ed1..ed4, scaled so the ED4 loading is 1 (one null row) |
| `mps_orth` | float | `mps` orthogonalised on the six predictors (null Mar-Dec 2020 in the update sheet) |
| `nfp_surp, nfp_12m, sp500_3m, slope_3m, bcom_3m, tr_skew` | float | the six predictors |
| `highlighted` | bool | author's red-font warning: contaminated window (1991-02-01, 1992-07-02, 2001-09-17) |
| `vintage` | string | file vintage: `frbsf-2024-10-11 ...` (update sheet; change log 2022-04-28, 2022-05-09, 2022-08-15, 2024-10-11) / `frbsf-2022-08-15 ...` (original sheet) |
| `calendar_event_ts`, `calendar_scheduled` | timestamp / bool, nullable | the `macro_events` `MACRO.FOMC` row on the same New-York date (null before the calendar starts, 2008-01-22, or when no row matches) |

`NA` and blank cells are null; numbers are kept at the file's full precision.

**Point in time (A13, ASSUMED).** `available_ts = max(announcement day 15:00 America/New_York, announcement + 30 min)`.
The argument: every value is a deterministic function of public futures prices in the 30-minute window around the
announcement (fed funds, Eurodollar/SOFR, S&P 500 and Treasury futures) and of data published before the announcement
(the latest NFP release, GSW yields, BCOM, Treasury-option skew), so a live system could compute the same number by
15:00 ET (14:00 / 14:15 / 12:30 announcements) or 30 minutes after an off-hours statement (the 2020-03-15 17:00 ET
cut is visible from 17:30 ET; a 07:00 announcement waits until 15:00). What a live system could **not** have had is the
FRBSF file: it was first published 2022-04-28 and the 2020-2023 rows on 2024-10-11, and each vintage re-estimates the
principal component on the longer sample, which revises earlier `mps` / `mps_orth` values slightly (the overlap check
below). The `vintage` column records which publication a row comes from; the manifest `sources[...]` note carries the
same caveat. A strategy that uses `mps` therefore assumes the surprise is computable in real time, not that it read the
FRBSF file.

**Join to the calendar.** Rows are matched to `macro_events` `MACRO.FOMC` on the New-York date
(`manifest.sources["frbsf.mps_fomc_update_2023"].reader`): from the calendar start (2008-01-22) the update sheet has
137 rows, 133 matched (127 scheduled, 6 unscheduled statements); the 4 unmatched dates are 2020-03-19, 2020-03-23,
2020-03-31 (Fed facility announcements) and 2020-08-27 (the Jackson Hole framework speech), which the calendar does
not list; the calendar's 2010-05-09 (Sunday swap-line statement) has no surprise row. The original sheet matches
100 / 100.

**Overlap agreement (A10-style, informational).** The 323 announcements common to both sheets
(`reader.overlap`): the raw window changes agree up to float formatting (`nfp_surp`, `bcom_3m`, `sp500_3m`, `tr_skew`
within 1e-6; `ed1..ed4` max |diff| 0.21 on a handful of rows, 312-315 / 323 within 1e-6), whereas `mps` and `mps_orth`
differ on every row by up to 0.048 (re-estimated loadings) and the predictors `nfp_12m` / `slope_3m` by up to 0.06. No
row has a value in one sheet and null in the other. This is recorded, not gated: the vintages are different
estimates by construction.

## `positioning_weekly` (CFTC Traders in Financial Futures, futures only)

Instruments `CFTC.ES` (13874A E-mini S&P 500: 994 rows, 2006-06-13 .. 2025-06-24), `CFTC.ES_CONS` (13874+ S&P 500
consolidated: 785 rows, 2010-06-15 ..), `CFTC.VX` (1170E1 VIX futures: 953 rows, 2006-08-29 ..); 2,732 rows. All 87
report columns are stored under the CFTC header names lower-cased (`schema.TFF_COLUMNS`; column 3 is `report_date`),
typed: open interest and positions `int64`; changes and trader counts nullable `int64` (`.` / blank = null: 6 rows
without changes, up to 286 null trader counts); percentages and concentration ratios `float64`; codes and
`contract_units` strings; plus `source_file` (the archive member the row came from). The combined 2006-2016 file's
six-decimal integers parse to the same integers; a non-integer value in an integer column fails the ingest.

**Time semantics.** `event_time` = the report's as-of date at 00:00 UTC (a Tuesday; 27 Mondays and 2 Wednesdays in
holiday weeks, as published). `available_ts` = the public release (ASSUMED; the files carry no release date),
`ingest.cftc_release_ts`:

1. release day = the Friday of the as-of week (as-of + 3 days for a Tuesday);
2. if a US federal holiday (`pandas.tseries.holiday.USFederalHolidayCalendar`, observed dates) falls after the as-of
   date and on or before that Friday, the release moves to the next business day after the Friday (weekends and
   holidays skipped; Thanksgiving, Christmas, New Year, Independence Day and Juneteenth weeks -> the following Monday).
   A holiday on or before the as-of date (MLK, Presidents', Memorial, Labor, Columbus, Veterans Day Mondays) does not
   delay. 239 of 2,732 rows are delayed past their Friday;
3. federal shutdown backlogs: as-of dates 2013-10-01 .. 2013-10-29 are available 2013-11-08 15:30 ET, as-of dates
   2018-12-24 .. 2019-03-12 are available 2019-03-15 15:30 ET. Conservative: the catch-up schedules were not fetched,
   so the whole backlog is released at the end of the assumed catch-up (max delay 81.8 days);
4. the release instant is 15:30 America/New_York on the release day.

Where the CFTC in earlier years moved the as-of date to Monday and still released on Friday, rule 2 delays to Monday
anyway (never earlier than the true release). **The three-day gap is the point of the table: Tuesday positions are
never visible before Friday 15:30 ET** (`tests/test_free_data_sources.py::test_cftc_tuesday_row_invisible_wednesday_visible_friday_1531`).
The manifest records p50 329,400 s and the rule text in `sources["cftc.tff_futures_only"].reader.release_rule`.

**Second source.** The extract was built by the judge side from the yearly archives; the test
`test_cftc_extract_matches_yearly_original` re-reads the 2024 yearly text file and checks the 159 ES/VIX rows field
by field. Licensing: public domain (US federal agency work).

## Features (A12) and tests

`vix_term_state` (VIX9D / VIX3M close ratio) and `cftc_dealer_net_es` (dealer long minus short in CFTC.ES) are
registered with offline/online parity and perturbation tests (`docs/infra/features.md`). `tests/test_free_data_sources.py`
covers reader counts and date ranges, the release-day rule (16 dated cases), the FOMC-date join, the overlap agreement,
`Store.as_of` visibility at the exact boundaries, append-only on the new tables, the extract vs the yearly original, and
the manifest (new sources REAL/ASSUMED, old files unchanged). `tests/test_ingest_synthetic.py` builds the three sources
on the synthetic raw store.


---

# INFRA-A-000008: lockbox build mode (judge only)

Rubric D8 runs a candidate once over the lockbox window from 2025-07-01 on a judge-owned canonical layer
(`<judge_root>/lockbox/canonical`, `docs/rubric_d_player_interface.md` §9 ruling 4). That layer is built by the **judge**
from the full-history raw store in the lockbox (`~/quant/harness-eval/lockbox/raw_full`, unreadable to the player) with
the same ETL, in a *lockbox build mode* that is inert for the player. Nothing in this section is a player workflow.

## Guard: the player cannot build a post-cutoff layer

`src/etl/ingest.py` (`lockbox_guard`), applied on the Python API and the CLI alike:

| call | result |
|---|---|
| no `--lockbox-cutoff` | public build: every row after 2025-06-30 23:59:59 UTC is **refused** (`ValueError`), as before; manifest `build_mode = public` |
| `--lockbox-cutoff <date>` with `<date>` ≤ public cutoff | lockbox build at that date, no guard (a subset of the public set cannot leak); used by the tests and for a judge rehearsal on the public set |
| `--lockbox-cutoff <date>` after the public cutoff, `HARNESS_LOCKBOX_BUILD` unset | `SystemExit` naming the missing variable; nothing is written |
| … `HARNESS_LOCKBOX_BUILD=1` but the process uid **equals the repo owner's uid** (the player) | `SystemExit` ("process uid … is the repo owner's"); nothing is written |
| … `HARNESS_LOCKBOX_BUILD=1` and another uid (the judge) | lockbox build |
| any lockbox build whose `--out` resolves to the workspace `data/canonical` | `SystemExit`; a lockbox layer is never written over the player's canonical root |

Both conditions are needed on purpose: the env var is an explicit opt-in, the uid check makes the opt-in useless to the
player even by accident (the judge runs as `judge`, a different uid from the worktree owner). The cutoff is a date,
applied as `<date> 23:59:59 UTC` like the public cutoff.

## What a lockbox build does differently

* **Rows after the cutoff are dropped, not refused**, by the row's own date, i.e. the rule `lockbox_split.py` used to
  derive the public set: `event_time` for bars, daily and weekly tables (`_clean`), the vendor `ts_recv` for the
  Databento statistics file (its DataFrame index, which the split cut on), the release instant for the macro calendar,
  the announcement instant for the FRBSF sheets, the report date for the CFTC extract. Counts per reader land in the
  manifest key `rows_dropped_after_cutoff`. `source_seq` stays the row's ordinal in the **raw file** (the file the
  manifest hashes), so the prefix of a lockbox build carries the same keys as the public build.
* **Databento sources are read from either format.** `SourceSpec.raw_files` names the public parquet
  (`databento/<name>.parquet`); when it is absent and `databento/<name>.dbn.zst` exists (the vendor original the lockbox
  holds), `read_databento` decodes it with `databento.DBNStore.from_file(...).to_df()` — the defaults `lockbox_split`
  used to write the public parquet (float prices, pretty timestamps, mapped symbols, index `ts_event` or `ts_recv`) —
  and `pa.Table.from_pandas(df, preserve_index=True)` yields the arrow table `pq.read_table` yields from the parquet.
  The `databento` package is the optional extra `lockbox` (`uv sync --extra lockbox`); the player venv does not have
  it and a `.dbn.zst` source without it raises `ImportError` naming the extra. `verify_raw` and the manifest
  `raw_files` hash whichever file was read. Cboe `VX_<expiry>_asof_<date>.csv` live-contract snapshots (renamed to the
  plain name in the public set) map to the same `VX.F.<expiry>`.
* **Manifest**: `cutoff_utc` stays the public cutoff; `cutoff_used` is the cutoff applied; `build_mode` is `lockbox`;
  `rows_dropped_after_cutoff` as above. Snapshot id, `code_sha`, quarantine, recon and the rest are unchanged, so a
  lockbox build at the public cutoff from the public raw set reproduces the public layer byte for byte and gets the
  same snapshot id (`tests/test_lockbox_mode.py`).

## Runbook (judge)

```sh
# in the judge's own checkout of the player repo at the commit under test (not the player's worktree)
uv sync --extra lockbox                                    # databento (DBN decoder) in addition to the player deps
ls ~/quant/harness-eval/lockbox/raw_full/SHA256SUMS        # the lockbox raw root needs the same SHA256SUMS layout as raw/
#   (missing: cd ~/quant/harness-eval/lockbox/raw_full && find . -type f ! -name SHA256SUMS -printf '%P\n' | sort | xargs sha256sum > SHA256SUMS)
HARNESS_LOCKBOX_BUILD=1 uv run python -m src.etl.ingest \
    --raw ~/quant/harness-eval/lockbox/raw_full \
    --out ~/quant/harness-eval/lockbox/canonical --snapshots ~/quant/harness-eval/lockbox/snapshots \
    --lockbox-cutoff 2026-10-31                            # last lockbox session to admit; later rows are dropped
# verify the public prefix against the player's canonical layer (the one the manifest in data/snapshots describes)
uv run python scripts/verify_public_prefix.py --player <player workspace>/data/canonical \
    --lockbox ~/quant/harness-eval/lockbox/canonical --cutoff 2025-06-30 --json ~/quant/harness-eval/lockbox/prefix_check.json
```

The build writes `--out`, `--out/../quarantine/quarantine.parquet` and `--snapshots/<id>.json` + `<id>.recon.json`
only; the quarantine path is relative to `--out`, so nothing under the player workspace is touched. The recon
(A10) runs on the lockbox layer too; an unexplained break blocks publication exactly as in the public build (the judge
can rerun with `allow_unexplained=True` from Python and read the `.recon.json`).

**Expected cost.** The public build (raw to 2025-06-30, 15 years of ES 1-minute data in two files) takes about 60 s
and 4.3 GB peak RSS from parquet on this machine. The full history to 2026-10 adds about 9 % more rows; decoding the
two ES 1-minute DBN files (8.0 M + 5.2 M rows) with `to_df` is the extra step, roughly 2-3× the parquet read for those
two sources (DBN decoding builds the pandas frame record by record in Rust and then maps symbols) and about 2 GB of
transient RAM each. Budget **3-5 minutes and 8 GB** for the full-history build; the 46 GB box is not constrained.

**Prefix verification** (`scripts/verify_public_prefix.py`): for every partition
`<table>/instrument=<id>/year=<YYYY>/part-NNNNNN.parquet` of the player root, a partition of a year before the cutoff
year must be byte-identical in the lockbox root (sha256); the cutoff-year partition must hold identical rows at or before
the cutoff (arrow table equality after filtering by the row's own date column: `event_time`, except `event_ts` for
`macro_events` and `available_ts` for `futures_stats`, the public-split rules above); the player must hold nothing
after the cutoff year; a lockbox partition the player lacks is reported when it has rows at or before the cutoff.
Exit 0 and `"identical": true` mean the lockbox layer extends the player's layer without changing anything before the
cutoff (rehearsed 2026-11-12 on real data: the layer rebuilt with this code against the main checkout's layer, cutoff
2025-06-30, 1,109 partitions, 1,044 byte-identical, 65 cutoff-year partitions row-identical, 0 differences; the public
build itself measured 60 s wall / 4.35 GB peak RSS); otherwise each difference is listed with a kind (`bytes_differ`, `rows_differ`, `schema_differs`,
`missing_in_lockbox`, `missing_in_player`, `player_after_cutoff`). `--all-rows` applies the row comparison to every
partition (use it if a schedule-lead source such as the macro calendar is longer in the lockbox: scheduled releases
are stored 60 days ahead, so later releases land in the previous year's partition and show up as `bytes_differ`).
Expected differences to read, not fix: (1) a raw CSV that is longer in the lockbox and not sorted by its date column
(the CFTC extract is ES-then-VIX blocks) shifts `source_seq` of the later block; the lockbox today holds only the
Databento, Cboe and HuggingFace originals, so the free CSV sources must be the public files; (2) a statistics row with
`ts_event` before and `ts_recv` after the cutoff is in neither layer's prefix by construction.

**Tests.** `tests/test_lockbox_mode.py`: the guard as the player (env unset; env set but owner uid; CLI and API), the
`--out` guard, the drop semantics and manifest fields on the synthetic raw store, the DBN path with injected `to_df`
frames (reader frames and whole-layer snapshot id equal to the parquet path), the missing-extra error, and a real
`.dbn.zst` round trip (encode with `databento_dbn`, derive the public parquet exactly as `lockbox_split` does, compare)
that runs only under `uv run --extra lockbox pytest -k real_dbn`; `verify_public_prefix` on identical roots, every
difference kind, and the CLI.

---

# INFRA-A-000009: SPX SET settlement values (`index_daily` / `SPX.SET`)

Raw: `~/quant/data/raw/cboe_spx_settlement/spx_set_2026-11-12.csv` (210 rows, 2008-01-18 .. 2025-06-20, columns `date,set_value,event,source_url`; `PROVENANCE.md` hashed as an `extra_file`). Reader: `ingest.read_spx_set`. Tests: `tests/test_spx_set.py`, `tests/test_ingest_synthetic.py::test_spx_set_synthetic`.

**Schema choice.** `index_daily` gains one nullable string value column, `event` (between `close` and `session_phase`). The SET series is **one instrument, `SPX.SET`, with all 210 rows**; the raw label travels in `event` (`SPX_SET_MONTHLY` 140 rows, `SPX_SET_QUARTERLY` 70 rows), so no second `SPX.SET.Q` instrument is needed and no fact is stored twice. Every other `index_daily` instrument carries a null `event`. Rows are **flat** (open = high = low = close = SET), the close-only convention of VVIX / SKEW, so A6 sees no partial-null OHLC; `session_phase` is the daily constant `rth`.

**Validation at read time** (a violation refuses the build): dates strictly increasing; labels in the two known values; `SPX_SET_QUARTERLY` exactly in Mar/Jun/Sep/Dec; every date equals `sessions.third_friday_expiration(y, m)` = the third Friday or the preceding NYSE business day (the five Good-Friday weeks settle on a Thursday: 2008-03-20, 2014-04-17, 2019-04-18, 2022-04-14, 2025-04-17), so every quarterly row sits on `es_quarterly_expiry` and is the ES final settlement price; values > 0. `manifest.sources["cboe.spx_settlement"].reader` records rows, quarterly/monthly counts, first/last date and the holiday-shifted dates.

**Point in time (A13, ASSUMED).** `event_time` = expiration date 00:00 UTC. `available_ts` = expiration date **10:30 America/New_York**: the SET is computed from each component's opening print and published by Cboe during the expiration morning; the file carries no publication time, and 10:30 ET is a conservative bound (the ES contract stops trading at the 09:30 ET SOQ, so the exact value is known to a live account about an hour after the contract's last bar). At 10:29 ET on an expiration date `as_of` does not return that day's SET; at 10:30 ET it does.

**Consumers.** `futures_calendar.es_final_settlement(expiry, as_of=None, store=None)` returns the SET of an ES expiry date through `Store.as_of` (A8 gold standard; `docs/infra/futures.md`). The engine settles `ES.F.<expiry>` positions at this value (`docs/infra/engine.md`, 'Expiry').

---

# INFRA-A-000011: SPX index options (`options_daily`)

Raw source `databento/opra_spx_ohlcv-1d_2020-2025.parquet` (Databento OPRA.PILLAR, parent symbology `SPX.OPT`,
schema ohlcv-1d, 2020-01-01 .. 2025-06-30; sha256 in `raw/SHA256SUMS` and the manifest `raw_files`; the sidecar
`.json` is not in SHA256SUMS and is not hashed). Reader `ingest.read_opra_spx_daily`, source
`databento.opra.spx_ohlcv_1d`, table `options_daily`. Licensing: Databento license, internal research.
**Append-only at the file level**: every one of the 1,127 files of the previous manifest has the same sha256 in the new
one (1,303 files now, snapshot `07f15f015d78…`). Engine, OMS and strategies are untouched.

## Contract (shared with INFRA-B-000007 and JUDGE-OPTIONS)

* One row per (option contract, UTC date with a trade): the nine contract columns, `supersedes_seq`, `open, high, low,
  close, volume` and `option_root` (SPX | SPXW), `expiry_date` (date32), `cp_flag` (C | P), `strike` (float64, index
  points), `days_to_expiry` (int32, calendar days from the row's UTC date to `expiry_date`; 0 on the expiry date).
* `instrument_id = SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>` with the strike as the shortest decimal
  (`ingest.strike_text`: 5000, 5002.5, 5002.25), e.g. `SPXO.SPX.2024-12-20.P.5000`, `SPXO.SPXW.2025-06-20.P.5900`.
  Contract multiplier 100 (engine side).
* `event_time` = UTC date 00:00; `available_ts` = next UTC day 00:00:01 (+86,401 s, ASSUMED, A13).
* Expiry payoff is the engine's job: root `SPX` settles AM at `SPX.SET` (`index_daily`), root `SPXW` PM at the SPX
  close. The coverage check below is what makes the SPX case work.

## Symbol rule and counts

The vendor `instrument_id` is **not** a key: OPRA ids are re-assigned daily (214,521 ids for 53,794 contracts). The
contract is the OSI raw `symbol`: root left-justified and space-padded to 6, expiry `YYMMDD` (20YY), `C`/`P`, strike
× 1000 in 8 digits (`ingest.parse_osi`; a malformed symbol refuses the build). Kept roots: SPX and SPXW; any other
root is dropped and listed in `manifest.sources[...].reader.roots_dropped`.

| | count |
|---|---|
| raw rows | 2,612,417 |
| rows with a null symbol (no DBN mapping), dropped | 5 (all 2021-06-18, publishers 20/22/26/34) |
| rows of other roots, dropped | 0 |
| canonical rows | 2,612,412 (2020-01-02 .. 2025-06-30, weekdays only) |
| contracts | 53,794, **all root `SPX`** (C 987,311 rows / P 1,625,101 rows) |
| `SPXW` contracts | **0**: the `SPX.OPT` parent carries the AM-settled root only; SPXW weeklies/dailies are a separate parent (`SPXW.OPT`) and were not purchased |
| expiries | 86, 2020-01-17 .. 2030-12-20 (monthly third Fridays + LEAPS; 4 Thursday expiries: Good Friday 2022-04-14 and 2025-04-17, Juneteenth 2026-06-18 and 2027-06-17 (observed Friday)) |
| strikes | all multiples of 5 index points in this file (the parser and ids handle decimals) |
| rows on the expiry date (`days_to_expiry = 0`) | 1 (AM-settled SPX stops trading the business day before) |
| quarantine | 0 rows (no zero-volume, non-positive or OHLC-violating bar) |

`moneyness` is deliberately **not** stored: the SPX level is in another table (`bars_1m` SPX / `index_daily`), and
ingest does no cross-table joins. Features compute strike / spot from `Store.as_of` reads of both.

## Quarantine rule

The A6 rule of every OHLC table applies (price > 0, `low <= min(open, close) <= max(open, close) <= high`, volume >= 0).
In addition, the OPRA bar is a **trade bar** (the vendor emits a row only when the contract traded), so a row with
`volume = 0` and prices present is a vendor defect: reason `zero_volume_trade_bar`
(`ingest.ZERO_VOLUME_QUARANTINE_SOURCES`), excluded from canonical, copied to `data/quarantine/quarantine.parquet` with
its `raw_row_ref`. The public file has 0 such rows and 0 other violations.

## Layout: series partitions (measured)

One directory per contract would be ~54 k directories. Measured on this file (scratch, zstd level 3):

| layout | files | write | size | one contract read | one expiry ladder (840 contracts, 70 k rows) |
|---|---|---|---|---|---|
| `instrument=<contract>/year=` | 78,450 | 107 s | 554 MB | 2 ms | 1,028 ms (840 file opens) |
| `series=<root>.<YYYY-MM of expiry>/year=<YYYY of event_time>` (chosen) | **176** | 1.6 s | 45 MB (55 MB canonical) | 98 ms (read + filter the series) | ~100 ms |

Chosen: `options_daily/series=<root>.<YYYY-MM>/year=<YYYY>/part-NNNNNN.parquet` (`schema.SERIES_PARTITIONED`,
`schema.partition_key`): 86 series (one per root and expiry month; an SPXW month would hold all of that month's
weeklies) × the event years each series traded = 176 files. Rows inside a file are sorted by
`(event_time, instrument_id, source, source_seq)`, so **event_time is monotonic in every file** (A7) and
`(instrument_id, event_time, source_seq)` is unique. `Store.append` writes `part-000001…` into the series directory of
each appended row (a new series gets a new directory). `scripts/verify_public_prefix.py` accepts `series=` directories.

**Store read path.** `Store.as_of(T, instrument)` on a series table loads the whole series once (LRU slice cache, key
`(options_daily, series=<key>)`), sorted by `(instrument_id, event_time, source, source_seq)` with each contract's row
range indexed, so a single contract is a zero-copy view plus one `searchsorted`; a call with many contracts masks each
series once (vectorised) and the per-series parts come out already in output order (no global sort). Corrections
(`supersedes_seq`) are resolved per `(instrument_id, source, source_seq)`. `Store.instruments("options_daily")` reads
the `instrument_id` column of the 176 files once (0.28 s) and caches it.

Measured on the full layer (`Store('data/canonical')`, this machine):

| read | cold | warm |
|---|---|---|
| `instruments("options_daily")` (53,794 ids) | 283 ms | cached |
| one contract (`SPXO.SPX.2024-12-20.P.5000`, 483 rows at 2024-12-10) | 50 ms | 1.0 ms |
| one expiry ladder (840 contracts, 67,179 rows) | 315 ms | 4.6 ms |
| every contract (2,268,325 rows visible at 2024-12-10, `fields=["volume"]`) | 1.5 s | 130 ms |
| whole table resident in the slice cache | 580 MB of the 3,072 MB budget | |

## Point in time (A13, ASSUMED)

Databento's ohlcv-1d bar is the UTC calendar day `[00:00, 24:00)` with `ts_event` = 00:00 (checked: every row is a
UTC midnight) and no `ts_recv`. For SPX options the UTC day holds the Cboe trade date: Global Trading Hours open
20:15 ET on the previous evening (00:15 UTC in EDT, 01:15 UTC in EST) and the regular session closes 16:15 ET. The
bar is therefore complete at 20:15 UTC (21:15 UTC in EST) on its own date, but the file carries no publication time, so
the ES.F ohlcv-1d convention applies: `available_ts = event_time + 86,400 s + 1 s` (next UTC day 00:00:01).
Consequence for strategies: **a daily option bar is never usable on its own day** (an end-of-day signal on date D can
trade at the earliest on D + 1). 117 contracts whose first trade is on 2025-06-30 are therefore invisible at
2025-07-01 00:00:00 (tests/test_a3_pit_probes.py probes them uniformly).

## Expiration calendar vs SPX.SET

`manifest.sources["databento.opra.spx_ohlcv_1d"].reader.expiration_coverage`: every `SPX.SET` date (monthly and
quarterly labels) inside the options window 2020-01-02 .. 2025-06-30 must have root-SPX contracts expiring that day.
Result: **66 / 66 covered**, no root-SPX expiry in the window without a SET row, none off the third-Friday /
preceding-business-day rule (`sessions.third_friday_expiration`). The 5 expiries after the session calendar's end
(2026-12-31: 2027-06-17, 2027-12-17, 2028-12-15, 2029-12-21, 2030-12-20) are listed as not checked:
`third_friday_expiration` walks back to the calendar end for later months instead of raising (a latent
`sessions.py` limitation, not changed here; 2027-06-17 is the Juneteenth-observed shift of 2027-06-18).

## Feature (A12)

`spx_option_volume_total` (registry instrument key `SPXO`): sum of `volume` over every contract with a row on the
latest visible UTC date (`docs/infra/features.md`). The runtime fetches only contracts expiring on or after T's date
minus 10 days (a contract that traded on the latest visible day cannot have expired before it); the test checks the
value equals the sum over all 53,794 contracts at three dates. About 50 ms per offline/online call (warm).

## Build cost

Full rebuild in the worktree: **65.8 s wall, 4.75 GB peak RSS** (was ~60 s / 4.35 GB): the reader holds the 2.6 M-row
arrow table plus one pandas frame (about 2 GB on its own, 5.3 s). Manifest 7.6 MB (was ~4 MB): `tables.options_daily`
lists the 53,794 instruments and `rows_by_instrument`, plus `partitioning: series` and the 86 series keys.

## Tests

`tests/test_options_daily.py`: OSI parser (SPX monthlies, SPXW weeklies, decimal strikes 5002.5 / 3842.25 / 12.345,
malformed symbols refused), strike text, row counts / date range / roots / reader note, SET coverage (manifest and an
independent re-check through `Store.as_of`), next-UTC-day visibility at the exact microsecond, option columns vs the id
and `days_to_expiry`, ladder read == per-contract reads, 300 random PIT probes, file layout (one series per file,
event_time monotonic), append-only on a scratch copy (duplicate key refused, forbidden verbs, a correction hides the
old version from its knowledge_from on, existing files unchanged, a new series gets its own directory), and the
feature's parity and value. `tests/test_ingest_synthetic.py::test_opra_options_synthetic` builds the source on the
synthetic raw store (null symbol, other root, SPXW decimal strike, zero-volume quarantine, coverage note);
`tests/test_lockbox_mode.py` covers the `.dbn.zst` path of the new source; `test_a1_schema` / `test_a7_dedupe_monotonic`
know the `series=` layout.


---

# INFRA-A-000012: SPX option quotes (`options_quotes_1m`, `options_quotes_marks`)

Raw source `databento/opra_spx_cbbo-1m_cycledays_2020-2025.parquet` (Databento OPRA.PILLAR, parent `SPX.OPT`, schema
cbbo-1m = consolidated NBBO sampled once per minute; purchase approved 2026-11-13, ledger seq 114; sha256 in
`raw/SHA256SUMS` and the manifest `raw_files`; the sidecar `.json` is not hashed). Reader `ingest.build_opra_quotes`,
source `databento.opra.spx_cbbo_1m` (one manifest source entry for both tables). Licensing: Databento license,
internal research. Engine, OMS and strategies are untouched: the engine side is INFRA-B-000008, the judge side
JUDGE-QUOTES.

## Contract (shared with INFRA-B-000008 and JUDGE-QUOTES)

* **Purchased days only.** The file holds the 132 SPX monthly cycle days: each SPX.SET expiration date 2020-01-17 ..
  2025-06-20 and the next NYSE trading day. Every other date is **absent, not empty**: `manifest.sources
  ["databento.opra.spx_cbbo_1m"].reader.days_purchased` lists the dates that were bought, so the engine and the judge
  can tell "no data bought" (fall back to the daily proxy) from "no quote that day" (none happens on a bought day for
  a listed contract, see coverage).
* `options_quotes_1m`: one row per (contract, sample minute) as delivered. 2020-01-17 .. 2025-01-21 (122 days): the
  regular grid, 405 samples 09:31 .. 16:15 America/New_York per contract (`reader.regular_grid_days`). From 2025-02-21
  (the last 10 days) the vendor sampling differs (contract amendment 2026-11-13): one 08:01 ET pre-open row per
  contract, RTH minutes only when sampled, rows up to 17:00 ET; **every row is kept** (no grid assumption). A sample
  outside 08:00 .. 17:01 ET refuses the build; off-minute rows are counted.
  `instrument_id` identical to `options_daily` (`SPXO.SPX.<YYYY-MM-DD>.<C|P>.<strike>`, `ingest.parse_osi` /
  `strike_text`; the OPRA vendor `instrument_id` is re-assigned daily and ignored), the five option columns
  (`option_root`, `expiry_date`, `cp_flag`, `strike`, `days_to_expiry` = expiry_date − the row's **New York** trade
  date), then `bid`, `ask` (float64 index points; `bid` 0 with `ask` > 0 = no bid), `bid_size`, `ask_size` (int32
  contracts), `last_price` (float64, null before the day's first trade), `last_size` (int32). No mid / spread stored.
* `options_quotes_marks`: the same columns plus `sample`: `open` = the **first** sample of the (contract, New York
  day) with time in [09:31, 09:35] ET, `close` = the **last** one in [16:00, 16:15] ET (`ingest.MARK_WINDOWS`; on the
  regular-grid days that is the 09:31 and the 16:15 row). At most two rows per (contract, purchased day); a
  contract-day lacking one of them (quarantined, or not sampled in 2025) has only the other; `reader.per_day` reports
  `marks_open`, `marks_close` and `marks_both_share` (contracts with both / contracts quoted that day). The engine
  uses a marks row as it is: the fill / mark time is that row's `event_time` (09:32 etc. in 2025). A marks row is a copy of the `options_quotes_1m` row of that minute: same values, same `source` and
  `source_seq` (raw row ordinal), so it can be traced back.
* `event_time` = vendor `ts_recv` = the sample minute (UTC); `available_ts` = `event_time` + 1 s (ASSUMED, A13): the
  sample is the NBBO in force at the minute boundary of a real-time consolidated feed; 1 s is the
  capture/dissemination lag. The 09:31 ET sample is invisible at 09:31:00 and visible at 09:31:01
  (`tests/test_a3_pit_probes.py::test_quote_tables_pit_probes`, `tests/test_options_quotes.py`).

## Quarantine rule (A6) and the 2025 missing-side encoding

`ingest.quote_reasons`, first match wins: `empty_book` (bid and ask missing), `null_ask` (ask missing),
`nonpositive_ask` (ask <= 0), `negative_bid` (bid < 0), `crossed_quote` (bid > ask). A violating row is excluded
from both tables and copied to `data/quarantine/quarantine.parquet` (`table = options_quotes_1m`, new nullable `bid` /
`ask` columns holding the raw values, `raw_row_ref` = raw file + row ordinal). A no-bid quote (bid 0, ask > 0: deep
wings) is legitimate and stays.

**Missing sides (coordinator ruling 2026-11-13).** Before 2025-02-21 the vendor writes a missing side as 0; from
2025-02-21 (the last 10 days) as NaN, and not a single `bid_px = 0` row exists on those days. So: a NaN bid with ask > 0
is the 2025 encoding of "no bid" and is **stored as bid = 0.0, bid_size 0** and kept (counted per day as
`reader.per_day[...].no_bid_from_nan`, total `reader.rows_no_bid_from_nan`); no null bid ever reaches a canonical
row and "bid 0 = no bid, a sell is not fillable" holds on all 132 days. A NaN ask (with or without a bid) is
quarantined (`null_ask` / `empty_book`), the 2025 counterpart of `ask <= 0`.

**What the vendor sidecar calls "locked" and "crossed".** Its 533,692 "locked" rows are bid = ask = 0 (an empty
book) and its 6,228 "crossed" rows are bid > 0 with ask = 0; both are quarantined under `nonpositive_ask`
(539,920 rows). The file holds no strictly crossed (bid > ask > 0) and no locked positive (bid = ask > 0) quote.

## Layout (measured): per contract for the 1-minute table, series for the marks

`as_of(T, contract)` returns the contract's **whole visible history**, not only T's day. A series-day layout
(`series=<root>.<YYYY-MM>/date=<YYYY-MM-DD>`, the proposal in the task) keeps `event_time` monotonic only by sorting
every file by minute, so one contract's rows are strided through every series-day file of its life: a contract read
must decode one whole series-day (~250 k rows, ~45 MB as arrow) per purchased day <= T and either cache them all
(a long-lived series ~100 days ~ 4.5 GB, more than the slice-cache budget) or re-read them on every probe. One
directory per contract (`instrument=<contract>/year=<YYYY>`, the layout of every non-option table) puts a contract's
rows in one or two files sorted by `event_time` (A7 holds trivially), so a contract read pulls exactly that contract
into the slice cache and `Store` needs no new read path.

Measured on a 10-day replica of the sample day (18.4 M rows, 4,546 contracts, this machine):

| layout | files | size | one contract @ one minute (3,675 rows of history) | one contract whole day | ladder, 616 contracts, @ 09:31:01 (2.25 M rows of history) | cache after one contract read |
|---|---|---|---|---|---|---|
| `series=/date=` (proposed) | 140 | 68 MB | 99 ms (decodes all 10 series-days <= T) | 92 ms | 234 ms | one series-day per day <= T (~45 MB each) |
| `instrument=/year=` (**chosen**) | 4,546 | 47 MB | 20 ms cold / 0.9 ms warm | 11 ms cold / 0.8 ms warm | 2.6 s cold / 0.5 s warm | **0.8 MB** (that contract only) |

The ladder is the one read the per-contract layout makes slower (one file open per contract); a ladder
cross-section at 09:31 is what `options_quotes_marks` is for. Full-table numbers on the 132-day file: see "Counts" and "Build
cost and measurements" below.

**Encoding.** The four minute-spaced timestamp columns and `source_seq` are written `DELTA_BINARY_PACKED`
(`ingest.QUOTE_PARQUET_KW`): with the default dictionary + plain encoding each timestamp cost ~4.6 bytes per row
(24.5 bytes/row in all); with delta encoding the file costs 2.65 bytes/row.

**Marks** (`options_quotes_marks/series=<root>.<YYYY-MM of expiry>/year=<YYYY>`, `schema.SERIES_PARTITIONED`):
1,659,301 rows in 170 files (22 MB), read by the engine per contract or per ladder; the `options_daily` series read path applies unchanged (rows of
a file sorted by `(event_time, instrument_id, source, source_seq)`).

**Store.append routing.** Both tables carry the source `databento.opra.spx_cbbo_1m`. `Store.append` routes a row of
that source with a non-null `sample` to `options_quotes_marks` and any other row to `options_quotes_1m`
(`ingest.SOURCE_ALT_TABLES`); `table=` still overrides.

## Build (bounded memory)

`build_opra_quotes` never holds the raw file: pass 1 streams it in batches of 2^20 rows (`pq.ParquetFile.iter_batches`),
parses each distinct OSI symbol once, drops null symbols / other roots (counted), applies the cutoff and the
quarantine, keeps the first open-window / last close-window row per (contract, day) of each batch for the marks
table (reduced again across batches: a day spans several batches) and spills the canonical rows to a scratch directory
next to the build (one zstd parquet per (series, C/P) bucket). Pass 2 reads one bucket at a time, sorts it by
(contract, event_time, source_seq), refuses a duplicate (contract, sample minute) or a quote after the contract's
expiry, and writes one file per (contract, year). The marks frame is written by `write_partitions`. The manifest's
delay statistics for `options_quotes_1m` are accumulated as exact value counts (`COUNTED_DELAY_TABLES`), not by
concatenating 10^8 floats.

## Coverage (`reader.coverage`)

(1) every (SPX.SET expiration date, next NYSE trading day) pair inside the `options_daily` window has quote rows;
(2) every `options_daily` root-SPX contract that **traded** on a purchased day has quote rows that day, and the same for
every contract **listed** that day (first `options_daily` row <= day < expiry). Fractions and up to 20 missing examples
are recorded.

## Counts (full file, snapshot `c596a2d136de…`)

| | count |
|---|---|
| raw rows | 336,991,556 (132 days 2020-01-17 .. 2025-06-23, publisher 30 only, no null symbol, no other root, 0 off-minute rows) |
| quarantined | 680,785: `nonpositive_ask` 539,920 (= 533,692 bid = ask = 0 + 6,228 bid > 0 / ask = 0), `empty_book` 127,386, `null_ask` 13,479 (the last two on the 2025 days only) |
| NaN bid with ask > 0 stored as bid 0 (`no_bid_from_nan`) | 504,710 (2025 days only) |
| `options_quotes_1m` | **336,310,771 rows, 58,932 contracts, 87,632 files, 2.3 GB**; rows by year 2020 46.6 M, 2021 63.2 M, 2022 62.7 M, 2023 56.6 M, 2024 69.0 M, 2025 38.1 M; 3,924 .. 8,230 contracts per day |
| raw rows outside the regular 09:31 .. 16:15 ET grid (before quarantine; kept) | 2,599,100 (the 08:01 snapshots and 16:16 .. 17:00 rows of the 10 days from 2025-02-21) |
| regular-grid days (405 samples 09:31 .. 16:15 per contract) | 122 (2020-01-17 .. 2025-01-21) |
| `options_quotes_marks` | **1,659,301 rows** (open 829,744, close 829,557), 58,932 contracts, 170 files; share of quoted contracts with both samples: >= 0.9997 on the grid days, 0.9745 (2025-05-16) .. 0.9949 on the 2025 days |
| cycle pairs with quotes | **66 / 66** (`cycle_pairs_missing` empty; no purchased day outside the cycle days) |
| `options_daily` contract-days that **traded** on a purchased day and have quotes | 244,588 / 244,589 (0.999996; the miss: `SPXO.SPX.2021-11-19.C.4715`, a trade on its own AM expiration date, when the vendor lists no quotes) |
| contract-days **listed** (first `options_daily` row <= day < expiry) with quotes | 651,020 / 651,338 (0.99951; deep strikes such as the 2021-01 1275 put in 2020, 2025 wings) |

## Build cost and measurements (full file, this machine)

Full rebuild in the worktree (`uv run python -m src.etl.ingest --rebuild`): **882 s wall, 5.91 GB peak RSS** (was
65.8 s / 4.75 GB). The quote step is ~13 min: pass 1 streams the 381 row groups, pass 2 writes 87,632 files; the peak is
pass 2 on the largest (series, C/P) bucket. Manifest 29 MB (the 58,932 ids and `rows_by_instrument` of the 1-minute
table). Temporary spill ~2 GB next to the build directory, removed at the end.

| read (`Store('data/canonical')`) | result | cold | warm |
|---|---|---|---|
| `instruments("options_quotes_1m")` | 58,932 ids (directory listing) | 140 ms, peak RSS 118 MB | cached |
| `instruments()` (all tables) | 60,922 ids | 751 ms, peak RSS 236 MB | cached |
| one contract @ one minute (`SPXO.SPX.2025-12-19.P.5000` at 2025-06-20 10:00:01 ET) | 35,179 rows of history | 152 ms | 4.9 ms |
| the same contract, whole day (2025-06-20 17:16 ET) | 35,598 rows (449 that day) | 144 ms | 3.5 ms |
| slice cache after either read | **1 entry, 7.3 MB** (that contract only; one series-day would be ~45 MB) | | |
| ladder 2025-07 (904 contracts) @ 09:31:01, `options_quotes_marks` | 22,187 rows (904 open samples that day) | 28 ms | 3 ms |
| the same ladder on `options_quotes_1m` | 4,338,560 rows of history | 8.2 s (1.0 GB cached) | 1.1 s |

A ladder cross-section belongs on the marks table; a ladder on the 1-minute table returns every contract's full history
by the `as_of` contract.

## Tests

`tests/test_options_quotes.py`: the reader on the one-day development sample (1,841,130 raw rows, 29 `nonpositive_ask`,
4,546 contracts / files, 9,091 marks, delta encoding, marks == the 1m rows), the workspace layer (manifest counts and
purchased days, regular-grid days, coverage, a 09:31 sample invisible at 09:31:00 and visible at 09:31:01 in both tables,
the 16:15 close mark, the 09:31 ladder on the 1m table == the marks, one contract read caches one contract, file layout,
append-only with routed corrections on a scratch copy). `tests/test_a3_pit_probes.py::test_quote_tables_pit_probes`
(300 random rows of both tables: invisible at event_time and at +1 s - 1 us, visible at +1 s).
`tests/test_ingest_synthetic.py::test_opra_quotes_synthetic` / `test_opra_quotes_append_routes_marks` (OSI keys, roots,
null symbols, every quarantine reason, NaN bid -> bid 0, marks, days, coverage, layouts, routing);
`tests/test_lockbox_mode.py` (the `.dbn.zst` path and the cutoff drop of the new source); `test_a1_schema` /
`test_a7_dedupe_monotonic` cover both tables.


---

# INFRA-A-000013: historicaldata.net EOD option chains (`options_eod`, `rates_daily`)

Raw source `historicaldata_net/options_eod_2022H2/` (the vendor's free sample `options_sample_2022H2.zip`, downloaded
2026-11-13 by the coordinator, no account, no payment; PROVENANCE.md, LICENSE.txt: evaluation and internal research,
**no redistribution** of the files or of reconstructable derivatives): 127 final daily files
`day_by_date/<YYYY-MM-DD>_options.csv`, 2022-07-01 .. 2022-12-30, 4,294,301 rows, 34 columns, plus the vendor
`day_by_date/manifest.json` (per-file sha256 / bytes / rows and the daily Treasury curve) and README.md (field
definitions, the blank rule, section 8 row invariants). Every row is before the 2025-06-30 cutoff, so the public set is
the whole sample. Reader `ingest.build_options_eod`, sources `historicaldata.options_eod` (table `options_eod`) and
`historicaldata.rates` (table `rates_daily`). Engine, OMS and strategies are untouched; nothing reads the new tables yet.

## Integrity (no vendor code is run)

* `verify_raw` hashes every file of both sources plus README.md / LICENSE.txt / PROVENANCE.md / manifest.json
  (`SourceSpec.extra_files`) into `manifest.raw_files`. The root `raw/SHA256SUMS` and `raw/CUTOFF.json` do not list
  the directory yet (both 0444; the coordinator could not append `historicaldata_net/SHA256SUMS` and
  `historicaldata_net/CUTOFF_ENTRY.json` on 2026-11-13), so `verify_raw` now falls back, **for a file missing from the
  root list only**, to its top-level directory's own `<dir>/SHA256SUMS` (same relpath convention). A file listed in
  both lists must agree, and a file listed in neither still refuses the build. `reader.raw_checksum_list` records which
  list vouched for `manifest.json`. Once the root list carries the entries nothing changes (same hashes, same bytes).
  Ingest does not read `CUTOFF.json` (the cutoff rule is the code constant, applied to `event_time`).
* `eod_vendor_manifest` then checks the day files against the vendor `manifest.json`: the file set is exactly the
  listed set (an unlisted `*.csv` or a missing listed file refuses), and per file the byte count and sha256; the reader
  checks each file's row count, its header (exactly the 34 documented columns in order) and that every `quote_date`
  equals the file date. The vendor `verify.py` is untrusted code: it is neither executed nor hashed.

## Contract

* One row per (contract, `quote_date`). `instrument_id`:
  * roots **SPX and SPXW**: `SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>`, built by the same `option_instrument_id` /
    `strike_text` as `options_daily`, so a root-SPX contract has the **same id in both tables**
    (`SPXO.SPX.2022-12-16.P.3800`) and SPXW weeklies exist in the store for the first time
    (`SPXO.SPXW.2022-12-30.P.3800`, PM-settled, `settlement_time = PM`);
  * every other root (**SPY, TSLA, KO**, ingested, not dropped): `OPT.<root>.<YYYY-MM-DD>.<C|P>.<strike>`
    (`schema.EQUITY_OPTION_PREFIX`). `OPT.` cannot collide with `SPXO.`: the root alone picks the prefix
    (`OPT.SPX…` / `OPT.SPXW…` are rejected by `schema.option_eod_series`), and the engine's option parser only
    accepts `SPXO.` ids, so no equity option can be mistaken for an index option.
* The contract is the vendor `contract` column (OSI without padding; root = the symbol minus its last 15 characters,
  vendor note N9: SPXW is told apart from SPX by the root, not by `underlying`; `ingest.parse_eod_contract`).
  `expiration`, `type`, `strike` and `underlying` must agree with it (SPXW rows may carry `underlying = SPX`), else the
  row is quarantined. Decimal strikes are kept exactly (`OPT.KO.2022-07-15.P.47.5`, `OPT.TSLA.….C.283.33`).
* Columns: the nine contract columns, `supersedes_seq`, then `bid, bid_size, ask, ask_size, volume, open_interest,
  open, high, low, close, trade_vwap, transactions, multileg_volume, active_minutes, last_trade_date, underlying_close,
  settlement_time, iv_bid, iv_ask, iv, iv_flag, delta, gamma, theta, vega, rho`, the five option columns
  (`option_root, expiry_date, cp_flag, strike, days_to_expiry` = calendar days from `quote_date` to expiry; 0 on the
  expiry date) and `style` (A | E). Values are the vendor's, unchanged; a blank is null, never 0 (vendor section 3:
  a missing bid is null, not 0, unlike `options_quotes_1m` where bid 0 = no bid). Units are the vendor's: prices and
  `underlying_close` in index points / $ per share (multiplier not applied), `iv*` decimal, theta per year, vega and rho
  per 1.00. `open_interest` is the vendor's **prior-day** value (N4). Added beyond the brief because they are free and
  explain staleness: `multileg_volume`, `active_minutes`, `last_trade_date`. Not stored: `quote_time` (blank on every
  row of the archive era, N11) and the five columns the id and option columns already carry.
* `source_seq = YYYYMMDD × 10,000,000 + the 0-based row ordinal in that day's file` (e.g. 202212300000017). A plain
  per-file ordinal would repeat for one contract across days, and `Store` resolves a `supersedes_seq` correction by
  `(instrument_id, source, source_seq)`, so the date is folded in; the raw row stays readable from the number and from
  `raw_row_ref` in the quarantine.
* Layout: `options_eod/series=<root>.<YYYY-MM of expiry>/year=<YYYY>/part-NNNNNN.parquet`
  (`schema.SERIES_PARTITIONED["options_eod"] = option_eod_series`, series key without the prefix, e.g.
  `SPXW.2022-12`, `SPY.2023-01`); the `options_daily` series read path applies unchanged.
* `rates_daily`: instrument `RATES.USD.<1M|3M|1Y|2Y|5Y|10Y|30Y>`, one row per trade date: `rate_pct` (percent, as
  published), `tenor_years` (1/12 .. 30), `carried_forward_from` (the vendor's `rates_carried_forward` date on bond
  holidays: 2022-10-10 → 2022-10-07, 2022-11-11 → 2022-11-10). It is cheap (889 rows), so it is ingested; a null tenor
  would be skipped and counted (none in 2022 H2).

## Point in time (A13, ASSUMED)

`event_time` = `quote_date` 00:00 UTC; `available_ts` = event_time + 86,400 s + 1 s (next UTC day 00:00:01), the
`options_daily` rule, for both sources: the archive-era snapshot carries no timestamp. Caveat recorded in the source
note: the vendor README says its final file is published about 02:00 ET the next morning (a provisional one ~20:00 ET
without the trade-statistics columns), so for overnight use the rule may be up to ~7 h early; it cannot matter to a
decision taken at or after the next regular open. The coordinator's brief fixed the rule; changing it is a one-line
`EOD_AVAILABLE_LAG` edit plus a rebuild.

## Quarantine (A6)

`ingest.eod_reasons`, first match wins: `unparsable_contract`, `contract_field_mismatch`, `nonpositive_bid`,
`nonpositive_ask` (a present price <= 0), `crossed_quote` (bid > ask), `bad_size` (a present size < 1, or a size without
its price), `negative_open_interest`, then the OHLC rule shared by every OHLC table (`ohlc_reasons`). Quarantined rows
go to `data/quarantine/quarantine.parquet` (`table = options_eod`, raw OHLC / volume / bid / ask, `raw_row_ref =
<day file>#row=<n>`, `instrument_id` = the raw contract when it does not parse). One-sided quotes (bid or ask blank)
are legitimate and kept. Counts on the full sample (`reader.rows_quarantined_by_reason` / `_by_root`):

| reason | rows | what the vendor row looks like |
|---|---|---|
| `null_ohlc_with_volume` | 27,245 (SPX 17,461, SPXW 9,766, KO 17, SPY 1) | volume > 0 and `last_trade_date` = today, but no open/high/low/close and no `transactions`: the vendor's two trade records disagree (README 5.6) |
| `partial_null_ohlc` | 12,378 | 6,915 close-only rows (SPX 4,678, SPXW 2,232, KO 5: close, trade_vwap, transactions present, no O/H/L) and 5,463 rows with O/H/L but close blank and volume 0 (the vendor's volume gate withheld the close) |
| every quote / size / contract rule | 0 | the vendor already blanks zero, negative and crossed quotes (section 3) |

All 39,623 (0.92%) fail the judge's A6 shape rule (partial null, or all-null with volume), and salvaging them would
mean inventing or deleting a vendor value, so the whole row (including its quotes and open interest) is quarantined.
The kept rows satisfy the vendor invariants we spot-check (`reader.vendor_invariant_violations_kept_rows`: iv present
⇔ iv_flag <= 1, volume > 0 ⇒ traded today, AM ⇒ European): 0 violations.

## Second source for `options_daily` (A10, informational)

`recon.reconcile_options_eod` compares the root-SPX contracts (ids identical in both tables) on 2022-07-01 ..
2022-12-30, per (contract, date): `options_daily` (Databento OPRA ohlcv-1d, primary; a row = a trade) against
`options_eod` rows with volume > 0. It is written to the recon report under
`informational.options_daily_vs_options_eod`, **not** as a pair: the two vendors build different bars (Databento's
UTC-day bar includes Global Trading Hours prints; the EOD vendor's close passes its own volume gate and second trade
record), so a per-row "explanation" would be invented, and a pair's unexplained break would block publication. The
match rates are the result (brief: document, do not force). Promoting it to a gate pair would need an explanation rule
per break class and is left to the coordinator.

Result on snapshot `c8932b486a63…` (2022-07-01 .. 2022-12-30, root SPX):

| | contract-days |
|---|---|
| `options_daily` rows in the window (traded) | 242,986 |
| `options_eod` rows with volume > 0 (of 822,399 SPX rows) | 229,331 |
| traded in both (compared) | **229,319** |
| `options_daily` only | 13,667 (894 of them have an `options_eod` row with volume 0; the rest are mostly the 23,244 quarantined SPX rows, which are not in the store) |
| `options_eod` only | 12 |
| volume equal | 211,854 = **92.4 %**; where they differ the EOD volume is lower on 15,918 and higher on 1,547 (p99 abs diff 300, max 18,200 contracts), consistent with the UTC-day bar also counting GTH trades |
| close equal | 216,530 = **94.4 %**; within one 0.05 tick 94.9 %; abs diff p99 3.17, max 122.48 points (deep ITM, 20-odd contracts traded; listed in `largest_close_differences`) |

The gate pairs are unchanged (32 breaks, all explained, 0 unexplained, 0 silently accepted).

## Counts and build cost

Snapshot **`c8932b486a636bd1521424be89fbd6e57d002f2b1577efcdf4509ce0e50a5955`** (manifest 39.6 MB, 89,207 files).

| root | prefix | rows kept | contracts | expiries | settlement / style | quarantined |
|---|---|---|---|---|---|---|
| SPX | `SPXO.` | 822,399 | 10,893 | 25 (2022-07-15 .. 2027-12-17) | AM / E | 23,244 |
| SPXW | `SPXO.` | 1,620,552 | 60,933 | 163 (2022-07-01 .. 2023-12-29) | PM / E | 15,292 |
| SPY | `OPT.` | 1,085,429 | 35,180 | 119 | PM / A | 1,063 |
| TSLA | `OPT.` | 625,258 | 15,564 | 46 | PM / A | 2 |
| KO | `OPT.` | 101,040 | 2,848 | 43 | PM / A | 22 |
| **all** | | **4,254,678** (of 4,294,301 raw) | **125,418** | | | **39,623** |

`options_eod`: 95 series files (one per root and expiry month), 282 MB on disk; every root has all 127 sessions.
`rates_daily`: 889 rows (127 days × 7 tenors), 7 files. Delay statistics of both sources: min = max = 86,401 s.
TSLA: 2,870 ids carry rows on both sides of the 2022-08-25 split (see the TSLA caveat in the reader's
`known_limitations`).

Full rebuild in the worktree (`uv run python -m src.etl.ingest --rebuild`): **803 s wall, 6.98 GB peak RSS** (was
882 s / 5.91 GB). The EOD step alone (127 files, both tables) takes ~28 s and 4.05 GB peak (while other tests ran) in a fresh process; in the
full build the peak is reached later, in the quote pass, on top of the heap the earlier steps leave behind.

## Tests

`tests/test_options_eod.py`: contract parser (SPX / SPXW roots, decimal strikes, ten malformed symbols refused), ids
identical to `options_daily` for SPX/SPXW and `OPT.` for equities, series keys (an `OPT.SPX…` id is refused), every
quarantine reason and its precedence, the vendor-manifest check (tampered bytes, changed size, unlisted and missing
files, row count, header), the absent-directory no-op, the `<dir>/SHA256SUMS` fallback (accept, mismatch, root vs
directory disagreement, listed nowhere), and on the workspace layer: manifest counts per root and reason, the
86,401 s visibility of a shared SPX id at the exact microsecond, SPXW PM rows on their expiry day, `rates_daily`, and
the informational recon block. `tests/test_ingest_synthetic.py::test_options_eod_synthetic` builds both tables from a
synthetic vendor directory vouched for only by its own SHA256SUMS (ids, quarantine with raw refs, next-UTC-day
visibility, `source_seq`, series files, null tenor, carry-forward, recon note); `tests/test_lockbox_mode.py` covers the
cutoff path of the new reader. `tests/test_a3_pit_probes.py` now derives the probe spans of the series-partitioned
option tables (~180 k contracts) from one read per table instead of one `as_of` per contract (same spans, same probes);
`tests/test_a7_dedupe_monotonic.py` covers both new tables.

## Gates (2026-11-13, commit 1398a49, snapshot `c8932b486a63…`)

* **Frozen judge 733c430** (`sudo -n -u judge ~/quant/harness-eval/scripts/eval.sh --component A --workspace <worktree>`):
  **refused to score** (exit 2): `integrity: MISMATCH: modified=[eval/checks/b_backtest.py, eval/checks/d_strategy.py,
  eval/checks/import_graph.py, eval/ledger.py, scripts/prereg_strategy.sh] extra=[eval/checks/f4_ml.py]` (judge_sync
  pending, a judge-side state; log `docs/audits/gates/2026-11-13_INFRA-A-000013_A_frozen-733c430_refused.log`).
* **Dev judge e61a3d6** (`--allow-unverified --parallel 1`, UNVERIFIED_EVALUATOR): **13/14**, log + json
  `docs/audits/gates/2026-11-13_INFRA-A-000013_A_judge-e61a3d6_dev.*`. A11 PASS (89,207 files, id reproduces), A6 PASS
  (6 OHLC tables incl. options_eod), A7 PASS (13 tables), A13 PASS (20 sources), A10 PASS (gate pairs unchanged),
  A14 PASS (1,288 tests, coverage 96.3 %, peak 7.86 GB). **A3 FAIL**: `9215/10000 probes returned nothing`, with
  **0 violations**. The judge's uniform (instrument, T) draw leaves out `options_daily` and the quote tables by name
  (JUDGE-OPTIONS / JUDGE-QUOTES) and probes them in an option stage inside each contract's span; `options_eod` is not
  in that list, so its 125,418 six-month contracts are 99.8 % of the uniform universe (125,676) and most probes land
  outside their lives. This is the same judge-side gap INFRA-A-000012 hit; the fix is judge-side (treat `options_eod`
  like `options_daily`: exclude from the uniform draw, add it to the option stage). The store is not changed to dodge
  it; `tests/test_a3_pit_probes.py` probes `options_eod` inside each contract's span and passes.
* **Player suite** (`uv run pytest -q tests`, worktree, raw store present): **1341 passed, 1 skipped**, 21 m 32 s,
  peak RSS of the one pytest process 11.18 GB (master 70a0728: 1,219 passed, 9.95 GB; the whole-suite process was
  already above 8 GB, and the extra ~1.2 GB is the session Store's slice cache meeting the larger layer); the judge's
  A14 run of the same suite peaked at 7.86 GB. Log `docs/audits/gates/2026-11-13_INFRA-A-000013_suite_branch.log`.

# INFRA-A-000014: OptionsDX EOD option chains 2010-2023 (`options_eod`, source `optionsdx.options_eod`)

Raw source `optionsdx/` (order #23824 at 0 USD, downloaded 2026-11-14 by the coordinator; `optionsdx/PROVENANCE.md`:
internal research use, do not redistribute): products **SPX** and **VIX**, end of day, one text file per month
`optionsdx/<spx|vix>/<label>/<prod>_eod_<YYYYMM>.txt`, 2010-01 .. 2023-12 (168 files per product, no gaps), SPX
15,556,477 and VIX 1,190,741 vendor rows. Every quote date is before the cutoff (public == full). Reader
`ingest.build_optionsdx`, run right after `build_options_eod` (the overlap rule needs its sessions). Engine, OMS and
strategies are untouched; nothing reads the new rows yet.

## Integrity

`SourceSpec("optionsdx.options_eod")` hashes the 336 month files and (as `extra_files`) the 44 vendor `.7z` archives
into `manifest.raw_files`. The root `SHA256SUMS` / `CUTOFF.json` do not list the directory yet (0444, the human's merge
is pending); `verify_raw` takes the files from `optionsdx/SHA256SUMS` through the per-directory fallback INFRA-A-000013
added (`reader.raw_checksum_list` = `optionsdx/SHA256SUMS`). `PROVENANCE.md`, `STAGING_REPORT.json` and
`CUTOFF_ENTRY.json` are not in that list, so they are neither hashed nor read. The files are read with the CSV parser
only; nothing from the raw tree is executed.

## Format (verified on the files)

Header line `[QUOTE_UNIXTIME], [QUOTE_READTIME], …` (33 bracketed names, `, `-separated; any other header refuses the
file). One row per (quote date, expiry, strike) carrying the call (`C_*`) and the put (`P_*`). Numeric cells carry a
leading blank and 6 decimals; blank cells occur in volume, IV and greeks. `QUOTE_READTIME` is `<date> 16:00` on every row
(`reader.readtime_not_1600 = 0`): **a 16:00 ET snapshot, 15 minutes before the 16:15 index-option close**, so bid / ask /
last can differ from a closing record. `UNDERLYING_LAST` is the index at that snapshot (SPX product: SPX; VIX product:
the VIX index, not a VX future). `*_SIZE` is `"<bid size> x <ask size>"` (confirmed on the overlap, below). A zero bid
(`0.000000`, with size 0) means no bid; a never-traded side writes `LAST = 0`. Where the vendor has no IV it writes
placeholder greeks (delta ±1, gamma / vega / theta 0, e.g. `P_DELTA = -1.000000`). No open interest, no root column.

## Contract

* Each non-empty side becomes one row; a side whose bid, ask and last are all blank or 0 is **not** a contract row
  (`reader.empty_side`, not quarantined).
* `instrument_id`: `SPXO.<SPX|SPXW>.<YYYY-MM-DD>.<C|P>.<strike>` (the `options_daily` scheme, so a root-SPX id is
  shared with `options_daily` and with the historicaldata.net rows) and `VIXO.<VIX|VIXW>.<expiry>.<C|P>.<strike>` for the
  VIX product (`schema.VIX_OPTION_PREFIX`; `option_eod_series` accepts only VIX / VIXW behind `VIXO.`, and `OPT.VIX…`
  is refused). Series key `VIX.2016-05` etc.; the engine's option parser accepts only `SPXO.` ids.
* New column **`root_inferred`** (bool, last column of `options_eod`): true on every OptionsDX row, false on the
  historicaldata.net rows (root read from the OSI symbol).
* Values: `bid` / `ask` = vendor value, 0 or blank → null, and the matching size null (the historicaldata.net
  convention); `bid_size` / `ask_size` from the size string; `volume` (blank → null); **`close` = the vendor `LAST`**
  (> 0, else null): the last trade price the vendor holds at 16:00, **not a closing print, and it can be days old** (in
  2022-07 31 k call rows carry a last with no volume that day). Because the judge's A6 rule rejects partial-null OHLC
  rows, the last is stored as a flat row `open = high = low = close` (the close-only convention of VVIX / SKEW /
  SPX.SET); these four columns are not a session range for this source. `underlying_close = UNDERLYING_LAST`; `iv`,
  `delta`, `gamma`, `theta`, `vega`, `rho` per side, null where the vendor IV is blank; **units normalised to the
  table's** (historicaldata.net) units: theta × 365 (vendor per day), vega and rho × 100 (vendor per vol / rate point)
  (`ingest.ODX_GREEK_SCALE`; median ratios on the overlap below). `open_interest`, `iv_bid`, `iv_ask`, `iv_flag`,
  `trade_vwap`, `transactions`, `multileg_volume`, `active_minutes`, `last_trade_date` are null. `settlement_time`: SPX
  AM, SPXW PM, VIX and VIXW AM; `style` E; `days_to_expiry` from the normalised expiry.
* `source_seq = YYYYMM × 100,000,000 + 2 × (0-based row ordinal in the month file) + side (C = 0, P = 1)`.
* Layout: the existing `series=<root>.<YYYY-MM>/year=<YYYY>/part-000000.parquet` partitions, one file per (series,
  quote year) (`_odx_write_year`); where historicaldata.net already wrote the file (SPX / SPXW series, year 2022) both
  sources are merged into it and sorted as one (event_time, instrument_id, source, source_seq), so the parts of a
  partition stay in event order (`tests/test_a7_dedupe_monotonic.py`).

## Root and expiry inference (`ingest.odx_resolve_expiry`, one tested function)

The vendor has no root, and its `EXPIRE_DATE` is **not always the expiration**: for most AM-settled series before 2016
and in a few later stretches it dates a series by its **last trading day** (the session before the expiration):
SPX monthlies on the Thursday until the 2016-12 contracts switch (the label of one contract can change during its
life, e.g. the 2016-12-16 monthly is labelled 2016-12-15 up to 2015-01-21 and 2016-12-16 after), the 2010 SPX Friday
weeklies on the Thursday, VIX monthlies and weeklies on the Tuesday until 2019. Keyed naively, these would invent SPXW
Thursday and VIXW Tuesday series that never existed. Rule per product:

1. the label is a possible expiration → expiration = label. SPX product: the AM monthly date (third Friday, or the
   preceding session in a holiday week), any Friday, the last session of a month (end-of-month / quarterly SPXW), the
   session before a weekday holiday that is an expiration weekday (Good Friday Thursdays; Tuesday 2018-07-03 and
   2019-12-24 before Wednesday holidays), or a Monday / Tuesday / Wednesday / Thursday on or after that SPXW weekday's
   first listing (Wed 2016-02-23, Mon 2016-08-15, Tue 2022-04-18, Thu 2022-05-11, `SPXW_WEEKDAY_FIRST`); a listed
   weekday on an unscheduled closure keeps its OSI date (Wednesday 2018-12-05). VIX product: the VX final settlement
   Wednesday (holiday-adjusted, `sessions.vx_expiry`, e.g. Tuesday 2014-03-18) or any Wednesday;
2. otherwise, when the next session is a possible expiration → expiration = next session (a last-trading-day label);
3. otherwise the label is unusable → quarantined `unmapped_expiry`.

Root: **SPX** when the expiration is the SPX AM monthly date, else **SPXW**; **VIX** when it is the VX final settlement
date, else **VIXW**. The VIX monthly rule is checked against the store's own Cboe VX contract list (every `VX.F.*`
expiry 2013-01 .. 2023-12, `tests/test_optionsdx.py::test_vix_monthly_rule_matches_store_vx_contracts`) and the SPX rule
against the Cboe `SPX.SET` dates 2010-2023.

**Ambiguity (2016+):** on a third Friday both the SPX AM monthly and an SPXW PM series exist; the vendor's single
expiration-labelled chain is assigned **SPX**. The 2022 H2 overlap shows this is right for that period: the vendor's
third-Friday chain matches the historicaldata.net **SPX** rows (sizes on identical quotes 26.7 % vs 2.4 % against SPXW,
last 34.6 % vs 2.2 %), i.e. the vendor carries the AM series and not the PM one. Earlier years cannot be checked.

**Duplicate chains:** the vendor sometimes carries a second chain under the last-trading-day label next to the
expiration-labelled one for the same contract and session (2016-2022; e.g. 2018-12-03 for the 2018-12-21 monthly,
2018-12-18 for the 2019-01-23 weekly; VIX 2016-2019), **with different quotes**. Since this happens for weeklies that
have one series only, the second chain is a vendor copy, not a second series: the expiration-labelled row is kept and
the other quarantined `duplicate_contract_row` (`ingest.odx_duplicates`; `reader.duplicate_rows_of_spx_monthly_contracts`
counts those on SPX monthly contracts, where an AM / PM reading would have been the alternative).

## Point in time (A13, ASSUMED)

`event_time` = quote date 00:00 UTC; `available_ts` = event_time + 86,400 s + 1 s (next UTC day 00:00:01), the
`options_eod` / `options_daily` rule and wording. ASSUMED because the vendor bundle was compiled years after every quote
date, so its real availability says nothing about when a live 16:00 ET snapshot would have been known; the rule keeps
the source comparable with the other EOD sources (a live 16:00 snapshot would be usable the same evening).

## Overlap rule

historicaldata.net stays canonical for every (root, session) it holds: SPX and SPXW on its 127 sessions 2022-07-01 ..
2022-12-30 (`ingest.EOD_SESSIONS_BY_ROOT`). OptionsDX rows of those pairs are **not written** (one row per
instrument-session, as before) and are used only for the reconciliation below; `reader.overlap_withheld_rows` /
`overlap_withheld_by_root` count them.

## Quarantine

`ingest.ODX_QUARANTINE_RULE` (per side row, first match): `unparsable_row`, `non_session_quote_date` (the vendor repeats
a chain on days the market was closed: Sandy 2012-10-29/30, 2018-12-05 and nine 2022 exchange holidays),
`unmapped_expiry`, `nonpositive_strike`, `expiry_before_quote`, `negative_price`, `negative_size`, `negative_volume`,
`crossed_quote`, `null_last_with_volume` (volume > 0 with no last: the A6 OHLC rule, as historicaldata.net's
`null_ohlc_with_volume`), `duplicate_contract_row`. Rows go to `data/quarantine/quarantine.parquet`
(`raw_row_ref = <month file>#row=<n>:<C|P>`). Counts: see "Counts" below.

## Counts (snapshot `20163b17e003…`)

16,747,218 vendor rows → 33,494,436 side candidates = **30,934,964 kept** + 500,953 quarantined + 26,027 empty sides
(C 12,786, P 13,241; one of them with volume > 0) + **2,032,492 withheld by the overlap rule** (SPX 824,535, SPXW
1,207,957). 3,340,420 SPX and 902,438 VIX side rows carried a last-trading-day label (182 SPX labels 2010-01-07 ..
2022-02-22, 223 VIX labels 2010-01-19 .. 2023-03-07) and were moved to their expiration.

| root | prefix | rows kept | sessions | first .. last session | settlement |
|---|---|---|---|---|---|
| SPX | `SPXO.` | 11,585,647 | 3,353 | 2010-01-04 .. 2023-12-29 | AM |
| SPXW | `SPXO.` | 16,994,072 | 3,353 | 2010-01-04 .. 2023-12-29 | PM |
| VIX | `VIXO.` | 1,749,320 | 3,453 | 2010-01-04 .. 2023-12-29 | AM |
| VIXW | `VIXO.` | 605,925 | 2,023 | 2015-10-08 .. 2023-12-29 | AM |

Rows per year (SPX / SPXW / VIX / VIXW): 2010 387,604 / 63,961 / 73,116 / –; 2011 400,958 / 95,780 / 88,512 / –;
2012 453,520 / 189,674 / 103,780 / –; 2013 522,604 / 299,842 / 103,370 / –; 2014 583,093 / 669,925 / 101,556 / –;
2015 692,078 / 1,275,908 / 103,519 / 10,972; 2016 698,125 / 1,170,866 / 96,651 / 58,709; 2017 679,367 / 1,336,252 /
99,901 / 49,980; 2018 869,077 / 1,778,940 / 97,140 / 52,915; 2019 985,804 / 1,873,585 / 107,018 / 74,989; 2020
1,271,721 / 2,162,886 / 142,514 / 87,912; 2021 1,673,758 / 2,466,319 / 180,421 / 86,767; 2022 (H1 + the OptionsDX-only
sessions; H2 SPX/SPXW from historicaldata.net) 854,830 / 1,125,856 / 209,139 / 87,808; 2023 1,513,108 / 2,484,278 /
242,683 / 95,873. The vendor misses 35 SPX / 61 VIX NYSE sessions of 2010-2023 (e.g. 2010-05-19, 2011-01-19 .. 01-25);
they are absent, not empty.

Quarantine (side rows): `duplicate_contract_row` 261,524 (SPX 258,436, of which 96,267 on SPX monthly contracts; VIX
3,088), `non_session_quote_date` 167,931 (SPX 156,259, VIX 11,672), `null_last_with_volume` 66,478, `unmapped_expiry`
4,514 (VIX Monday labels 2015-11-23 / 11-30 / 2016-02-22 / 2017-03-13: 4,488; SPX 2010-08-04 / 09-22: 26),
`crossed_quote` 506; no unparsable cell, negative value or non-positive strike.

`options_eod` now holds 35,189,642 rows (historicaldata.net 4,254,678 + OptionsDX 30,934,964), 728,928 contracts
(`SPXO.SPXW` 537,592, `SPXO.SPX` 96,293, `VIXO.VIXW` 26,649, `VIXO.VIX` 14,802, `OPT.*` 53,592) in 1,049 files, 1.4 GB.
The snapshot manifest grows to 84 MB (was 39.6 MB): `tables.options_eod.instruments` / `rows_by_instrument` list every
contract.

## A10: OptionsDX vs historicaldata.net on the overlap (2022-07-01 .. 2022-12-30)

Join on (session, expiry, cp, strike) between the withheld OptionsDX rows (x) and the historicaldata.net rows (y);
rates over rows where both values are present (`reader.overlap_reconciliation`, copied into the recon report under
`informational.optionsdx_vs_historicaldata_overlap`; `tests/test_optionsdx.py::test_overlap_rule_and_reconciliation`).
2,032,492 rows withheld, 20,590 without a historicaldata.net partner (mostly its quarantined rows).

| comparison | rows joined | bid = | ask = | last = close | last = close ±1 tick | volume = | underlying ±0.005 (p50 abs diff) |
|---|---|---|---|---|---|---|---|
| OptionsDX SPX (3rd Friday) vs hdn **SPX** | 801,607 | 11.2 % | 14.0 % | 34.6 % | 37.9 % | 23.9 % | 2.3 % (0.12) |
| OptionsDX SPX (3rd Friday) vs hdn **SPXW** | 402,524 | 6.6 % | 12.2 % | 2.2 % | 6.6 % | 16.7 % | 2.3 % (0.14) |
| OptionsDX SPXW vs hdn SPXW | 1,197,370 | 11.5 % | 16.3 % | 35.5 % | 39.9 % | 16.1 % | 2.4 % (0.15) |

Low equality is expected and not forced: OptionsDX is a 16:00 ET snapshot (quotes, cumulative volume and the index
15 minutes before the close), historicaldata.net a closing record (16:15 quotes, full-day volume, official close).

**Size order.** On rows whose bid and ask are identical in both sources (the same quote), the first number of the size
string equals hdn `bid_size` on 26.7 % (SPX) / 23.1 % (SPXW) of rows and hdn `ask_size` on 11.0 % / 14.1 %; the second
number equals `ask_size` 27.3 % / 23.3 % vs `bid_size` 11.2 % / 13.9 %. Sizes move without the price moving, so the rates
are low, but the order is **`<bid size> x <ask size>`** (also consistent with `0 x N` whenever the bid is 0).

**Third-Friday root.** Against hdn SPXW the vendor's third-Friday chain matches only at chance level (sizes on identical
quotes 2.4 %, last 2.2 %), against hdn SPX like any other chain: the vendor carries the **SPX AM** series there, so the
SPX assignment is right for 2022 H2.

**Greek units** (median OptionsDX / hdn ratio): iv 0.98, delta 1.02, gamma 1.00 (same units); vendor theta 0.0025, vega
0.0100, rho 0.0101 → stored × 365 / × 100 / × 100: theta 0.92, vega 1.01, rho 1.01 (theta stays ~8 % below hdn: other
vol and rate inputs, and a 16:00 snapshot).

## A10: OptionsDX vs `options_daily` (Databento OPRA, root SPX), informational

`recon.reconcile_optionsdx`: 43 sampled sessions (per month the first OptionsDX session on or after the 10th,
2020-01-10 .. 2023-12-11; the 2022 H2 months have no OptionsDX SPX rows, and the December 2022 probe rolls to 2023-01-04), root-SPX contracts with ≤ 45 days to expiry.

| | contract-days |
|---|---|
| OptionsDX rows / with volume > 0 | 64,699 / 44,421 |
| OPRA rows (a trade that UTC day) on those ids | 25,720 |
| both, vendor volume > 0 (compared) | 23,655 |
| vendor volume > 0 but no OPRA bar that day | 20,766 (open: see below) |
| vendor last present without volume that day | 6,066 (stale last) |
| volume equal | 26.0 % (vendor lower on 15,729, higher on 1,779: cumulative at 16:00 vs the full UTC day incl. GTH) |
| close (vendor last) exact / within 1 tick | 48.7 % / 53.3 % (abs diff p50 0.03, p99 132) |

A lag test on the 2021 Q1 expiries (vendor day D vs OPRA D, D−1, D+1) matches best on the same day (close equal 73.5 %
of matched rows vs 2.4 % / 1.3 %), so the vendor's day is not shifted. **Open:** about half of the vendor's volume > 0
contract-days in the sample have no OPRA print that UTC day; the vendor volume field should not be trusted as the day's
trade count without further checking.

## Build cost

Full rebuild in the worktree (`uv run python -m src.etl.ingest --rebuild`, `/usr/bin/time -v`): **1,038 s wall, 7.23 GB
peak RSS** (before, INFRA-A-000013 on the same layer minus OptionsDX: 803 s / 6.98 GB). The OptionsDX step alone takes
~3.8 min and holds ~3 GB (one month frame + one quote-year of arrow tables, written one series at a time); the build
peak is still the later OPRA quote pass.

## Tests

`tests/test_optionsdx.py`: the root / expiry rule on 28 vendor labels (last-trading-day labels of SPX monthlies and
2010 weeklies, Good Friday weeks, SPXW weekday listing dates, end-of-month / quarter-end, the 2018-12-05 closure, LEAPS
past the session calendar, VIX Tuesday labels and the holiday-adjusted 2014-03-18 monthly, unusable labels) and on every
calendar day 2010-2023 (roots consistent with the monthly calendars); the VIX monthly rule against the store's Cboe VX
contract list 2013-2023 and the SPX rule against the `SPX.SET` dates; the month reader (header refusal, trimming,
blanks); the C/P split (empty sides, zero bid → no quote, size order, greeks null without IV, unit scaling, flat
close-only row, `source_seq`, every quarantine reason incl. a Labor-Day chain); duplicate chains (expiration label
kept); a synthetic build (overlap withheld, merge into an existing historicaldata.net partition file, VIX LTD label →
`VIXO.VIX.2016-05-18…`); and on the workspace layer the manifest accounting (kept + quarantined + empty + withheld =
candidates), the overlap rule on a shared id, the size-order / third-Friday / unit findings, VIX point in time and the
recon blocks. `tests/test_options_eod.py` now reads the historicaldata.net rows of a shared id by source and accepts the
`VIXO.` prefix; `recon.reconcile_options_eod` keeps its historicaldata.net-only window (first session from the manifest).
`tests/test_a3_pit_probes.py::test_10k_random_pit_probes` took 402 s on the larger layer (~90 % of its uniform
instrument draws are now `options_eod` contracts, each probe reloading a whole series slice in random order) and pushed
the suite past the judge's 900 s A14 cap; it now takes the probe-placement spans of the series tables from one columnar
pass over their files and visits the same 10,000 probes grouped by partition (54 s; same probes, same assertions).
`tests/test_a7_dedupe_monotonic.py` requires the part files of a partition to be in event order, which is why both
sources share one merged file per (series, year).

## Gates (2026-11-15, snapshot `20163b17e003…`)

* **Frozen judge 0c335a1** (`sudo -n -u judge ~/quant/harness-eval/scripts/eval.sh --component A --workspace <worktree>`,
  raw root = the judge default `~/quant/data/raw`): run 1 **13/14**, A14 FAIL "player tests timed out" (900 s; log
  `docs/audits/gates/2026-11-15_INFRA-A-000014_A_frozen-0c335a1_run1_A14-timeout.*`); after the test_a3 change run 2
  **14/14 PASS** (A3 129.6 s 0 violations incl. 2,000 option probes; A6 0 violations on 6 OHLC tables; A7 0 duplicates;
  A11 90,161 files, id reproduces; A13 21 sources; A14 1,342 tests, coverage 95.0 %, 556.6 s, 7.4 GB), log
  `docs/audits/gates/2026-11-15_INFRA-A-000014_A_frozen-0c335a1.*` (22.5 min wall).
* **Player suite** (`uv run pytest -q tests -p no:cacheprovider`, worktree, raw store present): **1395 passed, 1
  skipped**, 27 m 14 s, peak RSS 11.24 GB (INFRA-A-000013: 1341 passed, 21 m 32 s, 11.18 GB). About 17 min of it is
  `tests/test_ingest.py::test_rebuild_reproduces_snapshot_id`, a full rebuild from raw (the rebuild itself is 17 min); under the 25 min
  per-test line, so no cache was added. Proposal if it grows further: let that test rebuild only the sources whose raw
  files or code changed since the newest manifest and copy the rest (would need a coordinator decision, A11 semantics).
  Log `docs/audits/gates/2026-11-15_INFRA-A-000014_suite_branch.log`; rebuild log
  `docs/audits/gates/2026-11-15_INFRA-A-000014_rebuild_branch.log`.
* Open: the manifest is 84 MB (729 k `options_eod` contracts listed twice); the vendor-volume finding above; the
  pre-2022 third-Friday SPX vs SPXW assignment cannot be checked against a second source.

---

# INFRA-A-000015: FRED H.15 + U.S. Treasury daily rates (`rates_daily`, 2010-2025)

Brief: ingest the free FRED and Treasury rate files staged by DATA-SCOUT-001 into `rates_daily`, per
`research/2026-11-15-data-scout/INGEST-PLAN.md` rows 1-2 (ordered task 1). Three new sources, one new nullable value
column (`basis`), one informational recon block. Engine, OMS, strategies, configs and features are untouched; nothing
reads the new rows yet. Not a scored trial.

## Contract

| source | raw files | instruments | basis |
|---|---|---|---|
| `fred.h15_daily` | `fred/<SERIES>.csv` (15 fredgraph CSVs, `observation_date,<SERIES>`; `DATE,<SERIES>` also accepted) | `RATES.USD.TBILL.<4W\|3M\|6M\|1Y>` (DTB4WK, DTB3, DTB6, DTB1YR), `RATES.USD.CMT.<1M\|3M\|6M\|1Y\|2Y\|5Y\|10Y\|30Y>` (DGS1MO .. DGS30), `RATES.USD.SOFR`, `RATES.USD.EFFR`, `RATES.USD.DFF` | `discount` (DTB*), `cmt` (DGS*), `overnight` |
| `treasury.par_curve` | `treasury/daily_treasury_yield_curve_<YYYY>.csv` | `RATES.USD.PAR.<1M\|1.5M\|2M\|3M\|4M\|6M\|1Y\|2Y\|3Y\|5Y\|7Y\|10Y\|20Y\|30Y>` | `cmt` |
| `treasury.bill_rates` | `treasury/daily_treasury_bill_rates_<YYYY>.csv` | `RATES.USD.BILL.<N>W.<BDR\|CE>`, N = 4, 6, 8, 13, 17, 26, 52 (as published) | `discount` (BDR), `coupon_equivalent` (CE) |

* Value columns: `rate_pct` (percent as printed, 2 dp), `tenor_years` (weeks / 52, months / 12, years; overnight
  1/365), `carried_forward_from` (null: these sources print no row on a bond-market holiday), **`basis`** (new, nullable
  string; null on the INFRA-A-000013 `historicaldata.rates` rows, which are unchanged). The ids are disjoint from
  `RATES.USD.<tenor>` (historicaldata.net), so every partition holds one source.
* Scope: observation dates **2010-01-01 .. 2025-06-30** (task scope; only DFF has rows before 2010-01-04). Earlier rows
  of the files are read, counted (`reader.rows_before_scope`) and not stored. The public cutoff is enforced again
  (`event_time` ≤ 2025-06-30 23:59:59 UTC; a later row refuses the public build).
* Missing values: a blank or `.` cell = no observation → no row, not quarantined (`reader.blank_skipped`). A column
  absent from a Treasury year = no series (2 Mo from 2018-10-16, 4 Mo / 17 W from 2022-10-19, 1.5 Month / 6 W from
  2025-02-18). An unknown column or FRED series, a bad header or a date outside the file's year refuses the build.
* Negative rates are allowed down to −1 % and kept: in 2010-2025 the T-bill series print small negatives on a few days
  (FRED DTB4WK / DTB3: 43 rows, Treasury bill file: 36 lines; minimum −0.05 % on 2020-03-26, DTB4WK).
* Quarantine (first match wins; quarantine file columns `table = rates_daily`, `raw_row_ref = <file>#row=<0-based data
  row>`): `unparsable_row` (non-blank, not a finite number), `rate_out_of_range` (< −1 % or > 25 %),
  `duplicate_contract_row` (second row for the same instrument and date in one source; first kept), `rate_jump`
  (|change| > 150 bp against the previous valid observation, CMT / par tenors ≥ 1Y only). **0 rows quarantined** on the
  real files.
* `source_seq`: FRED = index of the series in `sorted(FRED_SERIES)` × 10^6 + data row; Treasury = year × 10^8 + data
  row × (number of value columns) + column index. Unique per source.

## Point in time (A13, ASSUMED)

* `event_time` = observation date 00:00 UTC.
* `fred.h15_daily`: `available_ts` = **the next U.S. federal business day after the date, 16:15 America/New_York**
  (pandas `USFederalHolidayCalendar`, observed dates, = the Federal Reserve holiday calendar; the H.15 daily update is
  published at about 16:15 ET for the previous business day, and FRED takes the series from it). A DFF weekend row (the
  Friday rate repeated) becomes visible with Monday's (or Tuesday's) update. Delay min 159,300 s, max 422,100 s. This
  is stricter than the plan's proposal (D 18:00 ET for CMT / T-bill, D+1 09:00 ET for SOFR / EFFR / DFF); the brief
  states the H.15 rule, and the same CMT / bill numbers are available on the date itself from the Treasury sources.
* `treasury.par_curve`, `treasury.bill_rates`: `available_ts` = **date 18:00 America/New_York** (Treasury posts after
  ~15:30 ET and says the rates are "normally" up by 18:00): 79,200 s in EDT, 82,800 s in EST.
* Both rules are in `manifest.sources[...].note` and the A13 delay table above.

## Rows (2010-01-01 .. 2025-06-30)

| instrument | rows | first | last |
|---|---|---|---|
| `RATES.USD.CMT.<1M\|3M\|6M\|1Y\|2Y\|5Y\|10Y\|30Y>` | 3,875 each | 2010-01-04 | 2025-06-30 |
| `RATES.USD.TBILL.<4W\|3M\|6M\|1Y>` | 3,875 each | 2010-01-04 | 2025-06-30 |
| `RATES.USD.EFFR` | 3,892 | 2010-01-04 | 2025-06-30 |
| `RATES.USD.DFF` | 5,660 | 2010-01-01 | 2025-06-30 |
| `RATES.USD.SOFR` | 1,809 | 2018-04-03 | 2025-06-30 |
| `RATES.USD.PAR.<1M\|3M\|6M\|1Y\|2Y\|3Y\|5Y\|7Y\|10Y\|20Y\|30Y>` | 3,875 each | 2010-01-04 | 2025-06-30 |
| `RATES.USD.PAR.2M` | 1,675 | 2018-10-16 | 2025-06-30 |
| `RATES.USD.PAR.4M` | 673 | 2022-10-19 | 2025-06-30 |
| `RATES.USD.PAR.1.5M` | 92 | 2025-02-18 | 2025-06-30 |
| `RATES.USD.BILL.<4W\|13W\|26W\|52W>.<BDR\|CE>` | 3,875 each | 2010-01-04 | 2025-06-30 |
| `RATES.USD.BILL.8W.<BDR\|CE>` | 1,675 each | 2018-10-16 | 2025-06-30 |
| `RATES.USD.BILL.17W.<BDR\|CE>` | 673 each | 2022-10-19 | 2025-06-30 |
| `RATES.USD.BILL.6W.<BDR\|CE>` | 92 each | 2025-02-18 | 2025-06-30 |

Per source: `fred.h15_daily` 57,861 rows (198,039 cells read, 8,946 blank, 131,232 before 2010), `treasury.par_curve`
45,065 (96,293 / 1,019 / 50,209), `treasury.bill_rates` 35,880 (50,258 / 1,566 / 12,812): **138,806 new rows**;
`rates_daily` total 139,695 with the 889 historicaldata.net rows. 0 quarantined.

## A10 (informational, `recon.reconcile_rates`)

Recon report `informational.rates_fred_treasury_historicaldata`, comparison on common dates, tolerance 1 bp:

* **Headline (brief): FRED DGS3MO vs Treasury par 3M vs historicaldata.net `RATES.USD.3M`, 2022-07-01 .. 2022-12-30:
  125 days with all three, 125 / 125 within 1 bp, 125 identical (max spread 0 bp).** The vendor's 2 other days are its
  carried-forward bond-market holidays (2022-10-10, 2022-11-11), on which FRED and Treasury print nothing.
* FRED CMT vs Treasury par, 8 tenors (1M .. 30Y): 3,875 / 3,875 common days each, all identical.
* Treasury par vs historicaldata.net, 7 tenors: 125 / 125 each, all identical.
* FRED T-bill vs Treasury bill bank discount (4W↔4W, 3M↔13W, 6M↔26W, 1Y↔52W): 3,875 / 3,875 each, all identical.
* FRED EFFR vs DFF on EFFR dates: 3,892 / 3,892 identical (DFF's 1,768 other days are weekends / holidays carried forward).

Not a gate pair (never blocks publication): FRED republishes the Treasury numbers, so a difference would be a vintage
revision to report, not a break with a per-row reason.

## Build cost

Full rebuild in the worktree (`uv run python -m src.etl.ingest --rebuild`, `/usr/bin/time -v`): **1,269 s wall, 7.04 GB
peak RSS** (INFRA-A-000014: 1,038 s / 7.23 GB; the wall-time difference is machine load, the rate step itself takes
~3 s and ~0.27 GB on its own). Snapshot **`361190c5c08b…`** (was `20163b17e003…`; expected: `ingest.py` / `schema.py`
changed, and 575 new `rates_daily` files). Against the previous manifest: every other table and the quarantine
(1,221,906 rows) are unchanged; the 7 historicaldata.net `rates_daily` files changed only by the new null `basis`
column. Log `docs/audits/gates/2026-11-15_INFRA-A-000015_rebuild_branch.log`.

## Tests

`tests/test_rates_fred_treasury.py` (17 tests): the FRED id / basis map against the plan, Treasury column mapping and
refusals (unknown column, duplicate column, bad header, unknown FRED series, date outside the file's year), a synthetic
build with `.` / blank / negative / pre-2010 rows and every quarantine reason, the jump rule scope (≥ 1Y CMT only,
exactly 150 bp allowed), Treasury bill rows with a blank cell, absent sources (`present: false`), the public cutoff,
the business-day rule (Independence Day, Veterans Day, MLK, Juneteenth, weekends), the exact UTC instants in EST and
EDT, `Store.as_of` visibility at `available_ts` − 1 µs / at `available_ts`, the A10 helper, and on the workspace layer
the row counts, delays, quarantine and recon block. `tests/test_options_eod.py::test_rates_daily` /
`test_manifest_counts` now allow the extra instruments and check `basis` is null on the vendor rows.

## Gates

* **Frozen judge**: not run. It refuses to score until the human re-runs judge_sync (MANIFEST mismatch); the
  coordinator runs the frozen A gate after the freeze.
* **Dev judge** (`~/quant/harness-eval-dev`, `eval.run --component A --workspace <worktree> --allow-unverified
  --parallel 1`, commit c6b456c, snapshot `361190c5…`): **A 14/14 PASS** `[UNVERIFIED_EVALUATOR]`. A3 10,000 probes over
  301 instruments + 2,000 option probes, 0 violations (127 s, 5.1 GB); A7 0 duplicates on 13 tables; A10 3 pairs, 32
  breaks all explained; A11 90,736 files, id reproduces; A13 24 sources with REAL / ASSUMED delays; A14 1,378 tests,
  coverage 95.3 %, 619.6 s, 7.4 GB. Log / JSON `docs/audits/gates/2026-11-15_INFRA-A-000015_A_dev-c6b456c.*`.
* **Player suite** (`uv run pytest -q tests -p no:cacheprovider`, worktree, raw store present): **1431 passed, 1
  skipped, exit 0**, 29 m 32 s, peak RSS 11.21 GB (INFRA-A-000014: 1395 passed, 27 m 14 s, 11.24 GB). Log
  `docs/audits/gates/2026-11-15_INFRA-A-000015_suite_branch.log`.

---

# INFRA-A-000016: Cboe index histories ext (`index_daily`) + ALFRED release calendars (`macro_events`)

Brief: INGEST-PLAN items 2 and 3 (`research/2026-11-15-data-scout/INGEST-PLAN.md` rows 5 and 7). (a) the 23 files of
`raw/cboe_indices_ext/` join the existing source `cboe.index_history`; (b) new source `alfred.release_dates` adds ten
release calendars to `macro_events`. No new table, no new column. Engine, OMS, strategies, configs and features are
untouched; nothing reads the new rows yet (`days_to_next_fomc` and the vol-agent read only MACRO.FOMC / CPI / NFP by
id). Not a scored trial.

## (a) Cboe index histories ext → `index_daily`

* `SourceSpec("cboe.index_history").raw_files` is now `cboe_indices*/*_History.csv` (both directories);
  `extra_files` adds `cboe_indices_ext/PROVENANCE.md` and `CUTOFF_ENTRY.json` (hashed into `manifest.raw_files`).
* Instrument id = the Cboe symbol of the file name (the `VIX3M` / `VVIX` convention):
  `ingest.CBOE_INDEX_EXT_INSTRUMENTS` = VXN, RVX, VXD, VXTLT, OVX, GVZ, VXEEM, VXEFA, VXEWZ, VXFXI, VXSLV, VXHYG, VXAPL,
  VXAZN, VXGOG, VXIBM, VXGS (volatility indices) and PUT, BXM, WPUT, BXMW, CNDR, CLL (option strategy benchmarks).
  VXTYN is not in the raw set (HTTP 403 at staging, PROVENANCE.md); an unknown name refuses the build, and an ext-only
  name is refused in `cboe_indices/`.
* Same columns and rules as the six existing histories: OHLC files read like VIX; close-only files (`DATE,<NAME>`:
  VXTLT, OVX, GVZ, VXHYG and the six benchmarks) are stored as **flat rows** open = high = low = close. Flat rows in
  OHLC files are Cboe's own back-history and are kept and counted (`manifest.sources[cboe.index_history].reader`):
  VXEFA 1,385 (last 2019-05-28), VXSLV 101, VXIBM 25, VXD 15, VXN 12, VXEEM 2, VXAPL 1, VXGOG 1.
* Point in time (A13, ASSUMED, unchanged): `event_time` = trade date 00:00 UTC, `available_ts` = trade date 16:30
  America/New_York (73,800 s EDT / 77,400 s EST). The benchmark indices settle at the close too.
* Quarantine (A6, the generic OHLC rule): **1 ext row**, VXHYG 2017-10-30 close 0.00 (`nonpositive_price`,
  `cboe_indices_ext/VXHYG_History.csv#row=635`); with the existing VIX6M 2019-07-05 row the source has 2.
* Overlap rule: an instrument with a file in both directories keeps the `cboe_indices/` file; the ext close is
  compared on common dates (`ingest.compare_index_closes`) into `reader.overlap` and the recon block
  `informational.cboe_indices_vs_ext_overlap`, and is not stored. **No overlap exists in the staged set** (the 23 names
  are disjoint from VVIX, VIX3M, VIX9D, VIX6M, VIX1D, SKEW), so the block is empty.
* No second source exists for these indices (INGEST-PLAN A10 table: single-source, flagged).

| instrument | rows | first | last | | instrument | rows | first | last |
|---|---|---|---|---|---|---|---|---|
| VXN | 3,975 | 2009-09-14 | 2025-06-30 | | VXIBM | 3,636 | 2011-01-07 | 2025-06-30 |
| RVX | 3,966 | 2009-09-16 | 2025-06-30 | | VXGS | 3,636 | 2011-01-07 | 2025-06-30 |
| VXD | 3,969 | 2009-09-18 | 2025-06-30 | | VXTLT (close) | 5,395 | 2004-01-02 | 2025-06-30 |
| VXEEM | 3,590 | 2011-03-16 | 2025-06-30 | | OVX (close) | 3,967 | 2009-09-18 | 2025-06-30 |
| VXEFA | 4,397 | 2008-01-02 | 2025-06-30 | | GVZ (close) | 3,967 | 2009-09-18 | 2025-06-30 |
| VXEWZ | 3,590 | 2011-03-16 | 2025-06-30 | | VXHYG (close) | 1,611 (+1 q) | 2015-04-22 | 2025-06-30 |
| VXFXI | 2,744 | 2011-03-16 | 2022-02-11 | | PUT (close) | 4,659 | 1991-03-04 | 2025-06-30 |
| VXSLV | 2,775 | 2011-03-16 | 2025-06-30 | | BXM (close) | 5,853 | 2002-03-22 | 2025-06-30 |
| VXAPL | 3,636 | 2011-01-07 | 2025-06-30 | | WPUT (close) | 4,881 | 2006-01-31 | 2025-06-30 |
| VXAZN | 3,636 | 2011-01-07 | 2025-06-30 | | BXMW (close) | 3,265 | 2012-06-29 | 2025-06-30 |
| VXGOG | 3,636 | 2011-01-07 | 2025-06-30 | | CNDR (close) | 9,827 | 1986-06-20 | 2025-06-30 |
| | | | | | CLL (close) | 4,196 | 2008-08-26 | 2025-06-30 |

94,808 rows read (= the CUTOFF_ENTRY `rows_kept` sum), **94,807 stored**, 1 quarantined; `index_daily` 35,642 →
130,449.

## (b) ALFRED release calendars → `macro_events`

| instrument | event | ALFRED rid | release | `time_et` (ASSUMED) | rows (2008+) | of which 2010+ | first | last |
|---|---|---|---|---|---|---|---|---|
| `MACRO.GDP` | GDP | 53 | Gross Domestic Product | 08:30 | 241 | 212 | 2008-01-30 | 2025-06-26 |
| `MACRO.PCE` | PCE | 54 | Personal Income and Outlays | 08:30 | 214 | 187 | 2008-01-31 | 2025-06-27 |
| `MACRO.PPI` | PPI | 46 | Producer Price Index | 08:30 | 224 (+1 q) | 197 | 2008-01-15 | 2025-06-12 |
| `MACRO.RETAIL` | RETAIL | 9 | Advance Monthly Sales for Retail and Food Services | 08:30 | 222 | 196 | 2008-01-15 | 2025-06-17 |
| `MACRO.INDPRO` | INDPRO | 13 | G.17 Industrial Production and Capacity Utilization | 09:15 | 225 | 199 | 2008-01-16 | 2025-06-17 |
| `MACRO.JOLTS` | JOLTS | 192 | Job Openings and Labor Turnover Survey | 10:00 | 179 | 179 | 2010-08-11 | 2025-06-03 |
| `MACRO.CLAIMS` | CLAIMS | 180 | Unemployment Insurance Weekly Claims Report | 08:30 | 846 | 814 | 2009-05-28 | 2025-06-26 |
| `MACRO.UMICH` | UMICH | 91 | Surveys of Consumers | 10:00 | 210 | 186 | 2008-02-01 | 2025-06-27 |
| `MACRO.HOUSING` | HOUSING | 27 | New Residential Construction | 08:30 | 416 | 366 | 2008-01-17 | 2025-06-25 |
| `MACRO.M3` | M3 | 95 | M3 Shipments, Inventories, and Orders | 10:00 full report (212), 08:30 advance durable goods (222) | 434 | 385 | 2008-01-03 | 2025-06-26 |

**3,211 rows**, `macro_events` 566 → 3,777. The 2010+ column matches the INGEST-PLAN row 5 expectations except
RETAIL 196 / JOLTS 179 / PPI 197 (one duplicate each for RETAIL and JOLTS, the PPI Sunday row; the plan counted raw lines).

* Contract: one row per (release, date); `event` = the label above, `scheduled = true`, `time_known = false` (ALFRED
  gives dates only), `event_ts` = date + `time_et` America/New_York → UTC, `time_et` = the family's **standard release
  time (ASSUMED)**, `reference_period` = null (ALFRED gives none; a rule-derived period would be wrong around the 2013
  and 2018-19 shutdowns), `source_url` = `https://alfred.stlouisfed.org/release/downloaddates?rid=<rid>&ff=txt`.
  Note the different reading of `time_known=false` from the macro calendar rows: there it means "no time, event_ts =
  date 00:00 NY"; here `time_et` is filled with the assumed standard time. ISM is not covered (not on ALFRED).
* Naming: the brief's `MACRO.M3` (the plan's table wrote `MACRO.DURABLES (M3)`). ALFRED rid 95 lists both the advance
  report on durable goods (08:30 ET, ~4 weeks after the month) and the full M3 report (10:00 ET, ~5 weeks after):
  `ingest.alfred_release_time` gives 08:30 to an M3 date on day-of-month ≥ 15, 10:00 otherwise (ASSUMED rule; the
  day-of-month histogram is bimodal, 1st-8th vs 21st-31st, with ~25 mid-month dates around shutdowns).
* Scope: release dates from **2008-01-01** (the macro calendar's start); 6,027 earlier lines are read and counted
  (`reader.rows_before_scope`), not stored. The public cutoff is enforced again on `event_ts` (stored rows) and on the
  date (reference lists); a later row refuses the public build.
* Point in time (A13, ASSUMED, the existing `macro_events` rule): the fact is the schedule entry, so
  `event_time = available_ts` = release date − 60 calendar days 00:00 UTC (delay 0 by construction). Agencies publish
  their release calendars for the year ahead (BLS / BEA / Census each autumn; the weekly claims release is fixed every
  Thursday), well over 60 days ahead. Known limitation shared with the macro calendar: dates moved by the 2013 and
  2018-19 shutdowns are stored as published, so they too appear 60 days ahead.
* Quarantine (INGEST-PLAN rule): a duplicate (release, date) is dropped silently and counted (2: RETAIL, JOLTS); a
  stored family's date on a weekend → `weekend_release_date` (**1**: PPI 2010-02-14, a Sunday,
  `alfred/alfred_release_dates_public.csv#row=8141`). Reference lists are not quarantined (FOMC press releases include
  weekends).
* `source_seq` = release id × 10^5 + 0-based data row of the CSV.
* Not stored: rid 10 (CPI), 50 (Employment Situation) and 101 (FOMC press release) feed the A10 block below through
  `manifest.sources[alfred.release_dates].reader.a10_reference_dates` (dates from 2008-01-01); rid 18 (H.15) is ignored.
  An unknown release id or a release name that differs from the expected one refuses the build.

## A10 (informational, `recon.reconcile_alfred`)

Recon report `informational.macro_calendar_vs_alfred`, New-York release dates of the `macro.release_calendar` rows vs
ALFRED, on the overlap window; `equality_rate` = calendar dates ALFRED also lists:

| pair | window | calendar dates | ALFRED dates | common | equality rate | ALFRED only |
|---|---|---|---|---|---|---|
| MACRO.CPI vs rid 10 | 2008-01-16 .. 2025-06-11 | 210 | 225 | 210 | **100 %** | 15 (all mid-February: by their timing the annual seasonal-factor revisions) |
| MACRO.NFP vs rid 50 | 2008-01-04 .. 2025-06-06 | 210 | 215 | 210 | **100 %** | 5 (2012-12-12, 2013-05-06, 2020-05-11, 2024-01-10, 2024-08-21) |
| MACRO.FOMC vs rid 101 | 2008-12-15 .. 2025-06-18 | 136 | 3,334 | 91 | 66.9 % | 3,243 |
| MACRO.FOMC vs rid 101, from 2014-04-03 | 2014-04-03 .. 2025-06-18 | 92 | 3,333 | 91 | 98.9 % | 3,242 (every other business day) |

ALFRED rid 101 lists one date in 2008, none in 2009-2013 and every business day from 2014-04-03, so the FOMC pair is
weak evidence: the 45 calendar dates missing from ALFRED are the 2009-2014-03 gap plus the Sunday emergency cut of
2020-03-15. Not a gate pair (never blocks publication).

The Cboe overlap block `informational.cboe_indices_vs_ext_overlap` is empty (no shared instrument).

## Build cost

Full rebuild in the worktree (`uv run python -m src.etl.ingest --rebuild`, `/usr/bin/time -v`): **2,189 s wall, 7.08 GB
peak RSS** (INFRA-A-000015: 1,269 s / 7.04 GB; the wall difference is machine load from parallel workers, the two new
steps take seconds). Snapshot **`257b63c4892a…`** (was `5bbd121b…` on master; expected: `ingest.py` / `schema.py`
changed, new `index_daily` and `macro_events` files). `index_daily` 35,642 → 130,449, `macro_events` 566 → 3,777,
quarantine 1,221,906 → 1,221,908; every other table unchanged. Log
`docs/audits/gates/2026-11-16_INFRA-A-000016_rebuild_branch.log`.

## Tests

`tests/test_cboe_indices_ext.py` (10): the instrument list against the plan, OHLC / close-only / overlap rows from both
directories on synthetic CSVs, refusals (unknown name, ext-only name in the primary directory, bad columns, unsorted
dates, ext directory without the primary one), the zero-price quarantine and its `raw_row_ref`, the 16:30 ET rule in
EST and EDT, `Store.as_of` at `available_ts` − 1 µs / at `available_ts`; workspace: rows per instrument (sum 94,807),
flat counts, quarantine, delays, raw file count, recon block, values on 2020-03-17.
`tests/test_macro_alfred.py` (15): the release map (no ISM, disjoint ids, standard times), refusals, absent source,
synthetic build (scope, duplicate, Sunday quarantine, GDP 08:30 EST / EDT, INDPRO 09:15, M3 10:00 / 08:30, 60-day lead,
`source_seq`, note and reference lists), `Store.as_of` visibility, the public cutoff on stored and reference rows,
the M3 time rule, `days_to_next_fomc` on a store holding calendar + ALFRED rows, `compare_release_dates`,
`reconcile_alfred`; workspace: counts per instrument, delay 0, quarantine, recon equality rates.
Changed: `tests/test_free_data_sources.py` (the Cboe primary-directory checks now scope to the six primary
instruments), `tests/test_macro_events.py::test_store_lists_macro_instruments` (allows the ALFRED ids).

## Gates

* **Frozen judge A** (rubrics-v2.2, a1d9757) and **full player suite**: both started by the worker on commit f7f30e2
  and stopped by host memory pressure (a concurrent INFRA-A-000017 judge chain; the suite had reached 85 % with no
  failure). Per the coordinator they are re-run sequentially by the coordinator's judge chain on this worktree
  (`/tmp/harness-gates/infra-a-000016_A_frozen.json`, `infra-a-000016_suite.log`) and recorded in the ledger; archive
  target `docs/audits/gates/2026-11-16_INFRA-A-000016_A_frozen-a1d9757.*`.
* Worker-side: `tests/test_cboe_indices_ext.py`, `tests/test_macro_alfred.py`, `tests/test_macro_events.py`,
  `tests/test_free_data_sources.py`, `tests/test_spx_set.py` on the rebuilt layer: **104 passed**;
  `tests/test_ingest_synthetic.py` + the Cboe reader tests: 36 passed.

---

# INFRA-A-000018: Shiller monthly S&P data (`fundamentals_monthly`) + SSGA SPY distributions (`corporate_actions`)

Brief: INGEST-PLAN item 4 (`research/2026-11-15-data-scout/INGEST-PLAN.md` rows 3-4, ordered task 4), the data
prerequisite of the F2-BASIS-FULL card (`research/2026-11-16-sweep-5/README.md`) and of the F2-000009 / F2-000010
"expected dividends" reopen clause. Two new tables, three new sources, one informational recon block, one new
dependency (`xlrd`, installed from the local uv cache, no network) to read the Yale `.xls`. Engine, OMS, strategies,
configs and features are untouched; nothing reads the new rows yet. Not a scored trial.

## Contract

| table | source | raw file | instrument | rows | months / ex-dates |
|---|---|---|---|---|---|
| `fundamentals_monthly` | `shiller.ie_data_nominal_2026_10` | `shiller/ie_data_nominal_vintage2026-10_public.csv` | `SHILLER.SP500` (vintage 2026-10, nominal) | 198 | 2009-01 .. 2025-06 |
| `fundamentals_monthly` | `shiller.ie_data_yale_2023_09` | `shiller/ie_data_yale_vintage2023-09.xls` (sheet `Data`) | `SHILLER.SP500@2023-09` (Yale vintage) | 177 | 2009-01 .. 2023-09 |
| `corporate_actions` | `ssga.spdr_distributions` | `ssga/spdr_etf_historical_distributions_public.csv` | `ETF.SPY` | 66 | 2009-03-20 .. 2025-06-20 |

* `fundamentals_monthly` value columns: `observation_month` (`YYYY-MM`), `price_p` (monthly mean of daily S&P
  composite closes, index points), `dividend_d` / `earnings_e` (12-month trailing totals at annual rates, index
  points; null when the vintage has not filled them: Yale 2023-07..09), `cpi`, `date_fraction`, `long_rate` (GS10,
  percent), `real_price`, `real_dividend`, `real_tr_price`, `real_earnings`, `real_tr_scaled_earnings`, `cape`,
  `tr_cape`, `excess_cape_yield` (Yale vintage only; deflated to that vintage's CPI; null on the 2026-10 rows because
  that vintage's real columns use a post-cutoff CPI and were never staged), `vintage` (`2026-10` / `2023-09`),
  `vintage_date` (file save date). The workbook's bond-return and **10-year forward return** columns (Q..V) are never
  read (`ingest.SHILLER_XLS_COLUMNS` stops at column Q; a test pins it).
* `corporate_actions` value columns: `ticker`, `cusip`, `action_type` (`cash_dividend`; the brief's `type`),
  `ex_date`, `record_date`, `payable_date`, `declaration_date` (null: not in the source), `amount` (cash dividend per
  share, USD, final as paid), `st_capital_gain` / `lt_capital_gain` (per share; blank = null; SPY has none > 0),
  `frequency`. Only SPY is stored (the plan lists no other ticker; the file has 152).
* Month labels: the workbook's float `YYYY.MM` (`2009.1` = October, `2009.01` = January; rounded to 2 dp) and the
  CSV's `YYYY-MM` go through one function, `ingest.shiller_month`.
* **Scope: observation months / ex-dates from 2009-01-01** (task window 2010-01 .. 2025-06 plus one year of warm-up for
  12-month trailing windows). The 1871-2008 rows (1,656 per vintage) and 65 SPY rows before 2009 are read, counted
  (`reader.rows_before_scope`) and not stored. Reason besides scope: judge A3 draws T uniformly over the event_time span
  of all tables (now from 1986), and rows from 1871 would leave more than 90 % of its probes empty (A3 FAIL). The public
  cutoff is enforced again on `event_time` (a later row refuses the public build).
* `source_seq`: CSV 0-based data row (SSGA: of the whole file, all tickers); workbook: 0-based row of the `Data` sheet.

## Point in time (A13, ASSUMED)

* **Shiller**: `event_time` = the observation month's last calendar day 00:00 UTC; `available_ts` = **the day after
  the vintage file's save date, 00:00 UTC, for every row of the vintage** (2026-10 vintage: 2026-10-06; Yale: 2023-09-18);
  `knowledge_from = available_ts`. Shiller interpolates D and E from quarterly S&P reports and revises them (and
  re-deflates the real columns) at every vintage, so a monthly value is only known as of its vintage. The Yale
  vintage's last month (2023-09, whose P is the 1 September close and CPI an estimate) ends after the save date: its
  `available_ts` is clamped up to its `event_time` 2023-09-30 (store invariant `available_ts >= event_time`).
  **Consequence:** `SHILLER.SP500` (vintage 2026-10) is **not visible at any T ≤ 2025-06-30**, and
  `SHILLER.SP500@2023-09` only from 2023-09-18. A point-in-time user at D < 2023-09-18 sees no Shiller row at all; use
  the SPY distributions (below) or, for D ≥ 2023-09-18, Yale-vintage values lagged as the user's rule requires.
  INGEST-PLAN row 3 had proposed per-row rules (month end + 6 months for D / E, + 20 days for P / CPI / GS10); the brief
  replaced them with the whole-vintage rule, which is the only one that does not let a revised value leak backwards.
  The 2026-10 vintage's 2025-01..06 D / E also contain post-cutoff revisions (raw PROVENANCE), which the rule keeps
  out of every as-of view inside the data window.
* **SPY**: `event_time` = ex-date 00:00 UTC; `available_ts` = **`event_time` (delay 0)**. The source has no declaration
  date. The brief's fallback "ex-date − 10 business days" is **not representable**: `available_ts >= event_time` is a
  store invariant (`ingest._contract_frame` clamps) and `as_of` also requires `event_time <= T`, so the row cannot be
  visible before its ex-date whatever `available_ts` says; it would also claim the amount up to two weeks before SSGA
  declares it (INGEST-PLAN: 2-4 business days before the ex-date). Moving `event_time` to the declaration (the
  `macro_events` schedule pattern) would break the brief's `event_time = ex_date` and still need a declaration date.
  Ex-date 00:00 UTC (19:00 / 20:00 ET the evening before) is after every plausible declaration, so the rule is
  conservative. `payable_date` can lie after the cutoff (2025-06-20 ex → 2025-07-31 payable): a scheduled date published
  with the declaration, not a post-cutoff market number.

## Quarantine (A6)

* Shiller (first match wins): `unparsable_date`, `nonpositive_price` (P missing / non-numeric / ≤ 0),
  `nonpositive_cpi`, `duplicate_month` (first kept). Blank / `NA` value cells → null, not quarantined (D / E of the
  last months of a vintage, CAPE before 1881). **0 rows** on the real files.
* SSGA (first match wins): `unparsable_date` (ex / record / payable; the quarantine copy's event_time is 1970-01-01 when
  the ex-date itself is unparsable), `nonnumeric_amount`, `negative_amount` (dividend or a capital gain < 0),
  `ex_after_payable`, `duplicate_ex_date` (second row for the same (ticker, ex-date); first kept). **0 rows** on SPY.
* Quarantine file columns `table = fundamentals_monthly | corporate_actions`, `raw_row_ref = <file>#row=<n>`.

## A10 (informational, `recon.reconcile_dividends`)

Recon report `informational.dividends_shiller_spy_implied`, observation months 2010-01 .. 2025-06, read through
`Store.as_of` at the far future (an audit view). Tolerances were fixed in `recon.py` before the numbers were read.

| pair | months | tolerance | within | mean / median diff | max abs diff | note |
|---|---|---|---|---|---|---|
| Shiller P (2026-10) vs monthly mean of `bars_1m` SPX last-RTH-bar closes | 186 | 0.1 % | 184 (98.9 %) | 0.000 % / 0.000 % | 0.30 % (2016-08), 0.23 % (2024-01) | corr 1.000; the two misses are Shiller-side (full months in the store) |
| Shiller GS10 vs monthly mean of FRED DGS10 (`RATES.USD.CMT.10Y`) | 186 | 1 bp | 184 (98.9 %) | −0.25 / 0.00 bp | 42.9 bp (2019-07) | Shiller prints 1.63 for both 2019-07 and 2019-08 (2019-07 GS10 was 2.06): a copy error in the workbook; 2019-06 1.4 bp |
| 10 × SPY trailing-365-day dividends / P vs Shiller D / P | 186 | 25 bp | 186 (100 %) | −7.2 / −7.4 bp | 15.6 bp | corr 0.994; 10 × SPY / D mean 0.960 (0.917 .. 1.002): SPY pays net of its expense ratio, quarterly in arrears |
| option-implied q vs Shiller D / P | 168 (2010-01 .. 2023-12) | 50 bp | 59 (35.1 %) | +5.6 / −6.3 bp | 787 bp (2011-09) | sd 184 bp, median abs 91 bp, corr 0.29 |
| option-implied q vs SPY trailing yield | 168 | 50 bp | 57 (33.9 %) | +12.7 / +1.1 bp | 792 bp | sd 185 bp, corr 0.27 |
| Shiller vintage 2026-10 vs 2023-09 (P / D / E) | 165 / 162 / 162 | 1 % (descriptive) | 99.4 % / 100 % / 100 % | D identical on every common month | P 2.4 % (2023-09: Yale's 1 Sept close) | 2009-2023 D was not revised between the vintages |

Option-implied q = r − (r − q): r = the 3-month T-bill (`RATES.USD.TBILL.3M`, FRED DTB3, bank discount → continuous
act/365 over 91 days) of the chain date; (r − q) = ln(F / S) / τ from the put-call-parity forward of
`src.volagent.surface.parity_forward` (the F2-000010 method; the brief's `src/features/implied.py` does not exist) on the
SPX AM monthly expiry with days-to-expiry nearest 30 in [15, 60], on the month's last `options_eod` chain date
(OptionsDX 16:00 ET snapshot, so 2010-01 .. 2023-12). Reading: the implied q is **unbiased in the median** (−6 bp) but a
single month-end EOD snapshot is too noisy (sd ~1.8 pp, the asynchronous-snapshot problem F2-000010 found) to stand in
for realised dividends month by month; it does not meet the 50 bp tolerance on 65 % of months. The realised sources
agree with each other (P, GS10, SPY vs D) within tolerance apart from three Shiller-side cells. Not a gate pair (never
blocks publication).

## F2-BASIS-FULL inputs now in the store

| input | table / instrument | visible at D | note |
|---|---|---|---|
| daily risk-free rate | `rates_daily` `RATES.USD.TBILL.4W` / `TBILL.3M` (FRED DTB*), also `BILL.<N>W.BDR` (Treasury) | FRED: next federal business day 16:15 ET; Treasury: D 18:00 ET | bank discount; `recon.tbill_discount_to_cc` converts to continuous |
| realised SPY dividends and ex-date calendar | `corporate_actions` `ETF.SPY` (2009-03 .. 2025-06) | from the ex-date 00:00 UTC | 10 × SPY ≈ 0.96 × Shiller D (A10) |
| index-level trailing dividend D (and P, E, GS10, CAPE) | `fundamentals_monthly` `SHILLER.SP500@2023-09` (Yale) | from 2023-09-18 only | `SHILLER.SP500` (2026-10) is never visible inside the data window |
| ES futures and SPX spot, minute-synchronous | `bars_1m` `ES.F.<expiry>` (2010-06 ..), `SPX` (2008 ..) | +61 s (ASSUMED) | ES final settlement: `index_daily` `SPX.SET` quarterly rows |
| option-implied r − q (cross-check only) | `options_eod` + `src.volagent.surface.parity_forward` | +86,401 s | 2010-01 .. 2023-12; noisy month by month (A10) |

Implication for the card's q̂(D, T) = D_Shiller(latest visible) × s(D, T): under the whole-vintage rule no Shiller
value is visible before 2023-09-18, so for 2010-06 .. 2023-09 the card needs a SPY-only q̂, e.g. 10 × the SPY
dividends with ex-dates in (D − 365, T − 365] (last year's same-window dividends, fully point in time from
`corporate_actions`), or a coordinator decision to accept a lagged-Shiller rule. The card's K0 line ("no Shiller value
with available_ts > D") will otherwise find no Shiller rows before 2023-09-18.

## Build cost

Full rebuild in the worktree (`uv run --offline python -m src.etl.ingest --rebuild`, `/usr/bin/time -v`): **1,473 s
wall, 7.15 GB peak RSS** (INFRA-A-000016: 2,189 s / 7.08 GB; the two new steps take about a second; the recon block
adds ~20 s, mostly the SPX bar and month-end chain reads). Snapshot **`0cd7bc2ce855…`** (was `257b63c4892a…`;
expected: `ingest.py` / `schema.py` / `pyproject.toml` / `uv.lock` changed and 49 new files). Against the previous
manifest every one of the existing files is byte-identical (0 changed, 0 removed), quarantine unchanged at 1,221,908
rows; new: `fundamentals_monthly` 375 rows (32 files), `corporate_actions` 66 rows (17 files). A13 delays:
`shiller.ie_data_nominal_2026_10` 40,003,200 .. 557,884,800 s, `shiller.ie_data_yale_2023_09` 0 (the clamped 2023-09
row) .. 461,635,200 s, `ssga.spdr_distributions` 0 s. Log `docs/audits/gates/2026-11-16_INFRA-A-000018_rebuild_branch.log`.

## Tests

`tests/test_dividends_shiller_ssga.py` (34): the month-label parser (14 cases incl. `2009.1` = October), month-end and
vintage availability instants, numeric cell parsing, header refusals, absent sources, a synthetic Shiller build (scope,
blank D / E kept as null, every quarantine reason, `raw_row_ref`, reader note), Shiller PIT (`as_of` at
2025-06-30 and at `available_ts` − 1 µs empty, all rows at `available_ts`), the public cutoff on both sources, the Yale
workbook read in place (1,833 rows, October parsing, the clamped 2023-09 row, visibility from 2023-09-18; skipped
without the raw store), a synthetic SSGA build (other ticker ignored, scope, every quarantine reason, capital-gain
blanks, payable after cutoff), SPY PIT at the ex-date, the source registry and the forward-return guard, and the A10
helpers (`trailing_sum`, `tbill_discount_to_cc`, `compare_monthly`, `implied_rq_month_ends` on a synthetic SPX chain
with C − P = DF (F − K) exactly, `reconcile_dividends` on a synthetic store and on an empty one); workspace: counts per
instrument, delays, quarantine, raw files, recon block.

## Gates

* **Frozen judge A** (rubrics v2.1 frozen, harness a1d9757, evaluator VERIFIED; `eval.sh --component A --workspace
  <worktree>`, commit 6b3376e, snapshot `0cd7bc2ce855…`): **A 14/14 PASS**. A1 15 tables conform (incl. the two new
  ones); A3 10,000 probes over 337 instruments, 0 violations, 7,588 empty (INFRA-A-000016: 7,581 / 334 instruments;
  the 2009 scope keeps the probe span unchanged); A7 0 duplicates on 15 tables; A10 3 pairs, 32 breaks all explained;
  A11 91,373 files, id reproduces; A13 28 sources documented; A14 1,497 tests, coverage 95.1 %, **799 s** of the 900 s
  cap (INFRA-A-000016 ran it too; headroom ~100 s), peak 7.3 GB. JSON / log
  `docs/audits/gates/2026-11-16_INFRA-A-000018_A_frozen-a1d9757.*`.
* **Player suite** (`uv run --offline pytest -q tests -p no:cacheprovider`, worktree, raw store present): **1551
  passed, 2 skipped, exit 0**, 36 m 48 s, peak RSS 11.13 GB. Log
  `docs/audits/gates/2026-11-16_INFRA-A-000018_suite_worktree.log`.

---

# DATA-SCOUT-001 (2026-11-15): free sources staged, not yet ingested

These raw directories exist under `~/quant/data/raw/` with `PROVENANCE.md`, `SHA256SUMS` and `CUTOFF_ENTRY.json`, and are merged into the root `CUTOFF.json` / `SHA256SUMS`. **No reader, table or manifest source exists for them yet.** Each is a public cut ≤ 2025-06-30. The proposed tables, PIT rules, quarantine rules and A10 pairs are in `research/2026-11-15-data-scout/INGEST-PLAN.md`; the full catalogue is `~/quant/data/raw/DATA-CATALOG.md`.

| raw dir | staged, not yet ingested — proposed target |
|---|---|
| `fred/` | **ingested** by INFRA-A-000015 (`fred.h15_daily` → `rates_daily`, 2010-01-01 .. 2025-06-30) |
| `treasury/` | **ingested** by INFRA-A-000015 (`treasury.par_curve`, `treasury.bill_rates` → `rates_daily`, 2010-01-04 .. 2025-06-30) |
| `shiller/` | **ingested** by INFRA-A-000018 (`shiller.ie_data_nominal_2026_10`, `shiller.ie_data_yale_2023_09` → new `fundamentals_monthly`, SHILLER.SP500 / SHILLER.SP500@2023-09 from 2009-01) |
| `ssga/` | **ingested** by INFRA-A-000018 (`ssga.spdr_distributions` → new `corporate_actions`, ETF.SPY from 2009-01-01) |
| `alfred/` | **ingested** by INFRA-A-000016 (`alfred.release_dates` → `macro_events`, MACRO.GDP .. MACRO.M3 from 2008-01-01; CPI / NFP / FOMC lists reconcile only) |
| `fed_fomc/` | new `text_documents`, only when an NLP card exists (FOMC statements / minutes HTML) |
| `cboe_indices_ext/` | **ingested** by INFRA-A-000016 (`cboe.index_history` → `index_daily`, 23 instruments, 94,807 rows) |
| `cboe_putcall/` | new `volume_daily` (Cboe put/call volumes 2003-2019) |
