# INGEST-PLAN: free sources staged by DATA-SCOUT-001 (2026-11-15)

**Proposal only. This task changed no ETL code and wrote nothing under `data/canonical`.** Every source below sits
read-only (0444) under `~/quant/data/raw/<source>/` with `PROVENANCE.md`, `SHA256SUMS` and `CUTOFF_ENTRY.json`. The
entries are merged into the root `CUTOFF.json` / `SHA256SUMS`. Full catalogue: `~/quant/data/raw/DATA-CATALOG.md`.

**Cutoff handling (read this first).** The brief said to keep raw files whole and let the ETL enforce the cutoff.
`DATA.md` says the player raw set is truncated, and so does every earlier source (e.g. `cboe_indices/` holds byte-identical
public cuts). CLAUDE.md iron rule 5 also keeps post-2025-06-30 numbers out of the player world. So this task staged
**public cuts**:
- FRED: cut server-side with `coed=2025-06-30`, so the file is exactly as downloaded.
- Cboe CSVs: byte-identical prefix up to 2025-06-30.
- Treasury: the 2025 files drop their post-cutoff lines; every other line is byte-identical.
- xls / xlsx / ALFRED txt: derived CSVs holding only pre-cutoff rows. The originals carry post-cutoff values and metadata.

`CUTOFF_ENTRY.json` records `sha256_full` of each as-downloaded file and counts the dropped rows. The post-cutoff
originals were **not** kept anywhere player-visible. A judge-side lockbox copy needs a re-fetch by the judge (same
commands, in each PROVENANCE.md). The ingest must still apply the cutoff rule (`event_time` ≤ 2025-06-30 23:59:59 UTC)
as defence in depth.

## Source → table map

| # | raw dir | source id (proposed) | target table | instruments | value columns | PIT rule (A13) | expected rows (public cut) |
|---|---|---|---|---|---|---|---|
| 1 | `fred/` (15 CSVs) | `fred.h15_daily` | `rates_daily` (existing; new source) | `RATES.USD.TBILL.<4W\|3M\|6M\|1Y>` (DTB*, discount basis), `RATES.USD.CMT.<1M\|3M\|6M\|1Y\|2Y\|5Y\|10Y\|30Y>` (DGS*, constant-maturity / par-yield basis), `RATES.USD.SOFR`, `RATES.USD.EFFR`, `RATES.USD.DFF` | `rate_pct`, `tenor_years`, `basis` (new nullable string: `discount` / `cmt` / `overnight`), `carried_forward_from` (null) | ASSUMED. H.15 / Treasury rates for day D publish around 15:30-18:00 ET on D. SOFR and EFFR publish at about 08:00 ET on D+1 for date D. Proposed: CMT/T-bill `available_ts` = D 18:00 America/New_York; SOFR/EFFR/DFF = D+1 09:00 America/New_York. Conservative alternative, identical to the existing `rates_daily` rule: 86,401 s | 2010-01-04..2025-06-30: 3,875 per CMT / T-bill series (12 series), EFFR 3,892, DFF 5,660 (calendar days), SOFR 1,809 (from 2018-04-03). Full history is larger (see catalogue). Store from 1990, or all history: ~150 k rows |
| 2 | `treasury/` (par curve 1990-2025, bill rates 2002-2025) | `treasury.par_curve`, `treasury.bill_rates` | `rates_daily` | par curve: `RATES.USD.PAR.<1M\|2M\|3M\|4M\|6M\|1Y\|2Y\|3Y\|5Y\|7Y\|10Y\|20Y\|30Y>` (1.5M from 2025-02); bills: `RATES.USD.BILL.<tenor>.<BDR\|CE>` (bank discount / coupon equivalent) | as #1 | ASSUMED: D 18:00 America/New_York (Treasury posts the par curve after 15:30 ET; Treasury says it is "normally" by 18:00) | par curve: 8,880 dates × 10-14 tenors ≈ 105 k rows; bills: 5,878 dates × 8-12 columns ≈ 55 k |
| 3 | `shiller/` | `shiller.ie_data` (two vintages) | **new** `fundamentals_monthly` | `SHILLER.SP500` (vintage 2026-10, nominal) and `SHILLER.SP500@2023-09` (Yale vintage) | `price_p`, `dividend_d` (12-month trailing, annual rate), `earnings_e`, `cpi`, `gs10_pct`, `vintage` | ASSUMED. Month-m averages are known after month end; D/E come from quarterly S&P reports with a ~3-6 month lag and are interpolated by Shiller. Proposed: `available_ts` = end of month m + **6 months** (D, E), end of month m + 20 days (P, CPI, GS10). Keep both vintages: the 2023-09 vintage shows how far revisions move recent D/E | 1,854 (vintage 2026-10, 1871-01..2025-06) + 1,833 (vintage 2023-09) |
| 4 | `ssga/` | `ssga.spdr_distributions` | **new** `corporate_actions` | `ETF.SPY` (plus any other ticker on request; the file has 181 SPDR tickers) | `ex_date`, `record_date`, `payable_date`, `dividend`, `stcg`, `ltcg`, `frequency` | ASSUMED: declaration precedes ex-date by about 2-4 business days for SPY. The file has no declaration date. Proposed `available_ts` = ex-date − 1 business day 00:00 America/New_York (the dividend is public before the ex-date). Realised-dividend use only: this is **not** an expected-dividend forecast | SPY: 131 rows 1993-03-19..2025-06-20; all 152 tickers: 11,778 rows |
| 5 | `alfred/` | `alfred.release_dates` | `macro_events` (existing; new event types) | `MACRO.GDP`, `MACRO.PCE` (Personal Income and Outlays), `MACRO.PPI`, `MACRO.RETAIL`, `MACRO.INDPRO`, `MACRO.JOLTS`, `MACRO.CLAIMS`, `MACRO.UMICH`, `MACRO.HOUSING`, `MACRO.DURABLES` (M3); CPI / NFP / FOMC-press / H.15 rows only reconcile the existing calendar (A10) | `event`, `event_ts` (date + standard release time: 08:30 ET for BEA/BLS/Census/claims, 10:00 for UMich/JOLTS/M3 full report, 09:15 for G.17), `time_known` = false (ALFRED gives dates only), `scheduled` = true | ASSUMED, same as `macro.release_calendar`: `event_time = available_ts` = release date − 60 days 00:00 UTC. Exception: the weekly claims release (rid 180) is fixed every Thursday; the same 60-day lead is fine | 2010-01..2025-06: GDP 212, PCE 187, PPI 198, retail 197, INDPRO 199, JOLTS 180, UMich 186, housing 366, M3 385, claims 814 (CPI 199 / NFP 191 for A10). rid 101 (3,345) and rid 18 (3,028) are near-daily press-release lists, not usable as event calendars |
| 6 | `fed_fomc/` | `fed.fomc_documents` | **new** `text_documents` (or keep raw-only until an NLP card exists) | `FOMC.STATEMENT`, `FOMC.MINUTES` | `doc_date`, `release_ts`, `title`, `text` (HTML stripped by a pure function), `source_url`, `sha256` | REAL-ish: statement `release_ts` = the macro calendar `event_ts` of the same date (14:00 / 14:15 ET); minutes `release_ts` = release date parsed from the calendar page at 14:00 ET (the Fed's standard minutes time). Minutes of the 2025-06-18 meeting (released 2025-07-09) are excluded from the raw set | 121 statements (2010-01-27..2025-06-18) + 123 minutes (released ≤ 2025-05-28) |
| 7 | `cboe_indices_ext/` | `cboe.index_history` (existing source, more files) | `index_daily` (existing) | `VXN`, `RVX`, `VXD`, `VXTLT`, `OVX`, `GVZ`, `VXEEM`, `VXEFA`, `VXEWZ`, `VXFXI`, `VXSLV`, `VXHYG`, `VXAPL`, `VXAZN`, `VXGOG`, `VXIBM`, `VXGS`; strategy benchmarks `PUT`, `BXM`, `WPUT`, `BXMW`, `CNDR`, `CLL` | open/high/low/close (close-only files → flat OHLC, as VVIX/SKEW) | ASSUMED, same as `cboe.index_history`: trade date 16:30 America/New_York. The benchmark indices settle at the close too | 94,808 rows |
| 8 | `cboe_putcall/` | `cboe.putcall_daily` | **new** `volume_daily` (or `index_daily` with a `metric` column) | `PC.TOTAL`, `PC.INDEX`, `PC.EQUITY`, `PC.ETP`, `PC.VIX`, `PC.SPX` | `call_volume`, `put_volume`, `total_volume`, `pc_ratio` | ASSUMED: next business day 08:00 America/New_York (Cboe publishes the day's totals after the close; the archives are frozen in 2019) | 23,119 rows 2003-10..2019-10 |

## Quarantine rules (A6)

- **rates**: blank / `.` value → no row; the count goes in the manifest (FRED marks holidays with blanks). Quarantine
  rate < −1 % or > 25 %, and a day-on-day change > 150 bp on CMT tenors ≥ 1Y (none expected outside 1980s data).
  Mixed column sets across Treasury years are expected (2 Mo from 2018-10-16, 4 Mo from 2022-10-19, 1.5 Mo from
  2025-02-18; 30 Yr absent 2002-02-19..2006-02-08). Absent columns mean "no series", not null rows.
- **Shiller**: rows with blank D/E (the last 3-4 months of a vintage) are stored with null D/E, not quarantined.
  P ≤ 0 or CPI ≤ 0 goes to quarantine.
- **SSGA**: unparseable dates, ex-date > payable date, negative dividend → quarantine. A duplicate (ticker, ex-date) is
  a correction row only if the amounts differ.
- **ALFRED dates**: duplicate (release, date) → dedupe silently (ALFRED lists one row per date). A date on a
  weekend → quarantine.
- **Cboe indices**: the existing `cboe.index_history` rules (OHLC invariants; flat back-history kept and counted).
- **put/call**: total ≠ calls + puts by more than 1 contract, or ratio ≠ puts / calls to 2 dp → quarantine.
  `vixpc.csv` / `spxpc.csv` have a different column order (`date, ratio, puts, calls, total`). Read them by header,
  not by position.

## A10 pairings (second sources)

| pair | overlap | expected agreement |
|---|---|---|
| FRED DGS1MO/3MO/1/2/5/10/30 vs Treasury par curve, same tenor | 1990-2025 | identical to the 2 dp printed (FRED republishes Treasury's par curve as H.15 CMT); any diff = vintage revision → report |
| Treasury par curve vs historicaldata.net `rates_daily` (`RATES.USD.*`, 2022-H2) | 127 days × 7 tenors | identical (the vendor's curve is Treasury's) |
| FRED DTB3 / DTB4WK vs Treasury bill-rate file (bank discount column) | 2002-2025 | identical |
| FRED EFFR vs DFF | 2000-07..2025 | identical on business days (DFF carries weekends forward) |
| ALFRED CPI / Employment Situation dates vs `macro_events` MACRO.CPI / MACRO.NFP | 2008-2025-06 | 100 % (the macro calendar was already cross-checked against ALFRED) |
| ALFRED rid 101 (FOMC press release dates) and `fed_fomc` statement dates vs MACRO.FOMC | 2010-2025-06 | every scheduled decision present; extra ALFRED rows = minutes / other press releases |
| Shiller monthly P vs mean of `bars_1m` SPX daily closes per month | 2008-2025-06 | within 0.1 % (Shiller P = monthly mean of daily closes) |
| Shiller GS10 vs FRED DGS10 monthly mean | 1962-2025 | within 1 bp |
| SSGA SPY dividends × 4 / SPY price vs Shiller D / P | 1993-2025 | same order (SPY ~10 bp lower: expense ratio) |
| Cboe VXN/RVX/VXD | — | no second source free (Stooq is robots-disallowed); single-source, flagged |

Not possible: Stooq daily ^SPX / ^VIX / SPY. `stooq.com/robots.txt` disallows every non-search-engine user agent
(`User-agent: * / Disallow: /`), so it was not fetched (see the catalogue gap list).

## Ordered INFRA-A tasks (one source family each, for the coordinator to dispatch)

1. **INFRA-A-rates-fred-treasury**: ingest `fred/` + `treasury/` into `rates_daily` (new `basis` column, nullable),
   instruments as above, with the A10 pairs FRED↔Treasury↔hdn. Unblocks the F2-000010 clause (ii) daily
   risk-free series 2010-2025 and any carry / parity-forward work. Small (≈ 300 k rows).
2. **INFRA-A-cboe-indices-ext**: add the 23 `cboe_indices_ext/` files to `cboe.index_history` (reader already
   exists; extra_files list + counts). Small.
3. **INFRA-A-macro-alfred**: add the ALFRED release families to `macro_events` (GDP, PCE, PPI, retail, INDPRO, JOLTS,
   claims, UMich, housing, M3) + the A10 check of CPI/NFP/FOMC dates. Feeds F2-000003 (b) "dilute the book".
   ISM PMI is NOT covered (see the gap list); a rule-based ISM calendar (first business day 10:00 ET) would have to be
   ASSUMED and labelled as such. That is a coordinator decision, not proposed here.
4. **INFRA-A-dividends**: `fundamentals_monthly` (Shiller, both vintages) + `corporate_actions` (SPY realised
   dividends). Gives realised trailing yield and the SPY ex-dividend calendar, **not** expected dividends. The
   F2-000009 "expected dividends" clause stays open for the full basis. The option-implied r − q from the owned
   chains (F2-000010 helper) plus these realised dividends is the best free proxy.
5. **INFRA-A-putcall**: `cboe_putcall/` → `volume_daily`. Optional, 2003-2019 only.
6. **INFRA-A-fomc-text**: only when an NLP card exists; until then the raw HTML stays staged-not-ingested.
