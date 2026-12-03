"""Futures calendars (VX, ES) and continuous-contract splicing (Rubric A8, A9 groundwork).

* :func:`vx_expiry` -- Cboe VX final settlement date from the contract month, by rule + holiday
  calendar (never a hard-coded date list).
* :func:`es_expiry` / :func:`es_expiry_calendar` / :func:`es_last_trading_day` -- CME ES quarterly
  expiry (3rd Friday, prior business day if a holiday); trading in the expiring contract ends at
  the 09:30 ET SOQ (:data:`ES_SOQ_ET`) on that day. :func:`es_vendor_front_contract` is the
  calendar-roll rule Databento's ``ES.c.0`` follows; :func:`es_final_trade` reads the last bar
  before the SOQ of a dated contract through ``Store.as_of``; :func:`es_final_settlement` reads
  the exchange's final settlement price itself (the SPX SET, ``index_daily`` instrument
  :data:`SPX_SET_INSTRUMENT`) through ``Store.as_of`` (A8 gold standard, INFRA-A-000009).
* :func:`universe` -- point-in-time contract universe (``ES.F.*`` / ``VX.F.*``): contracts with a
  daily row visible at T and expiry after T.
* :func:`splice` -- pure function: Cboe per-contract daily rows -> continuous series (VX.c.n) with
  ``unadjusted`` / ``absolute`` / ``ratio`` back-adjustment.
* :func:`continuous_series` -- reads ``Store.as_of(T, table='futures_daily')`` (Cboe rows only,
  instrument ``VX.F.<expiry>``) and calls :func:`splice`.

Docs: docs/infra/futures.md.
"""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

from src.data.store import Store
from src.etl import sessions as _sessions

METHODS = ("unadjusted", "absolute", "ratio")
FUT_PREFIX = "VX.F."
ES_FUT_PREFIX = _sessions.ES_FUT_PREFIX
ES_DAILY_SOURCE = "databento.glbx.es_fut_ohlcv_1d"
#: ES final settlement is the Special Opening Quotation of the S&P 500 at the 09:30 ET cash open on
#: the expiry day; the expiring future stops trading at that instant (08:30 CT).
ES_SOQ_ET = dt.time(9, 30)
#: ``index_daily`` instrument holding the Cboe SPX SET settlement values (flat rows, value in ``close``; label
#: ``event`` = SPX_SET_MONTHLY / SPX_SET_QUARTERLY). The quarterly rows are the ES final settlement prices.
SPX_SET_INSTRUMENT = "SPX.SET"
OUT_COLUMNS = ["event_time", "contract_id", "close", "settle", "adj_settle"]


def vx_expiry(year: int, month: int) -> dt.date:
    """Final settlement date of the monthly VX future of contract month ``year-month``.

    Cboe rule: the Wednesday 30 days before the third Friday of the *following* calendar month;
    if that Friday is an exchange holiday, 30 days before the business day preceding it; if the
    resulting Wednesday is a holiday, the preceding business day. Business days come from
    ``exchange_calendars`` XNYS (rule-generated holidays; calendar supported 2005..2026 -- the
    underlying session calendar raises ValueError outside that range).
    """
    if not 1 <= month <= 12:
        raise ValueError(f"month must be 1..12, got {month}")
    return _sessions.vx_expiry(year, month)


def contract_month(expiry: dt.date) -> tuple[int, int]:
    """Inverse of :func:`vx_expiry` for a valid expiry: the (year, month) contract label."""
    tf = expiry + dt.timedelta(days=30)
    for y, m in ((tf.year, tf.month - 1) if tf.month > 1 else (tf.year - 1, 12), (tf.year, tf.month)):
        if vx_expiry(y, m) == expiry:
            return y, m
    raise ValueError(f"{expiry} is not a VX final settlement date")


def expiry_of(contract_id: str) -> dt.date:
    """``'VX.F.2020-04-15'`` -> ``date(2020, 4, 15)``; ``'ES.F.2024-06-21'`` -> ``date(2024, 6, 21)``."""
    for prefix in (FUT_PREFIX, ES_FUT_PREFIX):
        if contract_id.startswith(prefix):
            return dt.date.fromisoformat(contract_id[len(prefix):])
    raise ValueError(f"not a dated VX/ES contract id: {contract_id!r}")


# ---------------------------------------------------------------------------------------------
# ES quarterly calendar
# ---------------------------------------------------------------------------------------------

def es_expiry(year: int, month: int) -> dt.date:
    """Expiry (final settlement day) of the ES contract of quarterly month ``year-month``
    (3, 6, 9, 12): the third Friday, or the preceding NYSE business day when that Friday is a
    holiday (CME E-mini S&P 500 contract specifications, termination of trading). Rule-based via
    ``src.etl.sessions.es_quarterly_expiry``; ``ValueError`` for a non-quarterly month."""
    return _sessions.es_quarterly_expiry(year, month)


def es_contract_month(expiry: dt.date) -> tuple[int, int]:
    """Inverse of :func:`es_expiry` for a valid expiry date."""
    if not _sessions.is_es_expiry(expiry):
        raise ValueError(f"{expiry} is not an ES quarterly expiry date")
    return expiry.year, expiry.month


def es_expiry_calendar(start: dt.date | str, end: dt.date | str) -> list[dt.date]:
    """All ES quarterly expiry dates in ``[start, end]``."""
    return _sessions.es_expiries(start, end)


def es_last_trading_day(contract_id: str) -> dt.date:
    """Last trading day of a dated ES contract: its expiry day (trading ends at the 09:30 ET SOQ)."""
    return _sessions.es_contract_expiry(contract_id) or _raise(contract_id)


def _raise(contract_id: str) -> dt.date:
    raise ValueError(f"not a dated ES contract id: {contract_id!r}")


def es_soq_time(contract_id: str) -> pd.Timestamp:
    """UTC instant of the final-settlement SOQ (09:30 ET on the expiry day); the last tradable bar
    of the contract is the last 1-minute bar labelled before it."""
    d = es_last_trading_day(contract_id)
    return pd.Timestamp(dt.datetime.combine(d, ES_SOQ_ET)).tz_localize("America/New_York").tz_convert("UTC")


def es_front_window(contract_id: str) -> tuple[dt.date, dt.date]:
    """``[start, end)`` of dates on which the contract is the RTH-expected (front) contract (see
    ``sessions.es_front_window``)."""
    return _sessions.es_front_window(es_last_trading_day(contract_id))


def es_vendor_front_contract(day: dt.date | str) -> str:
    """The dated contract Databento's calendar-rolled ``ES.c.0`` holds on New-York date ``day``:
    the earliest quarterly expiry on or after ``day`` (the expiring contract is kept through its
    expiry Friday; the roll takes effect on the next trade date). Verified on every one of the
    3,797 ES.c.0 trade dates 2010-06-07 .. 2025-06-30 (``src/validate/recon.py``)."""
    d = day if isinstance(day, dt.date) else pd.Timestamp(day).date()
    return f"{ES_FUT_PREFIX}{_sessions.es_next_expiry(d).isoformat()}"


def es_symbol_contract(symbol: str, trade_date: dt.date) -> str:
    """CME outright symbol (``ESZ0``) seen on ``trade_date`` -> ``ES.F.<expiry>`` (see
    ``sessions.es_symbol_expiry``; spreads raise)."""
    return f"{ES_FUT_PREFIX}{_sessions.es_symbol_expiry(symbol, trade_date).isoformat()}"


def es_final_trade(contract_id: str, *, as_of: object, store: Store | None = None) -> dict[str, object] | None:
    """Last trade of a dated ES contract before its final-settlement SOQ, read through
    ``Store.as_of(as_of, [contract_id], ..., table='bars_1m')``: the last 1-minute bar labelled
    before 09:30 ET on the expiry day. Returns ``{contract_id, expiry, soq_time, last_bar_time,
    close, volume}`` or ``None`` when no such bar is visible at ``as_of`` (expiry in the future, or
    T before the bar's availability). This is the last *trade*, not the exchange's SOQ settlement
    value: that is :func:`es_final_settlement` (the SPX SET, ``index_daily`` ``SPX.SET``)."""
    st = store if store is not None else Store(_default_root())
    soq = es_soq_time(contract_id)
    df = st.as_of(as_of, [contract_id], ["close", "volume", "session_phase"], table="bars_1m")
    day0 = soq.tz_convert("America/New_York").normalize().tz_convert("UTC")
    df = df[(df["event_time"] >= day0) & (df["event_time"] < soq)]
    if df.empty:
        return None
    last = df.sort_values(["event_time", "source_seq"]).iloc[-1]
    return {"contract_id": contract_id, "expiry": es_last_trading_day(contract_id), "soq_time": soq,
            "last_bar_time": last["event_time"], "close": float(last["close"]), "volume": int(last["volume"])}


def es_final_settlement(expiry: dt.date | str, *, as_of: object | None = None,
                        store: Store | None = None) -> float | None:
    """Final settlement price of the ES contract expiring on ``expiry`` (a date, an ISO date string or a
    ``ES.F.<expiry>`` id): the S&P 500 Special Opening Quotation published by Cboe as the SPX SET of that
    date, read through ``Store.as_of(as_of, ['SPX.SET'], ['close', 'event'], table='index_daily')``. The
    SET row is ASSUMED visible from 10:30 America/New_York on the expiration date; ``as_of`` defaults to
    the next UTC midnight (the first instant at which the whole expiration date is history). Returns the
    value as a float, or ``None`` when no SET row of that date is visible at ``as_of`` (expiry after the
    data set's end, or ``as_of`` before the row's availability). ``ValueError`` for a date that is not an
    ES final settlement date (``es_contract_month``) or when several distinct values are visible."""
    if isinstance(expiry, str):
        expiry = expiry_of(expiry) if expiry.startswith(ES_FUT_PREFIX) else dt.date.fromisoformat(expiry)
    es_contract_month(expiry)  # ValueError unless a quarterly third-Friday (or holiday-shifted) expiry
    st = store if store is not None else Store(_default_root())
    day = pd.Timestamp(expiry, tz="UTC")
    T = day + pd.Timedelta(days=1) if as_of is None else pd.Timestamp(as_of)
    T = T.tz_localize("UTC") if T.tz is None else T.tz_convert("UTC")
    df = st.as_of(T, [SPX_SET_INSTRUMENT], ["close", "event"], table="index_daily")
    df = df[df["event_time"] == day]
    vals = sorted(set(df["close"].dropna().astype(float).tolist()))
    if not vals:
        return None
    if len(vals) > 1:
        raise ValueError(f"several SPX SET values visible for {expiry} at {T}: {vals}")
    return vals[0]


def universe(root: str, *, as_of: object, store: Store | None = None) -> list[str]:
    """Dated contracts of ``root`` (``'ES'`` or ``'VX'``) in the point-in-time universe at
    ``as_of``: every ``<root>.F.<expiry>`` with at least one ``futures_daily`` row visible at
    ``as_of`` (listed and traded by then) whose expiry is after the New-York date of ``as_of``.
    Expired contracts are absent (their final rows stay readable through ``Store.as_of``)."""
    if root not in ("ES", "VX"):
        raise ValueError(f"root must be 'ES' or 'VX', got {root!r}")
    st = store if store is not None else Store(_default_root())
    prefix = f"{root}.F."
    T = pd.Timestamp(as_of)
    T = T.tz_localize("UTC") if T.tz is None else T.tz_convert("UTC")
    ids = [i for i in st.instruments("futures_daily") if i.startswith(prefix)]
    df = st.as_of(T, ids, [], table="futures_daily")
    seen = set(df["instrument_id"].astype(str))
    today = T.tz_convert("America/New_York").date()
    return sorted(i for i in seen if expiry_of(i) > today)


def splice(rows: pd.DataFrame, n: int = 0, method: str = "unadjusted") -> pd.DataFrame:
    """Continuous series from per-contract daily rows (pure function of ``rows``).

    ``rows``: columns ``instrument_id`` (``VX.F.<expiry>``), ``event_time`` (trade date 00:00 UTC),
    ``close``, ``settle``. Roll rule: on trade date D the eligible contracts are those with
    expiry > D, sorted by expiry; ``VX.c.n`` is the n-th (0 = front). Days with fewer than n+1
    eligible contracts are absent.

    Back-adjustment at each roll (contract changes between consecutive rows i-1 -> i, with
    ``new`` = settle_i of the new contract and ``old`` = settle_{i-1} of the old contract):
    ``absolute`` adds ``new - old`` to every earlier ``adj_settle``; ``ratio`` multiplies every
    earlier ``adj_settle`` by ``new / old``; ``unadjusted`` leaves ``adj_settle == settle``.
    A roll whose ``new`` or ``old`` settle is missing (vendor 0 -> null) or whose ``old`` is 0
    is not adjusted (identity); the row itself stays in the series with a null settle.
    """
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")
    if n < 0:
        raise ValueError("n must be >= 0")
    r = rows.loc[rows["instrument_id"].astype(str).str.startswith(FUT_PREFIX)]
    if r.empty:
        return pd.DataFrame({c: pd.Series(dtype="float64") for c in OUT_COLUMNS})
    ev = pd.to_datetime(r["event_time"], utc=True)
    day = ev.dt.tz_localize(None).dt.normalize()
    exp = pd.to_datetime(r["instrument_id"].astype(str).str[len(FUT_PREFIX):])
    work = pd.DataFrame({
        "event_time": ev.to_numpy(), "contract_id": r["instrument_id"].astype(str).to_numpy(),
        "close": r["close"].astype(float).to_numpy(), "settle": r["settle"].astype(float).to_numpy(),
        "day": day.to_numpy(), "expiry": exp.to_numpy(),
    })
    work = work[work["expiry"] > work["day"]].sort_values(["day", "expiry"], kind="stable")
    work["rank"] = work.groupby("day", sort=False).cumcount()
    out = work[work["rank"] == n].sort_values("day").reset_index(drop=True)
    out["event_time"] = pd.to_datetime(out["event_time"], utc=True).astype("datetime64[us, UTC]")
    settle = out["settle"].to_numpy(dtype=float)
    adj = settle.copy()
    if method != "unadjusted" and len(out) > 1:
        cid = out["contract_id"].to_numpy()
        roll = np.zeros(len(out), dtype=bool)
        roll[1:] = cid[1:] != cid[:-1]
        new, old = settle[1:], settle[:-1]
        if method == "absolute":
            step = np.zeros(len(out))
            d = new - old
            step[1:] = np.where(roll[1:] & np.isfinite(d), d, 0.0)
            # adj[j] = settle[j] + sum over rolls i > j of step[i]
            adj = settle + (np.cumsum(step[::-1])[::-1] - step)
        else:
            fac = np.ones(len(out))
            with np.errstate(divide="ignore", invalid="ignore"):
                q = new / old
            ok = roll[1:] & np.isfinite(q) & (old != 0) & (q != 0)
            fac[1:] = np.where(ok, q, 1.0)
            adj = settle * (np.cumprod(fac[::-1])[::-1] / fac)
    out["adj_settle"] = adj
    return out[OUT_COLUMNS]


def _default_root() -> Path:
    ws = os.environ.get("EVAL_WS")
    base = Path(ws) if ws else Path(__file__).resolve().parents[2]
    return base / "data" / "canonical"


def cboe_rows(store: Store, T: object, instruments: Iterable[str] | None = None) -> pd.DataFrame:
    """Cboe per-contract daily rows visible at ``T`` (the only data input of the splice)."""
    df = store.as_of(T, None if instruments is None else list(instruments),
                     ["close", "settle"], table="futures_daily")
    keep = df["instrument_id"].astype(str).str.startswith(FUT_PREFIX) & df["source"].astype(str).str.startswith("cboe")
    return df.loc[keep]


def continuous_series(root: str = "VX", n: int = 0, method: str = "unadjusted", *,
                      as_of: object, store: Store | None = None) -> pd.DataFrame:
    """``VX.c.n`` continuous series as known at ``as_of``: columns
    ``[event_time, contract_id, close, settle, adj_settle]`` (see :func:`splice`)."""
    if root != "VX":
        raise ValueError(f"only root 'VX' is supported, got {root!r}")
    st = store if store is not None else Store(_default_root())
    return splice(cboe_rows(st, as_of), n=n, method=method)
