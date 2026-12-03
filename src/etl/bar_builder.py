"""The one and only bar builder in the system.

``build_bars(events, freq, session_rules)`` aggregates trades/ticks *or* finer bars into
``1m / 5m / 15m / 30m / 1h / 1d`` bars, strictly inside the session bounds defined by
``src/etl/sessions.py``.

Contract
--------
* **Input** (pandas DataFrame, any row order):
  - ticks: column ``ts`` (tz-aware) + ``price`` [+ ``size``]; or
  - bars:  column ``ts`` (tz-aware, bar *start*) + ``open, high, low, close`` [+ ``volume``];
    the source bar width is ``src_freq`` (default ``"1m"``).
  A ``DatetimeIndex`` named ``ts``/``ts_event`` is accepted in place of the ``ts`` column.
  Naive timestamps are rejected (no implicit time zone).
* **Output**: one row per non-empty bucket, sorted by ``(ts, session_phase)``, columns
  ``ts`` (UTC bar start), ``trade_date``, ``session_phase`` (``classify_session`` of every
  minute in the bar: ``rth``/``eth`` = tradable, ``pre_open``/``post_close`` = SPX vendor prints
  outside the index session, kept but never expected nor tradable),
  ``open, high, low, close, volume``,
  ``n_events`` (input rows aggregated), ``n_missing_src`` (bar input only: source bars
  missing inside the bucket; ``<NA>`` for tick input), ``partial`` (bucket shorter than
  ``freq`` because the session ends/breaks first, e.g. an early close; for ``1d`` it marks
  abbreviated sessions).
* **Session rules**: buckets are anchored at the start of each phase segment (session open,
  end of each break, RTH open and close), so no bar straddles a phase boundary. Records in
  a ``halt`` or ``closed`` phase are dropped and counted; no bar is ever produced there.
  ``1d`` = one bar per (session, phase). The last bucket before a close or
  break may be shorter than ``freq`` and is flagged ``partial``. The SPX closing-print
  minute (16:00 ET / 13:00 ET) is folded into the preceding bucket for ``freq > 1m``.
* **Gaps are never filled**: empty buckets are not emitted and missing source minutes
  are listed in the :class:`BuildReport` (``build_bars_with_report``) and counted in
  ``n_missing_src``; ``build_bars`` also stores a summary in ``bars.attrs``.
* **Invariants by construction**: invalid input rows (NaN/non-positive price, negative
  volume, ``low > min(open, close)`` or ``high < max(open, close)``) raise ``ValueError``
  (``on_invalid="raise"``, default) or are dropped and counted (``"drop"``). From valid
  rows ``high = max(high)`` and ``low = min(low)`` bound every open/close in the bucket.
* **Deterministic**: stable sort on ``ts`` (input order breaks ties between ticks with
  equal timestamps); same input -> byte-identical output.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from src.etl.sessions import (
    _PHASE_RANK,
    TRADABLE_PHASES,
    Session,
    SessionRules,
    bucket_layout,
    freq_minutes,
    get_session_rules,
)

OUTPUT_COLUMNS = [
    "ts", "trade_date", "session_phase", "open", "high", "low", "close", "volume",
    "n_events", "n_missing_src", "partial",
]
_NS_PER_MIN = 60_000_000_000


@dataclass
class BuildReport:
    instrument: str
    freq: str
    input_kind: str                       # "ticks" | "bars"
    n_input: int = 0
    n_rejected: int = 0
    n_outside_session: int = 0
    n_bars: int = 0
    n_partial_bars: int = 0
    sessions: list = field(default_factory=list)            # trade dates touched by input
    missing_src_minutes: pd.DatetimeIndex = field(
        default_factory=lambda: pd.DatetimeIndex([], tz="UTC"))
    empty_buckets: pd.DatetimeIndex = field(
        default_factory=lambda: pd.DatetimeIndex([], tz="UTC"))
    n_bars_by_phase: dict = field(default_factory=dict)

    def summary(self) -> dict:
        return {
            "instrument": self.instrument, "freq": self.freq, "input_kind": self.input_kind,
            "n_input": self.n_input, "n_rejected": self.n_rejected,
            "n_outside_session": self.n_outside_session, "n_bars": self.n_bars,
            "n_partial_bars": self.n_partial_bars, "n_sessions": len(self.sessions),
            "n_missing_src_minutes": len(self.missing_src_minutes),
            "n_empty_buckets": len(self.empty_buckets),
            "n_bars_by_phase": dict(self.n_bars_by_phase),
        }


def _normalize(events: pd.DataFrame, src_freq: str) -> tuple[pd.DataFrame, str]:
    df = events
    if "ts" not in df.columns:
        if isinstance(df.index, pd.DatetimeIndex):
            df = df.reset_index(names="ts")
        elif "ts_event" in df.columns:
            df = df.rename(columns={"ts_event": "ts"})
        else:
            raise ValueError("events need a 'ts' column or a DatetimeIndex")
    ts = pd.DatetimeIndex(df["ts"])
    if ts.tz is None:
        raise ValueError("event timestamps must be tz-aware (UTC); naive timestamps rejected")
    ts = ts.tz_convert("UTC").as_unit("ns")

    if {"open", "high", "low", "close"} <= set(df.columns):
        kind = "bars"
        o = df["open"].to_numpy(dtype="float64")
        h = df["high"].to_numpy(dtype="float64")
        lo = df["low"].to_numpy(dtype="float64")
        c = df["close"].to_numpy(dtype="float64")
        v = df["volume"].to_numpy() if "volume" in df.columns else np.zeros(len(df), "int64")
    elif "price" in df.columns:
        kind = "ticks"
        p = df["price"].to_numpy(dtype="float64")
        o = h = lo = c = p
        v = df["size"].to_numpy() if "size" in df.columns else np.zeros(len(df), "int64")
    else:
        raise ValueError("events must have open/high/low/close (bars) or price (ticks)")

    if v.dtype.kind in "iu":
        v = v.astype("int64")
    else:
        v = v.astype("float64")
    out = pd.DataFrame({"ts": ts, "open": o, "high": h, "low": lo, "close": c, "volume": v})
    if kind == "bars":
        n = freq_minutes(src_freq)
        if n is None:
            raise ValueError("src_freq must be intraday")
        if (ts.asi8 % (n * _NS_PER_MIN) != 0).any():
            raise ValueError(f"source bar timestamps must be aligned to {src_freq} boundaries")
    return out, kind


def _invalid_mask(df: pd.DataFrame) -> np.ndarray:
    o, h, lo, c, v = (df[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
    with np.errstate(invalid="ignore"):
        bad = ~(np.isfinite(o) & np.isfinite(h) & np.isfinite(lo) & np.isfinite(c))
        bad |= ~((o > 0) & (h > 0) & (lo > 0) & (c > 0))
        bad |= lo > np.minimum(o, c)
        bad |= h < np.maximum(o, c)
        vf = v.astype("float64")
        bad |= ~np.isfinite(vf) | (vf < 0)
    return bad


def bucket_table(sessions: list[Session], freq: str, *, extended: bool = False,
                 phase: str = "all") -> pd.DataFrame:
    """All buckets of the given sessions, sorted by ``(start, phase)``.

    Columns: ``start``/``end`` (int64 ns UTC, end exclusive), ``trade_date``,
    ``session_phase``, ``partial``, ``seg`` (index into :func:`segment_table` of the same
    arguments; for ``1d`` a bucket spans several segments and ``seg`` is its first).
    ``extended`` adds SPX ``pre_open``/``post_close`` buckets; ``phase`` filters
    (``all`` = every phase present). Must agree with
    :func:`src.etl.sessions.bucket_layout` (tested)."""
    return _layout(sessions, freq, extended, phase)[1]


def segment_table(sessions: list[Session], *, extended: bool = False) -> pd.DataFrame:
    """Non-overlapping phase segments ``start, end, session_phase, trade_date`` (sorted)."""
    rows = [(a.value, b.value, ph, s.trade_date)
            for s in sessions for a, b, ph in s.phase_segments(extended)]
    rows.sort()
    return pd.DataFrame({
        "start": np.array([r[0] for r in rows], dtype="int64"),
        "end": np.array([r[1] for r in rows], dtype="int64"),
        "session_phase": pd.Series([r[2] for r in rows], dtype="object"),
        "trade_date": pd.Series([r[3] for r in rows], dtype="object"),
    })


def _layout(sessions: list[Session], freq: str, extended: bool, phase: str = "all"
            ) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """(segment table, bucket table, bucket index of every segment's first bucket / 1d)."""
    n = freq_minutes(freq)
    seg = segment_table(sessions, extended=extended)
    rows: list[tuple[int, int, object, str, bool, int]] = []
    seg_lookup = {(a, ph): i for i, (a, ph) in
                  enumerate(zip(seg["start"].to_numpy(), seg["session_phase"]))}
    for s in sessions:
        for st, en, ph, part in bucket_layout(s, freq, extended=extended):
            if n is None:
                first = min(a for a, b, p in s.phase_segments(extended) if p == ph)
                si = seg_lookup[(first.value, ph)]
            else:
                si = -1
            rows.append((st.value, en.value, s.trade_date, ph, part, si))
    rows.sort(key=lambda r: (r[0], _PHASE_RANK[r[3]]))
    bt = pd.DataFrame({
        "start": np.array([r[0] for r in rows], dtype="int64"),
        "end": np.array([r[1] for r in rows], dtype="int64"),
        "trade_date": pd.Series([r[2] for r in rows], dtype="object"),
        "session_phase": pd.Series([r[3] for r in rows], dtype="object"),
        "partial": np.array([r[4] for r in rows], dtype=bool),
        "seg": np.array([r[5] for r in rows], dtype="int64"),
    })
    # map every segment to a bucket: intraday -> the bucket containing the segment start
    seg_first = np.full(len(seg), -1, dtype="int64")
    if len(bt):
        if n is None:
            # every segment of a (trade_date, phase) maps to that phase's day bucket
            key = {(td, ph): bi for bi, (td, ph) in
                   enumerate(zip(bt["trade_date"], bt["session_phase"]))}
            seg_first = np.array([key[(td, ph)] for td, ph in
                                  zip(seg["trade_date"], seg["session_phase"])], dtype="int64")
        else:
            bs = bt["start"].to_numpy()
            seg_first = np.searchsorted(bs, seg["start"].to_numpy(), side="left")
            bt["seg"] = np.searchsorted(seg["start"].to_numpy(), bs, side="right") - 1
    if phase != "all":
        bt = bt[bt["session_phase"] == phase].reset_index(drop=True)
    return seg, bt, seg_first


def build_bars_with_report(
    events: pd.DataFrame,
    freq: str,
    session_rules: SessionRules | str,
    *,
    src_freq: str = "1m",
    on_invalid: Literal["raise", "drop"] = "raise",
) -> tuple[pd.DataFrame, BuildReport]:
    """Same as :func:`build_bars` but also returns the full :class:`BuildReport`."""
    rules = get_session_rules(session_rules) if isinstance(session_rules, str) else session_rules
    tgt = freq_minutes(freq)  # validates freq
    df, kind = _normalize(events, src_freq)
    if kind == "bars" and tgt is not None:
        src = freq_minutes(src_freq) or 1
        if tgt < src or tgt % src:
            raise ValueError(f"cannot build {freq} bars from {src_freq} bars")
    rep = BuildReport(rules.instrument, freq, kind, n_input=len(df))

    bad = _invalid_mask(df)
    if bad.any():
        if on_invalid == "raise":
            first = df.loc[bad].iloc[0]
            raise ValueError(f"{int(bad.sum())} invalid input rows (OHLC/price/volume); first: "
                             f"{first.to_dict()}")
        rep.n_rejected = int(bad.sum())
        df = df.loc[~bad]

    # Deterministic order: stable sort on ts (input order breaks ties).
    df = df.sort_values("ts", kind="mergesort").reset_index(drop=True)
    if kind == "bars" and df["ts"].duplicated().any():
        dups = df.loc[df["ts"].duplicated(), "ts"].iloc[:5].tolist()
        raise ValueError(f"duplicate source bar timestamps (ambiguous), e.g. {dups}")

    empty = _empty_frame(kind)
    if df.empty:
        return empty, rep

    sessions = rules.sessions_covering(df["ts"].iloc[0], df["ts"].iloc[-1])
    rep.sessions = [s.trade_date for s in sessions]
    if not sessions:
        rep.n_outside_session = len(df)
        return empty, rep

    # Segment membership (tradable phases + SPX pre_open/post_close windows).
    seg, bt, seg_first = _layout(sessions, freq, extended=True)
    seg_s, seg_e = seg["start"].to_numpy(), seg["end"].to_numpy()
    t = pd.DatetimeIndex(df["ts"]).asi8
    src_ns = (freq_minutes(src_freq) or 1) * _NS_PER_MIN if kind == "bars" else 1
    si = np.searchsorted(seg_s, t, side="right") - 1
    sic = np.clip(si, 0, None)
    inside = (si >= 0) & (t + src_ns <= seg_e[sic])
    # (for ticks src_ns=1 so the condition is t < seg_end)

    bstart, bend = bt["start"].to_numpy(), bt["end"].to_numpy()
    if tgt is None:
        bi = seg_first[sic]
    else:
        bi = np.searchsorted(bstart, t, side="right") - 1
        bi = np.clip(bi, 0, None)
        inside &= (t >= bstart[bi]) & (t + src_ns <= bend[bi])
    rep.n_outside_session = int((~inside).sum())

    df = df.loc[inside].reset_index(drop=True)
    bi = bi[inside]
    t = t[inside]

    tradable = np.isin(seg["session_phase"].to_numpy(), TRADABLE_PHASES)
    # Missing source minutes (bar input only): expected grid of tradable segments minus present.
    if kind == "bars":
        src_n = freq_minutes(src_freq) or 1
        grid = np.concatenate([
            np.arange(a, b, src_n * _NS_PER_MIN, dtype="int64")
            for a, b in zip(seg_s[tradable], seg_e[tradable])
        ]) if tradable.any() else np.array([], dtype="int64")
        missing = np.setdiff1d(grid, t, assume_unique=False)
        rep.missing_src_minutes = pd.DatetimeIndex(missing.astype("datetime64[ns]"), tz="UTC") \
            if len(missing) else pd.DatetimeIndex([], tz="UTC")

    bt_tradable = np.isin(bt["session_phase"].to_numpy(), TRADABLE_PHASES)
    if df.empty:
        rep.empty_buckets = pd.DatetimeIndex(
            bstart[bt_tradable].astype("datetime64[ns]"), tz="UTC")
        return empty, rep

    # Aggregate: order rows by (bucket, ts); lexsort is stable so input order breaks ties.
    order = np.lexsort((t, bi))
    df = df.iloc[order].reset_index(drop=True)
    bi = bi[order]
    t = t[order]
    cut = np.flatnonzero(np.diff(bi)) + 1
    starts = np.concatenate([[0], cut])
    ends = np.concatenate([cut, [len(bi)]])
    o = df["open"].to_numpy()[starts]
    c = df["close"].to_numpy()[ends - 1]
    h = np.maximum.reduceat(df["high"].to_numpy(), starts)
    lo = np.minimum.reduceat(df["low"].to_numpy(), starts)
    vol = np.add.reduceat(df["volume"].to_numpy(), starts)
    n_ev = (ends - starts).astype("int64")
    ub = bi[starts]
    phase = bt["session_phase"].to_numpy()[ub]

    out = pd.DataFrame({
        "ts": pd.DatetimeIndex(bstart[ub].astype("datetime64[ns]"), tz="UTC"),
        "trade_date": pd.Series(bt["trade_date"].to_numpy()[ub], dtype="object"),
        "session_phase": pd.Series(phase, dtype="object"),
        "open": o, "high": h, "low": lo, "close": c,
        "volume": vol,
        "n_events": n_ev,
    })
    if kind == "bars":
        src_step = (freq_minutes(src_freq) or 1) * _NS_PER_MIN
        if tgt is None:
            # 1d: expected source bars = minutes of the phase's segments in that session
            seg_min = (seg_e - seg_s) // src_step
            per_bucket = np.zeros(len(bt), dtype="int64")
            np.add.at(per_bucket, seg_first, seg_min)
            width = per_bucket[ub]
        else:
            width = (bend[ub] - bstart[ub]) // src_step
        nm = pd.array(width - n_ev, dtype="Int64")
    else:
        nm = pd.array([pd.NA] * len(out), dtype="Int64")
    nm[~np.isin(phase, TRADABLE_PHASES)] = pd.NA     # nothing is expected outside tradable phases
    out["n_missing_src"] = nm
    out["partial"] = bt["partial"].to_numpy()[ub]
    out = out[OUTPUT_COLUMNS]

    used = np.zeros(len(bt), dtype=bool)
    used[ub] = True
    rep.empty_buckets = pd.DatetimeIndex(
        bstart[~used & bt_tradable].astype("datetime64[ns]"), tz="UTC")
    rep.n_bars = len(out)
    rep.n_partial_bars = int(out["partial"].sum())
    rep.n_bars_by_phase = {str(k): int(v) for k, v in
                           pd.Series(phase).value_counts().sort_index().items()}
    return out, rep


def build_bars(
    events: pd.DataFrame,
    freq: str,
    session_rules: SessionRules | str,
    *,
    src_freq: str = "1m",
    on_invalid: Literal["raise", "drop"] = "raise",
) -> pd.DataFrame:
    """Aggregate ticks or finer bars into session-bounded ``freq`` bars (see module doc).

    ``session_rules`` is a :class:`~src.etl.sessions.SessionRules` (or an instrument name:
    ``"SPX"``, ``"ES"``, ``"ES_c0"``, ``"VX"``, ``"VX_c0"``). ``bars.attrs["build_report"]``
    holds a summary; use :func:`build_bars_with_report` for the list of missing minutes.
    """
    bars, rep = build_bars_with_report(events, freq, session_rules,
                                       src_freq=src_freq, on_invalid=on_invalid)
    bars.attrs["build_report"] = rep.summary()
    return bars


def _empty_frame(kind: str) -> pd.DataFrame:
    return pd.DataFrame({
        "ts": pd.DatetimeIndex([], tz="UTC", dtype="datetime64[ns, UTC]"),
        "trade_date": pd.Series([], dtype="object"),
        "session_phase": pd.Series([], dtype="object"),
        "open": pd.Series([], dtype="float64"), "high": pd.Series([], dtype="float64"),
        "low": pd.Series([], dtype="float64"), "close": pd.Series([], dtype="float64"),
        "volume": pd.Series([], dtype="int64"), "n_events": pd.Series([], dtype="int64"),
        "n_missing_src": pd.array([], dtype="Int64"), "partial": pd.Series([], dtype=bool),
    })[OUTPUT_COLUMNS]
