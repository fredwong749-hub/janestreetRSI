"""INFRA-A-000008: lockbox build mode of the ETL (judge only) and the public-prefix verifier.

Covers: the --lockbox-cutoff guard (env var + uid; the player is refused), drop-after-cutoff semantics and the
manifest fields (build_mode, cutoff_used, rows_dropped_after_cutoff), the Databento DBN reader path (injected
``to_df`` frames always; a real ``.dbn.zst`` round trip when the ``lockbox`` extra is installed), the missing-package
error, and scripts/verify_public_prefix.py on synthetic two-root cases.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.store import Store
from src.etl import ingest as ing
from tests.test_ingest_synthetic import make_raw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_public_prefix as vpp  # noqa: E402

LATER = pd.Timestamp("2026-01-31T23:59:59", tz="UTC")       # after the public cutoff
EARLIER = pd.Timestamp("2020-11-18T23:59:59", tz="UTC")     # inside the synthetic fixture's range (every source keeps >= 1 row)
DATABENTO_SOURCES = ("databento.glbx.es_c0_ohlcv_1m", "databento.glbx.es_fut_ohlcv_1d", "databento.glbx.es_fut_ohlcv_1m",
                     "databento.xcbf.vx_ohlcv_1d.pub105", "databento.xcbf.vx_statistics", "databento.opra.spx_ohlcv_1d",
                     "databento.opra.spx_cbbo_1m")


def _sha_sums(raw: Path) -> None:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(raw).as_posix()}"
             for p in sorted(x for x in raw.rglob("*") if x.is_file() and x.name != "SHA256SUMS")]
    (raw / "SHA256SUMS").write_text("\n".join(lines) + "\n")


@pytest.fixture(scope="module")
def public(tmp_path_factory: pytest.TempPathFactory) -> dict:
    base = tmp_path_factory.mktemp("public")
    raw = make_raw(base)
    m = ing.ingest(raw, base / "canonical", base / "snapshots")
    return {"base": base, "raw": raw, "manifest": m}


@pytest.fixture()
def as_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESS_LOCKBOX_BUILD", "1")
    monkeypatch.setattr(os, "getuid", lambda: ing.REPO_ROOT.stat().st_uid + 1)


# ----------------------------------------------------------------------------- guard

def test_guard_player_refused_without_env(monkeypatch: pytest.MonkeyPatch, public: dict, tmp_path: Path) -> None:
    monkeypatch.delenv("HARNESS_LOCKBOX_BUILD", raising=False)
    with pytest.raises(SystemExit, match="HARNESS_LOCKBOX_BUILD=1"):
        ing.ingest(public["raw"], tmp_path / "c", tmp_path / "s", lockbox_cutoff=LATER)
    assert not (tmp_path / "c").exists() and not (tmp_path / "s").exists()


def test_guard_player_refused_by_uid_even_with_env(monkeypatch: pytest.MonkeyPatch, public: dict, tmp_path: Path) -> None:
    monkeypatch.setenv("HARNESS_LOCKBOX_BUILD", "1")
    assert os.getuid() == ing.REPO_ROOT.stat().st_uid  # the player owns the repo
    with pytest.raises(SystemExit, match="repo owner"):
        ing.ingest(public["raw"], tmp_path / "c", tmp_path / "s", lockbox_cutoff=LATER)
    with pytest.raises(SystemExit, match="repo owner"):   # the CLI path too
        ing.main(["--raw", str(public["raw"]), "--out", str(tmp_path / "c"), "--lockbox-cutoff", "2026-01-31"])
    assert not (tmp_path / "c").exists()
    # state is restored after a refusal: the public build still refuses post-cutoff rows
    assert ing._ACTIVE_CUTOFF == ing.CUTOFF and not ing._LOCKBOX_MODE


def test_guard_lockbox_never_writes_workspace_canonical(as_judge: None, public: dict) -> None:
    with pytest.raises(SystemExit, match="workspace canonical root"):
        ing.ingest(public["raw"], ing.DEFAULT_OUT, ing.DEFAULT_OUT.parent / "snapshots", lockbox_cutoff=LATER)


def test_guard_cli_rejects_bad_date(public: dict, tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        ing.main(["--raw", str(public["raw"]), "--out", str(tmp_path / "c"), "--lockbox-cutoff", "20260131"])


def test_public_build_still_refuses_rows_after_cutoff(public: dict) -> None:
    ts = pd.Series(pd.to_datetime(["2025-06-30T23:59:59Z", "2025-07-01T00:00:00Z"], utc=True))
    with pytest.raises(ValueError, match="after the public cutoff"):
        ing._cutoff_mask(ts, "x")
    assert ing._cutoff_mask(ts.iloc[:1], "x").tolist() == [True]


# ----------------------------------------------------------------------------- lockbox build semantics

def test_lockbox_build_as_judge_later_cutoff(as_judge: None, public: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc = ing.main(["--raw", str(public["raw"]), "--out", str(tmp_path / "canonical"), "--snapshots", str(tmp_path / "snapshots"),
                   "--lockbox-cutoff", "2026-01-31"])
    assert rc == 0
    out = capsys.readouterr().out
    assert '"build_mode": "lockbox"' in out
    (mp,) = [p for p in (tmp_path / "snapshots").glob("*.json") if not p.name.endswith(".recon.json")]
    import json
    m = json.loads(mp.read_text())
    assert m["build_mode"] == "lockbox" and m["cutoff_used"] == str(LATER) and m["cutoff_utc"] == str(ing.CUTOFF)
    assert m["rows_dropped_after_cutoff"] == {}
    # the synthetic raw has no post-cutoff row, so the layer is the public one: same bytes, same snapshot id
    assert m["files"] == public["manifest"]["files"] and m["snapshot_id"] == public["manifest"]["snapshot_id"]
    assert ing._ACTIVE_CUTOFF == ing.CUTOFF and not ing._LOCKBOX_MODE


def test_lockbox_build_drops_rows_after_cutoff(public: dict, tmp_path: Path) -> None:
    """An earlier cutoff needs no guard (a subset of the public set): rows after it are dropped by the row's own
    date and counted per reader; nothing after the cutoff reaches the store."""
    m = ing.ingest(public["raw"], tmp_path / "canonical", tmp_path / "snapshots", lockbox_cutoff=EARLIER, allow_unexplained=True)
    assert m["build_mode"] == "lockbox" and m["cutoff_used"] == str(EARLIER)
    dropped = m["rows_dropped_after_cutoff"]
    assert dropped and all(n > 0 for n in dropped.values())
    # per-reader drops: bars/daily by event_time, statistics by ts_recv, CSV calendars by their own date
    assert {"read_es_1m", "read_vx_contracts", "iter_es_fut_1m", "read_es_fut_daily", "read_vx_cont_daily"} <= set(dropped)
    assert dropped[ing.SOURCES["databento.xcbf.vx_statistics"].raw_files] == 1   # the 11-19 settlement (ts_recv rule)
    assert dropped["macro_calendar_2026-11-12.csv"] == 1 and dropped["tff_futures_only_ES_VIX.csv"] == 1   # 11-20 FOMC, 11-24 report
    assert dropped["mps_fomc_update_2023.csv"] == 1 and "mps_fomc_original.csv" not in dropped           # 11-20 announcement
    assert dropped["build_opra_quotes"] == 1                                                                # the 11-19 quote
    assert dropped["read_es_1m"] == 1 and "read_vix_daily" not in dropped                                 # VIX rows end 11-18
    st = Store(tmp_path / "canonical")
    for t in st.tables():
        df = st.as_of("2199-01-01T00:00:00Z", table=t)
        if len(df):
            assert df["event_time"].max() <= EARLIER
    ev = st.as_of("2199-01-01T00:00:00Z", table="macro_events")
    assert ev["event_ts"].max() <= EARLIER        # the release itself, not only event_time, is before the cutoff
    assert set(m["files"]) <= set(public["manifest"]["files"]) and m["files"] != public["manifest"]["files"]
    # deterministic: the same lockbox build again gives the same id
    m2 = ing.ingest(public["raw"], tmp_path / "c2", tmp_path / "s2", lockbox_cutoff=EARLIER, allow_unexplained=True)
    assert m2["snapshot_id"] == m["snapshot_id"] and m2["files"] == m["files"]


def test_lockbox_build_at_public_cutoff_reproduces_public_layer(public: dict, tmp_path: Path) -> None:
    m = ing.ingest(public["raw"], tmp_path / "canonical", tmp_path / "snapshots", lockbox_cutoff=ing.CUTOFF)
    assert m["build_mode"] == "lockbox" and m["files"] == public["manifest"]["files"]
    assert m["snapshot_id"] == public["manifest"]["snapshot_id"]


# ----------------------------------------------------------------------------- DBN reader path

def _as_to_df(parquet: Path) -> pd.DataFrame:
    """Shape a fixture parquet like ``DBNStore.to_df()``: rtype column, index ts_recv (statistics) or ts_event."""
    df = pd.read_parquet(parquet)
    df.insert(0, "rtype", np.uint8(24 if "ts_recv" in df.columns else 33))
    return df.set_index("ts_recv" if "ts_recv" in df.columns else "ts_event")


def _dbn_named_raw(src_raw: Path, dst: Path) -> tuple[Path, dict[Path, pd.DataFrame]]:
    """Copy of a raw store where every Databento parquet is replaced by a ``.dbn.zst`` placeholder; returns the
    frames the decoder must yield for each placeholder."""
    raw = dst / "raw"
    shutil.copytree(src_raw, raw)
    for p in raw.rglob("*"):
        if p.is_file():
            p.chmod(0o644)
    frames: dict[Path, pd.DataFrame] = {}
    for p in sorted((raw / "databento").glob("*.parquet")):
        dbn = p.with_name(p.name[: -len(".parquet")] + ing.DBN_SUFFIX)
        frames[dbn] = _as_to_df(p)
        p.unlink()
        dbn.write_bytes(b"not a real dbn\n")
    _sha_sums(raw)
    return raw, frames


def test_dbn_path_injected_frames_equal_parquet_path(public: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw_dbn, frames = _dbn_named_raw(public["raw"], tmp_path)
    assert len(frames) == 7 and all(p.name.endswith(ing.DBN_SUFFIX) for p in frames)
    monkeypatch.setattr(ing, "_dbn_frame", lambda path: frames[path])
    for name in DATABENTO_SOURCES:
        spec = ing.SOURCES[name]
        assert [p.name for p in ing.source_files(raw_dbn, spec.raw_files)] == [spec.raw_files.split("/")[-1].replace(".parquet", ing.DBN_SUFFIX)]
    pairs = [(ing.read_es_1m, False), (ing.read_es_fut_daily, False), (ing.read_vx_cont_daily, False),
             (ing.read_vx_statistics, False), (ing.read_opra_spx_daily, False), (ing.iter_es_fut_1m, True)]
    for reader, streamed in pairs:
        a, b = reader(public["raw"]), reader(raw_dbn)
        if streamed:
            a, b = list(a), list(b)
            assert len(a) == len(b)
            for x, y in zip(a, b):
                pd.testing.assert_frame_equal(x, y)
        else:
            pd.testing.assert_frame_equal(a, b)
    # the whole layer: same canonical bytes and snapshot id; the manifest names the .dbn.zst originals
    m = ing.ingest(raw_dbn, tmp_path / "canonical", tmp_path / "snapshots")
    assert m["snapshot_id"] == public["manifest"]["snapshot_id"] and m["files"] == public["manifest"]["files"]
    assert {k for k in m["raw_files"] if k.endswith(ing.DBN_SUFFIX)} == {p.relative_to(raw_dbn).as_posix() for p in frames}


def test_dbn_path_needs_the_lockbox_extra(public: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw_dbn, _ = _dbn_named_raw(public["raw"], tmp_path)
    monkeypatch.setitem(sys.modules, "databento", None)   # import raises ImportError
    with pytest.raises(ImportError, match="uv sync --extra lockbox"):
        ing.read_es_1m(raw_dbn)


def test_read_databento_missing_file(tmp_path: Path) -> None:
    (tmp_path / "databento").mkdir()
    with pytest.raises(FileNotFoundError, match="neither the parquet"):
        ing.read_databento(tmp_path, "databento/none.parquet", ["ts_event"])


def test_vx_expiry_handles_asof_snapshots() -> None:
    assert ing._vx_expiry(Path("VX_2025-08-20.csv")) == "2025-08-20"
    assert ing._vx_expiry(Path("VX_2025-08-20_asof_2026-11-10.csv")) == "2025-08-20"


# ---- real DBN round trip (only when the optional extra is installed: uv run --extra lockbox pytest -k real_dbn)

def _encode_dbn(path: Path, dataset: str, schema, records: list, mappings: list) -> None:
    import zstandard
    import databento_dbn as d

    meta = d.Metadata(dataset=dataset, start=int(pd.Timestamp("2020-11-01T00:00Z").value), stype_in=d.SType.RAW_SYMBOL,
                      stype_out=d.SType.INSTRUMENT_ID, schema=schema, symbols=[m.raw_symbol for m in mappings],
                      mappings=mappings, end=int(pd.Timestamp("2020-12-01T00:00Z").value), ts_out=False)
    path.write_bytes(zstandard.ZstdCompressor().compress(bytes(meta) + b"".join(bytes(r) for r in records)))


@pytest.mark.skipif(importlib.util.find_spec("databento") is None, reason="optional extra 'lockbox' not installed")
def test_real_dbn_round_trip_equals_public_parquet(public: dict, tmp_path: Path) -> None:
    """Encode the fixture's ES.c.0 bars and VX statistics as real DBN, derive the public parquet from them exactly
    as lockbox_split does (``to_df().to_parquet``), and check both reader paths and the whole layer agree."""
    import databento as db
    import databento_dbn as d
    from types import SimpleNamespace as NS

    def interval(iid: str) -> NS:
        return NS(start_date=pd.Timestamp("2020-11-01").date(), end_date=pd.Timestamp("2020-12-01").date(), symbol=iid)

    ns = lambda s: int(pd.Timestamp(s).value)  # noqa: E731
    es = pq.read_table(public["raw"] / ing.SOURCES["databento.glbx.es_c0_ohlcv_1m"].raw_files).to_pandas()
    bars = [d.OHLCVMsg(d.RType.OHLCV_1M, 1, int(r.instrument_id), int(pd.Timestamp(r.ts_event).value),
                       *(int(round(float(x) * 1e9)) for x in (r.open, r.high, r.low, r.close)), int(r.volume))
            for r in es.itertuples()]
    st = pq.read_table(public["raw"] / ing.SOURCES["databento.xcbf.vx_statistics"].raw_files).to_pandas()
    stats = [d.StatMsg(1, int(r.instrument_id), int(pd.Timestamp(r.ts_event).value), int(pd.Timestamp(r.ts_recv).value),
                       d.UNDEF_TIMESTAMP, int(round(float(r.price) * 1e9)), d.UNDEF_STAT_QUANTITY, d.StatType(int(r.stat_type)),
                       sequence=int(r.sequence), update_action=d.StatUpdateAction.NEW, stat_flags=int(r.stat_flags))
             for r in st.itertuples()]
    raw_a, raw_b = tmp_path / "a" / "raw", tmp_path / "b" / "raw"
    shutil.copytree(public["raw"], raw_a)
    shutil.copytree(public["raw"], raw_b)
    for p in list(raw_a.rglob("*")) + list(raw_b.rglob("*")):
        if p.is_file():
            p.chmod(0o644)
    for spec, dataset, schema, recs, sym in (
        (ing.SOURCES["databento.glbx.es_c0_ohlcv_1m"], "GLBX.MDP3", d.Schema.OHLCV_1M, bars, [NS(raw_symbol="ESZ0", intervals=[interval("111")])]),
        (ing.SOURCES["databento.xcbf.vx_statistics"], "XCBF.PITCH", d.Schema.STATISTICS, stats, [NS(raw_symbol="VX/Z0", intervals=[interval("9")])]),
    ):
        dbn = raw_b / spec.raw_files.replace(".parquet", ing.DBN_SUFFIX)
        _encode_dbn(dbn, dataset, schema, recs, sym)
        (raw_b / spec.raw_files).unlink()
        # the public derivation (lockbox_split.dbn_to_public_parquet) from the same DBN bytes
        df = db.DBNStore.from_file(str(dbn)).to_df()
        (raw_a / spec.raw_files).unlink()
        df.to_parquet(raw_a / spec.raw_files, engine="pyarrow", compression="zstd")
    _sha_sums(raw_a)
    _sha_sums(raw_b)
    for reader in (ing.read_es_1m, ing.read_vx_statistics):
        pd.testing.assert_frame_equal(reader(raw_a), reader(raw_b))
        pd.testing.assert_frame_equal(reader(raw_a), reader(public["raw"]))
    ma = ing.ingest(raw_a, tmp_path / "a" / "canonical", tmp_path / "a" / "snapshots")
    mb = ing.ingest(raw_b, tmp_path / "b" / "canonical", tmp_path / "b" / "snapshots")
    assert ma["files"] == mb["files"] == public["manifest"]["files"]
    assert ma["snapshot_id"] == mb["snapshot_id"] == public["manifest"]["snapshot_id"]


# ----------------------------------------------------------------------------- verify_public_prefix

def _writable_copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    for p in dst.rglob("*"):
        p.chmod(0o755 if p.is_dir() else 0o644)
    return dst


def test_verify_prefix_identical_roots_rows_and_bytes(public: dict, tmp_path: Path) -> None:
    full = public["base"] / "canonical"
    ing.ingest(public["raw"], tmp_path / "prefix", tmp_path / "s", lockbox_cutoff=EARLIER, allow_unexplained=True)
    # player = the prefix build, lockbox = the full build: the cutoff-year partitions agree row for row
    rep = vpp.compare_roots(tmp_path / "prefix", full, EARLIER)
    assert rep["identical"] and rep["differences"] == 0 and rep["checked"]["rows"] > 0 and rep["checked"]["bytes"] == 0, rep["details"]
    # a cutoff in a later year: every 2020 partition is compared byte for byte
    later = pd.Timestamp("2021-06-30T23:59:59", tz="UTC")
    rep = vpp.compare_roots(full, full, later)
    assert rep["identical"] and rep["checked"]["bytes"] == rep["player_partitions"] > 0 and rep["checked"]["rows"] == 0
    rep = vpp.compare_roots(full, full, later, all_rows=True)
    assert rep["identical"] and rep["checked"]["rows"] == rep["player_partitions"]


def test_verify_prefix_reports_each_kind(public: dict, tmp_path: Path) -> None:
    full = public["base"] / "canonical"
    player = _writable_copy(full, tmp_path / "player")
    lockbox = _writable_copy(full, tmp_path / "lockbox")
    vix = next(player.glob("index_daily/instrument=VIX/year=2020/*.parquet"))
    t = pq.read_table(vix)
    pq.write_table(t.set_column(t.schema.get_field_index("close"), "close", pa.array([99.0] * t.num_rows)), vix, **ing.PARQUET_KW)
    gone = next(player.glob("futures_daily/instrument=VX.c.0/year=2020/*.parquet"))
    shutil.rmtree(gone.parent.parent)
    extra_in_lockbox = next(lockbox.glob("bars_1m/instrument=SPX/year=2020/*.parquet"))
    shutil.rmtree(next(player.glob("bars_1m/instrument=SPX")))
    stray = player / "bars_1m" / "instrument=SPX" / "year=2030" / "part-000000.parquet"
    stray.parent.mkdir(parents=True)
    shutil.copy(extra_in_lockbox, stray)
    # cutoff year 2020: row comparison; a later year: byte comparison. Same differences, different kinds.
    rep = vpp.compare_roots(player, lockbox, EARLIER)
    kinds = {d["file"]: d["kind"] for d in rep["details"]}
    assert not rep["identical"]
    assert kinds[vix.relative_to(player).as_posix()] == "rows_differ"
    assert kinds[gone.relative_to(player).as_posix()] == "missing_in_player"
    assert kinds[extra_in_lockbox.relative_to(lockbox).as_posix()] == "missing_in_player"
    assert kinds[stray.relative_to(player).as_posix()] == "player_after_cutoff"
    rep2 = vpp.compare_roots(player, lockbox, pd.Timestamp("2021-06-30T23:59:59", tz="UTC"))
    kinds2 = {d["file"]: d["kind"] for d in rep2["details"]}
    assert kinds2[vix.relative_to(player).as_posix()] == "bytes_differ"
    # a partition the lockbox lacks
    shutil.rmtree(next(lockbox.glob("index_daily/instrument=VIX")))
    rep3 = vpp.compare_roots(player, lockbox, EARLIER)
    assert {d["kind"] for d in rep3["details"] if "instrument=VIX" in d["file"]} == {"missing_in_lockbox"}
    # a lockbox-only partition whose rows are all after the cutoff is not a difference
    rep4 = vpp.compare_roots(player, lockbox, pd.Timestamp("2020-11-16T23:59:59", tz="UTC"))   # SPX bars start 11-17
    assert not any(d["file"].startswith("bars_1m/instrument=SPX") and d["kind"] == "missing_in_player" for d in rep4["details"])


def test_verify_prefix_cli(public: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    full = public["base"] / "canonical"
    assert vpp.main(["--player", str(full), "--lockbox", str(full), "--cutoff", "2021-06-30", "--json", str(tmp_path / "r.json")]) == 0
    import json
    rep = json.loads((tmp_path / "r.json").read_text())
    assert rep["identical"] and rep["details"] == []
    player = _writable_copy(full, tmp_path / "player")
    shutil.rmtree(next(player.glob("index_daily/instrument=VIX")))
    assert vpp.main(["--player", str(player), "--lockbox", str(full), "--cutoff", "2020-11-17"]) == 1
    assert "missing_in_player" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        vpp.main(["--player", str(full), "--lockbox", str(full), "--cutoff", "2020/11/17"])
