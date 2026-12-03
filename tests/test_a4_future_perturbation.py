"""A4: tampering with everything after T leaves as_of(T) byte-identical."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data.store import Store
from tests.conftest import frame_bytes

PROBE_TIMES = [
    "2020-03-16T14:31:30Z",  # intraday, mid-crash
    "2020-03-13T21:00:00Z",  # after Friday close
    "2020-04-15T12:00:00Z",  # VX April expiry morning
    "2020-11-01T07:30:00Z",  # DST fall-back weekend
    "2020-12-31T23:59:59Z",
]
INSTS = ["VIX", "VX.F.2020-04-15", "VX.c.0", "ES.c.0", "SPX"]


def _snapshot(s: Store, T: str) -> dict[str, bytes]:
    out = {"__all__": frame_bytes(s.as_of(T, INSTS))}
    for i in INSTS:
        out[i] = frame_bytes(s.as_of(T, [i]))
    return out


@pytest.mark.parametrize("T", PROBE_TIMES)
def test_future_perturbation_byte_identical(scratch_store: Store, T: str) -> None:
    s = scratch_store
    t = pd.Timestamp(T)
    before = _snapshot(s, T)
    full = s.as_of("2199-01-01T00:00:00Z", INSTS)
    known = s.as_of(T, INSTS)
    rng = np.random.default_rng(7)
    fakes = []
    # (1) everything after T, tampered (prices scrambled) and re-keyed, with event_time > T
    future = full[full["event_time"] > t].groupby("instrument_id").head(500).copy()
    if len(future):
        future["source_seq"] = future["source_seq"] + 50_000_000
        for c in ("open", "high", "low", "close", "price", "settle"):
            future[c] = future[c] * 1000 + rng.normal(size=len(future))
        fakes.append(future)
    # (2) +100 years copies of rows known at T
    past = known.groupby("instrument_id").tail(200).copy()
    for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
        past[c] = past[c] + pd.DateOffset(years=100)
    past["source_seq"] = past["source_seq"] + 60_000_000
    fakes.append(past)
    # (3) rows just after T (event_time = T + 1us) whose availability is "instant"
    edge = known.groupby("instrument_id").tail(1).copy()
    for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
        edge[c] = t + pd.Timedelta(microseconds=1)
    edge["source_seq"] = edge["source_seq"] + 70_000_000
    fakes.append(edge)
    # (4) corrections of rows known at T that only become known after T
    corr = known.groupby("instrument_id").tail(2).copy()
    corr["supersedes_seq"] = corr["source_seq"].astype("Int64")
    corr["source_seq"] = corr["source_seq"] + 80_000_000
    corr["knowledge_from"] = t + pd.Timedelta(seconds=1)
    corr.loc[corr["close"].notna(), "close"] = -1.0  # only rows whose table has a close
    fakes.append(corr)
    for f in fakes:
        f = f.dropna(axis=1, how="all")
        s.append(f)
    after = _snapshot(s, T)
    assert after.keys() == before.keys()
    for k in before:
        assert after[k] == before[k], k
    # and the tampering is real: it is visible later
    later = s.as_of("2199-06-01T00:00:00Z", ["VIX"])
    assert (later["source_seq"] >= 60_000_000).any()
