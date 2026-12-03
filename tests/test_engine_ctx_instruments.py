"""INFRA-B-000014: ``ctx.instruments(table, prefix)`` — a point-in-time instrument listing on the engine Context.

The listing at ``ctx.now`` is exactly the set of ids of ``table`` (with ``prefix``) that have at least one row visible
at ``now`` (``available_ts <= now``, the Store's own visibility rule), i.e. the ids for which ``ctx.as_of`` could return a
row now. No dates, rows or fields are returned; an id whose rows are all available after ``now`` is absent.
"""
from __future__ import annotations

import json
import os
import pickle
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from src.backtest.event_driven import Checkpoint, run
from src.backtest.strategy_api import Context
from src.data.store import Store
from tests.engine_util import BASE, bars, cfg, make_store
from tests.fixtures import options_scenarios as osc

DAY = pd.Timedelta(days=1)
D1, D3, D4, D5 = BASE, BASE + 2 * DAY, BASE + 3 * DAY, BASE + 4 * DAY  # Mon 2024-03-04 .. Fri 2024-03-08, 15:00 UTC
OPENS3, CLOSES3 = [100.0, 101.0, 102.0], [100.5, 101.5, 102.5]
X_B_FIRST_AVAILABLE = D5 + pd.Timedelta(minutes=1, seconds=30) + pd.Timedelta(seconds=61)  # 15:02:31 UTC on day 5
X_E_FIRST_AVAILABLE = D4 + pd.Timedelta(minutes=1, seconds=30) + pd.Timedelta(seconds=61)  # 15:02:31 UTC on day 4
AFTER_END = pd.Timestamp("2024-03-20T15:00:00Z")


def _frames() -> list[pd.DataFrame]:
    """ES.c.0 (streamed) and X.A / Y.C with three bars on each of five days; X.B first row on day 5 (15:01:30 UTC);
    X.D rows only after the run end."""
    out: list[pd.DataFrame] = []
    seq = 0
    for d in range(5):
        start = BASE + d * DAY
        for inst in ("ES.c.0", "X.A", "Y.C"):
            out.append(bars(OPENS3, CLOSES3, start=start, instrument=inst, seq0=seq))
            seq += 3
    out.append(bars(OPENS3[:1], CLOSES3[:1], start=D5 + pd.Timedelta(minutes=1, seconds=30), instrument="X.B", seq0=seq))
    seq += 1
    out.append(bars(OPENS3, CLOSES3, start=AFTER_END, instrument="X.D", seq0=seq))
    return out


def _cfg(**over: Any) -> dict[str, Any]:
    return cfg(start="2024-03-04", end="2024-03-08", **over)


class Lister:
    """Records (now, listing with prefix 'X', listing with no prefix) at every event; caches nothing."""

    def __init__(self, table: str = "bars_1m", prefix: str = "X") -> None:
        self.table, self.prefix = table, prefix

    def on_bar(self, ctx: Context) -> None:
        RECORD.append((ctx.now, ctx.instruments(self.table, self.prefix), ctx.instruments(self.table)))


RECORD: list[tuple[pd.Timestamp, list[str], list[str]]] = []


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return make_store(tmp_path, _frames())


def _run(store: Store, strategy: Any = None, **over: Any) -> list[tuple[pd.Timestamp, list[str], list[str]]]:
    RECORD.clear()
    run(strategy or Lister(), "x", _cfg(**over), 1, store=store)
    return list(RECORD)


# ----------------------------------------------------------------------------- (a) the listing moves with the clock
def test_listing_is_point_in_time(store: Store) -> None:
    rec = _run(store)
    assert len(rec) == 15
    day3 = [r for r in rec if r[0].normalize() == D3.normalize()]
    assert len(day3) == 3 and all(r[1] == ["X.A"] for r in day3)
    day5 = [r for r in rec if r[0].normalize() == D5.normalize()]
    assert [r[1] for r in day5] == [["X.A"], ["X.A"], ["X.A", "X.B"]]
    assert all(r[0] < X_B_FIRST_AVAILABLE for r in day5[:2]) and day5[2][0] >= X_B_FIRST_AVAILABLE
    for now, with_prefix, every in rec:
        assert "Y.C" not in with_prefix and "X.D" not in every and "X.D" not in with_prefix
        assert every == sorted(every) and with_prefix == sorted(with_prefix)
        assert set(every) == {"ES.c.0", "X.A", "Y.C"} | ({"X.B"} if now >= X_B_FIRST_AVAILABLE else set())
    assert all(isinstance(i, str) for r in rec for i in r[1] + r[2])


def test_prefix_is_a_string_prefix_and_empty_prefix_lists_everything(store: Store) -> None:
    class P:
        def on_bar(self, ctx: Context) -> None:
            RECORD.append((ctx.now, ctx.instruments("bars_1m", "X."), ctx.instruments("bars_1m", "")))
            assert ctx.instruments("bars_1m", "X.A") == ["X.A"]
            assert ctx.instruments("bars_1m", "Z") == []
            assert ctx.instruments("bars_1m", "x") == []  # case-sensitive, like the ids

    rec = _run(store, P())
    assert rec[0][1] == ["X.A"] and rec[0][2] == ["ES.c.0", "X.A", "Y.C"]


def test_unknown_or_absent_table_is_a_value_error(store: Store) -> None:
    seen: list[str] = []

    class Bad:
        def on_bar(self, ctx: Context) -> None:
            for t in ("options_eod", "nope", ""):
                with pytest.raises(ValueError):
                    ctx.instruments(t, "X")
            seen.append("ok")

    _run(store, Bad())
    assert seen


# ----------------------------------------------------------------------------- (b) future rows (the F2-000012 pattern)
def test_future_rows_change_nothing_before_their_available_ts(store: Store) -> None:
    before = _run(store)
    assert all("X.D" not in r[2] for r in before)
    # append a new id with rows from day 4 (15:01:30 UTC): identical listings before its available_ts, listed after
    store.append(bars(OPENS3[:1], CLOSES3[:1], start=D4 + pd.Timedelta(minutes=1, seconds=30), instrument="X.E", seq0=900),
                 table="bars_1m")
    after = _run(store)
    assert [r[0] for r in before] == [r[0] for r in after]
    for (now, p0, a0), (_, p1, a1) in zip(before, after):
        if now < X_E_FIRST_AVAILABLE:
            assert (p0, a0) == (p1, a1)
        else:
            assert p1 == sorted({*p0, "X.E"}) and a1 == sorted({*a0, "X.E"})
    assert any(r[0] >= X_E_FIRST_AVAILABLE for r in after)
    # rows after the run end never appear, before or after the append
    assert all("X.D" not in r[2] for r in after)


# ----------------------------------------------------------------------------- (c) equality with the Store
def _store_listing(store: Store, now: pd.Timestamp, table: str, prefix: str | None) -> set[str]:
    ids = [i for i in store.instruments(table) if prefix is None or i.startswith(prefix)]
    return set(store.as_of(now, ids, [], table=table)["instrument_id"].unique().tolist())


def test_equals_the_ids_the_store_returns_a_row_for(store: Store) -> None:
    rec = _run(store)
    assert rec
    for now, with_prefix, every in rec:
        assert set(with_prefix) == _store_listing(store, now, "bars_1m", "X")
        assert set(every) == _store_listing(store, now, "bars_1m", None)
        # literally the rule: the ids ctx.as_of could return a row for now
        assert set(with_prefix) == _store_listing(store, now - pd.Timedelta(microseconds=0), "bars_1m", "X")


def test_series_partitioned_table_equals_the_store(tmp_path: Path) -> None:
    """options_daily (several ids per parquet file): SPXW ids appear at their first row's available_ts."""
    st = osc.make_store(tmp_path, "s", [osc.option_rows(osc.SPX_C, osc.SPX_C_ROWS), osc.option_rows(osc.SPXW_P, osc.SPXW_P_ROWS),
                                        osc.option_rows(osc.SPXW_C, osc.SPXW_C_ROWS)], osc._index_fixture())
    RECORD.clear()

    class L:
        def on_bar(self, ctx: Context) -> None:
            RECORD.append((ctx.now, ctx.instruments("options_daily", "SPXO.SPXW"), ctx.instruments("options_daily")))
            with pytest.raises(ValueError):
                ctx.instruments("bars_1m")  # this store has no bars_1m

    run(L(), "x", osc.opt_cfg([osc.spec(osc.SPX_C)], "2025-06-12", "2025-06-18"), 1, store=st)
    assert len(RECORD) >= 2
    assert RECORD[0][1] == [] and RECORD[1][1] == sorted([osc.SPXW_C, osc.SPXW_P])
    for now, spxw, every in RECORD:
        assert set(spxw) == _store_listing(st, now, "options_daily", "SPXO.SPXW")
        assert set(every) == _store_listing(st, now, "options_daily", None)
        assert set(every) == _store_listing(st, now, "options_daily", "SPXO.")


# ----------------------------------------------------------------------------- (d) Context shape, pickling, resume
def test_context_stays_read_only_slots_and_adds_only_instruments(store: Store) -> None:
    seen: list[Context] = []

    class Spy:
        def on_bar(self, ctx: Context) -> None:
            seen.append(ctx)

    run(Spy(), "x", _cfg(), 1, store=store)
    ctx = seen[0]
    assert {n for n in dir(ctx) if not n.startswith("_")} == {"now", "as_of", "position", "submit", "cancel", "instruments"}
    assert not hasattr(ctx, "__dict__")
    with pytest.raises(AttributeError):
        ctx.instruments = None  # type: ignore[misc]
    for n in ("store", "_store", "_index", "_first_visible", "frame", "data"):
        assert not hasattr(ctx, n)


class Keeper:
    """Keeps the returned lists (plain str lists) on the strategy: it must stay picklable through a checkpoint."""

    def __init__(self) -> None:
        self.kept: list[list[str]] = []

    def on_bar(self, ctx: Context) -> None:
        self.kept.append(ctx.instruments("bars_1m", "X"))


@pytest.mark.parametrize("k", [1, 7, 13])
def test_checkpoint_resume_rebuilds_the_index(store: Store, k: int, tmp_path: Path) -> None:
    straight = run(Keeper(), "x", _cfg(), 1, store=store)
    ck = run(Keeper(), "x", _cfg(), 1, store=store, stop_after=k)
    assert isinstance(ck, Checkpoint) and ck.step == k
    p = tmp_path / "ck.pkl"
    ck.save(p)
    resumed = run(Keeper(), "x", _cfg(), 1, store=store, resume=Checkpoint.load(p))
    assert resumed.digest() == straight.digest()
    assert pickle.loads(ck.state).strategy.kept == [["X.A"]] * k
    rec = _run(store)
    assert [r[1] for r in rec] == [["X.A"]] * 14 + [["X.A", "X.B"]]


def test_strategy_that_cached_nothing_pickles(store: Store) -> None:
    s = Lister()
    _run(store, s)
    assert pickle.loads(pickle.dumps(s)).table == "bars_1m"


# ----------------------------------------------------------------------------- the per-snapshot index cache
def _register(root: Path, sid: str) -> None:
    (root / "snapshots").mkdir(exist_ok=True)
    (root / "snapshots" / f"{sid}.json").write_text(json.dumps({"snapshot_id": sid, "created_at": "2024-03-01T00:00:00+00:00"}))


def test_index_is_cached_per_registered_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = tmp_path / "scratch"
    monkeypatch.setenv("HARNESS_CTX_INDEX_DIR", str(cache))
    st = make_store(tmp_path, _frames())
    _register(tmp_path, "snap1")
    assert st.snapshots() == ["snap1"]
    RECORD.clear()
    run(Lister(), "snap1", _cfg(allow_unregistered_snapshot=False), 1, store=Store(tmp_path / "canonical"))
    first = list(RECORD)
    files = sorted(cache.rglob("*"))
    assert [f for f in files if f.is_file()], files
    assert any("snap1" in str(f) and "bars_1m" in f.name for f in files)
    # a second run answers from the cache with the same listings
    RECORD.clear()
    run(Lister(), "snap1", _cfg(allow_unregistered_snapshot=False), 1, store=Store(tmp_path / "canonical"))
    assert list(RECORD) == first
    # the cache is keyed by the table's id count: a store that gained an id is re-indexed, not served stale
    st2 = Store(tmp_path / "canonical")
    st2.append(bars(OPENS3[:1], CLOSES3[:1], start=D4 + pd.Timedelta(minutes=1, seconds=30), instrument="X.E", seq0=900), table="bars_1m")
    RECORD.clear()
    run(Lister(), "snap1", _cfg(allow_unregistered_snapshot=False), 1, store=Store(tmp_path / "canonical"))
    assert any("X.E" in r[1] for r in RECORD)
    # an unregistered snapshot id writes nothing
    before = {f for f in cache.rglob("*") if f.is_file()}
    run(Lister(), "x", _cfg(), 1, store=Store(tmp_path / "canonical"))
    assert {f for f in cache.rglob("*") if f.is_file()} == before


def test_unwritable_cache_dir_is_not_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory")
    monkeypatch.setenv("HARNESS_CTX_INDEX_DIR", str(blocked))
    make_store(tmp_path, _frames())
    _register(tmp_path, "snap2")
    RECORD.clear()
    run(Lister(), "snap2", _cfg(allow_unregistered_snapshot=False), 1, store=Store(tmp_path / "canonical"))
    assert [r[1] for r in RECORD] == [["X.A"]] * 14 + [["X.A", "X.B"]]
    assert os.path.isfile(blocked)
