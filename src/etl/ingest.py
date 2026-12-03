"""Raw -> canonical ETL (the only write path that creates a canonical layer).

Usage::

    uv run python -m src.etl.ingest                      # raw=~/quant/data/raw, out=data/canonical
    uv run python -m src.etl.ingest --rebuild            # rebuild an existing canonical layer from raw
    uv run python -m src.etl.ingest --out /tmp/x/canonical --snapshots /tmp/x/snapshots   # scratch rebuild
    HARNESS_LOCKBOX_BUILD=1 uv run python -m src.etl.ingest --raw <lockbox>/raw_full --out <judge>/lockbox/canonical \
        --lockbox-cutoff 2026-10-31                       # judge only (docs/infra/store.md "Lockbox build")

The build is deterministic: same raw bytes + same code (incl. uv.lock) -> byte-identical
parquet files -> identical snapshot id (A11). No wall-clock value enters a canonical file;
the ingest wall-clock is recorded only as ``created_at``/``recorded_at`` in the manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from src.data.schema import (
    CONTRACT_COLUMNS,
    EQUITY_OPTION_PREFIX,
    FAR_FUTURE,
    MPS_SERIES,
    OPTION_PREFIX,
    PARTITION_YEAR,
    SERIES_PARTITIONED,
    TABLES,
    TFF_COLUMNS,
    TS,
    VIX_OPTION_PREFIX,
    VIX_OPTION_ROOTS,
    conform,
    option_series,
    partition_key,
)
from src.etl import sessions

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW = Path.home() / "quant" / "data" / "raw"
DEFAULT_OUT = REPO_ROOT / "data" / "canonical"
CUTOFF = pd.Timestamp("2025-06-30 23:59:59Z")
#: Databento sources: the public set holds ``<name>.parquet`` (decoded by the judge's lockbox_split); the lockbox
#: raw store holds the vendor original ``<name>.dbn.zst``, decoded here with the optional ``databento`` package
#: (pyproject extra ``lockbox``). Both give the same arrow table (tests/test_lockbox_mode.py).
DBN_SUFFIX = ".dbn.zst"
#: Build state set by ``ingest()`` (docs/infra/store.md "Lockbox build (judge only)"). Public build: every row
#: after CUTOFF is refused (the public raw set must not hold one). Lockbox build (``--lockbox-cutoff``): rows after
#: the chosen cutoff are dropped by the row's own date, the rule lockbox_split used to derive the public set, and
#: counted per reader in manifest.rows_dropped_after_cutoff. A cutoff after CUTOFF needs HARNESS_LOCKBOX_BUILD=1
#: and a process uid other than the repo owner's (``lockbox_guard``).
_ACTIVE_CUTOFF: pd.Timestamp = CUTOFF
_LOCKBOX_MODE: bool = False
ROWS_DROPPED_AFTER_CUTOFF: dict[str, int] = {}

PARQUET_KW = dict(compression="zstd", compression_level=3, row_group_size=1 << 20, write_statistics=True)

# --------------------------------------------------------------------------------------
# Source registry: name used in the `source` column -> (table, kind, delay rule note)
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceSpec:
    name: str
    table: str
    raw_files: str  # glob relative to raw root
    kind: str  # REAL | ASSUMED
    note: str
    #: further raw files (globs) that document this source and are hashed into manifest.raw_files but
    #: are not read by its reader (workbook originals, provenance notes, yearly archive members)
    extra_files: tuple[str, ...] = ()


SOURCES: dict[str, SourceSpec] = {
    s.name: s
    for s in (
        SourceSpec(
            "hf.thillsss.spx_1m", "bars_1m", "huggingface/thillsss_SPX-MES-VIX-data__SPX_full_1min_CT.txt",
            "ASSUMED",
            "Vendor bar labelled by its open minute in US/Central (no tz, no receive time). "
            "available_ts = event_time + 60s (bar length) + 1s publish lag.",
        ),
        SourceSpec(
            "databento.glbx.es_c0_ohlcv_1m", "bars_1m", "databento/es_c0_ohlcv-1m_2010-2026.parquet",
            "ASSUMED",
            "Databento OHLCV-1m: ts_event = bar open, no ts_recv in file. "
            "available_ts = event_time + 60s (bar length) + 1s publish lag.",
        ),
        SourceSpec(
            "databento.glbx.es_fut_ohlcv_1d", "futures_daily", "databento/es_fut_ohlcv-1d_2010-2025.parquet",
            "ASSUMED",
            "Databento GLBX.MDP3 OHLCV-1d for the ES.FUT parent (every dated outright, instrument ES.F.<expiry>; "
            "calendar spreads excluded). The vendor's daily bar is the UTC calendar day [00:00, 24:00) UTC, NOT the "
            "CME trade date (verified: all 28,158 rows equal the UTC-day aggregate of the 1-minute file). "
            "ts_event = bar open (UTC midnight), no ts_recv. available_ts = event_time + 86,400 s (bar length) + "
            "1 s publish lag. No settlement price in this schema: settle/open_interest/efp are null.",
        ),
        SourceSpec(
            "databento.opra.spx_ohlcv_1d", "options_daily", "databento/opra_spx_ohlcv-1d_2020-2025.parquet",
            "ASSUMED",
            "Databento OPRA.PILLAR OHLCV-1d for the SPX.OPT parent (every listed SPX index option with a trade that "
            "UTC day; Databento license, internal research). One row per (contract, UTC date); the contract is keyed "
            "on the OSI symbol (root padded to 6, YYMMDD, C/P, strike x 1000), never on the vendor instrument_id "
            "(OPRA ids are re-assigned daily); rows without a symbol mapping are dropped and counted. instrument_id = "
            "SPXO.<root>.<expiry>.<C|P>.<strike>. ts_event = UTC midnight, no ts_recv. available_ts = event_time + "
            "86,400 s (the UTC-day bar length) + 1 s publish lag = next UTC day 00:00:01, the ES.F ohlcv-1d "
            "convention (ASSUMED): a daily option bar is never usable on its own day, although the regular session "
            "ends 16:15 ET (20:15 UTC in EDT); the UTC day holds the Cboe trade date (Global Trading Hours start "
            "20:15 ET on the prior day = 00:15 / 01:15 UTC).",
        ),
        SourceSpec(
            "databento.opra.spx_cbbo_1m", "options_quotes_1m", "databento/opra_spx_cbbo-1m_cycledays_2020-2025.parquet",
            "ASSUMED",
            "Databento OPRA.PILLAR cbbo-1m for the SPX.OPT parent (consolidated NBBO of every listed root-SPX index option "
            "sampled once per minute, 09:31 .. 16:15 America/New_York; Databento license, internal research), purchased "
            "for the 132 SPX monthly cycle days only (each SPX.SET expiration date 2020-01-17 .. 2025-06-20 and the next "
            "trading day); every other date is ABSENT from the data, not empty (manifest reader.days_purchased). Keyed on "
            "the OSI symbol like options_daily (vendor instrument_id ignored). event_time = ts_recv = the sample minute "
            "(ts_event is null in the vendor file). available_ts = event_time + 1 s (ASSUMED: the consolidated NBBO is a "
            "real-time feed; 1 s capture/dissemination lag). Rows also feed options_quotes_marks (the 09:31 'open' and "
            "16:15 'close' samples, same source and source_seq). Quarantine: ask <= 0, bid < 0, bid > ask, missing bid/ask; "
            "bid 0 with ask > 0 (no bid) is kept.",
        ),
        SourceSpec(
            "historicaldata.options_eod", "options_eod",
            "historicaldata_net/options_eod_2022H2/day_by_date/*_options.csv",
            "ASSUMED",
            "historicaldata.net free end-of-day option sample 2022-07-01 .. 2022-12-30 (127 final daily files, 34 "
            "columns; roots SPX, SPXW, SPY, TSLA, KO; LICENSE.txt: evaluation and internal research, no redistribution). "
            "Every file is checked against the vendor day_by_date/manifest.json (sha256, bytes, rows, complete set; the "
            "vendor verify.py is NOT executed) and manifest.json itself against SHA256SUMS. One row per (contract, "
            "quote_date); contract = OSI symbol without padding (root = symbol minus its last 15 characters, README N9); "
            "instrument_id SPXO.<SPX|SPXW>.<expiry>.<C|P>.<strike> (identical to options_daily) or OPT.<root>.... for "
            "equity/ETF roots. source_seq = YYYYMMDD * 10^7 + row ordinal in that day's file (unique per source, so a "
            "supersedes_seq correction is unambiguous). quote_time is blank in the whole archive era, so the EOD "
            "snapshot is not timestamped: available_ts = event_time (quote_date 00:00 UTC) + 86,400 s + 1 s = next UTC "
            "day 00:00:01, the options_daily convention (ASSUMED). The vendor README states its final file is published "
            "about 02:00 ET the next morning (provisional ~20:00 ET, without the trade-statistics columns), so this rule "
            "is up to ~7 h earlier than the vendor's own publication; it is irrelevant for anything acting at or after "
            "the next regular open.",
            extra_files=("historicaldata_net/options_eod_2022H2/day_by_date/manifest.json",
                         "historicaldata_net/options_eod_2022H2/README.md",
                         "historicaldata_net/options_eod_2022H2/LICENSE.txt",
                         "historicaldata_net/options_eod_2022H2/PROVENANCE.md"),
        ),
        SourceSpec(
            "optionsdx.options_eod", "options_eod", "optionsdx/*/*_eod_*/*_eod_*.txt",
            "ASSUMED",
            "OptionsDX end-of-day option chains (order #23824, 0 USD, downloaded 2026-11-14; products SPX and VIX, one "
            "text file per month 2010-01 .. 2023-12; optionsdx/PROVENANCE.md: internal research use, no redistribution). "
            "One vendor row per (quote date, expiry, strike) carries the call and the put; each non-empty side becomes "
            "one options_eod row. No root column: the root is inferred from the expiry calendar (SPX product: SPX on the "
            "AM monthly expiration, else SPXW; VIX product: VIX on the VX final settlement Wednesday, else VIXW; vendor "
            "last-trading-day labels normalised to the expiration; root_inferred = true). instrument_id "
            "SPXO.<SPX|SPXW>.<expiry>.<C|P>.<strike> (the options_daily scheme) and VIXO.<VIX|VIXW>.... Snapshot: "
            "QUOTE_READTIME <date> 16:00 ET (not the 16:15 option close). event_time = quote date 00:00 UTC; "
            "available_ts = event_time + 86,400 s + 1 s (ASSUMED, the options_eod / options_daily convention): the vendor "
            "bundle was compiled long after every quote date, so its real availability says nothing about a live "
            "16:00 ET snapshot; the rule keeps the source comparable with the other EOD sources. (root, session) pairs "
            "held by historicaldata.options_eod are not written (overlap rule) and are reconciled instead.",
            extra_files=("optionsdx/*/archives/*.7z",),
        ),
        SourceSpec(
            "historicaldata.rates", "rates_daily", "historicaldata_net/options_eod_2022H2/day_by_date/manifest.json",
            "ASSUMED",
            "The Treasury par yield curve the vendor used per trade date (manifest.json 'rates': 1M, 3M, 1Y, 2Y, 5Y, 10Y, "
            "30Y in percent; 'rates_carried_forward' for bond-market holidays), instrument RATES.USD.<tenor>; a null "
            "tenor is skipped and counted. event_time = trade date 00:00 UTC; available_ts = next UTC day 00:00:01 "
            "(86,401 s, as historicaldata.options_eod; Treasury publishes the curve the same afternoon).",
        ),
        SourceSpec(
            "fred.h15_daily", "rates_daily", "fred/*.csv",
            "ASSUMED",
            "FRED daily interest rates (raw/fred/PROVENANCE.md; Board of Governors H.15 / U.S. Treasury / FRBNY via FRED, "
            "public cut coed=2025-06-30), 15 series -> RATES.USD.TBILL.<4W|3M|6M|1Y> (DTB*, bank-discount basis), "
            "RATES.USD.CMT.<1M|3M|6M|1Y|2Y|5Y|10Y|30Y> (DGS*, constant-maturity par yield), RATES.USD.SOFR, "
            "RATES.USD.EFFR, RATES.USD.DFF (overnight; DFF has every calendar day, weekends = Friday's value). Stored "
            "from 2010-01-01; a blank / '.' value (bond-market holiday) is no row. event_time = observation date 00:00 "
            "UTC; available_ts (ASSUMED) = the next U.S. federal business day after the date, 16:15 America/New_York "
            "(the H.15 daily update that FRED republishes; a weekend DFF value comes with Monday's update). The same "
            "CMT numbers are on Treasury's site on the date itself (treasury.par_curve, 18:00 ET).",
            extra_files=("fred/PROVENANCE.md", "fred/CUTOFF_ENTRY.json"),
        ),
        SourceSpec(
            "treasury.par_curve", "rates_daily", "treasury/daily_treasury_yield_curve_*.csv",
            "ASSUMED",
            "U.S. Treasury Daily Par Yield Curve Rates, yearly CSV exports 1990-2025 (raw/treasury/PROVENANCE.md; public "
            "domain; the 2025 file is cut at 2025-06-30) -> RATES.USD.PAR.<1M|1.5M|2M|3M|4M|6M|1Y|2Y|3Y|5Y|7Y|10Y|20Y|30Y> "
            "(bond-equivalent par yield, basis 'cmt'; the column set changes by year and an absent column is no series). "
            "Stored from 2010-01-01; a blank cell is no row. event_time = curve date 00:00 UTC; available_ts (ASSUMED) "
            "= curve date 18:00 America/New_York (Treasury posts the curve after ~15:30 ET, 'normally' by 18:00).",
            extra_files=("treasury/PROVENANCE.md", "treasury/CUTOFF_ENTRY.json"),
        ),
        SourceSpec(
            "treasury.bill_rates", "rates_daily", "treasury/daily_treasury_bill_rates_*.csv",
            "ASSUMED",
            "U.S. Treasury Daily Treasury Bill Rates, yearly CSV exports 2002-2025 (same provenance) -> "
            "RATES.USD.BILL.<N>W.<BDR|CE> per bill tenor N in weeks (4, 6, 8, 13, 17, 26, 52 as published): BDR = bank "
            "discount rate (basis 'discount'), CE = coupon equivalent (basis 'coupon_equivalent'). Stored from "
            "2010-01-01; blank cell = no row. Same point-in-time rule as treasury.par_curve: date 18:00 America/New_York.",
        ),
        SourceSpec(
            "databento.glbx.es_fut_ohlcv_1m", "bars_1m", "databento/es_fut_ohlcv-1m_2010-2025.parquet",
            "ASSUMED",
            "Databento GLBX.MDP3 OHLCV-1m for the ES.FUT parent (dated outrights only, instrument ES.F.<expiry>; "
            "calendar spreads excluded): ts_event = bar open, no ts_recv in file. "
            "available_ts = event_time + 60s (bar length) + 1s publish lag (same convention as ES.c.0).",
        ),
        SourceSpec(
            "hf.khanhpham.es_1m", "secondary_bars", "huggingface/Khanhpham1992_es-futures-1m__es_continuous_1m.parquet",
            "ASSUMED",
            "HuggingFace ES continuous 1m (UTC index = bar open, no receive time); second source for the A10 "
            "reconciliation only. available_ts = event_time + 60s (bar length) + 1s publish lag.",
        ),
        SourceSpec(
            "cboe.vix_history", "index_daily", "cboe/VIX_History_*.csv",
            "ASSUMED",
            "Cboe daily VIX OHLC, date only. event_time = trade date 00:00 UTC; "
            "available_ts = trade date 16:30 America/New_York (VIX close 16:15 ET + 15 min).",
        ),
        SourceSpec(
            "cboe.vx_contracts", "futures_daily", "cboe/VX_contracts/VX_*.csv",
            "ASSUMED",
            "Cboe per-contract VX daily file, date only; row includes open interest which Cboe "
            "publishes the next morning. Conservative: available_ts = next calendar day "
            "08:00 America/Chicago.",
        ),
        SourceSpec(
            "databento.xcbf.vx_ohlcv_1d.pub105", "futures_daily", "databento/vx_c0-7_ohlcv-1d_2018-2026.parquet",
            "ASSUMED",
            "Databento VX.c.0-7 OHLCV-1d, publisher_id 105; ts_event = trade date 00:00 UTC, no ts_recv. "
            "available_ts = trade date 16:01 America/Chicago (CFE session end 16:00 CT + 1 min).",
        ),
        SourceSpec(
            "databento.xcbf.vx_ohlcv_1d.pub106", "futures_daily", "databento/vx_c0-7_ohlcv-1d_2018-2026.parquet",
            "ASSUMED",
            "Same as pub105 but publisher_id 106 (a second CFE publisher feed in the same file; kept "
            "as a separate source, not merged).",
        ),
        SourceSpec(
            "databento.xcbf.vx_statistics", "futures_stats", "databento/vx_fut_statistics_2018-2026.parquet",
            "REAL",
            "available_ts = ts_recv (ceil to us), clamped to >= event_time (a few vendor rows have "
            "ts_recv < ts_event by <25ms).",
        ),
        SourceSpec(
            "macro.release_calendar", "macro_events", "macro/macro_calendar_*.csv",
            "ASSUMED",
            "Macro release calendar (FOMC decision / CPI / NFP) compiled from federalreserve.gov and bls.gov "
            "(raw/macro/PROVENANCE.md): dates and release times only, no outcomes. For scheduled rows the fact is "
            "the schedule entry, so event_time = available_ts = release date minus 60 calendar days at 00:00 UTC "
            "(ASSUMED publication lag: the Fed publishes the next year's meeting calendar in June and BLS its "
            "release schedule in the prior year, both well over 60 days ahead; delay 0 by construction). The 7 "
            "unscheduled FOMC statements were not knowable in advance: event_time = the statement instant and "
            "available_ts = that instant (next 00:00 America/New_York, i.e. +1 day, for the 4 rows without a "
            "time). The release instant is the value column event_ts (date + time_et in America/New_York; blank "
            "time -> date 00:00 America/New_York and time_known=false).",
        ),
        SourceSpec(
            "alfred.release_dates", "macro_events", "alfred/alfred_release_dates_public.csv",
            "ASSUMED",
            "ALFRED (St. Louis Fed) release-date lists (raw/alfred/PROVENANCE.md; derived public cut <= 2025-06-30; FRED "
            "terms) -> macro_events, INFRA-A-000016: MACRO.GDP (rid 53), MACRO.PCE (54, Personal Income and Outlays), "
            "MACRO.PPI (46), MACRO.RETAIL (9), MACRO.INDPRO (13, G.17), MACRO.JOLTS (192), MACRO.CLAIMS (180), "
            "MACRO.UMICH (91), MACRO.HOUSING (27, New Residential Construction), MACRO.M3 (95, M3 shipments / "
            "inventories / orders incl. the advance durable goods report). Release dates from 2008-01-01. Dates only: "
            "event_ts = date + the family's standard release time in America/New_York (08:30 BEA / BLS / Census / "
            "claims, 09:15 G.17, 10:00 UMich / JOLTS / M3 full report, 08:30 for an M3 date on day >= 15 = the advance "
            "durable goods report), time_known=false, time_et = that standard time, scheduled=true, reference_period "
            "null (ALFRED gives none). Same rule as macro.release_calendar: event_time = available_ts = release date "
            "minus 60 calendar days 00:00 UTC (ASSUMED schedule publication; delay 0 by construction). The CPI (rid 10), "
            "Employment Situation (50) and FOMC press release (101) lists are not stored: they reconcile MACRO.CPI / "
            "MACRO.NFP / MACRO.FOMC (A10, informational, manifest reader.a10_reference_dates); H.15 (18) is ignored.",
            extra_files=("alfred/PROVENANCE.md", "alfred/CUTOFF_ENTRY.json"),
        ),
        SourceSpec(
            "shiller.ie_data_nominal_2026_10", "fundamentals_monthly", "shiller/ie_data_nominal_vintage2026-10_public.csv",
            "ASSUMED",
            "Robert J. Shiller monthly S&P composite data, current vintage (shillerdata.com ie_data.xls saved 2026-10-05; "
            "raw/shiller/PROVENANCE.md: derived public CSV with the nominal columns P, D, E, CPI, Date Fraction, GS10 for "
            "months <= 2025-06; the real / CAPE columns are not staged because they are deflated by a post-cutoff CPI), "
            "INFRA-A-000018 -> fundamentals_monthly instrument SHILLER.SP500, months from 2009-01. event_time = the "
            "observation month's last calendar day 00:00 UTC. available_ts (ASSUMED) = 2026-10-06 00:00 UTC (the day "
            "after the vintage save date) for every row: D and E are interpolated from quarterly S&P reports and revised "
            "at each vintage (the 2025-01..06 values contain post-cutoff revisions), so this vintage is knowable only from "
            "its publication. Consequence: no row of this source is visible at any T <= 2025-06-30; point-in-time users "
            "must use the 2023-09 vintage (visible from 2023-09-18), lagged values, or the SPY distributions.",
            extra_files=("shiller/PROVENANCE.md", "shiller/CUTOFF_ENTRY.json"),
        ),
        SourceSpec(
            "shiller.ie_data_yale_2023_09", "fundamentals_monthly", "shiller/ie_data_yale_vintage2023-09.xls",
            "ASSUMED",
            "Robert J. Shiller monthly S&P composite data, Yale vintage (econ.yale.edu ie_data.xls saved 2023-09-17, whole "
            "workbook; read with xlrd, cell values only, macros never evaluated), INFRA-A-000018 -> fundamentals_monthly "
            "instrument SHILLER.SP500@2023-09, months 2009-01 .. 2023-09: P, D, E, CPI, Date Fraction, GS10, real price / "
            "dividend / TR price / earnings / TR scaled earnings, CAPE, TR CAPE, excess CAPE yield (the 10-year forward "
            "return columns are not stored). event_time = month end 00:00 UTC; available_ts (ASSUMED) = 2023-09-18 00:00 "
            "UTC (the day after the save date) for every row, for the same revision reason as the current vintage. The "
            "vintage's last month (2023-09) holds the 1 September close as P and an estimated CPI (workbook footnote).",
        ),
        SourceSpec(
            "ssga.spdr_distributions", "corporate_actions", "ssga/spdr_etf_historical_distributions_public.csv",
            "ASSUMED",
            "State Street SPDR ETF historical distributions (official fund sponsor; raw/ssga/PROVENANCE.md: derived public "
            "CSV of spdr-etf-historical-distributions.xlsx, every column as text, ex-dates <= 2025-06-30; SSGA terms: "
            "internal research, no redistribution), INFRA-A-000018 -> corporate_actions instrument ETF.SPY (the file's "
            "other 151 tickers are not stored), ex-dates from 2009-01-01, one row per distribution: ex / record / payable "
            "date, cash dividend, short / long-term capital gain per share, frequency. event_time = ex-date 00:00 UTC. "
            "available_ts (ASSUMED) = event_time (delay 0): the file has no declaration date; SSGA declares SPY's "
            "distribution a few business days before the ex-date, so the amount is public by the ex-date's start. An "
            "earlier available_ts (e.g. ex-date - 10 business days) is not representable (available_ts >= event_time is a "
            "store invariant and as_of also requires event_time <= T) and would claim the amount before its declaration.",
            extra_files=("ssga/PROVENANCE.md", "ssga/CUTOFF_ENTRY.json"),
        ),
        SourceSpec(
            "cboe.index_history", "index_daily", "cboe_indices*/*_History.csv",
            "ASSUMED",
            "Cboe daily index histories VVIX, VIX3M, VIX9D, VIX6M, VIX1D, SKEW (raw/cboe_indices/PROVENANCE.md) and, "
            "from INFRA-A-000016, the 23 histories of raw/cboe_indices_ext/ (volatility indices VXN, RVX, VXD, VXTLT, "
            "OVX, GVZ, VXEEM, VXEFA, VXEWZ, VXFXI, VXSLV, VXHYG, VXAPL, VXAZN, VXGOG, VXIBM, VXGS; strategy benchmarks "
            "PUT, BXM, WPUT, BXMW, CNDR, CLL; raw/cboe_indices_ext/PROVENANCE.md). Cboe terms: internal research use "
            "only, no redistribution. Date only, same convention as cboe.vix_history: event_time = trade date 00:00 "
            "UTC; available_ts = trade date 16:30 America/New_York (index close 16:15 ET + 15 min; the benchmark "
            "indices settle at the close too). Close-only series (VVIX, SKEW, VXTLT, OVX, GVZ, VXHYG and the six "
            "benchmarks) are stored as flat rows (open = high = low = close); several OHLC files also carry a flat "
            "back-history before intraday calculation started (kept, counted per instrument in "
            "manifest.sources[...].reader). An instrument present in both directories keeps the cboe_indices/ file; "
            "the ext copy is compared on common dates and not stored (reader.overlap).",
            extra_files=("cboe_indices/PROVENANCE.md", "cboe_indices_ext/PROVENANCE.md", "cboe_indices_ext/CUTOFF_ENTRY.json"),
        ),
        SourceSpec(
            "cboe.spx_settlement", "index_daily", "cboe_spx_settlement/spx_set_*.csv",
            "ASSUMED",
            "Cboe SPX special opening quotation settlement values ('SET', AM-settled, third Friday or the preceding "
            "business day; raw/cboe_spx_settlement/PROVENANCE.md; Cboe terms: internal research use only, no "
            "redistribution), instrument SPX.SET, one row per expiration date, close-only and stored as a flat row "
            "(open = high = low = close = SET) like VVIX/SKEW; the raw `event` label (SPX_SET_MONTHLY / "
            "SPX_SET_QUARTERLY) is kept in the `event` column, and the quarterly rows (Mar/Jun/Sep/Dec) are the ES "
            "dated-contract final settlement prices. event_time = expiration date 00:00 UTC. available_ts = "
            "expiration date 10:30 America/New_York (ASSUMED: the SET is published on the expiration morning once the "
            "opening rotation of every component has completed, typically well before 10:30 ET; the file carries no "
            "publication time): 52,200 s in EDT / 55,800 s in EST from the 00:00 UTC event_time. A live system "
            "settling an ES position at the 09:30 ET SOQ therefore learns the exact value about an hour later.",
            extra_files=("cboe_spx_settlement/PROVENANCE.md",),
        ),
        SourceSpec(
            "frbsf.mps_fomc_update_2023", "macro_surprises", "frbsf/mps_fomc_update_2023.csv",
            "ASSUMED",
            "FRBSF / Bauer-Swanson monetary policy surprises, sheet 'FOMC (update 2023)' of "
            "monetary-policy-surprises-data.xlsx (vintage 2024-10-11, data 1988-02-04 .. 2023-12-13; "
            "raw/frbsf/PROVENANCE.md), instrument MPS.FOMC. event_time = the FOMC announcement instant (sheet Date + "
            "Time, America/New_York). available_ts = max(announcement day 15:00 America/New_York, announcement + 30 "
            "min), ASSUMED: every value is a function of public futures prices in the 30-minute window around the "
            "announcement (ED1..ED4 / SFR, FF1-2, S&P 500 and Treasury futures) and of previously published data "
            "(NFP, GSW yields, BCOM, Treasury options), so a live system could compute it by then; the FRBSF file "
            "itself was published later (2022-04-28 initial release, 2024-10-11 update: value column vintage) and "
            "later vintages revise earlier rows slightly (MPS loadings re-estimated on the longer sample). "
            "Dates are joined to macro_events MACRO.FOMC on the New-York date (calendar_event_ts).",
            extra_files=("frbsf/monetary-policy-surprises-data.xlsx", "frbsf/mps_description.csv",
                         "frbsf/mps_monthly_update_2023.csv", "frbsf/mps_monthly_original.csv",
                         "frbsf/chart1-monetary-policy-surprises.csv", "frbsf/PROVENANCE.md"),
        ),
        SourceSpec(
            "frbsf.mps_fomc_original", "macro_surprises", "frbsf/mps_fomc_original.csv",
            "ASSUMED",
            "Same workbook, sheet 'FOMC (original)' (the paper's sample 1988-02-04 .. 2019-12-11, vintage 2022-08-15), "
            "instrument MPS.FOMC@original: second source for the overlap agreement check (manifest "
            "sources[frbsf.mps_fomc_update_2023].reader.overlap). Same point-in-time rule as the update sheet.",
        ),
        SourceSpec(
            "cftc.tff_futures_only", "positioning_weekly", "cftc/tff_futures_only_ES_VIX.csv",
            "ASSUMED",
            "CFTC Traders in Financial Futures, futures only, ES (13874A, 13874+) and VIX (1170E1) rows of the yearly "
            "archives (raw/cftc/PROVENANCE.md; public domain). event_time = the report's as-of date (Tuesday; Monday "
            "or Wednesday in a few holiday weeks) 00:00 UTC. available_ts = the public release, ASSUMED because the "
            "files carry no release date: Friday of the as-of week 15:30 America/New_York; if a US federal holiday "
            "(pandas USFederalHolidayCalendar, observed dates) falls after the as-of date and on or before that "
            "Friday, the next business day after the Friday (skipping weekends and holidays) 15:30; a holiday on or "
            "before the as-of date (e.g. a Monday) does not delay. Reports with as-of dates inside the 2013 "
            "(2013-10-01 .. 2013-10-29) and 2018-19 (2018-12-24 .. 2019-03-12) federal shutdown backlogs are made "
            "available at the end of the assumed catch-up (2013-11-08 / 2019-03-15 15:30 ET), a conservative choice "
            "because the catch-up schedules were not fetched. Delay p50 = 3 days 19.5 h (329,400 s EDT / 333,000 s EST, "
            "from the as-of midnight UTC): Tuesday positions are never visible before Friday 15:30 ET.",
            extra_files=("cftc/extracted/*/*.txt", "cftc/PROVENANCE.md"),
        ),
    )
}

# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------


def _ceil_us(s: pd.Series) -> pd.Series:
    """ns-precision UTC series -> microseconds, rounding UP (conservative for availability)."""
    s = s.astype("datetime64[ns, UTC]")
    ns = s.astype("int64").to_numpy()
    us = -((-ns) // 1000)
    return pd.Series(pd.to_datetime(us, unit="us", utc=True), index=s.index).astype("datetime64[us, UTC]")


def _floor_us(s: pd.Series) -> pd.Series:
    return s.astype("datetime64[ns, UTC]").dt.floor("us").astype("datetime64[us, UTC]")


def _contract_frame(
    instrument_id: pd.Series | str,
    event_time: pd.Series,
    available_ts: pd.Series,
    source: str,
    source_seq: np.ndarray,
) -> pd.DataFrame:
    event_time = event_time.astype("datetime64[us, UTC]").reset_index(drop=True)
    available_ts = available_ts.astype("datetime64[us, UTC]").reset_index(drop=True)
    available_ts = available_ts.where(available_ts >= event_time, event_time)
    n = len(event_time)
    far = pd.Series(np.full(n, FAR_FUTURE.as_unit("us").to_datetime64()), dtype="datetime64[us]").dt.tz_localize("UTC")
    if isinstance(instrument_id, str):
        inst = pd.Series([instrument_id] * n, dtype="string")
    else:
        inst = instrument_id.astype("string").reset_index(drop=True)
    return pd.DataFrame(
        {
            "instrument_id": inst,
            "event_time": event_time,
            "available_ts": available_ts,
            "valid_from": event_time,
            "valid_to": far,
            "knowledge_from": available_ts,
            "knowledge_to": far,
            "source": pd.Series([source] * n, dtype="string"),
            "source_seq": pd.Series(source_seq, dtype="int64"),
        }
    )


def _local_time_on_date(dates: pd.Series, hhmm: str, tz: str, add_days: int = 0) -> pd.Series:
    """Trade dates (naive midnight) -> given local wall time on that date (+add_days) in UTC."""
    d = pd.to_datetime(dates) + pd.Timedelta(days=add_days)
    h, m = (int(x) for x in hhmm.split(":"))
    local = d + pd.Timedelta(hours=h, minutes=m)
    return local.dt.tz_localize(tz, ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")


def _nullify_zero(s: pd.Series) -> pd.Series:
    return s.where(s != 0)


def _cutoff_mask(ts: pd.Series, who: str) -> np.ndarray:
    """Keep mask for rows at or before the active cutoff. Public build: a later row is refused. Lockbox
    build: later rows are dropped and counted (ROWS_DROPPED_AFTER_CUTOFF[who])."""
    keep = (ts <= _ACTIVE_CUTOFF).to_numpy()
    n = int((~keep).sum())
    if n and not _LOCKBOX_MODE:
        raise ValueError(f"{who}: {n} rows after the public cutoff {CUTOFF}")
    if n:
        ROWS_DROPPED_AFTER_CUTOFF[who] = ROWS_DROPPED_AFTER_CUTOFF.get(who, 0) + n
    return keep


def _take(keep: np.ndarray, *series: pd.Series | pd.DataFrame) -> tuple:
    """Slice each series/frame by ``keep`` (no-op when everything is kept). Readers pass their row ordinal
    along so ``source_seq`` stays the ordinal in the raw file after a lockbox drop."""
    if keep.all():
        return series
    return tuple(x[keep].reset_index(drop=True) for x in series)


def source_files(raw: Path, glob: str) -> list[Path]:
    """Raw files of one glob. A Databento ``*.parquet`` glob with no hit falls back to the ``*.dbn.zst``
    original of the same name (the lockbox raw store)."""
    hits = sorted(raw.glob(glob))
    if not hits and glob.endswith(".parquet"):
        hits = sorted(raw.glob(glob[: -len(".parquet")] + DBN_SUFFIX))
    return hits


def _dbn_frame(path: Path) -> pd.DataFrame:
    """Decode a Databento DBN file exactly as the public parquet was derived (``DBNStore.to_df()`` defaults:
    float prices, pretty timestamps, symbols mapped; index ts_event, or ts_recv for statistics)."""
    try:
        import databento as db
    except ImportError as e:
        raise ImportError(f"{path.name}: decoding Databento DBN needs the optional extra: uv sync --extra lockbox") from e
    return db.DBNStore.from_file(str(path)).to_df()


def read_databento(raw: Path, glob: str, columns: list[str]) -> pa.Table:
    """Arrow table of a Databento source: the public parquet, or the ``.dbn.zst`` original decoded to the
    same frame (``pa.Table.from_pandas`` keeps the index column, as ``DataFrame.to_parquet`` did)."""
    hits = source_files(raw, glob)
    if len(hits) != 1:
        raise FileNotFoundError(f"{glob}: neither the parquet nor the {DBN_SUFFIX} original is under {raw} (found {hits})")
    (path,) = hits
    if path.suffix == ".parquet":
        return pq.read_table(path, columns=columns)
    return pa.Table.from_pandas(_dbn_frame(path), preserve_index=True).select(columns)


# --------------------------------------------------------------------------------------
# per-source readers -> list of (table, DataFrame with contract + value columns)
# --------------------------------------------------------------------------------------


def read_spx_1m(raw: Path) -> pd.DataFrame:
    spec = SOURCES["hf.thillsss.spx_1m"]
    tbl = pacsv.read_csv(
        raw / spec.raw_files,
        convert_options=pacsv.ConvertOptions(
            column_types={"datetime": pa.string(), "open": pa.float64(), "high": pa.float64(),
                          "low": pa.float64(), "close": pa.float64()}
        ),
    )
    df = tbl.to_pandas(ignore_metadata=True)
    local = pd.to_datetime(df["datetime"], format="%Y-%m-%d %H:%M:%S")
    ev = local.dt.tz_localize("America/Chicago", ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")
    ev = ev.astype("datetime64[us, UTC]")
    out = _contract_frame("SPX", ev, ev + pd.Timedelta(seconds=61), spec.name, np.arange(len(df)))
    for c in ("open", "high", "low", "close"):
        out[c] = df[c].to_numpy()
    out["volume"] = pd.Series([pd.NA] * len(df), dtype="Int64")
    return out


def read_es_1m(raw: Path) -> pd.DataFrame:
    spec = SOURCES["databento.glbx.es_c0_ohlcv_1m"]
    tbl = read_databento(raw, spec.raw_files, ["ts_event", "instrument_id", "open", "high", "low", "close", "volume"])
    ev = _floor_us(tbl.column("ts_event").to_pandas())
    out = _contract_frame("ES.c.0", ev, ev + pd.Timedelta(seconds=61), spec.name, np.arange(tbl.num_rows))
    for c in ("open", "high", "low", "close"):
        out[c] = tbl.column(c).to_numpy()
    out["volume"] = tbl.column("volume").cast(pa.int64()).to_numpy()
    out["contract_id"] = tbl.column("instrument_id").cast(pa.int64()).to_numpy()
    return out


ES_OUTRIGHT_RE = r"^ES[HMUZ]\d$"
ES_FUT_PREFIX = sessions.ES_FUT_PREFIX
#: manifest notes filled by the ES.FUT readers (symbol rule + counts), merged into manifest.sources
READER_NOTES: dict[str, dict[str, object]] = {}


def es_fut_contracts(symbols: pa.ChunkedArray | pa.Array, ts_event: pa.ChunkedArray | pa.Array,
                     instrument_ids: pa.ChunkedArray | pa.Array) -> tuple[np.ndarray, dict[int, str], dict[str, object]]:
    """Outright rule for the Databento ES.FUT parent symbology.

    Keeps rows whose ``symbol`` matches ``ES<H|M|U|Z><digit>`` (a quarterly outright); drops calendar
    spreads (``ESH4-ESM4``) and any other symbol. Each kept vendor ``instrument_id`` is mapped to one
    canonical id ``ES.F.<expiry>`` with ``sessions.es_symbol_expiry`` (CME month code + single year
    digit, disambiguated by the row's UTC date), checked at the first and the last row of that
    instrument_id (both must resolve to the same contract) and checked to be unique across
    instrument_ids. Returns ``(keep_mask, {instrument_id: canonical id}, note)``."""
    sym = pa.chunked_array([symbols]) if isinstance(symbols, pa.Array) else symbols
    keep = pc.match_substring_regex(sym, ES_OUTRIGHT_RE).to_numpy(zero_copy_only=False).astype(bool)
    df = pd.DataFrame({
        "symbol": sym.to_numpy(zero_copy_only=False)[keep],
        "iid": pa.chunked_array([instrument_ids]).to_numpy()[keep].astype("int64") if isinstance(instrument_ids, pa.Array)
        else instrument_ids.to_numpy().astype("int64")[keep],
        "day": pd.DatetimeIndex(pa.chunked_array([ts_event]).to_pandas() if isinstance(ts_event, pa.Array)
                                else ts_event.to_pandas())[keep].tz_convert(None).normalize(),
    })
    g = df.groupby("iid").agg(symbols=("symbol", "nunique"), symbol=("symbol", "first"), first=("day", "min"), last=("day", "max"))
    multi = g.index[g["symbols"] > 1].tolist()
    if multi:
        raise ValueError(f"ES.FUT: instrument_id with more than one symbol: {multi[:5]}")
    mapping: dict[int, str] = {}
    by_contract: dict[str, int] = {}
    for iid, r in g.iterrows():
        e0 = sessions.es_symbol_expiry(str(r["symbol"]), r["first"].date())
        e1 = sessions.es_symbol_expiry(str(r["symbol"]), r["last"].date())
        if e0 != e1:
            raise ValueError(f"ES.FUT: instrument_id {iid} ({r['symbol']}) spans two contracts {e0} / {e1}")
        cid = f"{ES_FUT_PREFIX}{e0.isoformat()}"
        if cid in by_contract:
            raise ValueError(f"ES.FUT: contract {cid} carried by two instrument_ids {by_contract[cid]} / {iid}")
        by_contract[cid] = int(iid)
        mapping[int(iid)] = cid
    all_syms = pc.unique(sym).to_pylist()
    dropped = sorted(x for x in all_syms if not re.match(ES_OUTRIGHT_RE, x))
    note = {
        "symbol_rule": ("outrights only: symbol matches ^ES[HMUZ]\\d$ (CME month code + single year digit); calendar "
                        "spreads (A-B) and any other symbol are dropped; year digit resolved against the row's UTC date "
                        "(sessions.es_symbol_expiry); one vendor instrument_id <-> one ES.F.<expiry>"),
        "rows_total": int(len(keep)), "rows_kept": int(keep.sum()), "rows_dropped": int((~keep).sum()),
        "symbols_total": len(all_syms), "symbols_kept": len(all_syms) - len(dropped), "symbols_dropped": len(dropped),
        "dropped_symbols_are_spreads": all("-" in x for x in dropped),
        "contracts": len(mapping),
        "contract_range": [min(mapping.values())[len(ES_FUT_PREFIX):], max(mapping.values())[len(ES_FUT_PREFIX):]] if mapping else [],
        "contract_symbols": {cid: str(g.loc[iid, "symbol"]) for iid, cid in sorted(mapping.items(), key=lambda kv: kv[1])},
        "contract_vendor_ids": {cid: int(iid) for iid, cid in sorted(mapping.items(), key=lambda kv: kv[1])},
    }
    return keep, mapping, note


def read_es_fut_daily(raw: Path) -> pd.DataFrame:
    """Databento ES.FUT OHLCV-1d (UTC-day bars) -> ``futures_daily`` rows ``ES.F.<expiry>``."""
    spec = SOURCES["databento.glbx.es_fut_ohlcv_1d"]
    tbl = read_databento(raw, spec.raw_files, ["ts_event", "instrument_id", "symbol", "open", "high", "low", "close", "volume"])
    keep, mapping, note = es_fut_contracts(tbl.column("symbol"), tbl.column("ts_event"), tbl.column("instrument_id"))
    READER_NOTES[spec.name] = note
    seq = np.arange(tbl.num_rows)[keep]
    t = tbl.filter(pa.array(keep))
    ev = _floor_us(t.column("ts_event").to_pandas())
    if (ev != ev.dt.normalize()).any():
        raise ValueError("es_fut_ohlcv_1d: ts_event is not a UTC midnight")
    iid = t.column("instrument_id").cast(pa.int64()).to_numpy()
    inst = pd.Series([mapping[int(i)] for i in iid], dtype="string")
    out = _contract_frame(inst, ev, ev + pd.Timedelta(days=1, seconds=1), spec.name, seq)
    for c in ("open", "high", "low", "close"):
        out[c] = t.column(c).to_numpy()
    out["volume"] = t.column("volume").cast(pa.int64()).to_numpy()
    out["contract_id"] = iid
    return out


def iter_es_fut_1m(raw: Path) -> Iterator[pd.DataFrame]:
    """Databento ES.FUT OHLCV-1m -> ``bars_1m`` rows ``ES.F.<expiry>``, **one frame per contract**
    (ascending expiry) so the ingest can quarantine, stamp and write each contract before reading
    the next (peak RAM stays bounded by the arrow table plus one contract)."""
    spec = SOURCES["databento.glbx.es_fut_ohlcv_1m"]
    tbl = read_databento(raw, spec.raw_files, ["ts_event", "instrument_id", "symbol", "open", "high", "low", "close", "volume"])
    keep, mapping, note = es_fut_contracts(tbl.column("symbol"), tbl.column("ts_event"), tbl.column("instrument_id"))
    READER_NOTES[spec.name] = note
    tbl = tbl.drop_columns(["symbol"]).append_column("source_seq", pa.array(np.arange(tbl.num_rows), pa.int64())).filter(pa.array(keep))
    del keep
    iids = tbl.column("instrument_id").cast(pa.int64())
    for iid, cid in sorted(mapping.items(), key=lambda kv: kv[1]):
        t = tbl.filter(pc.equal(iids, iid))
        ev = _floor_us(t.column("ts_event").to_pandas())
        out = _contract_frame(cid, ev, ev + pd.Timedelta(seconds=61), spec.name, t.column("source_seq").to_numpy())
        for c in ("open", "high", "low", "close"):
            out[c] = t.column(c).to_numpy()
        out["volume"] = t.column("volume").cast(pa.int64()).to_numpy()
        out["contract_id"] = np.full(len(out), iid, dtype="int64")
        yield out


def read_es_hf_1m(raw: Path) -> pd.DataFrame:
    """HuggingFace ES continuous 1m (second source). Index ``datetime`` (UTC) = bar open; unadjusted
    prices are in open/high/low/close (``adj_*`` columns are ignored)."""
    spec = SOURCES["hf.khanhpham.es_1m"]
    tbl = pq.read_table(raw / spec.raw_files, columns=["datetime", "instrument_id", "open", "high", "low", "close", "volume"])
    df = tbl.to_pandas(ignore_metadata=True)
    ev = _floor_us(df["datetime"])
    out = _contract_frame(HF_ES_INSTRUMENT, ev, ev + pd.Timedelta(seconds=61), spec.name, np.arange(len(df)))
    for c in ("open", "high", "low", "close"):
        out[c] = df[c].to_numpy()
    out["volume"] = df["volume"].astype("int64").to_numpy()
    out["contract_id"] = df["instrument_id"].astype("int64").to_numpy()
    return out


def read_vix_daily(raw: Path) -> pd.DataFrame:
    spec = SOURCES["cboe.vix_history"]
    (path,) = sorted(raw.glob(spec.raw_files))
    df = pd.read_csv(path, dtype={"OPEN": "float64", "HIGH": "float64", "LOW": "float64", "CLOSE": "float64"})
    dates = pd.to_datetime(df["DATE"], format="%m/%d/%Y")
    ev = dates.dt.tz_localize("UTC")
    avail = _local_time_on_date(dates, "16:30", "America/New_York")
    out = _contract_frame("VIX", ev, avail, spec.name, np.arange(len(df)))
    for src, dst in (("OPEN", "open"), ("HIGH", "high"), ("LOW", "low"), ("CLOSE", "close")):
        out[dst] = df[src].to_numpy()
    return out


_MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
_LABEL_RE = re.compile(r"^([FGHJKMNQUVXZ]) \((\w{3}) (\d{4})\)$")
_CODE_MONTH = {c: i for i, c in enumerate("FGHJKMNQUVXZ", 1)}


def _vx_expiry(path: Path) -> str:
    """``VX_<expiry>.csv`` -> expiry; a lockbox original ``VX_<expiry>_asof_<date>.csv`` (a live-contract
    snapshot, renamed to the plain name in the public set by lockbox_split) gives the same expiry."""
    return path.stem.split("_", 1)[1].split("_asof_")[0]


def vx_contract_months(raw: Path) -> dict[tuple[int, int], str]:
    """(year, month) of the VX contract -> expiry date string, from the Cboe per-contract files."""
    out: dict[tuple[int, int], str] = {}
    for path in sorted(raw.glob(SOURCES["cboe.vx_contracts"].raw_files)):
        expiry = _vx_expiry(path)
        with path.open() as fh:
            fh.readline()
            label = fh.readline().split(",")[1]
        m = _LABEL_RE.match(label)
        if not m:
            raise ValueError(f"{path.name}: unexpected contract label {label!r}")
        key = (int(m.group(3)), _MONTHS[m.group(2)])
        if key in out and out[key] != expiry:
            raise ValueError(f"two expiries for VX contract month {key}: {out[key]} vs {expiry}")
        out[key] = expiry
    return out


def read_vx_contracts(raw: Path) -> pd.DataFrame:
    spec = SOURCES["cboe.vx_contracts"]
    frames = []
    for path in sorted(raw.glob(spec.raw_files)):
        expiry = _vx_expiry(path)
        df = pd.read_csv(path)
        if df.empty:
            continue
        dates = pd.to_datetime(df["Trade Date"], format="%Y-%m-%d")
        ev = dates.dt.tz_localize("UTC")
        avail = _local_time_on_date(dates, "08:00", "America/Chicago", add_days=1)
        out = _contract_frame(f"VX.F.{expiry}", ev, avail, spec.name, np.arange(len(df)))
        for src, dst in (("Open", "open"), ("High", "high"), ("Low", "low"), ("Close", "close"), ("Settle", "settle")):
            out[dst] = _nullify_zero(df[src].astype("float64")).to_numpy()
        out["volume"] = df["Total Volume"].astype("int64").to_numpy()
        out["open_interest"] = df["Open Interest"].astype("int64").to_numpy()
        out["efp"] = df["EFP"].astype("int64").to_numpy()
        out["_raw_file"] = path.relative_to(raw).as_posix()
        frames.append(out)
    return pd.concat(frames, ignore_index=True)


def read_vx_cont_daily(raw: Path) -> pd.DataFrame:
    tbl = read_databento(raw, SOURCES["databento.xcbf.vx_ohlcv_1d.pub105"].raw_files,
                         ["ts_event", "publisher_id", "instrument_id", "symbol", "open", "high", "low", "close", "volume"])
    df = tbl.to_pandas(ignore_metadata=True)
    ev = _floor_us(df["ts_event"])
    dates = ev.dt.tz_localize(None).dt.normalize()
    avail = _local_time_on_date(dates, "16:01", "America/Chicago")
    pubs = df["publisher_id"].to_numpy()
    unknown = set(np.unique(pubs)) - {105, 106}
    if unknown:
        raise ValueError(f"vx_ohlcv_1d: unexpected publisher ids {unknown}")
    frames = []
    seq = np.arange(len(df))
    for pub in (105, 106):
        m = pubs == pub
        out = _contract_frame(df["symbol"][m], ev[m], avail[m], f"databento.xcbf.vx_ohlcv_1d.pub{pub}", seq[m])
        for c in ("open", "high", "low", "close"):
            out[c] = df[c].to_numpy()[m]
        out["volume"] = df["volume"].astype("int64").to_numpy()[m]
        out["contract_id"] = df["instrument_id"].astype("int64").to_numpy()[m]
        frames.append(out)
    return pd.concat(frames, ignore_index=True)


def _stats_instrument_ids(symbols: pd.Series, ts: pd.Series, months: dict[tuple[int, int], str]) -> pd.Series:
    """Databento 'VX/X8' + message time -> 'VX.F.<expiry>' via the Cboe contract-month map."""
    pairs = pd.DataFrame({"sym": symbols.to_numpy(), "year": ts.dt.year.to_numpy()}).drop_duplicates()
    mapping: dict[tuple[str, int], str] = {}
    for sym, year in pairs.itertuples(index=False):
        code, digit = sym[3], int(sym[4])
        month = _CODE_MONTH[code]
        # contract year: the first year >= message_year - 1 ending in `digit`
        # (stats can arrive shortly after expiry; listings are < 10 years ahead)
        y = next(y for y in range(year - 1, year + 10) if y % 10 == digit)
        if (y, month) not in months:
            raise ValueError(f"no Cboe expiry for {sym} (resolved {y}-{month:02d})")
        mapping[(sym, year)] = f"VX.F.{months[(y, month)]}"
    keys = list(zip(symbols.to_numpy(), ts.dt.year.to_numpy()))
    return pd.Series([mapping[k] for k in keys], dtype="string")


def read_vx_statistics(raw: Path) -> pd.DataFrame:
    spec = SOURCES["databento.xcbf.vx_statistics"]
    tbl = read_databento(raw, spec.raw_files, ["ts_recv", "ts_event", "instrument_id", "symbol", "price", "quantity",
                                               "sequence", "stat_type", "stat_flags", "update_action"])
    df = tbl.to_pandas(ignore_metadata=True)
    df, seq = _take(_cutoff_mask(df["ts_recv"], spec.raw_files), df, pd.Series(np.arange(len(df))))  # the public split cut this file on ts_recv (its index)
    if (df["update_action"] != 1).any():
        raise ValueError("vx_statistics: update_action != 1 (delete) rows present; ingest must model them")
    if not df["symbol"].str.fullmatch(r"VX/[FGHJKMNQUVXZ]\d").all():
        raise ValueError("vx_statistics: unexpected symbol format")
    ev = _floor_us(df["ts_event"])
    avail = _ceil_us(df["ts_recv"])
    inst = _stats_instrument_ids(df["symbol"], ev, vx_contract_months(raw))
    out = _contract_frame(inst, ev, avail, spec.name, seq.to_numpy())
    out["stat_type"] = df["stat_type"].astype("int32").to_numpy()
    out["price"] = df["price"].to_numpy()
    q = df["quantity"].astype("int64")
    out["quantity"] = q.where(q != np.iinfo(np.int64).max).astype("Int64").to_numpy()
    out["vendor_sequence"] = df["sequence"].astype("int64").to_numpy()
    out["stat_flags"] = df["stat_flags"].astype("int32").to_numpy()
    out["contract_id"] = df["instrument_id"].astype("int64").to_numpy()
    return out


MACRO_INSTRUMENTS = {"FOMC_DECISION": "MACRO.FOMC", "CPI": "MACRO.CPI", "NFP": "MACRO.NFP"}
#: ASSUMED: a release date is in the store 60 calendar days before the release (see SOURCES note, DATA.md).
MACRO_SCHEDULE_LEAD = pd.Timedelta(days=60)


def read_macro_calendar(raw: Path) -> pd.DataFrame:
    """Macro release calendar -> ``macro_events``. One instrument per event type (MACRO_INSTRUMENTS).

    ``event_ts`` = release instant in UTC (date + time_et, America/New_York); a blank time gives
    date 00:00 America/New_York and ``time_known=False``. Scheduled rows: ``event_time =
    available_ts`` = release date minus MACRO_SCHEDULE_LEAD at 00:00 UTC (ASSUMED schedule
    publication), so ``as_of(T)`` shows the entry well before the release but never earlier than
    the assumed publication. Unscheduled rows (emergency FOMC statements) get no lead:
    ``event_time = event_ts`` and ``available_ts`` = ``event_ts`` (next 00:00 America/New_York
    when the time is unknown)."""
    spec = SOURCES["macro.release_calendar"]
    (path,) = sorted(raw.glob(spec.raw_files))
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    expected = ["date", "time_et", "event", "reference_period", "scheduled", "source_url"]
    if list(df.columns) != expected:
        raise ValueError(f"{path.name}: columns {list(df.columns)} != {expected}")
    unknown = sorted(set(df["event"]) - set(MACRO_INSTRUMENTS))
    if unknown:
        raise ValueError(f"{path.name}: unknown event types {unknown}")
    if not df["scheduled"].isin(["true", "false"]).all():
        raise ValueError(f"{path.name}: scheduled must be 'true' or 'false'")
    if not df["time_et"].str.fullmatch(r"([01]\d|2[0-3]):[0-5]\d|").all():
        raise ValueError(f"{path.name}: time_et must be HH:MM or blank")
    dates = pd.to_datetime(df["date"], format="%Y-%m-%d")
    known = df["time_et"] != ""
    hhmm = df["time_et"].where(known, "00:00")
    local = dates + pd.to_timedelta(hhmm.str.slice(0, 2).astype(int), unit="h") + pd.to_timedelta(hhmm.str.slice(3, 5).astype(int), unit="m")
    event_ts = local.dt.tz_localize("America/New_York", ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")
    df, dates, known, event_ts, seq = _take(_cutoff_mask(event_ts, path.name), df, dates, known, event_ts, pd.Series(np.arange(len(df))))
    scheduled = (df["scheduled"] == "true")
    # scheduled releases: the schedule entry is the fact, assumed published 60 days ahead.
    # unscheduled (emergency) FOMC statements were NOT knowable in advance: event_time = the
    # statement instant; available_ts = that instant, or the next 00:00 America/New_York when the
    # source gives no time (knowable only by the end of the day).
    published = (dates - MACRO_SCHEDULE_LEAD).dt.tz_localize("UTC")
    ev_us = event_ts.astype("datetime64[us, UTC]")
    next_day = _local_time_on_date(dates, "00:00", "America/New_York", add_days=1)
    event_time = ev_us.where(~scheduled, published)
    avail = ev_us.where(known, next_day).where(~scheduled, published)
    inst = df["event"].map(MACRO_INSTRUMENTS)
    out = _contract_frame(inst, event_time, avail, spec.name, seq.to_numpy())
    out["event"] = df["event"].to_numpy()
    out["event_ts"] = event_ts.astype("datetime64[us, UTC]").to_numpy()
    out["time_known"] = known.to_numpy()
    out["scheduled"] = (df["scheduled"] == "true").to_numpy()
    out["reference_period"] = df["reference_period"].where(df["reference_period"] != "", None).to_numpy()
    out["time_et"] = df["time_et"].where(known, None).to_numpy()
    out["source_url"] = df["source_url"].to_numpy()
    return out


# --------------------------------------------------------------------------------------
# INFRA-A-000016: ALFRED release calendars -> macro_events (MACRO.GDP, MACRO.PCE, ...)
# --------------------------------------------------------------------------------------

ALFRED_SOURCE = "alfred.release_dates"
#: ALFRED release id -> (event label, instrument, standard release time America/New_York, expected release_name)
ALFRED_RELEASES: dict[int, tuple[str, str, str, str]] = {
    53: ("GDP", "MACRO.GDP", "08:30", "Gross Domestic Product"),
    54: ("PCE", "MACRO.PCE", "08:30", "Personal Income and Outlays"),
    46: ("PPI", "MACRO.PPI", "08:30", "Producer Price Index"),
    9: ("RETAIL", "MACRO.RETAIL", "08:30", "Advance Monthly Sales for Retail and Food Services"),
    13: ("INDPRO", "MACRO.INDPRO", "09:15", "G.17 Industrial Production and Capacity Utilization"),
    192: ("JOLTS", "MACRO.JOLTS", "10:00", "Job Openings and Labor Turnover Survey"),
    180: ("CLAIMS", "MACRO.CLAIMS", "08:30", "Unemployment Insurance Weekly Claims Report"),
    91: ("UMICH", "MACRO.UMICH", "10:00", "Surveys of Consumers"),
    27: ("HOUSING", "MACRO.HOUSING", "08:30", "New Residential Construction"),
    95: ("M3", "MACRO.M3", "10:00", "Manufacturer's Shipments, Inventories, and Orders (M3) Survey"),
}
#: lists that only reconcile the existing macro.release_calendar instruments (A10), never stored
ALFRED_RECON_RELEASES: dict[int, tuple[str, str]] = {
    10: ("MACRO.CPI", "Consumer Price Index"),
    50: ("MACRO.NFP", "Employment Situation"),
    101: ("MACRO.FOMC", "FOMC Press Release"),
}
#: read and ignored: the H.15 near-daily publication list is not an event calendar
ALFRED_IGNORED_RELEASES: dict[int, str] = {18: "H.15 Selected Interest Rates"}
#: release dates stored / reconciled from this date (the macro.release_calendar starts 2008-01)
ALFRED_SCOPE_FIRST = pd.Timestamp("2008-01-01")
#: ASSUMED: an M3 date on day-of-month >= 15 is the advance report on durable goods (08:30 ET, ~4 weeks after the
#: reference month); an earlier day is the full M3 report (10:00 ET, ~5 weeks after)
M3_ADVANCE_FROM_DAY = 15
M3_ADVANCE_TIME_ET = "08:30"
ALFRED_URL = "https://alfred.stlouisfed.org/release/downloaddates?rid={rid}&ff=txt"
ALFRED_QUARANTINE_RULE = ("duplicate (release_id, release_date) -> dropped silently (counted, first kept); a stored "
                          "family's release date on a Saturday / Sunday -> quarantine 'weekend_release_date'")


def alfred_release_time(rid: int, dates: pd.Series) -> pd.Series:
    """Standard release time (``HH:MM`` America/New_York, ASSUMED) of each ``rid`` release date: the family time from
    ALFRED_RELEASES; M3 dates on day >= M3_ADVANCE_FROM_DAY are the 08:30 advance durable goods report."""
    t = pd.Series(ALFRED_RELEASES[rid][2], index=dates.index, dtype=object)
    if rid == 95:
        t = t.where(dates.dt.day < M3_ADVANCE_FROM_DAY, M3_ADVANCE_TIME_ET)
    return t


def read_alfred_dates(raw: Path) -> pd.DataFrame | None:
    """The ALFRED CSV (``release_id, release_name, release_date``) -> frame with ``rid`` (int), ``date`` (naive
    midnight) and ``row`` (0-based data row); None when the file is absent. Refuses an unknown release id, a release
    name that differs from the expected one, or a bad header / date."""
    paths = source_files(raw, SOURCES[ALFRED_SOURCE].raw_files)
    if not paths:
        return None
    (path,) = paths
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    expected = ["release_id", "release_name", "release_date"]
    if list(df.columns) != expected:
        raise ValueError(f"{path.name}: columns {list(df.columns)} != {expected}")
    if not df["release_id"].str.fullmatch(r"\d+").all():
        raise ValueError(f"{path.name}: release_id must be an integer")
    rid = df["release_id"].astype(int)
    names = {**{k: v[3] for k, v in ALFRED_RELEASES.items()}, **{k: v[1] for k, v in ALFRED_RECON_RELEASES.items()},
             **ALFRED_IGNORED_RELEASES}
    unknown = sorted(set(rid) - set(names))
    if unknown:
        raise ValueError(f"{path.name}: unknown release ids {unknown}")
    wrong = df.loc[df["release_name"] != rid.map(names), ["release_id", "release_name"]].drop_duplicates()
    if len(wrong):
        raise ValueError(f"{path.name}: unexpected release names {wrong.to_dict('records')}")
    dates = pd.to_datetime(df["release_date"], format="%Y-%m-%d")
    return pd.DataFrame({"rid": rid.to_numpy(), "date": dates.to_numpy(), "row": np.arange(len(df)),
                         "ref": path.relative_to(raw).as_posix()})


def build_alfred_macro(raw: Path, build: Path, quarantined: list[pd.DataFrame]) -> int:
    """ALFRED release dates -> ``macro_events`` rows of MACRO.GDP .. MACRO.M3 (INFRA-A-000016), written into the build
    dir (ids disjoint from macro.release_calendar's MACRO.FOMC / CPI / NFP). One row per (release, date) from
    ALFRED_SCOPE_FIRST. PIT as macro.release_calendar's scheduled rows: event_time = available_ts = date - 60 days
    00:00 UTC. The CPI / Employment Situation / FOMC press release dates go to the manifest note for the A10 block."""
    a = read_alfred_dates(raw)
    if a is None:
        READER_NOTES[ALFRED_SOURCE] = {"present": False}
        return 0
    n_raw = len(a)
    dup = a.duplicated(["rid", "date"], keep="first").to_numpy()
    before = (a["date"] < ALFRED_SCOPE_FIRST).to_numpy()
    dup_by_rid = a.loc[dup & ~before].groupby("rid").size()
    a = a[~dup & ~before].reset_index(drop=True)
    # reference lists (not stored): the cutoff applies to them too (date 00:00 UTC)
    ref = a[a["rid"].isin(list(ALFRED_RECON_RELEASES))]
    (ref,) = _take(_cutoff_mask(ref["date"].dt.tz_localize("UTC"), "build_alfred_macro[reference]"), ref)
    a = a[a["rid"].isin(list(ALFRED_RELEASES))].reset_index(drop=True)
    time_et = pd.concat([alfred_release_time(int(r), g["date"]) for r, g in a.groupby("rid", sort=False)]).sort_index()
    local = a["date"] + pd.to_timedelta(time_et.str.slice(0, 2).astype(int), unit="h") + \
        pd.to_timedelta(time_et.str.slice(3, 5).astype(int), unit="m")
    event_ts = local.dt.tz_localize("America/New_York", ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")
    (a, time_et, event_ts) = _take(_cutoff_mask(event_ts, "build_alfred_macro"), a, time_et.reset_index(drop=True),
                                   event_ts.reset_index(drop=True))
    published = (a["date"] - MACRO_SCHEDULE_LEAD).dt.tz_localize("UTC")
    inst = a["rid"].map({k: v[1] for k, v in ALFRED_RELEASES.items()})
    seq = a["rid"].to_numpy(dtype="int64") * 100_000 + a["row"].to_numpy(dtype="int64")
    frame = _contract_frame(inst, published, published, ALFRED_SOURCE, seq)
    bad = (a["date"].dt.day_of_week >= 5).to_numpy()
    if bad.any():
        q = frame.loc[bad].copy()
        q["table"] = "macro_events"
        q["reason"] = "weekend_release_date"
        q["salvaged"] = False
        q["raw_row_ref"] = [f"{f}#row={int(n)}" for f, n in zip(a.loc[bad, "ref"], a.loc[bad, "row"])]
        quarantined.append(q.reset_index(drop=True))
    keep = ~bad
    out = frame.loc[keep].reset_index(drop=True)
    k = a.loc[keep].reset_index(drop=True)
    out["event"] = k["rid"].map({r: v[0] for r, v in ALFRED_RELEASES.items()}).to_numpy()
    out["event_ts"] = event_ts[keep].astype("datetime64[us, UTC]").to_numpy()
    out["time_known"] = False
    out["scheduled"] = True
    out["reference_period"] = pd.Series([None] * len(out), dtype=object)
    out["time_et"] = time_et[keep].to_numpy()
    out["source_url"] = k["rid"].map(lambda r: ALFRED_URL.format(rid=r)).to_numpy()
    n = write_partitions(out, "macro_events", build) if len(out) else 0
    insts = {}
    for rid, (label, iid, hhmm, name) in sorted(ALFRED_RELEASES.items(), key=lambda kv: kv[1][1]):
        g = k[k["rid"] == rid]
        t = out.loc[(k["rid"] == rid).to_numpy(), "time_et"]
        insts[iid] = {"release_id": rid, "release_name": name, "event": label, "rows": int(len(g)),
                      "first": str(g["date"].min().date()) if len(g) else None,
                      "last": str(g["date"].max().date()) if len(g) else None,
                      "rows_from_2010": int((g["date"] >= pd.Timestamp("2010-01-01")).sum()),
                      "time_et_counts": {str(x): int(c) for x, c in t.value_counts().sort_index().items()},
                      "duplicates_dropped": int(dup_by_rid.get(rid, 0)), "quarantined": int(bad[(a["rid"] == rid).to_numpy()].sum())}
    READER_NOTES[ALFRED_SOURCE] = {
        "present": True, "rows_raw": int(n_raw), "rows_before_scope": int(before.sum()),
        "scope_first_date": str(ALFRED_SCOPE_FIRST.date()), "duplicates_dropped": int(dup.sum()),
        "rows_kept": int(n), "rows_quarantined": int(bad.sum()), "instruments": insts,
        "event_ts_rule": ("release date + the family's standard release time America/New_York (ASSUMED; ALFRED gives "
                          "dates only, so time_known=false and time_et holds the assumed time): 08:30 GDP / PCE / PPI / "
                          "RETAIL / CLAIMS / HOUSING, 09:15 INDPRO, 10:00 JOLTS / UMICH / M3; an M3 date on day >= "
                          f"{M3_ADVANCE_FROM_DAY} is the advance durable goods report at {M3_ADVANCE_TIME_ET}"),
        "available_ts_rule": "event_time = available_ts = release date - 60 calendar days 00:00 UTC (as macro.release_calendar)",
        "reference_period_rule": "null: ALFRED lists release dates only",
        "source_seq_rule": "release_id x 10^5 + 0-based data row of the CSV",
        "quarantine_rule": ALFRED_QUARANTINE_RULE,
        "ignored_release_ids": {str(k): v for k, v in ALFRED_IGNORED_RELEASES.items()},
        "a10_reference_dates": {iid: sorted(str(d.date()) for d in ref.loc[ref["rid"] == rid, "date"])
                                for rid, (iid, _) in sorted(ALFRED_RECON_RELEASES.items(), key=lambda kv: kv[1][0])},
    }
    return n


# --------------------------------------------------------------------------------------
# INFRA-A-000018: Shiller monthly S&P data (two vintages) -> fundamentals_monthly; SSGA SPY distributions ->
# corporate_actions
# --------------------------------------------------------------------------------------

FUND_TABLE = "fundamentals_monthly"
CORP_TABLE = "corporate_actions"
SHILLER_NOMINAL_SOURCE = "shiller.ie_data_nominal_2026_10"
SHILLER_YALE_SOURCE = "shiller.ie_data_yale_2023_09"
SSGA_SOURCE = "ssga.spdr_distributions"
#: source -> (instrument_id, vintage label, vintage save date). The save dates are the files' "last saved" dates
#: recorded in raw/shiller/PROVENANCE.md (the CSV is a derived cut and carries no date of its own).
SHILLER_VINTAGES: dict[str, tuple[str, str, dt.date]] = {
    SHILLER_NOMINAL_SOURCE: ("SHILLER.SP500", "2026-10", dt.date(2026, 10, 5)),
    SHILLER_YALE_SOURCE: ("SHILLER.SP500@2023-09", "2023-09", dt.date(2023, 9, 17)),
}
SHILLER_NOMINAL_FILE = "shiller/ie_data_nominal_vintage2026-10_public.csv"
SHILLER_YALE_FILE = "shiller/ie_data_yale_vintage2023-09.xls"
SSGA_FILE = "ssga/spdr_etf_historical_distributions_public.csv"
#: first observation month / ex-date stored (task scope 2010-01 .. 2025-06 plus one year of warm-up for 12-month
#: trailing windows). NOT the full 1871 history: judge A3 draws T uniformly over the event_time span of all tables, and
#: 1871 rows would leave > 90 % of its probes empty.
DIVIDENDS_SCOPE_FIRST = dt.date(2009, 1, 1)
#: derived CSV header -> canonical column
SHILLER_CSV_COLUMNS = {"sp_comp_price_P": "price_p", "dividend_D": "dividend_d", "earnings_E": "earnings_e",
                       "cpi": "cpi", "date_fraction": "date_fraction", "gs10_pct": "long_rate"}
#: Yale workbook 'Data' sheet: header row 7 label (columns A..P) -> canonical column; columns Q.. (bond returns and the
#: 10-year FORWARD annualised returns) are never read
SHILLER_XLS_COLUMNS: tuple[tuple[int, str, str], ...] = (
    (1, "P", "price_p"), (2, "D", "dividend_d"), (3, "E", "earnings_e"), (4, "CPI", "cpi"),
    (5, "Fraction", "date_fraction"), (6, "Rate GS10", "long_rate"), (7, "Price", "real_price"),
    (8, "Dividend", "real_dividend"), (9, "Price", "real_tr_price"), (10, "Earnings", "real_earnings"),
    (11, "Earnings", "real_tr_scaled_earnings"), (12, "CAPE", "cape"), (14, "TR CAPE", "tr_cape"),
    (16, "Yield", "excess_cape_yield"),
)
SHILLER_XLS_HEADER_ROW = 7
SHILLER_VALUE_COLUMNS = ("price_p", "dividend_d", "earnings_e", "cpi", "date_fraction", "long_rate", "real_price",
                         "real_dividend", "real_tr_price", "real_earnings", "real_tr_scaled_earnings", "cape", "tr_cape",
                         "excess_cape_yield")
SHILLER_QUARANTINE_RULE = (
    "fundamentals_monthly / shiller.* (first match wins): unparsable_date (not a YYYY-MM / YYYY.MM month), "
    "nonpositive_price (P missing, non-numeric or <= 0), nonpositive_cpi (CPI missing, non-numeric or <= 0), "
    "duplicate_month (a second row for the same month in one vintage; the first is kept). Blank D / E (or any other "
    "blank / 'NA' value cell, e.g. CAPE before 1881 or the last 3-6 months of a vintage) -> null, not quarantined; a "
    "non-numeric text cell -> null and counted as text_cells_nulled")
#: corporate_actions instruments: SSGA ticker -> instrument_id (the plan lists SPY only)
CORP_TICKERS = {"SPY": "ETF.SPY"}
SSGA_COLUMNS = ("FUND NAME", "TICKER", "CUSIP", "EX-DATE", "RECORD DATE", "PAYABLE DATE", "DIVIDEND ($)",
                "SHORT TERM CAPITAL GAIN ($)", "LONG TERM CAPITAL GAIN ($)", "FREQUENCY")
#: event_time placeholder of a quarantined row whose ex-date cannot be parsed (never written to canonical)
UNPARSABLE_EVENT_TIME = pd.Timestamp("1970-01-01T00:00Z")
SSGA_QUARANTINE_RULE = (
    "corporate_actions / ssga.spdr_distributions (first match wins): unparsable_date (ex, record or payable date not "
    "MM/DD/YYYY; event_time of the quarantine copy = 1970-01-01 when the ex-date itself is unparsable), "
    "nonnumeric_amount (dividend blank or not a number), negative_amount (dividend or a capital gain < 0), "
    "ex_after_payable (ex-date > payable date), duplicate_ex_date (a second row for the same (ticker, ex-date); the "
    "first is kept). A blank capital-gain cell is null (none), not quarantined")


def shiller_month(text: str) -> tuple[int, int] | None:
    """Shiller month label -> (year, month). Accepts the derived CSV's ``YYYY-MM`` and the workbook's float ``YYYY.MM``
    (``2009.1`` = October, ``2009.01`` = January; the float is rounded to 2 decimals). None when unparsable."""
    s = str(text).strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})", s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
    else:
        try:
            v = float(s)
        except ValueError:
            return None
        if not np.isfinite(v):
            return None
        y = int(np.floor(v + 1e-9))
        mo = int(round((v - y) * 100))
    return (y, mo) if 1 <= mo <= 12 and 1800 <= y <= 2200 else None


def month_end(year: int, month: int) -> pd.Timestamp:
    """Last calendar day of the month, 00:00 UTC."""
    return (pd.Timestamp(year=year, month=month, day=1, tz="UTC") + pd.offsets.MonthEnd(0)).as_unit("us")


def shiller_available_ts(vintage_date: dt.date) -> pd.Timestamp:
    """ASSUMED availability of every row of a vintage: the day after the file's save date, 00:00 UTC."""
    return pd.Timestamp(vintage_date, tz="UTC") + pd.Timedelta(days=1)


def _num_cells(values: list) -> tuple[np.ndarray, int]:
    """Raw cells (str / float / '') -> float array (blank, 'NA' and other text -> NaN) and the count of non-blank,
    non-'NA' text cells that were nulled."""
    out = np.full(len(values), np.nan)
    text = 0
    for i, v in enumerate(values):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[i] = float(v)
            continue
        s = str(v).strip()
        if s in ("", "NA", "N/A", "nan"):
            continue
        try:
            out[i] = float(s)
        except ValueError:
            text += 1
    return out, text


def read_shiller_csv(path: Path) -> tuple[pd.DataFrame, int]:
    """Derived 2026-10 CSV -> raw frame (row, label, canonical value columns as floats) and nulled text cells."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    want = ["date_yyyymm", *SHILLER_CSV_COLUMNS]
    if list(df.columns) != want:
        raise ValueError(f"{path.name}: unexpected header {list(df.columns)} (expected {want})")
    out = pd.DataFrame({"row": np.arange(len(df), dtype="int64"), "label": df["date_yyyymm"].to_numpy()})
    nulled = 0
    for raw_col, col in SHILLER_CSV_COLUMNS.items():
        out[col], t = _num_cells(df[raw_col].tolist())
        nulled += t
    return out, nulled


def read_shiller_xls(path: Path) -> tuple[pd.DataFrame, int]:
    """Yale workbook (sheet 'Data', data from row 8, header labels on row 7 checked) -> raw frame as read_shiller_csv.
    Rows whose column A is not a number (blank separator, footnotes) are not data rows and are skipped."""
    import xlrd  # optional dependency, imported only when the workbook is present

    book = xlrd.open_workbook(str(path), on_demand=True)
    try:
        sh = book.sheet_by_name("Data")
        header = [str(x).strip() for x in sh.row_values(SHILLER_XLS_HEADER_ROW)]
        if header[0] != "Date":
            raise ValueError(f"{path.name}: Data!A{SHILLER_XLS_HEADER_ROW + 1} is {header[0]!r}, expected 'Date'")
        for j, label, _ in SHILLER_XLS_COLUMNS:
            if header[j] != label:
                raise ValueError(f"{path.name}: Data column {j} header {header[j]!r}, expected {label!r}")
        rows, labels, cells = [], [], {c: [] for _, _, c in SHILLER_XLS_COLUMNS}
        for r in range(SHILLER_XLS_HEADER_ROW + 1, sh.nrows):
            vals = sh.row_values(r)
            if not isinstance(vals[0], float):
                continue
            rows.append(r)
            labels.append(f"{vals[0]:.2f}")
            for j, _, c in SHILLER_XLS_COLUMNS:
                cells[c].append(vals[j] if j < len(vals) else "")
    finally:
        book.release_resources()
    out = pd.DataFrame({"row": np.asarray(rows, dtype="int64"), "label": labels})
    nulled = 0
    for _, _, c in SHILLER_XLS_COLUMNS:
        out[c], t = _num_cells(cells[c])
        nulled += t
    return out, nulled


def shiller_reasons(f: pd.DataFrame, months: list[tuple[int, int] | None]) -> np.ndarray:
    """Quarantine reason per raw row (None = keep); SHILLER_QUARANTINE_RULE, first match wins."""
    reason = np.full(len(f), None, dtype=object)
    bad_date = np.array([m is None for m in months], dtype=bool)
    reason[bad_date] = "unparsable_date"
    p = f["price_p"].to_numpy(float)
    c = f["cpi"].to_numpy(float)
    with np.errstate(invalid="ignore"):
        reason[(reason == None) & ~(p > 0)] = "nonpositive_price"  # noqa: E711
        reason[(reason == None) & ~(c > 0)] = "nonpositive_cpi"  # noqa: E711
    ok = reason == None  # noqa: E711
    keys = pd.Series([m if m is not None else (0, 0) for m in months])
    dup = np.zeros(len(f), dtype=bool)
    dup[ok] = keys[ok].duplicated(keep="first").to_numpy()
    reason[dup] = "duplicate_month"
    return reason


def build_shiller(raw: Path, build: Path, quarantined: list[pd.DataFrame]) -> int:
    """Both Shiller vintages -> ``fundamentals_monthly`` (INFRA-A-000018). Months before DIVIDENDS_SCOPE_FIRST are
    not stored (counted). PIT: every row of a vintage is available the day after the vintage save date."""
    frames = []
    for src, rel, reader in ((SHILLER_NOMINAL_SOURCE, SHILLER_NOMINAL_FILE, read_shiller_csv),
                             (SHILLER_YALE_SOURCE, SHILLER_YALE_FILE, read_shiller_xls)):
        path = raw / rel
        if not path.is_file():
            READER_NOTES[src] = {"present": False}
            continue
        iid, vintage, vdate = SHILLER_VINTAGES[src]
        f, nulled = reader(path)
        n_raw = len(f)
        months = [shiller_month(x) for x in f["label"]]
        before = np.array([m is not None and dt.date(m[0], m[1], 1) < DIVIDENDS_SCOPE_FIRST for m in months], dtype=bool)
        f = f[~before].reset_index(drop=True)
        months = [m for m, b in zip(months, before) if not b]
        ev = pd.Series([month_end(*m) if m is not None else UNPARSABLE_EVENT_TIME for m in months],
                       dtype="datetime64[us, UTC]")
        (f, ev) = _take(_cutoff_mask(ev, f"build_shiller[{src}]"), f, ev)
        months = [shiller_month(x) for x in f["label"]]
        reason = shiller_reasons(f, months)
        avail = pd.Series([shiller_available_ts(vdate)] * len(f), dtype="datetime64[us, UTC]")
        frame = _contract_frame(iid, ev, avail, src, f["row"].to_numpy(dtype="int64"))
        bad = np.array([r is not None for r in reason], dtype=bool)
        if bad.any():
            q = frame.loc[bad].copy()
            q["table"] = FUND_TABLE
            q["reason"] = reason[bad]
            q["salvaged"] = False
            q["raw_row_ref"] = [f"{rel}#row={int(r)}" for r in f.loc[bad, "row"]]
            quarantined.append(q.reset_index(drop=True))
        keep = ~bad
        out = frame.loc[keep].reset_index(drop=True)
        k = f.loc[keep].reset_index(drop=True)
        out["observation_month"] = [f"{y:04d}-{m:02d}" for y, m in (mm for mm, kk in zip(months, keep) if kk)]
        for c in SHILLER_VALUE_COLUMNS:
            out[c] = k[c].to_numpy(dtype="float64") if c in k.columns else np.nan
        out["vintage"] = vintage
        out["vintage_date"] = vdate
        frames.append(out)
        q_counts = pd.Series(reason[bad]).value_counts().sort_index()
        present = {c: int(np.isfinite(out[c].to_numpy(float)).sum()) for c in SHILLER_VALUE_COLUMNS}
        last_d = out.loc[np.isfinite(out["dividend_d"].to_numpy(float)), "observation_month"]
        READER_NOTES[src] = {
            "present": True, "file": rel, "instrument": iid, "vintage": vintage, "vintage_date": vdate.isoformat(),
            "rows_raw": int(n_raw), "rows_before_scope": int(before.sum()),
            "scope_first_month": DIVIDENDS_SCOPE_FIRST.strftime("%Y-%m"), "rows_kept": int(len(out)),
            "rows_quarantined": int(bad.sum()), "rows_quarantined_by_reason": {str(a): int(b) for a, b in q_counts.items()},
            "first_month": str(out["observation_month"].min()) if len(out) else None,
            "last_month": str(out["observation_month"].max()) if len(out) else None,
            "last_month_with_dividend": str(last_d.max()) if len(last_d) else None,
            "non_null_cells": present, "text_cells_nulled": int(nulled),
            "event_time_rule": "observation month's last calendar day 00:00 UTC",
            "available_ts_rule": (f"{shiller_available_ts(vdate).isoformat()} for every row (the day after the vintage "
                                  f"save date {vdate.isoformat()}, ASSUMED): a monthly value is revised and known only at its "
                                  "vintage; for point-in-time use take lagged values of a vintage visible at T or the SPY "
                                  "distributions (corporate_actions)"),
            "units": ("price_p / dividend_d / earnings_e / real_*: S&P composite index points (D, E = 12-month trailing "
                      "totals at annual rates); cpi: CPI-U index; long_rate: GS10 percent; cape / tr_cape: ratios; "
                      "excess_cape_yield: decimal"),
            "source_seq_rule": ("0-based data row of the CSV" if src == SHILLER_NOMINAL_SOURCE
                                else "0-based row index of the workbook's Data sheet"),
            "quarantine_rule": SHILLER_QUARANTINE_RULE,
        }
    if not frames:
        return 0
    return write_partitions(pd.concat(frames, ignore_index=True), FUND_TABLE, build)


def _ssga_dates(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.astype(str).str.strip(), format="%m/%d/%Y", errors="coerce")


def ssga_reasons(f: pd.DataFrame) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Raw SSGA rows of the stored tickers -> (reason per row, None = keep; parsed columns). SSGA_QUARANTINE_RULE."""
    ex, rec, pay = (_ssga_dates(f[c]) for c in ("EX-DATE", "RECORD DATE", "PAYABLE DATE"))
    div_raw = f["DIVIDEND ($)"].astype(str).str.strip()
    div = pd.to_numeric(div_raw, errors="coerce").to_numpy(float)
    st_raw = f["SHORT TERM CAPITAL GAIN ($)"].astype(str).str.strip()
    lt_raw = f["LONG TERM CAPITAL GAIN ($)"].astype(str).str.strip()
    st = pd.to_numeric(st_raw, errors="coerce").to_numpy(float)
    lt = pd.to_numeric(lt_raw, errors="coerce").to_numpy(float)
    reason = np.full(len(f), None, dtype=object)
    reason[(ex.isna() | rec.isna() | pay.isna()).to_numpy()] = "unparsable_date"
    open_ = reason == None  # noqa: E711
    bad_cg = ((st_raw != "") & ~np.isfinite(st)) | ((lt_raw != "") & ~np.isfinite(lt))
    reason[open_ & (~np.isfinite(div) | bad_cg.to_numpy())] = "nonnumeric_amount"
    with np.errstate(invalid="ignore"):
        reason[(reason == None) & ((div < 0) | (st < 0) | (lt < 0))] = "negative_amount"  # noqa: E711
        reason[(reason == None) & (ex > pay).to_numpy()] = "ex_after_payable"  # noqa: E711
    ok = reason == None  # noqa: E711
    dup = np.zeros(len(f), dtype=bool)
    key = pd.DataFrame({"t": f["TICKER"].astype(str).str.strip().to_numpy(), "e": ex.to_numpy()})
    dup[ok] = key[ok].duplicated(keep="first").to_numpy()
    reason[dup] = "duplicate_ex_date"
    return reason, {"ex": ex.to_numpy(), "rec": rec.to_numpy(), "pay": pay.to_numpy(), "div": div, "st": st, "lt": lt}


def build_corporate_actions(raw: Path, build: Path, quarantined: list[pd.DataFrame]) -> int:
    """SSGA SPDR distributions -> ``corporate_actions`` rows of the CORP_TICKERS (INFRA-A-000018), ex-dates from
    DIVIDENDS_SCOPE_FIRST. event_time = available_ts = ex-date 00:00 UTC (ASSUMED, see the source note)."""
    path = raw / SSGA_FILE
    if not path.is_file():
        READER_NOTES[SSGA_SOURCE] = {"present": False}
        return 0
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(df.columns) != list(SSGA_COLUMNS):
        raise ValueError(f"{path.name}: unexpected header {list(df.columns)}")
    n_raw = len(df)
    df["row"] = np.arange(n_raw, dtype="int64")
    tick = df["TICKER"].astype(str).str.strip()
    f = df[tick.isin(list(CORP_TICKERS)).to_numpy()].reset_index(drop=True)
    n_ticker = len(f)
    ex0 = _ssga_dates(f["EX-DATE"])
    before = (ex0.notna() & (ex0 < pd.Timestamp(DIVIDENDS_SCOPE_FIRST))).to_numpy()
    f = f[~before].reset_index(drop=True)
    ex0 = ex0[~before].reset_index(drop=True)
    ev = ex0.fillna(UNPARSABLE_EVENT_TIME.tz_localize(None)).dt.tz_localize("UTC").astype("datetime64[us, UTC]")
    (f, ev) = _take(_cutoff_mask(ev, "build_corporate_actions"), f, ev)
    reason, p = ssga_reasons(f)
    iid = f["TICKER"].astype(str).str.strip().map(CORP_TICKERS)
    frame = _contract_frame(iid, ev, ev, SSGA_SOURCE, f["row"].to_numpy(dtype="int64"))
    bad = np.array([r is not None for r in reason], dtype=bool)
    if bad.any():
        q = frame.loc[bad].copy()
        q["table"] = CORP_TABLE
        q["reason"] = reason[bad]
        q["salvaged"] = False
        q["raw_row_ref"] = [f"{SSGA_FILE}#row={int(r)}" for r in f.loc[bad, "row"]]
        quarantined.append(q.reset_index(drop=True))
    keep = ~bad
    out = frame.loc[keep].reset_index(drop=True)
    k = f.loc[keep].reset_index(drop=True)
    out["ticker"] = k["TICKER"].astype(str).str.strip().to_numpy()
    out["cusip"] = k["CUSIP"].astype(str).str.strip().to_numpy()
    out["action_type"] = "cash_dividend"
    for col, key in (("ex_date", "ex"), ("record_date", "rec"), ("payable_date", "pay")):
        out[col] = pd.to_datetime(p[key][keep]).date
    out["declaration_date"] = pd.Series([None] * len(out), dtype=object)
    out["amount"] = p["div"][keep]
    out["st_capital_gain"] = p["st"][keep]
    out["lt_capital_gain"] = p["lt"][keep]
    out["frequency"] = k["FREQUENCY"].astype(str).str.strip().to_numpy()
    n = write_partitions(out, CORP_TABLE, build) if len(out) else 0
    q_counts = pd.Series(reason[bad]).value_counts().sort_index()
    insts = {}
    for t, i in CORP_TICKERS.items():
        g = out[out["instrument_id"] == i]
        insts[i] = {"ticker": t, "rows": int(len(g)),
                    "first_ex_date": str(g["ex_date"].min()) if len(g) else None,
                    "last_ex_date": str(g["ex_date"].max()) if len(g) else None,
                    "amount_sum": round(float(g["amount"].sum()), 6) if len(g) else 0.0,
                    "rows_with_capital_gain": int(((g["st_capital_gain"].fillna(0) > 0) | (g["lt_capital_gain"].fillna(0) > 0)).sum())}
    READER_NOTES[SSGA_SOURCE] = {
        "present": True, "file": SSGA_FILE, "rows_raw": int(n_raw), "tickers_in_file": int(tick.nunique()),
        "tickers_stored": sorted(CORP_TICKERS), "rows_of_stored_tickers": int(n_ticker),
        "rows_before_scope": int(before.sum()), "scope_first_date": DIVIDENDS_SCOPE_FIRST.isoformat(),
        "rows_kept": int(n), "rows_quarantined": int(bad.sum()),
        "rows_quarantined_by_reason": {str(a): int(b) for a, b in q_counts.items()}, "instruments": insts,
        "event_time_rule": "ex-date 00:00 UTC",
        "available_ts_rule": ("= event_time (ex-date 00:00 UTC, ASSUMED, delay 0): no declaration date in the file; the "
                              "distribution is declared before the ex-date. The coordinator's alternative 'ex-date - 10 "
                              "business days' is not representable: available_ts >= event_time is a store invariant"),
        "units": "amount / capital gains: USD per share as paid (final); dates: exchange-local calendar dates",
        "source_seq_rule": "0-based data row of the CSV (all tickers counted)",
        "quarantine_rule": SSGA_QUARANTINE_RULE,
    }
    return n


# --------------------------------------------------------------------------------------
# INFRA-A-000007: Cboe index histories, FRBSF monetary policy surprises, CFTC TFF positioning
# --------------------------------------------------------------------------------------

CBOE_INDEX_INSTRUMENTS = ("VVIX", "VIX3M", "VIX9D", "VIX6M", "VIX1D", "SKEW")
#: INFRA-A-000016: raw/cboe_indices_ext/ (INGEST-PLAN row 7). Instrument id = the Cboe symbol of the file name.
CBOE_INDEX_EXT_INSTRUMENTS = (
    "VXN", "RVX", "VXD", "VXTLT", "OVX", "GVZ", "VXEEM", "VXEFA", "VXEWZ", "VXFXI", "VXSLV", "VXHYG", "VXAPL", "VXAZN",
    "VXGOG", "VXIBM", "VXGS", "PUT", "BXM", "WPUT", "BXMW", "CNDR", "CLL",
)
#: the primary directory wins when an instrument has a file in both (the ext copy is only compared)
CBOE_INDEX_DIRS = ("cboe_indices", "cboe_indices_ext")


def _read_cboe_index_file(path: Path, name: str) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], bool]:
    """One ``<NAME>_History.csv`` -> (trade dates, open/high/low/close arrays, close_only). Close-only files
    (``DATE,<NAME>``) give flat rows."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    cols = list(df.columns)
    if cols == ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"]:
        close_only = False
        vals = {k.lower(): df[k].astype("float64").to_numpy() for k in ("OPEN", "HIGH", "LOW", "CLOSE")}
    elif cols == ["DATE", name]:
        close_only = True
        c = df[name].astype("float64").to_numpy()
        vals = {"open": c, "high": c, "low": c, "close": c}
    else:
        raise ValueError(f"{path.name}: unexpected columns {cols}")
    dates = pd.to_datetime(df["DATE"], format="%m/%d/%Y")
    if not dates.is_monotonic_increasing or dates.duplicated().any():
        raise ValueError(f"{path.name}: dates must be strictly increasing")
    return pd.DatetimeIndex(dates), vals, close_only


def compare_index_closes(a_dates: pd.DatetimeIndex, a_close: np.ndarray, b_dates: pd.DatetimeIndex,
                         b_close: np.ndarray) -> dict[str, object]:
    """Close of the same index from two files on their common dates: counts and equality (exact and within 1e-6)."""
    a = pd.Series(a_close, index=a_dates)
    b = pd.Series(b_close, index=b_dates)
    common = a.index.intersection(b.index)
    d = (a.loc[common] - b.loc[common]).abs()
    return {
        "common_dates": int(len(common)), "only_primary": int(len(a.index.difference(b.index))),
        "only_ext": int(len(b.index.difference(a.index))),
        "first": common.min().date().isoformat() if len(common) else None,
        "last": common.max().date().isoformat() if len(common) else None,
        "equal_exact": int((d == 0).sum()), "equal_within_1e-6": int((d <= 1e-6).sum()),
        "equality_rate": float((d <= 1e-6).mean()) if len(common) else None,
        "max_abs_diff": float(d.max()) if len(common) else None,
    }


def read_cboe_indices(raw: Path) -> pd.DataFrame:
    """Cboe daily index histories -> ``index_daily`` rows, one instrument per file (``<NAME>_History.csv``).

    Files come from ``cboe_indices/`` and (INFRA-A-000016) ``cboe_indices_ext/``. OHLC files are read like VIX.
    Close-only files (``DATE,<NAME>``: VVIX, SKEW, VXTLT, OVX, GVZ, VXHYG, the strategy benchmarks) are stored as
    **flat rows** with open = high = low = close, the convention Cboe itself uses for the back-history of
    VIX6M/VIX9D/VIX1D; those rows carry no intraday range. Flat-row counts and the close-only flag per instrument go
    to ``READER_NOTES`` (manifest ``sources[...].reader``). An instrument with a file in both directories keeps the
    ``cboe_indices/`` file; the ext file is compared on common dates (``reader.overlap``, the A10 informational
    block) and not stored."""
    spec = SOURCES["cboe.index_history"]
    allowed = {CBOE_INDEX_DIRS[0]: CBOE_INDEX_INSTRUMENTS,
               CBOE_INDEX_DIRS[1]: CBOE_INDEX_INSTRUMENTS + CBOE_INDEX_EXT_INSTRUMENTS}
    frames = []
    note: dict[str, object] = {}
    overlap: dict[str, object] = {}
    paths = sorted(source_files(raw, spec.raw_files), key=lambda p: (CBOE_INDEX_DIRS.index(p.parent.name), p.name))
    if not any(p.parent.name == CBOE_INDEX_DIRS[0] for p in paths):
        raise FileNotFoundError(f"no Cboe index history files under {raw / 'cboe_indices'}")
    read: dict[str, tuple[pd.DatetimeIndex, np.ndarray]] = {}
    for path in paths:
        name = path.name[: -len("_History.csv")]
        directory = path.parent.name
        if name not in allowed[directory]:
            raise ValueError(f"{path.relative_to(raw).as_posix()}: unexpected Cboe index {name!r}")
        dates, vals, close_only = _read_cboe_index_file(path, name)
        if name in read:  # already read from the primary directory: compare only
            overlap[name] = {"primary": f"{CBOE_INDEX_DIRS[0]}/{path.name}", "ext": path.relative_to(raw).as_posix(),
                             **compare_index_closes(*read[name], dates, vals["close"])}
            continue
        read[name] = (dates, vals["close"])
        ev = pd.Series(dates).dt.tz_localize("UTC")
        avail = _local_time_on_date(pd.Series(dates), "16:30", "America/New_York")
        out = _contract_frame(name, ev, avail, spec.name, np.arange(len(dates)))
        for k, v in vals.items():
            out[k] = v
        out["_raw_file"] = path.relative_to(raw).as_posix()
        flat = (vals["open"] == vals["close"]) & (vals["high"] == vals["close"]) & (vals["low"] == vals["close"])
        note[name] = {
            "file": path.relative_to(raw).as_posix(), "rows": int(len(dates)),
            "first_date": dates[0].date().isoformat(), "last_date": dates[-1].date().isoformat(),
            "close_only": close_only, "flat_rows": int(flat.sum()),
            "last_flat_date": dates[flat][-1].date().isoformat() if flat.any() else None,
        }
        frames.append(out)
    note["rule"] = ("close-only series (VVIX, SKEW, VXTLT, OVX, GVZ, VXHYG, PUT, BXM, WPUT, BXMW, CNDR, CLL) are stored "
                    "as flat rows open=high=low=close; flat rows in the OHLC files are Cboe's own close-only "
                    "back-history (kept, not dropped); use `close` only for these")
    note["overlap"] = overlap
    note["overlap_rule"] = ("an instrument with a file in both cboe_indices/ and cboe_indices_ext/ keeps the cboe_indices/ "
                            "file; the ext close is compared on common dates and not stored")
    READER_NOTES[spec.name] = note
    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------------------------------------------
# INFRA-A-000009: Cboe SPX settlement values (SET) -> index_daily SPX.SET
# --------------------------------------------------------------------------------------

SPX_SET_INSTRUMENT = "SPX.SET"
SPX_SET_EVENTS = ("SPX_SET_MONTHLY", "SPX_SET_QUARTERLY")
SPX_SET_QUARTERLY_MONTHS = (3, 6, 9, 12)
#: ASSUMED availability of the SET on the expiration date (America/New_York wall time), see SOURCES note
SPX_SET_AVAILABLE_ET = "10:30"


def read_spx_set(raw: Path) -> pd.DataFrame:
    """Cboe SPX SET settlement values -> ``index_daily`` rows of instrument ``SPX.SET``.

    One row per expiration date, stored as a **flat row** (open = high = low = close = SET; the close-only
    convention of VVIX/SKEW) with the raw label in ``event`` (SPX_SET_MONTHLY / SPX_SET_QUARTERLY).
    ``event_time`` = expiration date 00:00 UTC; ``available_ts`` = expiration date 10:30 America/New_York
    (ASSUMED). Every row is validated against the calendar rule: the date must be the third Friday of its month
    or the preceding NYSE business day (``sessions.third_friday_expiration``), and the label must be QUARTERLY
    exactly in Mar/Jun/Sep/Dec, so every quarterly row sits on an ES final settlement date
    (``sessions.es_quarterly_expiry``). Counts go to ``READER_NOTES`` (manifest ``sources[...].reader``)."""
    spec = SOURCES["cboe.spx_settlement"]
    (path,) = sorted(raw.glob(spec.raw_files))
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    cols = list(df.columns)
    if cols != ["date", "set_value", "event", "source_url"]:
        raise ValueError(f"{path.name}: unexpected columns {cols}")
    dates = pd.to_datetime(df["date"], format="%Y-%m-%d")
    if not dates.is_monotonic_increasing or dates.duplicated().any():
        raise ValueError(f"{path.name}: dates must be strictly increasing")
    bad_event = sorted(set(df["event"]) - set(SPX_SET_EVENTS))
    if bad_event:
        raise ValueError(f"{path.name}: unexpected event labels {bad_event}")
    quarterly = df["event"].to_numpy() == "SPX_SET_QUARTERLY"
    is_q_month = dates.dt.month.isin(SPX_SET_QUARTERLY_MONTHS).to_numpy()
    if (quarterly != is_q_month).any():
        rows = df.loc[quarterly != is_q_month, "date"].tolist()
        raise ValueError(f"{path.name}: event label disagrees with the quarterly months (Mar/Jun/Sep/Dec) on {rows[:5]}")
    off_rule = [d.date().isoformat() for d in dates
                if sessions.third_friday_expiration(d.year, d.month) != d.date()]
    if off_rule:
        raise ValueError(f"{path.name}: dates off the third-Friday / preceding-business-day rule: {off_rule[:5]}")
    value = df["set_value"].astype("float64").to_numpy()
    if not (value > 0).all():
        raise ValueError(f"{path.name}: non-positive SET values")
    ev = dates.dt.tz_localize("UTC")
    avail = _local_time_on_date(dates, SPX_SET_AVAILABLE_ET, "America/New_York")
    out = _contract_frame(SPX_SET_INSTRUMENT, ev, avail, spec.name, np.arange(len(df)))
    for k in OHLC:
        out[k] = value
    out["event"] = pd.Series(df["event"].to_numpy(), dtype="string")
    out["_raw_file"] = path.relative_to(raw).as_posix()
    shifted = dates[dates.dt.day_of_week != 4]
    READER_NOTES[spec.name] = {
        "file": out["_raw_file"].iloc[0], "rows": int(len(df)),
        "quarterly_rows": int(quarterly.sum()), "monthly_rows": int((~quarterly).sum()),
        "first_date": dates.iloc[0].date().isoformat(), "last_date": dates.iloc[-1].date().isoformat(),
        "holiday_shifted_dates": [d.date().isoformat() for d in shifted],
        "close_only": True, "flat_rows": int(len(df)),
        "rule": ("one row per expiration date = third Friday or the preceding NYSE business day (validated); "
                 "quarterly rows (Mar/Jun/Sep/Dec) are on the ES final settlement dates and are the ES final "
                 "settlement prices; stored as flat rows open=high=low=close=SET, label in `event`; "
                 f"available_ts = expiration date {SPX_SET_AVAILABLE_ET} America/New_York (ASSUMED)"),
    }
    return out


OPTION_SOURCE = "databento.opra.spx_ohlcv_1d"
#: roots kept in options_daily: SPX (AM-settled at SPX.SET) and SPXW (PM-settled at the SPX close)
OPTION_ROOTS = ("SPX", "SPXW")
#: OSI raw symbol: root left-justified and space-padded to 6, expiry YYMMDD, C/P, strike x 1000 (8 digits)
OSI_RE = re.compile(r"^(?P<root>[A-Z0-9][A-Z0-9 ]{5})(?P<ymd>\d{6})(?P<cp>[CP])(?P<strike>\d{8})$")


def strike_text(strike_milli: int) -> str:
    """OSI strike (x 1000) -> shortest decimal text: 5000000 -> '5000', 5002500 -> '5002.5', 12345 -> '12.345'."""
    whole, frac = divmod(int(strike_milli), 1000)
    return str(whole) if frac == 0 else f"{whole}.{frac:03d}".rstrip("0")


def parse_osi(symbol: str) -> tuple[str, dt.date, str, int]:
    """``'SPXW  250620P05900000'`` -> ``('SPXW', date(2025, 6, 20), 'P', 5900000)`` (strike x 1000). Raises
    ``ValueError`` for anything that is not a well-formed OSI symbol (wrong length, bad date, lower case...)."""
    m = OSI_RE.match(symbol)
    if m is None:
        raise ValueError(f"not an OSI option symbol: {symbol!r}")
    root = m["root"].rstrip(" ")
    if " " in root:
        raise ValueError(f"OSI root with an inner space: {symbol!r}")
    ymd = m["ymd"]
    expiry = dt.date(2000 + int(ymd[:2]), int(ymd[2:4]), int(ymd[4:]))
    return root, expiry, m["cp"], int(m["strike"])


def option_instrument_id(root: str, expiry: dt.date, cp: str, strike_milli: int) -> str:
    """Canonical id ``SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>`` (shared contract with the engine and the judge)."""
    return f"{OPTION_PREFIX}{root}.{expiry.isoformat()}.{cp}.{strike_text(strike_milli)}"


def osi_to_instrument_id(symbol: str) -> str:
    return option_instrument_id(*parse_osi(symbol))


def _spx_set_dates(raw: Path) -> list[dt.date]:
    """Expiration dates of the SPX.SET file (both labels), for the coverage note only (no rows are built)."""
    hits = sorted(raw.glob(SOURCES["cboe.spx_settlement"].raw_files))
    if len(hits) != 1:
        return []
    return [dt.date.fromisoformat(x) for x in pd.read_csv(hits[0], dtype=str, keep_default_na=False)["date"]]


def option_expiry_coverage(expiries_by_root: dict[str, set[dt.date]], set_dates: Iterable[dt.date],
                           first: dt.date, last: dt.date) -> dict[str, object]:
    """Every SPX.SET expiration date in [first, last] must have SPX-root contracts expiring that day; also lists
    the SPX-root expiries in [first, last] that have no SET row and the ones off the third-Friday rule."""
    spx = expiries_by_root.get("SPX", set())
    window = sorted(d for d in set_dates if first <= d <= last)
    missing = [d.isoformat() for d in window if d not in spx]
    no_set = sorted(d.isoformat() for d in spx if first <= d <= last and d not in set(window))
    cal_end = pd.Timestamp(sessions._CAL_END).date()  # third_friday_expiration needs the NYSE session calendar
    off_rule = sorted(d.isoformat() for d in spx if d <= cal_end and sessions.third_friday_expiration(d.year, d.month) != d)
    beyond = sorted(d.isoformat() for d in spx if d > cal_end)
    return {
        "window": [first.isoformat(), last.isoformat()],
        "set_dates_in_window": len(window), "set_dates_with_spx_contracts": len(window) - len(missing),
        "set_dates_missing_contracts": missing,
        "spx_expiries_in_window_without_set_row": no_set,
        "spx_expiries_off_third_friday_rule": off_rule,
        "spx_expiries_beyond_session_calendar_not_checked": beyond,
        "rule": ("every SPX.SET expiration date (monthly and quarterly labels) inside the options data window must "
                 "have option_root SPX contracts expiring that day, so the engine can settle them at SPX.SET"),
    }


def read_opra_spx_daily(raw: Path) -> pd.DataFrame:
    """Databento OPRA SPX.OPT OHLCV-1d -> ``options_daily`` rows ``SPXO.<root>.<expiry>.<C|P>.<strike>``.

    Rows are keyed on the OSI ``symbol`` (OPRA ``instrument_id`` is re-assigned daily and is ignored). Rows with
    a null symbol (no DBN mapping) are dropped and counted; roots other than SPX/SPXW are dropped and listed;
    a malformed symbol, a duplicate (contract, day), a non-midnight ts_event or a row after its contract's
    expiry refuses the build. ``source_seq`` = row ordinal in the raw file."""
    spec = SOURCES[OPTION_SOURCE]
    tbl = read_databento(raw, spec.raw_files, ["ts_event", "publisher_id", "symbol", "open", "high", "low", "close", "volume"])
    n_raw = tbl.num_rows
    sym_col = tbl.column("symbol")
    has_sym = pc.invert(pc.is_null(sym_col)).to_numpy(zero_copy_only=False).astype(bool)
    null_rows = tbl.filter(pa.array(~has_sym)).select(["ts_event", "publisher_id"]).to_pylist()
    uniq = pc.unique(sym_col.filter(pa.array(has_sym))).to_pylist()
    parsed = {u: parse_osi(u) for u in uniq}
    roots = pd.Series([v[0] for v in parsed.values()]).value_counts().sort_index()
    sym_np = sym_col.to_numpy(zero_copy_only=False)
    root_of = {u: v[0] for u, v in parsed.items()}
    row_root = np.array([root_of.get(x) if x is not None else None for x in sym_np], dtype=object)
    keep = has_sym & np.isin(row_root, OPTION_ROOTS)
    rows_other_root = int((has_sym & ~keep).sum())
    seq = np.flatnonzero(keep)
    t = tbl.filter(pa.array(keep))
    del tbl
    ev = _floor_us(t.column("ts_event").to_pandas())
    if (ev != ev.dt.normalize()).any():
        raise ValueError("opra ohlcv_1d: ts_event is not a UTC midnight")
    syms = t.column("symbol").to_pandas().astype(object)
    kept_syms = sorted(set(syms))
    iid_of = {u: option_instrument_id(*parsed[u]) for u in kept_syms}
    if len(set(iid_of.values())) != len(iid_of):
        raise ValueError("opra ohlcv_1d: two OSI symbols map to one instrument id")
    inst = syms.map(iid_of).astype("string")
    if pd.DataFrame({"i": inst.to_numpy(), "e": ev.to_numpy()}).duplicated().any():
        raise ValueError("opra ohlcv_1d: duplicate (contract, UTC date) rows")
    expiry = pd.to_datetime(syms.map(lambda u: parsed[u][1]))
    day = ev.dt.tz_convert(None).dt.normalize()
    dte = (expiry.to_numpy() - day.to_numpy()).astype("timedelta64[D]").astype(np.int64)
    if (dte < 0).any():
        raise ValueError(f"opra ohlcv_1d: {int((dte < 0).sum())} rows dated after their contract's expiry")
    out = _contract_frame(inst, ev, ev + pd.Timedelta(days=1, seconds=1), spec.name, seq)
    for c in OHLC:
        out[c] = t.column(c).to_numpy()
    out["volume"] = t.column("volume").cast(pa.int64()).to_numpy()
    out["option_root"] = pd.Series(syms.map(lambda u: parsed[u][0]).to_numpy(), dtype="string")
    out["expiry_date"] = pd.Series(expiry.dt.date.to_numpy(), dtype=object)
    out["cp_flag"] = pd.Series(syms.map(lambda u: parsed[u][2]).to_numpy(), dtype="string")
    out["strike"] = syms.map(lambda u: parsed[u][3] / 1000.0).to_numpy(dtype="float64")
    out["days_to_expiry"] = dte.astype(np.int32)
    by_root: dict[str, set[dt.date]] = {}
    for u in kept_syms:
        by_root.setdefault(parsed[u][0], set()).add(parsed[u][1])
    first, last = day.min().date(), day.max().date()
    pub = pd.Series(t.column("publisher_id").to_numpy()).value_counts().sort_index()
    READER_NOTES[spec.name] = {
        "rows_raw": int(n_raw), "rows_kept": int(len(out)),
        "rows_null_symbol_dropped": int((~has_sym).sum()),
        "null_symbol_rows": [{"utc_date": str(r["ts_event"].date()), "publisher_id": int(r["publisher_id"])} for r in null_rows],
        "rows_other_root_dropped": rows_other_root,
        "symbols_by_root": {str(k): int(v) for k, v in roots.items()},
        "roots_dropped": sorted(str(r) for r in roots.index if r not in OPTION_ROOTS),
        "contracts": len(kept_syms),
        "contracts_by_root": {r: sum(1 for u in kept_syms if parsed[u][0] == r) for r in OPTION_ROOTS},
        "expiries_by_root": {r: len(by_root.get(r, ())) for r in OPTION_ROOTS},
        "expiry_range": [min(min(v) for v in by_root.values()).isoformat(), max(max(v) for v in by_root.values()).isoformat()] if by_root else [],
        "date_range": [first.isoformat(), last.isoformat()],
        "publisher_ids_kept": {str(k): int(v) for k, v in pub.items()},
        "rows_on_expiry_date": int((dte == 0).sum()),
        "expiration_coverage": option_expiry_coverage(by_root, _spx_set_dates(raw), first, last),
        "symbol_rule": ("OSI raw symbol: root = first 6 chars right-stripped (kept: SPX, SPXW; others dropped and "
                        "listed), expiry 20YYMMDD, C/P, strike = last 8 digits / 1000; instrument_id = "
                        "SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike as shortest decimal>; vendor instrument_id ignored"),
        "partitioning": "options_daily/series=<root>.<YYYY-MM of expiry>/year=<YYYY of event_time>/part-NNNNNN.parquet",
    }
    return out


# --------------------------------------------------------------------------------------
# OPRA SPX cbbo-1m quotes (INFRA-A-000012): options_quotes_1m + options_quotes_marks
# --------------------------------------------------------------------------------------

QUOTE_SOURCE = "databento.opra.spx_cbbo_1m"
QUOTE_TABLE = "options_quotes_1m"
MARKS_TABLE = "options_quotes_marks"
#: roots kept in the quote tables (the purchase is SPX.OPT, AM-settled monthlies; any other root is dropped and listed)
QUOTE_ROOTS = ("SPX",)
#: ASSUMED capture/dissemination lag of the consolidated NBBO sample (A13)
QUOTE_AVAILABLE_LAG_US = 1_000_000
#: New York sample minute -> options_quotes_marks.sample
#: options_quotes_marks windows (contract amendment 2026-11-13, the 2025 vendor sampling change): open = the FIRST
#: sample of the (contract, day) with New York time in [09:31, 09:35], close = the LAST one in [16:00, 16:15]
MARK_WINDOWS = {"open": ("09:31", "09:35"), "close": ("16:00", "16:15")}
#: the regular grid (405 samples 09:31 .. 16:15 ET, 2020-01-17 .. 2025-01-21); rows outside it are kept and counted
QUOTE_FIRST_SAMPLE_ET, QUOTE_LAST_SAMPLE_ET = "09:31", "16:15"
#: every sample must lie inside this New York window (08:01 pre-open snapshots and rows to 17:00 ET from 2025-02-21)
QUOTE_WINDOW_ET = ("08:00", "17:01")
#: rows per raw batch (the raw file is read in batches; the whole file never sits in memory)
QUOTE_BATCH_ROWS = 1 << 20
#: a source whose rows go to a second table when a column is non-null (Store.append routing): the marks rows carry
#: the same source string and source_seq (raw row ordinal) as the options_quotes_1m row they copy
SOURCE_ALT_TABLES: dict[str, tuple[str, str]] = {QUOTE_SOURCE: (MARKS_TABLE, "sample")}
#: quote quarantine reasons, first match wins (A6); bid 0 with ask > 0 is a legitimate no-bid quote and stays
QUOTE_QUARANTINE_RULE = ("both sides missing (empty_book), ask missing (null_ask), ask <= 0 (nonpositive_ask), bid < 0 "
                         "(negative_bid), bid > ask (crossed_quote); bid = 0 with ask > 0 is a no-bid quote and is kept; "
                         "a missing bid with ask > 0 (the 2025 vendor encoding of no bid) is stored as bid = 0, bid_size 0 "
                         "and kept (coordinator ruling 2026-11-13, counted per day as no_bid_from_nan)")
_SPILL_SCHEMA = pa.schema([
    ("iid", pa.string()), ("ev", pa.int64()), ("day", pa.int32()), ("bid", pa.float64()), ("ask", pa.float64()),
    ("bid_size", pa.int32()), ("ask_size", pa.int32()), ("last_price", pa.float64()), ("last_size", pa.int32()),
    ("seq", pa.int64()),
])
_EPOCH = dt.date(1970, 1, 1)
#: options_quotes_1m files: the four minute-spaced timestamp columns and the raw row ordinal are DELTA_BINARY_PACKED
#: (24.5 -> 2.6 bytes per row measured on the sample: dictionary + plain stored ~4.6 bytes per timestamp)
_QUOTE_DELTA_COLUMNS = ("event_time", "available_ts", "valid_from", "knowledge_from", "source_seq")
QUOTE_PARQUET_KW = dict(
    PARQUET_KW,
    use_dictionary=[c for c in TABLES[QUOTE_TABLE].schema.names if c not in _QUOTE_DELTA_COLUMNS],
    column_encoding={c: "DELTA_BINARY_PACKED" for c in _QUOTE_DELTA_COLUMNS},
)


def quote_reasons(bid: np.ndarray, ask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per row: (first violated quote rule as an object array with ``None`` = valid, bool mask of violations)."""
    out = np.full(len(bid), None, dtype=object)
    with np.errstate(invalid="ignore"):
        conds = [
            ("empty_book", np.isnan(bid) & np.isnan(ask)),
            ("null_ask", np.isnan(ask)),
            ("nonpositive_ask", ask <= 0),
            ("negative_bid", bid < 0),
            ("crossed_quote", bid > ask),
        ]
    bad = np.zeros(len(bid), dtype=bool)
    for name, mask in reversed(conds):
        out[mask] = name
        bad |= mask
    return out, bad


def _pick_marks(t: pa.Table, codes: np.ndarray, first: bool) -> pa.Table:
    """Rows of ``t`` (spill columns; ``codes`` = an int per contract) reduced to one per (contract, day): the earliest
    sample (``first``) or the latest."""
    day = t.column("day").to_numpy().astype(np.int64)
    ev = t.column("ev").to_numpy()
    order = np.lexsort((ev if first else -ev, day, codes))
    key = (codes[order] << 32) | day[order]
    keep = np.r_[True, key[1:] != key[:-1]]
    return t.take(pa.array(order[keep]))


def cycle_days(set_dates: Iterable[dt.date], first: dt.date, last: dt.date) -> list[tuple[dt.date, dt.date]]:
    """(SPX.SET expiration date, next NYSE trading day) for every SET date in [first, last] (the purchased cycle days)."""
    nyse = sorted(sessions._sessions_set("XNYS"))
    out = []
    for d in sorted(set(set_dates)):
        if first <= d <= last:
            i = int(np.searchsorted(np.array(nyse, dtype="datetime64[D]"), np.datetime64(d, "D"), side="right"))
            out.append((d, nyse[i]))
    return out


def _quote_batches(raw: Path, columns: list[str]) -> tuple[Path, Iterator[pa.RecordBatch]]:
    spec = SOURCES[QUOTE_SOURCE]
    hits = source_files(raw, spec.raw_files)
    if len(hits) != 1:
        raise FileNotFoundError(f"{spec.raw_files}: neither the parquet nor the {DBN_SUFFIX} original is under {raw} (found {hits})")
    (path,) = hits
    if path.suffix == ".parquet":
        return path, pq.ParquetFile(path).iter_batches(batch_size=QUOTE_BATCH_ROWS, columns=columns)
    tbl = read_databento(raw, spec.raw_files, columns)  # lockbox .dbn.zst original: decoded whole (judge side)
    return path, iter(tbl.to_batches(max_chunksize=QUOTE_BATCH_ROWS))


def _arr(x: np.ndarray, typ: pa.DataType, mask: np.ndarray | None = None) -> pa.Array:
    return pa.array(x, type=typ, mask=mask) if mask is not None and mask.any() else pa.array(x, type=typ)


def _quote_rows_table(iid: str, opt: tuple[str, dt.date, str, int], t: pa.Table, table: str,
                      sample: pa.Array | None = None) -> pa.Table:
    """Canonical arrow table of one contract's quote rows (spill columns ``t``, already in output order)."""
    n = t.num_rows
    ev = t.column("ev").combine_chunks()
    ev_ts = ev.cast(TS)
    av_ts = pc.add(ev, QUOTE_AVAILABLE_LAG_US).cast(TS)
    far = pa.repeat(pa.scalar(FAR_FUTURE.value // 1000, pa.int64()), n).cast(TS)
    root, expiry, cp, strike_milli = opt
    exp_days = (expiry - _EPOCH).days
    dte = pc.subtract(pa.scalar(exp_days, pa.int32()), t.column("day").combine_chunks())
    cols: dict[str, pa.Array] = {
        "instrument_id": pa.repeat(pa.scalar(iid, pa.string()), n),
        "event_time": ev_ts, "available_ts": av_ts, "valid_from": ev_ts, "valid_to": far,
        "knowledge_from": av_ts, "knowledge_to": far,
        "source": pa.repeat(pa.scalar(QUOTE_SOURCE, pa.string()), n),
        "source_seq": t.column("seq").combine_chunks(),
        **{c: t.column(c).combine_chunks() for c in ("bid", "ask", "bid_size", "ask_size", "last_price", "last_size")},
        "option_root": pa.repeat(pa.scalar(root, pa.string()), n),
        "expiry_date": pa.repeat(pa.scalar(expiry, pa.date32()), n),
        "cp_flag": pa.repeat(pa.scalar(cp, pa.string()), n),
        "strike": pa.repeat(pa.scalar(strike_milli / 1000.0, pa.float64()), n),
        "days_to_expiry": dte.cast(pa.int32()),
    }
    if sample is not None:
        cols["sample"] = sample
    schema = TABLES[table].schema
    return pa.Table.from_arrays([cols[f.name] if f.name in cols else pa.nulls(n, f.type) for f in schema], schema=schema)


def build_opra_quotes(raw: Path, build: Path, scratch: Path, quarantined: list[pd.DataFrame]) -> pd.DataFrame:
    """Databento OPRA SPX.OPT cbbo-1m -> ``options_quotes_1m`` (written straight into ``build``, one file per
    (contract, year)) and the ``options_quotes_marks`` frame (returned; the caller writes it as a series table).

    Bounded memory: pass 1 streams the raw file in batches of QUOTE_BATCH_ROWS, parses the OSI symbol per distinct
    symbol (the existing parser; vendor instrument_id ignored), drops null symbols and other roots (counted), applies
    the cutoff and the quote quarantine, keeps the 09:31 / 16:15 ET samples for the marks table and spills the
    canonical rows to ``scratch`` (one parquet per (series, C/P) bucket). Pass 2 reads one bucket at a time, orders it
    by (contract, event_time, source_seq), refuses a duplicate (contract, sample minute) and writes the per-contract
    files. ``source_seq`` = row ordinal in the raw file (shared by a marks row and the 1m row it copies)."""
    spec = SOURCES[QUOTE_SOURCE]
    cols = ["ts_recv", "publisher_id", "symbol", "bid_px", "ask_px", "bid_sz", "ask_sz", "last_px", "last_sz"]
    path, batches = _quote_batches(raw, cols)
    rel = path.relative_to(raw).as_posix()
    scratch.mkdir(parents=True, exist_ok=True)
    parsed: dict[str, tuple[str, dt.date, str, int]] = {}
    iid_of: dict[str, str] = {}
    opt_of_iid: dict[str, tuple[str, dt.date, str, int]] = {}
    writers: dict[str, pq.ParquetWriter] = {}
    marks: list[pa.Table] = []
    pairs: set[tuple[str, int]] = set()
    n_raw = n_null_sym = n_cut = 0
    other_roots: dict[str, int] = {}
    publishers: dict[int, int] = {}
    per_day: dict[int, dict[str, object]] = {}
    off_minute = outside = 0
    q_reasons: dict[str, int] = {}
    cutoff_us = int(_ACTIVE_CUTOFF.value // 1000)
    offset = 0
    for batch in batches:
        n = batch.num_rows
        seq = np.arange(offset, offset + n, dtype=np.int64)
        offset += n
        n_raw += n
        enc = pc.dictionary_encode(batch.column("symbol"))
        dvals = [str(x) for x in enc.dictionary.to_pylist()]
        for u in dvals:
            if u not in parsed:
                parsed[u] = parse_osi(u)  # malformed symbol -> ValueError: the build is refused
                if parsed[u][0] in QUOTE_ROOTS:
                    iid_of[u] = option_instrument_id(*parsed[u])
                    if opt_of_iid.setdefault(iid_of[u], parsed[u]) != parsed[u]:
                        raise ValueError(f"opra cbbo_1m: two OSI symbols map to {iid_of[u]}")
        codes = enc.indices.fill_null(-1).to_numpy().astype(np.int64)
        has = codes >= 0
        n_null_sym += int((~has).sum())
        root_ok = np.array([parsed[u][0] in QUOTE_ROOTS for u in dvals] + [False], dtype=bool)
        keep = has & root_ok[codes]
        for c, k in zip(*np.unique(codes[has & ~keep], return_counts=True)):
            r = parsed[dvals[int(c)]][0]
            other_roots[r] = other_roots.get(r, 0) + int(k)
        ts = batch.column("ts_recv")
        if ts.null_count:
            raise ValueError("opra cbbo_1m: null ts_recv")
        ns = ts.cast(pa.int64()).to_numpy()
        ev = ns // 1000
        off_minute += int((ns % 60_000_000_000 != 0).sum())
        late = keep & (ev > cutoff_us)
        if late.any():
            if not _LOCKBOX_MODE:
                raise ValueError(f"opra cbbo_1m: {int(late.sum())} rows after the public cutoff {CUTOFF}")
            n_cut += int(late.sum())
            keep &= ~late
        uq, inv = np.unique(ev, return_inverse=True)
        local = pd.to_datetime(uq, unit="us", utc=True).tz_convert(sessions.ET)
        hhmm = np.asarray(local.strftime("%H:%M"), dtype=object)
        uday = ((local.tz_localize(None).normalize() - pd.Timestamp(_EPOCH)) // pd.Timedelta(days=1)).to_numpy().astype(np.int32)
        day = uday[inv]
        in_window = (hhmm >= QUOTE_FIRST_SAMPLE_ET) & (hhmm <= QUOTE_LAST_SAMPLE_ET)
        outside += int((keep & ~in_window[inv]).sum())
        bad_time = keep & ~((hhmm >= QUOTE_WINDOW_ET[0]) & (hhmm <= QUOTE_WINDOW_ET[1]))[inv]
        if bad_time.any():
            raise ValueError(f"opra cbbo_1m: {int(bad_time.sum())} samples outside {QUOTE_WINDOW_ET} New York time")
        for p, k in zip(*np.unique(batch.column("publisher_id").to_numpy()[keep], return_counts=True)):
            publishers[int(p)] = publishers.get(int(p), 0) + int(k)
        bid = batch.column("bid_px").to_numpy(zero_copy_only=False).astype(np.float64)
        ask = batch.column("ask_px").to_numpy(zero_copy_only=False).astype(np.float64)
        raw_bid = bid
        with np.errstate(invalid="ignore"):
            nan_bid = np.isnan(bid) & (ask > 0)   # 2025 vendor encoding of "no bid": stored as bid 0 (ruling)
        if nan_bid.any():
            bid = np.where(nan_bid, 0.0, bid)
        bid_sz = batch.column("bid_sz").to_numpy().astype(np.int32)
        bid_sz = np.where(nan_bid, 0, bid_sz).astype(np.int32)
        reasons, bad = quote_reasons(bid, ask)
        bad &= keep
        good = keep & ~bad
        # per-day stats (raw rows of kept roots, before quarantine)
        for d in np.unique(day[keep]):
            m = keep & (day == d)
            st = per_day.setdefault(int(d), {"rows": 0, "minutes": set(), "quarantined": 0, "no_bid": 0, "locked": 0,
                                             "no_bid_from_nan": 0})
            st["rows"] += int(m.sum())
            st["minutes"] |= set(hhmm[np.unique(inv[m])])
            st["quarantined"] += int((m & bad).sum())
            g = m & good
            st["no_bid"] += int(((bid == 0) & g).sum())
            st["locked"] += int(((bid == ask) & g).sum())
            st["no_bid_from_nan"] += int((nan_bid & g).sum())
        if bad.any():
            for r, k in zip(*np.unique(reasons[bad].astype(str), return_counts=True)):
                q_reasons[str(r)] = q_reasons.get(str(r), 0) + int(k)
            bi = np.flatnonzero(bad)
            iids = pd.Series([iid_of[dvals[int(c)]] for c in codes[bi]], dtype="string")
            evs = pd.Series(pd.to_datetime(ev[bi], unit="us", utc=True))
            q = _contract_frame(iids, evs, evs + pd.Timedelta(microseconds=QUOTE_AVAILABLE_LAG_US), QUOTE_SOURCE, seq[bi])
            q["table"] = QUOTE_TABLE
            q["bid"], q["ask"] = raw_bid[bi], ask[bi]
            q["reason"] = reasons[bi]
            q["salvaged"] = False
            q["raw_row_ref"] = [f"{rel}#row={int(s)}" for s in seq[bi]]
            quarantined.append(q)
        gi = np.flatnonzero(good)
        if not len(gi):
            continue
        gcodes = codes[gi]
        dict_iids = pa.array([iid_of.get(u, "") for u in dvals], pa.string())
        last = batch.column("last_px").to_numpy(zero_copy_only=False).astype(np.float64)[gi]
        spill = pa.table({
            "iid": dict_iids.take(pa.array(gcodes)), "ev": pa.array(ev[gi], pa.int64()), "day": pa.array(day[gi], pa.int32()),
            "bid": pa.array(bid[gi], pa.float64()), "ask": pa.array(ask[gi], pa.float64()),
            "bid_size": pa.array(bid_sz[gi], pa.int32()),
            "ask_size": pa.array(batch.column("ask_sz").to_numpy()[gi].astype(np.int32), pa.int32()),
            "last_price": _arr(last, pa.float64(), np.isnan(last)),
            "last_size": pa.array(batch.column("last_sz").to_numpy()[gi].astype(np.int32), pa.int32()),
            "seq": pa.array(seq[gi], pa.int64()),
        }, schema=_SPILL_SCHEMA)
        for cd in np.unique((gcodes << 32) | day[gi].astype(np.int64)).tolist():
            pairs.add((iid_of[dvals[cd >> 32]], cd & 0xFFFFFFFF))
        # marks: first sample in the open window / last in the close window, reduced inside the batch already
        for lab, (lo, hi) in MARK_WINDOWS.items():
            mk = ((hhmm >= lo) & (hhmm <= hi))[inv[gi]]
            if mk.any():
                cand = spill.filter(pa.array(mk))
                cand = _pick_marks(cand, gcodes[mk], first=lab == "open")
                marks.append(cand.append_column("sample", pa.repeat(pa.scalar(lab, pa.string()), cand.num_rows)))
        # spill per (series, C/P) bucket
        bucket_of_code = np.array([f"{option_series(iid_of[u])}.{parsed[u][2]}" if u in iid_of else "" for u in dvals], dtype=object)
        bk = bucket_of_code[gcodes]
        for b in sorted(set(bk.tolist())):
            sub = spill.filter(pa.array(bk == b))
            w = writers.get(b)
            if w is None:
                w = writers[b] = pq.ParquetWriter(scratch / f"{b}.parquet", _SPILL_SCHEMA, compression="zstd", compression_level=1)
            w.write_table(sub)
        print(f"    cbbo pass 1: {n_raw:,} rows read", file=sys.stderr)
    for w in writers.values():
        w.close()
    # pass 2: one bucket at a time -> per-contract files
    n_rows = n_files = 0
    rows_per_year: dict[int, int] = {}
    for b in sorted(writers):
        t = pq.read_table(scratch / f"{b}.parquet")
        order = pc.sort_indices(t, sort_keys=[("iid", "ascending"), ("ev", "ascending"), ("seq", "ascending")])
        t = t.take(order)
        del order
        enc = pc.dictionary_encode(t.column("iid").combine_chunks())
        names = [str(x) for x in enc.dictionary.to_pylist()]
        code = enc.indices.to_numpy().astype(np.int64)
        evn = t.column("ev").to_numpy()
        if len(evn) > 1 and ((code[1:] == code[:-1]) & (evn[1:] == evn[:-1])).any():
            k = int(np.flatnonzero((code[1:] == code[:-1]) & (evn[1:] == evn[:-1]))[0])
            raise ValueError(f"opra cbbo_1m: duplicate (contract, sample minute) rows: {names[code[k]]} at {pd.Timestamp(int(evn[k]), unit='us', tz='UTC')}")
        year = evn.astype("datetime64[us]").astype("datetime64[Y]").astype(np.int64) + 1970
        change = np.ones(len(evn), dtype=bool)
        change[1:] = (code[1:] != code[:-1]) | (year[1:] != year[:-1])
        starts = np.flatnonzero(change)
        ends = np.append(starts[1:], len(evn))
        for s, e in zip(starts.tolist(), ends.tolist()):
            iid, y = names[code[s]], int(year[s])
            opt = opt_of_iid[iid]
            if (opt[1] - _EPOCH).days < int(t.column("day")[e - 1].as_py()):
                raise ValueError(f"opra cbbo_1m: {iid} quoted after its expiry")
            out = _quote_rows_table(iid, opt, t.slice(s, e - s), QUOTE_TABLE)
            d = partition_dir(build, QUOTE_TABLE, iid, y)
            d.mkdir(parents=True, exist_ok=True)
            fp = d / "part-000000.parquet"
            pq.write_table(out, fp, **QUOTE_PARQUET_KW)
            os.chmod(fp, 0o444)
            n_rows += e - s
            n_files += 1
            rows_per_year[y] = rows_per_year.get(y, 0) + e - s
        del t, enc, code, evn
        (scratch / f"{b}.parquet").unlink()
        print(f"    cbbo pass 2: bucket {b}: {n_files:,} files, {n_rows:,} rows so far", file=sys.stderr)
    # marks frame: reduce the per-batch picks across batches (a day spans several batches)
    mt = pa.concat_tables(marks) if marks else _SPILL_SCHEMA.append(pa.field("sample", pa.string())).empty_table()
    del marks
    if mt.num_rows:
        red = []
        for lab in MARK_WINDOWS:
            sub = mt.filter(pc.equal(mt.column("sample"), lab))
            ids = pc.dictionary_encode(sub.column("iid").combine_chunks()).indices.to_numpy().astype(np.int64)
            red.append(_pick_marks(sub, ids, first=lab == "open"))
        mt = pa.concat_tables(red)
    mt = mt.take(pc.sort_indices(mt, sort_keys=[("iid", "ascending"), ("ev", "ascending"), ("seq", "ascending")]))
    parts = []
    if mt.num_rows:
        enc = pc.dictionary_encode(mt.column("iid").combine_chunks())
        names = [str(x) for x in enc.dictionary.to_pylist()]
        code = enc.indices.to_numpy().astype(np.int64)
        starts = np.flatnonzero(np.r_[True, code[1:] != code[:-1]])
        ends = np.append(starts[1:], len(code))
        for s, e in zip(starts.tolist(), ends.tolist()):
            sl = mt.slice(s, e - s)
            parts.append(_quote_rows_table(names[code[s]], opt_of_iid[names[code[s]]], sl, MARKS_TABLE,
                                           sample=sl.column("sample").combine_chunks()))
    marks_tbl = pa.concat_tables(parts) if parts else TABLES[MARKS_TABLE].schema.empty_table()
    marks_df = marks_tbl.drop_columns(["supersedes_seq"]).to_pandas(
        types_mapper=lambda t: pd.StringDtype() if pa.types.is_string(t) else None)
    del marks_tbl, parts, mt
    days = sorted(per_day)
    both_by_day: dict[int, int] = {}
    if len(marks_df):
        mday = ((marks_df["event_time"].dt.tz_convert(sessions.ET).dt.tz_localize(None).dt.normalize()
                 - pd.Timestamp(_EPOCH)) // pd.Timedelta(days=1)).to_numpy()
        per = pd.DataFrame({"i": marks_df["instrument_id"].astype(str).to_numpy(), "d": mday}).groupby(["i", "d"]).size()
        for d, k in per[per == 2].groupby(level="d").size().items():
            both_by_day[int(d)] = int(k)
    contracts_by_day: dict[int, int] = {}
    for _, d in pairs:
        contracts_by_day[d] = contracts_by_day.get(d, 0) + 1
    ms = marks_df["sample"].astype(str)
    day_list = [(_EPOCH + dt.timedelta(days=d)).isoformat() for d in days]
    first, last = (dt.date.fromisoformat(day_list[0]), dt.date.fromisoformat(day_list[-1])) if day_list else (None, None)
    if n_cut:
        ROWS_DROPPED_AFTER_CUTOFF["build_opra_quotes"] = ROWS_DROPPED_AFTER_CUTOFF.get("build_opra_quotes", 0) + n_cut
    QUOTE_NOTES.update({
        "pairs": pairs, "days": [_EPOCH + dt.timedelta(days=d) for d in days],
    })
    READER_NOTES[QUOTE_SOURCE] = {
        "raw_file": rel,
        "rows_raw": int(n_raw), "rows_null_symbol_dropped": int(n_null_sym),
        "rows_other_root_dropped": int(sum(other_roots.values())), "roots_dropped": dict(sorted(other_roots.items())),
        "rows_after_cutoff_dropped": int(n_cut),
        "rows_quarantined": int(sum(q_reasons.values())), "quarantine_by_reason": dict(sorted(q_reasons.items())),
        "quarantine_rule": QUOTE_QUARANTINE_RULE,
        "tables": {
            QUOTE_TABLE: {"rows": int(n_rows), "files": int(n_files), "contracts": len({i for i, _ in pairs}),
                          "rows_by_year": {str(k): int(v) for k, v in sorted(rows_per_year.items())},
                          "partitioning": f"{QUOTE_TABLE}/instrument=<contract>/year=<YYYY of event_time>/part-NNNNNN.parquet"},
            MARKS_TABLE: {"rows": int(len(marks_df)), "open": int((ms == "open").sum()), "close": int((ms == "close").sum()),
                          "contracts": int(marks_df["instrument_id"].nunique()),
                          "windows_et": {k: list(v) for k, v in MARK_WINDOWS.items()},
                          "rule": ("open = the first sample of the (contract, New York day) with time in [09:31, 09:35] "
                                   "ET, close = the last one in [16:00, 16:15] ET (contract amendment 2026-11-13); a "
                                   "contract-day lacking one of them has only the other"),
                          "partitioning": f"{MARKS_TABLE}/series=<root>.<YYYY-MM of expiry>/year=<YYYY>/part-NNNNNN.parquet"},
        },
        "days_purchased": day_list,
        "n_days_purchased": len(day_list),
        "days_semantics": ("only the dates in days_purchased were bought; a date absent from this list has NO quote data "
                           "(not an empty book): the engine falls back to its daily proxy there, the judge must not "
                           "expect quote rows"),
        "per_day": {(_EPOCH + dt.timedelta(days=d)).isoformat(): {
            "rows": int(per_day[d]["rows"]), "contracts": int(contracts_by_day.get(d, 0)),
            "sample_minutes": len(per_day[d]["minutes"]),
            "first_sample_et": min(per_day[d]["minutes"]), "last_sample_et": max(per_day[d]["minutes"]),
            "quarantined": int(per_day[d]["quarantined"]), "no_bid": int(per_day[d]["no_bid"]),
            "locked": int(per_day[d]["locked"]), "no_bid_from_nan": int(per_day[d]["no_bid_from_nan"]),
            "marks_both_share": (both_by_day.get(d, 0) / contracts_by_day[d]) if contracts_by_day.get(d) else None,
            "marks_open": int(((marks_df["sample"].astype(str) == "open") & (mday == d)).sum()) if len(marks_df) else 0,
            "marks_close": int(((marks_df["sample"].astype(str) == "close") & (mday == d)).sum()) if len(marks_df) else 0,
            } for d in days},
        "rows_no_bid_from_nan": int(sum(int(v["no_bid_from_nan"]) for v in per_day.values())),
        "rows_off_minute_boundary": int(off_minute), "rows_outside_0931_1615_et": int(outside),
        "sample_window_et": list(QUOTE_WINDOW_ET),
        "regular_grid_days": [(_EPOCH + dt.timedelta(days=d)).isoformat() for d in days
                              if len(per_day[d]["minutes"]) == 405 and min(per_day[d]["minutes"]) == QUOTE_FIRST_SAMPLE_ET
                              and max(per_day[d]["minutes"]) == QUOTE_LAST_SAMPLE_ET],
        "publisher_ids_kept": {str(k): int(v) for k, v in sorted(publishers.items())},
        "date_range": [day_list[0], day_list[-1]] if day_list else [],
        "symbol_rule": ("OSI raw symbol parsed with ingest.parse_osi (as options_daily); kept root: SPX; instrument_id = "
                        "SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>; vendor instrument_id ignored (OPRA re-assigns it daily)"),
        "availability": ("event_time = ts_recv (the sample minute, UTC); available_ts = event_time + 1 s (ASSUMED: OPRA "
                         "consolidated NBBO is a real-time feed, 1 s capture/dissemination lag); days_to_expiry = "
                         "expiry_date - the New York trade date of ts_recv"),
    }
    return marks_df


#: build-time state of the quote reader for the coverage note (contract-day pairs, purchased days)
QUOTE_NOTES: dict[str, object] = {}


def quote_coverage(build: Path, raw: Path) -> dict[str, object]:
    """Coverage of the purchased quote days: (1) every (SPX.SET expiration date, next trading day) pair inside the
    options window has quote rows; (2) every options_daily root-SPX contract alive on a purchased day has quote rows
    that day, for two meanings of alive (traded that day = an options_daily row; listed = first options_daily row
    <= day <= expiry)."""
    pairs: set[tuple[str, int]] = QUOTE_NOTES.get("pairs", set())  # type: ignore[assignment]
    days: list[dt.date] = QUOTE_NOTES.get("days", [])  # type: ignore[assignment]
    files = sorted((build / "options_daily").rglob("*.parquet"))
    od = pa.concat_tables([pq.read_table(f, columns=["instrument_id", "event_time", "option_root", "expiry_date"]) for f in files]).to_pandas() if files else pd.DataFrame(columns=["instrument_id", "event_time", "option_root", "expiry_date"])
    od = od[od["option_root"].astype(str).isin(QUOTE_ROOTS)]
    win = (od["event_time"].min().date(), od["event_time"].max().date()) if len(od) else (None, None)
    out: dict[str, object] = {"options_window": [d.isoformat() for d in win] if win[0] else []}
    if win[0]:
        expected = cycle_days(_spx_set_dates(raw), *win)
        have = set(days)
        out["cycle_pairs_in_window"] = len(expected)
        out["cycle_pairs_with_quotes"] = sum(1 for a, b in expected if a in have and b in have)
        out["cycle_pairs_missing"] = [[a.isoformat(), b.isoformat()] for a, b in expected if a not in have or b not in have]
        exp_days = {d for p in expected for d in p}
        out["purchased_days_not_cycle_days"] = sorted(d.isoformat() for d in have - exp_days)
    pset = pairs
    dayset = {(d - _EPOCH).days for d in days}
    ev_day = ((od["event_time"].dt.tz_convert(None).dt.normalize() - pd.Timestamp(_EPOCH)) // pd.Timedelta(days=1)).astype(np.int64)
    traded = od.assign(day=ev_day.to_numpy())
    traded = traded[traded["day"].isin(dayset)]
    hit = np.array([(i, d) in pset for i, d in zip(traded["instrument_id"].astype(str), traded["day"])], dtype=bool)
    miss = traded.loc[~hit, ["instrument_id", "day"]]
    out["traded_contract_days"] = int(len(traded))
    out["traded_contract_days_with_quotes"] = int(hit.sum())
    out["traded_fraction"] = float(hit.mean()) if len(hit) else None
    out["traded_missing_examples"] = [[str(i), (_EPOCH + dt.timedelta(days=int(d))).isoformat()] for i, d in miss.head(20).itertuples(index=False)]
    first = od.groupby(od["instrument_id"].astype(str))["event_time"].min()
    exp = od.groupby(od["instrument_id"].astype(str))["expiry_date"].first()
    first_day = ((first.dt.tz_convert(None).dt.normalize() - pd.Timestamp(_EPOCH)) // pd.Timedelta(days=1)).astype(np.int64)
    exp_day = exp.map(lambda x: (x - _EPOCH).days).astype(np.int64)
    n_alive = n_alive_hit = 0
    alive_missing: list[list[str]] = []
    dl = np.array(sorted(dayset), dtype=np.int64)
    for iid, f0, x in zip(first_day.index, first_day.to_numpy(), exp_day.reindex(first_day.index).to_numpy()):
        ds = dl[(dl >= f0) & (dl < x)]  # AM-settled: no trading on the expiration date itself
        for d in ds.tolist():
            n_alive += 1
            if (iid, d) in pset:
                n_alive_hit += 1
            elif len(alive_missing) < 20:
                alive_missing.append([iid, (_EPOCH + dt.timedelta(days=d)).isoformat()])
    out["listed_contract_days"] = n_alive
    out["listed_contract_days_with_quotes"] = n_alive_hit
    out["listed_fraction"] = n_alive_hit / n_alive if n_alive else None
    out["listed_missing_examples"] = alive_missing
    out["rule"] = ("(1) every (SPX.SET expiration date, next NYSE trading day) pair inside the options_daily window has "
                   "quote rows; (2) every options_daily root-SPX contract with a trade on a purchased day (traded) and "
                   "every contract listed that day (first options_daily row <= day < expiry) has quote rows that day")
    return out


# --------------------------------------------------------------------------------------
# historicaldata.net end-of-day option chains (INFRA-A-000013): options_eod + rates_daily
# --------------------------------------------------------------------------------------

EOD_SOURCE = "historicaldata.options_eod"
EOD_TABLE = "options_eod"
RATES_SOURCE = "historicaldata.rates"
RATES_TABLE = "rates_daily"
#: the vendor's day_by_date directory (raw files <YYYY-MM-DD>_options.csv + manifest.json)
EOD_DIR = "historicaldata_net/options_eod_2022H2/day_by_date"
#: the 34 vendor columns, in the fixed order of README section 2 (anything else refuses the file)
EOD_COLUMNS = (
    "contract", "underlying", "expiration", "type", "strike", "style", "quote_date", "bid", "bid_size", "ask", "ask_size",
    "quote_time", "volume", "open_interest", "open", "high", "low", "close", "trade_vwap", "transactions",
    "multileg_volume", "active_minutes", "last_trade_date", "underlying_close", "settlement_time", "iv_bid", "iv_ask",
    "iv", "iv_flag", "delta", "gamma", "theta", "vega", "rho",
)
_EOD_STR = ("contract", "underlying", "expiration", "type", "style", "quote_date", "quote_time", "last_trade_date",
            "settlement_time")
_EOD_INT = ("bid_size", "ask_size", "volume", "open_interest", "transactions", "multileg_volume", "active_minutes", "iv_flag")
EOD_ARROW_TYPES = {c: (pa.string() if c in _EOD_STR else pa.int64() if c in _EOD_INT else pa.float64()) for c in EOD_COLUMNS}
#: value columns copied unchanged from the vendor row (blank -> null)
EOD_COPY = ("bid", "bid_size", "ask", "ask_size", "volume", "open_interest", "open", "high", "low", "close", "trade_vwap",
            "transactions", "multileg_volume", "active_minutes", "underlying_close", "settlement_time", "iv_bid", "iv_ask",
            "iv", "iv_flag", "delta", "gamma", "theta", "vega", "rho", "style")
#: SPX-index roots: instrument ids SPXO.<root>... (identical to options_daily); every other root gets EQUITY_OPTION_PREFIX
EOD_SPX_ROOTS = ("SPX", "SPXW")
#: vendor contract symbol (OSI without padding, README N1/N9): root, YYMMDD, C/P, strike x 1000 in 8 digits
EOD_CONTRACT_RE = r"^([A-Z0-9]{1,6})(\d{6})([CP])(\d{8})$"
#: source_seq = YYYYMMDD * EOD_SEQ_DAY + row ordinal in that day's file (unique per source and instrument)
EOD_SEQ_DAY = 10_000_000
#: manifest.json 'rates' tenor order (README section 6)
RATE_TENORS = (("1M", 1 / 12), ("3M", 0.25), ("1Y", 1.0), ("2Y", 2.0), ("5Y", 5.0), ("10Y", 10.0), ("30Y", 30.0))
RATES_PREFIX = "RATES.USD."
EOD_AVAILABLE_LAG = pd.Timedelta(days=1, seconds=1)
#: sessions (quote dates) per root written by build_options_eod; build_optionsdx leaves these (root, session) pairs to
#: the historicaldata.net rows (INFRA-A-000014 overlap rule)
EOD_SESSIONS_BY_ROOT: dict[str, frozenset[dt.date]] = {}
EOD_QUARANTINE_RULE = (
    "options_eod (first match wins): unparsable_contract (contract is not root+YYMMDD+C/P+8-digit strike), "
    "contract_field_mismatch (expiration / type / strike / underlying disagree with the contract symbol; SPXW rows may "
    "carry underlying SPX), nonpositive_bid, nonpositive_ask (a present price <= 0), crossed_quote (bid > ask), bad_size "
    "(a present size < 1, or a size without its price), negative_open_interest, then the OHLC rule (partial_null_ohlc, "
    "null_ohlc_with_volume, nonpositive_price, low_above_open_close, open_close_above_high, negative_volume)")


def eod_instrument_id(root: str, expiry: dt.date, cp: str, strike_milli: int) -> str:
    """``SPXO.<SPX|SPXW>.<YYYY-MM-DD>.<C|P>.<strike>`` (== options_daily) or ``OPT.<root>.<YYYY-MM-DD>.<C|P>.<strike>``."""
    if root in EOD_SPX_ROOTS:
        return option_instrument_id(root, expiry, cp, strike_milli)
    return f"{EQUITY_OPTION_PREFIX}{root}.{expiry.isoformat()}.{cp}.{strike_text(strike_milli)}"


def parse_eod_contract(symbol: str) -> tuple[str, dt.date, str, int]:
    """``'SPXW221230P03800000'`` -> ``('SPXW', date(2022, 12, 30), 'P', 3800000)``; ``ValueError`` if malformed."""
    m = re.match(EOD_CONTRACT_RE, symbol)
    if m is None:
        raise ValueError(f"not a vendor option contract: {symbol!r}")
    root, ymd, cp, strike = m.groups()
    return root, dt.date(2000 + int(ymd[:2]), int(ymd[2:4]), int(ymd[4:])), cp, int(strike)


def eod_vendor_manifest(raw: Path) -> tuple[dict, list[Path]]:
    """Load the vendor ``manifest.json`` and check the day files against it: the complete set (every listed file
    present, no unlisted ``*_options*.csv``), byte count and sha256 per file. Returns (manifest, files in date order).
    Row counts are checked by the reader. The vendor ``verify.py`` is never executed."""
    d = raw / EOD_DIR
    man = json.loads((d / "manifest.json").read_text())
    listed = {f["name"]: f for f in man["files"]}
    present = {p.name for p in d.glob("*.csv")}
    if present != set(listed):
        raise ValueError(f"{EOD_DIR}: file set differs from manifest.json (unlisted {sorted(present - set(listed))[:5]}, "
                         f"missing {sorted(set(listed) - present)[:5]})")
    files = []
    for name in sorted(listed):
        f, path = listed[name], d / name
        if path.stat().st_size != int(f["bytes"]):
            raise ValueError(f"{EOD_DIR}/{name}: {path.stat().st_size} bytes, manifest.json says {f['bytes']}")
        digest = sha256_file(path)
        if digest != f["sha256"]:
            raise ValueError(f"{EOD_DIR}/{name}: sha256 mismatch: {digest} != {f['sha256']} (manifest.json)")
        files.append(path)
    if "trading_days_present" in man and int(man["trading_days_present"]) != len(files):
        raise ValueError(f"{EOD_DIR}: {len(files)} files, manifest.json trading_days_present {man.get('trading_days_present')}")
    return man, files


def read_eod_day(path: Path) -> pa.Table:
    """One vendor day file as arrow, typed per README section 2 (blank -> null, never 0); the header must be exactly
    the 34 documented columns in order."""
    with path.open("rb") as fh:
        header = fh.readline().decode().strip().split(",")
    if tuple(header) != EOD_COLUMNS:
        raise ValueError(f"{path.name}: header is not the documented 34 columns: {header}")
    return pacsv.read_csv(path, convert_options=pacsv.ConvertOptions(
        column_types=EOD_ARROW_TYPES, strings_can_be_null=True, quoted_strings_can_be_null=True))


def eod_reasons(d: pd.DataFrame, ok_parse: np.ndarray, mismatch: np.ndarray) -> np.ndarray:
    """Per row: the first violated rule of ``EOD_QUARANTINE_RULE`` (object array, None = valid)."""
    def num(c: str) -> np.ndarray:
        return d[c].to_numpy(dtype="float64", na_value=np.nan)
    bid, ask, bsz, asz, oi = num("bid"), num("ask"), num("bid_size"), num("ask_size"), num("open_interest")
    with np.errstate(invalid="ignore"):
        conds = [
            ("unparsable_contract", ~ok_parse),
            ("contract_field_mismatch", mismatch),
            ("nonpositive_bid", bid <= 0),
            ("nonpositive_ask", ask <= 0),
            ("crossed_quote", bid > ask),
            ("bad_size", (bsz < 1) | (asz < 1) | (~np.isnan(bsz) & np.isnan(bid)) | (~np.isnan(asz) & np.isnan(ask))),
            ("negative_open_interest", oi < 0),
        ]
    out = ohlc_reasons(d)
    for name, mask in reversed(conds):
        out[mask] = name
    return out


def _eod_dates(s: pd.Series) -> pd.Series:
    """'YYYY-MM-DD' strings (null allowed) -> object Series of datetime.date / None; a malformed value raises."""
    ts = pd.to_datetime(s, format="%Y-%m-%d", errors="raise")
    return pd.Series([x.date() if not pd.isna(x) else None for x in ts], index=s.index, dtype=object)


def build_options_eod(raw: Path, build: Path, quarantined: list[pd.DataFrame]) -> int:
    """historicaldata.net day files -> ``options_eod`` (series-partitioned) and the vendor rate curve ->
    ``rates_daily``. Every day file is checked against the vendor manifest (sha256, bytes, rows, complete set) before
    it is parsed; quarantined rows (``EOD_QUARANTINE_RULE``) go to ``quarantined``. Bounded memory: one day file is
    parsed at a time, rows are kept per root and each root is written on its own. Returns the canonical rows written
    (both tables). A raw store without the directory (a synthetic or lockbox store) builds neither table."""
    EOD_SESSIONS_BY_ROOT.clear()
    if not (raw / EOD_DIR / "manifest.json").is_file():
        READER_NOTES[EOD_SOURCE] = {"present": False}
        return 0
    man, files = eod_vendor_manifest(raw)
    rows_listed = {f["name"]: int(f["rows"]) for f in man["files"]}
    cache: dict[str, tuple[str, str, dt.date, str, int] | None] = {}
    by_root: dict[str, list[pd.DataFrame]] = {}
    n_raw = 0
    q_counts: dict[str, int] = {}
    q_by_root: dict[str, dict[str, int]] = {}
    for path in files:
        day = dt.date.fromisoformat(path.name[:10])
        t = read_eod_day(path)
        if t.num_rows != rows_listed[path.name]:
            raise ValueError(f"{path.name}: {t.num_rows} rows, manifest.json says {rows_listed[path.name]}")
        d = t.to_pandas(types_mapper={pa.int64(): pd.Int64Dtype()}.get)
        del t
        n = len(d)
        n_raw += n
        if (d["quote_date"].astype(str) != day.isoformat()).any():
            raise ValueError(f"{path.name}: quote_date differs from the file date")
        seq = int(day.strftime("%Y%m%d")) * EOD_SEQ_DAY + np.arange(n, dtype=np.int64)
        contract = d["contract"].astype(str).to_numpy(dtype=object)
        for c in pd.unique(contract):
            if c not in cache:
                try:
                    root, exp, cp, milli = parse_eod_contract(c)
                    cache[c] = (eod_instrument_id(root, exp, cp, milli), root, exp, cp, milli)
                except ValueError:
                    cache[c] = None
        parsed = [cache[c] for c in contract]
        ok_parse = np.array([p is not None for p in parsed], dtype=bool)
        root = np.array([p[1] if p else None for p in parsed], dtype=object)
        exp = np.array([p[2] if p else None for p in parsed], dtype=object)
        cp = np.array([p[3] if p else None for p in parsed], dtype=object)
        milli = np.array([p[4] if p else -1 for p in parsed], dtype=np.int64)
        und = d["underlying"].astype(str).to_numpy(dtype=object)
        typ = d["type"].astype(str).map({"call": "C", "put": "P"}).to_numpy(dtype=object)
        strike = d["strike"].to_numpy(dtype="float64", na_value=np.nan)
        exp_col = d["expiration"].astype(str).to_numpy(dtype=object)
        exp_iso = np.array([e.isoformat() if e is not None else None for e in exp], dtype=object)
        with np.errstate(invalid="ignore"):
            agree = ((exp_col == exp_iso) & (typ == cp) & (np.abs(strike * 1000.0 - milli) < 1e-6)
                     & ((und == root) | ((root == "SPXW") & (und == "SPX"))))
        mismatch = ok_parse & ~agree
        reasons = eod_reasons(d, ok_parse, mismatch)
        bad = np.array([r is not None for r in reasons], dtype=bool)
        good = ~bad
        if (good & np.array([e is not None and e < day for e in exp], dtype=bool)).any():
            raise ValueError(f"{path.name}: rows dated after their contract's expiry")
        ev_day = pd.Timestamp(day.isoformat() + "T00:00Z")
        keep = _cutoff_mask(pd.Series([ev_day] * n), "build_options_eod")
        iid = np.array([p[0] if p else c for p, c in zip(parsed, contract)], dtype=object)
        ev = pd.Series([ev_day] * n, dtype="datetime64[us, UTC]")
        if bad.any():
            sel = bad & keep
            q = _contract_frame(pd.Series(iid[sel], dtype="string"), ev[sel], ev[sel] + EOD_AVAILABLE_LAG, EOD_SOURCE, seq[sel])
            q["table"] = EOD_TABLE
            for col in ("open", "high", "low", "close", "volume", "bid", "ask"):
                q[col] = d.loc[sel, col].to_numpy(dtype="float64", na_value=np.nan)
            q["settle"] = np.nan
            q["reason"] = reasons[sel]
            q["salvaged"] = False
            rel = path.relative_to(raw).as_posix()
            q["raw_row_ref"] = [f"{rel}#row={int(i)}" for i in np.flatnonzero(sel)]
            quarantined.append(q)
            for r, rt in zip(reasons[sel], root[sel]):
                q_counts[r] = q_counts.get(r, 0) + 1
                q_by_root.setdefault(str(rt), {})[r] = q_by_root.setdefault(str(rt), {}).get(r, 0) + 1
        sel = good & keep
        out = _contract_frame(pd.Series(iid[sel], dtype="string"), ev[sel], ev[sel] + EOD_AVAILABLE_LAG, EOD_SOURCE, seq[sel])
        g = d.loc[sel].reset_index(drop=True)
        for col in EOD_COPY:
            out[col] = g[col].astype("string") if col in ("settlement_time", "style") else g[col]
        out["last_trade_date"] = _eod_dates(g["last_trade_date"])
        out["option_root"] = pd.Series(root[sel], dtype="string")
        out["expiry_date"] = pd.Series(exp[sel], dtype=object)
        out["cp_flag"] = pd.Series(cp[sel], dtype="string")
        out["strike"] = milli[sel] / 1000.0
        out["days_to_expiry"] = np.array([(e - day).days for e in exp[sel]], dtype=np.int32)
        out["root_inferred"] = False   # root read from the OSI contract symbol (INFRA-A-000014 column)
        for r in pd.unique(root[sel]):
            by_root.setdefault(str(r), []).append(out[out["option_root"] == r].reset_index(drop=True))
        del d, out, g
    n_written = 0
    roots: dict[str, dict[str, object]] = {}
    split_day = pd.Timestamp("2022-08-25T00:00Z")
    inv: dict[str, int] = {"iv_present_iff_iv_flag_le_1": 0, "volume_gt_0_implies_traded_today": 0, "am_implies_european": 0}
    for r in sorted(by_root):
        df = pd.concat(by_root.pop(r), ignore_index=True)
        if df.duplicated(["instrument_id", "event_time"]).any():
            raise ValueError(f"options_eod: duplicate (contract, quote_date) rows for root {r}")
        flag = df["iv_flag"].to_numpy(dtype="float64", na_value=np.nan)
        iv_present = df["iv"].notna().to_numpy()
        inv["iv_present_iff_iv_flag_le_1"] += int(((flag <= 1) != iv_present).sum())
        traded_today = pd.Series([x == e.date() if x is not None else False
                                  for x, e in zip(df["last_trade_date"], df["event_time"])], dtype=bool).to_numpy()
        inv["volume_gt_0_implies_traded_today"] += int(((df["volume"].fillna(0) > 0).to_numpy(dtype=bool) & ~traded_today).sum())
        inv["am_implies_european"] += int(((df["settlement_time"] == "AM") & (df["style"] != "E")).fillna(False).sum())
        ids = df.groupby("instrument_id")["event_time"].agg(["min", "max"])
        days = df["event_time"].dt.date
        EOD_SESSIONS_BY_ROOT[r] = frozenset(days.unique())
        roots[r] = {
            "rows": int(len(df)), "contracts": int(len(ids)), "expiries": int(df["expiry_date"].nunique()),
            "sessions": int(days.nunique()), "date_range": [str(days.min()), str(days.max())],
            "expiry_range": [str(df["expiry_date"].min()), str(df["expiry_date"].max())],
            "instrument_prefix": "SPXO." if r in EOD_SPX_ROOTS else EQUITY_OPTION_PREFIX,
            "settlement_time": {str(k): int(v) for k, v in df["settlement_time"].fillna("<blank>").value_counts().sort_index().items()},
            "style": {str(k): int(v) for k, v in df["style"].value_counts().sort_index().items()},
            "rows_two_sided_quote": int((df["bid"].notna() & df["ask"].notna()).sum()),
            "rows_with_close": int(df["close"].notna().sum()),
            "rows_on_expiry_date": int((df["days_to_expiry"] == 0).sum()),
        }
        if r == "TSLA":
            roots[r]["contracts_spanning_split_2022_08_25"] = int(((ids["min"] < split_day) & (ids["max"] >= split_day)).sum())
        n_written += write_partitions(df, EOD_TABLE, build)
        del df
    n_rates, rates_note = _build_rates(man, build)
    n_written += n_rates
    READER_NOTES[EOD_SOURCE] = {
        "present": True, "files": len(files), "rows_raw": int(n_raw),
        "rows_kept": int(sum(int(v["rows"]) for v in roots.values())),
        "rows_quarantined": int(sum(q_counts.values())),
        "rows_quarantined_by_reason": dict(sorted(q_counts.items())),
        "rows_quarantined_by_root": {k: dict(sorted(v.items())) for k, v in sorted(q_by_root.items())},
        "roots": roots,
        "vendor_manifest": {"product": man.get("product"), "first_day": man.get("first_day"), "last_day": man.get("last_day"),
                            "rows_total": man.get("rows_total"), "trading_days_missing": man.get("trading_days_missing"),
                            "check": "every listed file present, none unlisted; bytes, sha256 and row count per file match "
                                     "manifest.json (vendor verify.py not executed); manifest.json itself is in raw_files"},
        "raw_checksum_list": raw_sums_list(raw, f"{EOD_DIR}/manifest.json"),
        "vendor_invariant_violations_kept_rows": inv,
        "columns_not_stored": {"quote_time": "blank on every row of the archive era (vendor N11: populated from 2026-08-06)",
                               "underlying / expiration / type / strike / quote_date": "carried by instrument_id, "
                               "option_root, expiry_date, cp_flag, strike and event_time (checked equal, else quarantined)"},
        "symbol_rule": ("root = contract minus its last 15 characters (vendor N9: SPXW told apart from SPX by the root, "
                        "not by underlying); expiry 20YYMMDD; C/P; strike = last 8 digits / 1000; instrument_id = "
                        "SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike> for SPX and SPXW (identical to options_daily), "
                        "OPT.<root>.<YYYY-MM-DD>.<C|P>.<strike> for every other root"),
        "source_seq_rule": "YYYYMMDD * 10,000,000 + 0-based row ordinal in that day's file",
        "partitioning": "options_eod/series=<root>.<YYYY-MM of expiry>/year=<YYYY of event_time>/part-NNNNNN.parquet",
        "quarantine_rule": EOD_QUARANTINE_RULE,
        "known_limitations": [
            "TSLA 3-for-1 split effective 2022-08-25: OCC re-strikes the open contracts (strike / 3, three times the "
            "contracts), so one OSI symbol names different economic contracts before and after the split (a pre-split "
            "300 strike is not the post-split 300 strike, which is the old 900). instrument_id follows the vendor symbol: "
            "never join TSLA rows across 2022-08-25 by id (roots.TSLA.contracts_spanning_split_2022_08_25 counts the ids "
            "with rows on both sides; adjusted non-standard roots are absent from the vendor archive, README 7.1)",
            "open_interest is the vendor's prior-day value (README N4)",
            "available_ts is ASSUMED (+86,401 s); the vendor publishes its final file ~02:00 ET next morning",
        ],
    }
    READER_NOTES[RATES_SOURCE] = rates_note
    return n_written


def _build_rates(man: dict, build: Path) -> tuple[int, dict[str, object]]:
    """manifest.json 'rates' -> ``rates_daily`` rows RATES.USD.<tenor> (null tenors skipped and counted)."""
    rates: dict[str, list] = man.get("rates") or {}
    carried: dict[str, str] = man.get("rates_carried_forward") or {}
    recs, n_null = [], 0
    for i, day in enumerate(sorted(rates)):
        curve = rates[day]
        if len(curve) != len(RATE_TENORS):
            raise ValueError(f"manifest.json rates[{day}]: {len(curve)} tenors, expected {len(RATE_TENORS)}")
        for j, ((tenor, years), v) in enumerate(zip(RATE_TENORS, curve)):
            if v is None:
                n_null += 1
                continue
            if isinstance(v, bool) or not np.isfinite(float(v)):
                raise ValueError(f"manifest.json rates[{day}][{tenor}]: not a finite number: {v!r}")
            recs.append((f"{RATES_PREFIX}{tenor}", day, float(v), years, carried.get(day), i * len(RATE_TENORS) + j))
    if not recs:
        return 0, {"rows": 0, "null_tenors_skipped": n_null}
    r = pd.DataFrame(recs, columns=["iid", "day", "rate_pct", "tenor_years", "cf", "seq"])
    ev = pd.to_datetime(r["day"] + "T00:00Z")
    (r, ev) = _take(_cutoff_mask(ev, "build_rates"), r, ev)
    out = _contract_frame(r["iid"], ev, ev + EOD_AVAILABLE_LAG, RATES_SOURCE, r["seq"].to_numpy())
    out["rate_pct"] = r["rate_pct"].to_numpy()
    out["tenor_years"] = r["tenor_years"].to_numpy()
    out["carried_forward_from"] = pd.Series([dt.date.fromisoformat(x) if isinstance(x, str) else None for x in r["cf"]], dtype=object)
    n = write_partitions(out, RATES_TABLE, build)
    return n, {"rows": int(n), "days": int(r["day"].nunique()), "tenors": [t for t, _ in RATE_TENORS],
               "null_tenors_skipped": n_null, "carried_forward": dict(sorted(carried.items())),
               "unit": "percent (1.78 = 1.78%)", "source_seq_rule": "day index in the manifest's rates block x 7 + tenor index"}


# --------------------------------------------------------------------------------------
# FRED H.15 + U.S. Treasury daily rates (INFRA-A-000015): fred.h15_daily, treasury.par_curve, treasury.bill_rates
# -> rates_daily (research/2026-11-15-data-scout/INGEST-PLAN.md rows 1-2)
# --------------------------------------------------------------------------------------

FRED_SOURCE = "fred.h15_daily"
PAR_SOURCE = "treasury.par_curve"
BILL_SOURCE = "treasury.bill_rates"
FRED_DIR, TREASURY_DIR = "fred", "treasury"
#: first observation date stored from the free rate sources (task scope 2010-2025; DFF has calendar days from 2010-01-01)
RATES_PUBLIC_FIRST = dt.date(2010, 1, 1)
#: FRED series (file <series>.csv) -> (instrument suffix after RATES.USD., tenor_years, basis)
FRED_SERIES: dict[str, tuple[str, float, str]] = {
    "DTB4WK": ("TBILL.4W", 4 / 52, "discount"), "DTB3": ("TBILL.3M", 0.25, "discount"),
    "DTB6": ("TBILL.6M", 0.5, "discount"), "DTB1YR": ("TBILL.1Y", 1.0, "discount"),
    "DGS1MO": ("CMT.1M", 1 / 12, "cmt"), "DGS3MO": ("CMT.3M", 0.25, "cmt"), "DGS6MO": ("CMT.6M", 0.5, "cmt"),
    "DGS1": ("CMT.1Y", 1.0, "cmt"), "DGS2": ("CMT.2Y", 2.0, "cmt"), "DGS5": ("CMT.5Y", 5.0, "cmt"),
    "DGS10": ("CMT.10Y", 10.0, "cmt"), "DGS30": ("CMT.30Y", 30.0, "cmt"),
    "SOFR": ("SOFR", 1 / 365, "overnight"), "EFFR": ("EFFR", 1 / 365, "overnight"), "DFF": ("DFF", 1 / 365, "overnight"),
}
#: Treasury par-curve column -> (tenor label, tenor_years); any other column refuses the file
PAR_COLUMNS: dict[str, tuple[str, float]] = {
    "1 Mo": ("1M", 1 / 12), "1.5 Month": ("1.5M", 1.5 / 12), "2 Mo": ("2M", 2 / 12), "3 Mo": ("3M", 0.25),
    "4 Mo": ("4M", 4 / 12), "6 Mo": ("6M", 0.5), "1 Yr": ("1Y", 1.0), "2 Yr": ("2Y", 2.0), "3 Yr": ("3Y", 3.0),
    "5 Yr": ("5Y", 5.0), "7 Yr": ("7Y", 7.0), "10 Yr": ("10Y", 10.0), "20 Yr": ("20Y", 20.0), "30 Yr": ("30Y", 30.0),
}
_BILL_COLUMN_RE = re.compile(r"^(\d{1,2}) WEEKS (BANK DISCOUNT|COUPON EQUIVALENT)$")
#: bill-rate column kind -> (instrument suffix, basis)
BILL_KINDS = {"BANK DISCOUNT": ("BDR", "discount"), "COUPON EQUIVALENT": ("CE", "coupon_equivalent")}
RATE_MIN_PCT, RATE_MAX_PCT = -1.0, 25.0
#: day-on-day jump rule (bp), applied to CMT / par tenors >= 1 year only
RATE_JUMP_BP = 150.0
RATES_SEQ_BLOCK = 1_000_000
FRED_PUBLISH_HHMM = "16:15"      # H.15 daily update, next business day (ASSUMED)
TREASURY_PUBLISH_HHMM = "18:00"  # Treasury posts the day's curve "normally" by 18:00 ET (ASSUMED)
RATES_QUARANTINE_RULE = (
    "rates_daily / fred.h15_daily, treasury.par_curve, treasury.bill_rates (first match wins): unparsable_row (a "
    "non-blank value that is not a finite number), rate_out_of_range (< -1 % or > 25 %), duplicate_contract_row (a second "
    "row for the same instrument and date in one source; the first is kept), rate_jump (|change| > 150 bp against the "
    "previous valid observation of the same instrument; CMT / par tenors >= 1Y only). A blank or '.' value is no "
    "observation: no row, not quarantined (counted per source as blank_skipped)")


def rates_business_days_after(dates: pd.Series) -> pd.Series:
    """Naive dates -> the next U.S. federal business day strictly after each date (weekends and the observed federal
    holidays of pandas USFederalHolidayCalendar skipped; the Federal Reserve's H.15 calendar)."""
    d = pd.to_datetime(dates).dt.normalize()
    if d.empty:
        return d
    hol = us_federal_holidays(d.min(), d.max() + pd.Timedelta(days=14)).values.astype("datetime64[D]")
    nxt = np.busday_offset((d + pd.Timedelta(days=1)).values.astype("datetime64[D]"), 0, roll="forward", holidays=hol)
    return pd.Series(pd.to_datetime(nxt), index=d.index)


def rates_available_ts(dates: pd.Series, source: str) -> pd.Series:
    """ASSUMED publication instant (UTC) of the observation for date D. FRED (H.15 daily update): the next federal
    business day after D, 16:15 America/New_York (also for the calendar-day DFF series: a weekend value is published
    with Monday's update). Treasury par curve / bill rates: D 18:00 America/New_York."""
    if source == FRED_SOURCE:
        return _local_time_on_date(rates_business_days_after(dates), FRED_PUBLISH_HHMM, "America/New_York")
    if source in (PAR_SOURCE, BILL_SOURCE):
        return _local_time_on_date(pd.to_datetime(dates), TREASURY_PUBLISH_HHMM, "America/New_York")
    raise ValueError(f"not a rates source: {source}")


def _rates_cells(rel: str, df: pd.DataFrame, cols: dict[str, tuple[str, float, str]], seq_base: int,
                 date_fmt: str) -> pd.DataFrame:
    """Wide raw frame (first column = date, all text) -> long cells (iid, day, raw, tenor_years, basis, seq, ref)."""
    day = pd.to_datetime(df.iloc[:, 0], format=date_fmt, errors="raise")
    parts = []
    names = list(df.columns[1:])
    for j, c in enumerate(names):
        iid, years, basis = cols[c]
        n = len(df)
        parts.append(pd.DataFrame({
            "iid": iid, "day": day.to_numpy(), "raw": df[c].astype(str).str.strip().to_numpy(), "tenor_years": years,
            "basis": basis, "seq": seq_base + np.arange(n) * (len(names) if len(names) > 1 else 1) + j,
            "ref": [f"{rel}#row={i}" for i in range(n)]}))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def read_fred_rates(raw: Path) -> list[pd.DataFrame]:
    """FRED fredgraph.csv files (header ``observation_date,<SERIES>`` or ``DATE,<SERIES>``) -> long cells."""
    out = []
    files = sorted((raw / FRED_DIR).glob("*.csv"))
    for path in files:
        series = path.stem
        if series not in FRED_SERIES:
            raise ValueError(f"{path.name}: unknown FRED series (expected one of {sorted(FRED_SERIES)})")
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        if list(df.columns) not in (["observation_date", series], ["DATE", series]):
            raise ValueError(f"{path.name}: unexpected header {list(df.columns)}")
        suffix, years, basis = FRED_SERIES[series]
        idx = sorted(FRED_SERIES).index(series)
        out.append(_rates_cells(path.relative_to(raw).as_posix(), df, {series: (RATES_PREFIX + suffix, years, basis)},
                                idx * RATES_SEQ_BLOCK, "%Y-%m-%d"))
    return out


def treasury_columns(header: list[str], kind: str) -> dict[str, tuple[str, float, str]]:
    """Treasury CSV header -> {column: (instrument_id, tenor_years, basis)}; ``ValueError`` on an unknown column."""
    if not header or header[0] != "Date":
        raise ValueError(f"treasury {kind}: first column must be Date, got {header[:1]}")
    cols: dict[str, tuple[str, float, str]] = {}
    for c in header[1:]:
        if kind == "par":
            if c not in PAR_COLUMNS:
                raise ValueError(f"treasury par curve: unknown column {c!r}")
            t, y = PAR_COLUMNS[c]
            cols[c] = (f"{RATES_PREFIX}PAR.{t}", y, "cmt")
        else:
            m = _BILL_COLUMN_RE.match(c)
            if m is None:
                raise ValueError(f"treasury bill rates: unknown column {c!r}")
            suffix, basis = BILL_KINDS[m.group(2)]
            weeks = int(m.group(1))
            cols[c] = (f"{RATES_PREFIX}BILL.{weeks}W.{suffix}", weeks / 52, basis)
    if len(set(header)) != len(header) or len({v[0] for v in cols.values()}) != len(cols):
        raise ValueError(f"treasury {kind}: duplicate columns in {header}")
    return cols


def read_treasury_rates(raw: Path, kind: str) -> list[pd.DataFrame]:
    """home.treasury.gov yearly CSV exports (MM/DD/YYYY, newest first, column set varies by year) -> long cells."""
    stem = "daily_treasury_yield_curve" if kind == "par" else "daily_treasury_bill_rates"
    out = []
    for path in sorted((raw / TREASURY_DIR).glob(f"{stem}_*.csv")):
        year = int(path.stem.rsplit("_", 1)[1])
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        cols = treasury_columns(list(df.columns), kind)
        cells = _rates_cells(path.relative_to(raw).as_posix(), df, cols, year * RATES_SEQ_BLOCK * 100, "%m/%d/%Y")
        if len(cells) and (cells["day"].dt.year != year).any():
            raise ValueError(f"{path.name}: dates outside {year}")
        out.append(cells)
    return out


def rates_reasons(cells: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Non-blank long cells of one source -> (rate_pct float array, reason object array; None = keep). Rules:
    RATES_QUARANTINE_RULE. ``cells`` must be sorted by (iid, day, seq)."""
    v = pd.to_numeric(cells["raw"], errors="coerce").to_numpy(dtype="float64", na_value=np.nan)
    reason = np.full(len(cells), None, dtype=object)
    bad = ~np.isfinite(v)
    reason[bad] = "unparsable_row"
    with np.errstate(invalid="ignore"):
        oor = ~bad & ((v < RATE_MIN_PCT) | (v > RATE_MAX_PCT))
    reason[oor] = "rate_out_of_range"
    ok = reason == None  # noqa: E711 (object array)
    dup = np.zeros(len(cells), dtype=bool)
    dup[ok] = cells.loc[ok, ["iid", "day"]].duplicated(keep="first").to_numpy()
    reason[dup] = "duplicate_contract_row"
    ok = reason == None  # noqa: E711
    iid = cells["iid"].to_numpy()
    jump_ids = (cells["basis"].to_numpy() == "cmt") & (cells["tenor_years"].to_numpy() >= 1.0)
    sel = np.flatnonzero(ok & jump_ids)
    if len(sel) > 1:
        same = iid[sel][1:] == iid[sel][:-1]
        step = np.abs(np.diff(v[sel])) * 100.0
        reason[sel[1:][same & (step > RATE_JUMP_BP + 1e-9)]] = "rate_jump"
    return v, reason


def build_rates_public(raw: Path, build: Path, quarantined: list[pd.DataFrame]) -> int:
    """FRED + Treasury rate files -> ``rates_daily`` (INFRA-A-000015). Instruments RATES.USD.TBILL.* / CMT.* / SOFR /
    EFFR / DFF (FRED), RATES.USD.PAR.<tenor> and RATES.USD.BILL.<N>W.<BDR|CE> (Treasury); disjoint from the
    historicaldata.rates ids RATES.USD.<tenor>, so every partition holds one source."""
    n_written = 0
    frames = []
    for src, parts in ((FRED_SOURCE, read_fred_rates(raw)), (PAR_SOURCE, read_treasury_rates(raw, "par")),
                       (BILL_SOURCE, read_treasury_rates(raw, "bill"))):
        parts = [p for p in parts if len(p)]
        if not parts:
            READER_NOTES[src] = {"present": False}
            continue
        cells = pd.concat(parts, ignore_index=True)
        n_cells = len(cells)
        blank = cells["raw"].isin(["", "."]).to_numpy()
        before = (cells["day"].dt.date < RATES_PUBLIC_FIRST).to_numpy()
        cells = cells[~blank & ~before].sort_values(["iid", "day", "seq"], kind="mergesort", ignore_index=True)
        ev = cells["day"].dt.tz_localize("UTC")
        (cells, ev) = _take(_cutoff_mask(ev, f"build_rates_public[{src}]"), cells, ev)
        v, reason = rates_reasons(cells)
        avail = rates_available_ts(cells["day"], src)
        frame = _contract_frame(cells["iid"], ev, avail, src, cells["seq"].to_numpy())
        bad = np.array([r is not None for r in reason], dtype=bool)
        if bad.any():
            q = frame.loc[bad].copy()
            q["table"] = RATES_TABLE
            q["reason"] = reason[bad]
            q["salvaged"] = False
            q["raw_row_ref"] = cells.loc[bad, "ref"].to_numpy()
            quarantined.append(q.reset_index(drop=True))
        keep = ~bad
        out = frame.loc[keep].reset_index(drop=True)
        k = cells.loc[keep].reset_index(drop=True)
        out["rate_pct"] = v[keep]
        out["tenor_years"] = k["tenor_years"].to_numpy(dtype="float64")
        out["basis"] = k["basis"].astype("string").to_numpy()
        out["carried_forward_from"] = pd.Series([None] * len(out), dtype=object)
        frames.append(out)
        delay = (out["available_ts"] - out["event_time"]).dt.total_seconds()
        insts = {}
        for iid, g in k.groupby("iid", sort=True):
            insts[str(iid)] = {"rows": int(len(g)), "first": str(g["day"].min().date()), "last": str(g["day"].max().date()),
                               "basis": str(g["basis"].iloc[0]), "tenor_years": float(g["tenor_years"].iloc[0])}
        q_counts = pd.Series(reason[bad]).value_counts().sort_index()
        READER_NOTES[src] = {
            "present": True, "files": len(parts), "cells_raw": int(n_cells), "blank_skipped": int(blank.sum()),
            "rows_before_scope": int((before & ~blank).sum()), "scope_first_date": RATES_PUBLIC_FIRST.isoformat(),
            "rows_kept": int(len(out)), "rows_quarantined": int(bad.sum()),
            "rows_quarantined_by_reason": {str(a): int(b) for a, b in q_counts.items()},
            "instruments": insts, "unit": "percent (4.25 = 4.25 %); negative values allowed (>= -1 %)",
            "available_ts_rule": ("next U.S. federal business day after D, 16:15 America/New_York (H.15 daily update; "
                                  "ASSUMED)" if src == FRED_SOURCE else "D 18:00 America/New_York (ASSUMED)"),
            "delay_seconds": {"min": float(delay.min()), "max": float(delay.max())} if len(delay) else {},
            "source_seq_rule": ("index of the series in sorted(FRED_SERIES) x 10^6 + 0-based data row" if src == FRED_SOURCE
                                else "year x 10^8 + 0-based data row x (number of value columns) + column index"),
            "quarantine_rule": RATES_QUARANTINE_RULE,
        }
    if frames:
        n_written = write_partitions(pd.concat(frames, ignore_index=True), RATES_TABLE, build)
    return n_written


# --------------------------------------------------------------------------------------
# OptionsDX end-of-day option chains (INFRA-A-000014): SPX + VIX products 2010-01 .. 2023-12 -> options_eod
# --------------------------------------------------------------------------------------

ODX_SOURCE = "optionsdx.options_eod"
ODX_DIR = "optionsdx"
#: product directory -> (instrument prefix, monthly root, weekly root, settlement_time of (monthly, weekly))
ODX_PRODUCTS: dict[str, tuple[str, str, str, tuple[str, str]]] = {
    "spx": (OPTION_PREFIX, "SPX", "SPXW", ("AM", "PM")),
    "vix": (VIX_OPTION_PREFIX, "VIX", "VIXW", ("AM", "AM")),   # every VIX option settles on the Wednesday-morning VRO
}
#: the 33 vendor columns, in order (the header line is ``[NAME], [NAME], ...``; anything else refuses the file)
ODX_COLUMNS = (
    "QUOTE_UNIXTIME", "QUOTE_READTIME", "QUOTE_DATE", "QUOTE_TIME_HOURS", "UNDERLYING_LAST", "EXPIRE_DATE", "EXPIRE_UNIX",
    "DTE", "C_DELTA", "C_GAMMA", "C_VEGA", "C_THETA", "C_RHO", "C_IV", "C_VOLUME", "C_LAST", "C_SIZE", "C_BID", "C_ASK",
    "STRIKE", "P_BID", "P_ASK", "P_SIZE", "P_LAST", "P_DELTA", "P_GAMMA", "P_VEGA", "P_THETA", "P_RHO", "P_IV",
    "P_VOLUME", "STRIKE_DISTANCE", "STRIKE_DISTANCE_PCT",
)
_ODX_TEXT = ("QUOTE_READTIME", "QUOTE_DATE", "EXPIRE_DATE", "C_SIZE", "P_SIZE")
#: numeric cells: optional sign, digits, optional fraction (the vendor writes fixed 6 decimals); anything else is unparsable
_ODX_NUM_RE = r"^-?[0-9]+(\.[0-9]+)?$"
_ODX_SIZE_RE = r"^(?P<b>-?[0-9]+) x (?P<a>-?[0-9]+)$"
_ODX_DATE_RE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
#: source_seq = YYYYMM * ODX_SEQ_MONTH + 2 * (0-based row ordinal in the month file) + side (C = 0, P = 1)
ODX_SEQ_MONTH = 100_000_000
#: vendor greek units -> the options_eod units (historicaldata.net: theta per year, vega / rho per 1.00 of vol / rate).
#: The vendor writes theta per calendar day and vega / rho per 1 point (0.01); measured on the 2022 H2 overlap
#: (median OptionsDX / historicaldata.net ratios: theta 0.0025, vega 0.0100, rho 0.0101; iv 0.98, delta 1.01, gamma 1.00)
ODX_GREEK_SCALE = {"theta": 365.0, "vega": 100.0, "rho": 100.0}
ODX_FILE_RE = re.compile(r"^(spx|vix)_eod_(\d{4})(\d{2})\.txt$")
#: first expiration of each SPXW weekday series (Cboe listing history): a vendor label on such a weekday before this date
#: cannot be a real expiration (it is a last-trading-day label, see odx_resolve_expiry). Friday weeklies predate 2010.
SPXW_WEEKDAY_FIRST = {0: dt.date(2016, 8, 15), 1: dt.date(2022, 4, 18), 2: dt.date(2016, 2, 23), 3: dt.date(2022, 5, 11)}
#: label kinds (odx_resolve_expiry): the vendor date is the expiration / the last trading day before it / unusable
ODX_LABEL_EXPIRY, ODX_LABEL_LTD, ODX_LABEL_UNMAPPED = "expiry", "last_trading_day", "unmapped"
ODX_QUARANTINE_RULE = (
    "options_eod / optionsdx (per C or P side row, first match wins): unparsable_row (a numeric cell, date or size string "
    "that does not parse), non_session_quote_date (the vendor repeats a chain on a day the market was closed: 2012-10-29/30, "
    "2018-12-05 and nine 2022 exchange holidays), unmapped_expiry (the vendor EXPIRE_DATE is neither an expiration nor the last trading day "
    "before one, odx_resolve_expiry), nonpositive_strike, expiry_before_quote, negative_price (bid / ask / last < 0), "
    "negative_size, negative_volume, crossed_quote (bid > ask), null_last_with_volume (volume > 0 but no last: the "
    "A6 OHLC rule), duplicate_contract_row (a second row for the same contract and session after expiry "
    "normalisation; the row whose vendor label is the expiration itself is kept). A side whose bid, ask and last are "
    "all blank or 0 is not a contract row (counted as empty_side, not quarantined)")


def _odx_is_session(d: dt.date) -> bool:
    """NYSE session (XNYS calendar inside its range, Monday..Friday beyond it: only LEAPS labels lie past 2026)."""
    if d <= pd.Timestamp(sessions._CAL_END).date():
        return d in sessions._sessions_set("XNYS")
    return d.weekday() < 5


def _odx_next_session(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while not _odx_is_session(d):
        d += dt.timedelta(days=1)
    return d


def spx_monthly_expiration(year: int, month: int) -> dt.date:
    """AM-settled SPX monthly expiration: third Friday, or the preceding session when it is a holiday
    (``sessions.third_friday_expiration``); past the session calendar the plain third Friday."""
    if year > pd.Timestamp(sessions._CAL_END).year:
        return sessions.third_friday(year, month)
    return sessions.third_friday_expiration(year, month)


def vix_monthly_expiration(year: int, month: int) -> dt.date:
    """Standard VIX option expiration of contract month ``year-month`` = the VX future's final settlement date: the
    Wednesday 30 days before the third Friday of the following month, holiday-adjusted (``sessions.vx_expiry``, the rule
    the store's VX.F.* contracts use)."""
    return sessions.vx_expiry(year, month)


def odx_is_monthly(product: str, d: dt.date) -> bool:
    """Is ``d`` the standard (AM monthly) expiration of a month for this product (``spx``: SPX root, ``vix``: VIX root)?"""
    if product == "spx":
        return spx_monthly_expiration(d.year, d.month) == d
    return vix_monthly_expiration(d.year, d.month) == d   # the month-M expiry always falls inside month M (13th..22nd)


def _odx_genuine(product: str, d: dt.date) -> bool:
    """Could ``d`` itself be a listed expiration of the product's roots?"""
    if odx_is_monthly(product, d):
        return True
    if not _odx_is_session(d):   # an unscheduled closure (2018-12-05) keeps the listed (OSI) expiration date
        if d.weekday() >= 5:
            return False
        if product == "vix":
            return d.weekday() == 2
        first = SPXW_WEEKDAY_FIRST.get(d.weekday())
        return d.weekday() == 4 or (first is not None and d >= first)
    nxt = d + dt.timedelta(days=1)
    # holiday-shifted expiry: the session before a weekday holiday that is itself an expiration weekday (Good Friday,
    # Wednesday 2018-07-04 -> Tuesday 07-03, Wednesday 2019-12-25 -> Tuesday 12-24)
    holiday_after = nxt.weekday() < 5 and not _odx_is_session(nxt)
    if product == "vix":   # VIXW weeklies: Wednesday (Tuesday when the Wednesday is a holiday)
        return d.weekday() == 2 or (holiday_after and nxt.weekday() == 2)
    if d.weekday() == 4 or _odx_next_session(d).month != d.month:   # Friday; end-of-month / quarterly SPXW
        return True
    if holiday_after and (nxt.weekday() == 4 or nxt >= SPXW_WEEKDAY_FIRST.get(nxt.weekday(), dt.date.max)):
        return True
    first = SPXW_WEEKDAY_FIRST.get(d.weekday())
    return first is not None and d >= first


def odx_resolve_expiry(product: str, label: dt.date) -> tuple[str | None, dt.date | None, str]:
    """The one root-inference rule for the vendor's root-less rows: vendor ``EXPIRE_DATE`` -> (root, expiration, kind).

    The vendor dates a series either by its expiration or, for most AM-settled series before 2016 and in a few later
    stretches, by its **last trading day** (the session before the expiration: Thursday for an SPX monthly, Tuesday for a
    VIX monthly or weekly, Thursday for the 2010 SPX Friday weeklies). Rule, per product:

    1. ``label`` is a possible expiration (``_odx_genuine``: a monthly date, a Friday, a holiday-shifted Thursday, the
       last session of a month, or a Monday / Tuesday / Wednesday / Thursday on or after that SPXW weekday's first
       listing; VIX: a monthly date or a Wednesday) -> expiration = label;
    2. otherwise, when the next session is a possible expiration -> expiration = next session (last-trading-day label);
    3. otherwise the label is unusable (``unmapped``; the rows are quarantined).

    Root: the monthly root (``SPX`` / ``VIX``) when the expiration is the product's standard monthly expiration
    (SPX: third Friday, holiday-adjusted; VIX: the VX final settlement Wednesday), else the weekly root (``SPXW`` /
    ``VIXW``). A third-Friday SPX row is ambiguous from 2016 on (the SPXW PM series shares the date); it is assigned
    SPX; on the 2022 H2 overlap the vendor's chain matches the historicaldata.net SPX (AM) rows, not SPXW."""
    _prefix, monthly, weekly, _st = ODX_PRODUCTS[product]
    if _odx_genuine(product, label):
        exp, kind = label, ODX_LABEL_EXPIRY
    else:
        nxt = _odx_next_session(label)
        if not _odx_genuine(product, nxt):
            return None, None, ODX_LABEL_UNMAPPED
        exp, kind = nxt, ODX_LABEL_LTD
    return (monthly if odx_is_monthly(product, exp) else weekly), exp, kind


def odx_files(raw: Path) -> list[tuple[str, int, int, Path]]:
    """``[(product, year, month, path)]`` of the vendor month files, in (product, year, month) order; a duplicated
    month refuses the build."""
    out: dict[tuple[str, int, int], Path] = {}
    for prod in ODX_PRODUCTS:
        for p in sorted((raw / ODX_DIR / prod).glob(f"{prod}_eod_*/{prod}_eod_*.txt")):
            m = ODX_FILE_RE.match(p.name)
            if m is None:
                raise ValueError(f"{p}: unexpected OptionsDX file name")
            key = (m[1], int(m[2]), int(m[3]))
            if key in out:
                raise ValueError(f"{p}: month {key} delivered twice ({out[key]})")
            out[key] = p
    return [(k[0], k[1], k[2], out[k]) for k in sorted(out)]


def read_odx_month(path: Path) -> pa.Table:
    """One vendor month file as an all-string arrow table (cells trimmed; blank -> null). The header must be exactly the
    33 documented columns in order. Untrusted text: parsed with the CSV reader only."""
    with path.open("rb") as fh:
        header = [h.strip() for h in fh.readline().decode().strip().split(",")]
    if header != [f"[{c}]" for c in ODX_COLUMNS]:
        raise ValueError(f"{path.name}: header is not the documented 33 columns: {header}")
    t = pacsv.read_csv(path, read_options=pacsv.ReadOptions(column_names=list(ODX_COLUMNS), skip_rows=1),
                       convert_options=pacsv.ConvertOptions(column_types={c: pa.string() for c in ODX_COLUMNS},
                                                            strings_can_be_null=False))
    cols = []
    for c in ODX_COLUMNS:
        x = pc.utf8_trim_whitespace(t.column(c))
        cols.append(pc.if_else(pc.equal(x, ""), pa.scalar(None, pa.string()), x))
    return pa.table(cols, names=list(ODX_COLUMNS))


def _odx_num(t: pa.Table, c: str) -> tuple[np.ndarray, np.ndarray]:
    """(float64 values with NaN for blank / unparsable, unparsable mask) of one numeric column."""
    x = t.column(c)
    ok = pc.fill_null(pc.match_substring_regex(x, _ODX_NUM_RE), True).to_numpy(zero_copy_only=False)
    clean = pc.if_else(pc.fill_null(pc.match_substring_regex(x, _ODX_NUM_RE), False), x, pa.scalar(None, pa.string()))
    return pc.cast(clean, pa.float64()).to_numpy(zero_copy_only=False), ~ok


def _odx_size(t: pa.Table, c: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``'<bid size> x <ask size>'`` -> (bid size, ask size as float with NaN, unparsable mask)."""
    x = t.column(c)
    s = pc.extract_regex(pc.fill_null(x, ""), _ODX_SIZE_RE)
    ok = pc.is_valid(s).to_numpy(zero_copy_only=False) | pc.is_null(x).to_numpy(zero_copy_only=False)
    b = pc.cast(pc.struct_field(s, "b"), pa.float64()).to_numpy(zero_copy_only=False)
    a = pc.cast(pc.struct_field(s, "a"), pa.float64()).to_numpy(zero_copy_only=False)
    return b, a, ~ok


#: per-side value columns of the vendor row: (bid, ask, last, size, volume, iv, delta, gamma, vega, theta, rho)
_ODX_SIDE = {s: tuple(f"{s}_{c}" for c in ("BID", "ASK", "LAST", "SIZE", "VOLUME", "IV", "DELTA", "GAMMA", "VEGA",
                                             "THETA", "RHO")) for s in ("C", "P")}
_ODX_REASONS = ("unparsable_row", "non_session_quote_date", "unmapped_expiry", "nonpositive_strike", "expiry_before_quote", "negative_price",
                "negative_size", "negative_volume", "crossed_quote", "null_last_with_volume", "duplicate_contract_row")


def odx_side_rows(t: pa.Table, product: str, yyyymm: int,
                  resolved: dict[str, tuple[str | None, dt.date | None, str]]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Split one month file into C and P contract-row candidates (one frame, 2 rows per vendor row before the
    empty-side filter) with the parsed values, the inferred root / expiration and the quarantine reason (None = keep).
    ``resolved`` caches ``odx_resolve_expiry`` per vendor label. Returns (frame, counters)."""
    n = t.num_rows
    qd_s = t.column("QUOTE_DATE").to_numpy(zero_copy_only=False)
    ex_s = t.column("EXPIRE_DATE").to_numpy(zero_copy_only=False)
    date_ok = {}
    for v in set(qd_s.tolist()) | set(ex_s.tolist()):
        try:
            date_ok[v] = dt.date.fromisoformat(v) if isinstance(v, str) and re.match(_ODX_DATE_RE, v) else None
        except ValueError:
            date_ok[v] = None
    qd = np.array([date_ok[v] for v in qd_s], dtype=object)
    lab = np.array([date_ok[v] for v in ex_s], dtype=object)
    bad_row = np.array([q is None or e is None for q, e in zip(qd, lab)], dtype=bool)
    for q in {q for q in qd.tolist() if q is not None}:
        if q.year * 100 + q.month != yyyymm:
            raise ValueError(f"{product}_eod_{yyyymm}.txt: quote date {q} outside the file's month")
    rt = t.column("QUOTE_READTIME").to_numpy(zero_copy_only=False)
    readtime_not_1600 = int(sum(1 for r, q in zip(rt, qd_s) if r != f"{q} 16:00"))
    for e in {e for e in lab.tolist() if e is not None}:
        if e.isoformat() not in resolved:
            resolved[e.isoformat()] = odx_resolve_expiry(product, e)
    res = [resolved[e.isoformat()] if e is not None else (None, None, ODX_LABEL_UNMAPPED) for e in lab]
    root = np.array([r[0] for r in res], dtype=object)
    exp = np.array([r[1] for r in res], dtype=object)
    kind = np.array([r[2] for r in res], dtype=object)
    strike, bad_k = _odx_num(t, "STRIKE")
    und, bad_u = _odx_num(t, "UNDERLYING_LAST")
    bad_row |= bad_k | bad_u
    ordinal = np.arange(n, dtype=np.int64)
    sess = {q: _odx_is_session(q) for q in set(qd.tolist()) if q is not None}
    qd_session = np.array([q is None or sess[q] for q in qd], dtype=bool)   # an unparsable date is unparsable_row
    frames, counters = [], {"rows_raw": n, "readtime_not_1600": readtime_not_1600}
    for side_i, side in enumerate(("C", "P")):
        cb, ca, cl, cs, cv, civ, cd, cg, cve, cth, crh = _ODX_SIDE[side]
        vals, bad = {}, bad_row.copy()
        for name, col in (("bid", cb), ("ask", ca), ("last", cl), ("volume", cv), ("iv", civ), ("delta", cd),
                          ("gamma", cg), ("vega", cve), ("theta", cth), ("rho", crh)):
            vals[name], b = _odx_num(t, col)
            bad |= b
        bsz, asz, b = _odx_size(t, cs)
        bad |= b
        bid, ask, last = vals["bid"], vals["ask"], vals["last"]
        with np.errstate(invalid="ignore"):
            empty = ((np.isnan(bid) | (bid == 0)) & (np.isnan(ask) | (ask == 0)) & (np.isnan(last) | (last == 0))) & ~bad
            vol = vals["volume"]
            counters[f"empty_side_{side}"] = int(empty.sum())
            counters[f"empty_side_with_volume_{side}"] = int((empty & (vol > 0)).sum())
            exp_before = np.array([e is not None and q is not None and e < q for e, q in zip(exp, qd)], dtype=bool)
            conds = [
                ("unparsable_row", bad),
                ("non_session_quote_date", ~qd_session),
                ("unmapped_expiry", kind == ODX_LABEL_UNMAPPED),
                ("nonpositive_strike", ~(strike > 0)),
                ("expiry_before_quote", exp_before),
                ("negative_price", (bid < 0) | (ask < 0) | (last < 0)),
                ("negative_size", (bsz < 0) | (asz < 0)),
                ("negative_volume", vol < 0),
                ("crossed_quote", (bid > 0) & (ask > 0) & (bid > ask)),
                ("null_last_with_volume", (vol > 0) & ~(last > 0)),
            ]
        reason = np.full(n, None, dtype=object)
        for name, mask in reversed(conds):
            reason[mask] = name
        keep = ~empty
        f = pd.DataFrame({
            "quote_date": qd[keep], "label": lab[keep], "label_kind": kind[keep], "option_root": root[keep],
            "expiry_date": exp[keep], "cp_flag": side, "strike": strike[keep], "underlying_close": und[keep],
            "bid": bid[keep], "bid_size": bsz[keep], "ask": ask[keep], "ask_size": asz[keep], "last": last[keep],
            "volume": vol[keep], "iv": vals["iv"][keep], "delta": vals["delta"][keep], "gamma": vals["gamma"][keep],
            "theta": vals["theta"][keep], "vega": vals["vega"][keep], "rho": vals["rho"][keep],
            "row": ordinal[keep], "source_seq": yyyymm * ODX_SEQ_MONTH + 2 * ordinal[keep] + side_i,
            "reason": reason[keep],
        })
        frames.append(f)
    return pd.concat(frames, ignore_index=True), counters


def odx_duplicates(f: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Rows that repeat a contract and session after expiry normalisation: the vendor sometimes carries a second chain
    under the last-trading-day label next to the expiration-labelled one (2016-2022, e.g. 2018-12-03 for the 2018-12-21
    monthly, 2018-12-18 for the 2019-01-23 weekly; VIX 2016-2019), with different quotes. The expiration-labelled row is
    kept (else the first by source_seq); the others are returned as ``duplicate`` (quarantined
    ``duplicate_contract_row``). ``monthly_pair`` flags the duplicates of an SPX third-Friday contract (an AM / PM
    reading of such pairs is possible but not supported by the 2022 H2 overlap, where the expiration-labelled chain
    matches the SPX AM series: docs/infra/store.md INFRA-A-000014). Only rows without a quarantine reason take part."""
    ok = f["reason"].isna().to_numpy()
    key = ["quote_date", "option_root", "expiry_date", "cp_flag", "strike"]
    g = f.loc[ok, key + ["label_kind", "source_seq"]]
    duplicate = np.zeros(len(f), dtype=bool)
    monthly_pair = np.zeros(len(f), dtype=bool)
    dup = g.duplicated(key, keep=False)
    if not dup.any():
        return duplicate, monthly_pair
    d = g[dup]
    d = d.assign(_pri=(d["label_kind"] != ODX_LABEL_EXPIRY).astype(int)).sort_values(key + ["_pri", "source_seq"])
    loser = d.duplicated(key, keep="first").to_numpy()
    duplicate[d.index[loser]] = True
    monthly_pair[d.index[loser & (d["option_root"] == "SPX").to_numpy()]] = True
    return duplicate, monthly_pair


def _odx_out_table(f: pd.DataFrame, product: str) -> pa.Table:
    """Kept side rows -> arrow table in the canonical ``options_eod`` schema (column order fixed, no pandas metadata)."""
    prefix, monthly, _weekly, (st_m, st_w) = ODX_PRODUCTS[product]
    n = len(f)
    milli = np.rint(f["strike"].to_numpy() * 1000.0).astype(np.int64)
    stext = {m: strike_text(int(m)) for m in np.unique(milli)}
    exp_iso = [e.isoformat() for e in f["expiry_date"]]
    iid = [f"{prefix}{r}.{e}.{c}.{stext[m]}" for r, e, c, m in zip(f["option_root"], exp_iso, f["cp_flag"], milli)]
    qd = f["quote_date"].to_numpy()
    ev_us = np.array([(q - _EPOCH).days for q in qd], dtype=np.int64) * 86_400_000_000
    av_us = ev_us + int(EOD_AVAILABLE_LAG / pd.Timedelta(microseconds=1))
    far_us = np.full(n, (FAR_FUTURE - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(microseconds=1), dtype=np.int64)
    ts = pa.timestamp("us", tz="UTC")
    last = f["last"].to_numpy()
    close = np.where(last > 0, last, np.nan)
    bid = f["bid"].to_numpy(); ask = f["ask"].to_numpy()
    bid_ok, ask_ok = bid > 0, ask > 0
    iv = f["iv"].to_numpy()
    no_iv = np.isnan(iv)

    def fl(x: np.ndarray, mask: np.ndarray | None = None) -> pa.Array:
        m = np.isnan(x) if mask is None else (mask | np.isnan(x))
        return pa.array(np.where(m, 0.0, x), type=pa.float64(), mask=m)

    def it(x: np.ndarray, typ: pa.DataType, mask: np.ndarray) -> pa.Array:
        m = mask | np.isnan(x)
        return pa.array(np.where(m, 0, x).astype(np.int64), type=pa.int64(), mask=m).cast(typ)

    root = f["option_root"].to_numpy(dtype=object)
    cols: dict[str, pa.Array] = {
        "instrument_id": pa.array(iid, type=pa.string()),
        "event_time": pa.array(ev_us, type=pa.int64()).cast(ts),
        "available_ts": pa.array(av_us, type=pa.int64()).cast(ts),
        "valid_from": pa.array(ev_us, type=pa.int64()).cast(ts),
        "valid_to": pa.array(far_us, type=pa.int64()).cast(ts),
        "knowledge_from": pa.array(av_us, type=pa.int64()).cast(ts),
        "knowledge_to": pa.array(far_us, type=pa.int64()).cast(ts),
        "source": pa.array([ODX_SOURCE] * n, type=pa.string()),
        "source_seq": pa.array(f["source_seq"].to_numpy(dtype=np.int64), type=pa.int64()),
        "bid": fl(bid, ~bid_ok), "bid_size": it(f["bid_size"].to_numpy(), pa.int32(), ~bid_ok),
        "ask": fl(ask, ~ask_ok), "ask_size": it(f["ask_size"].to_numpy(), pa.int32(), ~ask_ok),
        "volume": it(f["volume"].to_numpy(), pa.int64(), np.zeros(n, dtype=bool)),
        "open": fl(close), "high": fl(close), "low": fl(close), "close": fl(close),
        "underlying_close": fl(f["underlying_close"].to_numpy(), ~(f["underlying_close"].to_numpy() > 0)),
        "settlement_time": pa.array(np.where(root == monthly, st_m, st_w).tolist(), type=pa.string()),
        "iv": fl(iv),
        **{g: fl(f[g].to_numpy() * ODX_GREEK_SCALE.get(g, 1.0), no_iv) for g in ("delta", "gamma", "theta", "vega", "rho")},
        "option_root": pa.array(root.tolist(), type=pa.string()),
        "expiry_date": pa.array(list(f["expiry_date"]), type=pa.date32()),
        "cp_flag": pa.array(f["cp_flag"].tolist(), type=pa.string()),
        "strike": pa.array(milli / 1000.0, type=pa.float64()),
        "days_to_expiry": pa.array(np.array([(e - q).days for e, q in zip(f["expiry_date"], qd)], dtype=np.int32)),
        "style": pa.array(["E"] * n, type=pa.string()),
        "root_inferred": pa.array(np.ones(n, dtype=bool)),
    }
    schema = TABLES[EOD_TABLE].schema
    arrays = [cols[fld.name] if fld.name in cols else pa.nulls(n, type=fld.type) for fld in schema]
    return pa.Table.from_arrays(arrays, schema=schema)


def _odx_write_year(tables: list[pa.Table], build: Path) -> int:
    """Write one quote-year of kept rows: one file per (series, year), rows sorted by (event_time, instrument_id,
    source, source_seq) inside the file (the ``write_partitions`` series layout). A partition that already holds
    historicaldata.net rows (SPX / SPXW series, 2022) is rewritten as one merged, sorted file, so the parts of a partition
    stay in event order. Returns the OptionsDX rows written. Memory: the month tables stay chunked; one series at a time
    is gathered and sorted."""
    if not tables:
        return 0
    t = pa.concat_tables(tables)
    year = t.column("event_time")[0].as_py().year
    series = pc.binary_join_element_wise(t.column("option_root"),
                                         pc.utf8_slice_codeunits(pc.cast(t.column("expiry_date"), pa.string()), 0, 7), ".")
    enc = pc.dictionary_encode(series).combine_chunks()
    codes = enc.indices.to_numpy()
    names = [str(x) for x in enc.dictionary.to_pylist()]
    del series, enc
    order = np.argsort(codes, kind="stable")
    cuts = np.flatnonzero(np.diff(codes[order])) + 1
    n = 0
    groups = sorted(zip(np.r_[0, cuts], np.r_[cuts, len(order)]), key=lambda ab: names[codes[order[ab[0]]]])
    for a, b in groups:
        part = t.take(pa.array(order[a:b]))
        part = part.take(pc.sort_indices(part, sort_keys=[("event_time", "ascending"), ("instrument_id", "ascending"),
                                                          ("source", "ascending"), ("source_seq", "ascending")]))
        cnt = part.group_by(["instrument_id", "event_time"]).aggregate([([], "count_all")]).column("count_all")
        if pc.max(cnt).as_py() > 1:
            raise ValueError(f"options_eod / optionsdx: duplicate (contract, session) rows in {names[codes[order[a]]]}")
        d = partition_dir(build, EOD_TABLE, str(part.column("instrument_id")[0].as_py()), year)
        d.mkdir(parents=True, exist_ok=True)
        path = d / "part-000000.parquet"
        if path.exists():   # historicaldata.net rows of the same (series, year): one merged file, sorted as one
            part = pa.concat_tables([pq.read_table(path, schema=part.schema), part])
            part = part.take(pc.sort_indices(part, sort_keys=[("event_time", "ascending"), ("instrument_id", "ascending"),
                                                              ("source", "ascending"), ("source_seq", "ascending")]))
            os.chmod(path, 0o644)
            n -= int(pq.read_metadata(path).num_rows)
        pq.write_table(part.combine_chunks(), path, **PARQUET_KW)
        os.chmod(path, 0o444)
        n += part.num_rows
        del part
    return n


def _odx_overlap_recon(excl: pd.DataFrame, build: Path) -> dict[str, object]:
    """A10: the OptionsDX rows withheld by the overlap rule against the historicaldata.net rows of the same
    (expiry, cp, strike, session), read back from the build directory. Third-Friday rows (root SPX by the inference
    rule) are compared with BOTH hdn roots of that date, which shows which series the vendor's single chain is."""
    if excl.empty:
        return {"rows_compared": 0}
    years = sorted({q.year for q in excl["quote_date"].unique()})
    files = [p for r in EOD_SPX_ROOTS for y in years
             for p in sorted((build / EOD_TABLE).glob(f"series={r}.*/year={y:04d}/part-*.parquet"))]
    cols = ["event_time", "source", "bid", "bid_size", "ask", "ask_size", "close", "volume", "underlying_close", "iv",
            "delta", "gamma", "theta", "vega", "rho", "option_root", "expiry_date", "cp_flag", "strike"]
    h = pa.concat_tables([pq.read_table(p, columns=cols, filters=[("source", "=", EOD_SOURCE)]) for p in files]).to_pandas()
    h = h.drop(columns=["source"])
    h["quote_date"] = h["event_time"].dt.date
    h["strike_m"] = np.rint(h["strike"] * 1000).astype(np.int64)
    e = excl.copy()
    for c, sz in (("bid", "bid_size"), ("ask", "ask_size")):   # vendor 0 = no quote (null in the stored rows)
        e[c] = e[c].where(e[c] > 0)
        e[sz] = e[sz].where(e[c].notna())
    e["last"] = e["last"].where(e["last"] > 0)
    e["strike_m"] = np.rint(e["strike"] * 1000).astype(np.int64)
    key = ["quote_date", "expiry_date", "cp_flag", "strike_m"]

    def rate(a: pd.Series, b: pd.Series, tol: float = 1e-9) -> dict[str, object]:
        m = a.notna() & b.notna()
        k = int(m.sum())
        eq = int(((a[m].astype(float) - b[m].astype(float)).abs() <= tol).sum())
        return {"compared": k, "equal": eq, "rate": (eq / k) if k else None}

    def block(x: pd.DataFrame) -> dict[str, object]:
        v = x
        out = {"rows": int(len(v))}
        out["bid"] = rate(v["bid_x"], v["bid_y"])
        out["ask"] = rate(v["ask_x"], v["ask_y"])
        out["bid_size_first_number"] = rate(v["bid_size_x"], v["bid_size_y"])
        out["ask_size_second_number"] = rate(v["ask_size_x"], v["ask_size_y"])
        out["size_order_swapped_bid_vs_second"] = rate(v["ask_size_x"], v["bid_size_y"])
        out["size_order_swapped_ask_vs_first"] = rate(v["bid_size_x"], v["ask_size_y"])
        out["last_vs_close"] = rate(v["last"], v["close"])
        out["last_vs_close_within_1_tick"] = rate(v["last"], v["close"], 0.05 + 1e-9)
        out["last_vs_close_where_traded_today"] = rate(v.loc[v["volume_y"].fillna(0) > 0, "last"],
                                                       v.loc[v["volume_y"].fillna(0) > 0, "close"])
        out["volume"] = rate(v["volume_x"], v["volume_y"])
        out["underlying"] = rate(v["underlying_close_x"], v["underlying_close_y"], 0.005)
        out["underlying_abs_diff_p50"] = _q(v["underlying_close_x"] - v["underlying_close_y"])
        same = ((v["bid_x"] - v["bid_y"]).abs() <= 1e-9) & ((v["ask_x"] - v["ask_y"]).abs() <= 1e-9)
        out["size_on_identical_quotes"] = {
            "rows": int(same.sum()),
            "first_number_is_bid_size": rate(v.loc[same, "bid_size_x"], v.loc[same, "bid_size_y"]),
            "second_number_is_ask_size": rate(v.loc[same, "ask_size_x"], v.loc[same, "ask_size_y"]),
            "first_number_is_ask_size": rate(v.loc[same, "bid_size_x"], v.loc[same, "ask_size_y"]),
            "second_number_is_bid_size": rate(v.loc[same, "ask_size_x"], v.loc[same, "bid_size_y"])}
        out["iv_ratio_p50"] = _q(v["iv_x"] / v["iv_y"])
        for g in ("delta", "gamma", "theta", "vega", "rho"):
            out[f"{g}_ratio_p50_vendor_units"] = _q(v[f"{g}_x"] / v[f"{g}_y"])
            out[f"{g}_ratio_p50_stored_units"] = _q(v[f"{g}_x"] * ODX_GREEK_SCALE.get(g, 1.0) / v[f"{g}_y"])
        return out

    res: dict[str, object] = {"rule": "join on (session, expiry, cp, strike); OptionsDX (x) vs historicaldata.net (y); "
                                      "rates over rows where both values are present; sizes compared on rows with the "
                                      "matching quote present on both sides"}
    by: dict[str, object] = {}
    for odx_root in EOD_SPX_ROOTS:
        sub = e[e["option_root"] == odx_root]
        for h_root in EOD_SPX_ROOTS:
            if odx_root == "SPXW" and h_root == "SPX":
                continue
            j = sub.merge(h[h["option_root"] == h_root], on=key, how="inner")
            if len(j):
                by[f"optionsdx_{odx_root}_vs_hdn_{h_root}"] = {"keys_optionsdx": int(len(sub)), **block(j)}
    res["by_root"] = by
    j_all = e[key].merge(h[key].drop_duplicates(), on=key, how="left", indicator=True)
    res["optionsdx_rows_withheld"] = int(len(e))
    res["optionsdx_rows_without_hdn_partner"] = int((j_all["_merge"] == "left_only").sum())
    return res


def _rss_gb() -> float:
    try:
        return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e9
    except (OSError, ValueError):
        return float("nan")


def _q(x: pd.Series) -> float | None:
    x = x.replace([np.inf, -np.inf], np.nan).dropna()
    return None if x.empty else round(float(x.median()), 6)


def build_optionsdx(raw: Path, build: Path, quarantined: list[pd.DataFrame]) -> int:
    """OptionsDX month files -> ``options_eod`` rows (source ``optionsdx.options_eod``). Streams one month file at a
    time and writes one quote-year at a time (bounded memory). Runs after ``build_options_eod``: (root, session) pairs
    the historicaldata.net source already holds are withheld (overlap rule) and reconciled instead. A raw store without
    ``optionsdx/`` builds nothing."""
    files = odx_files(raw)
    if not files:
        READER_NOTES[ODX_SOURCE] = {"present": False}
        return 0
    n_written = 0
    counters: dict[str, int] = {}
    q_counts: dict[str, int] = {}
    q_by_product: dict[str, dict[str, int]] = {}
    rows_by_root_year: dict[str, dict[str, int]] = {}
    sessions_by_root: dict[str, set[dt.date]] = {}
    label_kinds: dict[str, dict[str, int]] = {}
    unmapped_labels: dict[str, int] = {}
    monthly_dups = 0
    withheld: list[pd.DataFrame] = []
    withheld_by_root: dict[str, int] = {}
    resolved: dict[str, dict[str, tuple[str | None, dt.date | None, str]]] = {p: {} for p in ODX_PRODUCTS}
    year_tables: list[pa.Table] = []
    cur: tuple[str, int] | None = None
    for prod, year, month, path in files:
        if cur is not None and cur != (prod, year):
            n_written += _odx_write_year(year_tables, build)
            year_tables = []
        cur = (prod, year)
        t = read_odx_month(path)
        f, cnt = odx_side_rows(t, prod, year * 100 + month, resolved[prod])
        del t
        for k, v in cnt.items():
            counters[k] = counters.get(k, 0) + v
        duplicate, monthly_pair = odx_duplicates(f)
        f.loc[duplicate, "reason"] = "duplicate_contract_row"
        monthly_dups += int(monthly_pair.sum())
        for k, v in f.groupby(["label_kind"]).size().items():
            k0 = k[0] if isinstance(k, tuple) else k
            label_kinds.setdefault(prod, {})[str(k0)] = label_kinds.setdefault(prod, {}).get(str(k0), 0) + int(v)
        um = f["label_kind"] == ODX_LABEL_UNMAPPED
        for v, c in f.loc[um, "label"].astype(str).value_counts().items():
            unmapped_labels[f"{prod}:{v}"] = unmapped_labels.get(f"{prod}:{v}", 0) + int(c)
        ev_days = np.array([(q - _EPOCH).days if q is not None else 0 for q in f["quote_date"]], dtype=np.int64)
        ev = pd.Series(pd.to_datetime(ev_days * 86_400_000_000, unit="us", utc=True)).astype("datetime64[us, UTC]")
        keep_cut = _cutoff_mask(ev, "build_optionsdx")
        bad = f["reason"].notna().to_numpy() & keep_cut
        if bad.any():
            qb = f[bad]
            ids = [f"{ODX_PRODUCTS[prod][0]}{r}.{e.isoformat()}.{c}.{strike_text(int(round(k * 1000)))}"
                   if r is not None and e is not None and k == k and k > 0 else f"{ODX_DIR}/{prod}:{l}"
                   for r, e, c, k, l in zip(qb["option_root"], qb["expiry_date"], qb["cp_flag"], qb["strike"], qb["label"])]
            evq = ev[bad].reset_index(drop=True)
            q = _contract_frame(pd.Series(ids, dtype="string"), evq, evq + EOD_AVAILABLE_LAG, ODX_SOURCE,
                                qb["source_seq"].to_numpy())
            q["table"] = EOD_TABLE
            last = qb["last"].to_numpy()
            for col in ("open", "high", "low", "close"):
                q[col] = last
            q["volume"] = qb["volume"].to_numpy()
            q["bid"] = qb["bid"].to_numpy()
            q["ask"] = qb["ask"].to_numpy()
            q["settle"] = np.nan
            q["reason"] = qb["reason"].to_numpy()
            q["salvaged"] = False
            rel = path.relative_to(raw).as_posix()
            q["raw_row_ref"] = [f"{rel}#row={int(r)}:{c}" for r, c in zip(qb["row"], qb["cp_flag"])]
            quarantined.append(q)
            for r, c in qb["reason"].value_counts().items():
                q_counts[str(r)] = q_counts.get(str(r), 0) + int(c)
                q_by_product.setdefault(prod, {})[str(r)] = q_by_product.setdefault(prod, {}).get(str(r), 0) + int(c)
        good = f["reason"].isna().to_numpy() & keep_cut
        g = f[good]
        over = np.array([qd in EOD_SESSIONS_BY_ROOT.get(r, ()) for r, qd in zip(g["option_root"], g["quote_date"])],
                        dtype=bool)
        if over.any():
            w = g[over]
            withheld.append(w.drop(columns=["reason", "label", "label_kind", "row"]))
            for r, c in w["option_root"].value_counts().items():
                withheld_by_root[str(r)] = withheld_by_root.get(str(r), 0) + int(c)
            g = g[~over]
        if len(g):
            g = g.reset_index(drop=True)
            year_tables.append(_odx_out_table(g, prod))
            for (r, y), c in g.assign(_y=[q.year for q in g["quote_date"]]).groupby(["option_root", "_y"]).size().items():
                rows_by_root_year.setdefault(str(r), {})[str(y)] = rows_by_root_year.setdefault(str(r), {}).get(str(y), 0) + int(c)
            for r, s in g.groupby("option_root")["quote_date"]:
                sessions_by_root.setdefault(str(r), set()).update(s.tolist())
        del f, g
        if month == 12:
            print(f"    optionsdx {prod} {year}: through {year}-12, rss {_rss_gb():.2f} GB", file=sys.stderr)
    n_written += _odx_write_year(year_tables, build)
    year_tables = []
    print(f"    optionsdx written: {n_written:,} rows, rss {_rss_gb():.2f} GB", file=sys.stderr)
    overlap = _odx_overlap_recon(pd.concat(withheld, ignore_index=True) if withheld else pd.DataFrame(), build)
    del withheld
    roots = {r: {"rows": int(sum(v.values())), "rows_by_year": dict(sorted(v.items())),
                 "sessions": len(sessions_by_root.get(r, ())),
                 "date_range": [str(min(sessions_by_root[r])), str(max(sessions_by_root[r]))] if sessions_by_root.get(r) else None,
                 "instrument_prefix": ODX_PRODUCTS["vix" if r in VIX_OPTION_ROOTS else "spx"][0]}
             for r, v in sorted(rows_by_root_year.items())}
    labels_ltd = {p: sorted(k for k, (_r, _e, kd) in v.items() if kd == ODX_LABEL_LTD) for p, v in resolved.items()}
    READER_NOTES[ODX_SOURCE] = {
        "present": True, "files": len(files),
        "rows_raw_vendor": int(counters.get("rows_raw", 0)),
        "side_rows_candidate": int(2 * counters.get("rows_raw", 0)),
        "empty_side": {"C": counters.get("empty_side_C", 0), "P": counters.get("empty_side_P", 0),
                       "with_volume_gt_0": counters.get("empty_side_with_volume_C", 0) + counters.get("empty_side_with_volume_P", 0)},
        "rows_kept": int(n_written),
        "rows_quarantined": int(sum(q_counts.values())),
        "rows_quarantined_by_reason": dict(sorted(q_counts.items())),
        "rows_quarantined_by_product": {k: dict(sorted(v.items())) for k, v in sorted(q_by_product.items())},
        "overlap_withheld_rows": int(sum(withheld_by_root.values())),
        "overlap_withheld_by_root": dict(sorted(withheld_by_root.items())),
        "overlap_rule": ("historicaldata.options_eod stays canonical for every (root, session) it holds (SPX and SPXW, "
                         "2022-07-01 .. 2022-12-30); OptionsDX rows of those pairs are not written and are only "
                         "reconciled (overlap_reconciliation)"),
        "overlap_reconciliation": overlap,
        "roots": roots,
        "side_rows_by_label_kind": {k: dict(sorted(v.items())) for k, v in sorted(label_kinds.items())},
        "duplicate_rows_of_spx_monthly_contracts": int(monthly_dups),
        "vendor_labels_last_trading_day": {p: {"count": len(v), "first": v[0] if v else None, "last": v[-1] if v else None}
                                           for p, v in labels_ltd.items()},
        "unmapped_label_side_rows": dict(sorted(unmapped_labels.items())),
        "readtime_not_1600": int(counters.get("readtime_not_1600", 0)),
        "root_rule": odx_resolve_expiry.__doc__.split("\n\n", 1)[1].strip().replace("\n    ", " "),
        "source_seq_rule": "YYYYMM * 100,000,000 + 2 * (0-based row ordinal in the month file) + side (C = 0, P = 1)",
        "value_rules": {
            "bid / ask": "vendor value; 0 or blank = no quote -> null (and its size null), as in the historicaldata.net rows",
            "bid_size / ask_size": "the vendor SIZE string '<bid size> x <ask size>' (order confirmed on the overlap: "
                                   "overlap_reconciliation)",
            "close": "vendor LAST (> 0, else null): the last trade price the vendor holds, which can be days old (a "
                     "last without volume that day is common); stored as a flat row open = high = low = close (the "
                     "close-only convention of VVIX / SKEW / SPX.SET: the judge's A6 rule rejects partial-null OHLC). "
                     "It is NOT a session OHLC.",
            "volume": "vendor volume (blank -> null)",
            "iv / greeks": "vendor values per side; greeks are null where the vendor IV is blank (the vendor writes "
                           "placeholder greeks such as delta -1 / gamma 0 there); iv decimal, delta / gamma as written, "
                           "theta x 365 (vendor per day -> per year), vega and rho x 100 (vendor per vol / rate point "
                           "-> per 1.00), the historicaldata.net units (ratios in overlap_reconciliation)",
            "underlying_close": "UNDERLYING_LAST at the 16:00 ET snapshot (SPX product: SPX index, VIX product: VIX index)",
            "not available": "open_interest, iv_bid, iv_ask, iv_flag, trade_vwap, transactions, multileg_volume, "
                             "active_minutes, last_trade_date (null)",
            "settlement_time / style": "SPX AM, SPXW PM, VIX and VIXW AM; style E",
        },
        "snapshot_time": ("QUOTE_READTIME = '<date> 16:00' on every row: a 16:00 ET snapshot, 15 minutes before the 16:15 "
                          "index-option close, so last / bid / ask can differ from a closing record"),
        "partitioning": "options_eod/series=<root>.<YYYY-MM of expiry>/year=<YYYY of quote date>/part-000000.parquet "
                        "(one file per series and quote-year; merged with the historicaldata.net rows where both exist)",
        "quarantine_rule": ODX_QUARANTINE_RULE,
        "raw_checksum_list": raw_sums_list(raw, files[0][3].relative_to(raw).as_posix()),
        "known_limitations": [
            "root inferred from the expiry calendar (root_inferred = true); before 2022-07 a third-Friday SPX row is "
            "assumed to be the AM series, as on the 2022 H2 overlap (overlap_reconciliation); the vendor never carries "
            "the third-Friday SPXW PM chain separately there",
            "no open interest; close is the vendor last (may be stale), not a closing print",
            "available_ts is ASSUMED (+86,401 s): the vendor bundle was compiled long after every quote date",
        ],
    }
    return n_written


MPS_INSTRUMENT = "MPS.FOMC"
MPS_VINTAGES = {
    "frbsf.mps_fomc_update_2023": ("MPS.FOMC", "frbsf-2024-10-11 (FOMC (update 2023) sheet; change log: 2022-04-28 "
                                                "initial release, 2022-05-09, 2022-08-15 de-meaned PCA, 2024-10-11 update 2020-2023)"),
    "frbsf.mps_fomc_original": ("MPS.FOMC@original", "frbsf-2022-08-15 (FOMC (original) sheet: the paper's 1988-2019 "
                                                       "sample as published after the 2022-08-15 PCA fix)"),
}
_MPS_SHEET_COLUMNS = ["Date", "Time", "Unscheduled", "FF1", "FF2", "ED1", "ED2", "ED3", "ED4", "SP500", "SP500 emini",
                      "TNOTE02", "TNOTE05", "TNOTE10", "TBOND", "MPS", "MPS_ORTH", "NFP_SURP", "NFP_12M", "SP500_3M",
                      "SLOPE_3M", "BCOM_3M", "TR_SKEW", "highlighted_in_source"]
_MPS_NUMERIC = dict(zip(_MPS_SHEET_COLUMNS[3:23], MPS_SERIES))
#: ASSUMED earliest availability of a same-day surprise (America/New_York wall time)
MPS_AVAILABLE_ET = "15:00"
MPS_WINDOW_AFTER = pd.Timedelta(minutes=30)


def _parse_time_ampm(t: pd.Series) -> pd.Series:
    """'2:00pm' / '11:30am' -> minutes since midnight (raises on anything else)."""
    m = t.str.extract(r"^(\d{1,2}):(\d{2})(am|pm)$")
    if m.isna().any(axis=None):
        raise ValueError(f"unparseable announcement time(s): {sorted(set(t[m.isna().any(axis=1)]))}")
    hour = m[0].astype(int) % 12 + np.where(m[2] == "pm", 12, 0)
    return hour * 60 + m[1].astype(int)


def _fomc_calendar_dates(raw: Path) -> pd.DataFrame:
    before = dict(ROWS_DROPPED_AFTER_CUTOFF)
    cal = read_macro_calendar(raw)
    ROWS_DROPPED_AFTER_CUTOFF.clear()
    ROWS_DROPPED_AFTER_CUTOFF.update(before)  # a helper read of the calendar, counted once by read_macro_calendar
    cal = cal[cal["instrument_id"] == "MACRO.FOMC"]
    ny = pd.to_datetime(cal["event_ts"], utc=True).dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
    df = pd.DataFrame({"day": ny.to_numpy(), "calendar_event_ts": cal["event_ts"].to_numpy(),
                       "calendar_scheduled": cal["scheduled"].to_numpy()})
    if df["day"].duplicated().any():
        raise ValueError("macro_events: two FOMC rows on one date")
    return df.sort_values("day", ignore_index=True)


def _read_mps_sheet(raw: Path, source: str, calendar: pd.DataFrame) -> pd.DataFrame:
    spec = SOURCES[source]
    (path,) = sorted(raw.glob(spec.raw_files))
    instrument, vintage = MPS_VINTAGES[source]
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(df.columns) != _MPS_SHEET_COLUMNS:
        raise ValueError(f"{path.name}: columns {list(df.columns)} != {_MPS_SHEET_COLUMNS}")
    dates = pd.to_datetime(df["Date"], format="%Y-%m-%d")
    if not dates.is_monotonic_increasing:
        raise ValueError(f"{path.name}: dates not sorted")
    minutes = _parse_time_ampm(df["Time"])
    local = dates + pd.to_timedelta(minutes, unit="m")
    ann = local.dt.tz_localize("America/New_York", ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")
    df, dates, ann, seq = _take(_cutoff_mask(ann, path.name), df, dates, ann, pd.Series(np.arange(len(df))))
    if not df["Unscheduled"].isin(["0", "1"]).all() or not df["highlighted_in_source"].isin(["", "1"]).all():
        raise ValueError(f"{path.name}: Unscheduled must be 0/1 and highlighted_in_source blank/1")
    floor = _local_time_on_date(dates, MPS_AVAILABLE_ET, "America/New_York")
    avail = pd.concat([floor, ann + MPS_WINDOW_AFTER], axis=1).max(axis=1)
    out = _contract_frame(instrument, ann, avail, source, seq.to_numpy())
    out["announcement_time_et"] = df["Time"].to_numpy()
    out["unscheduled"] = (df["Unscheduled"] == "1").to_numpy()
    for src, dst in _MPS_NUMERIC.items():
        col = df[src].replace({"NA": "", "NaN": ""})
        out[dst] = pd.to_numeric(col.where(col != "", None), errors="raise").astype("float64").to_numpy()
    out["highlighted"] = (df["highlighted_in_source"] == "1").to_numpy()
    out["vintage"] = vintage
    # join to the macro_events FOMC calendar on the New-York date (the calendar starts 2008-01)
    j = pd.DataFrame({"day": dates.to_numpy()}).merge(calendar, on="day", how="left")
    out["calendar_event_ts"] = pd.to_datetime(j["calendar_event_ts"], utc=True).astype("datetime64[us, UTC]").to_numpy()
    out["calendar_scheduled"] = j["calendar_scheduled"].astype("boolean").to_numpy()
    return out


def read_macro_surprises(raw: Path) -> pd.DataFrame:
    """FRBSF Bauer-Swanson FOMC-level surprises (both sheets) -> ``macro_surprises``.

    Point in time (ASSUMED): ``available_ts`` = max(announcement day 15:00 America/New_York, announcement + 30 min).
    The join to ``macro_events`` and the overlap agreement between the two sheets are recorded in
    ``READER_NOTES["frbsf.mps_fomc_update_2023"]`` (manifest ``sources[...].reader``)."""
    calendar = _fomc_calendar_dates(raw)
    upd = _read_mps_sheet(raw, "frbsf.mps_fomc_update_2023", calendar)
    orig = _read_mps_sheet(raw, "frbsf.mps_fomc_original", calendar)
    cal_start = calendar["day"].min()
    note: dict[str, object] = {"calendar_start": cal_start.date().isoformat()}
    for label, df in (("update_2023", upd), ("original", orig)):
        day = df["event_time"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
        in_range = day >= cal_start
        unmatched = sorted(set(day[in_range & df["calendar_event_ts"].isna()].dt.strftime("%Y-%m-%d")))
        cal_days = set(calendar["day"].dt.strftime("%Y-%m-%d"))
        cal_upto = {d for d in cal_days if d <= day.max().strftime("%Y-%m-%d")}
        missing = sorted(cal_upto - set(day.dt.strftime("%Y-%m-%d")))
        note[label] = {
            "rows": int(len(df)), "first": day.iloc[0].date().isoformat(), "last": day.iloc[-1].date().isoformat(),
            "rows_from_calendar_start": int(in_range.sum()),
            "matched_calendar_rows": int((in_range & df["calendar_event_ts"].notna()).sum()),
            "surprise_dates_not_in_calendar": unmatched,
            "calendar_fomc_dates_without_surprise": missing,
        }
    # overlap agreement (A10-style): rows with the same announcement instant in both sheets
    key = ["event_time"]
    m = upd.merge(orig, on=key, suffixes=("_u", "_o"))
    agree: dict[str, object] = {"rows_common": int(len(m)), "rows_update_only": int(len(upd) - len(m)),
                                "rows_original_only": int(len(orig) - len(m)), "columns": {}}
    for c in MPS_SERIES:
        a, b = m[f"{c}_u"].to_numpy(), m[f"{c}_o"].to_numpy()
        both = ~np.isnan(a) & ~np.isnan(b)
        diff = np.abs(a[both] - b[both])
        agree["columns"][c] = {"compared": int(both.sum()), "max_abs_diff": float(diff.max()) if both.any() else None,
                               "within_1e-6": int((diff <= 1e-6).sum()), "null_in_one_only": int((np.isnan(a) != np.isnan(b)).sum())}
    agree["rule"] = ("the update sheet re-estimates the MPS principal component on 1988-2023 and revises MPS/MPS_ORTH "
                     "and the predictor columns slightly; the raw futures changes (FF, ED, SP500, TNOTE, TBOND) are the "
                     "same inputs up to float formatting. Informational: not a publication gate")
    note["overlap"] = agree
    READER_NOTES["frbsf.mps_fomc_update_2023"] = note
    return pd.concat([upd, orig], ignore_index=True)


TFF_INSTRUMENTS = {"13874A": "CFTC.ES", "13874+": "CFTC.ES_CONS", "1170E1": "CFTC.VX"}
#: release wall time (America/New_York) of the weekly Commitments of Traders reports
CFTC_RELEASE_ET = "15:30"
#: federal shutdown backlogs: reports with an as-of date in [start, end] are ASSUMED available at `release`
#: (15:30 America/New_York); conservative, the catch-up schedules were not fetched (raw/cftc/PROVENANCE.md has none)
CFTC_EMBARGOES: tuple[tuple[str, str, str], ...] = (
    ("2013-10-01", "2013-10-29", "2013-11-08"),
    ("2018-12-24", "2019-03-12", "2019-03-15"),
)


def us_federal_holidays(start: str | pd.Timestamp, end: str | pd.Timestamp) -> pd.DatetimeIndex:
    from pandas.tseries.holiday import USFederalHolidayCalendar

    return pd.DatetimeIndex(USFederalHolidayCalendar().holidays(pd.Timestamp(start), pd.Timestamp(end)))


def cftc_release_days(as_of: pd.Series) -> pd.Series:
    """ASSUMED CFTC release day (naive date) of the report with as-of date ``as_of`` (naive midnight):
    the Friday of the as-of week, or, when a US federal holiday falls in (as_of, Friday], the next
    business day after that Friday (weekends and federal holidays skipped). Shutdown embargo windows
    (``CFTC_EMBARGOES``) override."""
    d = pd.to_datetime(as_of).dt.normalize()
    if d.empty:
        return d
    if (d.dt.day_of_week > 4).any():
        raise ValueError("CFTC as-of date on a weekend")
    hol = us_federal_holidays(d.min() - pd.Timedelta(days=14), d.max() + pd.Timedelta(days=30))
    hol_set = set(hol)
    friday = d + pd.to_timedelta(4 - d.dt.day_of_week, unit="D")
    out = []
    for a, f in zip(d, friday):
        delayed = any(a < h <= f for h in hol)
        r = f
        if delayed:
            r = f + pd.Timedelta(days=1)
            while r.weekday() > 4 or r in hol_set:
                r += pd.Timedelta(days=1)
        for lo, hi, rel in CFTC_EMBARGOES:
            if pd.Timestamp(lo) <= a <= pd.Timestamp(hi):
                r = max(r, pd.Timestamp(rel))
        out.append(r)
    return pd.Series(out, index=d.index, dtype="datetime64[ns]")


def cftc_release_ts(as_of: pd.Series) -> pd.Series:
    """``cftc_release_days`` at 15:30 America/New_York, in UTC."""
    return _local_time_on_date(cftc_release_days(as_of), CFTC_RELEASE_ET, "America/New_York")


def read_cftc_tff(raw: Path) -> pd.DataFrame:
    """CFTC TFF futures-only extract (ES / VIX rows) -> ``positioning_weekly``; all 87 columns typed."""
    spec = SOURCES["cftc.tff_futures_only"]
    (path,) = sorted(raw.glob(spec.raw_files))
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    expected = [*(c for c, _ in TFF_COLUMNS), "source_file"]
    got = [c.lower() for c in df.columns]
    if len(got) > 2:
        got[2] = "report_date"
    if got != expected:
        raise ValueError(f"{path.name}: unexpected columns {list(df.columns)[:5]}...")
    df.columns = expected
    codes = df["cftc_contract_market_code"]
    unknown = sorted(set(codes) - set(TFF_INSTRUMENTS))
    if unknown:
        raise ValueError(f"{path.name}: unexpected CFTC contract codes {unknown}")
    report = pd.to_datetime(df["report_date"], format="%Y-%m-%d")
    yymmdd = pd.to_datetime(df["as_of_date_in_form_yymmdd"], format="%y%m%d")
    if (report != yymmdd).any():
        raise ValueError(f"{path.name}: Report_Date and As_of_Date disagree")
    df, report, seq = _take(_cutoff_mask(report.dt.tz_localize("UTC"), path.name), df, report, pd.Series(np.arange(len(df))))
    inst = df["cftc_contract_market_code"].map(TFF_INSTRUMENTS)
    if pd.DataFrame({"i": inst, "d": report}).duplicated().any():
        raise ValueError(f"{path.name}: duplicate (contract, report date)")
    ev = report.dt.tz_localize("UTC")
    avail = cftc_release_ts(report)
    out = _contract_frame(inst, ev, avail, spec.name, seq.to_numpy())
    for col, typ in TFF_COLUMNS:
        raw_col = df[col]
        if col == "report_date":
            out[col] = ev.astype("datetime64[us, UTC]").to_numpy()
        elif pa.types.is_string(typ):
            out[col] = raw_col.to_numpy()
        else:
            num = pd.to_numeric(raw_col.where(~raw_col.isin([".", ""]), None), errors="raise").astype("float64")
            if pa.types.is_integer(typ):
                if ((num.dropna() % 1) != 0).any():
                    raise ValueError(f"{path.name}: non-integer value in {col}")
                out[col] = num.astype("Int64").to_numpy()
            else:
                out[col] = num.to_numpy()
    out["source_file"] = df["source_file"].to_numpy()
    delay = (avail - ev).dt.total_seconds()
    READER_NOTES[spec.name] = {
        "instruments": {v: {"code": k, "rows": int((inst == v).sum()),
                            "first": report[inst == v].min().date().isoformat(), "last": report[inst == v].max().date().isoformat()}
                        for k, v in TFF_INSTRUMENTS.items()},
        "as_of_weekday_counts": {str(k): int(v) for k, v in report.dt.day_of_week.value_counts().sort_index().items()},
        "release_rule": ("Friday of the as-of week 15:30 America/New_York; a US federal holiday in (as-of, Friday] moves "
                         "the release to the next business day after that Friday (ASSUMED; raw files carry no release "
                         "date); shutdown embargoes " + "; ".join(f"[{lo}..{hi}] -> {rel}" for lo, hi, rel in CFTC_EMBARGOES)),
        "rows_delayed_past_friday": int((cftc_release_days(report) != report + pd.to_timedelta(4 - report.dt.day_of_week, unit="D")).sum()),
        "delay_days": {"min": float(delay.min() / 86400), "max": float(delay.max() / 86400)},
    }
    return out


READERS: tuple[Callable[[Path], pd.DataFrame], ...] = (
    read_spx_1m, read_es_1m, read_es_hf_1m, read_vix_daily, read_vx_contracts, read_vx_cont_daily, read_vx_statistics,
    read_macro_calendar, read_es_fut_daily, read_cboe_indices, read_macro_surprises, read_cftc_tff, read_spx_set,
    read_opra_spx_daily,
)
#: readers that yield one frame per instrument group (whole instruments, disjoint from every other
#: reader); each frame is quarantined, stamped and written on its own (bounded RAM)
STREAM_READERS: tuple[Callable[[Path], Iterator[pd.DataFrame]], ...] = (iter_es_fut_1m,)

# --------------------------------------------------------------------------------------
# quarantine (A6) + session_phase stamping (A5)
# --------------------------------------------------------------------------------------

HF_ES_INSTRUMENT = "ES.c.0@hf"
#: canonical instrument id -> sessions.py instrument name (bars tables only)
SESSION_INSTRUMENT = {"SPX": "SPX", "ES.c.0": "ES_c0", HF_ES_INSTRUMENT: "ES_c0"}


def session_instrument(instrument_id: str) -> str:
    """sessions.py name of a bars instrument (dated ``ES.F.<expiry>`` ids are their own rules)."""
    if instrument_id.startswith(ES_FUT_PREFIX):
        return instrument_id
    return SESSION_INSTRUMENT[instrument_id]
OHLC = ("open", "high", "low", "close")
#: sources whose zero-volume rows with untrustworthy OHLC are kept as no-trade rows (see split_quarantine)
SALVAGE_SOURCES = frozenset({"cboe.vx_contracts"})
#: trade-bar sources (a vendor bar exists only when something traded): volume 0 is a defect -> quarantine
ZERO_VOLUME_QUARANTINE_SOURCES = frozenset({OPTION_SOURCE})
QUARANTINE_DIR = "quarantine"
QUARANTINE_FILE = "quarantine.parquet"


def ohlc_reasons(df: pd.DataFrame) -> np.ndarray:
    """Per row: the first violated OHLC invariant (object array, ``None`` = row is valid).

    Valid = every price > 0 and low <= min(open, close) <= max(open, close) <= high, volume >= 0,
    or a no-trade row: all four OHLC null with volume null/0 (documented, kept)."""
    o, h, lo, c = (df[k].to_numpy(dtype="float64", na_value=np.nan) for k in OHLC)
    vol = df["volume"].to_numpy(dtype="float64", na_value=np.nan) if "volume" in df else np.full(len(df), np.nan)
    nulls = np.stack([np.isnan(o), np.isnan(h), np.isnan(lo), np.isnan(c)])
    all_null, any_null = nulls.all(axis=0), nulls.any(axis=0)
    v0 = np.nan_to_num(vol, nan=0.0)
    with np.errstate(invalid="ignore"):
        conds = [
            ("partial_null_ohlc", any_null & ~all_null),
            ("null_ohlc_with_volume", all_null & (v0 > 0)),
            ("nonpositive_price", (np.nan_to_num(np.stack([o, h, lo, c]), nan=1.0) <= 0).any(axis=0)),
            ("low_above_open_close", lo > np.minimum(o, c)),
            ("open_close_above_high", np.maximum(o, c) > h),
            ("negative_volume", v0 < 0),
        ]
        if "source" in df:
            trade_bar = df["source"].isin(ZERO_VOLUME_QUARANTINE_SOURCES).to_numpy(dtype=bool)
            conds.append(("zero_volume_trade_bar", trade_bar & ~all_null & (v0 == 0)))
        if "settle" in df:
            st = df["settle"].to_numpy(dtype="float64", na_value=np.nan)
            conds.append(("nonpositive_settle", np.nan_to_num(st, nan=1.0) <= 0))
    out = np.full(len(df), None, dtype=object)
    for name, mask in reversed(conds):  # reversed so the first listed reason wins
        out[mask] = name
    return out


def split_quarantine(df: pd.DataFrame, raw: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split one source frame into (canonical rows, quarantine rows).

    A row violating an OHLC invariant is copied, with its raw values, to the quarantine frame
    (columns: the nine contract columns, ``table``, raw prices/volume/settle, ``reason``, ``salvaged``,
    ``raw_row_ref``). It is excluded from the canonical fact table, except for **zero-volume rows of
    SALVAGE_SOURCES** (Cboe VX: 0.0000 placeholders next to a valid settle/open interest): there the
    vendor prints are untrustworthy but nothing traded, so the canonical row is kept with all four
    OHLC nulled (a no-trade row; settle/open interest/EFP kept) and the quarantine copy has
    ``salvaged=True``. Rows with volume > 0 are never salvaged. All-null OHLC with volume 0/null
    are valid no-trade rows and stay untouched."""
    if not all(k in df for k in OHLC):
        return df, df.iloc[0:0].copy()
    reasons = ohlc_reasons(df)
    bad = np.array([r is not None for r in reasons])
    if not bad.any():
        return df, df.iloc[0:0].copy()
    vol = df["volume"].to_numpy(dtype="float64", na_value=np.nan) if "volume" in df else np.full(len(df), np.nan)
    salvage = bad & (np.nan_to_num(vol, nan=0.0) == 0) & df["source"].isin(SALVAGE_SOURCES).to_numpy()
    q = df.loc[bad, [*CONTRACT_COLUMNS]].copy()
    q["table"] = SOURCES[str(df["source"].iloc[0])].table
    for col in (*OHLC, "settle", "volume"):
        q[col] = df.loc[bad, col].astype("float64").to_numpy() if col in df else np.nan
    q["reason"] = reasons[bad]
    q["salvaged"] = salvage[bad]
    q["raw_row_ref"] = _raw_refs(df.loc[bad], raw)
    clean = df.loc[~bad | salvage].copy()
    fix = clean.index.isin(df.index[salvage])
    for col in OHLC:
        clean.loc[fix, col] = np.nan
    return clean, q.reset_index(drop=True)


def _raw_refs(bad: pd.DataFrame, raw: Path | None) -> list[str]:
    spec = SOURCES[str(bad["source"].iloc[0])]
    if "_raw_file" in bad:
        files = bad["_raw_file"].tolist()
    else:
        hit = source_files(raw, spec.raw_files) if raw is not None else []
        rel = hit[0].relative_to(raw).as_posix() if len(hit) == 1 and raw is not None else spec.raw_files
        files = [rel] * len(bad)
    return [f"{f}#row={int(n)}" for f, n in zip(files, bad["source_seq"])]


def stamp_session_phase(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """Add ``session_phase``: ``sessions.classify_session`` at event_time for the bars tables, the
    constant 'rth' for daily tables (a daily record summarises the regular session)."""
    if "session_phase" not in TABLES[table].value_columns:
        return df
    if table in ("bars_1m", "secondary_bars"):
        phase = np.full(len(df), "closed", dtype=object)
        inst = df["instrument_id"].to_numpy(dtype=object)
        for name in np.unique(inst):
            m = inst == name
            phase[m] = sessions.classify_sessions(session_instrument(str(name)), pd.DatetimeIndex(df["event_time"][m]))
        df["session_phase"] = pd.Series(phase, index=df.index, dtype="string")
    else:
        df["session_phase"] = pd.Series(["rth"] * len(df), index=df.index, dtype="string")
    return df


ES_DATA_START, ES_DATA_END = "2010-06-07", "2025-06-30"


@dataclass(frozen=True)
class EsFutDays:
    """What the ingest learned about one dated contract's bars (for the A5 explained-gap entries)."""
    instrument: str
    symbol: str
    rth_days: frozenset[dt.date]   # New-York dates with at least one rth bar


def _cmes_sessions(start: dt.date, end: dt.date) -> list[dt.date]:
    import exchange_calendars as xc

    cal = xc.get_calendar("CMES")
    return [ts.date() for ts in cal.sessions_in_range(pd.Timestamp(start), pd.Timestamp(end))]


def _no_rth_venue_entry(instrument: str, d: dt.date) -> dict[str, object] | None:
    """The day-level explained entry for a CME-scheduled ES day on which the venue rules expect **zero**
    ``rth`` bars for ``instrument``: NYSE holidays (RTH = NYSE regular hours) and, for ES.c.0, quarterly-
    expiry Fridays (the expiring contract stops trading at 08:30 CT = 09:30 ET; the RTH session of that day
    belongs to the next dated contract ES.F.<next expiry>). ``None`` when the expectation is not 0 or no
    sourced rule applies (the day stays unexplained for the judge)."""
    sess_name = session_instrument(instrument)
    if sessions.expected_bar_count(sess_name, d, "1m") != 0:
        return None
    if not sessions.is_trading_day("SPX", d):
        kind = "nyse_holiday_no_rth"
        reason = ("NYSE closed: the project's RTH is the NYSE regular session (09:30-16:00 ET), so no rth bar is "
                  "expected on this trade date; CME Globex trades only a holiday-schedule session")
        source = ("NYSE holiday calendar https://www.nyse.com/markets/hours-calendars ; CME Group holiday calendar "
                  "https://www.cmegroup.com/tools-information/holiday-calendar.html ; exchange_calendars XNYS (closed) "
                  f"vs CMES (scheduled); sessions.expected_bar_count({sess_name!r}, date, '1m') == 0")
        notes = "Day-level: no rth bar is expected by sessions.py; ETH bars may exist."
    elif instrument == "ES.c.0" and sessions.is_es_expiry(d):
        kind = "es_expiry_no_rth"
        reason = ("quarterly ES expiry (3rd Friday): trading in the expiring contract, which Databento ES.c.0 follows "
                  "until the calendar roll, terminates 08:30 CT (09:30 ET), before the RTH open; the roll to the next "
                  "contract takes effect on the following trade date")
        source = ("CME E-mini S&P 500 contract specifications (termination of trading) "
                  "https://www.cmegroup.com/markets/equities/sp/e-mini-sandp500.contractSpecs.html ; Databento continuous "
                  "symbology (calendar roll) https://databento.com/docs/standards-and-conventions/symbology ; "
                  "sessions.expected_bar_count('ES_c0', date, '1m') == 0 (docs/infra/bars.md)")
        notes = (f"Day-level: no rth bar is expected by sessions.py; ETH bars may exist. The RTH session of this date is "
                 f"carried by the next dated contract {ES_FUT_PREFIX}{sessions.es_next_expiry(d + dt.timedelta(days=1)).isoformat()} "
                 f"in bars_1m (docs/infra/bars.md, 'ES dated contracts').")
    else:
        return None  # unexplained by construction: stays visible to the judge
    return {"instrument": instrument, "date": d.isoformat(), "kind": kind, "reason": reason, "source": source,
            "booked_to_trade_date": d.isoformat(), "notes": notes}


def _no_rth_expected_entries(already: set[object]) -> list[dict[str, object]]:
    """ES.c.0: every CME-scheduled day 2010-06-07 .. 2025-06-30 with a zero-rth venue rule (see
    :func:`_no_rth_venue_entry`), except dates already explained by ``sessions.explained_gaps``."""
    out: list[dict[str, object]] = []
    for d in _cmes_sessions(dt.date.fromisoformat(ES_DATA_START), dt.date.fromisoformat(ES_DATA_END)):
        if d.isoformat() in already:
            continue
        e = _no_rth_venue_entry("ES.c.0", d)
        if e is not None:
            out.append(e)
    return out


_DEFERRED_SOURCE = ("rule: sessions.expected_bar_count('ES.F.<expiry>', date, '1m') == 0 outside the contract's front window "
                    "[previous quarterly expiry, expiry) (src/etl/sessions.py es_front_window; docs/infra/bars.md 'ES dated "
                    "contracts', A5 expectation rule); data: raw databento/es_fut_ohlcv-1m_2010-2025.parquet (GLBX.MDP3, "
                    "ES.FUT parent) holds no bar labelled inside [09:30, 16:00) ET for this symbol on this date")


def es_fut_gap_entries(contracts: Iterable[EsFutDays]) -> list[dict[str, object]]:
    """A5 explained gaps for the dated contracts. For every ``ES.F.<expiry>`` and every CME-scheduled day
    between its first and last New-York date with an rth bar that has **no** rth bar:

    * inside the front window ``[previous expiry, expiry)``: the venue-level reasons that also apply to
      ES.c.0 (``sessions.explained_gaps``: CME holiday sessions, vendor outages, 2014-12-31; NYSE-closed
      days via :func:`_no_rth_venue_entry`). Days with none of these stay unexplained.
    * outside it (deferred / back month): kind ``deferred_month_no_rth``: the contract is not the
      RTH-expected contract and traded no RTH minute that day."""
    out: list[dict[str, object]] = []
    venue = {g["date"]: g for g in sessions.explained_gaps("ES", "2005-01-01", ES_DATA_END)}
    for c in sorted(contracts, key=lambda c: c.instrument):
        if not c.rth_days:
            continue
        expiry = sessions.es_contract_expiry(c.instrument)
        assert expiry is not None
        lo, hi = sessions.es_front_window(expiry)
        for d in _cmes_sessions(min(c.rth_days), max(c.rth_days)):
            if d in c.rth_days:
                continue
            if lo <= d < hi:
                g = venue.get(d)
                if g is not None:
                    out.append({**g, "instrument": c.instrument, "date": d.isoformat(),
                                "booked_to_trade_date": g["booked_to_trade_date"].isoformat()})
                    continue
                e = _no_rth_venue_entry(c.instrument, d)
                if e is not None:
                    out.append(e)
                continue
            out.append({
                "instrument": c.instrument, "date": d.isoformat(), "kind": "deferred_month_no_rth",
                "reason": (f"deferred-month contract ({c.symbol}) outside its front window [{lo.isoformat()}, {hi.isoformat()}): "
                           f"not the RTH-expected contract on this date and no RTH print in the vendor file"),
                "source": _DEFERRED_SOURCE,
            })
    return out


def explained_gap_entries(es_fut: Iterable[EsFutDays] = ()) -> list[dict[str, object]]:
    """``manifest.explained_gaps``: [{instrument, date, reason, source, ...}] (A5; both reason and source set).
    ``es_fut``: per dated contract, the New-York dates with rth bars (from the ingest), for :func:`es_fut_gap_entries`."""
    out: list[dict[str, object]] = []
    for inst, sess_name in (("SPX", "SPX"), ("ES.c.0", "ES_c0")):
        for g in sessions.explained_gaps(sess_name, "2005-01-01", "2025-06-30"):
            out.append({**g, "instrument": inst, "date": g["date"].isoformat(),
                        "booked_to_trade_date": g["booked_to_trade_date"].isoformat()})
    out.extend(_no_rth_expected_entries({e["date"] for e in out if e["instrument"] == "ES.c.0"}))
    out.extend(es_fut_gap_entries(es_fut))
    final_note = ("Cboe's daily archive carries no final settlement for this contract: the expiry-date row of "
                  "VX_{e}.csv has Settle=0 (placeholder, stored as null) and every 2013 row of the file has Settle=0.")
    for e in ("2013-01-16", "2013-02-13", "2013-03-20", "2013-04-17"):
        out.append({
            "instrument": f"VX.F.{e}", "date": e, "kind": "vendor_placeholder_settlement",
            "reason": final_note.format(e=e),
            "source": (f"Cboe historical data file https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/"
                       f"VX/VX_{e}.csv (raw: cboe/VX_contracts/VX_{e}.csv); Cboe's settlement archive "
                       f"https://cdn.cboe.com/resources/futures/archive/settlements/ starts 2016-04-20, so no second "
                       f"Cboe source exists for 2013 settlements (as reported by the INFRA-A-000003 brief; not re-fetched)"),
            "notes": "A day-level settlement gap, not a missing session: the row exists with OHLC/volume.",
        })
    for d in ("2020-03-09", "2020-03-12", "2020-03-16", "2020-03-18"):
        out.append({
            "instrument": "ES.c.0", "date": d, "kind": "partial_day_halt",
            "reason": ("NYSE market-wide circuit breaker Level 1 (S&P 500 down 7% before 15:25 ET) halted US equity "
                       "trading for 15 minutes and CME equity futures halted with it; 13-14 consecutive RTH minutes "
                       "(53 bars over the four days) are absent in the Databento file (docs/infra/bars.md)"),
            "source": ("NYSE Rule 7.12 (Trading Halts Due to Extraordinary Market Volatility), "
                       "https://www.nyse.com/publicdocs/nyse/regulation/nyse/NYSE_Rules_7.12.pdf - the rule only; the "
                       "per-day NYSE/CME halt notices were NOT fetched (no network), the four dates come from the "
                       "INFRA-A-000003 brief and the data"),
            "notes": "Partial-day gap: the day is present (RTH bars exist), so this entry does not hide a missing day.",
        })
    return sorted(out, key=lambda r: (str(r["instrument"]), str(r["date"])))

# --------------------------------------------------------------------------------------
# writing + manifest
# --------------------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_sums(path: Path) -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if line.strip():
            digest, rel = line.split(None, 1)
            sums[rel.strip().lstrip("*")] = digest
    return sums


def raw_sums_list(raw: Path, rel: str) -> str | None:
    """Which checksum list vouches for raw file ``rel``: ``SHA256SUMS`` (the root list), else the list of its top-level
    raw directory ``<dir>/SHA256SUMS`` (paths relative to the raw root, as in the root list), else None."""
    if rel in _read_sums(raw / "SHA256SUMS"):
        return "SHA256SUMS"
    sub = raw / rel.split("/", 1)[0] / "SHA256SUMS"
    if "/" in rel and sub.is_file() and rel in _read_sums(sub):
        return sub.relative_to(raw).as_posix()
    return None


def verify_raw(raw: Path) -> dict[str, str]:
    """Check every raw file against raw/SHA256SUMS; return {relpath: sha256} of files we read.

    A file absent from the root list is looked up in its top-level directory's own ``<dir>/SHA256SUMS`` (same
    relpath convention). INFRA-A-000013: the coordinator delivered ``historicaldata_net/SHA256SUMS`` but could not
    append it to the 0444 root list; a file listed in both must agree (a conflict refuses the build)."""
    sums = _read_sums(raw / "SHA256SUMS")
    sub_sums: dict[str, dict[str, str]] = {}
    used: dict[str, str] = {}
    for spec in SOURCES.values():
        for path in sorted(p for g in (spec.raw_files, *spec.extra_files) for p in source_files(raw, g)):
            rel = path.relative_to(raw).as_posix()
            digest = sha256_file(path)
            top = rel.split("/", 1)[0]
            if top not in sub_sums:
                f = raw / top / "SHA256SUMS"
                sub_sums[top] = _read_sums(f) if "/" in rel and f.is_file() else {}
            sub = sub_sums[top].get(rel)
            if sub is not None and rel in sums and sums[rel] != sub:
                raise ValueError(f"raw file {rel}: SHA256SUMS and {top}/SHA256SUMS disagree")
            if rel not in sums and sub is not None:
                if sub != digest:
                    raise ValueError(f"raw file {rel} sha256 mismatch: {digest} != {sub} ({top}/SHA256SUMS)")
                used[rel] = digest
                continue
            if rel not in sums:
                raise ValueError(f"raw file {rel} not listed in SHA256SUMS")
            if sums[rel] != digest:
                raise ValueError(f"raw file {rel} sha256 mismatch: {digest} != {sums[rel]}")
            used[rel] = digest
    return dict(sorted(used.items()))


def partition_dir(root: Path, table: str, instrument_id: str, year: int) -> Path:
    col, key = partition_key(table, instrument_id)
    return root / table / f"{col}={key}" / f"{PARTITION_YEAR}={year:04d}"


def write_partitions(df: pd.DataFrame, table: str, root: Path) -> int:
    """Write one table: one file per (instrument, year), rows sorted by (event_time, source, source_seq).
    Series-partitioned tables (``schema.SERIES_PARTITIONED``): one file per (series, year), rows sorted by
    (event_time, instrument_id, source, source_seq), so event_time is monotonic inside every file."""
    if df.duplicated(["instrument_id", "event_time", "source_seq"]).any():
        raise ValueError(f"{table}: duplicate (instrument_id, event_time, source_seq) keys")
    fn = SERIES_PARTITIONED.get(table)
    if fn is not None:
        key_of = {i: fn(i) for i in pd.unique(df["instrument_id"].astype(str))}
        df = df.assign(_pkey=df["instrument_id"].astype(str).map(key_of).to_numpy())
        df = df.sort_values(["_pkey", "event_time", "instrument_id", "source", "source_seq"], kind="mergesort", ignore_index=True)
        inst = df["_pkey"].to_numpy()
        first_inst = df["instrument_id"].to_numpy()
        df = df.drop(columns=["_pkey"])
    else:
        df = df.sort_values(["instrument_id", "event_time", "source", "source_seq"], kind="mergesort", ignore_index=True)
        inst = first_inst = df["instrument_id"].to_numpy()
    years = df["event_time"].dt.year.to_numpy()
    # boundaries of (instrument, year) runs in the sorted frame
    change = np.ones(len(df), dtype=bool)
    change[1:] = (inst[1:] != inst[:-1]) | (years[1:] != years[:-1])
    starts = np.flatnonzero(change)
    ends = np.append(starts[1:], len(df))
    n = 0
    for s, e in zip(starts, ends):
        part = df.iloc[s:e]
        d = partition_dir(root, table, str(first_inst[s]), int(years[s]))
        d.mkdir(parents=True, exist_ok=True)
        path = d / "part-000000.parquet"
        pq.write_table(conform(part.reset_index(drop=True), table), path, **PARQUET_KW)
        os.chmod(path, 0o444)
        n += e - s
    return n


def code_files() -> list[Path]:
    """Files whose content determines the canonical bytes (the Store read path is excluded)."""
    files = [REPO_ROOT / "src" / "etl" / "ingest.py", REPO_ROOT / "src" / "etl" / "sessions.py",
             REPO_ROOT / "src" / "data" / "schema.py", REPO_ROOT / "pyproject.toml", REPO_ROOT / "uv.lock"]
    return [f for f in files if f.exists()]


def code_sha() -> str:
    """Content hash of the ingest code + dependency lock (stable across unrelated commits and
    reproducible on a dirty tree or a plain copy; see docs/infra/store.md)."""
    lines = sorted(f"{sha256_file(p)}  {p.relative_to(REPO_ROOT).as_posix()}" for p in code_files())
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _git_head() -> dict[str, object]:
    try:
        head = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", "src", "pyproject.toml", "uv.lock"],
                                    capture_output=True, text=True, check=True).stdout.strip())
        return {"git_head": head, "code_dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return {"git_head": None, "code_dirty": None}


def snapshot_id_for(files: dict[str, str], csha: str) -> str:
    body = "\n".join(sorted(f"{digest}  {rel}" for rel, digest in files.items())) + "\n" + csha
    return hashlib.sha256(body.encode()).hexdigest()


def _delay_stats(seconds: np.ndarray) -> dict[str, float]:
    q = np.quantile(seconds, [0.0, 0.5, 0.9, 0.99, 1.0])
    return {"min": float(q[0]), "p50": float(q[1]), "p90": float(q[2]), "p99": float(q[3]), "max": float(q[4])}


#: tables whose delay distribution is accumulated as exact value counts (too many rows to concatenate)
COUNTED_DELAY_TABLES = frozenset({"options_quotes_1m"})


def _delay_stats_counts(counts: dict[float, int]) -> dict[str, float]:
    """``_delay_stats`` of the multiset {value: count} (numpy's default linear quantile on the expanded array)."""
    vals = np.array(sorted(counts), dtype=np.float64)
    cum = np.cumsum([counts[v] for v in vals])
    n = int(cum[-1])

    def at(i: int) -> float:  # i-th element (0-based) of the sorted expansion
        return float(vals[int(np.searchsorted(cum, i, side="right"))])

    out = []
    for q in (0.0, 0.5, 0.9, 0.99, 1.0):
        h = (n - 1) * q
        lo = int(np.floor(h))
        a, b = at(lo), at(min(lo + 1, n - 1))
        out.append(a + (b - a) * (h - lo))
    return {"min": out[0], "p50": out[1], "p90": out[2], "p99": out[3], "max": out[4]}


def write_quarantine(frames: list[pd.DataFrame], path: Path) -> dict[str, object]:
    """Write the quarantine table (outside the canonical root so no canonical-table scan sees it) and
    return its manifest summary: rows per source and reason, salvaged counts, file hash."""
    cols = [*CONTRACT_COLUMNS, "table", *OHLC, "settle", "volume", "reason", "salvaged", "raw_row_ref", "bid", "ask"]
    q = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=cols)
    q = q.reindex(columns=cols).sort_values(["source", "instrument_id", "event_time", "source_seq"], kind="mergesort", ignore_index=True)
    for c in TIME_COLS:
        q[c] = pd.to_datetime(q[c], utc=True).astype("datetime64[us, UTC]")
    schema = pa.schema([
        *[TABLES["bars_1m"].schema.field(c) for c in CONTRACT_COLUMNS], pa.field("table", pa.string()),
        *[pa.field(c, pa.float64()) for c in (*OHLC, "settle")], pa.field("volume", pa.float64()),
        pa.field("reason", pa.string()), pa.field("salvaged", pa.bool_()), pa.field("raw_row_ref", pa.string()),
        pa.field("bid", pa.float64()), pa.field("ask", pa.float64()),   # quote tables (INFRA-A-000012); null for OHLC rows
    ])
    for c in ("bid", "ask", *OHLC, "settle", "volume"):
        q[c] = pd.to_numeric(q[c], errors="raise").astype("float64")
    tbl = pa.Table.from_pandas(q.astype({"salvaged": bool}), schema=schema, preserve_index=False)
    tbl = tbl.replace_schema_metadata(None)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        os.chmod(path, 0o644)
    pq.write_table(tbl, path, **PARQUET_KW)
    os.chmod(path, 0o444)
    by_source: dict[str, dict[str, int]] = {}
    for (src, reason), n in q.groupby(["source", "reason"]).size().items():
        by_source.setdefault(str(src), {})[str(reason)] = int(n)
    return {
        "file": f"../{QUARANTINE_DIR}/{QUARANTINE_FILE}", "sha256": sha256_file(path), "rows": int(len(q)),
        "rows_excluded_from_canonical": int((~q["salvaged"]).sum()),
        "rows_salvaged_as_no_trade": int(q["salvaged"].sum()),
        "by_source": {k: dict(sorted(v.items())) for k, v in sorted(by_source.items())},
        "rule": ("OHLC invariants (docs/infra/store.md): price > 0, low <= min(open, close) <= max(open, close) <= high, "
                 "volume >= 0, OHLC all-null or all-present (all-null with volume null/0 = no-trade row, kept). "
                 "Violating rows are excluded from canonical; zero-volume Cboe VX rows are kept as no-trade rows "
                 "with OHLC nulled (salvaged=true). Quote tables: " + QUOTE_QUARANTINE_RULE + ". " + EOD_QUARANTINE_RULE + ". "
                 + ODX_QUARANTINE_RULE + ". " + RATES_QUARANTINE_RULE + ". " + SHILLER_QUARANTINE_RULE + ". "
                 + SSGA_QUARANTINE_RULE + "."),
    }


TIME_COLS = ("event_time", "available_ts", "valid_from", "valid_to", "knowledge_from", "knowledge_to")


def build_manifest(root: Path, raw_hashes: dict[str, str], recorded_at: str,
                   quarantine: dict[str, object] | None = None, es_fut: Iterable[EsFutDays] = ()) -> dict[str, object]:
    files: dict[str, str] = {}
    tables: dict[str, dict[str, object]] = {}
    sources: dict[str, dict[str, object]] = {}
    delays: dict[tuple[str, str], list[np.ndarray]] = {}
    delay_counts: dict[tuple[str, str], dict[float, int]] = {}
    for table in sorted(TABLES):
        paths = sorted((root / table).rglob("*.parquet"))
        rows_by_inst: dict[str, int] = {}
        for p in paths:
            files[p.relative_to(root).as_posix()] = sha256_file(p)
            t = pq.read_table(p, columns=["instrument_id", "event_time", "available_ts", "source"])
            for vc in pc.value_counts(t.column("instrument_id")).to_pylist():  # several per file in series tables
                rows_by_inst[vc["values"]] = rows_by_inst.get(vc["values"], 0) + int(vc["counts"])
            ev = t.column("event_time").cast(pa.int64()).to_numpy()
            av = t.column("available_ts").cast(pa.int64()).to_numpy()
            src = t.column("source").to_numpy(zero_copy_only=False)
            for s in np.unique(src):
                d = (av[src == s] - ev[src == s]) / 1e6
                if table in COUNTED_DELAY_TABLES:  # 10^8 rows: exact distribution kept as value counts
                    u, k = np.unique(d, return_counts=True)
                    acc = delay_counts.setdefault((str(s), table), {})
                    for x, n in zip(u.tolist(), k.tolist()):
                        acc[x] = acc.get(x, 0) + n
                else:
                    delays.setdefault((str(s), table), []).append(d)
        tables[table] = {
            "rows": int(sum(rows_by_inst.values())),
            "instruments": sorted(rows_by_inst),
            "rows_by_instrument": dict(sorted(rows_by_inst.items())),
            "files": len(paths),
        }
        if table in SERIES_PARTITIONED:
            tables[table]["partitioning"] = "series"
            tables[table]["series"] = sorted({p.relative_to(root / table).parts[0].split("=", 1)[1] for p in paths})
    by_source: dict[str, list[tuple[str, np.ndarray | None, dict[float, int] | None]]] = {}
    for (s, table), parts in delays.items():
        by_source.setdefault(s, []).append((table, np.concatenate(parts), None))
    for (s, table), counts in delay_counts.items():
        by_source.setdefault(s, []).append((table, None, counts))
    for s in sorted(by_source):
        spec = SOURCES[s]
        items = sorted(by_source[s], key=lambda x: x[0])
        if all(c is None for _, _, c in items):
            vals = np.concatenate([v for _, v, _ in items])  # type: ignore[misc]
            stats, n_rows = _delay_stats(vals), len(vals)
        else:
            merged: dict[float, int] = {}
            for _, v, c in items:
                pairs = c.items() if c is not None else zip(*np.unique(v, return_counts=True))  # type: ignore[arg-type]
                for x, n in pairs:
                    merged[float(x)] = merged.get(float(x), 0) + int(n)
            stats, n_rows = _delay_stats_counts(merged), sum(merged.values())
        entry: dict[str, object] = {"kind": spec.kind, "table": spec.table, "rows": int(n_rows),
                                    "raw_files": spec.raw_files, "note": spec.note, "delay_seconds": stats}
        if len(items) > 1:
            entry["tables"] = {t: int(len(v) if v is not None else sum(c.values())) for t, v, c in items}  # type: ignore[union-attr]
        if spec.kind == "ASSUMED":
            entry["assumed_delay_seconds"] = stats["p50"]
        if s in READER_NOTES:
            entry["reader"] = READER_NOTES[s]
        sources[s] = entry
    csha = code_sha()
    sid = snapshot_id_for(files, csha)
    return {
        "snapshot_id": sid,
        "created_at": recorded_at,
        "recorded_at": recorded_at,
        "code_sha": csha,
        "code_sha_method": "sha256 over sorted '<sha256>  <relpath>' lines of src/etl/ingest.py, src/etl/sessions.py, src/data/schema.py, pyproject.toml, uv.lock",
        **_git_head(),
        "snapshot_id_method": "sha256('\\n'.join(sorted(f'{sha256}  {relpath}')) + '\\n' + code_sha)",
        "cutoff_utc": str(CUTOFF),
        "cutoff_used": str(_ACTIVE_CUTOFF),
        "build_mode": "lockbox" if _LOCKBOX_MODE else "public",
        "rows_dropped_after_cutoff": dict(sorted(ROWS_DROPPED_AFTER_CUTOFF.items())),
        "far_future": FAR_FUTURE.isoformat(),
        "retention": {"pinned": False, "referenced_by": []},
        "quarantine": quarantine or {},
        "explained_gaps": explained_gap_entries(es_fut),
        "files": dict(sorted(files.items())),
        "tables": tables,
        "sources": dict(sorted(sources.items())),
        "raw_files": raw_hashes,
    }


def lockbox_guard(cutoff: pd.Timestamp | str | None, out: Path) -> tuple[pd.Timestamp, bool]:
    """Resolve the build cutoff: ``None`` is the public build at CUTOFF. An explicit cutoff is a lockbox build.
    A cutoff after CUTOFF is refused unless HARNESS_LOCKBOX_BUILD=1 is set **and** the process uid differs from
    the repo owner's uid (the judge builds, the player cannot even by accident); a lockbox build never writes the
    workspace canonical root (``--out`` must point elsewhere). An earlier cutoff is a subset of the public set
    and needs no guard."""
    if cutoff is None:
        return CUTOFF, False
    cutoff = pd.Timestamp(cutoff)
    cutoff = cutoff.tz_localize("UTC") if cutoff.tzinfo is None else cutoff.tz_convert("UTC")
    if cutoff > CUTOFF:
        if os.environ.get("HARNESS_LOCKBOX_BUILD") != "1":
            raise SystemExit(f"lockbox cutoff {cutoff} is after the public cutoff {CUTOFF}: refused, HARNESS_LOCKBOX_BUILD=1 "
                             "is not set (the player never builds a post-cutoff layer; judge runbook in docs/infra/store.md)")
        owner = REPO_ROOT.stat().st_uid
        if os.getuid() == owner:
            raise SystemExit(f"lockbox cutoff {cutoff} is after the public cutoff {CUTOFF}: refused, process uid {os.getuid()} "
                             f"is the repo owner's (only the judge, another uid, may build past the public cutoff)")
    if out.expanduser().resolve() == DEFAULT_OUT.resolve():
        raise SystemExit(f"lockbox build refused: --out must not be the workspace canonical root {DEFAULT_OUT}")
    return cutoff, True


def ingest(raw: Path, out: Path, snapshots: Path, rebuild: bool = False, allow_unexplained: bool = False,
           lockbox_cutoff: pd.Timestamp | str | None = None) -> dict[str, object]:
    """Build a canonical layer. ``lockbox_cutoff`` (judge only, see ``lockbox_guard``) switches the cutoff rule
    from refuse-after-CUTOFF to drop-after-cutoff and stamps the manifest ``build_mode = lockbox``."""
    global _ACTIVE_CUTOFF, _LOCKBOX_MODE
    _ACTIVE_CUTOFF, _LOCKBOX_MODE = lockbox_guard(lockbox_cutoff, out)
    ROWS_DROPPED_AFTER_CUTOFF.clear()
    try:
        return _ingest(raw, out, snapshots, rebuild, allow_unexplained)
    finally:
        _ACTIVE_CUTOFF, _LOCKBOX_MODE = CUTOFF, False


def _ingest(raw: Path, out: Path, snapshots: Path, rebuild: bool, allow_unexplained: bool) -> dict[str, object]:
    raw, out, snapshots = raw.expanduser().resolve(), out.expanduser().resolve(), snapshots.expanduser().resolve()
    if out.exists() and any(p for p in out.iterdir() if p.name != ".gitkeep"):
        if not rebuild:
            raise SystemExit(f"{out} already holds a canonical layer; pass --rebuild to rebuild it from raw")
    recorded_at = pd.Timestamp.now(tz="UTC").isoformat()
    raw_hashes = verify_raw(raw)
    build = out.parent / f".{out.name}.building-{os.getpid()}"
    if build.exists():
        shutil.rmtree(build)
    build.mkdir(parents=True)
    by_table: dict[str, list[pd.DataFrame]] = {}
    quarantined: list[pd.DataFrame] = []
    es_fut: list[EsFutDays] = []
    READER_NOTES.clear()
    QUOTE_NOTES.clear()

    def _clean(df: pd.DataFrame, who: str) -> list[tuple[str, pd.DataFrame]]:
        (df,) = _take(_cutoff_mask(df["event_time"], who), df)
        out = []
        for _src, part in df.groupby("source", sort=True):
            clean, q = split_quarantine(part, raw)
            if len(q):
                quarantined.append(q)
            table = SOURCES[str(_src)].table
            out.append((table, stamp_session_phase(clean.drop(columns=["_raw_file"], errors="ignore"), table)))
        return out

    for reader in READERS:
        df = reader(raw)
        n_read = len(df)
        for table, clean in _clean(df, reader.__name__):
            by_table.setdefault(table, []).append(clean)
        print(f"  read {reader.__name__}: {n_read:,} rows", file=sys.stderr)
        del df
    for table, frames in sorted(by_table.items()):
        df = pd.concat(frames, ignore_index=True)  # missing value columns become null in conform()
        n = write_partitions(df, table, build)
        print(f"  wrote {table}: {n:,} rows", file=sys.stderr)
        del df
    by_table.clear()
    # streamed readers: whole instruments per frame, written as they come (bounded RAM)
    for stream in STREAM_READERS:
        n_read = n_written = n_frames = 0
        for df in stream(raw):
            n_read += len(df)
            n_frames += 1
            for table, clean in _clean(df, stream.__name__):
                if table == "bars_1m" and len(clean):
                    rth = clean.loc[clean["session_phase"].astype(str) == "rth", "event_time"]
                    days = frozenset(rth.dt.tz_convert("America/New_York").dt.date)
                    inst = str(clean["instrument_id"].iloc[0])
                    syms = READER_NOTES.get(str(clean["source"].iloc[0]), {}).get("contract_symbols", {})
                    es_fut.append(EsFutDays(inst, str(syms.get(inst, "")), days))
                n_written += write_partitions(clean, table, build)
        print(f"  streamed {stream.__name__}: {n_read:,} rows in {n_frames} frames, wrote {n_written:,}", file=sys.stderr)
    # historicaldata.net EOD option chains + rate curve (INFRA-A-000013): one day file at a time, one root per write
    n = build_options_eod(raw, build, quarantined)
    print(f"  wrote {EOD_TABLE} + {RATES_TABLE}: {n:,} rows", file=sys.stderr)
    # FRED H.15 + Treasury daily rates (INFRA-A-000015): ids disjoint from historicaldata.rates
    n = build_rates_public(raw, build, quarantined)
    print(f"  wrote {RATES_TABLE} (fred + treasury): {n:,} rows", file=sys.stderr)
    # ALFRED release calendars (INFRA-A-000016): macro_events ids disjoint from macro.release_calendar
    n = build_alfred_macro(raw, build, quarantined)
    print(f"  wrote macro_events (alfred): {n:,} rows", file=sys.stderr)
    # Shiller monthly S&P data (two vintages) + SSGA SPY distributions (INFRA-A-000018): two small new tables
    n = build_shiller(raw, build, quarantined)
    print(f"  wrote {FUND_TABLE}: {n:,} rows", file=sys.stderr)
    n = build_corporate_actions(raw, build, quarantined)
    print(f"  wrote {CORP_TABLE}: {n:,} rows", file=sys.stderr)
    # OptionsDX EOD chains (INFRA-A-000014): after build_options_eod (overlap rule), one month file at a time
    n = build_optionsdx(raw, build, quarantined)
    print(f"  wrote {EOD_TABLE} (optionsdx): {n:,} rows", file=sys.stderr)
    # OPRA cbbo-1m quotes (INFRA-A-000012): table 1 written per contract straight into the build dir, table 2 after
    marks = build_opra_quotes(raw, build, out.parent / f".{out.name}.quotes-spill-{os.getpid()}", quarantined)
    n = write_partitions(marks, MARKS_TABLE, build)
    print(f"  wrote {MARKS_TABLE}: {n:,} rows", file=sys.stderr)
    del marks
    READER_NOTES[QUOTE_SOURCE]["coverage"] = quote_coverage(build, raw)
    shutil.rmtree(out.parent / f".{out.name}.quotes-spill-{os.getpid()}", ignore_errors=True)
    quarantine_summary = write_quarantine(quarantined, out.parent / QUARANTINE_DIR / QUARANTINE_FILE)
    print(f"  quarantine: {quarantine_summary['rows']:,} rows ({quarantine_summary['rows_salvaged_as_no_trade']} salvaged)", file=sys.stderr)
    if out.exists():
        shutil.rmtree(out)
    build.rename(out)
    (out / ".gitkeep").touch()
    manifest = build_manifest(out, raw_hashes, recorded_at, quarantine_summary, es_fut)
    from src.validate import recon  # local import: recon reads the layer through Store

    report = recon.run_recon(out, str(manifest["snapshot_id"]), manifest)
    snapshots.mkdir(parents=True, exist_ok=True)
    mpath = snapshots / f"{manifest['snapshot_id']}.json"
    if report["unexplained"] and not allow_unexplained:
        raise SystemExit(f"snapshot {manifest['snapshot_id']} NOT published: {len(report['unexplained'])} unexplained "
                         f"reconciliation breaks (first: {report['unexplained'][0]})")
    # recon first, manifest last: the evaluator picks the newest *.json in snapshots/ as the manifest
    recon.write_recon(report, mpath.with_suffix(".recon.json"))
    if not mpath.exists():
        mpath.write_text(json.dumps(manifest, indent=1, sort_keys=False) + "\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="canonical root (default data/canonical)")
    ap.add_argument("--snapshots", type=Path, default=None, help="manifest dir (default <out>/../snapshots)")
    ap.add_argument("--rebuild", action="store_true", help="rebuild an existing canonical layer from raw")
    ap.add_argument("--lockbox-cutoff", metavar="YYYY-MM-DD", default=None,
                    help="judge only: lockbox build whose rows end at this date 23:59:59 UTC (default: the public "
                         "cutoff, refusing later rows); a later date needs HARNESS_LOCKBOX_BUILD=1 and a non-owner uid")
    args = ap.parse_args(argv)
    snaps = args.snapshots if args.snapshots is not None else args.out.expanduser().resolve().parent / "snapshots"
    cutoff = None
    if args.lockbox_cutoff is not None:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.lockbox_cutoff):
            ap.error("--lockbox-cutoff must be YYYY-MM-DD")
        cutoff = pd.Timestamp(f"{args.lockbox_cutoff}T23:59:59", tz="UTC")
    m = ingest(args.raw, args.out, snaps, rebuild=args.rebuild, lockbox_cutoff=cutoff)
    print(json.dumps({"snapshot_id": m["snapshot_id"], "code_sha": m["code_sha"], "build_mode": m["build_mode"],
                      "cutoff_used": m["cutoff_used"], "rows_dropped_after_cutoff": m["rows_dropped_after_cutoff"],
                      "tables": {k: v["rows"] for k, v in m["tables"].items()}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
