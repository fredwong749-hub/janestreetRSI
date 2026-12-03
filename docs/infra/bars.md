# Bars & sessions — the single bar builder (Rubric A5 / A6 / A14)

Code: `src/etl/sessions.py` (session rules), `src/etl/bar_builder.py` (`build_bars`, the only
bar builder), `src/validate/completeness.py` (A5 report).
Tests: `tests/test_bar_builder_expect.py` (named expect cases), `tests/test_ohlc_invariants.py`
(hypothesis), `tests/test_completeness.py`.
Trial: INFRA-A-000002 (r2: session phases, RTH-only expectation, CME holiday sessions,
explained gaps — per Orchestrator decisions of 2026-11-10).

## 1. Conventions

* All timestamps are UTC, tz-aware, nanosecond. Exchange local time appears only in the rule
  tables of `sessions.py`; DST is applied by `tz_localize` (America/New_York, America/Chicago).
* A **session** is keyed by its **trade date**. `open` inclusive, `close` exclusive.
  Globex/CFE sessions open 17:00 CT on the previous *calendar* day (Sunday for Monday;
  holiday evening after a full closure, e.g. 25-Dec 17:00 CT for 26-Dec).
* A **bar** is labelled with its **start** time. A 1-minute bar `t` belongs to a session iff
  `open <= t < close` and `t` is not inside a break.
* **Session phase.** Every bar carries `session_phase` = `sessions.classify_session(inst, ts)`:

  | phase | meaning | tradable | expected |
  |---|---|---|---|
  | `rth` | SPX 09:30–16:00 ET **incl. the 16:00 closing-print minute**; ES/VX [09:30, 16:00) ET inside the venue session, NYSE trading days only (early close [09:30, 13:00) ET) | yes | yes (A5 gate) |
  | `eth` | rest of a futures venue session (overnight, 16:00 ET→close, US-holiday mornings) | yes | informational |
  | `pre_open` | SPX: earlier than 09:30 ET on an NYSE trading day (ET calendar day) | **no** | no |
  | `post_close` | SPX: after the closing-print minute on an NYSE trading day (vendor 16:01–16:15 prints) | **no** | no |
  | `halt` | scheduled pause inside a session (15:15–15:30 CT, US-holiday halt) or the daily maintenance gap between sessions (≤ 60 min) | no | no |
  | `closed` | everything else (weekend, full holiday, multi-day pause) | no | no |

  `build_bars` keeps `pre_open`/`post_close` rows as bars (so canonical tables keep vendor
  prints) and drops `halt`/`closed` rows (counted in `report.n_outside_session`).
  **Consumers (Store / strategy code) must filter `session_phase in ('rth','eth')`** —
  `post_close`/`pre_open` bars are never tradable. The judge's A5 counts
  `session_phase == 'rth'` rows against `expected_bar_count`.
* Buckets for `freq > 1m` are anchored at the start of each **phase segment** — session open,
  end of each break, RTH open and RTH close — so no bar straddles a phase boundary. The last
  bucket of a segment may be shorter than `freq`; it is emitted with `partial=True` (e.g. SPX
  1h bar 12:30–13:01 ET on an early-close day; ES 1h bar 08:00–08:30 CT `eth` before the RTH
  open; ES 30m bar 15:00–15:15 CT before the pre-2021 halt). `1d` = **one bar per (session,
  phase)**: an ES trade date gives an `eth` and an `rth` daily bar; `partial=True` marks an
  abbreviated session.
* **SPX closing-print minute.** The SPX index is computed 09:30–16:00 ET; the vendor bar
  stamped 16:00 ET carries the official closing print (16:01–16:05 bars are stale repeats).
  The SPX session is therefore `[09:30, 16:01)` ET (391 one-minute bars; early close
  `[09:30, 13:01)` = 211). For `freq > 1m` the 16:00 minute is folded into the preceding
  bucket (15:55 5m bar covers 15:55–16:01) instead of forming a 1-minute stub bar, so 5m = 78,
  30m = 13, 1h = 7 bars.

## 2. Session tables

### SPX (S&P 500 index print) — instrument `SPX`

| item | rule | source |
|---|---|---|
| trading days | NYSE sessions (`exchange_calendars` XNYS 4.13.2: holidays, 2012-10-29/30 Sandy, 2018-12-05, 2025-01-09 closures) | NYSE holidays & trading hours, https://www.nyse.com/markets/hours-calendars |
| regular session (`rth`) | 09:30–16:00 ET inclusive of the 16:00 closing-print minute: `expected_bar_count('SPX', d, '1m') = 391` | Orchestrator decision 1 (2026-11-10); S&P DJI: index calculated during NYSE core hours; vendor data (2008–2025: 4364 of 4401 days (99.2 %) have the 16:00 bar) |
| early close | 13:00 ET (+ print minute) on XNYS early-close days: 211 | NYSE early-close schedule (XNYS `early_closes`) |
| `post_close` | vendor prints after the closing-print minute (16:01–16:15 ET; 24 331 bars 2008–2025) kept in canonical, never expected, never tradable | decision 1 |

| freq | 1m | 5m | 15m | 30m | 1h | 1d |
|---|---|---|---|---|---|---|
| full day `rth` | 391 | 78 | 26 | 13 | 7 | 1 |
| early close `rth` | 211 | 42 | 14 | 7 | 4 | 1 |

### ES (CME Globex E-mini S&P 500) — instruments `ES`, `ES_c0`

Open 17:00 CT previous calendar day. Close / halts by regime (trade date, CT):

| regime | first trade date | close | intraday halt | 1m bars `all` (full day) | `rth` | `eth` |
|---|---|---|---|---|---|---|
| R1 | (≤ 2010-06-07, data start) | 16:30 | 15:15–15:30 | 1395 | 390 | 1005 |
| R2 | 2012-11-19 | 16:15 | 15:15–15:30 | 1380 | 390 | 990 |
| R3 | 2015-09-21 | 16:00 | 15:15–15:30 | 1365 | 390 | 975 |
| R4 | 2021-06-28 | 16:00 | none | 1380 | 390 | 990 |

**A5 gates on RTH only** (Orchestrator decision 2): `expected_bar_count('ES'|'ES_c0', d, '1m')`
= 390 on a full NYSE day, 210 on an NYSE early-close day, **0** when the NYSE is closed
(US-holiday morning, Good Friday NFP session, emergencies) and 0 for `ES_c0` on quarterly
expiry Fridays (the expiring contract stops at the 09:30 ET SOQ). Overnight minutes without
trades are legitimate; ETH completeness is reported separately (`phase="eth"`) as
information. `rth` 5m = 78, 1h = 7 (last partial 14:30–15:00 CT).

| item | rule |
|---|---|
| trading days | `exchange_calendars` CMES (Globex equity; trades on most NYSE holidays) + special sessions below |
| US holiday (NYSE closed, Globex open: MLK, Presidents, Memorial, Juneteenth, July 4, Labor, Thanksgiving) | **not an ES trade date**: the holiday-morning trading (17:00 CT the day before → halt) is booked by CME to the next trade date and modelled as a leading segment of that session, followed by a `halt` to its regular 17:00 CT open. Holiday halt **10:30 CT up to 2014-02-17, 12:00 CT from 2014-05-26** (see "ES holiday sessions") |
| NYSE early-close day | halt 12:15 CT |
| daily settlement | 15:00 CT (= 16:00 ET), informational (`ES_SETTLEMENT_CT`) |
| quarterly expiry | 3rd Friday of Mar/Jun/Sep/Dec (prior business day if holiday); expiring contract terminates at the 09:30 ET (08:30 CT) SOQ open |
| `ES_c0` only | Databento `ES.c.0` is calendar-rolled and holds the expiring contract on expiry Friday; verified on all 61 expiries 2010–2025 (no bar after 08:30 CT; on 59 the last bar is 08:29, on 2018-06-15 and 2023-06-16 one bar is stamped exactly 08:30 and is dropped as out-of-session). `ES_c0` session closes 08:30 CT on expiry Fridays (930 bars in R4). |

ES special sessions (`ES_SPECIAL_SESSIONS`, open 17:00 CT prev. day):

| trade date | close CT | reason |
|---|---|---|
| 2012-04-06, 2015-04-03, 2021-04-02, 2023-04-07 | 08:15 | Good Friday with US employment report |
| 2012-10-29, 2012-10-30 | 08:15 | Hurricane Sandy (NYSE closed) |
| 2018-12-05, 2025-01-09 | 08:30 | national day of mourning (NYSE closed) |

Sources: CME Group E-mini S&P 500 contract specifications (trading hours, termination of
trading), https://www.cmegroup.com/markets/equities/sp/e-mini-sandp500.contractSpecs.html ;
CME Group holiday calendar / Globex holiday notices, https://www.cmegroup.com/trading-hours.html ;
CME notice eliminating the 15:15–15:30 CT equity-futures halt (effective trade date 2021-06-28).
**Regime boundary dates (2012-11-19, 2015-09-21, 2021-06-28) and the special-session close
times were located in the Databento ES 1-minute data** (first trade date where minutes in the
affected window appear/disappear on every day); the exchange notices were not re-fetched in
this session (no network access was used), so the URLs above are cited from the CME site
structure as known, access date not re-verified (2026-11-10).

### ES holiday sessions (CME Globex holiday schedules, 2012–2014)

cmegroup.com refuses scripted downloads (HTTP 403), so the schedules were read from the
Internet Archive copies of the CME files (`https://www.cmegroup.com/tools-information/holiday-calendar/files/<file>`,
accessed 2026-11-10 via `https://web.archive.org/web/<snapshot>/…`). Every schedule reads,
for "CME & CBOT Equity Products": *"1700 CT – Regular open for trade date <next business
day>" … "<halt time> CT – Trading halt" … "1700 CT – Halted products resume trading"*.

| holiday | file | snapshot | halt | booked to |
|---|---|---|---|---|
| 2012-09-03 Labor Day | 2012-labor-day.pdf | 20120915003437 | 10:30 | 2012-09-04 |
| 2012-11-22 Thanksgiving | 2012-thanksgiving.pdf | 20121119072531 | 10:30 | 2012-11-23 |
| 2013-01-21 MLK | 2013-martin-luther-king.pdf | 20140124061751 | 10:30 | 2013-01-22 |
| 2013-02-18 Presidents | 2013-presidents-day.pdf | 20140824051013 | 10:30 | 2013-02-19 |
| 2013-05-27 Memorial | 2013-memorial-day.pdf | 20130717113133 | 10:30 | 2013-05-28 |
| 2013-07-04 Independence | 2013-4th-of-july.pdf | 20130623205825 | 10:30 | 2013-07-05 |
| 2013-09-02 Labor Day | 2013-labor-day.pdf | 20140214072039 | 10:30 | 2013-09-03 |
| 2013-11-28 Thanksgiving | 2013-thanksgiving.pdf | 20140214062836 | 10:30 | 2013-11-29 |
| 2014-01-20 MLK | 2014-martin-luther-king-holiday-schedule.pdf | 20140326160215 | 10:30 | 2014-01-21 |
| 2014-02-17 Presidents | 2014-presidents-day-holiday-schedule.pdf | 20140214192332 | 10:30 | 2014-02-18 |
| 2014-05-26 Memorial | 2014-memorial-day-holiday-schedule.pdf | 20140708020155 | **12:00** | 2014-05-27 |
| 2014-12-31 / 2015-01-01 | 2015-new-years-holiday-schedule.pdf | 20150121141043 | Dec 31 regular close 16:15 CT; Jan 1 Globex closed | — |

Data check (Databento ES.c.0): every US-holiday morning 2010-07-05 … 2012-09-03 ends with
the 10:29 CT bar, every one from 2014-05-26 on ends with 11:59 (or a single 12:00 print). The
previous model (12:00 CT for all years, holiday as its own trade date) was wrong on both counts
for 2010–2014.

### Zero-bar ES days (`sessions.explained_gaps`)

The 15 zero-bar ES.c.0 trade dates of the r1 report, after investigation:

| date(s) | verdict | reason | source |
|---|---|---|---|
| 2012-11-22, 2013-01-21, 2013-02-18, 2013-05-27, 2013-07-04, 2013-09-02, 2013-11-28, 2014-01-20, 2014-02-17 | explained, `kind=no_session` | no CME trade date (US holiday; morning booked to the next trade date); no RTH expected | CME Globex holiday schedule (table above) |
| 2014-06-12, 2014-06-13, 2014-09-23, 2014-09-24, 2014-09-25 | explained, `kind=vendor_outage` | exchange traded; vendor marks GLBX.MDP3 non-available on these UTC dates | Databento `metadata.get_dataset_condition?dataset=GLBX.MDP3` (snapshot `data/raw/databento/dataset_condition_2026-11-10.json`) |
| 2014-12-31 | **unexplained** | CME schedule shows a regular session (close 16:15 CT); vendor does not flag the day; no bars | — |

Caveat on the nine holidays: the holiday-morning minutes themselves (e.g. Sun 17:00 →
Mon 10:30 CT) *did trade* per the CME schedule but are absent from the vendor file for
2012-11-22 … 2014-02-17 (present for every other holiday). They are counted as unexplained
**ETH** gaps of the next trade date; the `explained_gaps` entry explains only why the holiday
itself has no trade date/RTH. `vendor_outage` entries are vendor-sourced, not exchange-sourced
— the judge's acceptance rule decides whether that suffices.

### ES dated contracts — instruments `ES.F.<expiry>` (INFRA-A-000006)

Canonical ids `ES.F.<YYYY-MM-DD>` (expiry = `es_quarterly_expiry`), 65 contracts 2010-06-18 … 2026-06-18 from the
Databento `ES.FUT` parent files (`DATA.md`). Session rules = the ES venue rules above, with two differences:

| item | rule |
|---|---|
| expiry day | the contract's own expiry Friday closes at 08:30 CT (the 09:30 ET SOQ), `close_reason=contract_expiry`, no `rth`; **no session after the expiry day** (`get_session` → `None`). On every *other* quarterly expiry Friday the contract trades the full venue session (unlike `ES_c0`, which holds the expiring contract that day). |
| **A5 RTH expectation: front window only** | `expected_bar_count('ES.F.<E>', d, '1m')` (any phase) is the venue count only for `es_front_window(E)[0] <= d < E`, i.e. from the **previous quarterly expiry Friday** (when the previous contract stops at the SOQ and the RTH session belongs to this contract) to the day before its own expiry; **0 on every other day**. Outside the window the contract is a deferred month (second, third … contract) that trades sporadically (a few hundred minutes a day as the second month, a handful as a back month); its minutes are kept in `bars_1m` but are not expected. The window is the calendar counterpart of the vendor's `ES.c.0` rule (`(previous expiry, expiry]`): the two differ only on the two expiry Fridays, where `ES.c.0` has no RTH (explained gap `es_expiry_no_rth`) and the dated contract carries it. A volume-based front definition was not used because `sessions.py` must stay a pure calendar (the judge calls `expected_bar_count(instrument, date)` with nothing else). |
| explained gaps | `manifest.explained_gaps` lists, per dated contract, every CME-scheduled day between its first and last RTH day without an `rth` bar: inside the front window the venue reasons (NYSE holidays, CME holiday sessions 2012–14, vendor outages, 2014-12-31) with the same sources as `ES.c.0`; outside it `deferred_month_no_rth` (5,222 entries over the 65 contracts; reason + source = the rule above + the raw file). The `ES.c.0` entries `es_expiry_no_rth` now name the dated contract that carries the RTH session of that Friday. |

Verified on the raw files (`tests/test_es_dated.py`): every one of the 61 expiry Fridays 2010-06-18 … 2025-06-20 has
the full RTH session (≥ 388 of 390 bars) on the next contract `ES.F.<next expiry>`, and the expiring contract has no
bar at or after its SOQ. Inside the front windows the dated contracts miss the same minutes as `ES.c.0` (they are the
same bars: `recon` pair 3), so the per-contract missing fraction is 0.0 % everywhere once the March-2020 halts (next
section) are modelled; the judge-style per-instrument check (`expected_bar_count` summed over days with an `rth` bar)
reports 0 unexplained days and 0.000 % missing for all 65 contracts.

### ES intraday halts (market-wide circuit breakers, March 2020)

`ES_INTRADAY_HALTS_ET` in `sessions.py` models the four NYSE market-wide circuit-breaker Level 1 halts, during which CME
equity-index futures halted too, as session breaks (`halt`) for `ES`, `ES_c0` and every dated contract:

| date | MWCB trigger → reopening (ET, SEC Release 34-92428 pp. 7-8) | modelled halt (bar labels, ET) | rth bars |
|---|---|---|---|
| 2020-03-09 | 09:34:13 → 09:49:13 | [09:36, 09:49) | 377 |
| 2020-03-12 | 09:35:44 → 09:50:44 | [09:37, 09:50) | 377 |
| 2020-03-16 | 09:30:01 → 09:45:01 | [09:31, 09:45) | 376 |
| 2020-03-18 | 12:56:17 → 13:11:17 | [12:58, 13:11) | 377 |

Source: SEC Release No. 34-92428 (SR-NYSE-2021-40, 2021-07-16, "Notice of Filing of Proposed Rule Change to Adopt on a
Permanent Basis the Pilot Program for Market-Wide Circuit Breakers in Rule 7.12"),
https://www.sec.gov/files/rules/sro/nyse/2021/34-92428.pdf (fetched 2026-11-12), which gives the trigger and reopening
instants; NYSE Rule 7.12; CME equity index futures halt in coordination with the MWCB. The bar-label boundaries are
taken from the data: the minutes with no ES print are identical in `ES.c.0` and in the dated contract on all four days
(the futures printed for one to two minutes after the cash trigger). This replaces the earlier "not modelled" status
(the `partial_day_halt` explained-gap entries for `ES.c.0` are kept). Effect: `ES.c.0` RTH missing bars 2 439 → 2 386
(0.165 %, unexplained 0.031 %); no canonical byte changes (no bar existed in the windows).

### VX (Cboe Futures Exchange VIX futures) — instruments `VX`, `VX_c0`

| item | rule | source |
|---|---|---|
| trading days | NYSE sessions (Cboe holiday calendar follows NYSE) | https://www.cboe.com/about/hours/ |
| session | 17:00 CT (prev. day) – 16:00 CT, halt 15:15–15:30 CT (1365 one-minute bars; `rth` [09:30, 16:00) ET = 390, same definition as ES) | VX contract specs, https://www.cboe.com/tradable_products/vix/vix_futures/specifications/ |
| NYSE early-close day | close 12:15 CT | CFE holiday hours |
| final settlement date | Wednesday 30 days before the 3rd Friday of the following month; if that Friday is a Cboe holiday, 30 days before the preceding business day; if the Wednesday is a holiday, the preceding business day | VX specs; **verified 159/159 against `~/quant/data/raw/cboe/VX_contracts/VX_<expiry>.csv` (2013-01-16 … 2026-03-18)**, incl. 2022-03-15 (Tuesday, Good-Friday rule) |
| expiring contract | trading ends 08:00 CT on the final settlement date; settles to the VIX SOQ | VX specs |
| `VX_c0` only | front-month series closes 08:00 CT on final settlement dates | |

Caveat: no VX intraday data is held (only daily), so VX session times are calendar-only and
not validated against bars; VX extended-hours history before ~2016 is not modelled (current
regime applied to all dates).

### Data-only observations (not modelled as rules)

* ES 15:15 CT and 16:00 CT bars: in R1–R3, ~250 one-minute bars over 15 years stamped exactly
  at the halt/close minute (trades printed at hh:mm:00.x). Dropped as out-of-session and
  counted.
* ES 12:00 CT prints on 2015-07-03 and 2018-09-03 (one bar stamped exactly at the holiday
  halt) are classified `closed`/`halt` and dropped.
* ES 2020-03-09, 03-12, 03-16, 03-18: the market-wide circuit-breaker halts are modelled since
  INFRA-A-000006 (section "ES intraday halts" above); previously 53 unexplained RTH bars.
* ES 2012-07-03: after the 12:15 CT early halt, Globex reopened 15:30–16:30 CT (52 bars). Not
  modelled (no source document in hand) → counted as out-of-session.
* ES 2018-08-05 (Sunday) one bar at 16:59 CT, one minute before open → out-of-session.

## 3. `build_bars` contract (how the evaluator calls it)

```python
from src.etl.bar_builder import build_bars, build_bars_with_report
from src.etl.sessions import get_session_rules, session_bounds, is_trading_day, \
    expected_bar_count, early_close

bars = build_bars(events, "5m", get_session_rules("ES_c0"))   # or session_rules="ES_c0"
bars, report = build_bars_with_report(events, "1m", "SPX")    # + missing minutes, drops
expected_bar_count("ES", d, "1m")                # rth (default) | phase="eth" | phase="all"
classify_session("ES", ts_utc)                   # 'rth'|'eth'|'post_close'|'pre_open'|'halt'|'closed'
classify_sessions("ES", ts_index)                # vectorised
explained_gaps("ES_c0", "2010-06-08", "2025-06-30")  # [{instrument, date, reason, source, kind, ...}]
```

* `events`: DataFrame with `ts` (tz-aware) + `price`[, `size`] (ticks) **or**
  `open, high, low, close`[, `volume`] (bars, bar-start labelled, width `src_freq`, default
  `1m`). A DatetimeIndex `ts`/`ts_event` is accepted.
* `freq`: `1m, 5m, 15m, 30m, 1h, 1d` (must be a multiple of `src_freq`).
* Output columns: `ts` (UTC bar start), `trade_date`, `session_phase`,
  `open, high, low, close, volume`, `n_events`, `n_missing_src` (Int64; `<NA>` for ticks and
  for `pre_open`/`post_close` bars), `partial`. Rows sorted by `(ts, session_phase)`.
* Rows in a `halt`/`closed` phase are dropped and counted (`report.n_outside_session`); no bar
  is ever produced there. `report.n_bars_by_phase` counts output bars per phase.
* **No filling.** Empty buckets are not emitted; `report.missing_src_minutes` lists every
  missing source minute in the sessions touched; `n_missing_src` counts them per bar;
  `bars.attrs["build_report"]` has the summary.
* **Invariants by construction**: invalid input rows (NaN/inf/≤0 price, negative/NaN volume,
  `low > min(o,c)`, `high < max(o,c)`) raise `ValueError` (default) or, with
  `on_invalid="drop"`, are removed and counted. Duplicated source-bar timestamps raise.
* **Deterministic**: stable sort (ties between equal-timestamp ticks keep input order); the
  output for a permuted bar input is byte-identical (tested via parquet bytes).

## 4. Completeness (A5)

```python
from src.validate.completeness import completeness_report, load_degraded_days
rep = completeness_report(bars, "ES_c0", "2010-06-08", "2025-06-30", "1m", phase="rth",
                          degraded_utc_dates=load_degraded_days("GLBX.MDP3"))
rep.summary(); rep.per_year(); rep.gaps; rep.missing_minutes(); rep.zero_bar_days(explained=False)
```

If `bars` has a `session_phase` column (canonical tables) only rows of the requested phase
count; otherwise each bar's phase is derived with `classify_sessions`.

CLI (reads raw vendor files directly — validation tooling only, never backtests/features):

```
uv run python -m src.validate.completeness --source spx --start 2008-01-02 --end 2025-06-30 [--out DIR]
uv run python -m src.validate.completeness --source es  --start 2010-06-08 --end 2025-06-30 [--phase rth|eth|all] [--out DIR]
```

Classification: holidays, early closes, special sessions, holiday-morning booking and expiry
truncation are removed from the expectation by the session rules and listed under
`explained_days`. A missing bar is `explained:<reason>` if its trade date has a
`vendor_outage` entry in `explained_gaps`, `explained:degraded_source` if its UTC date is in
the vendor's `dataset_condition_2026-11-10.json` non-available list (GLBX.MDP3 for ES,
XCBF.PITCH for VX); everything else is `unexplained`.

Results on the raw files at this commit (r2):

| series | phase | trade days | expected | missing | missing % | unexplained % | zero-bar days (unexplained) |
|---|---|---|---|---|---|---|---|
| SPX 2008-01-02 – 2025-06-30 | rth | 4401 | 1 714 311 | 339 | 0.020 % | 0.020 % | 0 (0) |
| ES.c.0 2010-06-08 – 2025-06-30 | rth | 3797 | 1 448 340 | 2 439 | 0.168 % | 0.034 % | 6 (1: 2014-12-31) |
| ES.c.0 2010-06-08 – 2025-06-30 | eth (info) | 3797 | 3 846 330 | 84 427 | 2.20 % | 2.06 % | 6 (1) |

ES RTH missing = 1 950 (5 vendor-outage days) + 390 (2014-12-31) + 99 scattered minutes
(53 of them the March 2020 circuit-breaker windows).
