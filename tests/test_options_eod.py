"""INFRA-A-000013: ``options_eod`` + ``rates_daily`` (historicaldata.net free EOD option sample, 2022 H2) behind
``Store.as_of``.

Unit level: the vendor contract parser (SPX vs SPXW root, decimal strikes, malformed symbols), instrument ids
(identical to options_daily for SPX/SPXW, ``OPT.`` for equity roots), the series key, the quarantine rule, the
vendor-manifest check (sha256 / bytes / rows / complete set / header) and the per-directory SHA256SUMS fallback.
Synthetic build: tests/test_ingest_synthetic.py::test_options_eod_synthetic. Workspace layer (skipped when absent):
manifest counts, quarantine counts, point in time at +86,401 s, ids shared with options_daily, rates, the
informational A10 comparison in the recon report.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data.schema import option_eod_series, partition_key
from src.data.store import Store
from src.etl import ingest as ing
from tests.test_ingest_synthetic import EOD_DAYS, make_eod

TABLE = ing.EOD_TABLE


# ---------------------------------------------------------------- parser, ids, series
@pytest.mark.parametrize("sym,want", [
    ("SPX221216P03800000", ("SPX", dt.date(2022, 12, 16), "P", 3_800_000)),
    ("SPXW221230C04005000", ("SPXW", dt.date(2022, 12, 30), "C", 4_005_000)),
    ("KO220715P00047500", ("KO", dt.date(2022, 7, 15), "P", 47_500)),
    ("TSLA220826C00283330", ("TSLA", dt.date(2022, 8, 26), "C", 283_330)),
    ("SPY221021C00012345", ("SPY", dt.date(2022, 10, 21), "C", 12_345)),
])
def test_parse_eod_contract(sym: str, want: tuple) -> None:
    assert ing.parse_eod_contract(sym) == want


@pytest.mark.parametrize("bad", ["", "SPX", "SPX20121", "spx221216P03800000", "SPX221216X03800000", "SPX 221216P03800000",
                                 "SPX221316P03800000", "SPX221232P03800000", "TOOLONG221216P03800000", "SPX221216P0380000"])
def test_parse_eod_contract_refuses_malformed(bad: str) -> None:
    with pytest.raises(ValueError):
        ing.parse_eod_contract(bad)


def test_instrument_ids_match_options_daily_and_prefix_equities() -> None:
    for sym, osi in (("SPX221216P03800000", "SPX   221216P03800000"), ("SPXW221230C04002500", "SPXW  221230C04002500")):
        assert ing.eod_instrument_id(*ing.parse_eod_contract(sym)) == ing.osi_to_instrument_id(osi)
    assert ing.eod_instrument_id(*ing.parse_eod_contract("SPXW221230C04002500")) == "SPXO.SPXW.2022-12-30.C.4002.5"
    assert ing.eod_instrument_id(*ing.parse_eod_contract("KO220715P00047500")) == "OPT.KO.2022-07-15.P.47.5"
    assert ing.eod_instrument_id(*ing.parse_eod_contract("TSLA220826C00283330")) == "OPT.TSLA.2022-08-26.C.283.33"
    assert option_eod_series("SPXO.SPXW.2022-12-30.C.4002.5") == "SPXW.2022-12"
    assert option_eod_series("OPT.SPY.2023-01-20.P.380") == "SPY.2023-01"
    assert partition_key(TABLE, "OPT.KO.2022-07-15.P.47.5") == ("series", "KO.2022-07")
    for bad in ("OPT.SPX.2022-12-16.P.3800", "OPT.SPXW.2022-12-30.C.4000", "SPY.2022-12-16.P.380", "OPT.SPY.2022-12.P.1"):
        with pytest.raises(ValueError):   # SPX roots never carry the OPT. prefix
            option_eod_series(bad)


def test_eod_reasons_first_match_wins() -> None:
    nan = np.nan
    rows = [  # bid, bid_size, ask, ask_size, oi, open, high, low, close, volume, expected
        (1.0, 1, 1.1, 1, 0, nan, nan, nan, nan, 0, None),
        (nan, nan, 1.1, 2, 0, nan, nan, nan, nan, 0, None),            # one-sided quote is legitimate
        (0.0, 1, 1.1, 1, 0, nan, nan, nan, nan, 0, "nonpositive_bid"),
        (0.5, 1, 0.0, 1, 0, nan, nan, nan, nan, 0, "nonpositive_ask"),
        (1.2, 1, 1.1, 1, 0, nan, nan, nan, nan, 0, "crossed_quote"),
        (1.0, 0, 1.1, 1, 0, nan, nan, nan, nan, 0, "bad_size"),
        (nan, 3, 1.1, 1, 0, nan, nan, nan, nan, 0, "bad_size"),          # size without its price
        (1.0, 1, 1.1, 1, -1, nan, nan, nan, nan, 0, "negative_open_interest"),
        (1.0, 1, 1.1, 1, 0, nan, nan, nan, 2.0, 3, "partial_null_ohlc"),
        (1.0, 1, 1.1, 1, 0, nan, nan, nan, nan, 3, "null_ohlc_with_volume"),
        (1.0, 1, 1.1, 1, 0, 1.0, 1.2, 0.9, 1.0, 3, None),
    ]
    cols = ["bid", "bid_size", "ask", "ask_size", "open_interest", "open", "high", "low", "close", "volume"]
    d = pd.DataFrame([r[:-1] for r in rows], columns=cols)
    n = len(d)
    got = ing.eod_reasons(d, np.ones(n, bool), np.zeros(n, bool))
    assert got.tolist() == [r[-1] for r in rows]
    unp, mis = np.zeros(n, bool), np.zeros(n, bool)
    unp[4], mis[4], mis[0] = True, True, True
    got = ing.eod_reasons(d, ~unp, mis)
    assert got[4] == "unparsable_contract" and got[0] == "contract_field_mismatch"


# ---------------------------------------------------------------- vendor manifest + checksum lists
@pytest.fixture()
def eod_raw(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    make_eod(raw)
    return raw


def _rewrite_manifest(raw: Path, fn) -> None:
    p = raw / ing.EOD_DIR / "manifest.json"
    m = json.loads(p.read_text())
    fn(m)
    p.write_text(json.dumps(m))


def test_vendor_manifest_ok(eod_raw: Path) -> None:
    man, files = ing.eod_vendor_manifest(eod_raw)
    assert [f.name for f in files] == [f"{d}_options.csv" for d in sorted(EOD_DAYS)] and man["trading_days_present"] == 2


def test_vendor_manifest_refuses_tampered_file(eod_raw: Path) -> None:
    f = eod_raw / ing.EOD_DIR / "2020-11-17_options.csv"
    body = f.read_bytes()
    f.write_bytes(body.replace(b"29.5", b"29.6"))       # same size, other bytes
    with pytest.raises(ValueError, match="sha256 mismatch"):
        ing.eod_vendor_manifest(eod_raw)
    f.write_bytes(body + b"\n")
    with pytest.raises(ValueError, match="bytes"):
        ing.eod_vendor_manifest(eod_raw)


def test_vendor_manifest_requires_complete_set(eod_raw: Path) -> None:
    d = eod_raw / ing.EOD_DIR
    (d / "2020-11-19_options.csv").write_text("x\n")
    with pytest.raises(ValueError, match="file set differs"):
        ing.eod_vendor_manifest(eod_raw)
    (d / "2020-11-19_options.csv").unlink()
    (d / "2020-11-18_options.csv").unlink()
    with pytest.raises(ValueError, match="file set differs"):
        ing.eod_vendor_manifest(eod_raw)


def test_build_refuses_row_count_and_header(eod_raw: Path, tmp_path: Path) -> None:
    _rewrite_manifest(eod_raw, lambda m: m["files"][0].update(rows=m["files"][0]["rows"] + 1))
    with pytest.raises(ValueError, match="rows, manifest.json says"):
        ing.build_options_eod(eod_raw, tmp_path / "b1", [])
    f = eod_raw / ing.EOD_DIR / "2020-11-18_options.csv"
    body = f.read_text().replace("contract,underlying", "contract,underlyng", 1)
    f.write_text(body)
    with pytest.raises(ValueError, match="header"):
        ing.read_eod_day(f)


def test_build_absent_directory_is_a_noop(tmp_path: Path) -> None:
    assert ing.build_options_eod(tmp_path, tmp_path / "b", []) == 0
    assert ing.READER_NOTES[ing.EOD_SOURCE] == {"present": False}


def test_verify_raw_directory_sums_fallback(eod_raw: Path) -> None:
    (eod_raw / "SHA256SUMS").write_text("")             # the root list does not know the directory
    used = ing.verify_raw(eod_raw)
    assert f"{ing.EOD_DIR}/manifest.json" in used and f"{ing.EOD_DIR}/2020-11-17_options.csv" in used
    assert ing.raw_sums_list(eod_raw, f"{ing.EOD_DIR}/manifest.json") == "historicaldata_net/SHA256SUMS"
    sums = eod_raw / "historicaldata_net" / "SHA256SUMS"
    good = sums.read_text()
    rel = f"{ing.EOD_DIR}/2020-11-18_options.csv"
    sums.write_text(good.replace(hashlib.sha256((eod_raw / rel).read_bytes()).hexdigest(), "0" * 64))
    with pytest.raises(ValueError, match="sha256 mismatch"):
        ing.verify_raw(eod_raw)
    sums.write_text(good)
    (eod_raw / "SHA256SUMS").write_text(f"{'1' * 64}  {rel}\n")      # both lists name it and disagree
    with pytest.raises(ValueError, match="disagree"):
        ing.verify_raw(eod_raw)
    sums.write_text("")                                  # listed nowhere
    (eod_raw / "SHA256SUMS").write_text("")
    with pytest.raises(ValueError, match="not listed"):
        ing.verify_raw(eod_raw)


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    if not (canonical_root / TABLE).is_dir():
        pytest.skip("no options_eod table in this canonical layer")
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    m = max(ms, key=lambda x: x["created_at"])
    if ing.EOD_SOURCE not in m["sources"]:
        pytest.skip("newest manifest predates options_eod")
    return m


ROOT_ROWS = {"KO": 101_040, "SPX": 822_399, "SPXW": 1_620_552, "SPY": 1_085_429, "TSLA": 625_258}


def test_manifest_counts(manifest: dict) -> None:
    src = manifest["sources"][ing.EOD_SOURCE]
    r = src["reader"]
    assert src["kind"] == "ASSUMED" and src["delay_seconds"]["min"] == src["delay_seconds"]["max"] == 86_401
    assert r["files"] == 127 and r["rows_raw"] == 4_294_301 and r["rows_kept"] == sum(ROOT_ROWS.values()) == 4_254_678
    assert r["rows_quarantined"] == 39_623
    assert r["rows_quarantined_by_reason"] == {"null_ohlc_with_volume": 27_245, "partial_null_ohlc": 12_378}
    assert {k: v["rows"] for k, v in r["roots"].items()} == ROOT_ROWS
    assert r["roots"]["SPXW"]["settlement_time"] == {"PM": ROOT_ROWS["SPXW"]} and r["roots"]["SPXW"]["style"] == {"E": ROOT_ROWS["SPXW"]}
    assert r["roots"]["SPX"]["settlement_time"] == {"AM": ROOT_ROWS["SPX"]}
    assert r["roots"]["SPXW"]["sessions"] == 127 and r["roots"]["SPXW"]["expiries"] == 163
    assert all(v == 0 for v in r["vendor_invariant_violations_kept_rows"].values())
    assert manifest["quarantine"]["by_source"][ing.EOD_SOURCE] == r["rows_quarantined_by_reason"]
    t = manifest["tables"][TABLE]
    # INFRA-A-000014: the table also holds optionsdx.options_eod rows (roots SPX/SPXW/VIX/VIXW); this source's own count
    assert src["rows"] == 4_254_678 and t["partitioning"] == "series"
    odx = manifest["sources"].get(ing.ODX_SOURCE, {}).get("rows", 0)
    assert t["rows"] == 4_254_678 + odx
    assert set(ROOT_ROWS) <= {k.split(".")[0] for k in t["series"]} <= set(ROOT_ROWS) | {"VIX", "VIXW"}
    raw_files = manifest["raw_files"]
    assert sum(k.startswith(ing.EOD_DIR) and k.endswith("_options.csv") for k in raw_files) == 127
    assert f"{ing.EOD_DIR}/manifest.json" in raw_files and not any(k.endswith("verify.py") for k in raw_files)
    rates = manifest["sources"][ing.RATES_SOURCE]
    assert rates["rows"] == 889 and rates["reader"]["null_tenors_skipped"] == 0
    # INFRA-A-000015: rates_daily also holds the FRED / Treasury rows (disjoint instrument ids)
    others = sum(manifest["sources"].get(x, {}).get("rows", 0) for x in (ing.FRED_SOURCE, ing.PAR_SOURCE, ing.BILL_SOURCE))
    assert manifest["tables"][ing.RATES_TABLE]["rows"] == 889 + others


def test_point_in_time_and_shared_ids(store: Store, manifest: dict) -> None:
    ids = store.instruments(TABLE)
    assert all(i.startswith(("SPXO.SPX.", "SPXO.SPXW.", "OPT.", "VIXO.VIX.", "VIXO.VIXW.")) for i in ids)
    shared = sorted(set(i for i in ids if i.startswith("SPXO.SPX.")) & set(store.instruments("options_daily")))
    assert len(shared) > 5_000
    cid = "SPXO.SPX.2022-12-16.P.3800"
    assert cid in shared
    e = store.as_of("2199-01-01T00:00:00Z", cid, None, table=TABLE)
    e = e[e["source"] == ing.EOD_SOURCE].reset_index(drop=True)   # INFRA-A-000014: OptionsDX rows share the id
    assert not e["root_inferred"].any()
    d = store.as_of("2199-01-01T00:00:00Z", cid, ["close"], table="options_daily")
    assert len(e) > 100 and len(d) > 50 and (e["option_root"] == "SPX").all() and (e["settlement_time"] == "AM").all()
    assert ((e["available_ts"] - e["event_time"]) == pd.Timedelta(seconds=86_401)).all()
    row = e.iloc[len(e) // 2]
    assert row["event_time"] not in set(store.as_of(row["available_ts"] - pd.Timedelta(microseconds=1), cid, [], table=TABLE)["event_time"])
    assert row["event_time"] in set(store.as_of(row["available_ts"], cid, [], table=TABLE)["event_time"])
    assert (e["days_to_expiry"] == [(dt.date(2022, 12, 16) - t.date()).days for t in e["event_time"]]).all()
    w = store.as_of("2022-12-31T00:00:01Z", "SPXO.SPXW.2022-12-30.P.3800", None, table=TABLE)
    assert len(w) and (w["settlement_time"] == "PM").all() and w["days_to_expiry"].iloc[-1] == 0


def test_rates_daily(store: Store, manifest: dict) -> None:
    ids = store.instruments(ing.RATES_TABLE)
    hdn = sorted(f"RATES.USD.{t}" for t, _ in ing.RATE_TENORS)
    assert set(hdn) <= set(ids)   # INFRA-A-000015 adds RATES.USD.<CMT|PAR|TBILL|BILL>.* / SOFR / EFFR / DFF
    r = store.as_of("2199-01-01T00:00:00Z", "RATES.USD.3M", None, table=ing.RATES_TABLE)
    assert len(r) == 127 and (r["tenor_years"] == 0.25).all() and r["rate_pct"].between(0, 10).all()
    assert (r["source"] == ing.RATES_SOURCE).all() and r["basis"].isna().all()
    cf = r[r["carried_forward_from"].notna()]
    assert [str(x) for x in cf["carried_forward_from"]] == ["2022-10-07", "2022-11-10"]


def test_recon_informational(canonical_root: Path, manifest: dict) -> None:
    rp = canonical_root.parent / "snapshots" / f"{manifest['snapshot_id']}.recon.json"
    rep = json.loads(rp.read_text())
    o = rep["informational"]["options_daily_vs_options_eod"]
    assert o["gate"] is False and o["window"] == ["2022-07-01", "2022-12-30"]
    assert o["both_traded"] > 200_000 and 0.9 < o["close_exact_rate"] <= o["close_within_1_tick_rate"] < 1.0
    assert 0.85 < o["volume_match_rate"] < 1.0
    assert not any(b.get("instrument", "").startswith("SPXO") for b in rep["breaks"])   # never a gate break
