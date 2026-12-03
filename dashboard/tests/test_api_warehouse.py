"""Warehouse / ETL / overview endpoints against the fake manifest fixture (+ the real Store where it exists)."""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from dashboard.api.main import create_app
from dashboard.tests.conftest import REAL_DATA, SID_A, SID_B


def test_manifest_503_until_ready(settings):
    app = create_app(settings.with_(background_manifest=False))
    with TestClient(app) as c:
        r = c.get("/api/data/tables")
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "manifest_not_ready"
        assert c.get("/api/health").json()["manifest_ready"] is False
        app.state.svc.manifests.load()
        assert c.get("/api/data/tables").status_code == 200


def test_tables_newest_manifest(client):
    r = client.get("/api/data/tables")
    assert r.status_code == 200
    by = {t["name"]: t for t in r.json()}
    assert set(by) == {"index_daily", "options_eod"}
    t = by["index_daily"]
    assert t["rows"] == 1000 and t["instruments"] == 3 and t["partitioning"] == "instrument"   # newest = SID_B
    assert [c["name"] for c in t["contract_columns"]][:2] == ["instrument_id", "event_time"]
    assert {"close", "event"} <= {c["name"] for c in t["value_columns"]}
    assert t["sources"] == ["cboe.vix_history"]
    assert by["options_eod"]["partitioning"] == "series" and by["options_eod"]["series"] == ["SPX.2020-03"]


def test_table_detail_delay_and_unknown(client):
    d = client.get("/api/data/tables/index_daily").json()
    assert "knowledge_from <= T" in d["pit_rule"]
    assert d["delay"] == [{"source": "cboe.vix_history", "kind": "ASSUMED",
                           "seconds": {"min": 73800.0, "p50": 73800.0, "p90": 77400.0, "p99": 77400.0, "max": 77400.0},
                           "assumed_delay_seconds": 73800.0}]
    r = client.get("/api/data/tables/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_table"


def test_instruments_paging_and_search(client):
    r = client.get("/api/data/tables/index_daily/instruments", params={"limit": 2}).json()
    assert r["total"] == 3 and [i["instrument_id"] for i in r["items"]] == ["SKEW", "VIX"]
    r = client.get("/api/data/tables/index_daily/instruments", params={"q": "vix"}).json()
    assert [i["instrument_id"] for i in r["items"]] == ["VIX", "VVIX"] and r["items"][0]["rows"] == 500


def test_coverage_from_manifest_files(client):
    r = client.get("/api/data/tables/index_daily/coverage", params={"instrument": "VIX"}).json()
    assert r["instrument_id"] == "VIX"
    assert [(y["year"], y["files"]) for y in r["years"]] == [(2019, 1), (2020, 1)]
    r = client.get("/api/data/tables/options_eod/coverage", params={"instrument": "SPXO.SPX.2020-03-20.P.2500"}).json()
    assert [(y["year"], y["files"]) for y in r["years"]] == [(2020, 1)]   # series partition SPX.2020-03
    assert client.get("/api/data/tables/index_daily/coverage", params={"instrument": "XX"}).status_code == 404


def test_as_of_limits_and_manifest_instruments(client):
    r = client.post("/api/data/tables/index_daily/as_of", json={"as_of": "2020-01-01", "instruments": ["NOPE"]})
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_instrument"
    r = client.post("/api/data/tables/index_daily/as_of", json={"as_of": "2020-01-01", "instruments": [f"I{i}" for i in range(21)]})
    assert r.status_code == 422
    r = client.post("/api/data/tables/index_daily/as_of", json={"as_of": "2020-01-01", "instruments": ["VIX"], "limit": 5001})
    assert r.status_code == 422


@pytest.mark.skipif(not REAL_DATA.is_dir(), reason="no real canonical layer on this machine")
def test_as_of_through_real_store(settings):
    """The real canonical layer (main checkout) through Store.as_of: VIX closes visible at 2020-03-17 00:00 UTC."""
    from dashboard.api.settings import MAIN_CHECKOUT

    s = settings.with_(data_root=MAIN_CHECKOUT / "data")
    app = create_app(s)
    with TestClient(app) as c:
        assert app.state.svc.manifests.wait(60)
        r = c.post("/api/data/tables/index_daily/as_of",
                   json={"as_of": "2020-03-17T00:00:00Z", "instruments": ["VIX"], "fields": ["close"], "limit": 3})
        assert r.status_code == 200, r.text
        d = r.json()
        assert [x["name"] for x in d["columns"]][-1] == "close" and d["truncated"] is True and len(d["rows"]) == 3
        assert all(row[1] <= "2020-03-17" and row[2] <= "2020-03-17T00:00:00+00:00" for row in d["rows"])  # PIT
        assert d["rows"][-1][1].startswith("2020-03-16")
        r = c.post("/api/data/tables/index_daily/as_of", json={"as_of": "2020-03-17", "instruments": ["VIX"],
                                                               "fields": ["nope"]})
        assert r.status_code == 400


def test_sources_snapshots_diff(client):
    src = {s["name"]: s for s in client.get("/api/data/sources").json()}
    assert src["databento.xcbf.vx_statistics"]["kind"] == "REAL" and src["cboe.vix_history"]["assumed_delay_seconds"] == 73800.0
    snaps = client.get("/api/data/snapshots").json()
    assert [s["snapshot_id"] for s in snaps] == [SID_A, SID_B]   # oldest first
    assert snaps[1]["rows_by_table"]["index_daily"] == 1000 and snaps[1]["files"] == 5
    d = client.get(f"/api/data/snapshots/{SID_B}").json()
    assert d["quarantine"]["rows"] == 3 and d["explained_gaps"] == 2 and "cboe.vix_history" in d["sources"]
    diff = client.get("/api/data/snapshots/diff", params={"a": SID_A, "b": SID_B}).json()
    by = {t["name"]: t for t in diff["tables"]}
    assert by["index_daily"]["instruments_added"] == 1 and by["options_eod"]["instruments_added"] == 1
    assert diff["files_changed"] == 1
    assert client.get("/api/data/snapshots/" + "0" * 64).status_code == 404
    assert client.get("/api/data/snapshots/../../etc").status_code == 404


def test_raw(client):
    r = client.get("/api/data/raw").json()
    assert r["sha256sums_lines"] == 2 and r["sources"][0]["rows_dropped"] == 1 and r["cutoff_utc"].startswith("2025-06-30")


def test_etl_endpoints(client):
    p = client.get("/api/etl/pipeline").json()
    ids = [s["id"] for s in p["stages"]]
    assert ids[0] == "lockbox_guard" and "split_quarantine" in ids and "build_manifest" in ids
    assert all(e["from"] in ids and e["to"] in ids for e in p["edges"])
    assert {s["name"]: s["reader"] for s in p["sources"]}["cboe.vix_history"] == "read_vix_daily"
    q = client.get("/api/etl/quarantine/summary").json()
    assert q["rows"] == 3 and {"source": "cboe.vix_history", "reason": "low_above_open_close", "rows": 2} in q["by_source"]
    rules = {(r["table"], r["reason"]): r["text"] for r in q["rules"]}
    assert "empty_book" in rules[("options_quotes_1m", "empty_book")]
    rows = client.get("/api/etl/quarantine/rows", params={"source": "cboe.vix_history", "limit": 1}).json()
    assert rows["total"] == 2 and len(rows["items"]) == 1 and rows["items"][0]["reason"] == "low_above_open_close"
    assert any(c["name"] == "raw_row_ref" for c in rows["columns"])
    g = client.get("/api/etl/gaps", params={"kind": "placeholder_settle"}).json()
    assert g["total"] == 1 and g["items"][0]["instrument"] == "VX.F.2013-02-13"
    assert client.get("/api/etl/recon").json()["snapshot_id"] == SID_B
    b = client.get("/api/etl/builds").json()
    assert any(x["source"] == "gate-log" and x["wall_s"] for x in b)


def test_overview_and_banners(client):
    o = client.get("/api/overview").json()
    assert o["snapshot_id"] == SID_B and o["tables"] == 2 and o["quarantine_rows"] == 3
    assert o["sources"] == {"real": 1, "assumed": 1}
    assert o["ledger"]["chain_ok"] is True and o["ledger"]["head_seq"] == 3
    assert o["hypotheses"]["N"] == 0 and o["hypotheses"]["closed"] >= 29
    assert o["latest_audit"] and set("ABCD") <= set(o["latest_audit"]["components"])
    text = " | ".join(o["banners"])
    assert "UNVALIDATED" in text and "N = 0" in text and "No model has passed Gate 0" in text
    assert "Toy strategies are the only engine runs" in text


def test_health_and_errors(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["snapshot_id"] == SID_B and h["manifest_ready"]
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404 and set(r.json()["error"]) == {"code", "message"}
    assert client.get("/api/openapi.json").json()["info"]["title"].startswith("quant-vol-rsi")
