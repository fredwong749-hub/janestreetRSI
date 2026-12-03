"""Explicit session rules for SPX (index), ES (CME Globex) and VX (CFE) futures.

This module is the single source of truth for *when* an instrument trades. The bar
builder (``src/etl/bar_builder.py``) and the completeness report
(``src/validate/completeness.py``) both consume it; nothing else may hard-code
session times.

Conventions
-----------
* A *session* is identified by its **trade date** (the exchange's business date).
  For Globex/CFE the session opens on the previous calendar day at 17:00 CT.
* ``open`` is inclusive, ``close`` is exclusive; both are tz-aware UTC timestamps.
  A 1-minute bar labelled ``t`` (bar-start) belongs to the session iff
  ``open <= t < close`` and ``t`` is not inside a break.
* Exchange local time appears only in this module (rule tables below); everything
  returned is UTC. DST is handled by ``zoneinfo`` via pandas ``tz_localize``.
* Trading days come from ``exchange_calendars`` (XNYS for SPX/VX holidays, CMES for
  ES); session *times* come from the rule tables below (the library's CMES/XCBF
  intraday times are not accurate for ES/VX, see docs/infra/bars.md).
* **ES US-holiday sessions** (NYSE closed, Globex open in the morning) are *not* CME trade
  dates: CME books the holiday-morning trading to the next trade date ("Regular open for
  trade date Tuesday", CME Globex holiday schedules). The holiday morning is therefore a
  leading segment of the next trade date's session, separated by a holiday halt
  (10:30 CT until Presidents' Day 2014, 12:00 CT from Memorial Day 2014).

Session phases (``classify_session``; the bar builder stamps every bar with one)
------------------------------------------------------------------------------
``rth``         regular trading hours = cash-index hours. SPX: 09:30-16:00 ET *inclusive of
                the 16:00 closing-print minute* (391 one-minute bars; early close 211).
                ES/VX: [09:30, 16:00) ET (390 bars; NYSE early close [09:30, 13:00) = 210)
                inside the venue session, only on NYSE trading days.
``eth``         the rest of a futures venue session (overnight, 16:00-close ET, holiday mornings).
``pre_open``    SPX only: earlier on an NYSE trading day (ET calendar day) than 09:30 ET.
``post_close``  SPX only: later on an NYSE trading day than the closing-print minute (vendor
                16:01-16:15 prints). Kept in canonical, never expected, never tradable.
``halt``        a scheduled pause inside a session (15:15-15:30 CT, holiday halt) or the daily
                maintenance gap between consecutive sessions (<= 60 min).
``closed``      everything else (weekends, full holidays, multi-day pauses).
Only ``rth`` and ``eth`` are tradable; ``expected_bar_count`` counts ``rth`` by default.

Instruments
-----------
``SPX``    S&P 500 index print: 09:30-16:00 ET plus the 16:00 closing-print minute.
``ES``     E-mini S&P 500 futures, venue session (contract-agnostic).
``ES_c0``  Calendar-roll front-month continuous ES (Databento ``ES.c.0``): identical
           to ``ES`` except that on quarterly expiry Fridays the series holds the
           expiring contract, which stops trading at the 08:30 CT SOQ open.
``VX``     Cboe VIX futures, venue session (contract-agnostic).
``VX_c0``  Front-month continuous VX: on final-settlement Wednesdays the expiring
           contract stops trading at 08:00 CT (before the SOQ).
``ES.F.<expiry>``  A dated ES contract (canonical id, e.g. ``ES.F.2024-06-21``): the ES
           venue session up to its expiry date; on the expiry date it stops at the 08:30 CT
           SOQ open; no session after it. Its RTH *expectation* (``expected_bar_count``) is
           non-zero only inside its front window ``[previous quarterly expiry, expiry)``
           (see :func:`es_front_window`); outside it the contract is a deferred month whose
           minutes are not expected (docs/infra/bars.md, "ES dated contracts").

No date after the research cutoff (2025-06-30) is hard-coded anywhere in this file;
holiday lists are produced by the calendar library's rules.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterable

import exchange_calendars as xcals
import numpy as np
import pandas as pd

ET = "America/New_York"
CT = "America/Chicago"
UTC = "UTC"

INSTRUMENTS = ("SPX", "ES", "ES_c0", "VX", "VX_c0")
#: canonical-store instrument ids -> session-rule names (the judge/Store pass the former)
INSTRUMENT_ALIASES = {"ES.c.0": "ES_c0", "VX.c.0": "VX_c0"}
#: dated ES contract ids (canonical ``ES.F.<expiry>``) are session instruments too
ES_FUT_PREFIX = "ES.F."
_ES_FUT_RE = re.compile(r"^ES\.F\.(\d{4}-\d{2}-\d{2})$")


def normalize_instrument(instrument: str) -> str:
    """Session-rule name of ``instrument`` (maps ``ES.c.0`` -> ``ES_c0``, ``VX.c.0`` -> ``VX_c0``;
    dated ``ES.F.<expiry>`` ids are kept as they are)."""
    return INSTRUMENT_ALIASES.get(instrument, instrument)


def es_contract_expiry(instrument: str) -> dt.date | None:
    """Expiry date of a dated ES contract id ``ES.F.<YYYY-MM-DD>``; ``None`` for any other
    instrument name. Raises ``ValueError`` if the date is not an ES quarterly expiry."""
    m = _ES_FUT_RE.match(instrument)
    if not m:
        return None
    d = dt.date.fromisoformat(m.group(1))
    if not is_es_expiry(d):
        raise ValueError(f"{instrument}: {d} is not an ES quarterly expiry date")
    return d


def is_known_instrument(instrument: str) -> bool:
    inst = normalize_instrument(instrument)
    return inst in INSTRUMENTS or _ES_FUT_RE.match(inst) is not None

_CAL_START = "2005-01-01"
_CAL_END = "2026-12-31"  # rule-generated holidays only; needed for VX expiry look-ahead of 1 month

# Supported bar frequencies (minutes). "1d" is one bar per session.
FREQ_MINUTES: dict[str, int] = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
DAILY = "1d"


def freq_minutes(freq: str) -> int | None:
    """Minutes per bar for an intraday freq, ``None`` for ``1d``."""
    if freq == DAILY:
        return None
    try:
        return FREQ_MINUTES[freq]
    except KeyError as exc:
        raise ValueError(f"unsupported freq {freq!r}; use one of {[*FREQ_MINUTES, DAILY]}") from exc


# ---------------------------------------------------------------------------
# Rule tables (exchange local time). Regimes are keyed by first trade date.
# Sources and evidence: docs/infra/bars.md
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GlobexRegime:
    first_trade_date: dt.date
    close: dt.time                     # normal close (CT) on trade date
    breaks: tuple[tuple[dt.time, dt.time], ...]  # intraday halts (CT)
    label: str


# CME Globex equity-index futures (ES). Open 17:00 CT the previous calendar day.
ES_REGIMES: tuple[GlobexRegime, ...] = (
    GlobexRegime(dt.date(2000, 1, 1), dt.time(16, 30), ((dt.time(15, 15), dt.time(15, 30)),),
                 "R1: 17:00-16:30 CT, halt 15:15-15:30"),
    GlobexRegime(dt.date(2012, 11, 19), dt.time(16, 15), ((dt.time(15, 15), dt.time(15, 30)),),
                 "R2: 17:00-16:15 CT, halt 15:15-15:30"),
    GlobexRegime(dt.date(2015, 9, 21), dt.time(16, 0), ((dt.time(15, 15), dt.time(15, 30)),),
                 "R3: 17:00-16:00 CT, halt 15:15-15:30"),
    GlobexRegime(dt.date(2021, 6, 28), dt.time(16, 0), (),
                 "R4: 17:00-16:00 CT, no 15:15 halt"),
)
ES_OPEN_CT = dt.time(17, 0)
ES_NYSE_EARLY_CLOSE_CT = dt.time(12, 15)    # NYSE 13:00 ET early-close day
ES_EXPIRY_CLOSE_CT = dt.time(8, 30)         # expiring quarterly contract: SOQ at index open
ES_SETTLEMENT_CT = dt.time(15, 0)           # daily settlement (16:00 ET), informational

# ES special sessions that the generic calendar does not model. Each entry: trade date ->
# (close CT, reason). Open is always 17:00 CT the previous calendar day. Evidence: the
# Databento ES.c.0 bars stop exactly at these times; consistent with the CME Group holiday /
# emergency notices of the time (see docs/infra/bars.md, "ES special sessions").
ES_SPECIAL_SESSIONS: dict[dt.date, tuple[dt.time, str]] = {
    # Good Friday with a US employment report: abbreviated Globex session to 08:15 CT.
    dt.date(2012, 4, 6): (dt.time(8, 15), "good_friday_nfp"),
    dt.date(2015, 4, 3): (dt.time(8, 15), "good_friday_nfp"),
    dt.date(2021, 4, 2): (dt.time(8, 15), "good_friday_nfp"),
    dt.date(2023, 4, 7): (dt.time(8, 15), "good_friday_nfp"),
    # Hurricane Sandy: NYSE closed; CME equity halted at 08:15 CT.
    dt.date(2012, 10, 29): (dt.time(8, 15), "emergency_closure"),
    dt.date(2012, 10, 30): (dt.time(8, 15), "emergency_closure"),
    # National days of mourning (G.H.W. Bush; J. Carter): NYSE closed; CME equity to 08:30 CT.
    dt.date(2018, 12, 5): (dt.time(8, 30), "national_day_of_mourning"),
    dt.date(2025, 1, 9): (dt.time(8, 30), "national_day_of_mourning"),
}

# CFE VX futures (current regime; see docs for history caveats — no VX intraday data
# is held, so these are calendar-only and not validated against bars).
VX_OPEN_CT = dt.time(17, 0)
VX_CLOSE_CT = dt.time(16, 0)
VX_BREAKS_CT: tuple[tuple[dt.time, dt.time], ...] = ((dt.time(15, 15), dt.time(15, 30)),)
VX_NYSE_EARLY_CLOSE_CT = dt.time(12, 15)
VX_EXPIRY_CLOSE_CT = dt.time(8, 0)          # expiring VX stops at 08:00 CT on final settlement date

# Equity holiday halt on a US-holiday Globex session (NYSE closed); keyed by holiday date.
# Sources: CME Globex holiday schedules (docs/infra/bars.md, "ES holiday sessions"):
# 2012-09-03 .. 2014-02-17 "1030 CT - Trading halt"; 2014-05-26 onward "1200 CT - Trading halt".
ES_HOLIDAY_HALT_REGIMES: tuple[tuple[dt.date, dt.time], ...] = (
    (dt.date(2000, 1, 1), dt.time(10, 30)),
    (dt.date(2014, 5, 26), dt.time(12, 0)),
)

# Intraday regulatory halts of CME equity-index futures coordinated with the NYSE market-wide
# circuit breaker (MWCB) Level 1 halts of March 2020 (one 15-minute halt each). Trigger /
# reopening instants (ET) from SEC Release No. 34-92428 (SR-NYSE-2021-40, 2021-07-16, "Notice
# of Filing of Proposed Rule Change to Adopt on a Permanent Basis the Pilot Program for
# Market-Wide Circuit Breakers in Rule 7.12", pp. 7-8): 03-09 09:34:13 -> 09:49:13,
# 03-12 09:35:44 -> 09:50:44, 03-16 09:30:01 -> 09:45:01, 03-18 12:56:17 -> 13:11:17. The
# halt is modelled on whole bar labels: [first minute with no futures print, first minute
# with prints again) as observed in the Databento ES data (ES.c.0 and the dated contract agree
# minute for minute; see docs/infra/bars.md, "ES intraday halts"). Applies to ES, ES_c0 and
# every dated ES contract.
ES_INTRADAY_HALTS_ET: dict[dt.date, tuple[tuple[dt.time, dt.time], ...]] = {
    dt.date(2020, 3, 9): ((dt.time(9, 36), dt.time(9, 49)),),
    dt.date(2020, 3, 12): ((dt.time(9, 37), dt.time(9, 50)),),
    dt.date(2020, 3, 16): ((dt.time(9, 31), dt.time(9, 45)),),
    dt.date(2020, 3, 18): ((dt.time(12, 58), dt.time(13, 11)),),
}
ES_INTRADAY_HALT_SOURCE = ("SEC Release No. 34-92428 (SR-NYSE-2021-40, 2021-07-16), "
                           "https://www.sec.gov/files/rules/sro/nyse/2021/34-92428.pdf , pp. 7-8 (MWCB Level 1 "
                           "trigger and reopening instants); NYSE Rule 7.12; CME equity index futures halt with the "
                           "MWCB (CME Rulebook ch. 5 Rule 589 / equity index price limits); minute boundaries from "
                           "data/raw/databento/es_c0_ohlcv-1m_2010-2026.parquet and es_fut_ohlcv-1m_2010-2025.parquet")

# Regular trading hours for futures phase classification = cash-index hours (ET).
RTH_OPEN_ET = dt.time(9, 30)
RTH_CLOSE_ET = dt.time(16, 0)
RTH_EARLY_CLOSE_ET = dt.time(13, 0)

PHASES = ("rth", "eth", "post_close", "pre_open", "halt", "closed")
TRADABLE_PHASES = ("rth", "eth")
_PHASE_RANK = {p: i for i, p in enumerate(PHASES)}
MAINTENANCE_GAP_MAX = pd.Timedelta(minutes=60)   # inter-session gap classified as 'halt'

# SPX index print.
SPX_OPEN_ET = dt.time(9, 30)
SPX_CLOSE_ET = dt.time(16, 0)
SPX_EARLY_CLOSE_ET = dt.time(13, 0)
SPX_CLOSING_PRINT_MINUTES = 1  # the bar starting at the close carries the official closing print


# ---------------------------------------------------------------------------
# Session object
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Session:
    instrument: str
    trade_date: dt.date
    open: pd.Timestamp                   # UTC, inclusive
    close: pd.Timestamp                  # UTC, exclusive (includes closing-print minute if any)
    breaks: tuple[tuple[pd.Timestamp, pd.Timestamp], ...] = ()
    early_close: bool = False
    # regular | nyse_early_close | contract_expiry | good_friday_nfp |
    # emergency_closure | national_day_of_mourning
    close_reason: str = "regular"
    closing_print_minutes: int = 0       # trailing minutes folded into the last bucket (SPX)
    notes: tuple[str, ...] = field(default=())
    rth: tuple[pd.Timestamp, pd.Timestamp] | None = None   # RTH window (UTC), None if no RTH
    holiday_segment: dt.date | None = None  # ES: US-holiday morning booked to this trade date
    extended: tuple[tuple[pd.Timestamp, pd.Timestamp, str], ...] = ()  # SPX pre_open/post_close

    @property
    def span(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        """[start, end) covering the session and its extended (SPX) windows."""
        lo = min([self.open, *(e[0] for e in self.extended)])
        hi = max([self.close, *(e[1] for e in self.extended)])
        return lo, hi

    @property
    def regular_close(self) -> pd.Timestamp:
        """Close excluding the closing-print minute(s)."""
        return self.close - pd.Timedelta(minutes=self.closing_print_minutes)

    def minute_grid(self, phase: str = "all") -> pd.DatetimeIndex:
        """Every expected 1-minute bar-start (UTC) in this session (``phase``: all|rth|eth)."""
        grid = pd.date_range(self.open, self.close, freq="1min", inclusive="left")
        for b0, b1 in self.breaks:
            grid = grid[(grid < b0) | (grid >= b1)]
        if phase == "all":
            return grid
        in_rth = np.zeros(len(grid), dtype=bool) if self.rth is None else \
            np.asarray((grid >= self.rth[0]) & (grid < self.rth[1]))
        if phase == "rth":
            return grid[in_rth]
        if phase == "eth":
            return grid[~in_rth]
        raise ValueError(f"phase must be all|rth|eth, got {phase!r}")

    def phase_segments(self, extended: bool = False
                       ) -> list[tuple[pd.Timestamp, pd.Timestamp, str]]:
        """Continuous (start, end, phase) pieces of the session, sorted; tradable phases only
        unless ``extended`` (then SPX pre_open/post_close windows are included)."""
        out: list[tuple[pd.Timestamp, pd.Timestamp, str]] = []
        for a, b in segments(self):
            if self.rth is None or b <= self.rth[0] or a >= self.rth[1]:
                out.append((a, b, "eth"))
                continue
            r0, r1 = max(a, self.rth[0]), min(b, self.rth[1])
            if a < r0:
                out.append((a, r0, "eth"))
            out.append((r0, r1, "rth"))
            if r1 < b:
                out.append((r1, b, "eth"))
        if extended:
            out.extend(self.extended)
        return sorted(out)

    def contains(self, ts: pd.DatetimeIndex) -> "pd.Series[bool]":
        m = (ts >= self.open) & (ts < self.close)
        for b0, b1 in self.breaks:
            m &= ~((ts >= b0) & (ts < b1))
        return m


def _at(day: dt.date, t: dt.time, tz: str) -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.combine(day, t)).tz_localize(tz).tz_convert(UTC)


def _as_date(d: dt.date | str | pd.Timestamp) -> dt.date:
    if isinstance(d, pd.Timestamp):
        return d.date()
    if isinstance(d, dt.datetime):
        return d.date()
    if isinstance(d, dt.date):
        return d
    return pd.Timestamp(d).date()


@lru_cache(maxsize=None)
def _calendar(name: str) -> xcals.ExchangeCalendar:
    return xcals.get_calendar(name, start=_CAL_START, end=_CAL_END)


@lru_cache(maxsize=None)
def _sessions_set(name: str) -> frozenset[dt.date]:
    return frozenset(d.date() for d in _calendar(name).sessions)


@lru_cache(maxsize=None)
def _nyse_early_closes() -> frozenset[dt.date]:
    return frozenset(d.date() for d in _calendar("XNYS").early_closes)


def _check_range(d: dt.date) -> None:
    lo, hi = pd.Timestamp(_CAL_START).date(), pd.Timestamp(_CAL_END).date()
    if not lo <= d <= hi:
        raise ValueError(f"date {d} outside supported calendar range {lo}..{hi}")


# ---------------------------------------------------------------------------
# Expiry calendars needed by the session rules
# ---------------------------------------------------------------------------

def third_friday(year: int, month: int) -> dt.date:
    first = dt.date(year, month, 1)
    offset = (4 - first.weekday()) % 7
    return first + dt.timedelta(days=offset + 14)


def third_friday_expiration(year: int, month: int) -> dt.date:
    """Standard AM-settled index expiration of any month: the third Friday, or the preceding NYSE business
    day when that Friday is a holiday (Good Friday weeks settle on the Thursday). The SPX monthly SET
    settlement dates and, for the quarterly months, the ES final settlement days follow this rule."""
    d = third_friday(year, month)
    nyse = _sessions_set("XNYS")
    while d not in nyse:
        d -= dt.timedelta(days=1)
    return d


def es_quarterly_expiry(year: int, month: int) -> dt.date:
    """ES final settlement day: 3rd Friday of Mar/Jun/Sep/Dec (prior business day if holiday)."""
    if month not in (3, 6, 9, 12):
        raise ValueError("ES quarterly months are 3, 6, 9, 12")
    return third_friday_expiration(year, month)


def is_es_expiry(d: dt.date) -> bool:
    return d.month in (3, 6, 9, 12) and d == es_quarterly_expiry(d.year, d.month)


def es_previous_expiry(expiry: dt.date) -> dt.date:
    """The quarterly expiry one quarter before ``expiry`` (an ES expiry date)."""
    if not is_es_expiry(expiry):
        raise ValueError(f"{expiry} is not an ES quarterly expiry date")
    y, m = (expiry.year - 1, 12) if expiry.month == 3 else (expiry.year, expiry.month - 3)
    return es_quarterly_expiry(y, m)


def es_next_expiry(d: dt.date) -> dt.date:
    """The earliest ES quarterly expiry on or after calendar date ``d`` (the contract the
    calendar-rolled ``ES.c.0`` series holds on ``d``: it keeps the expiring contract through
    its expiry Friday and rolls on the next trade date)."""
    y, m = d.year, d.month
    for _ in range(6):
        q = ((m - 1) // 3 + 1) * 3
        e = es_quarterly_expiry(y, q)
        if e >= d:
            return e
        y, m = (y + 1, 1) if q == 12 else (y, q + 1)
    raise AssertionError("unreachable")


def es_expiries(start: dt.date | str, end: dt.date | str) -> list[dt.date]:
    """All ES quarterly expiry dates in [start, end]."""
    a, b = _as_date(start), _as_date(end)
    out = []
    for y in range(a.year, b.year + 1):
        for m in (3, 6, 9, 12):
            e = es_quarterly_expiry(y, m)
            if a <= e <= b:
                out.append(e)
    return out


def es_front_window(expiry: dt.date) -> tuple[dt.date, dt.date]:
    """``[start, end)`` of calendar dates on which the dated contract expiring on ``expiry`` is
    the RTH-expected (front) contract: from the previous quarterly expiry Friday (when the
    previous contract stops at the 09:30 ET SOQ and the RTH session belongs to this contract)
    up to, excluding, its own expiry Friday. The vendor's calendar-rolled ``ES.c.0`` holds the
    same contract on ``(previous expiry, expiry]``: the two differ only on the two expiry
    Fridays, where ``ES.c.0`` has no RTH (A5 explained gap) and the dated contract carries it."""
    return es_previous_expiry(expiry), expiry


_ES_MONTH_CODES = {"H": 3, "M": 6, "U": 9, "Z": 12}
_ES_SYMBOL_RE = re.compile(r"^ES([HMUZ])(\d)$")


def es_symbol_expiry(symbol: str, trade_date: dt.date) -> dt.date:
    """Expiry of the CME outright symbol ``ES<month code><year digit>`` (e.g. ``ESZ0``) seen on
    ``trade_date``: the contract year is the first year >= the trade date's year ending in the
    digit whose expiry is on or after ``trade_date`` (the single digit repeats every 10 years:
    ``ESZ0`` is Dec 2010 in 2010 and Dec 2020 from 2011 on). Calendar spreads (``ESH4-ESM4``)
    and anything that is not a quarterly outright raise ``ValueError``."""
    m = _ES_SYMBOL_RE.match(symbol)
    if not m:
        raise ValueError(f"not an ES quarterly outright symbol: {symbol!r}")
    month, digit = _ES_MONTH_CODES[m.group(1)], int(m.group(2))
    year = trade_date.year + ((digit - trade_date.year % 10) % 10)
    e = es_quarterly_expiry(year, month)
    if e < trade_date:
        e = es_quarterly_expiry(year + 10, month)
    return e


def vx_expiry(year: int, month: int) -> dt.date:
    """Final settlement date of the VX future for contract month ``year-month``.

    Cboe rule: the Wednesday 30 days prior to the 3rd Friday of the calendar month
    following the contract month. If that Friday is a Cboe holiday, use 30 days prior to
    the business day immediately preceding it. If the resulting Wednesday is a holiday,
    the final settlement date is the business day immediately preceding it.
    """
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    fri = third_friday(ny, nm)
    biz = _sessions_set("XNYS")
    _check_range(fri)
    while fri not in biz:
        fri -= dt.timedelta(days=1)
    wed = fri - dt.timedelta(days=30)
    while wed not in biz:
        wed -= dt.timedelta(days=1)
    return wed


@lru_cache(maxsize=None)
def _vx_expiry_set() -> frozenset[dt.date]:
    lo = pd.Timestamp(_CAL_START).year
    hi = pd.Timestamp(_CAL_END).year
    out = set()
    for y in range(lo, hi + 1):
        for m in range(1, 13):
            if (y, m) == (hi, 12):
                continue
            out.add(vx_expiry(y, m))
    return frozenset(out)


def is_vx_expiry(d: dt.date) -> bool:
    return d in _vx_expiry_set()


# ---------------------------------------------------------------------------
# Session construction per instrument
# ---------------------------------------------------------------------------

def _es_regime(d: dt.date) -> GlobexRegime:
    reg = ES_REGIMES[0]
    for r in ES_REGIMES:
        if d >= r.first_trade_date:
            reg = r
    return reg


def _globex_open(d: dt.date) -> pd.Timestamp:
    # Opens 17:00 CT on the previous calendar day (Sunday for Monday; holiday evening after a
    # full closure, e.g. 25-Dec 17:00 for 26-Dec).
    return _at(d - dt.timedelta(days=1), ES_OPEN_CT, CT)


@lru_cache(maxsize=None)
def _es_holiday_mornings() -> frozenset[dt.date]:
    """Days with a Globex equity morning session but no NYSE session and no CME trade date
    (MLK, Presidents, Memorial, Juneteenth, July 4, Labor, Thanksgiving)."""
    return frozenset(d for d in _sessions_set("CMES")
                     if d not in _sessions_set("XNYS") and d not in ES_SPECIAL_SESSIONS)


def es_holiday_halt(h: dt.date) -> dt.time:
    """Globex equity halt time (CT) on US-holiday ``h``."""
    t = ES_HOLIDAY_HALT_REGIMES[0][1]
    for first, tt in ES_HOLIDAY_HALT_REGIMES:
        if h >= first:
            t = tt
    return t


def _is_es_trade_date(d: dt.date) -> bool:
    return d in ES_SPECIAL_SESSIONS or (
        d in _sessions_set("CMES") and d not in _es_holiday_mornings())


def _preceding_holiday_morning(d: dt.date) -> dt.date | None:
    """The US-holiday morning booked to trade date ``d`` (between the previous ES trade date
    and ``d``), if any."""
    p = d - dt.timedelta(days=1)
    for _ in range(7):
        if p in _es_holiday_mornings():
            return p
        if _is_es_trade_date(p):
            return None
        p -= dt.timedelta(days=1)
    return None


def _rth_window(d: dt.date, close: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Futures RTH = cash-index hours on an NYSE trading day, clipped to the venue close."""
    if d not in _sessions_set("XNYS"):
        return None
    r1_t = RTH_EARLY_CLOSE_ET if d in _nyse_early_closes() else RTH_CLOSE_ET
    r0, r1 = _at(d, RTH_OPEN_ET, ET), min(_at(d, r1_t, ET), close)
    return (r0, r1) if r1 > r0 else None


def _session_es(d: dt.date, continuous: bool, expiry: dt.date | None = None) -> Session | None:
    special = ES_SPECIAL_SESSIONS.get(d)
    if not _is_es_trade_date(d) or (expiry is not None and d > expiry):
        return None
    reg = _es_regime(d)
    close_t, reason, early = reg.close, "regular", False
    if special is not None:
        close_t, reason, early = special[0], special[1], True
    elif d in _nyse_early_closes():
        close_t, reason, early = ES_NYSE_EARLY_CLOSE_CT, "nyse_early_close", True
    expiring = (continuous and is_es_expiry(d)) or (expiry is not None and d == expiry)
    if expiring and ES_EXPIRY_CLOSE_CT < close_t:
        close_t, reason, early = ES_EXPIRY_CLOSE_CT, "contract_expiry", True
    open_ = _globex_open(d)
    close = _at(d, close_t, CT)
    breaks = [
        (_at(d, b0, CT), _at(d, b1, CT)) for b0, b1 in reg.breaks if _at(d, b1, CT) <= close
    ]
    notes = [reg.label]
    for h0, h1 in ES_INTRADAY_HALTS_ET.get(d, ()):
        if _at(d, h1, ET) <= close:
            breaks.append((_at(d, h0, ET), _at(d, h1, ET)))
            notes.append(f"MWCB Level 1 halt {h0:%H:%M}-{h1:%H:%M} ET")
    breaks.sort()
    hol = _preceding_holiday_morning(d)
    if hol is not None:
        # Holiday morning: opens 17:00 CT the calendar day before the holiday, halts at the
        # holiday halt time, resumes at this trade date's regular 17:00 CT open.
        breaks.insert(0, (_at(hol, es_holiday_halt(hol), CT), open_))
        open_ = _globex_open(hol)
        notes.append(f"incl. US-holiday session {hol} (halt {es_holiday_halt(hol):%H:%M} CT)")
    inst = f"{ES_FUT_PREFIX}{expiry.isoformat()}" if expiry is not None else ("ES_c0" if continuous else "ES")
    return Session(inst, d, open_, close, tuple(breaks), early, reason, 0, tuple(notes),
                   rth=_rth_window(d, close), holiday_segment=hol)


def _session_vx(d: dt.date, continuous: bool) -> Session | None:
    # CFE holidays follow the NYSE holiday schedule (Cboe Global Markets holiday calendar).
    if d not in _sessions_set("XNYS"):
        return None
    close_t, reason, early = VX_CLOSE_CT, "regular", False
    if d in _nyse_early_closes():
        close_t, reason, early = VX_NYSE_EARLY_CLOSE_CT, "nyse_early_close", True
    if continuous and is_vx_expiry(d):
        close_t, reason, early = VX_EXPIRY_CLOSE_CT, "contract_expiry", True
    open_ = _at(d - dt.timedelta(days=1), VX_OPEN_CT, CT)
    close = _at(d, close_t, CT)
    breaks = tuple(
        (_at(d, b0, CT), _at(d, b1, CT)) for b0, b1 in VX_BREAKS_CT if _at(d, b1, CT) <= close
    )
    inst = "VX_c0" if continuous else "VX"
    return Session(inst, d, open_, close, breaks, early, reason, 0, ("CFE current regime",),
                   rth=_rth_window(d, close))


def _session_spx(d: dt.date) -> Session | None:
    if d not in _sessions_set("XNYS"):
        return None
    early = d in _nyse_early_closes()
    close_t = SPX_EARLY_CLOSE_ET if early else SPX_CLOSE_ET
    open_ = _at(d, SPX_OPEN_ET, ET)
    close = _at(d, close_t, ET) + pd.Timedelta(minutes=SPX_CLOSING_PRINT_MINUTES)
    day0 = _at(d, dt.time(0, 0), ET)
    day1 = _at(d + dt.timedelta(days=1), dt.time(0, 0), ET)
    extended = ((day0, open_, "pre_open"), (close, day1, "post_close"))
    return Session("SPX", d, open_, close, (), early,
                   "nyse_early_close" if early else "regular", SPX_CLOSING_PRINT_MINUTES,
                   rth=(open_, close), extended=extended)


@lru_cache(maxsize=65536)
def get_session(instrument: str, date: dt.date | str | pd.Timestamp) -> Session | None:
    """The session for ``instrument`` on trade date ``date`` (``None`` if not a trading day)."""
    instrument = normalize_instrument(instrument)
    d = _as_date(date)
    _check_range(d)
    if instrument == "SPX":
        return _session_spx(d)
    if instrument in ("ES", "ES_c0"):
        return _session_es(d, instrument == "ES_c0")
    if instrument in ("VX", "VX_c0"):
        return _session_vx(d, instrument == "VX_c0")
    expiry = es_contract_expiry(instrument)
    if expiry is not None:
        return _session_es(d, False, expiry=expiry)
    raise ValueError(f"unknown instrument {instrument!r}; known: {INSTRUMENTS} or ES.F.<expiry>")


# ---------------------------------------------------------------------------
# Public API (the evaluator calls these)
# ---------------------------------------------------------------------------

def session_bounds(instrument: str, date: dt.date | str | pd.Timestamp
                   ) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """(open, close) in UTC, close exclusive; ``None`` on a non-trading day."""
    s = get_session(instrument, date)
    return None if s is None else (s.open, s.close)


def is_trading_day(instrument: str, date: dt.date | str | pd.Timestamp) -> bool:
    return get_session(instrument, date) is not None


def early_close(instrument: str, date: dt.date | str | pd.Timestamp) -> pd.Timestamp | None:
    """UTC close time if ``date`` is an abbreviated session for ``instrument``, else ``None``."""
    s = get_session(instrument, date)
    if s is None or not s.early_close:
        return None
    return s.close


def bucket_layout(session: Session, freq: str, extended: bool = False
                  ) -> list[tuple[pd.Timestamp, pd.Timestamp, str, bool]]:
    """Buckets ``(start, end, phase, partial)`` of ``session`` for ``freq`` (UTC, sorted).

    Intraday buckets are anchored at the start of each phase segment: the session open, the
    end of each break, and the RTH open/close (so no bar straddles a phase boundary):
    ``[seg0 + k*freq, min(seg0 + (k+1)*freq, seg1))``. The last bucket of a segment may be
    shorter than ``freq`` (``partial``). The SPX closing-print minute is folded into the
    preceding RTH bucket for ``freq > 1m``. ``1d``: one bucket per phase present in the
    session (from its first to its last segment); ``partial`` marks an abbreviated session.
    """
    n = freq_minutes(freq)
    segs = session.phase_segments(extended=extended)
    out: list[tuple[pd.Timestamp, pd.Timestamp, str, bool]] = []
    if n is None:
        by_phase: dict[str, list] = {}
        for a, b, ph in segs:
            by_phase.setdefault(ph, []).append((a, b))
        for ph, ab in by_phase.items():
            part = session.early_close and ph in TRADABLE_PHASES
            out.append((ab[0][0], ab[-1][1], ph, part))
        return sorted(out, key=lambda r: (r[0], _PHASE_RANK[r[2]]))
    step = pd.Timedelta(minutes=n)
    for a, b, ph in segs:
        fold = (n > 1 and ph == "rth" and b == session.close and session.closing_print_minutes)
        eff = session.regular_close if fold else b
        starts = pd.date_range(a, eff, freq=f"{n}min", inclusive="left")
        for i, st in enumerate(starts):
            en = min(st + step, eff)
            part = (en - st) < step
            if fold and i == len(starts) - 1:
                en = b
            out.append((st, en, ph, bool(part)))
    return out


def bucket_starts(session: Session, freq: str, phase: str = "all") -> pd.DatetimeIndex:
    """Bar-start timestamps (UTC) for ``freq`` in ``session`` (``phase``: all|rth|eth)."""
    ts = [st for st, _, ph, _ in bucket_layout(session, freq)
          if phase == "all" or ph == phase]
    return pd.DatetimeIndex(ts, tz=UTC) if ts else pd.DatetimeIndex([], tz=UTC)


def segments(session: Session) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Continuous trading segments of a session (open..close minus breaks)."""
    segs, cur = [], session.open
    for b0, b1 in sorted(session.breaks):
        if b0 > cur:
            segs.append((cur, b0))
        cur = max(cur, b1)
    if session.close > cur:
        segs.append((cur, session.close))
    return segs


def expected_bar_count(instrument: str, date: dt.date | str | pd.Timestamp, freq: str,
                       phase: str = "rth") -> int:
    """Number of ``phase`` bars ``build_bars`` emits for a complete session on ``date``.

    ``phase="rth"`` (default, the A5 gate): SPX 09:30-16:00 ET incl. the closing-print
    minute (1m: 391, early close 211); ES/ES_c0/VX/VX_c0 [09:30, 16:00) ET (1m: 390, early
    close 210, 0 when the NYSE is closed or the expiring contract stops before 09:30 ET).
    ``"eth"``: the rest of the futures session (informational: no-trade minutes are
    legitimate). ``"all"``: rth + eth. 0 on a non-trading day."""
    if phase not in ("rth", "eth", "all"):
        raise ValueError(f"phase must be rth|eth|all, got {phase!r}")
    expiry = es_contract_expiry(normalize_instrument(instrument))
    if expiry is not None:
        # dated ES contract: minutes are expected only while it is the front contract
        lo, hi = es_front_window(expiry)
        if not lo <= _as_date(date) < hi:
            return 0
    s = get_session(instrument, date)
    if s is None:
        return 0
    return len(bucket_starts(s, freq, phase))


def trading_days(instrument: str, start: dt.date | str, end: dt.date | str) -> list[dt.date]:
    """All trade dates in [start, end] (inclusive)."""
    a, b = _as_date(start), _as_date(end)
    return [d.date() for d in pd.date_range(a, b, freq="D") if is_trading_day(instrument, d.date())]


def iter_sessions(instrument: str, start: dt.date | str, end: dt.date | str) -> Iterable[Session]:
    for d in trading_days(instrument, start, end):
        s = get_session(instrument, d)
        assert s is not None
        yield s


# ---------------------------------------------------------------------------
# Session-phase classification
# ---------------------------------------------------------------------------

def classify_sessions(instrument: str, ts: pd.DatetimeIndex | pd.Series) -> np.ndarray:
    """Vectorised :func:`classify_session`: one phase string per timestamp (object array)."""
    instrument = normalize_instrument(instrument)
    idx = pd.DatetimeIndex(ts)
    if idx.tz is None:
        raise ValueError("timestamps must be tz-aware (UTC)")
    out = np.full(len(idx), "closed", dtype=object)
    if len(idx) == 0:
        return out
    t = idx.tz_convert(UTC).as_unit("ns").asi8
    lo, hi = idx.min(), idx.max()
    rules = SessionRules(instrument)
    # widen so that the previous/next session around every timestamp is known
    sess = rules.sessions_covering(lo - pd.Timedelta(days=7), hi + pd.Timedelta(days=7))
    # (1) phase segments incl. SPX extended windows (non-overlapping, sorted)
    segs = sorted((a.value, b.value, ph) for s in sess for a, b, ph in s.phase_segments(True))
    if segs:
        ss = np.array([a for a, _, _ in segs], dtype="int64")
        se = np.array([b for _, b, _ in segs], dtype="int64")
        sp = np.array([ph for _, _, ph in segs], dtype=object)
        i = np.searchsorted(ss, t, side="right") - 1
        ok = (i >= 0) & (t < se[np.clip(i, 0, None)])
        out[ok] = sp[i[ok]]
    else:
        ok = np.zeros(len(t), dtype=bool)
    rest = ~ok
    if not rest.any() or not sess:
        return out
    # (2) inside a session but in a break: halt (< 24h) or closed (spans a weekend)
    day = pd.Timedelta(days=1).value
    brk = sorted((b0.value, b1.value) for s in sess for b0, b1 in s.breaks)
    if brk:
        bs = np.array([a for a, _ in brk], dtype="int64")
        be = np.array([b for _, b in brk], dtype="int64")
        j = np.searchsorted(bs, t, side="right") - 1
        inb = rest & (j >= 0) & (t < be[np.clip(j, 0, None)])
        jj = j[inb]
        out[inb] = np.where(be[jj] - bs[jj] < day, "halt", "closed")
        rest &= ~inb
    # (3) between sessions: daily maintenance gap (<= 60 min) = halt, else closed.
    # SPX never halts between sessions (its extended windows cover the trading day).
    if instrument != "SPX" and rest.any():
        opens = np.array([s.open.value for s in sess], dtype="int64")
        closes = np.array([s.close.value for s in sess], dtype="int64")
        k = np.searchsorted(opens, t, side="right")      # next session index
        has_prev, has_next = k - 1 >= 0, k < len(opens)
        prev_close = np.where(has_prev, closes[np.clip(k - 1, 0, None)], np.iinfo("int64").min)
        next_open = np.where(has_next, opens[np.clip(k, 0, len(opens) - 1)],
                             np.iinfo("int64").max)
        gap_ok = has_prev & has_next & (t >= prev_close)
        gap = np.where(gap_ok, next_open - prev_close, np.iinfo("int64").max)
        out[rest & gap_ok & (gap <= MAINTENANCE_GAP_MAX.value)] = "halt"
    return out


def classify_session(instrument: str, ts_utc: pd.Timestamp | str | dt.datetime) -> str:
    """Session phase of ``instrument`` at instant ``ts_utc`` (tz-aware; a naive value is read
    as UTC): one of ``rth, eth, post_close, pre_open, halt, closed`` (see module doc)."""
    ts = pd.Timestamp(ts_utc)
    ts = ts.tz_localize(UTC) if ts.tz is None else ts.tz_convert(UTC)
    return str(classify_sessions(instrument, pd.DatetimeIndex([ts]))[0])


# ---------------------------------------------------------------------------
# Explained gaps: trade dates whose bars are missing for a documented reason
# ---------------------------------------------------------------------------
# A day is explained only with BOTH a reason and a source (URL or exchange notice id).
# Days that were investigated but could not be sourced are deliberately absent (see
# docs/infra/bars.md, "Zero-bar ES days"). Entries apply to the ES venue and to ES_c0.

_WB = "https://web.archive.org/web/{ts}/http://www.cmegroup.com/tools-information/holiday-calendar/files/{f}"
_CME_HOLIDAY_FILES: dict[dt.date, tuple[str, str, dt.date]] = {
    # holiday: (CME schedule file, Wayback snapshot, trade date the morning was booked to)
    dt.date(2012, 11, 22): ("2012-thanksgiving.pdf", "20121119072531", dt.date(2012, 11, 23)),
    dt.date(2013, 1, 21): ("2013-martin-luther-king.pdf", "20140124061751", dt.date(2013, 1, 22)),
    dt.date(2013, 2, 18): ("2013-presidents-day.pdf", "20140824051013", dt.date(2013, 2, 19)),
    dt.date(2013, 5, 27): ("2013-memorial-day.pdf", "20130717113133", dt.date(2013, 5, 28)),
    dt.date(2013, 7, 4): ("2013-4th-of-july.pdf", "20130623205825", dt.date(2013, 7, 5)),
    dt.date(2013, 9, 2): ("2013-labor-day.pdf", "20140214072039", dt.date(2013, 9, 3)),
    dt.date(2013, 11, 28): ("2013-thanksgiving.pdf", "20140214062836", dt.date(2013, 11, 29)),
    dt.date(2014, 1, 20): ("2014-martin-luther-king-holiday-schedule.pdf", "20140326160215",
                           dt.date(2014, 1, 21)),
    dt.date(2014, 2, 17): ("2014-presidents-day-holiday-schedule.pdf", "20140214192332",
                           dt.date(2014, 2, 18)),
}
_DATABENTO_CONDITION = ("https://hist.databento.com/v0/metadata.get_dataset_condition"
                        "?dataset=GLBX.MDP3 (snapshot: data/raw/databento/"
                        "dataset_condition_2026-11-10.json)")
# ES trade dates with zero bars whose whole session lies on UTC dates the vendor marks
# non-available (degraded) for GLBX.MDP3.
_VENDOR_OUTAGE_DAYS = (dt.date(2014, 6, 12), dt.date(2014, 6, 13), dt.date(2014, 9, 23),
                       dt.date(2014, 9, 24), dt.date(2014, 9, 25))


def _explained_table() -> list[dict]:
    rows: list[dict] = []
    for h, (f, snap, td) in sorted(_CME_HOLIDAY_FILES.items()):
        rows.append({
            "date": h,
            "reason": (f"us_holiday_no_cme_trade_date: NYSE closed; CME Globex equity products "
                       f"had no trade date on {h} - the holiday-morning session (17:00 CT "
                       f"{h - dt.timedelta(days=1)} .. {es_holiday_halt(h):%H:%M} CT halt) "
                       f"belongs to trade date {td}"),
            "source": (f"CME Globex holiday schedule, https://www.cmegroup.com/tools-information/"
                       f"holiday-calendar/files/{f} (archived: {_WB.format(ts=snap, f=f)})"),
            "kind": "no_session",
            "booked_to_trade_date": td,
            "notes": (f"No RTH expected (NYSE closed). The vendor file has no bars for the "
                      f"holiday-morning minutes either; those are counted as unexplained ETH "
                      f"gaps of trade date {td}, not explained by this entry."),
        })
    for d in _VENDOR_OUTAGE_DAYS:
        rows.append({
            "date": d,
            "reason": ("vendor_data_unavailable: Databento marks the GLBX.MDP3 dataset "
                       "non-available (degraded) on the UTC dates spanning this session; the "
                       "exchange traded normally, the bars are missing at the source"),
            "source": _DATABENTO_CONDITION,
            "kind": "vendor_outage",
            "booked_to_trade_date": d,
            "notes": "Data hole, not a market closure: no bars can be recovered from this vendor.",
        })
    rows.append({
        "date": dt.date(2014, 12, 31),
        "reason": ("Databento GLBX.MDP3 holds no ES records for this session although CME traded; "
                   "dataset condition reports 'available'"),
        "source": ("Databento metadata API metadata.get_billable_size(dataset='GLBX.MDP3', symbols=['ES.FUT'], "
                   "stype_in='parent', schema='trades', start='2014-12-31', end='2015-01-01') == 0 (same for "
                   "ohlcv-1m, ES.c.0, ESH5); CME 2015 New Year holiday schedule (regular Dec 31 session, close "
                   "16:15 CT); data/raw/databento/dataset_condition_2026-11-10.json"),
        "kind": "vendor_gap_unflagged",
        "booked_to_trade_date": dt.date(2014, 12, 31),
        "notes": "Data hole, not a market closure; not flagged in the dataset-condition file.",
    })
    return rows


def explained_gaps(instrument: str, start: dt.date | str, end: dt.date | str) -> list[dict]:
    """Explained missing-bar days for ``instrument`` in [start, end] (inclusive).

    Each entry: ``{instrument, date, reason, source, kind, booked_to_trade_date, notes}``;
    ``kind`` is ``no_session`` (the exchange had no trade date) or ``vendor_outage`` (the
    exchange traded; the vendor acknowledges missing data). Only ES / ES_c0 have entries."""
    instrument = normalize_instrument(instrument)
    if not is_known_instrument(instrument):
        raise ValueError(f"unknown instrument {instrument!r}; known: {INSTRUMENTS}")
    if instrument not in ("ES", "ES_c0") and es_contract_expiry(instrument) is None:
        return []
    a, b = _as_date(start), _as_date(end)
    return [{"instrument": instrument, **r} for r in _explained_table() if a <= r["date"] <= b]


@dataclass(frozen=True)
class SessionRules:
    """Session rules bound to one instrument; this is what ``build_bars`` takes."""
    instrument: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "instrument", normalize_instrument(self.instrument))
        if not is_known_instrument(self.instrument):
            raise ValueError(f"unknown instrument {self.instrument!r}; known: {INSTRUMENTS}")

    def session(self, date: dt.date | str | pd.Timestamp) -> Session | None:
        return get_session(self.instrument, date)

    def session_bounds(self, date: dt.date | str | pd.Timestamp):
        return session_bounds(self.instrument, date)

    def is_trading_day(self, date: dt.date | str | pd.Timestamp) -> bool:
        return is_trading_day(self.instrument, date)

    def early_close(self, date: dt.date | str | pd.Timestamp):
        return early_close(self.instrument, date)

    def expected_bar_count(self, date: dt.date | str | pd.Timestamp, freq: str,
                           phase: str = "rth") -> int:
        return expected_bar_count(self.instrument, date, freq, phase)

    def classify(self, ts: pd.DatetimeIndex) -> np.ndarray:
        return classify_sessions(self.instrument, ts)

    def explained_gaps(self, start: dt.date | str, end: dt.date | str) -> list[dict]:
        return explained_gaps(self.instrument, start, end)

    def sessions_covering(self, ts_min: pd.Timestamp, ts_max: pd.Timestamp) -> list[Session]:
        """Sessions whose span (incl. SPX pre_open/post_close windows) intersects
        [ts_min, ts_max]."""
        # a session opens at most ~5 calendar days before its trade date (holiday morning
        # before a weekend, e.g. Fri 2014-07-04 booked to Mon 07-07)
        a = (ts_min.tz_convert(UTC) - pd.Timedelta(days=1)).date()
        b = (ts_max.tz_convert(UTC) + pd.Timedelta(days=7)).date()
        out = []
        for s in iter_sessions(self.instrument, a, b):
            lo, hi = s.span
            if hi > ts_min and lo <= ts_max:
                out.append(s)
        return out


def get_session_rules(instrument: str) -> SessionRules:
    return SessionRules(instrument)
