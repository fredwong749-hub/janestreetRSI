"""Real-data ``ctx`` for the RSI champion v006 at the TRADING cutoff (RSI-MONET-001, H1.1 rule 8).

``rsi/README.md`` defines the ctx a forecast version sees; the harness implements it on ``Store.as_of`` at the RSI cutoff
(D 20:00:01 ET). A strategy may not hold a Store (Rubric B3: the engine ``Context`` is the one data path), so this
adapter implements the same contract on any object with ``as_of(instruments, fields, table=None, lookback=None)``
whose clock ``now`` is at or after the cutoff (the engine ``Context`` in a backtest; ``StoreSource`` below in the
offline scripts and tests), and **binds every read to the cutoff** by keeping only rows with
``event_time``, ``available_ts``, ``knowledge_from`` and ``valid_from`` <= cutoff (the ``Store.as_of`` visibility rule
at T = cutoff). The one difference from ``Store.as_of(cutoff)``: a row whose ``knowledge_to`` / ``valid_to`` falls in
(cutoff, now] is missing (the engine clock is at most a few seconds past the cutoff; no such row exists in the store).

Trading cutoff (ruling R1 of docs/decisions/2026-11-17-rsi-monet-001.md): the scheduled NYSE close of D (16:00:00 ET,
13:00:00 ET on the NYSE early-close days), NOT the RSI cutoff 20:00:01: the D 16:00 ``options_eod`` chain becomes
visible only at 20:00:01 ET, so at the trading cutoff v006's IV2 input is the D-1 chain (``implied_var_prev_chain``).

ctx members (rsi/README.md 'What ctx gives'):

* ``ctx.sample``: ``date`` D, ``cutoff_ts`` (the trading cutoff, UTC), ``stratum`` = ``"trading"``.
* ``ctx.data.table(name, instrument=None, start=None)``: the source's ``as_of`` bound to the cutoff.
* ``ctx.data.instruments(table)``: NOT available (the engine Context has no metadata path); raises. v006 calls it only
  inside ``implied_var`` (the option-id index), which this adapter replaces by rule-generated ids (ruling R4).
* ``ctx.features(ids)``: NOT available (the feature runtime holds its own Store); raises. v006 never calls it.
* ``ctx.cache``, ``ctx.params`` (v006's params.json), ``ctx.sessions(start)``, ``ctx.next_session()`` (the judge's
  calendar as known at D: ``Calendar`` copied from rsi/_testing/fake_api.py), ``ctx.fit_cache(key, fn, refit)``
  (memoised per (key, refit, anchor) for the life of the ``Forecaster``; ``fn(data)`` gets a view bound to the
  anchor's trading cutoff).

``Forecaster.forecast(source, day)`` runs v006's stages ``fit_har``, ``predict`` and ``combine`` verbatim
(``v006_pipeline.py`` is a byte copy of rsi/versions/v006/pipeline.py, tested), ``load_rv`` through an incremental
label cache that returns exactly v006's ``load_rv`` dict (tested against the verbatim stage), and
``implied_var_prev_chain`` (v006's IV2 helpers on the D-1 chain). No label (``rv`` / ``gap2`` of D+1 or later) is ever
read: every read is bound to the cutoff of D.
"""
from __future__ import annotations

import datetime as dt
import functools
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from src.strategies.rsi_monet_v006 import v006_pipeline as v

NY = "America/New_York"
REFITS = ("D", "W", "M")
BIND_COLUMNS = ("event_time", "available_ts", "knowledge_from", "valid_from")  # Store.as_of visibility (<= T)
BAR_FIELDS = ["open", "close", "session_phase"]          # what v006's session_labels reads from bars_1m
ENGINE_MAX_LOOKBACK = pd.Timedelta(days=9)  # source: < the run config's history_days 10 (engine lookback limit)
STRIKE_STEP = 5.0     # source: Cboe SPX/SPXW listed strike interval near the money (5 index points); 38 of 633,885
#                       SPX/SPXW options_eod ids are off this grid (store count 2026-11-17) and are not generated
ROOTS = ("SPX", "SPXW")
CHAIN_FIELDS = ["bid", "ask", "strike", "cp_flag", "settlement_time"]   # what v006's chain_quotes reads
CP = ("C", "P")

# v006 params.json (rsi/versions/v006/params.json, keys without '_'; tests/test_rsi_monet_v006.py checks equality)
V006_PARAMS: dict[str, float] = {
    "lc_a": -0.3473446572941209,
    "lc_har": 0.3618767587081427,
    "lc_iv": 0.6456638973273534,
    "lc_smear": 0.185469846375573,
}
# r-bar params.json phi (harness: benchmarks_h1s1.json overnight_share_phi; IV2_rth = (1 - phi) IV2_cc; tested)
PHI = 0.19090870462537995

# ----------------------------------------------------------------------------------------------------- calendar
# Copied (not imported) from rsi/_testing/fake_api.py, itself a copy of the judge's eval/rsi/problem.py / api.Calendar
# (harness-eval-dev 513dd27). tests/test_rsi_monet_v006.py checks the copy against fake_api.
HISTORY_START = pd.Timestamp("2008-01-02")   # source: eval/rsi/problem.py HISTORY_START
TEST_END = pd.Timestamp("2025-06-30")        # source: eval/rsi/problem.py TEST_END
CALENDAR_HORIZON = pd.Timedelta(days=60)     # source: eval/rsi/problem.py CALENDAR_HORIZON
UNSCHEDULED_CLOSURES = {
    "2012-10-29": "2012-10-28",  # source: NYSE Euronext announcement Sun 2012-10-28 (Hurricane Sandy, equities closed Mon)
    "2012-10-30": "2012-10-29",  # source: NYSE Euronext announcement Mon 2012-10-29 (Sandy closure extended to Tue)
    "2018-12-05": "2018-12-01",  # source: NYSE announcement Sat 2018-12-01 (national day of mourning, G. H. W. Bush)
    "2025-01-09": "2024-12-30",  # source: NYSE announcement 2024-12-30 (national day of mourning, J. Carter; judge: date from memory, not re-verified offline)
}


@functools.lru_cache(maxsize=1)
def calendar_payload() -> dict:
    """eval/rsi/problem.calendar_payload: realised XNYS sessions HISTORY_START .. TEST_END + CALENDAR_HORIZON (ISO
    dates, exchange_calendars offline rules) and UNSCHEDULED_CLOSURES."""
    import exchange_calendars as xc

    cal = xc.get_calendar("XNYS", start="2007-01-01", end="2026-12-31")
    s = pd.DatetimeIndex(cal.sessions_in_range(HISTORY_START, TEST_END + CALENDAR_HORIZON)).tz_localize(None)
    return {"sessions": [d.date().isoformat() for d in s], "closures": dict(UNSCHEDULED_CLOSURES)}


class Calendar:
    """eval/rsi/api.Calendar (verbatim logic): ``known_at(D)`` = realised sessions plus every closure announced
    after D = ``problem.sessions_known_at(D)``."""

    def __init__(self, sessions: list[str], closures: dict[str, str]):
        self._real = tuple(sorted(dt.date.fromisoformat(d) for d in sessions))
        self._closures = tuple(sorted((dt.date.fromisoformat(c), dt.date.fromisoformat(a))
                                      for c, a in closures.items()))
        self._memo: dict[dt.date, tuple[dt.date, ...]] = {}

    @classmethod
    def from_payload(cls, payload: dict) -> "Calendar":
        return cls(list(payload["sessions"]), dict(payload.get("closures") or {}))

    @property
    def last(self) -> dt.date:
        return self._real[-1]

    def known_at(self, d: dt.date) -> tuple[dt.date, ...]:
        got = self._memo.get(d)
        if got is None:
            back = [c for c, a in self._closures if a > d and self._real[0] <= c <= self._real[-1]]
            got = tuple(sorted(set(self._real) | set(back))) if back else self._real
            self._memo[d] = got
        return got


def trading_cutoff(day: dt.date | str) -> pd.Timestamp:
    """The scheduled NYSE close of D in UTC: 16:00:00 ET, 13:00:00 ET on v006's early-close days (ruling R1)."""
    d = pd.Timestamp(str(day)).normalize()
    minute = v.close_minute(d)
    return (d + pd.Timedelta(minutes=minute)).tz_localize(NY).tz_convert("UTC")


def anchor_date(d: dt.date, refit: str) -> dt.date:
    """``eval/rsi/api.anchor_date``: the sample date (D), its ISO week's Monday (W), the 1st of its month (M)."""
    if refit == "D":
        return d
    if refit == "W":
        return d - dt.timedelta(days=d.weekday())
    if refit == "M":
        return d.replace(day=1)
    raise ValueError(f"refit must be one of {REFITS}")


# ----------------------------------------------------------------------------------------------------- data
class StoreSource:
    """``as_of`` source for the offline scripts and tests: ``Store.as_of(now, ...)`` with the engine's ``lookback``
    semantics (rows with ``event_time >= now - lookback``). Never used inside a backtest (the engine Context is)."""

    max_lookback = None   # no engine history_days limit

    def __init__(self, store: Any, now: pd.Timestamp) -> None:
        self.store = store
        self.now = pd.Timestamp(now)

    def as_of(self, instruments: Any, fields: Any, table: str | None = None, lookback: Any = None) -> pd.DataFrame:
        df = self.store.as_of(self.now, instruments, fields, table=table)
        if lookback is not None:
            df = df[df["event_time"] >= self.now - pd.Timedelta(lookback)].reset_index(drop=True)
        return df


def bind(df: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """Keep the rows ``Store.as_of(cutoff)`` would return out of a frame read at a later clock."""
    if df.empty:
        return df
    m = np.ones(len(df), dtype=bool)
    for c in BIND_COLUMNS:
        if c in df.columns:
            m &= (pd.to_datetime(df[c], utc=True) <= cutoff).to_numpy()
    return df[m].reset_index(drop=True)


class DataView:
    """``ctx.data``: the source's ``as_of`` bound to ``cutoff``."""

    __slots__ = ("_src", "_T")

    def __init__(self, source: Any, cutoff: pd.Timestamp) -> None:
        object.__setattr__(self, "_src", source)
        object.__setattr__(self, "_T", cutoff)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("DataView is read-only")

    def table(self, name: str, instrument: str | Sequence[str] | None = None, start: object | None = None,
              fields: Sequence[str] | None = None, lookback: pd.Timedelta | None = None) -> pd.DataFrame:
        inst = instrument if instrument is None or isinstance(instrument, str) else list(instrument)
        df = bind(self._src.as_of(inst, None if fields is None else list(fields), table=name, lookback=lookback),
                  self._T)
        if start is not None:
            s = pd.Timestamp(start)  # type: ignore[arg-type]
            s = s.tz_localize("UTC") if s.tzinfo is None else s.tz_convert("UTC")
            df = df[pd.to_datetime(df["event_time"], utc=True) >= s].reset_index(drop=True)
        return df

    def instruments(self, table: str) -> list[str]:
        raise NotImplementedError("ctx.data.instruments is not available at the trading cutoff (engine Context has "
                                  "no metadata path; ruling R4: option ids are generated by rule)")


@dataclass(frozen=True)
class Sample:
    date: dt.date
    cutoff_ts: pd.Timestamp
    stratum: str = "trading"


@dataclass
class Ctx:
    sample: Sample
    data: DataView
    params: dict[str, Any]
    _fit: dict[tuple[str, str, dt.date], Any]
    _cal: Calendar
    _src: Any
    cache: dict[str, Any] = field(default_factory=dict)

    def sessions(self, start: object = None) -> list[dt.date]:
        known = self._cal.known_at(self.sample.date)
        if start is None:
            return list(known)
        s = pd.Timestamp(start).date()  # type: ignore[arg-type]
        return [d for d in known if d >= s]

    def next_session(self) -> dt.date:
        nxt = self.sessions(self.sample.date + dt.timedelta(days=1))
        if not nxt:
            raise RuntimeError("the session calendar ends before the next session")
        return nxt[0]

    def features(self, ids: Iterable[str]) -> dict[str, float]:
        raise NotImplementedError("ctx.features is not available at the trading cutoff (v006 does not call it)")

    def fit_cache(self, key: str | int | tuple, fn: Callable[[DataView], Any], refit: str = "D") -> Any:
        if not isinstance(key, (str, int, tuple)):
            raise TypeError("fit_cache key must be str, int or tuple")
        a = anchor_date(self.sample.date, refit)
        k = (repr(key), refit, a)
        if k not in self._fit:
            T = min(trading_cutoff(a), self.sample.cutoff_ts)
            self._fit[k] = fn(DataView(self._src, T))
        return self._fit[k]


# ----------------------------------------------------------------------------------------------------- IV2 at the trading cutoff
def option_ids(day: pd.Timestamp, spot: float) -> list[str]:
    """Every SPX / SPXW id v006's ``select_ids`` could keep for chain date ``day`` and close ``spot``: each calendar
    date in (day, day + MAX_EXPIRY_DAYS], both roots and rights, every STRIKE_STEP strike within ATM_BAND of spot
    (ruling R4: ids by rule instead of the metadata index; ids that do not exist simply return no rows)."""
    if not (np.isfinite(spot) and spot > 0):
        return []
    lo = math.ceil(spot * (1 - v.ATM_BAND) / STRIKE_STEP)
    hi = math.floor(spot * (1 + v.ATM_BAND) / STRIKE_STEP)
    strikes = [f"{k * STRIKE_STEP:g}" for k in range(lo, hi + 1)]
    days = [(day + pd.Timedelta(days=i)).date().isoformat() for i in range(1, v.MAX_EXPIRY_DAYS + 1)]
    return sorted(f"SPXO.{r}.{e}.{c}.{k}" for r in ROOTS for e in days for c in CP for k in strikes)


def implied_var_prev_chain(ctx: Ctx, sample: Sample, upstream: dict[str, dict], prev: dt.date,
                           prev_close: float) -> dict:
    """v006 ``implied_var`` at the trading cutoff (ruling R3): the newest chain visible at D 16:00 is the D-1 (``prev``)
    16:00 snapshot. v006's helpers (``chain_quotes``, ``iv2_from_chain``) run on it with the chain date ``prev``,
    strikes centred on the ``prev`` close (as v006 centres on its chain date's close), after dropping every expiry
    with no NYSE session after D (an expiry inside (prev, D] measures D's own, already realised, variance).
    ``iv2_cc`` = ATM total variance / sessions in (prev, E] (PM) or (prev, E) (AM), as v006."""
    D = pd.Timestamp(str(sample.date)).normalize()
    P = pd.Timestamp(str(prev)).normalize()
    ids = option_ids(P, prev_close)
    fr = ctx.data.table("options_eod", ids, fields=CHAIN_FIELDS) if ids else pd.DataFrame()
    cols = ["E", "K", "cp", "mid", "pm"]
    q = v.chain_quotes(fr, P) if len(fr) else pd.DataFrame(columns=cols)
    sessions = pd.DatetimeIndex([pd.Timestamp(d) for d in ctx.sessions(P.date())])
    if len(q):
        beyond = np.array([v.expiry_clock(D, pd.Timestamp(E), bool(pm), sessions) >= 1
                           for E, pm in zip(q["E"], q["pm"])], dtype=bool)
        q = q[beyond].reset_index(drop=True)
    res = v.iv2_from_chain(q, P, sessions)
    return {**res, "chain_date": P.date().isoformat(), "n_ids": len(ids), "store_rows": int(len(fr)),
            "n_quotes": int(len(q))}


# ----------------------------------------------------------------------------------------------------- forecaster
LABEL_COLS = ["rv", "rsn", "gap2", "open_px", "close_px"]


class Forecaster:
    """v006 at the trading cutoff of each D, in increasing D (state: the label cache and ``fit_cache``)."""

    def __init__(self, params: dict[str, float] | None = None, phi: float = PHI) -> None:
        self.params = dict(V006_PARAMS if params is None else params)
        self.phi = float(phi)
        self.cal = Calendar.from_payload(calendar_payload())
        self._fit: dict[tuple[str, str, dt.date], Any] = {}
        self._labels: pd.DataFrame | None = None   # complete sessions strictly before the last forecast date

    # -- load_rv: v006's output dict, labels of finished sessions cached
    def _labels_upto(self, ctx: Ctx, source: Any) -> pd.DataFrame:
        cutoff = ctx.sample.cutoff_ts
        sessions = ctx.sessions()
        today = pd.Timestamp(cutoff.tz_convert(NY).date())
        cache = self._labels
        if cache is not None and len(cache) and cache.index[-1] >= today:
            cache = None   # a forecast for an earlier date: start over (scripts only; the engine moves forward)
        last = cache.index[-1] if cache is not None and len(cache) else None
        max_lb = getattr(source, "max_lookback", ENGINE_MAX_LOOKBACK)
        lb = None
        if last is not None:
            start_local = pd.Timestamp(last).tz_localize(NY).tz_convert("UTC")
            need = pd.Timestamp(getattr(source, "now", cutoff)) - start_local
            if max_lb is None or need <= max_lb:
                lb = need
        if lb is None:
            bars = ctx.data.table("bars_1m", "SPX", fields=BAR_FIELDS)
            lab = v.session_labels(bars, cutoff, sessions)
        else:
            bars = ctx.data.table("bars_1m", "SPX", fields=BAR_FIELDS, lookback=lb)
            new = v.session_labels(bars, cutoff, [d for d in sessions if pd.Timestamp(d) >= last])
            new = new[new.index > last]
            lab = pd.concat([cache, new])
        self._labels = lab[lab.index < today]
        return lab

    def load_rv(self, ctx: Ctx, source: Any) -> dict:
        s = self._labels_upto(ctx, source)
        return {"dates": [d.date().isoformat() for d in s.index], "rv": [float(x) for x in s["rv"]],
                "rsn": [float(x) for x in s["rsn"]],
                "gap2": [float(x) for x in s["gap2"]], "close_px": float(s["close_px"].iloc[-1]) if len(s) else math.nan,
                "_close_series": s["close_px"]}

    def ctx_for(self, source: Any, day: dt.date | str) -> Ctx:
        d = pd.Timestamp(str(day)).date()
        T = trading_cutoff(d)
        return Ctx(Sample(d, T), DataView(source, T), dict(self.params), self._fit, self.cal, source)

    def forecast(self, source: Any, day: dt.date | str) -> dict[str, Any]:
        """Stage outputs of v006 at D's trading cutoff plus the signal ``s`` = ln h_rth - ln((1 - phi) iv2_cc)."""
        ctx = self.ctx_for(source, day)
        if pd.Timestamp(getattr(source, "now", ctx.sample.cutoff_ts)) < ctx.sample.cutoff_ts:
            raise RuntimeError("source clock before the trading cutoff")
        up: dict[str, dict] = {}
        lr = self.load_rv(ctx, source)
        closes = lr.pop("_close_series")
        up["load_rv"] = lr
        up["fit_har"] = v.fit_har(ctx, ctx.sample, dict(up))
        up["predict"] = v.predict(ctx, ctx.sample, dict(up))
        past = [d for d in ctx.sessions() if d < ctx.sample.date]
        prev = past[-1]
        pts = pd.Timestamp(prev)
        prev_close = float(closes.loc[pts]) if pts in closes.index else math.nan
        up["implied_var"] = implied_var_prev_chain(ctx, ctx.sample, dict(up), prev, prev_close)
        up["combine"] = v.combine(ctx, ctx.sample, dict(up))
        iv2 = float(up["implied_var"]["iv2_cc"])
        h = float(up["combine"]["h_rth"])
        ok = np.isfinite(iv2) and iv2 > 0 and np.isfinite(h) and h > 0
        s = math.log(h) - math.log((1 - self.phi) * iv2) if ok else math.nan
        return {"date": ctx.sample.date.isoformat(), "cutoff": ctx.sample.cutoff_ts.isoformat(), "s": s,
                "h_rth": h, "iv2_cc": iv2, "iv2_rth": (1 - self.phi) * iv2 if ok else math.nan,
                "spot": float(up["load_rv"]["close_px"]), "prev": prev.isoformat(), "stages": up}
