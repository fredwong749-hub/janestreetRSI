"""INFRA-A-000014: OptionsDX end-of-day option chains (SPX + VIX products, 2010-01 .. 2023-12) in ``options_eod``.

Unit level: the root / expiry inference (``odx_resolve_expiry``, the vendor's last-trading-day labels, holiday weeks,
the 2018-12-05 closure, LEAPS past the session calendar), the monthly calendars against the store's own Cboe lists
(VX.F.* final settlement dates, SPX.SET dates), the month-file reader (header, trimming, blanks), the C/P split
(empty sides, zero quotes, the size string order, sentinel greeks, every quarantine reason, ``source_seq``), the twin /
duplicate rule, the series key of ``VIXO.`` ids, and a synthetic end-to-end build (overlap rule, part files next to
historicaldata.net rows, A6 flat rows). Workspace layer (skipped when absent): manifest counts, point in time,
ids, the A10 overlap reconciliation (size order) and the options_daily sample in the recon report.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from src.data.schema import TABLES, option_eod_series, partition_key
from src.data.store import Store
from src.etl import ingest as ing

D = dt.date
TABLE = ing.EOD_TABLE
HEADER = ", ".join(f"[{c}]" for c in ing.ODX_COLUMNS)


# ---------------------------------------------------------------- root / expiry inference
@pytest.mark.parametrize("prod,label,want", [
    # SPX monthly labelled by its last trading day (Thursday) until 2015 / 2016
    ("spx", D(2010, 2, 18), ("SPX", D(2010, 2, 19), "last_trading_day")),
    ("spx", D(2016, 12, 15), ("SPX", D(2016, 12, 16), "last_trading_day")),
    # Good Friday 2014-04-18: the SPX monthly expires Thursday 04-17; its last trading day is Wednesday 04-16
    ("spx", D(2014, 4, 16), ("SPX", D(2014, 4, 17), "last_trading_day")),
    ("spx", D(2014, 4, 17), ("SPX", D(2014, 4, 17), "expiry")),
    # 2010 Friday weeklies labelled Thursday; a Thursday before Good Friday is itself the expiration
    ("spx", D(2010, 1, 7), ("SPXW", D(2010, 1, 8), "last_trading_day")),
    ("spx", D(2010, 4, 1), ("SPXW", D(2010, 4, 1), "expiry")),
    # third Friday: SPX (the ambiguous AM / PM date is assigned SPX)
    ("spx", D(2016, 12, 16), ("SPX", D(2016, 12, 16), "expiry")),
    ("spx", D(2022, 12, 16), ("SPX", D(2022, 12, 16), "expiry")),
    # genuine SPXW weekdays once listed: Wed (2016-02-23), Mon (2016-08-15), Tue (2022-04-18), Thu (2022-05-11)
    ("spx", D(2016, 3, 2), ("SPXW", D(2016, 3, 2), "expiry")),
    ("spx", D(2019, 4, 17), ("SPXW", D(2019, 4, 17), "expiry")),
    ("spx", D(2016, 8, 22), ("SPXW", D(2016, 8, 22), "expiry")),
    ("spx", D(2022, 9, 15), ("SPXW", D(2022, 9, 15), "expiry")),
    ("spx", D(2023, 1, 3), ("SPXW", D(2023, 1, 3), "expiry")),
    # a Tuesday before 2022-04-18 is a last-trading-day label of the Wednesday weekly
    ("spx", D(2019, 1, 22), ("SPXW", D(2019, 1, 23), "last_trading_day")),
    # month-end / quarter-end SPXW on any weekday
    ("spx", D(2010, 3, 31), ("SPXW", D(2010, 3, 31), "expiry")),
    ("spx", D(2013, 9, 30), ("SPXW", D(2013, 9, 30), "expiry")),
    # 2018-12-05 (national day of mourning, market closed): the listed Wednesday keeps its OSI date
    ("spx", D(2018, 12, 5), ("SPXW", D(2018, 12, 5), "expiry")),
    # LEAPS past the session calendar (plain third Friday)
    ("spx", D(2028, 12, 15), ("SPX", D(2028, 12, 15), "expiry")),
    # VIX: monthly Wednesday, labelled Tuesday until 2016 / 2019; holiday-adjusted Tuesday (2014-03-18)
    ("vix", D(2015, 3, 17), ("VIX", D(2015, 3, 18), "last_trading_day")),
    ("vix", D(2015, 3, 18), ("VIX", D(2015, 3, 18), "expiry")),
    ("vix", D(2014, 3, 17), ("VIX", D(2014, 3, 18), "last_trading_day")),
    ("vix", D(2014, 3, 18), ("VIX", D(2014, 3, 18), "expiry")),
    ("vix", D(2018, 1, 9), ("VIXW", D(2018, 1, 10), "last_trading_day")),
    ("vix", D(2018, 1, 10), ("VIXW", D(2018, 1, 10), "expiry")),
    ("vix", D(2023, 6, 21), ("VIX", D(2023, 6, 21), "expiry")),
    # unusable labels
    ("vix", D(2011, 12, 16), (None, None, "unmapped")),
    ("vix", D(2017, 3, 13), (None, None, "unmapped")),
    ("spx", D(2013, 6, 19), (None, None, "unmapped")),   # a 2013 Wednesday that is no expiration and no LTD label
])
def test_resolve_expiry(prod: str, label: dt.date, want: tuple) -> None:
    assert ing.odx_resolve_expiry(prod, label) == want


def test_resolved_expirations_are_listed_weekdays() -> None:
    """Every resolved expiration of 2010-2023 is a Friday, a monthly date, a month end or a listed SPXW weekday."""
    d = D(2010, 1, 1)
    while d <= D(2023, 12, 31):
        for prod in ("spx", "vix"):
            root, exp, kind = ing.odx_resolve_expiry(prod, d)
            if kind == ing.ODX_LABEL_UNMAPPED:
                continue
            assert exp >= d and (exp - d).days <= 6   # a last-trading-day label skips weekends and closures (Sandy 2012)
            if prod == "vix":
                assert exp.weekday() == 2 or ing.odx_is_monthly("vix", exp) or (exp + dt.timedelta(days=1)).weekday() == 2
                assert (root == "VIX") == ing.odx_is_monthly("vix", exp)
            else:
                assert (root == "SPX") == ing.odx_is_monthly("spx", exp)
        d += dt.timedelta(days=1)


def test_vix_monthly_rule_matches_store_vx_contracts(store: Store) -> None:
    """The VIX option monthly expiration = the VX future's final settlement date; checked against the Cboe VX contract
    list the store holds (futures_daily VX.F.<expiry>, 2013-01 .. 2023-12)."""
    vx = sorted(D.fromisoformat(i.split(".")[2]) for i in store.instruments("futures_daily") if i.startswith("VX.F."))
    vx = [d for d in vx if D(2013, 1, 1) <= d <= D(2023, 12, 31)]
    if len(vx) < 100:
        pytest.skip("no Cboe VX contract list in this canonical layer")
    assert vx == [ing.vix_monthly_expiration(d.year, d.month) for d in vx]
    assert {(d.year, d.month) for d in vx} == {(y, m) for y in range(2013, 2024) for m in range(1, 13)}
    assert all(ing.odx_is_monthly("vix", d) for d in vx)


def test_spx_monthly_rule_matches_spx_set_dates(store: Store) -> None:
    s = store.as_of("2199-01-01T00:00:00Z", "SPX.SET", ["event"], table="index_daily")
    days = sorted(t.date() for t, e in zip(s["event_time"], s["event"]) if e == "SPX_SET_MONTHLY" or e == "SPX_SET_QUARTERLY")
    days = [d for d in days if D(2010, 1, 1) <= d <= D(2023, 12, 31)]
    if len(days) < 100:
        pytest.skip("no SPX.SET series in this canonical layer")
    assert days == [ing.spx_monthly_expiration(d.year, d.month) for d in days]


def test_vixo_series_key() -> None:
    assert option_eod_series("VIXO.VIX.2016-05-18.C.20") == "VIX.2016-05"
    assert option_eod_series("VIXO.VIXW.2018-01-10.P.12.5") == "VIXW.2018-01"
    assert partition_key(TABLE, "VIXO.VIX.2016-05-18.C.20") == ("series", "VIX.2016-05")
    for bad in ("VIXO.SPX.2016-05-20.C.2000", "OPT.VIX.2016-05-18.C.20", "OPT.VIXW.2016-05-18.C.20", "VIXO.VIX.2016-05.C.1"):
        with pytest.raises(ValueError):
            option_eod_series(bad)


# ---------------------------------------------------------------- reader and C/P split
def _row(q: str = "2018-12-03", e: str = "2018-12-07", k: str = "2700.000000", und: str = "2790.370000",
         c: tuple = ("1.000000", "", "0.000000", "0.000000", "0.000000", "0.000000", "", "0.000000", "0 x 0", "0.000000", "0.000000"),
         p: tuple = ("5.000000", "0.250000", "-0.300000", "0.001000", "0.400000", "-0.030000", "-0.010000", "0.050000",
                     "12 x 34", "0.900000", "1.100000")) -> str:
    """One vendor line. c / p = (volume, iv, delta, gamma, vega, theta, rho, last, size, bid, ask) in vendor order."""
    cv, civ, cd, cg, cve, cth, crh, cl, cs, cb, ca = c
    pv, piv, pd_, pg, pve, pth, prh, pl, ps, pb, pa_ = p
    cells = ["1543870800", f"{q} 16:00", q, "16.000000", und, e, "1544216400", "4.000000",
             cd, cg, cve, cth, crh, civ, cv, cl, cs, cb, ca, k, pb, pa_, ps, pl, pd_, pg, pve, pth, prh, piv, pv,
             "90.400000", "0.032000"]
    return ", ".join(cells)


def _write(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER + "\n" + "\n".join(lines) + "\n")
    return path


def test_read_month_header_and_blanks(tmp_path: Path) -> None:
    p = _write(tmp_path / "spx_eod_201812.txt", [_row()])
    t = ing.read_odx_month(p)
    assert t.num_rows == 1 and t.column("QUOTE_DATE").to_pylist() == ["2018-12-03"]
    assert t.column("C_IV").to_pylist() == [None] and t.column("P_SIZE").to_pylist() == ["12 x 34"]
    bad = tmp_path / "bad.txt"
    bad.write_text(HEADER.replace("[C_SIZE], [C_BID]", "[C_BID], [C_SIZE]") + "\n" + _row() + "\n")
    with pytest.raises(ValueError, match="header"):
        ing.read_odx_month(bad)


def _split(tmp_path: Path, lines: list[str], prod: str = "spx", ym: int = 201812) -> pd.DataFrame:
    t = ing.read_odx_month(_write(tmp_path / f"{prod}_eod_{ym}.txt", lines))
    f, cnt = ing.odx_side_rows(t, prod, ym, {})
    f.attrs["cnt"] = cnt
    return f


def test_side_split_values_and_empty_side(tmp_path: Path) -> None:
    f = _split(tmp_path, [_row()])
    # the call side has bid = ask = last = 0 -> empty_side, not a row; the put is one row
    assert f.attrs["cnt"]["empty_side_C"] == 1 and f.attrs["cnt"]["empty_side_with_volume_C"] == 1
    assert len(f) == 1 and f["cp_flag"].tolist() == ["P"] and f["reason"].isna().all()
    r = f.iloc[0]
    assert (r["bid"], r["ask"], r["last"], r["bid_size"], r["ask_size"], r["volume"]) == (0.9, 1.1, 0.05, 12, 34, 5)
    assert r["source_seq"] == 201812 * ing.ODX_SEQ_MONTH + 2 * 0 + 1
    assert (r["option_root"], r["expiry_date"], r["label_kind"]) == ("SPXW", D(2018, 12, 7), "expiry")
    tb = ing._odx_out_table(f.reset_index(drop=True), "spx")
    assert tb.schema == TABLES[TABLE].schema
    o = tb.to_pylist()[0]
    assert o["instrument_id"] == "SPXO.SPXW.2018-12-07.P.2700" and o["settlement_time"] == "PM" and o["style"] == "E"
    assert o["open"] == o["high"] == o["low"] == o["close"] == 0.05      # flat close-only row (A6)
    assert o["open_interest"] is None and o["iv_flag"] is None and o["root_inferred"] is True
    assert o["days_to_expiry"] == 4 and o["underlying_close"] == 2790.37
    # vendor theta per day, vega / rho per point -> per year / per 1.00 (ODX_GREEK_SCALE)
    assert (o["iv"], o["delta"], o["gamma"]) == (0.25, -0.3, 0.001)
    assert o["theta"] == pytest.approx(-0.03 * 365) and o["vega"] == pytest.approx(40.0) and o["rho"] == pytest.approx(-1.0)
    assert o["available_ts"] - o["event_time"] == dt.timedelta(seconds=86_401)


def test_zero_bid_is_no_quote_and_greeks_need_iv(tmp_path: Path) -> None:
    # put: bid 0 (no bid, size 0), ask 0.05, last 0, iv blank with the vendor's sentinel greeks
    p = ("", "", "-1.000000", "0.000000", "0.000000", "0.000000", "0.000000", "0.000000", "0 x 154", "0.000000", "0.050000")
    f = _split(tmp_path, [_row(p=p)])
    o = ing._odx_out_table(f.reset_index(drop=True), "spx").to_pylist()[0]
    assert o["bid"] is None and o["bid_size"] is None and o["ask"] == 0.05 and o["ask_size"] == 154
    assert o["close"] is None and o["open"] is None and o["volume"] is None
    assert o["iv"] is None and o["delta"] is None and o["gamma"] is None and o["theta"] is None


@pytest.mark.parametrize("kw,reason", [
    ({"k": "0.000000"}, "nonpositive_strike"),
    ({"e": "2018-11-30"}, "expiry_before_quote"),
    ({"e": "2013-06-19", "q": "2013-06-03"}, "unmapped_expiry"),
    ({"und": "abc"}, "unparsable_row"),
    ({"q": "2022-09-05", "e": "2022-09-09"}, "non_session_quote_date"),   # Labor Day: the vendor repeats the chain
    ({"p": ("", "", "", "", "", "", "", "0.050000", "12 by 34", "0.900000", "1.100000")}, "unparsable_row"),
    ({"p": ("", "", "", "", "", "", "", "-0.050000", "12 x 34", "0.900000", "1.100000")}, "negative_price"),
    ({"p": ("", "", "", "", "", "", "", "0.050000", "-12 x 34", "0.900000", "1.100000")}, "negative_size"),
    ({"p": ("-3.000000", "", "", "", "", "", "", "0.050000", "12 x 34", "0.900000", "1.100000")}, "negative_volume"),
    ({"p": ("", "", "", "", "", "", "", "0.050000", "12 x 34", "1.200000", "1.100000")}, "crossed_quote"),
    ({"p": ("7.000000", "", "", "", "", "", "", "0.000000", "12 x 34", "0.900000", "1.100000")}, "null_last_with_volume"),
])
def test_quarantine_reasons(tmp_path: Path, kw: dict, reason: str) -> None:
    ym = int(kw.get("q", "2018-12-03")[:7].replace("-", ""))
    f = _split(tmp_path, [_row(**kw)], ym=ym)
    assert set(f["reason"]) == {reason}   # an unparsable row cell quarantines both sides (the call side is not empty then)
    assert reason in ing.ODX_QUARANTINE_RULE


def test_quote_date_outside_file_month_refuses(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="outside the file's month"):
        _split(tmp_path, [_row(q="2018-11-30", e="2018-12-07")])


def test_duplicate_chains_keep_the_expiration_label(tmp_path: Path) -> None:
    # 2018-12-03: the 2018-12-21 monthly in two chains (Thursday LTD label and Friday label);
    # 2018-12-18: the 2019-01-23 weekly as a Tuesday label and a Wednesday label -> the expiration-labelled row is kept
    lines = [_row(e="2018-12-20"), _row(e="2018-12-21"), _row(q="2018-12-18", e="2019-01-22"), _row(q="2018-12-18", e="2019-01-23")]
    f = _split(tmp_path, lines)
    dup, monthly = ing.odx_duplicates(f)
    assert sorted(f.loc[dup, "label"]) == [D(2018, 12, 20), D(2019, 1, 22)]
    assert f.loc[monthly, "label"].tolist() == [D(2018, 12, 20)]
    kept = f[~dup]
    assert sorted(zip(kept["option_root"], kept["expiry_date"])) == [("SPX", D(2018, 12, 21)), ("SPXW", D(2019, 1, 23))]


# ---------------------------------------------------------------- synthetic build
def test_synthetic_build_overlap_and_parts(tmp_path: Path) -> None:
    raw, build = tmp_path / "raw", tmp_path / "build"
    raw.mkdir()
    (raw / "SHA256SUMS").write_text("")
    _write(raw / "optionsdx/spx/spx_eod_2022q3/spx_eod_202207.txt",
           [_row(q="2022-07-01", e="2022-07-15", k="3800.000000"), _row(q="2022-07-05", e="2022-07-15", k="3800.000000")])
    _write(raw / "optionsdx/vix/vix_eod_2016/vix_eod_201605.txt",
           [_row(q="2016-05-02", e="2016-05-17", k="20.000000", und="15.120000")])
    # a historicaldata.net part already in the SPX.2022-07 / 2022 partition, holding root SPX on 2022-07-01
    hdn_dir = build / TABLE / "series=SPX.2022-07" / "year=2022"
    hdn_dir.mkdir(parents=True)
    pq.write_table(TABLES[TABLE].schema.empty_table(), hdn_dir / "part-000000.parquet")
    (hdn_dir / "part-000000.parquet").chmod(0o444)
    ing.EOD_SESSIONS_BY_ROOT.clear()
    ing.EOD_SESSIONS_BY_ROOT["SPX"] = frozenset({D(2022, 7, 1)})
    q: list[pd.DataFrame] = []
    try:
        n = ing.build_optionsdx(raw, build, q)
    finally:
        ing.EOD_SESSIONS_BY_ROOT.clear()
    note = ing.READER_NOTES[ing.ODX_SOURCE]
    assert n == 2 and note["rows_kept"] == 2 and note["overlap_withheld_rows"] == 1
    assert note["overlap_withheld_by_root"] == {"SPX": 1} and note["empty_side"]["C"] == 3
    assert sorted(p.relative_to(build / TABLE).as_posix() for p in (build / TABLE).rglob("*.parquet")) == [
        "series=SPX.2022-07/year=2022/part-000000.parquet", "series=VIX.2016-05/year=2016/part-000000.parquet"]
    # merged into the existing (series, year) file, one sorted file per partition
    spx = pq.read_table(build / TABLE / "series=SPX.2022-07/year=2022/part-000000.parquet").to_pylist()
    assert [r["instrument_id"] for r in spx] == ["SPXO.SPX.2022-07-15.P.3800"]
    assert spx[0]["event_time"].date() == D(2022, 7, 5) and spx[0]["settlement_time"] == "AM"
    vix = pq.read_table(build / TABLE / "series=VIX.2016-05/year=2016/part-000000.parquet").to_pylist()
    # vendor label 2016-05-17 (Tuesday) = last trading day of the 2016-05-18 VIX monthly
    assert [r["instrument_id"] for r in vix] == ["VIXO.VIX.2016-05-18.P.20"]
    assert vix[0]["settlement_time"] == "AM" and vix[0]["underlying_close"] == 15.12 and vix[0]["days_to_expiry"] == 16
    assert note["vendor_labels_last_trading_day"]["vix"]["count"] == 1


def test_absent_directory_builds_nothing(tmp_path: Path) -> None:
    assert ing.build_optionsdx(tmp_path, tmp_path / "b", []) == 0
    assert ing.READER_NOTES[ing.ODX_SOURCE] == {"present": False}


# ---------------------------------------------------------------- the workspace layer
@pytest.fixture(scope="module")
def manifest(canonical_root: Path) -> dict:
    if not (canonical_root / TABLE).is_dir():
        pytest.skip("no options_eod table in this canonical layer")
    snaps = canonical_root.parent / "snapshots"
    ms = [json.loads(p.read_text()) for p in snaps.glob("*.json") if not p.name.endswith(".recon.json")]
    m = max(ms, key=lambda x: x["created_at"])
    if ing.ODX_SOURCE not in m["sources"]:
        pytest.skip("newest manifest predates the OptionsDX source")
    return m


def test_manifest_counts(manifest: dict) -> None:
    src = manifest["sources"][ing.ODX_SOURCE]
    r = src["reader"]
    assert src["kind"] == "ASSUMED" and src["delay_seconds"]["min"] == src["delay_seconds"]["max"] == 86_401
    assert r["files"] == 336 and r["rows_raw_vendor"] == 15_556_477 + 1_190_741 and r["readtime_not_1600"] == 0
    assert src["rows"] == r["rows_kept"] == sum(v["rows"] for v in r["roots"].values())
    assert set(r["roots"]) == {"SPX", "SPXW", "VIX", "VIXW"}
    # every candidate side row is accounted for: kept + quarantined + empty side + withheld (overlap)
    assert r["side_rows_candidate"] == (r["rows_kept"] + r["rows_quarantined"] + r["empty_side"]["C"]
                                        + r["empty_side"]["P"] + r["overlap_withheld_rows"])
    assert set(r["rows_quarantined_by_reason"]) <= set(ing._ODX_REASONS)
    assert manifest["quarantine"]["by_source"][ing.ODX_SOURCE] == r["rows_quarantined_by_reason"]
    assert set(r["overlap_withheld_by_root"]) == {"SPX", "SPXW"} and r["overlap_withheld_rows"] > 1_500_000
    raw_files = manifest["raw_files"]
    assert sum(k.startswith("optionsdx/") and k.endswith(".txt") for k in raw_files) == 336
    assert sum(k.startswith("optionsdx/") and k.endswith(".7z") for k in raw_files) == 44
    for root, years in (("SPX", range(2010, 2024)), ("SPXW", range(2010, 2024)), ("VIX", range(2010, 2024)),
                        ("VIXW", range(2015, 2024))):
        assert [int(y) for y in r["roots"][root]["rows_by_year"]] == list(years)


def test_overlap_rule_and_reconciliation(store: Store, manifest: dict) -> None:
    """No OptionsDX SPX / SPXW row on a historicaldata.net session; the size string is '<bid size> x <ask size>'; the
    vendor's third-Friday chain is the SPX AM series (sizes match hdn SPX, not hdn SPXW)."""
    cid = "SPXO.SPX.2022-12-16.P.3800"
    e = store.as_of("2199-01-01T00:00:00Z", cid, None, table=TABLE)
    odx = e[e["source"] == ing.ODX_SOURCE]
    hdn = e[e["source"] == ing.EOD_SOURCE]
    assert len(odx) > 100 and len(hdn) > 100 and odx["root_inferred"].all()
    assert set(odx["event_time"]).isdisjoint(set(hdn["event_time"]))
    assert odx["event_time"].max() < pd.Timestamp("2022-07-01T00:00Z") <= hdn["event_time"].min()
    o = manifest["sources"][ing.ODX_SOURCE]["reader"]["overlap_reconciliation"]["by_root"]
    for k in ("optionsdx_SPX_vs_hdn_SPX", "optionsdx_SPXW_vs_hdn_SPXW"):
        s = o[k]["size_on_identical_quotes"]
        # sizes move between 16:00 and the hdn snapshot even when prices do not, so the evidence is a ratio
        assert s["rows"] > 10_000
        assert s["first_number_is_bid_size"]["rate"] > 1.5 * s["first_number_is_ask_size"]["rate"]
        assert s["second_number_is_ask_size"]["rate"] > 1.5 * s["second_number_is_bid_size"]["rate"]
        assert 0.8 < o[k]["vega_ratio_p50_stored_units"] < 1.2 and 0.8 < o[k]["rho_ratio_p50_stored_units"] < 1.2
    assert (o["optionsdx_SPX_vs_hdn_SPX"]["bid_size_first_number"]["rate"]
            > 3 * o["optionsdx_SPX_vs_hdn_SPXW"]["bid_size_first_number"]["rate"])


def test_vix_options_point_in_time(store: Store, manifest: dict) -> None:
    ids = [i for i in store.instruments(TABLE) if i.startswith("VIXO.")]
    assert len(ids) > 10_000 and all(i.split(".")[1] in ("VIX", "VIXW") for i in ids)
    cid = "VIXO.VIX.2020-03-18.C.30"
    v = store.as_of("2199-01-01T00:00:00Z", cid, None, table=TABLE)
    assert len(v) > 50 and (v["settlement_time"] == "AM").all() and (v["option_root"] == "VIX").all()
    assert ((v["available_ts"] - v["event_time"]) == pd.Timedelta(seconds=86_401)).all()
    assert (v["days_to_expiry"] >= 0).all() and v["open_interest"].isna().all()
    flat = v[v["close"].notna()]
    assert (flat["open"] == flat["close"]).all() and (flat["high"] == flat["close"]).all()
    row = v.iloc[len(v) // 2]
    seen = store.as_of(row["available_ts"] - pd.Timedelta(microseconds=1), cid, [], table=TABLE)["event_time"]
    assert row["event_time"] not in set(seen)
    # the 2020-03 VIX monthly is the VX final settlement Wednesday
    assert "VX.F.2020-03-18" in store.instruments("futures_daily")


def test_recon_informational_optionsdx(canonical_root: Path, manifest: dict) -> None:
    rep = json.loads((canonical_root.parent / "snapshots" / f"{manifest['snapshot_id']}.recon.json").read_text())
    info = rep["informational"]
    assert info["options_daily_vs_options_eod"]["window"] == ["2022-07-01", "2022-12-30"]   # hdn comparison unchanged
    s = info["options_daily_vs_optionsdx"]
    assert s["gate"] is False and len(s["sessions"]) >= 30 and s["close_compared"] > 1_000
    assert 0 < s["volume_match_rate"] <= 1 and 0 < s["close_exact_rate"] <= s["close_within_1_tick_rate"] <= 1
    assert "optionsdx_vs_historicaldata_overlap" in info
    assert not rep["unexplained"]
