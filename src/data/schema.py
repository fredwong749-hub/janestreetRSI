"""Canonical (bitemporal) fact-table schema.

Every canonical table carries the nine contract columns below plus its own value
columns. Time semantics follow SQL:2011 closed-open periods on BOTH axes:

* valid time      : [valid_from, valid_to)        -- when the fact holds in the world
* knowledge time  : [knowledge_from, knowledge_to) -- when the fact was knowable

A row is visible ``as_of(T)`` iff

    knowledge_from <= T < knowledge_to  AND  valid_from <= T < valid_to
    AND event_time <= T                 AND  available_ts <= T

Conventions (see docs/infra/store.md):

* ``event_time``     exchange/vendor timestamp of the fact (bar *open* label for bars,
                     trade date 00:00 UTC for daily records), UTC.
* ``available_ts``   when the fact became observable to a live system: vendor
                     ``ts_recv`` when present (REAL), else event_time + documented
                     per-source delay (ASSUMED). Never earlier than event_time.
* ``knowledge_from`` = available_ts for vendor backfill (Orchestrator decision,
                     option A). A correction appends a new version with
                     ``supersedes_seq`` pointing at the prior row; the prior row's
                     *logical* knowledge_to is then closed at read time (physical
                     files are never rewritten).
* ``valid_from``     = event_time; ``valid_to`` = ``knowledge_to`` = FAR_FUTURE.
* ``source_seq``     stable 0-based row ordinal within the raw source file.

All timestamps are ``timestamp[us, tz=UTC]`` (microsecond precision keeps
FAR_FUTURE and +100y shifts inside the representable range).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pyarrow as pa

TZ = "UTC"
TS = pa.timestamp("us", tz=TZ)
FAR_FUTURE = pd.Timestamp("2200-01-01T00:00:00Z")
#: The judge treats any end timestamp > this as open-ended.
OPEN_ENDED_AFTER = pd.Timestamp("2199-12-31T23:59:59Z")

CONTRACT_FIELDS: tuple[pa.Field, ...] = (
    pa.field("instrument_id", pa.string(), nullable=False),
    pa.field("event_time", TS, nullable=False),
    pa.field("available_ts", TS, nullable=False),
    pa.field("valid_from", TS, nullable=False),
    pa.field("valid_to", TS, nullable=False),
    pa.field("knowledge_from", TS, nullable=False),
    pa.field("knowledge_to", TS, nullable=False),
    pa.field("source", pa.string(), nullable=False),
    pa.field("source_seq", pa.int64(), nullable=False),
)
CONTRACT_COLUMNS: tuple[str, ...] = tuple(f.name for f in CONTRACT_FIELDS)
TIME_COLUMNS: tuple[str, ...] = (
    "event_time", "available_ts", "valid_from", "valid_to", "knowledge_from", "knowledge_to",
)
#: Uniqueness key inside a table (A7).
KEY_COLUMNS: tuple[str, ...] = ("instrument_id", "event_time", "source_seq")
#: Correction pointer: source_seq of the row (same instrument_id + source) this row supersedes.
SUPERSEDES = pa.field("supersedes_seq", pa.int64(), nullable=True)


@dataclass(frozen=True)
class TableSpec:
    name: str
    value_fields: tuple[pa.Field, ...]
    description: str

    @property
    def schema(self) -> pa.Schema:
        return pa.schema([*CONTRACT_FIELDS, *self.value_fields, SUPERSEDES])

    @property
    def value_columns(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.value_fields)

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(self.schema.names)


def _f(name: str, typ: pa.DataType) -> pa.Field:
    return pa.field(name, typ, nullable=True)


#: FRBSF FOMC-sheet numeric series (columns D..W of the workbook, lower-cased; 'SP500 emini' -> sp500_emini).
MPS_SERIES: tuple[str, ...] = (
    "ff1", "ff2", "ed1", "ed2", "ed3", "ed4", "sp500", "sp500_emini", "tnote02", "tnote05", "tnote10", "tbond",
    "mps", "mps_orth", "nfp_surp", "nfp_12m", "sp500_3m", "slope_3m", "bcom_3m", "tr_skew",
)

_TFF_GROUPS = ("dealer", "asset_mgr", "lev_money", "other_rept")
_TFF_POS = [f"{g}_positions_{s}_all" for g in _TFF_GROUPS for s in ("long", "short", "spread")]
_TFF_CHG = [f"change_in_{g}_{s}_all" for g in _TFF_GROUPS for s in ("long", "short", "spread")]
_TFF_PCT = [f"pct_of_oi_{g}_{s}_all" for g in _TFF_GROUPS for s in ("long", "short", "spread")]
_TFF_TRD = [f"traders_{g}_{s}_all" for g in _TFF_GROUPS for s in ("long", "short", "spread")]
#: The 87 CFTC TFF futures-only report columns, in file order, with their canonical arrow type.
#: Positions and open interest are contract counts (int64); changes and trader counts can be missing ('.')
#: and are nullable int64; percentages and concentration ratios are float64; codes are strings.
TFF_COLUMNS: tuple[tuple[str, pa.DataType], ...] = (
    ("market_and_exchange_names", pa.string()),
    ("as_of_date_in_form_yymmdd", pa.string()),
    ("report_date", pa.timestamp("us", tz="UTC")),
    ("cftc_contract_market_code", pa.string()),
    ("cftc_market_code", pa.string()),
    ("cftc_region_code", pa.string()),
    ("cftc_commodity_code", pa.string()),
    ("open_interest_all", pa.int64()),
    *[(c, pa.int64()) for c in _TFF_POS],
    ("tot_rept_positions_long_all", pa.int64()), ("tot_rept_positions_short_all", pa.int64()),
    ("nonrept_positions_long_all", pa.int64()), ("nonrept_positions_short_all", pa.int64()),
    ("change_in_open_interest_all", pa.int64()),
    *[(c, pa.int64()) for c in _TFF_CHG],
    ("change_in_tot_rept_long_all", pa.int64()), ("change_in_tot_rept_short_all", pa.int64()),
    ("change_in_nonrept_long_all", pa.int64()), ("change_in_nonrept_short_all", pa.int64()),
    ("pct_of_open_interest_all", pa.float64()),
    *[(c, pa.float64()) for c in _TFF_PCT],
    ("pct_of_oi_tot_rept_long_all", pa.float64()), ("pct_of_oi_tot_rept_short_all", pa.float64()),
    ("pct_of_oi_nonrept_long_all", pa.float64()), ("pct_of_oi_nonrept_short_all", pa.float64()),
    ("traders_tot_all", pa.int64()),
    *[(c, pa.int64()) for c in _TFF_TRD],
    ("traders_tot_rept_long_all", pa.int64()), ("traders_tot_rept_short_all", pa.int64()),
    ("conc_gross_le_4_tdr_long_all", pa.float64()), ("conc_gross_le_4_tdr_short_all", pa.float64()),
    ("conc_gross_le_8_tdr_long_all", pa.float64()), ("conc_gross_le_8_tdr_short_all", pa.float64()),
    ("conc_net_le_4_tdr_long_all", pa.float64()), ("conc_net_le_4_tdr_short_all", pa.float64()),
    ("conc_net_le_8_tdr_long_all", pa.float64()), ("conc_net_le_8_tdr_short_all", pa.float64()),
    ("contract_units", pa.string()),
    ("cftc_contract_market_code_quotes", pa.string()),
    ("cftc_market_code_quotes", pa.string()),
    ("cftc_commodity_code_quotes", pa.string()),
    ("cftc_subgroup_code", pa.string()),
    ("futonly_or_combined", pa.string()),
)
assert len(TFF_COLUMNS) == 87, len(TFF_COLUMNS)


#: quote columns of the OPRA cbbo tables (options_quotes_1m / options_quotes_marks)
QUOTE_FIELDS: tuple[pa.Field, ...] = (
    _f("bid", pa.float64()), _f("ask", pa.float64()), _f("bid_size", pa.int32()), _f("ask_size", pa.int32()),
    _f("last_price", pa.float64()), _f("last_size", pa.int32()),
)
#: option columns shared by options_daily and the quote tables (shared contract)
OPTION_FIELDS: tuple[pa.Field, ...] = (
    _f("option_root", pa.string()), _f("expiry_date", pa.date32()), _f("cp_flag", pa.string()),
    _f("strike", pa.float64()), _f("days_to_expiry", pa.int32()),
)


TABLES: dict[str, TableSpec] = {
    t.name: t
    for t in (
        TableSpec(
            "bars_1m",
            (
                _f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()),
                _f("close", pa.float64()), _f("volume", pa.int64()), _f("contract_id", pa.int64()),
                _f("session_phase", pa.string()),
            ),
            "1-minute OHLCV bars; event_time = bar open (label) time. SPX index (no volume), ES.c.0 "
            "(calendar-rolled continuous) and the dated ES contracts ES.F.<expiry> (outrights only; "
            "contract_id = vendor instrument_id). session_phase = sessions.classify_session at event_time; "
            "only 'rth' (and, for ES, 'eth') bars are tradable inputs - 'post_close'/'pre_open' vendor prints "
            "are never signals.",
        ),
        TableSpec(
            "secondary_bars",
            (
                _f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()),
                _f("close", pa.float64()), _f("volume", pa.int64()), _f("contract_id", pa.int64()),
                _f("session_phase", pa.string()),
            ),
            "Second-source 1-minute bars used ONLY for dual-source reconciliation (A10): HuggingFace ES "
            "continuous, instrument_id 'ES.c.0@hf'. Not a strategy input; never merged with bars_1m.",
        ),
        TableSpec(
            "index_daily",
            (_f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()), _f("close", pa.float64()),
             _f("event", pa.string()), _f("session_phase", pa.string())),
            "Daily index OHLC (VIX, the Cboe index histories incl. the INFRA-A-000016 volatility indices VXN, RVX, VXD, "
            "VXTLT, OVX, GVZ, VXEEM, VXEFA, VXEWZ, VXFXI, VXSLV, VXHYG, VXAPL, VXAZN, VXGOG, VXIBM, VXGS and the option "
            "strategy benchmarks PUT, BXM, WPUT, BXMW, CNDR, CLL) and daily index settlement values; event_time = trade "
            "date 00:00 UTC. Close-only series are stored as flat rows (open = high = low = close). SPX.SET = the Cboe "
            "SPX special opening quotation settlement value (AM, third Friday or the preceding business day), one row "
            "per expiration date with the label in `event` (SPX_SET_MONTHLY / SPX_SET_QUARTERLY; the quarterly rows are "
            "the ES final settlement prices); `event` is null for every other instrument.",
        ),
        TableSpec(
            "futures_daily",
            (
                _f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()),
                _f("close", pa.float64()), _f("settle", pa.float64()), _f("volume", pa.int64()),
                _f("open_interest", pa.int64()), _f("efp", pa.int64()), _f("contract_id", pa.int64()),
                _f("session_phase", pa.string()),
            ),
            "Daily futures records: Cboe per-contract VX (VX.F.<expiry>) and Databento VX.c.0-7 "
            "continuous; event_time = trade date 00:00 UTC. Vendor 0 = 'no value' -> null for prices. "
            "Dated ES contracts ES.F.<expiry> (Databento ES.FUT ohlcv-1d): UTC-calendar-day bars, "
            "event_time = UTC midnight of that day; settle/open_interest/efp null (not in the schema).",
        ),
        TableSpec(
            "futures_stats",
            (
                _f("stat_type", pa.int32()), _f("price", pa.float64()), _f("quantity", pa.int64()),
                _f("vendor_sequence", pa.int64()), _f("stat_flags", pa.int32()), _f("contract_id", pa.int64()),
            ),
            "Databento VX statistics (long form, one row per vendor stat message); "
            "available_ts = ts_recv (REAL).",
        ),
        TableSpec(
            "macro_events",
            (
                _f("event", pa.string()), _f("event_ts", TS), _f("time_known", pa.bool_()),
                _f("scheduled", pa.bool_()), _f("reference_period", pa.string()), _f("time_et", pa.string()),
                _f("source_url", pa.string()),
            ),
            "Macro release calendar (FOMC decision / CPI / NFP), one instrument per event type "
            "(MACRO.FOMC, MACRO.CPI, MACRO.NFP). The fact is 'a release is scheduled at event_ts' "
            "(release timestamp, UTC; date 00:00 America/New_York with time_known=false when the source "
            "gives no time). Scheduled rows: event_time = available_ts = ASSUMED schedule publication = release date "
            "minus 60 calendar days 00:00 UTC, so the row is visible well before the release; unscheduled rows: "
            "event_time = event_ts, no lead. Dates only: no outcomes. INFRA-A-000016 adds the ALFRED release calendars "
            "(source alfred.release_dates, from 2008): MACRO.GDP, MACRO.PCE, MACRO.PPI, MACRO.RETAIL, MACRO.INDPRO, "
            "MACRO.JOLTS, MACRO.CLAIMS, MACRO.UMICH, MACRO.HOUSING, MACRO.M3, all scheduled with the same 60-day lead; "
            "ALFRED gives dates only, so time_known=false while event_ts / time_et carry the family's standard release "
            "time (ASSUMED: 08:30, 09:15 INDPRO, 10:00 JOLTS / UMICH / M3 full report) and reference_period is null.",
        ),
        TableSpec(
            "macro_surprises",
            (
                _f("announcement_time_et", pa.string()), _f("unscheduled", pa.bool_()),
                *[_f(c, pa.float64()) for c in MPS_SERIES],
                _f("highlighted", pa.bool_()), _f("vintage", pa.string()),
                _f("calendar_event_ts", TS), _f("calendar_scheduled", pa.bool_()),
            ),
            "Bauer-Swanson high-frequency monetary policy surprises per FOMC announcement (FRBSF). "
            "Instrument MPS.FOMC = the 'FOMC (update 2023)' sheet (vintage 2024-10-11); MPS.FOMC@original = the "
            "'FOMC (original)' sheet (second source, 1988-2019). event_time = the announcement instant "
            "(date + time, America/New_York). available_ts (ASSUMED) = max(announcement day 15:00 America/New_York, "
            "announcement + 30 min): the surprise is a function of public futures prices in the 30-minute window "
            "around the announcement, so a live system could compute it then, although the FRBSF file itself was "
            "published later (vintage column). NA -> null. calendar_event_ts/calendar_scheduled = the macro_events "
            "MACRO.FOMC row on the same New-York date (null when the calendar, which starts 2008, has no row).",
        ),
        TableSpec(
            "positioning_weekly",
            (
                *[_f(c, t) for c, t in TFF_COLUMNS],
                _f("source_file", pa.string()),
            ),
            "CFTC Traders in Financial Futures (TFF), futures only, one row per weekly report: CFTC.ES (13874A "
            "E-mini S&P 500), CFTC.ES_CONS (13874+ S&P 500 consolidated), CFTC.VX (1170E1 VIX futures). All 87 "
            "report columns, typed; names are the CFTC header names lower-cased. event_time = the report's as-of "
            "date (Tuesday, 00:00 UTC); available_ts (ASSUMED) = the public release: the Friday of the as-of week "
            "15:30 America/New_York, or the next business day after a US federal holiday in (as-of date, Friday], plus "
            "conservative embargo windows for the 2013 and 2018-19 government shutdowns (ingest.cftc_release_ts).",
        ),
        TableSpec(
            "options_daily",
            (
                _f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()),
                _f("close", pa.float64()), _f("volume", pa.int64()),
                _f("option_root", pa.string()), _f("expiry_date", pa.date32()), _f("cp_flag", pa.string()),
                _f("strike", pa.float64()), _f("days_to_expiry", pa.int32()),
            ),
            "Daily OHLCV per listed SPX index option contract (Databento OPRA.PILLAR ohlcv-1d, SPX.OPT parent), one "
            "row per (contract, UTC date with a trade). instrument_id = SPXO.<root>.<YYYY-MM-DD expiry>.<C|P>.<strike "
            "as shortest decimal>, e.g. SPXO.SPXW.2025-06-20.P.5900; option_root SPX (AM-settled at SPX.SET) or SPXW "
            "(PM-settled at the SPX close); strike in index points; days_to_expiry = calendar days from the row's UTC "
            "date to expiry_date. event_time = UTC date 00:00; available_ts (ASSUMED) = next UTC day 00:00 + 1 s "
            "(86,401 s, the ES.F daily convention): a daily option bar is never usable on its own day. Partitioned by "
            "series (root + expiry month), not by instrument: <table>/series=<root>.<YYYY-MM>/year=<YYYY>/.",
        ),
        TableSpec(
            "options_quotes_1m",
            (
                *QUOTE_FIELDS,
                *OPTION_FIELDS,
            ),
            "Consolidated NBBO of each listed SPX index option sampled once per minute (Databento OPRA.PILLAR cbbo-1m, "
            "SPX.OPT parent, root SPX), purchased for the 132 SPX monthly cycle days only (each SET expiration date "
            "2020-01-17 .. 2025-06-20 and the next trading day; every other date is ABSENT, not empty: see the manifest "
            "reader block days_purchased). One row per (contract, sample minute 09:31 .. 16:15 America/New_York). "
            "instrument_id and the five option columns as options_daily (days_to_expiry from the row's New York trade "
            "date). bid/ask in index points (bid 0 with ask > 0 = no bid, kept), sizes in contracts, last_price null "
            "until the first trade of the day. event_time = the sample minute (vendor ts_recv); available_ts (ASSUMED) "
            "= event_time + 1 s. No mid/spread stored. Partitioned per contract: <table>/instrument=<id>/year=<YYYY>/.",
        ),
        TableSpec(
            "options_quotes_marks",
            (
                *QUOTE_FIELDS,
                *OPTION_FIELDS,
                _f("sample", pa.string()),
            ),
            "The engine's quote table: the options_quotes_1m rows of the 09:31 ET sample (sample = 'open') and of the "
            "16:15 ET sample (sample = 'close') of every (contract, purchased day); a contract lacking one of the two "
            "samples that day has only the present one. Same columns, event_time and available_ts (+1 s, ASSUMED) and "
            "source_seq (raw row ordinal) as the options_quotes_1m row it copies. Series-partitioned like "
            "options_daily: <table>/series=<root>.<YYYY-MM>/year=<YYYY>/.",
        ),
        TableSpec(
            "options_eod",
            (
                _f("bid", pa.float64()), _f("bid_size", pa.int32()), _f("ask", pa.float64()), _f("ask_size", pa.int32()),
                _f("volume", pa.int64()), _f("open_interest", pa.int64()),
                _f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()), _f("close", pa.float64()),
                _f("trade_vwap", pa.float64()), _f("transactions", pa.int64()), _f("multileg_volume", pa.int64()),
                _f("active_minutes", pa.int32()), _f("last_trade_date", pa.date32()),
                _f("underlying_close", pa.float64()), _f("settlement_time", pa.string()),
                _f("iv_bid", pa.float64()), _f("iv_ask", pa.float64()), _f("iv", pa.float64()), _f("iv_flag", pa.int32()),
                _f("delta", pa.float64()), _f("gamma", pa.float64()), _f("theta", pa.float64()), _f("vega", pa.float64()),
                _f("rho", pa.float64()),
                *OPTION_FIELDS,
                _f("style", pa.string()),
                _f("root_inferred", pa.bool_()),
            ),
            "End-of-day option chain per listed contract and session. Sources: historicaldata.net free sample 2022-07-01 .. "
            "2022-12-30: roots SPX, SPXW, SPY, TSLA, KO; vendor values unchanged, blank = null, never 0). instrument_id: "
            "SPX-index roots SPXO.<SPX|SPXW>.<YYYY-MM-DD>.<C|P>.<strike> (identical to options_daily), equity/ETF roots "
            "OPT.<root>.<YYYY-MM-DD>.<C|P>.<strike> (prefix OPT., which cannot collide with SPXO.). bid/ask/OHLC/"
            "trade_vwap/underlying_close in index points or $ per share (multiplier not applied), sizes/volume/"
            "open_interest in contracts (open_interest = the vendor's prior-day value), settlement_time AM | PM, iv* "
            "decimal, greeks per the vendor README (theta per year, vega/rho per 1.00), iv_flag 0-7 (vendor section 4), "
            "style A | E. event_time = quote_date 00:00 UTC; available_ts (ASSUMED) = next UTC day 00:00 + 1 s "
            "(86,401 s, the options_daily convention). Series-partitioned: <table>/series=<root>.<YYYY-MM>/year=<YYYY>/. "
            "INFRA-A-000014 adds source optionsdx.options_eod (OptionsDX EOD chains 2010-01 .. 2023-12, SPX product as "
            "SPXO.<SPX|SPXW>..., VIX product as VIXO.<VIX|VIXW>...; vendor 16:00 ET snapshot; the vendor has no root "
            "column, so option_root is inferred from the expiry calendar and root_inferred = true; close = the vendor's "
            "'last' (can be days old) stored as a flat row open = high = low = close; no open_interest). root_inferred "
            "is false on the historicaldata.net rows (root read from the OSI symbol).",
        ),
        TableSpec(
            "rates_daily",
            (_f("rate_pct", pa.float64()), _f("tenor_years", pa.float64()), _f("carried_forward_from", pa.date32()),
             _f("basis", pa.string())),
            "U.S. Treasury daily par yield curve (constant maturity) as used by historicaldata.net for its implied "
            "volatilities (day_by_date/manifest.json 'rates'), one instrument per tenor RATES.USD.<1M|3M|1Y|2Y|5Y|10Y|30Y>; "
            "rate_pct in percent (1.78 = 1.78%), tenor_years 1/12 .. 30; carried_forward_from = the earlier curve date "
            "the vendor used on a bond-market holiday (null otherwise). event_time = the option trade date 00:00 UTC; "
            "available_ts (ASSUMED) = next UTC day 00:00 + 1 s, as options_eod. basis is null on these rows. "
            "INFRA-A-000015 adds the free official sources 2010-01-01 .. 2025-06-30: fred.h15_daily "
            "(RATES.USD.TBILL.<4W|3M|6M|1Y> basis 'discount', RATES.USD.CMT.<1M|3M|6M|1Y|2Y|5Y|10Y|30Y> basis 'cmt', "
            "RATES.USD.<SOFR|EFFR|DFF> basis 'overnight'; available_ts = next federal business day 16:15 "
            "America/New_York), treasury.par_curve (RATES.USD.PAR.<tenor>, basis 'cmt') and treasury.bill_rates "
            "(RATES.USD.BILL.<N>W.<BDR|CE>, basis 'discount' | 'coupon_equivalent'), both available at the date's "
            "18:00 America/New_York (ASSUMED). basis = the yield convention: discount (bank discount), "
            "coupon_equivalent, cmt (bond-equivalent par yield), overnight (money-market rate, act/360 as published); "
            "rate_pct may be negative (>= -1 %).",
        ),
        TableSpec(
            "fundamentals_monthly",
            (
                _f("observation_month", pa.string()),
                _f("price_p", pa.float64()), _f("dividend_d", pa.float64()), _f("earnings_e", pa.float64()),
                _f("cpi", pa.float64()), _f("date_fraction", pa.float64()), _f("long_rate", pa.float64()),
                _f("real_price", pa.float64()), _f("real_dividend", pa.float64()), _f("real_tr_price", pa.float64()),
                _f("real_earnings", pa.float64()), _f("real_tr_scaled_earnings", pa.float64()),
                _f("cape", pa.float64()), _f("tr_cape", pa.float64()), _f("excess_cape_yield", pa.float64()),
                _f("vintage", pa.string()), _f("vintage_date", pa.date32()),
            ),
            "Robert J. Shiller's monthly S&P composite data (ie_data), INFRA-A-000018, one row per (vintage, observation "
            "month) from 2009-01: instrument SHILLER.SP500 = the 2026-10 vintage (shillerdata.com, saved 2026-10-05; "
            "nominal columns only, months <= 2025-06) and SHILLER.SP500@2023-09 = the Yale vintage (saved 2023-09-17, real "
            "and CAPE columns deflated to that vintage's CPI). price_p = monthly mean of daily S&P 500 closes (index "
            "points), dividend_d / earnings_e = 12-month trailing totals at annual rates in index points (interpolated "
            "from quarterly S&P figures; null when the vintage has not filled them yet), cpi = CPI-U, long_rate = GS10 in "
            "percent, real_* / cape / tr_cape / excess_cape_yield (Yale vintage only). event_time = the observation "
            "month's last calendar day 00:00 UTC. available_ts (ASSUMED) = the day after the vintage file's save date "
            "00:00 UTC for EVERY row of that vintage: Shiller revises recent D / E (and the real columns are re-deflated) "
            "at each vintage, so a value is only known as of its vintage; knowledge_from = available_ts. The forward "
            "10-year return columns of the workbook are never stored.",
        ),
        TableSpec(
            "corporate_actions",
            (
                _f("ticker", pa.string()), _f("cusip", pa.string()), _f("action_type", pa.string()),
                _f("ex_date", pa.date32()), _f("record_date", pa.date32()), _f("payable_date", pa.date32()),
                _f("declaration_date", pa.date32()), _f("amount", pa.float64()),
                _f("st_capital_gain", pa.float64()), _f("lt_capital_gain", pa.float64()), _f("frequency", pa.string()),
            ),
            "ETF distributions (INFRA-A-000018: State Street SPDR historical distributions, instrument ETF.SPY, ex-dates "
            "from 2009-01-01), one row per (ticker, ex-date). amount = the cash dividend per share in USD as paid (final, "
            "not an estimate); st_capital_gain / lt_capital_gain per share (null = blank in the source); action_type "
            "'cash_dividend'; declaration_date null (the source has none). event_time = ex-date 00:00 UTC; available_ts "
            "(ASSUMED) = event_time: the distribution is declared a few business days before the ex-date, so it is "
            "public by the ex-date's start; available_ts can never precede event_time in this contract.",
        ),
    )
}

#: Partition layout: <table>/instrument=<instrument_id>/year=<YYYY>/part-<NNNNNN>.parquet
PARTITION_INSTRUMENT = "instrument"
PARTITION_YEAR = "year"
#: Tables partitioned by a *series* key derived from the instrument id instead of one directory per instrument
#: (docs/infra/store.md "options_daily"): <table>/series=<key>/year=<YYYY>/part-<NNNNNN>.parquet, rows inside a
#: file sorted by (event_time, instrument_id, source, source_seq), several instruments per file.
PARTITION_SERIES = "series"
OPTION_PREFIX = "SPXO."


def option_series(instrument_id: str) -> str:
    """``SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>`` -> series key ``<root>.<YYYY-MM>`` (root + expiry month)."""
    parts = instrument_id.split(".")
    if len(parts) < 5 or parts[0] != OPTION_PREFIX[:-1] or len(parts[2]) != 10:
        raise ValueError(f"not an option instrument id: {instrument_id!r}")
    return f"{parts[1]}.{parts[2][:7]}"


#: options_eod (INFRA-A-000013): equity / ETF option roots (SPY, TSLA, KO) use this prefix, never SPXO.
EQUITY_OPTION_PREFIX = "OPT."
#: options_eod (INFRA-A-000014): VIX index options (roots VIX, VIXW) use this prefix, never SPXO. / OPT.
VIX_OPTION_PREFIX = "VIXO."
VIX_OPTION_ROOTS = ("VIX", "VIXW")


def option_eod_series(instrument_id: str) -> str:
    """``SPXO.<root>.<expiry>...``, ``VIXO.<VIX|VIXW>.<expiry>...`` or ``OPT.<root>.<expiry>...`` -> series key
    ``<root>.<YYYY-MM>``. The root sets the prefix (SPX/SPXW -> SPXO, VIX/VIXW -> VIXO, anything else -> OPT), so the
    key stays unique without the prefix."""
    parts = instrument_id.split(".")
    if parts[0] == OPTION_PREFIX[:-1]:
        return option_series(instrument_id)
    if len(parts) >= 5 and parts[0] == VIX_OPTION_PREFIX[:-1] and len(parts[2]) == 10 and parts[1] in VIX_OPTION_ROOTS:
        return f"{parts[1]}.{parts[2][:7]}"
    if (len(parts) < 5 or parts[0] != EQUITY_OPTION_PREFIX[:-1] or len(parts[2]) != 10
            or parts[1] in ("SPX", "SPXW", *VIX_OPTION_ROOTS)):
        raise ValueError(f"not an options_eod instrument id: {instrument_id!r}")
    return f"{parts[1]}.{parts[2][:7]}"


#: table -> instrument id -> series partition key (tables absent here use instrument=<id>)
SERIES_PARTITIONED = {"options_daily": option_series, "options_quotes_marks": option_series,
                      "options_eod": option_eod_series}


def partition_key(table: str, instrument_id: str) -> tuple[str, str]:
    """(partition column, value) of the directory holding ``instrument_id``'s rows in ``table``."""
    fn = SERIES_PARTITIONED.get(table)
    return (PARTITION_SERIES, fn(instrument_id)) if fn else (PARTITION_INSTRUMENT, instrument_id)


def empty_table(table: str) -> pa.Table:
    return TABLES[table].schema.empty_table()


def conform(df: pd.DataFrame, table: str) -> pa.Table:
    """Cast a DataFrame to the canonical arrow schema of ``table`` (column order fixed,
    no pandas metadata so parquet bytes are deterministic)."""
    spec = TABLES[table]
    missing = [c for c in CONTRACT_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{table}: missing contract columns {missing}")
    extra = [c for c in df.columns if c not in spec.columns]
    if extra:
        raise ValueError(f"{table}: unknown columns {extra}")
    arrays = []
    for field in spec.schema:
        if field.name in df.columns:
            col = df[field.name]
            if pa.types.is_timestamp(field.type):
                col = pd.to_datetime(col)
                if getattr(col.dt, "tz", None) is None:
                    raise ValueError(f"{table}.{field.name}: timestamps must be tz-aware UTC")
                col = col.dt.tz_convert("UTC").astype("datetime64[us, UTC]")
            arr = pa.array(col, type=field.type, from_pandas=True)
        else:
            arr = pa.nulls(len(df), type=field.type)
        if not field.nullable and arr.null_count:
            raise ValueError(f"{table}.{field.name}: nulls not allowed")
        arrays.append(arr)
    return pa.Table.from_arrays(arrays, schema=spec.schema)
