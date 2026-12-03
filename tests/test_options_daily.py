"""INFRA-A-000011: ``options_daily`` (Databento OPRA SPX.OPT ohlcv-1d) behind ``Store.as_of``.

OSI parser, instrument ids, row counts and date range on the real layer, next-UTC-day visibility, the series
partition layout (several contracts per file, event_time monotonic), ladder reads, append-only on a scratch copy,
the SPX.SET expiration coverage note and the ``spx_option_volume_total`` feature.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.schema import option_series, partition_key
from src.data.store import AppendOnlyViolation, DuplicateKeyError, Store
from src.etl import ingest as ing
from src.features import runtime as rt
from tests.conftest import frame_bytes

TABLE = "options_daily"
LADDER = "SPXO.SPX.2024-12-20."
CONTRACT = "SPXO.SPX.2024-12-20.P.5000"


# ---------------------------------------------------------------- parser (no data needed)
@pytest.mark.parametrize("symbol,parsed,iid", [
    ("SPX   250620C05145000", ("SPX", dt.date(2025, 6, 20), "C", 5145000), "SPXO.SPX.2025-06-20.C.5145"),
    ("SPXW  250620P05900000", ("SPXW", dt.date(2025, 6, 20), "P", 5900000), "SPXO.SPXW.2025-06-20.P.5900"),
    ("SPXW  240119C05002500", ("SPXW", dt.date(2024, 1, 19), "C", 5002500), "SPXO.SPXW.2024-01-19.C.5002.5"),
    ("SPXW  230103P03842250", ("SPXW", dt.date(2023, 1, 3), "P", 3842250), "SPXO.SPXW.2023-01-03.P.3842.25"),
    ("SPX   201016P00012345", ("SPX", dt.date(2020, 10, 16), "P", 12345), "SPXO.SPX.2020-10-16.P.12.345"),
    ("SPX   301220C12000000", ("SPX", dt.date(2030, 12, 20), "C", 12000000), "SPXO.SPX.2030-12-20.C.12000"),
    ("SPXQ  201130C03400000", ("SPXQ", dt.date(2020, 11, 30), "C", 3400000), "SPXO.SPXQ.2020-11-30.C.3400"),
])
def test_parse_osi_examples(symbol: str, parsed: tuple, iid: str) -> None:
    assert ing.parse_osi(symbol) == parsed
    assert ing.osi_to_instrument_id(symbol) == iid
    assert option_series(iid) == f"{parsed[0]}.{parsed[1].isoformat()[:7]}"
    assert partition_key(TABLE, iid) == ("series", option_series(iid))


@pytest.mark.parametrize("bad", [
    "SPX 250620C05145000",      # root not padded to 6
    "SPX   250620X05145000",    # neither C nor P
    "SPX   251320C05145000",    # month 13
    "SPX   250631C05145000",    # June 31
    "spx   250620C05145000",    # lower case
    "SP X  250620C05145000",    # inner space
    "SPX   250620C0514500",     # 7-digit strike
    "",
])
def test_parse_osi_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError):
        ing.parse_osi(bad)


def test_strike_text_is_shortest_decimal() -> None:
    assert [ing.strike_text(x) for x in (5000000, 5002500, 5002250, 5002125, 100000, 1, 12345)] == \
        ["5000", "5002.5", "5002.25", "5002.125", "100", "0.001", "12.345"]
    assert partition_key("bars_1m", "ES.c.0") == ("instrument", "ES.c.0")
    with pytest.raises(ValueError):
        option_series("ES.F.2020-12-18")


# ---------------------------------------------------------------- the real layer
@pytest.fixture(scope="module")
def opt_root(canonical_root: Path) -> Path:
    if not (canonical_root / TABLE).is_dir():
        pytest.skip("no options_daily table in this canonical layer")
    return canonical_root


@pytest.fixture(scope="module")
def manifest(opt_root: Path) -> dict:
    snaps = opt_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    return max(ms, key=lambda m: m["created_at"])


def test_counts_range_and_roots(store: Store, manifest: dict) -> None:
    ids = store.instruments(TABLE)
    assert len(ids) == 53_794 and all(i.startswith("SPXO.SPX.") for i in ids)
    t = manifest["tables"][TABLE]
    assert t["rows"] == 2_612_412 and t["files"] == 176 and len(t["series"]) == 86 and t["partitioning"] == "series"
    r = manifest["sources"][ing.OPTION_SOURCE]["reader"]
    assert r["rows_raw"] == 2_612_417 and r["rows_null_symbol_dropped"] == 5 and r["rows_other_root_dropped"] == 0
    assert r["contracts_by_root"] == {"SPX": 53_794, "SPXW": 0} and r["roots_dropped"] == []
    assert r["date_range"] == ["2020-01-02", "2025-06-30"] and r["expiry_range"] == ["2020-01-17", "2030-12-20"]
    src = manifest["sources"][ing.OPTION_SOURCE]
    assert src["kind"] == "ASSUMED" and src["delay_seconds"]["min"] == src["delay_seconds"]["max"] == 86_401
    assert manifest["quarantine"]["by_source"].get(ing.OPTION_SOURCE) is None   # no zero-volume / bad-price row
    assert "databento/opra_spx_ohlcv-1d_2020-2025.parquet" in manifest["raw_files"]


def test_expiration_coverage_against_spx_set(store: Store, manifest: dict) -> None:
    cov = manifest["sources"][ing.OPTION_SOURCE]["reader"]["expiration_coverage"]
    assert cov["set_dates_in_window"] == cov["set_dates_with_spx_contracts"] == 66
    assert cov["set_dates_missing_contracts"] == [] and cov["spx_expiries_in_window_without_set_row"] == []
    assert cov["spx_expiries_off_third_friday_rule"] == []
    # independent re-check through the store: every SET date in the window has contracts expiring that day
    sets = store.as_of("2025-07-01", "SPX.SET", ["close"], table="index_daily")
    set_days = {d.date().isoformat() for d in sets["event_time"] if d >= pd.Timestamp("2020-01-02", tz="UTC")}
    expiries = {i.split(".")[2] for i in store.instruments(TABLE)}
    assert len(set_days) == 66 and set_days <= expiries


def test_next_utc_day_visibility(store: Store) -> None:
    day = pd.Timestamp("2024-12-10", tz="UTC")
    edge = day + pd.Timedelta(days=1, seconds=1)
    before = store.as_of(edge - pd.Timedelta(microseconds=1), CONTRACT, ["close"], table=TABLE)
    at = store.as_of(edge, CONTRACT, ["close"], table=TABLE)
    assert before["event_time"].max() < day and at["event_time"].max() == day
    assert len(at) == len(before) + 1
    # nothing about 2024-12-10 is visible during 2024-12-10 itself, for any contract of the ladder
    ladder = [i for i in store.instruments(TABLE) if i.startswith(LADDER)]
    late = store.as_of("2024-12-10T23:59:59Z", ladder, ["close"], table=TABLE)
    assert late["event_time"].max() < day


def test_option_columns_match_the_id(store: Store) -> None:
    df = store.as_of("2025-07-01", [i for i in store.instruments(TABLE) if i.startswith(LADDER)], None, table=TABLE)
    assert len(df) > 50_000 and df["instrument_id"].is_monotonic_increasing
    parts = df["instrument_id"].astype(str).str.split(".", expand=True)
    assert (df["option_root"] == parts[1]).all() and (df["cp_flag"] == parts[3]).all()
    assert (df["expiry_date"].astype(str) == parts[2]).all()
    assert (df["strike"].map(lambda x: ing.strike_text(round(x * 1000))) == parts[4]).all()
    dte = (pd.to_datetime(df["expiry_date"].astype(str), utc=True) - df["event_time"]).dt.days
    assert (df["days_to_expiry"].astype(int) == dte).all() and (dte >= 0).all()
    assert ((df["low"] <= df[["open", "close"]].min(axis=1)) & (df[["open", "close"]].max(axis=1) <= df["high"])).all()
    assert (df["low"] > 0).all() and (df["volume"] > 0).all()


def test_ladder_read_equals_per_contract_reads(opt_root: Path) -> None:
    st = Store(opt_root)
    ladder = [i for i in st.instruments(TABLE) if i.startswith(LADDER)][::37]
    T = "2024-11-15T12:00:00Z"
    joint = st.as_of(T, ladder, ["close", "volume", "days_to_expiry"], table=TABLE)
    single = pd.concat([st.as_of(T, i, ["close", "volume", "days_to_expiry"], table=TABLE) for i in ladder], ignore_index=True)
    assert joint.equals(single) and pa.Table.from_pandas(joint).equals(pa.Table.from_pandas(single))
    # equal visible facts give equal bytes regardless of what else is cached (fresh store)
    assert frame_bytes(Store(opt_root).as_of(T, ladder, ["close", "volume", "days_to_expiry"], table=TABLE)) == frame_bytes(joint)


def test_random_pit_probes_on_options(store: Store) -> None:
    rng = np.random.default_rng(20261112)
    ids = store.instruments(TABLE)
    lo, hi = pd.Timestamp("2020-01-01", tz="UTC").value, pd.Timestamp("2025-07-01", tz="UTC").value
    nonempty = 0
    for k, t in zip(rng.integers(0, len(ids), 300), rng.integers(lo, hi, 300)):
        T = pd.Timestamp(int(t), tz="UTC")
        df = store.as_of(T, ids[k], None, table=TABLE)
        for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
            assert not (df[c] > T).any()
        assert (df["available_ts"] - df["event_time"] == pd.Timedelta(seconds=86_401)).all()
        assert set(df["instrument_id"].unique()) <= {ids[k]}
        nonempty += bool(len(df))
    assert nonempty > 30


def test_files_hold_one_series_sorted_by_event_time(opt_root: Path) -> None:
    files = sorted((opt_root / TABLE).rglob("*.parquet"))
    assert len(files) == 176
    for f in files:
        t = pq.read_table(f, columns=["instrument_id", "event_time"])
        ev = t.column("event_time").cast(pa.int64()).to_numpy()
        assert (np.diff(ev) >= 0).all(), f
        key = f.relative_to(opt_root / TABLE).parts[0].split("=", 1)[1]
        assert {option_series(i) for i in set(t.column("instrument_id").to_pylist())} == {key}, f


# ---------------------------------------------------------------- append-only on a scratch copy
@pytest.fixture()
def opt_scratch(opt_root: Path, tmp_path: Path) -> Store:
    dst = tmp_path / "canonical"
    shutil.copytree(opt_root / TABLE / "series=SPX.2024-12", dst / TABLE / "series=SPX.2024-12")
    for p in dst.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
    return Store(dst)


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*.parquet")}


def test_append_only_on_options(opt_scratch: Store) -> None:
    st = opt_scratch
    before = _hashes(st.root)
    T0 = pd.Timestamp("2024-12-11T00:00:01Z")
    row = st.as_of(T0, CONTRACT, None, table=TABLE).iloc[[-1]].copy()
    assert row["event_time"].iloc[0] == pd.Timestamp("2024-12-10", tz="UTC")
    with pytest.raises(DuplicateKeyError):
        st.append(row)
    for name in ("update", "delete", "overwrite", "drop_rows"):
        with pytest.raises(AppendOnlyViolation):
            getattr(st, name)
    # a correction of the 2024-12-10 close, known one day later: the old version disappears from then on
    fix = row.copy()
    fix["close"] = fix["close"] + 1.0
    fix["source_seq"] = 10_000_000
    fix["supersedes_seq"] = int(row["source_seq"].iloc[0])
    fix["knowledge_from"] = fix["available_ts"] = T0 + pd.Timedelta(days=1)
    assert st.append(fix) == 1
    after = _hashes(st.root)
    assert {k: v for k, v in after.items() if k in before} == before          # no existing file touched
    (new,) = set(after) - set(before)
    assert new == "options_daily/series=SPX.2024-12/year=2024/part-000001.parquet"
    day = pd.Timestamp("2024-12-10", tz="UTC")

    def on_day(T: pd.Timestamp) -> pd.DataFrame:
        df = st.as_of(T, CONTRACT, ["close"], table=TABLE)
        return df[df["event_time"] == day]

    old_view, new_view = on_day(T0), on_day(T0 + pd.Timedelta(days=1))
    assert old_view["close"].tolist() == [row["close"].iloc[0]] and old_view["source_seq"].tolist() == [fix["supersedes_seq"].iloc[0]]
    assert new_view["close"].tolist() == [row["close"].iloc[0] + 1.0] and new_view["source_seq"].tolist() == [10_000_000]
    assert on_day(T0 + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1))["source_seq"].tolist() == old_view["source_seq"].tolist()
    # a brand-new contract of a new series lands in its own series directory
    newc = row.copy()
    newc["instrument_id"] = "SPXO.SPXW.2031-01-17.C.6002.5"
    newc["source_seq"] = 10_000_001
    newc["supersedes_seq"] = pd.NA
    st.append(newc)
    assert (st.root / TABLE / "series=SPXW.2031-01" / "year=2024" / "part-000000.parquet").exists()
    assert "SPXO.SPXW.2031-01-17.C.6002.5" in st.instruments(TABLE)


# ---------------------------------------------------------------- feature (A12)
@pytest.fixture()
def _feature_store(store: Store):
    rt.configure(store)
    yield store
    rt.configure(None)


@pytest.mark.usefixtures("_feature_store")
def test_spx_option_volume_total_parity_and_value(store: Store) -> None:
    rng = np.random.default_rng(7)
    lo, hi = pd.Timestamp("2019-12-25", tz="UTC").value, pd.Timestamp("2025-07-03", tz="UTC").value
    defined = 0
    for t in rng.integers(lo, hi, 60):
        T = pd.Timestamp(int(t), tz="UTC")
        a = rt.offline("spx_option_volume_total", T, "SPXO")
        b = rt.online("spx_option_volume_total", T, "SPXO")
        assert a == b or (np.isnan(a) and np.isnan(b)), (T, a, b)
        defined += not np.isnan(a)
    assert defined > 50
    assert np.isnan(rt.offline("spx_option_volume_total", "2020-01-03T00:00:00Z", "SPXO"))   # 01-02 not yet visible
    # the live-contract filter drops nothing: same value as summing over every contract in the table
    for T in ("2020-01-03T00:00:01Z", "2022-03-15T12:00:00Z", "2025-07-01T00:00:01Z"):
        allv = store.as_of(T, store.instruments(TABLE), ["volume"], table=TABLE)
        last = allv["event_time"].max()
        assert rt.offline("spx_option_volume_total", T, "SPXO") == float(allv.loc[allv["event_time"] == last, "volume"].sum())
