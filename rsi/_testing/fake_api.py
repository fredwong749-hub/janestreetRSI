"""Local test double of the judge's ``harness.api`` (eval/rsi/api.py, JUDGE-RSI-002) built on ``Store.as_of``.

It exists so that the versions under ``rsi/versions/`` run in this repo's tests before the judge harness lands. It is
NOT the harness: no lint, no stage cache, no zones, no labels, no scoring. It mirrors the contract the coordinator
gave PLAYER-RSI-001 (docs/architecture/11 section 7):

* ``ctx.sample``: ``date`` (NY trading date D), ``cutoff_ts`` (D 20:00:01 America/New_York as a UTC timestamp:
  ``eval/rsi/problem.cutoff_ts``, 20:00 + ``CUTOFF_SKEW`` 1 s, ruling R1), ``stratum``.
* ``ctx.data.table(name, instrument=None, start=None)``: ``Store.as_of(cutoff_ts, instrument, None, table=name)``,
  optionally keeping rows with ``event_time >= start``. There is no date argument that moves the cutoff.
  As in ``eval/rsi/api.py``, ``instrument`` may be a list of ids (anything else but ``None`` / ``str`` raises
  ``TypeError``). ``ctx.data.instruments(table)`` lists the table's instrument ids **visible at the cutoff** (H1.1
  rule 11, DECISIONS-006 R16): ``Store.instruments(table)`` filtered by a first-visible instant per id, built like
  the judge's ``harness.api.PitIndex`` (see ``PitIndex`` below); an unknown table gives ``[]``.
  ``ctx.data.cutoff_ts`` and ``ctx.data.features(ids)`` exist as in the judge's ``Data``.
* ``ctx.features(ids)``: registered features (``features/registry.yaml``) evaluated at the cutoff through
  ``src.features.runtime.offline`` (which reads only ``Store.as_of``); an id is ``name`` (the feature's first
  registered instrument) or ``name@INSTRUMENT`` (API.md).
* ``ctx.cache``: a per-sample dict (scratch). ``ctx.fit_cache(key, fn, refit="D")``: as ``eval/rsi/api.Ctx``:
  ``fn(data)`` with ``data`` a view bound to the cutoff of the refit anchor (the sample date for ``"D"``, the Monday
  of its ISO week for ``"W"``, the 1st of its month for ``"M"``), memoised per (version, key, refit, anchor) for the
  lifetime of one ``FakeHarness``.
* ``ctx.params``: the version's ``params.json`` (keys starting with ``_`` dropped), ``{}`` if absent (JUDGE-RSI-003):
  versions may not open files, so the runner hands the harness-fitted constants in.
* ``ctx.sessions(start=None)`` / ``ctx.next_session()``: the NYSE calendar as known at the cutoff (JUDGE-RSI-003
  R14/R15): realised XNYS sessions plus every unscheduled closure announced after D. Same rule as the judge's
  ``eval/rsi/problem.sessions_known_at`` / ``eval/rsi/api.Calendar`` (harness-eval-dev 513dd27, branch
  judge-d-agent/judge-rsi-003); see ``Calendar`` below.
* no ``ctx.llm`` (H1, H1.1).

PLAYER-RSI-004 aligned this double with the H1.1 ctx surface (harness-eval-dev 79d03de, docs/rsi/API.md):
point-in-time ``instruments``, ``Data.cutoff_ts`` / ``Data.features``, ``name@INSTRUMENT`` feature ids, the
instrument type check, and a read-only ``ctx.params`` (``MappingProxyType``, nested mappings read-only, lists as
tuples).

``FakeHarness.run(version, dates)`` executes ``STAGES`` in order with ``upstream = {stage name: output}`` and returns
the last stage's dict per date.
"""

from __future__ import annotations

import datetime as dt
import functools
import importlib.util
import glob
import json
import os
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any

import pandas as pd

from src.data.store import Store

NY = "America/New_York"
CUTOFF_LOCAL = dt.time(20, 0)
CUTOFF_SKEW = pd.Timedelta(seconds=1)          # eval/rsi/problem.py CUTOFF_SKEW (ruling R1)
REFITS = ("D", "W", "M")
VERSIONS_DIR = Path(__file__).resolve().parents[1] / "versions"

# ----------------------------------------------------------------------------------------------------- calendar
# Copied from the judge (harness-eval-dev commit 513dd27 "R15 -- ctx.sessions(start) / ctx.next_session()",
# eval/rsi/problem.py HISTORY_START / TEST_END / CALENDAR_HORIZON / UNSCHEDULED_CLOSURES / calendar_payload and
# eval/rsi/api.py Calendar). A change there is a harness revision; tests/test_rsi_versions.py checks this copy against
# the judge's ``problem.sessions_known_at`` around every closure.
HISTORY_START = pd.Timestamp("2008-01-02")   # source: eval/rsi/problem.py HISTORY_START
TEST_END = pd.Timestamp("2025-06-30")        # source: eval/rsi/problem.py TEST_END
CALENDAR_HORIZON = pd.Timedelta(days=60)     # source: eval/rsi/problem.py CALENDAR_HORIZON
UNSCHEDULED_CLOSURES = {
    "2012-10-29": "2012-10-28",  # source: NYSE Euronext announcement Sun 2012-10-28 (Hurricane Sandy, equities closed Mon)
    "2012-10-30": "2012-10-29",  # source: NYSE Euronext announcement Mon 2012-10-29 (Sandy closure extended to Tue)
    "2018-12-05": "2018-12-01",  # source: NYSE announcement Sat 2018-12-01 (national day of mourning, G. H. W. Bush)
    "2025-01-09": "2024-12-30",  # source: NYSE announcement 2024-12-30 (national day of mourning, J. Carter; judge: date from memory, not re-verified offline)
}
"""eval/rsi/problem.py UNSCHEDULED_CLOSURES: closure -> New York date it became public (known from that day's cutoff)."""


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


def cutoff_ts(day: dt.date | str) -> pd.Timestamp:
    """D 20:00 America/New_York + 1 s, in UTC (``eval/rsi/problem.cutoff_ts``)."""
    d = pd.Timestamp(str(day)).date()
    return pd.Timestamp(dt.datetime.combine(d, CUTOFF_LOCAL)).tz_localize(NY).tz_convert("UTC") + CUTOFF_SKEW


def anchor_date(d: dt.date, refit: str) -> dt.date:
    """``eval/rsi/api.anchor_date``: the sample date (D), its ISO week's Monday (W), the 1st of its month (M)."""
    if refit == "D":
        return d
    if refit == "W":
        return d - dt.timedelta(days=d.weekday())
    if refit == "M":
        return d.replace(day=1)
    raise ValueError(f"refit must be one of {REFITS}")


@dataclass(frozen=True)
class Sample:
    date: dt.date
    cutoff_ts: pd.Timestamp
    stratum: str = "unknown"


class PitIndex:
    """eval/rsi/api.PitIndex (H1.1 rule 11, DECISIONS-006 R16), same rule, no disk cache: the first instant at which
    any row of an id was visible = min over its rows of max(event_time, available_ts, valid_from, knowledge_from)
    among rows whose visibility interval is not empty (that max < min(valid_to, knowledge_to)); supersession ignored.
    Built lazily per table from the store's parquet contract columns (as the judge does: this is the harness's
    metadata index, not a fact read; versions never see it), memoised per (root, table)."""

    COLS = ("instrument_id", "event_time", "available_ts", "valid_from", "knowledge_from", "valid_to", "knowledge_to")

    def __init__(self, root: str | os.PathLike) -> None:
        self.root = str(root)
        self._mem: dict[str, dict[str, int]] = {}

    @staticmethod
    def _us(col: pd.Series) -> pd.Series:
        return pd.Series(pd.DatetimeIndex(pd.to_datetime(col, utc=True)).as_unit("us").asi8)

    def first_visible(self, table: str) -> dict[str, int]:
        """``{instrument_id: int64 UTC microseconds}``."""
        got = self._mem.get(table)
        if got is not None:
            return got
        out: dict[str, int] = {}
        for f in sorted(glob.glob(os.path.join(self.root, table, "**", "*.parquet"), recursive=True)):
            df = pd.read_parquet(f, columns=list(self.COLS))
            if df.empty:
                continue
            us = {c: self._us(df[c]) for c in self.COLS[1:]}
            vf = pd.concat([us[c] for c in ("event_time", "available_ts", "valid_from", "knowledge_from")],
                           axis=1).max(axis=1)
            vt = pd.concat([us["valid_to"], us["knowledge_to"]], axis=1).min(axis=1)
            ok = (vf < vt).to_numpy()
            if not ok.any():
                continue
            for k, v in vf[ok].groupby(df["instrument_id"].astype(str).to_numpy()[ok]).min().items():
                if k not in out or int(v) < out[k]:
                    out[k] = int(v)
        self._mem[table] = out
        return out


_PIT: dict[str, PitIndex] = {}
NEVER = 2 ** 63 - 1


def pit_index(store: Store) -> PitIndex:
    """One PitIndex per store root for the process (eval/rsi/api._default_pit)."""
    key = str(store.root)
    if key not in _PIT:
        _PIT[key] = PitIndex(key)
    return _PIT[key]


class DataView:
    """Read-only view of a Store bound to one cutoff. The cutoff is fixed at construction."""

    __slots__ = ("_store", "_T")

    def __init__(self, store: Store, cutoff: pd.Timestamp) -> None:
        object.__setattr__(self, "_store", store)
        object.__setattr__(self, "_T", cutoff)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("DataView is read-only")

    @property
    def cutoff_ts(self) -> pd.Timestamp:
        return self._T

    def table(self, name: str, instrument: str | Sequence[str] | None = None, start: object | None = None) -> pd.DataFrame:
        if instrument is None or isinstance(instrument, str):
            inst: str | list[str] | None = instrument
        elif isinstance(instrument, (list, tuple)) and all(isinstance(i, str) for i in instrument):
            inst = list(instrument)
        else:
            raise TypeError("instrument must be None, a str, or a list of str")
        df = self._store.as_of(self._T, inst, None, table=name)
        if start is not None:
            s = pd.Timestamp(start)  # type: ignore[arg-type]
            s = s.tz_localize("UTC") if s.tzinfo is None else s.tz_convert("UTC")
            df = df[pd.to_datetime(df["event_time"], utc=True) >= s].reset_index(drop=True)
        return df

    def instruments(self, table: str) -> list[str]:
        """Sorted ids of ``table`` visible at the cutoff (eval/rsi/api.make_data ``ins``, H1.1 rule 11)."""
        if not isinstance(table, str) or not table:
            raise TypeError("table name must be a non-empty str")
        t_us = int(pd.Timestamp(self._T).value // 1000)
        fv = pit_index(self._store).first_visible(table)
        return sorted(str(i) for i in self._store.instruments(table) if fv.get(str(i), NEVER) <= t_us)

    def features(self, ids: Iterable[str]) -> dict[str, float]:
        """eval/rsi/api.Data.features: ``name`` or ``name@INSTRUMENT`` -> value at the cutoff."""
        from src.features import runtime

        runtime.configure(self._store)
        out = {}
        for fid in ids:
            name, _, inst = fid.partition("@")
            out[fid] = float(runtime.offline(name, self._T, inst or runtime.registry()[name]["instruments"][0]))
        return out


@dataclass
class Ctx:
    sample: Sample
    data: DataView
    params: MappingProxyType
    _fit: dict[tuple[str, str, str, dt.date], Any]
    _version: str
    _cal: Calendar | None = None
    cache: dict[str, Any] = field(default_factory=dict)

    def sessions(self, start: object = None) -> list[dt.date]:
        """eval/rsi/api.Ctx.sessions: NYSE sessions known at the cutoff, ascending, from ``start`` on."""
        if self._cal is None:
            raise RuntimeError("no session calendar configured for this run")
        known = self._cal.known_at(self.sample.date)
        if start is None:
            return list(known)
        s = pd.Timestamp(start).date()  # type: ignore[arg-type]
        return [d for d in known if d >= s]

    def next_session(self) -> dt.date:
        """eval/rsi/api.Ctx.next_session: the first session after D known at the cutoff (R15)."""
        nxt = self.sessions(self.sample.date + dt.timedelta(days=1))
        if not nxt:
            raise RuntimeError("the session calendar ends before the next session")
        return nxt[0]

    def features(self, ids: Iterable[str]) -> dict[str, float]:
        return self.data.features(ids)

    def fit_cache(self, key: str | int | tuple, fn: Callable[[DataView], Any], refit: str = "D") -> Any:
        if not isinstance(key, (str, int, tuple)):
            raise TypeError("fit_cache key must be str, int or tuple")
        a = anchor_date(self.sample.date, refit)
        k = (self._version, repr(key), refit, a)
        if k not in self._fit:
            T = cutoff_ts(a)
            if T > self.sample.cutoff_ts:
                raise RuntimeError("anchor cutoff after the sample cutoff")
            self._fit[k] = fn(DataView(self.data._store, T))
        return self._fit[k]


def load_version(version: str | Path) -> ModuleType:
    """Import ``rsi/versions/<id>/pipeline.py`` (directory names like ``r-level`` are not package names)."""
    vdir = Path(version) if Path(str(version)).is_dir() else VERSIONS_DIR / str(version)
    spec = importlib.util.spec_from_file_location(f"rsi_version_{vdir.name.replace('-', '_')}", vdir / "pipeline.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.__dict__["VERSION_DIR"] = vdir
    return mod


def _frozen(v: Any) -> Any:
    """eval/rsi/api.read_params: nested objects read-only mappings, arrays tuples."""
    if isinstance(v, dict):
        return MappingProxyType({k: _frozen(x) for k, x in v.items()})
    if isinstance(v, list):
        return tuple(_frozen(x) for x in v)
    return v


def load_params(vdir: Path) -> dict[str, Any]:
    p = vdir / "params.json"
    if not p.exists():
        return {}
    return {k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if not k.startswith("_")}


class FakeHarness:
    def __init__(self, store: Store, params: dict[str, dict[str, Any]] | None = None,
                 calendar: Calendar | None = None) -> None:
        self.store = store
        self.calendar = calendar if calendar is not None else Calendar.from_payload(calendar_payload())
        self._fit: dict[tuple[str, str, str, dt.date], Any] = {}
        self._params = params or {}
        self._mods: dict[str, ModuleType] = {}

    def ctx(self, day: dt.date | str, version: str = "", params: dict[str, Any] | None = None) -> Ctx:
        d = pd.Timestamp(str(day)).date()
        T = cutoff_ts(d)
        return Ctx(Sample(d, T), DataView(self.store, T), _frozen(dict(params or {})), self._fit, version,
                   self.calendar)

    def run_stages(self, version: str | Path, day: dt.date | str) -> dict[str, dict]:
        key = str(version)
        if key not in self._mods:
            self._mods[key] = load_version(version)
        mod = self._mods[key]
        vdir: Path = mod.VERSION_DIR
        params = self._params.get(vdir.name, load_params(vdir))
        ctx = self.ctx(day, vdir.name, params)
        upstream: dict[str, dict] = {}
        for name, fn in mod.STAGES:
            out = fn(ctx, ctx.sample, dict(upstream))
            if not isinstance(out, dict):
                raise TypeError(f"{vdir.name}:{name} returned {type(out).__name__}, not dict")
            upstream[name] = out
        return upstream

    def run(self, version: str | Path, days: Iterable[dt.date | str]) -> list[dict]:
        out = []
        for d in days:
            stages = self.run_stages(version, d)
            out.append(stages[list(stages)[-1]])
        return out
