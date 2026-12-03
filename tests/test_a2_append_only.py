"""A2: bitemporal structure + append-only probes (UPDATE/DELETE of facts rejected)."""
from __future__ import annotations

import hashlib
import inspect
import os
import re

import pandas as pd
import pytest

from src.data.store import AppendOnlyViolation, DuplicateKeyError, Store

FORBIDDEN = re.compile(r"update|delete|overwrite|rewrite|truncate|drop|replace", re.I)


def test_no_mutating_methods() -> None:
    names = [n for n, _ in inspect.getmembers(Store)]
    assert not [n for n in names if FORBIDDEN.search(n)]
    public = {n for n in names if not n.startswith("_")}
    assert public == {"as_of", "append", "snapshots", "tables", "instruments", "root"}


@pytest.mark.parametrize("verb", ["update", "delete", "overwrite", "rewrite", "truncate", "drop", "replace",
                                  "delete_rows", "update_fact", "upsert"])
def test_mutation_verbs_raise(store: Store, verb: str) -> None:
    assert not hasattr(store, verb)
    with pytest.raises(AppendOnlyViolation):
        getattr(store, verb)


def test_attributes_frozen(store: Store) -> None:
    with pytest.raises(AppendOnlyViolation):
        store._root = "/tmp"  # type: ignore[misc]


def _hashes(root) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*.parquet")}


def test_canonical_files_read_only(scratch_store: Store) -> None:
    f = next(scratch_store.root.rglob("*.parquet"))
    assert (f.stat().st_mode & 0o222) == 0
    if os.geteuid() != 0:
        with pytest.raises(PermissionError):
            open(f, "r+b")


def test_duplicate_key_rejected(scratch_store: Store) -> None:
    rows = scratch_store.as_of("2020-03-20T00:00:00Z", "VIX").tail(3)
    before = _hashes(scratch_store.root)
    with pytest.raises(DuplicateKeyError):
        scratch_store.append(rows)
    dup = pd.concat([rows.iloc[[0]], rows.iloc[[0]]]).assign(event_time=lambda d: d.event_time + pd.DateOffset(years=100))
    with pytest.raises(DuplicateKeyError):
        scratch_store.append(dup)
    assert _hashes(scratch_store.root) == before


def test_correction_is_a_new_knowledge_version(scratch_store: Store) -> None:
    s = scratch_store
    T0 = pd.Timestamp("2020-03-20T00:00:00Z")
    old = s.as_of(T0, "VIX").iloc[[-1]].copy()
    before = _hashes(s.root)
    k_corr = pd.Timestamp("2020-06-01T00:00:00Z")
    corr = old.assign(close=old["close"] + 1.0, source_seq=10_000_000, supersedes_seq=old["source_seq"].astype("Int64"),
                      knowledge_from=k_corr, available_ts=k_corr)
    assert s.append(corr) == 1
    after = _hashes(s.root)
    assert all(after[k] == v for k, v in before.items())  # no existing file touched
    assert len(after) == len(before) + 1
    # as of T0 nothing changed
    v0 = s.as_of(T0, "VIX")
    assert v0.iloc[-1]["close"] == old.iloc[0]["close"]
    # as of after the correction: the old version is gone, the new one is visible exactly once
    v1 = s.as_of("2020-07-01T00:00:00Z", "VIX")
    hit = v1[v1["event_time"] == old.iloc[0]["event_time"]]
    assert len(hit) == 1 and hit.iloc[0]["close"] == old.iloc[0]["close"] + 1.0
    assert hit.iloc[0]["source_seq"] == 10_000_000


def test_correction_must_move_knowledge_forward(scratch_store: Store) -> None:
    old = scratch_store.as_of("2020-03-20T00:00:00Z", "VIX").iloc[[-1]]
    bad = old.assign(source_seq=10_000_001, supersedes_seq=old["source_seq"].astype("Int64"))
    with pytest.raises(ValueError):
        scratch_store.append(bad)
    ghost = old.assign(source_seq=10_000_002, supersedes_seq=pd.array([99_999_999], dtype="Int64"),
                       knowledge_from=pd.Timestamp("2021-01-01T00:00:00Z"))
    with pytest.raises(ValueError):
        scratch_store.append(ghost)


def test_naive_timestamps_rejected_on_append(scratch_store: Store) -> None:
    rows = scratch_store.as_of("2020-03-20T00:00:00Z", "VIX").tail(1)
    rows = rows.assign(source_seq=10_000_003, event_time=rows.event_time.dt.tz_localize(None) + pd.DateOffset(years=100))
    with pytest.raises(ValueError):
        scratch_store.append(rows)
