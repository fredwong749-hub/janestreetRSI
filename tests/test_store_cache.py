"""Store slice cache (INFRA-A-000010): bounded LRU by arrow bytes, eviction invisible to as_of.

The session-scoped Store used to pin the whole canonical layer (~6 GB of pandas frames) for the
life of a test session or any long as_of workload. The cache is now an LRU keyed by
(table, instrument) under a byte budget (``HARNESS_STORE_CACHE_MB``, default 3072); a re-read after
eviction yields the same frame, so results never depend on the budget or on cache history.
"""
from __future__ import annotations

import gc
import weakref
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from src.data import store as store_mod
from src.data.store import CACHE_ENV, DEFAULT_CACHE_MB, Store, _Slice, _SliceCache
from tests.conftest import frame_bytes

MB = 2**20
INSTS = ["VIX", "VX.F.2020-04-15", "VX.c.0", "ES.c.0", "SPX"]
TIMES = ["2020-03-16T14:31:30Z", "2020-04-15T12:00:00Z", "2020-12-31T23:59:59Z"]


def _fake_slice(nbytes: int, rows: int = 4) -> _Slice:
    frame = pd.DataFrame({"instrument_id": pd.array(["X"] * rows, dtype=pd.StringDtype("pyarrow")), "v": np.arange(rows, dtype="float64")})
    ev = np.arange(rows, dtype="int64")
    return _Slice(frame=frame, event_us=ev, visible_from_us=ev, visible_to_us=ev + 1, nbytes=nbytes)


# ----------------------------------------------------------------------------- the LRU itself
def test_lru_bound_under_synthetic_3gb_workload() -> None:
    """48 slices x 64 MB = 3 GB pushed through a 256 MB budget: total never exceeds the budget."""
    budget = 256 * MB
    c = _SliceCache(budget)
    keys = [("bars_1m", f"FAKE{i:03d}") for i in range(48)]
    for k in keys:
        c.put(k, _fake_slice(64 * MB))
        assert c.total_bytes <= budget
        assert len(c) <= 4
    st = c.stats()
    assert st == {"entries": 4, "bytes": 256 * MB, "budget_bytes": budget, "hits": 0, "misses": 0, "evictions": 44}
    # the four most recently inserted survive, in insertion order
    assert [k for k in keys if k in c] == keys[-4:]


def test_lru_recency_and_counters() -> None:
    c = _SliceCache(3 * MB)
    a, b, d = ("t", "a"), ("t", "b"), ("t", "d")
    for k in (a, b, d):
        c.put(k, _fake_slice(MB))
    assert c.get(a) is not None  # a becomes most recent
    c.put(("t", "e"), _fake_slice(MB))  # evicts b (least recent), not a
    assert a in c and d in c and ("t", "e") in c and b not in c
    assert c.get(b) is None
    assert c.stats()["hits"] == 1 and c.stats()["misses"] == 1 and c.stats()["evictions"] == 1
    c.pop(a)
    assert a not in c and c.total_bytes == 2 * MB
    c.clear()
    assert len(c) == 0 and c.total_bytes == 0


def test_oversize_slice_is_kept_alone() -> None:
    """A slice bigger than the whole budget stays cached (alone) so a hot loop does not re-read parquet."""
    c = _SliceCache(MB)
    c.put(("t", "small"), _fake_slice(MB // 2))
    big = _fake_slice(8 * MB)
    c.put(("t", "big"), big)
    assert len(c) == 1 and c.get(("t", "big")) is big
    c.put(("t", "small2"), _fake_slice(MB // 2))  # the oversize one is now the LRU victim
    assert ("t", "big") not in c and len(c) == 1


def test_evicted_slices_are_released(scratch_store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real memory: 50 x 8 MB fake slices through a 32 MB budget; evicted ones are garbage-collected."""
    rows = MB  # 8 MB per int64 column

    def fake_load(self: Store, tb: str, inst: str) -> _Slice:
        ev = np.arange(rows, dtype="int64")
        frame = pd.DataFrame({"instrument_id": pd.array([inst] * 2, dtype=pd.StringDtype("pyarrow"))})
        return _Slice(frame=frame, event_us=ev, visible_from_us=ev, visible_to_us=ev, nbytes=int(ev.nbytes))

    monkeypatch.setattr(Store, "_load_slice", fake_load)
    s = Store(scratch_store.root, cache_mb=32)
    refs = []
    for i in range(50):
        sl = s._slice("bars_1m", f"FAKE{i}")
        refs.append(weakref.ref(sl))
        del sl
        assert s._cache_stats()["bytes"] <= 32 * MB
    gc.collect()
    alive = [i for i, r in enumerate(refs) if r() is not None]
    assert alive == list(range(46, 50)), alive
    assert s._cache_stats()["entries"] == 4 and s._cache_stats()["evictions"] == 46


# ----------------------------------------------------------------------------- budget configuration
def test_budget_from_kwarg_env_and_default(scratch_store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    root = scratch_store.root
    monkeypatch.delenv(CACHE_ENV, raising=False)
    assert Store(root)._cache_stats()["budget_bytes"] == DEFAULT_CACHE_MB * MB
    monkeypatch.setenv(CACHE_ENV, "12")
    assert Store(root)._cache_stats()["budget_bytes"] == 12 * MB
    assert Store(root, cache_mb=3.5)._cache_stats()["budget_bytes"] == int(3.5 * MB)  # kwarg wins over env
    monkeypatch.setenv(CACHE_ENV, "")
    assert Store(root)._cache_stats()["budget_bytes"] == DEFAULT_CACHE_MB * MB


# ----------------------------------------------------------------------------- as_of is budget-independent
def test_eviction_and_reread_give_the_same_slice(scratch_store: Store) -> None:
    tiny = Store(scratch_store.root, cache_mb=1)  # every slice is 'oversize': each load evicts the previous one
    first = tiny._slice("bars_1m", "SPX")
    f_bytes = frame_bytes(first.frame)
    arrays = (first.event_us.copy(), first.visible_from_us.copy(), first.visible_to_us.copy())
    tiny._slice("bars_1m", "ES.c.0")
    assert tiny._cache_stats()["evictions"] >= 1 and ("bars_1m", "SPX") not in tiny._cache
    again = tiny._slice("bars_1m", "SPX")
    assert again is not first
    assert frame_bytes(again.frame) == f_bytes
    for a, b in zip(arrays, (again.event_us, again.visible_from_us, again.visible_to_us)):
        assert np.array_equal(a, b)
    assert again.nbytes == first.nbytes > 0


@pytest.mark.parametrize("T", TIMES)
def test_as_of_equal_with_tiny_budget_before_and_after_eviction(scratch_store: Store, T: str) -> None:
    ref = scratch_store  # default budget: nothing evicted at scratch size
    tiny = Store(scratch_store.root, cache_mb=1)
    expect = {i: frame_bytes(ref.as_of(T, [i])) for i in INSTS}
    expect["__all__"] = frame_bytes(ref.as_of(T, INSTS))
    got_before = {i: frame_bytes(tiny.as_of(T, [i])) for i in INSTS}
    got_before["__all__"] = frame_bytes(tiny.as_of(T, INSTS))
    assert got_before == expect
    assert tiny._cache_stats()["evictions"] > 0
    # churn the cache through every other slice, then ask again
    for tb in tiny.tables():
        for inst in tiny.instruments(tb):
            tiny._slice(tb, inst)
    got_after = {i: frame_bytes(tiny.as_of(T, [i])) for i in INSTS}
    got_after["__all__"] = frame_bytes(tiny.as_of(T, INSTS))
    assert got_after == expect
    assert tiny._cache_stats()["entries"] == 1  # the bound still holds after the churn


def test_as_of_bytes_do_not_depend_on_cache_state(scratch_store: Store) -> None:
    """Warm store (slice already loaded, served from cache) vs fresh store vs tiny-budget store: identical bytes."""
    T = "2020-03-16T14:31:30Z"
    warm = frame_bytes(scratch_store.as_of(T, INSTS))
    warm2 = frame_bytes(scratch_store.as_of(T, INSTS))
    fresh = frame_bytes(Store(scratch_store.root).as_of(T, INSTS))
    tiny = frame_bytes(Store(scratch_store.root, cache_mb=1).as_of(T, INSTS))
    assert warm == warm2 == fresh == tiny


def test_as_of_arrow_columns_are_compact(scratch_store: Store) -> None:
    """Arrow-backed output columns are one freshly allocated chunk (exact buffers, no bitmap without nulls),
    so the bytes of an as_of frame cannot leak the size of the cached slice it was cut from."""
    full = scratch_store.as_of("2020-12-31T23:59:59Z", ["ES.c.0"])  # all rows visible: the mask is all-true
    part = scratch_store.as_of("2020-03-16T14:31:30Z", ["ES.c.0", "VIX"])  # filtered + concatenated
    for df in (full, part):
        assert len(df)
        for c in df.columns:
            ext = df[c].array
            if not isinstance(ext, pd.arrays.ArrowExtensionArray):
                continue
            arr = pa.array(ext)
            chunks = arr.chunks if isinstance(arr, pa.ChunkedArray) else [arr]
            assert len(chunks) == 1, c
            a = chunks[0]
            assert a.offset == 0, c
            if a.null_count == 0:
                assert a.buffers()[0] is None, c
            offsets = a.buffers()[1]
            assert offsets.size == (len(a) + 1) * (8 if pa.types.is_large_string(a.type) else 4), c
    assert full["instrument_id"].dtype == pd.StringDtype("pyarrow")


def test_append_invalidates_only_its_slice(scratch_store: Store) -> None:
    s = scratch_store
    T = "2199-06-01T00:00:00Z"
    before_vix = s.as_of(T, ["VIX"])
    s._slice("bars_1m", "SPX")
    spx = s._cache.get(("bars_1m", "SPX"))
    row = before_vix.tail(1).copy()
    row["source_seq"] = row["source_seq"] + 90_000_000
    row["event_time"] = row["available_ts"] = row["valid_from"] = row["knowledge_from"] = pd.Timestamp("2026-01-02T00:00:00Z")
    s.append(row.dropna(axis=1, how="all"))
    assert ("index_daily", "VIX") not in s._cache
    assert s._cache.get(("bars_1m", "SPX")) is spx  # untouched slices stay resident
    after = s.as_of(T, ["VIX"])
    assert len(after) == len(before_vix) + 1


def test_cache_budget_accounts_arrow_bytes(scratch_store: Store) -> None:
    """nbytes of a real slice = arrow buffers + the three int64 index arrays, and the cache sums them."""
    s = Store(scratch_store.root)
    sl = s._slice("index_daily", "VIX")
    n = len(sl.frame)
    assert sl.nbytes >= 3 * 8 * n and n > 0
    assert s._cache_stats()["bytes"] == sl.nbytes
    s._slice("bars_1m", "SPX")
    assert s._cache_stats()["bytes"] == sl.nbytes + s._cache.get(("bars_1m", "SPX")).nbytes
    assert s._cache_stats()["entries"] == 2


def test_canonical_root_required(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Store(tmp_path / "nope", cache_mb=1)
    assert store_mod.DEFAULT_CACHE_MB == 3072
