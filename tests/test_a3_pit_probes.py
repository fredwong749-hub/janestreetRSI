"""A3: >= 10,000 random (instrument, T) as-of probes never return a row unknown at T."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from src.data.schema import FAR_FUTURE, SERIES_PARTITIONED
from src.data.store import Store

SEED = 20261110
N_PROBES = 10_000
LO = pd.Timestamp("1990-01-01T00:00:00Z").value
HI = pd.Timestamp("2025-07-01T00:00:00Z").value
HI_TS = pd.Timestamp(HI, tz="UTC")


def _check(df: pd.DataFrame, T: pd.Timestamp) -> None:
    for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
        assert not (df[c] > T).any(), c
    for c in ("valid_to", "knowledge_to"):
        assert (df[c] > T).all(), c


QUOTE_TABLES = ("options_quotes_1m", "options_quotes_marks")


def _as_of(store: Store, T, insts, fields, tables: dict[str, frozenset[str]]) -> pd.DataFrame:
    """``store.as_of`` over ``tables`` only (one call per table holding the instrument), in the as_of output order."""
    insts = [insts] if isinstance(insts, str) else list(insts)
    parts = [store.as_of(T, insts, fields, table=t) for t, ids in tables.items() if any(i in ids for i in insts)]
    parts = [p for p in parts if len(p)]
    if not parts:
        return store.as_of(T, insts, fields, table=next(iter(tables)))
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values(["instrument_id", "event_time", "source", "source_seq"], kind="mergesort", ignore_index=True)


def test_10k_random_pit_probes(store: Store) -> None:
    rng = np.random.default_rng(SEED)
    # the OPRA quote tables (58,932 contracts, rows on 132 cycle days only) have their own probe test below; here every
    # read is restricted to the other tables so an option id costs one series read, not a 1-minute history load
    tables = {t: frozenset(store.instruments(t)) for t in store.tables() if t not in QUOTE_TABLES}
    insts = sorted(set().union(*tables.values()))
    picks = rng.integers(0, len(insts), N_PROBES)
    # half the probes uniform over the whole history, half inside each instrument's lifetime
    # (most VX contracts live only ~9 months, so uniform T alone mostly probes empty history)
    span = {}
    # series-partitioned option tables (options_daily, options_eod: ~800 k contracts since INFRA-A-000014) get their
    # spans from one columnar pass over their files (instrument_id / event_time of the rows visible at HI_TS) instead of
    # one as_of call per contract; an id in several tables takes the union. The spans only place the "inside" probe
    # times; every probe still reads through Store.as_of.
    bulk: dict[str, tuple[int, int]] = {}
    hi_us = pa.scalar(HI_TS.as_unit("us"), type=pa.timestamp("us", tz="UTC"))
    for t, ids in tables.items():
        if t not in SERIES_PARTITIONED or not ids:
            continue
        for f in sorted((store.root / t).glob("series=*/year=*/part-*.parquet")):
            tb = pq.read_table(f, columns=["instrument_id", "event_time", "available_ts"])
            tb = tb.filter(pc.and_(pc.less_equal(tb["event_time"], hi_us), pc.less_equal(tb["available_ts"], hi_us)))
            if not tb.num_rows:
                continue
            g = tb.group_by("instrument_id").aggregate([("event_time", "min"), ("event_time", "max")])
            lo_a = g["event_time_min"].cast(pa.int64()).to_numpy() * 1000
            hi_a = g["event_time_max"].cast(pa.int64()).to_numpy() * 1000
            for inst, lo, hi in zip(g["instrument_id"].to_pylist(), lo_a.tolist(), hi_a.tolist()):
                a, b = bulk.get(inst, (lo, hi))
                bulk[inst] = (min(a, lo), max(b, hi))
    in_other = set().union(*(ids for t, ids in tables.items() if t not in SERIES_PARTITIONED))
    for inst in insts:
        if inst not in in_other:
            lo_hi = bulk.get(inst)
            span[inst] = (lo_hi[0], lo_hi[1] + 86_400 * 10**9) if lo_hi else (LO, HI)
            continue
        ev = _as_of(store, HI_TS, inst, [], tables)["event_time"]
        # an instrument whose only rows become visible after HI_TS (an option first traded on 2025-06-30 is
        # available 2025-07-01 00:00:01) has no visible span: probe it uniformly
        span[inst] = (ev.iloc[0].value, ev.iloc[-1].value + 86_400 * 10**9) if len(ev) else (LO, HI)
    uniform = rng.integers(LO, HI, N_PROBES)
    u = rng.random(N_PROBES)
    inside = np.array([span[insts[i]][0] + int(f * (span[insts[i]][1] - span[insts[i]][0])) for i, f in zip(picks, u)])
    times = np.where(np.arange(N_PROBES) % 2 == 0, uniform, inside)
    nonempty = 0
    # same 10,000 (instrument, T) probes, visited grouped by partition so a series of a series-partitioned table is
    # loaded into the Store's slice cache once rather than once per probe (INFRA-A-000014: ~90 % of the uniform
    # instrument draws are options_eod contracts in ~1,000 series)
    home = {i: next((t for t, ids in tables.items() if i in ids), "") for i in set(insts[k] for k in picks)}
    def _pkey(i: str) -> tuple[str, str]:
        t = home[i]
        return (t, SERIES_PARTITIONED[t](i) if t in SERIES_PARTITIONED else i)
    order = sorted(range(N_PROBES), key=lambda k: (_pkey(insts[picks[k]]), k))
    for i, t in ((picks[k], times[k]) for k in order):
        T = pd.Timestamp(int(t), tz="UTC")
        df = _as_of(store, T, [insts[i]], ["close"] if insts[i] in ("ES.c.0", "SPX") else None, tables)
        _check(df, T)
        assert set(df["instrument_id"].unique()) <= {insts[i]}  # unique() stays in arrow; set(col) would box 5M strings
        nonempty += bool(len(df))
    assert nonempty > N_PROBES // 2  # the probes actually exercise data


def test_boundaries_are_closed_open(store: Store) -> None:
    """A row is visible exactly from max(event, available, knowledge_from) on (start <= T)."""
    row = store.as_of("2020-03-16T15:00:00Z", "SPX").iloc[-1]
    k = row["knowledge_from"]
    at = store.as_of(k, "SPX")
    assert at.iloc[-1]["event_time"] == row["event_time"]
    just_before = store.as_of(k - pd.Timedelta(microseconds=1), "SPX")
    assert just_before.iloc[-1]["event_time"] < row["event_time"]


def test_spx_bar_not_visible_before_it_closes(store: Store) -> None:
    # 2020-03-16 is EDT: 09:30 ET = 08:30 CT = 13:30 UTC. Bar [13:30,13:31) known at 13:31:01.
    df = store.as_of("2020-03-16T13:31:00Z", "SPX")
    assert df.iloc[-1]["event_time"] < pd.Timestamp("2020-03-16T13:30:00Z")
    df = store.as_of("2020-03-16T13:31:01Z", "SPX")
    assert df.iloc[-1]["event_time"] == pd.Timestamp("2020-03-16T13:30:00Z")


def test_quote_tables_pit_probes(store: Store) -> None:
    """INFRA-A-000012: random OPRA cbbo rows of both quote tables are invisible at their sample minute and visible
    exactly 1 s later (available_ts = event_time + 1 s, ASSUMED), with every probe passing the generic check."""
    rng = np.random.default_rng(SEED + 12)
    probed = 0
    for table in ("options_quotes_1m", "options_quotes_marks"):
        insts = store.instruments(table)
        if not insts:
            continue
        for i in rng.integers(0, len(insts), 150):
            inst = insts[i]
            rows = store.as_of(HI_TS, inst, [], table=table)
            r = rows.iloc[int(rng.integers(0, len(rows)))]
            ev, seq = r["event_time"], r["source_seq"]
            assert r["available_ts"] == ev + pd.Timedelta(seconds=1)
            for T, seen in ((ev, False), (ev + pd.Timedelta(seconds=1) - pd.Timedelta(microseconds=1), False),
                            (ev + pd.Timedelta(seconds=1), True)):
                df = store.as_of(T, inst, None, table=table)
                _check(df, T)
                assert (df["source_seq"] == seq).any() == seen, (table, inst, T)
            probed += 1
    if probed == 0:
        pytest.skip("no quote tables in this layer")


# ---------------------------------------------------------------- property test vs brute force
@settings(max_examples=40, deadline=None)
@given(
    n=st.integers(1, 40),
    seed=st.integers(0, 2**31 - 1),
    probe=st.integers(0, 10_000),
)
def test_as_of_equals_bruteforce_filter(tmp_path_factory, n: int, seed: int, probe: int) -> None:
    rng = np.random.default_rng(seed)
    base = pd.Timestamp("2030-01-01T00:00:00Z")
    ev = base + pd.to_timedelta(np.sort(rng.integers(0, 10_000, n)), unit="s")
    delay = pd.to_timedelta(rng.integers(0, 500, n), unit="s")
    df = pd.DataFrame({
        "instrument_id": "TEST",
        "event_time": ev,
        "available_ts": ev + delay,
        "valid_from": ev,
        "valid_to": FAR_FUTURE,
        "knowledge_from": ev + delay,
        "knowledge_to": FAR_FUTURE,
        "source": "cboe.vix_history",
        "source_seq": np.arange(n),
        "close": rng.normal(size=n),
    })
    root = tmp_path_factory.mktemp("prop") / "canonical"
    (root / "index_daily").mkdir(parents=True)
    s = Store(root)
    s.append(df)
    T = base + pd.Timedelta(seconds=probe)
    got = s.as_of(T, "TEST", ["close"])
    exp = df[(df.knowledge_from <= T) & (df.available_ts <= T) & (df.event_time <= T)]
    assert got["source_seq"].tolist() == exp["source_seq"].tolist()
    _check(got, T)
