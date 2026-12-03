"""Fixtures: a fake data root (two small manifests + recon + a tiny quarantine parquet) and a TestClient app.

Manifest-dependent tests use the fake data root (fast, deterministic); knowledge / gates / configs / engine tests read
the real repo files (they are fixtures already). The real ledger is used only where it exists.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from dashboard.api.main import create_app
from dashboard.api.settings import MAIN_CHECKOUT, REPO_DEFAULT, Settings

SID_A = "a" * 64
SID_B = "b" * 64


def manifest(sid: str, created: str, eod_insts: list[str], extra_file: bool) -> dict:
    files = {
        "index_daily/instrument=VIX/year=2019/part-000000.parquet": "1" * 64,
        "index_daily/instrument=VIX/year=2020/part-000000.parquet": "2" * 64,
        "index_daily/instrument=VVIX/year=2020/part-000000.parquet": "3" * 64,
        "options_eod/series=SPX.2020-03/year=2020/part-000000.parquet": "4" * 64,
    }
    if extra_file:
        files["index_daily/instrument=SKEW/year=2020/part-000000.parquet"] = "5" * 64
    idx = {"VIX": 500, "VVIX": 250, **({"SKEW": 250} if extra_file else {})}
    return {
        "snapshot_id": sid, "created_at": created, "recorded_at": created, "code_sha": "c" * 64, "git_head": "d" * 40,
        "code_dirty": False, "cutoff_utc": "2025-06-30 23:59:59+00:00", "cutoff_used": "2025-06-30 23:59:59+00:00",
        "build_mode": "public", "rows_dropped_after_cutoff": {}, "far_future": "2200-01-01T00:00:00+00:00",
        "retention": {"pinned": False, "referenced_by": []},
        "quarantine": {"file": "../quarantine/quarantine.parquet", "rows": 3, "rows_excluded_from_canonical": 3,
                       "rows_salvaged_as_no_trade": 0,
                       "by_source": {"cboe.vix_history": {"low_above_open_close": 2},
                                     "databento.opra.spx_cbbo_1m": {"empty_book": 1}}, "rule": "..."},
        "explained_gaps": [
            {"instrument": "ES.F.2010-09-17", "date": "2010-07-05", "kind": "nyse_holiday_no_rth", "reason": "NYSE closed",
             "source": "NYSE calendar", "booked_to_trade_date": "2010-07-05", "notes": "day-level"},
            {"instrument": "VX.F.2013-02-13", "date": "2013-02-13", "kind": "placeholder_settle", "reason": "Cboe placeholder",
             "source": "Cboe", "booked_to_trade_date": None, "notes": None},
        ],
        "files": files,
        "tables": {
            "index_daily": {"rows": sum(idx.values()), "instruments": sorted(idx), "rows_by_instrument": idx, "files": len(idx) + 1},
            "options_eod": {"rows": 2 * len(eod_insts), "instruments": eod_insts,
                            "rows_by_instrument": {i: 2 for i in eod_insts}, "files": 1, "partitioning": "series",
                            "series": ["SPX.2020-03"]},
        },
        "sources": {
            "cboe.vix_history": {"kind": "ASSUMED", "table": "index_daily", "rows": 500, "raw_files": "cboe/VIX_History*.csv",
                                 "note": "close 16:15 ET + 15 min",
                                 "delay_seconds": {"min": 73800.0, "p50": 73800.0, "p90": 77400.0, "p99": 77400.0, "max": 77400.0},
                                 "assumed_delay_seconds": 73800.0},
            "databento.xcbf.vx_statistics": {"kind": "REAL", "table": "futures_stats", "rows": 10, "raw_files": "x",
                                             "note": "ts_recv", "delay_seconds": {"min": 0.0, "p50": 0.1, "p90": 1.0,
                                                                                  "p99": 209.0, "max": 3599.0}},
        },
        "raw_files": {"cboe/VIX_History.csv": "e" * 64},
    }


@pytest.fixture()
def data_root(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    (root / "canonical").mkdir(parents=True)
    snaps = root / "snapshots"
    snaps.mkdir()
    eod = ["SPXO.SPX.2020-03-20.C.3000", "SPXO.SPX.2020-03-20.P.2500"]
    (snaps / f"{SID_A}.json").write_text(json.dumps(manifest(SID_A, "2026-11-01T00:00:00+00:00", eod[:1], False), indent=1))
    (snaps / f"{SID_B}.json").write_text(json.dumps(manifest(SID_B, "2026-11-02T00:00:00+00:00", eod, True), indent=1))
    (snaps / f"{SID_B}.recon.json").write_text(json.dumps({"snapshot_id": SID_B, "pairs": [{"instrument": "ES.c.0"}],
                                                           "threshold": {}, "breaks": [], "unexplained": [],
                                                           "silently_accepted": 0, "informational": {}}))
    q = root / "quarantine"
    q.mkdir()
    ts = pa.array([1_000_000, 2_000_000, 3_000_000], type=pa.timestamp("us", tz="UTC"))
    tbl = pa.table({
        "instrument_id": ["VIX", "VIX", "SPXO.SPX.2020-03-20.C.3000"], "event_time": ts, "available_ts": ts,
        "valid_from": ts, "valid_to": ts, "knowledge_from": ts, "knowledge_to": ts,
        "source": ["cboe.vix_history", "cboe.vix_history", "databento.opra.spx_cbbo_1m"],
        "source_seq": pa.array([1, 2, 3], type=pa.int64()), "table": ["index_daily", "index_daily", "options_quotes_1m"],
        "open": [10.0, 11.0, None], "high": [9.0, 10.0, None], "low": [8.0, 9.0, None], "close": [9.5, 9.0, None],
        "settle": pa.nulls(3, pa.float64()), "volume": pa.nulls(3, pa.float64()),
        "reason": ["low_above_open_close", "low_above_open_close", "empty_book"], "salvaged": [False, False, False],
        "raw_row_ref": ["cboe/VIX.csv#row=1", "cboe/VIX.csv#row=2", "x#row=3"], "bid": [None, None, None],
        "ask": [None, None, None],
    })
    pq.write_table(tbl, q / "quarantine.parquet")
    return root


@pytest.fixture()
def raw_root(tmp_path: Path) -> Path:
    r = tmp_path / "raw"
    r.mkdir()
    (r / "CUTOFF.json").write_text(json.dumps({"cutoff_utc": "2025-06-30 23:59:59+00:00", "generated_at": "2026-11-10",
                                               "sources": {"cboe/VIX.csv": {"sha256_full": "f" * 64, "rows_kept": 5,
                                                                            "rows_dropped": 1, "public_file": "cboe/VIX.csv"}},
                                               "notes": ["n1"]}))
    (r / "SHA256SUMS").write_text("a  x\nb  y\n")
    return r


def ledger_lines(n_notes: int = 3) -> list[dict]:
    from dashboard.api.adapters.ledger import GENESIS_PREV, record_hash

    recs, prev = [], GENESIS_PREV
    for i in range(n_notes + 1):
        r = {"seq": i, "ts": f"2026-11-10T00:00:0{i}+00:00", "kind": "genesis" if i == 0 else "note", "trial_id": "",
             "family": "" if i == 0 else "F3", "payload": {"note": f"n{i}"}, "prev_hash": prev}
        r["hash"] = record_hash(prev, r)
        prev = r["hash"]
        recs.append(r)
    return recs


@pytest.fixture()
def ledger_file(tmp_path: Path) -> Path:
    p = tmp_path / "TRIAL_LEDGER.jsonl"
    p.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in ledger_lines()))
    return p


STUB_ENGINE = r"""
import json, sys, pathlib
import pandas as pd
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
print("stub engine running", sys.argv[2:], flush=True)
if "--fail" in sys.argv: sys.exit(3)
idx = pd.DatetimeIndex(pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]).tz_localize("UTC"), name="date")
pd.Series([100.0, -50.0, 25.0, -200.0], index=idx, name="pnl").to_frame().to_parquet(out / "pnl_daily.parquet")
pd.DataFrame({"order_id": [1, 2], "ts": idx[:2], "instrument": ["ES.c.0"] * 2, "side": ["BUY", "SELL"], "qty": [1, 1],
              "price": [4000.0, 4001.0], "half_spread": [6.25, 6.25], "impact": [1.0, 1.0], "fees": [2.0, 2.0]}).to_parquet(out / "fills.parquet")
for n in ("orders", "positions", "settlements"):
    pd.DataFrame({"instrument": ["ES.c.0"], "x": [1]}).to_parquet(out / f"{n}.parquet")
(out / "summary.json").write_text(json.dumps({"digest": "d", "config_hash": "h", "snapshot_id": "s", "seed": 1,
    "engine_version": "1.3.0", "timing": {"wall_seconds": 0.1},
    "stats": {"net_pnl": -125.0, "gross_pnl": -106.5, "costs_paid": 18.5, "fees": 4.0, "turnover": 8001.0, "n_fills": 2,
              "n_orders": 2, "n_rejected": 0, "n_bars": 4, "pnl_by_instrument": {"ES.c.0": -125.0},
              "costs_by_instrument": {"ES.c.0": 18.5}, "final_positions": {}}}))
"""


@pytest.fixture()
def settings(tmp_path: Path, data_root: Path, raw_root: Path, ledger_file: Path) -> Settings:
    stub = tmp_path / "stub_engine.py"
    stub.write_text(STUB_ENGINE)
    return Settings(repo=REPO_DEFAULT, data_root=data_root, ledger_path=ledger_file, raw_root=raw_root,
                    var=tmp_path / "var", store_cache_mb=64,
                    run_argv_override=(sys.executable, str(stub), "{out}", "{strategy}", "{config}", "{seed}"))


@pytest.fixture()
def client(settings: Settings):
    app = create_app(settings)
    with TestClient(app) as c:
        assert app.state.svc.manifests.wait(30), app.state.svc.manifests.error
        yield c


REAL_DATA = MAIN_CHECKOUT / "data" / "canonical" / "index_daily"
REAL_LEDGER = MAIN_CHECKOUT / "TRIAL_LEDGER.jsonl"
