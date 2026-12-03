"""f4_scaffold training samples: registered features + the next-day ES sign, all through ``Store.as_of``.

One sample per trading day ``d`` whose next trading day ``d+`` also lies inside the same training range:

* **decision time** ``T_d`` = ``d`` 15:30:01 America/New_York, i.e. the engine clock (``available_ts`` = label + 61 s)
  of the 15:29 bar, which is when the strategy computes its features in a run;
* **features** (``FEATURES``, in order): every feature value is the registered pure function
  (``src.features.runtime.function(name)``) applied to the rows ``Store.as_of`` shows at ``T_d`` inside the feature's
  registered ``lookback_seconds`` (exactly what ``src.features.runtime.online`` hands it, and what the strategy hands
  it from ``ctx.as_of(..., lookback=)`` in a run);
* **target** ``next_day_sign_es`` = 1 if ES.c.0's 15:44 bar close on ``d+`` is above its 09:35 bar close, else 0
  (the session move the strategy holds on ``d+``: in at the first bar from 09:35, flat from 15:45).

Point in time: the fit makes ONE ``Store.as_of(T_fit)`` call per input (SPX and ES.c.0 ``bars_1m``, VIX9D/VIX3M
``index_daily``), with ``T_fit`` = the last training range's end date + 1 day, 00:00 UTC (the F4 contract allows
``T <= end + 1 day``). Per-sample rows are then cut from those frames by ``available_ts <= T_d`` and
``event_time in [T_d - lookback, T_d]``, the same visibility rule ``as_of(T_d)`` applies. (A row restated between
``T_d`` and ``T_fit`` would enter the training value in its restated form: still nothing after ``T_fit``. The three
tables carry no restatements today.) Nothing else is read: the judge traces every ``as_of`` call of ``FIT``.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np
import pandas as pd

from src.features import runtime

NY = "America/New_York"
TRADE = "ES.c.0"
DECISION_LOCAL = dt.time(15, 30, 1)      # engine clock of the 15:29 bar (label + 61 s)
ENTRY_LABEL_MIN = 9 * 60 + 35            # ES bar label (NY minutes) whose close starts the target move
EXIT_LABEL_MIN = 15 * 60 + 44            # ES bar label whose close ends it (the strategy is flat from 15:45)

# How each registered feature is fed: (instrument key passed to the registry, as_of instruments, table, fields).
# Mirrors src.features.runtime._fetch for the two features used here.
FEATURE_INPUTS: dict[str, tuple[str, list[str], str, list[str]]] = {
    "rv_rth_30m": ("SPX", ["SPX"], "bars_1m", ["close"]),
    "vix_term_state": ("VIX9D", ["VIX9D", "VIX3M"], "index_daily", ["close"]),
}

Range = tuple[str, str]


def store() -> Any:
    """The store the feature runtime reads (the judge configures it on the workspace store before calling FIT)."""
    return runtime._get_store()


def lookback(name: str) -> pd.Timedelta:
    return pd.Timedelta(seconds=int(runtime.registry()[name]["lookback_seconds"]))


def feature_function(name: str) -> Callable[[pd.DataFrame, pd.Timestamp], float]:
    return runtime.function(name)


def normalise_ranges(train: Sequence[Sequence[object]]) -> list[tuple[dt.date, dt.date]]:
    if not train:
        raise ValueError("train must be a non-empty list of (start_date, end_date) ranges")
    out = []
    for r in train:
        if len(r) != 2:
            raise ValueError(f"train range {r!r} is not a (start, end) pair")
        a, b = pd.Timestamp(str(r[0])).date(), pd.Timestamp(str(r[1])).date()
        if b < a:
            raise ValueError(f"train range {r!r} ends before it starts")
        out.append((a, b))
    return sorted(out)


def fit_time(ranges: list[tuple[dt.date, dt.date]]) -> pd.Timestamp:
    """The single as_of time of a fit: last range end + 1 day, 00:00 UTC."""
    return pd.Timestamp(max(b for _, b in ranges)).tz_localize("UTC") + pd.Timedelta(days=1)


def decision_ts(day: dt.date) -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.combine(day, DECISION_LOCAL)).tz_localize(NY).tz_convert("UTC")


def _us(s: pd.Series) -> np.ndarray:
    return pd.to_datetime(s, utc=True).astype("datetime64[ns, UTC]").astype("int64").to_numpy() // 1000


def es_session_moves(es: pd.DataFrame) -> pd.DataFrame:
    """Per New York date with both an ES 09:35 and a 15:44 bar: (date, entry close, exit close), date order."""
    if es.empty:
        return pd.DataFrame(columns=["date", "entry", "exit"])
    loc = pd.to_datetime(es["event_time"], utc=True).dt.tz_convert(NY)
    m = loc.dt.hour * 60 + loc.dt.minute
    f = pd.DataFrame({"date": loc.dt.date, "m": m.to_numpy(), "close": es["close"].astype(float).to_numpy()})
    a = f[f["m"] == ENTRY_LABEL_MIN].drop_duplicates("date", keep="last").set_index("date")["close"]
    b = f[f["m"] == EXIT_LABEL_MIN].drop_duplicates("date", keep="last").set_index("date")["close"]
    j = pd.concat([a.rename("entry"), b.rename("exit")], axis=1, join="inner").sort_index()
    return j.reset_index(names="date")


class _Window:
    """Rows of one as_of frame visible at T inside [T - lookback, T] (available_ts <= T, event_time <= T)."""

    def __init__(self, frame: pd.DataFrame, lb: pd.Timedelta) -> None:
        self.frame = frame.reset_index(drop=True)
        self.ev = _us(self.frame["event_time"])
        self.av = _us(self.frame["available_ts"])
        self.lb_us = int(lb.total_seconds() * 1e6)
        self.sorted = bool(len(self.ev) < 2 or (np.diff(self.ev) >= 0).all())

    def at(self, T: pd.Timestamp) -> pd.DataFrame:
        t = int(T.value // 1000)
        if self.sorted:
            lo, hi = np.searchsorted(self.ev, t - self.lb_us, "left"), np.searchsorted(self.ev, t, "right")
            idx = np.arange(lo, hi)
        else:   # several instruments: frame is ordered by (instrument, event_time); keep that order
            idx = np.flatnonzero((self.ev >= t - self.lb_us) & (self.ev <= t))
        idx = idx[self.av[idx] <= t]
        return self.frame.iloc[idx].reset_index(drop=True)


def build(train: Sequence[Sequence[object]], features: Sequence[str]) -> tuple[np.ndarray, np.ndarray, list[dt.date]]:
    """(X, y, sample dates) for ``train``; X columns in ``features`` order. Reads only through ``Store.as_of``."""
    ranges = normalise_ranges(train)
    T = fit_time(ranges)
    st = store()
    es = st.as_of(T, TRADE, ["close"], table="bars_1m")
    moves = es_session_moves(es)
    days = list(moves["date"])
    up = (moves["exit"].to_numpy() > moves["entry"].to_numpy()).astype(np.float64)
    windows = {}
    for name in features:
        if name not in FEATURE_INPUTS:
            raise KeyError(f"f4_scaffold has no input recipe for feature {name!r} (add it to FEATURE_INPUTS)")
        _, insts, table, fields = FEATURE_INPUTS[name]
        windows[name] = (_Window(st.as_of(T, insts, fields, table=table), lookback(name)), feature_function(name))
    rows, ys, dates = [], [], []
    for i in range(len(days) - 1):
        d, nxt = days[i], days[i + 1]
        if not any(a <= d and nxt <= b for a, b in ranges):
            continue
        Td = decision_ts(d)
        rows.append([float(fn(w.at(Td), Td)) for w, fn in (windows[n] for n in features)])
        ys.append(up[i + 1])
        dates.append(d)
    X = np.asarray(rows, dtype=np.float64).reshape(len(rows), len(features))
    return X, np.asarray(ys, dtype=np.float64), dates
