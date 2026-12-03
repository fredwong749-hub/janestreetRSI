"""Ingest on a tiny synthetic raw store (no dependency on ~/quant/data/raw).

Covers: schema/column set, delay rules, session_phase stamping, the OHLC quarantine rule (excluded /
salvaged), manifest.quarantine + explained_gaps, determinism, and the A10 recon block on unexplained breaks.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.data.schema import CONTRACT_COLUMNS, TABLES
from src.data.store import Store
from src.etl import ingest as ing
from src.etl import sessions
from src.validate import recon

UTC = "UTC"


def _ts(*s: str) -> pa.Array:
    return pa.array(pd.to_datetime(list(s), utc=True), type=pa.timestamp("ns", tz=UTC))


def make_raw(root: Path, vx_mode: str = "ok") -> Path:
    """Write one file per source under ``root`` + SHA256SUMS. vx_mode: ok | mismatch | missing."""
    raw = root / "raw"
    for sub in ("cboe/VX_contracts", "databento", "huggingface", "macro", "cboe_indices", "frbsf", "cftc",
                "cboe_spx_settlement"):
        (raw / sub).mkdir(parents=True)
    # Cboe SPX SET: two monthly rows and the December quarterly row (third Fridays of 2020-10/11/12)
    (raw / "cboe_spx_settlement" / "spx_set_2026-11-12.csv").write_text(
        "date,set_value,event,source_url\n2020-10-16,3400.5,SPX_SET_MONTHLY,u\n2020-11-20,3500.25,SPX_SET_MONTHLY,u\n"
        "2020-12-18,3600.75,SPX_SET_QUARTERLY,u\n")
    # Cboe index histories: an OHLC file and a close-only file (stored as flat rows)
    (raw / "cboe_indices" / "VIX3M_History.csv").write_text(
        "DATE,OPEN,HIGH,LOW,CLOSE\n11/16/2020,25,26,24,25.5\n11/17/2020,25.5,25.5,25.5,25.5\n11/18/2020,25,26,24.5,25.2\n")
    (raw / "cboe_indices" / "VVIX_History.csv").write_text("DATE,VVIX\n11/16/2020,110.5\n11/17/2020,108.25\n")
    # FRBSF surprises: the scheduled 2020-11-05 decision (in the calendar) and an unscheduled 2020-11-20 row;
    # the original sheet holds only the first
    hdr = ("Date,Time,Unscheduled,FF1,FF2,ED1,ED2,ED3,ED4,SP500,SP500 emini,TNOTE02,TNOTE05,TNOTE10,TBOND,MPS,MPS_ORTH,"
           "NFP_SURP,NFP_12M,SP500_3M,SLOPE_3M,BCOM_3M,TR_SKEW,highlighted_in_source\n")
    r1 = "2020-11-05,2:00pm,0,0.001,0.002,-0.01,-0.015,-0.02,-0.025,NA,0.12,-0.01,-0.02,-0.03,-0.04,-0.02,NA,10,1.5,0.05,0.1,0.02,-0.3,"
    r2 = "2020-11-20,5:00pm,1,0,0,0,0,0,0,NA,0.5,0,0,0,0,0,0,20,1.4,0.04,0.1,0.01,-0.2,1"
    (raw / "frbsf" / "mps_fomc_update_2023.csv").write_text(hdr + r1 + "\n" + r2 + "\n")
    (raw / "frbsf" / "mps_fomc_original.csv").write_text(hdr + r1.replace("-0.02,NA", "-0.021,NA") + "\n")
    # CFTC TFF extract: ES rows as of Tue 2020-11-17 (plain week -> Fri 11-20) and Tue 2020-11-24 (Thanksgiving
    # Thu 11-26 -> Mon 11-30), one VIX row; 87 columns + source_file
    from src.data.schema import TFF_COLUMNS
    cols = [c for c, _ in TFF_COLUMNS]
    hdr_tff = ",".join(["Market_and_Exchange_Names", "As_of_Date_In_Form_YYMMDD", "Report_Date_as_YYYY-MM-DD"]
                       + [c.upper() for c in cols[3:]] + ["source_file"])
    def tff_row(code: str, name: str, d: str, oi: int, dl: int, ds: int, missing_traders: bool = False) -> str:
        vals = [name, pd.Timestamp(d).strftime("%y%m%d"), d, code, "CME", "00", "138", str(oi), str(dl), str(ds)]
        vals += ["0"] * (24 - len(vals))                      # remaining position columns
        vals += ["."] * 17 if False else ["5"] * 17           # changes
        vals += ["1.5"] * 17                                  # pct of OI
        vals += ["100"] + (["."] if missing_traders else ["3"]) + ["3"] * 13   # traders (15)
        vals += ["10.5"] * 8                                  # concentration
        vals += ["($50 X S&P 500 INDEX)", code, "CME", "138", "F20", "FutOnly", "fut_fin_txt_2020/FinFutYY.txt"]
        assert len(vals) == 88, len(vals)
        return ",".join(vals)
    (raw / "cftc" / "tff_futures_only_ES_VIX.csv").write_text(
        hdr_tff + "\n" + tff_row("13874A", "E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE", "2020-11-17", 2000, 300, 700) + "\n"
        + tff_row("13874A", "E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE", "2020-11-24", 2100, 310, 690, True) + "\n"
        + tff_row("1170E1", "VIX FUTURES - CBOE FUTURES EXCHANGE", "2020-11-17", 400, 50, 150) + "\n")
    # macro release calendar: scheduled FOMC with a time, NFP/CPI 08:30, an unscheduled FOMC with no time
    (raw / "macro" / "macro_calendar_2026-11-12.csv").write_text(
        "date,time_et,event,reference_period,scheduled,source_url\n"
        "2020-11-05,14:00,FOMC_DECISION,,true,https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm\n"
        "2020-11-06,08:30,NFP,2020-10,true,https://www.bls.gov/bls/news-release/empsit.htm\n"
        "2020-11-12,08:30,CPI,2020-10,true,https://www.bls.gov/bls/news-release/cpi.htm\n"
        "2020-11-20,,FOMC_DECISION,,false,https://www.federalreserve.gov/monetarypolicy/fomchistorical2020.htm\n")
    # SPX (US/Central): 08:30 rth open, bad row, 15:00 closing print (rth), 15:10 post_close print
    (raw / ing.SOURCES["hf.thillsss.spx_1m"].raw_files).write_text(
        "datetime,open,high,low,close\n"
        "2020-11-17 08:30:00,100,101,99,100.5\n"
        "2020-11-17 08:31:00,100,99,101,100\n"          # high < low: quarantined
        "2020-11-17 15:00:00,102,103,101,102.5\n"
        "2020-11-17 15:10:00,102,103,101,102.5\n")
    # ES Databento: two trade days; ES HF second source: day 1 equal, day 2 another contract (+29.75)
    p_ts = _ts("2020-11-17T14:30Z", "2020-11-17T14:31Z", "2020-11-17T20:59Z", "2020-11-17T23:30Z",
               "2020-11-18T14:30Z", "2020-11-18T20:59Z", "2020-11-19T14:30Z")
    n = len(p_ts)
    px = [3600.0, 3600.25, 3600.0, 3601.0, 3600.0, 3600.25, 3610.0]
    pq.write_table(pa.table({
        "ts_event": p_ts, "instrument_id": pa.array([111] * n, pa.uint32()),
        "open": px, "high": [x + 0.5 for x in px], "low": [x - 0.5 for x in px], "close": px,
        "volume": pa.array([5] * n, pa.uint64())}), raw / ing.SOURCES["databento.glbx.es_c0_ohlcv_1m"].raw_files)
    # ES.FUT dated files: the same bars as ES.c.0 under the outright symbol ESZ0 (vendor id 111 = Dec 2020 contract,
    # es_vendor_front_contract of these dates), plus a calendar spread row that the outright rule must drop
    d_ts = pa.concat_arrays([p_ts, _ts("2020-11-17T14:30Z")])
    d_px = px + [12.5]
    pq.write_table(pa.table({
        "ts_event": d_ts, "instrument_id": pa.array([111] * n + [999], pa.uint32()), "symbol": pa.array(["ESZ0"] * n + ["ESZ0-ESH1"], pa.large_string()),
        "open": d_px, "high": [x + 0.5 for x in d_px], "low": [x - 0.5 for x in d_px], "close": d_px,
        "volume": pa.array([5] * n + [1], pa.uint64())}), raw / ing.SOURCES["databento.glbx.es_fut_ohlcv_1m"].raw_files)
    pq.write_table(pa.table({
        "ts_event": _ts("2020-11-17T00:00Z", "2020-11-18T00:00Z", "2020-11-19T00:00Z", "2020-11-17T00:00Z"),
        "instrument_id": pa.array([111, 111, 111, 999], pa.uint32()), "symbol": pa.array(["ESZ0"] * 3 + ["ESZ0-ESH1"], pa.large_string()),
        "open": [3600.0, 3600.0, 3610.0, 12.5], "high": [3601.5, 3600.75, 3610.5, 13.0], "low": [3599.5, 3599.5, 3609.5, 12.0],
        "close": [3601.0, 3600.25, 3610.0, 12.5], "volume": pa.array([20, 10, 5, 1], pa.uint64())}),
        raw / ing.SOURCES["databento.glbx.es_fut_ohlcv_1d"].raw_files)
    h_close = [3600.0, 3630.0]
    pq.write_table(pa.table({
        "datetime": _ts("2020-11-17T20:59Z", "2020-11-18T20:59Z"), "instrument_id": ["111", "222"],
        "open": h_close, "high": [x + 0.5 for x in h_close], "low": [x - 0.5 for x in h_close], "close": h_close,
        "volume": pa.array([3, 3], pa.int64()), "adj_close": h_close}),
        raw / ing.SOURCES["hf.khanhpham.es_1m"].raw_files)
    # VIX history
    (raw / "cboe" / "VIX_History_2026-11-10.csv").write_text(
        "DATE,OPEN,HIGH,LOW,CLOSE\n11/16/2020,22,23,21,22.5\n11/17/2020,22,23,22.5,22.4\n11/18/2020,22,23,21,22.5\n")
    # Cboe VX contract Dec 2020: no-trade, normal, partial+volume 0 (salvaged), partial+volume>0 (excluded)
    hdr = "Trade Date,Futures,Open,High,Low,Close,Settle,Change,Total Volume,EFP,Open Interest\n"
    (raw / "cboe/VX_contracts/VX_2020-12-16.csv").write_text(
        hdr + "2020-11-17,Z (Dec 2020),0,0,0,0,0,0,0,0,100\n"
        "2020-11-18,Z (Dec 2020),21.0,22.0,20.5,21.5,21.25,0.25,500,0,1000\n"
        "2020-11-19,Z (Dec 2020),0,22.4,22.0,0,21.80,0.5,0,0,1000\n"
        "2020-11-20,Z (Dec 2020),0,22.4,22.0,22.1,21.90,0.1,3,0,1000\n")
    # Databento VX continuous daily: publisher 105 (one valid row, one with high < low), publisher 106
    pq.write_table(pa.table({
        "ts_event": _ts("2020-11-18T00:00Z", "2020-11-19T00:00Z", "2020-11-18T00:00Z"),
        "publisher_id": pa.array([105, 105, 106], pa.uint16()), "instrument_id": pa.array([7, 7, 7], pa.uint32()),
        "symbol": ["VX.c.0"] * 3, "open": [21.0, 21.0, 21.0], "high": [22.0, 20.0, 22.0], "low": [20.5, 22.0, 20.5],
        "close": [21.5, 21.0, 21.5], "volume": pa.array([5, 5, 5], pa.uint64())}),
        raw / ing.SOURCES["databento.xcbf.vx_ohlcv_1d.pub105"].raw_files)
    # Databento VX statistics: settlement (type 3) = last message of the day; OI (type 9) is ignored by recon
    settle19 = 21.9 if vx_mode == "mismatch" else 21.8
    ev = ["2020-11-18T21:00Z", "2020-11-18T21:30Z", "2020-11-19T21:30Z", "2020-11-18T21:30Z"]
    price = [21.0, 21.25, settle19, 1000.0]
    stype = [3, 3, 3, 9]
    if vx_mode == "missing":  # a settlement on a day with no Cboe row
        ev.append("2020-11-23T21:30Z"); price.append(22.0); stype.append(3)
    m = len(ev)
    pq.write_table(pa.table({
        "ts_recv": _ts(*[e.replace(":00Z", ":01Z").replace(":30Z", ":31Z") for e in ev]), "ts_event": _ts(*ev),
        "instrument_id": pa.array([9] * m, pa.uint32()), "symbol": ["VX/Z0"] * m, "price": price,
        "quantity": pa.array([np.iinfo(np.int64).max] * m, pa.int64()),
        "sequence": pa.array(range(m), pa.int64()), "stat_type": pa.array(stype, pa.uint8()),
        "stat_flags": pa.array([0] * m, pa.uint8()), "update_action": pa.array([1] * m, pa.uint8())}),
        raw / ing.SOURCES["databento.xcbf.vx_statistics"].raw_files)
    # Databento OPRA SPX.OPT daily: SPX monthlies (one on the 2020-10-16 SET date), an SPXW weekly with a decimal
    # strike, a null symbol (dropped), another root (dropped, listed) and a zero-volume bar (quarantined)
    o_sym = ["SPX   201016C03300000", "SPX   201120C03400000", "SPXW  201118P03350500", None, "SPXQ  201130C03400000",
             "SPX   201218P03000000", "SPX   201120C03400000", "SPX   201218P03000000"]
    o_px = [12.0, 30.0, 4.5, 1.0, 2.0, 15.0, 31.0, 14.0]
    pq.write_table(pa.table({
        "ts_event": _ts("2020-10-15T00:00Z", *["2020-11-17T00:00Z"] * 5, "2020-11-18T00:00Z", "2020-11-18T00:00Z"),
        "publisher_id": pa.array([22] * 8, pa.uint16()),   # no rtype: tests/test_lockbox_mode._as_to_df adds it
        "instrument_id": pa.array([1, 2, 3, 4, 5, 6, 7, 8], pa.uint32()),
        "open": o_px, "high": [x + 1 for x in o_px], "low": [x - 0.5 for x in o_px], "close": o_px,
        "volume": pa.array([4, 10, 3, 1, 2, 0, 7, 2], pa.uint64()), "symbol": pa.array(o_sym, pa.large_string())}),
        raw / ing.SOURCES[ing.OPTION_SOURCE].raw_files)
    # Databento OPRA SPX.OPT cbbo-1m (INFRA-A-000012): the cycle pair 2020-10-16 (SET) / 10-19 plus one row on 11-19
    # (after the lockbox test's EARLIER cutoff); EDT in October (09:31 ET = 13:31 UTC), EST in November (14:31 UTC)
    q = [  # (ts_recv, symbol, bid, ask, last)
        ("2020-10-16T13:31Z", "SPX   201120C03400000", 30.0, 31.0, float("nan")),
        ("2020-10-16T13:31Z", "SPX   201218P03000000", 0.0, 0.5, float("nan")),     # no bid: kept
        ("2020-10-16T13:31Z", "SPXW  201021P03350500", 4.0, 4.5, float("nan")),     # other root: dropped, listed
        ("2020-10-16T13:31Z", None, 1.0, 1.5, float("nan")),                         # no symbol mapping: dropped
        ("2020-10-16T13:32Z", "SPX   201120C03400000", 30.5, 31.5, 31.0),
        ("2020-10-16T13:32Z", "SPX   201218P03000000", 0.0, 0.55, float("nan")),
        ("2020-10-16T20:15Z", "SPX   201120C03400000", 32.0, 33.0, 32.5),
        ("2020-10-16T20:15Z", "SPX   201218P03000000", 2.0, 1.0, float("nan")),     # crossed: quarantined
        ("2020-10-19T13:31Z", "SPX   201120C03400000", 28.0, 29.0, float("nan")),
        ("2020-10-19T13:32Z", "SPX   201120C03400000", 0.0, 0.0, float("nan")),     # ask 0: quarantined
        ("2020-10-19T20:15Z", "SPX   201120C03400000", 27.0, 28.0, 27.5),
        ("2020-11-19T14:31Z", "SPX   201120C03400000", 40.0, 41.0, float("nan")),
        # the 2025 vendor encoding of a missing side: NaN bid + ask -> no bid (bid 0, kept); NaN ask / both -> quarantine
        ("2020-10-19T13:31Z", "SPX   201218P03000000", float("nan"), 0.6, float("nan")),
        ("2020-10-19T13:33Z", "SPX   201218P03000000", 0.1, float("nan"), float("nan")),
        ("2020-10-19T13:34Z", "SPX   201218P03000000", float("nan"), float("nan"), float("nan")),
    ]
    k = len(q)
    pq.write_table(pa.table({
        "ts_recv": _ts(*[r[0] for r in q]), "publisher_id": pa.array([30] * k, pa.uint16()),
        "instrument_id": pa.array(range(100, 100 + k), pa.uint32()), "symbol": pa.array([r[1] for r in q], pa.large_string()),
        "bid_px": [r[2] for r in q], "ask_px": [r[3] for r in q],
        "bid_sz": pa.array([0 if r[2] != r[2] else 10 for r in q], pa.uint32()), "ask_sz": pa.array([20] * k, pa.uint32()),
        "last_px": [r[4] for r in q], "last_sz": pa.array([0 if r[4] != r[4] else 1 for r in q], pa.uint32()),
        "flags": pa.array([0] * k, pa.uint8())}), raw / ing.SOURCES[ing.QUOTE_SOURCE].raw_files)
    make_eod(raw)
    lines = []
    for p in sorted(x for x in raw.rglob("*") if x.is_file()):
        if p.relative_to(raw).parts[0] == "historicaldata_net":
            continue   # vouched for by historicaldata_net/SHA256SUMS only (the root list was not updated, INFRA-A-000013)
        lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(raw).as_posix()}")
    (raw / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    return raw


#: synthetic historicaldata.net day files (INFRA-A-000013): (day, [row dicts]); unspecified columns are blank
EOD_DAYS = {
    "2020-11-17": [
        # traded root-SPX monthly: same id as the options_daily row SPXO.SPX.2020-11-20.C.3400
        dict(contract="SPX201120C03400000", underlying="SPX", expiration="2020-11-20", type="call", strike="3400", style="E",
             bid="29.5", bid_size="10", ask="30.5", ask_size="12", volume="9", open_interest="100", open="29", high="31",
             low="28.5", close="30.1", trade_vwap="30", transactions="3", multileg_volume="0", active_minutes="3",
             last_trade_date="2020-11-17", underlying_close="3600", settlement_time="AM", iv_bid="0.2", iv_ask="0.22",
             iv="0.21", iv_flag="0", delta="0.6", gamma="0.01", theta="-100", vega="20", rho="5"),
        # SPXW weekly, decimal strike, quoted only (no trade), one-sided (no bid)
        dict(contract="SPXW201118P03350500", underlying="SPXW", expiration="2020-11-18", type="put", strike="3350.5", style="E",
             ask="0.5", ask_size="7", volume="0", open_interest="5", underlying_close="3600", settlement_time="PM",
             iv_ask="0.3", iv_flag="2"),
        # equity root: OPT. prefix
        dict(contract="SPY201120C00350000", underlying="SPY", expiration="2020-11-20", type="call", strike="350", style="A",
             bid="10", bid_size="1", ask="10.2", ask_size="2", volume="0", open_interest="0", last_trade_date="2020-11-16",
             underlying_close="360", settlement_time="PM", iv_flag="3"),
        dict(contract="SPX201218P03000000", underlying="SPX", expiration="2020-12-18", type="put", strike="3000", style="E",
             bid="5", ask="4", volume="0", open_interest="1", underlying_close="3600", settlement_time="AM", iv_flag="2"),  # crossed
        dict(contract="SPX201218P03100000", underlying="SPX", expiration="2020-12-18", type="put", strike="3100", style="E",
             volume="4", open_interest="1", close="6", underlying_close="3600", settlement_time="AM",
             last_trade_date="2020-11-17", iv_flag="2"),   # close only: partial_null_ohlc
        dict(contract="SPX20121", underlying="SPX", expiration="2020-12-18", type="put", strike="3100", style="E",
             volume="0", open_interest="1", underlying_close="3600", settlement_time="AM", iv_flag="2"),  # unparsable
        dict(contract="SPX201218C03100000", underlying="SPX", expiration="2020-12-17", type="call", strike="3100", style="E",
             volume="0", open_interest="1", underlying_close="3600", settlement_time="AM", iv_flag="2"),  # expiration mismatch
    ],
    "2020-11-18": [
        dict(contract="SPX201120C03400000", underlying="SPX", expiration="2020-11-20", type="call", strike="3400", style="E",
             bid="31", bid_size="10", ask="32", ask_size="12", volume="2", open_interest="104", open="31", high="31.5",
             low="31", close="31.2", trade_vwap="31.2", transactions="2", multileg_volume="0", active_minutes="2",
             last_trade_date="2020-11-18", underlying_close="3610", settlement_time="AM", iv_flag="2"),
        # SPXW listed under underlying SPX (vendor N9: allowed), expiring today
        dict(contract="SPXW201118P03350500", underlying="SPX", expiration="2020-11-18", type="put", strike="3350.5", style="E",
             bid="0.05", bid_size="3", ask="0.1", ask_size="4", volume="0", open_interest="5", underlying_close="3610",
             settlement_time="PM", iv_flag="6"),
        dict(contract="KO201120P00047500", underlying="KO", expiration="2020-11-20", type="put", strike="47.5", style="A",
             bid="0.4", bid_size="5", ask="0.45", ask_size="5", volume="0", open_interest="10", underlying_close="52",
             settlement_time="PM", iv_flag="2"),
    ],
}
EOD_RATES = {"2020-11-17": [0.08, 0.09, 0.11, 0.18, 0.41, 0.87, None], "2020-11-18": [0.08, 0.09, 0.11, 0.18, 0.41, 0.87, 1.6]}


def make_eod(raw: Path) -> None:
    """historicaldata.net layout: day files + vendor manifest.json + the directory's own SHA256SUMS."""
    d = raw / ing.EOD_DIR
    d.mkdir(parents=True)
    files = []
    for day, rows in EOD_DAYS.items():
        body = ",".join(ing.EOD_COLUMNS) + "\n"
        for r in rows:
            body += ",".join({**r, "quote_date": day}.get(c, "") for c in ing.EOD_COLUMNS) + "\n"
        name = f"{day}_options.csv"
        (d / name).write_text(body)
        files.append({"name": name, "rows": len(rows), "bytes": len(body.encode()),
                      "sha256": hashlib.sha256(body.encode()).hexdigest()})
    man = {"product": "synthetic", "first_day": "2020-11-17", "last_day": "2020-11-18", "trading_days_present": 2,
           "trading_days_missing": [], "rows_total": sum(f["rows"] for f in files), "files": files, "rates": EOD_RATES,
           "rates_carried_forward": {"2020-11-18": "2020-11-17"}}
    (d / "manifest.json").write_text(json.dumps(man))
    for extra in ("README.md", "LICENSE.txt", "PROVENANCE.md"):
        (d.parent / extra).write_text(f"synthetic {extra}\n")
    top = raw / "historicaldata_net"
    (top / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(raw).as_posix()}\n"
        for p in sorted(x for x in top.rglob("*") if x.is_file())))


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict:
    base = tmp_path_factory.mktemp("synth")
    raw = make_raw(base)
    m = ing.ingest(raw, base / "canonical", base / "snapshots")
    return {"base": base, "raw": raw, "manifest": m, "store": Store(base / "canonical")}


FAR = "2199-01-01T00:00:00Z"


def test_tables_columns_and_contract(built: dict) -> None:
    st: Store = built["store"]
    assert set(st.tables()) == {"bars_1m", "secondary_bars", "index_daily", "futures_daily", "futures_stats", "macro_events",
                                "macro_surprises", "positioning_weekly", "options_daily", "options_quotes_1m",
                                "options_quotes_marks", "options_eod", "rates_daily"}
    for table in ("bars_1m", "secondary_bars", "index_daily", "futures_daily"):
        assert "session_phase" in TABLES[table].value_columns
        df = st.as_of(FAR, None, None, table=table)
        assert list(df.columns[: len(CONTRACT_COLUMNS)]) == list(CONTRACT_COLUMNS)
        assert df["session_phase"].notna().all()
    assert "session_phase" not in TABLES["futures_stats"].value_columns
    assert "session_phase" not in TABLES["macro_events"].value_columns


def test_macro_events_synthetic(built: dict) -> None:
    st: Store = built["store"]
    assert st.instruments("macro_events") == ["MACRO.CPI", "MACRO.FOMC", "MACRO.NFP"]
    df = st.as_of(FAR, None, None, table="macro_events")
    assert len(df) == 4 and (df["source"] == "macro.release_calendar").all()
    fomc = df[df["instrument_id"] == "MACRO.FOMC"].sort_values("event_ts")
    assert fomc["event_ts"].tolist() == [pd.Timestamp("2020-11-05T19:00Z"), pd.Timestamp("2020-11-20T05:00Z")]
    assert fomc["time_known"].tolist() == [True, False] and fomc["scheduled"].tolist() == [True, False]
    assert fomc["time_et"].tolist()[0] == "14:00" and pd.isna(fomc["time_et"].tolist()[1])
    assert pd.isna(fomc["reference_period"]).all()
    sched = df[df["scheduled"]]
    assert (sched["event_time"] == sched["available_ts"]).all()
    assert (sched["event_time"] == sched["event_ts"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None).dt.tz_localize("UTC") - ing.MACRO_SCHEDULE_LEAD).all()
    un = fomc.iloc[1]  # unscheduled, no time: event_time = statement day 00:00 NY, available next 00:00 NY
    assert un["event_time"] == un["event_ts"] == pd.Timestamp("2020-11-20T05:00Z")
    assert un["available_ts"] == pd.Timestamp("2020-11-21T05:00Z")
    assert st.as_of("2020-11-20T12:00Z", "MACRO.FOMC", table="macro_events")["scheduled"].all()
    # visible 60 days ahead, not before
    assert len(st.as_of("2020-09-06T00:00Z", "MACRO.FOMC", table="macro_events")) == 1
    assert st.as_of("2020-09-05T23:59:59Z", "MACRO.FOMC", table="macro_events").empty
    src = built["manifest"]["sources"]["macro.release_calendar"]
    assert src["kind"] == "ASSUMED" and src["table"] == "macro_events" and src["assumed_delay_seconds"] == 0.0
    assert "macro/macro_calendar_2026-11-12.csv" in built["manifest"]["raw_files"]


def test_free_data_sources_synthetic(built: dict) -> None:
    """INFRA-A-000007: Cboe index histories, FRBSF surprises and CFTC TFF on the synthetic raw store."""
    st: Store = built["store"]
    m = built["manifest"]
    # Cboe indices: VVIX close-only -> flat rows; VIX3M OHLC; same 16:30 ET rule as VIX
    idx = st.as_of(FAR, ["VVIX", "VIX3M"], ["open", "high", "low", "close", "session_phase"], table="index_daily")
    vv = idx[idx["instrument_id"] == "VVIX"]
    assert len(vv) == 2 and (vv[["open", "high", "low"]].to_numpy() == vv[["close"]].to_numpy()).all()
    assert vv["close"].tolist() == [110.5, 108.25] and (idx["session_phase"] == "rth").all()
    assert (idx["available_ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "16:30").all()
    r = m["sources"]["cboe.index_history"]["reader"]
    assert r["VVIX"]["close_only"] and r["VVIX"]["flat_rows"] == 2 and r["VIX3M"]["flat_rows"] == 1
    assert r["VIX3M"]["last_flat_date"] == "2020-11-17" and m["sources"]["cboe.index_history"]["kind"] == "ASSUMED"
    # surprises: 15:00 ET floor, +30 min for a 5pm statement, calendar join, NA -> null, vintage
    ms = st.as_of(FAR, None, None, table="macro_surprises")
    assert st.instruments("macro_surprises") == ["MPS.FOMC", "MPS.FOMC@original"]
    u = ms[ms["instrument_id"] == "MPS.FOMC"].sort_values("event_time")
    assert u["event_time"].tolist() == [pd.Timestamp("2020-11-05T19:00Z"), pd.Timestamp("2020-11-20T22:00Z")]
    assert u["available_ts"].tolist() == [pd.Timestamp("2020-11-05T20:00Z"), pd.Timestamp("2020-11-20T22:30Z")]
    assert u["unscheduled"].tolist() == [False, True] and u["highlighted"].tolist() == [False, True]
    assert pd.isna(u["sp500"]).all() and pd.isna(u["mps_orth"].iloc[0]) and u["mps"].iloc[0] == -0.02
    assert u["calendar_event_ts"].tolist() == [pd.Timestamp("2020-11-05T19:00Z"), pd.Timestamp("2020-11-20T05:00Z")]
    assert u["calendar_scheduled"].tolist() == [True, False] and u["vintage"].str.startswith("frbsf-2024-10-11").all()
    o = ms[ms["instrument_id"] == "MPS.FOMC@original"]
    assert len(o) == 1 and o["mps"].iloc[0] == -0.021 and o["vintage"].iloc[0].startswith("frbsf-2022-08-15")
    r = m["sources"]["frbsf.mps_fomc_update_2023"]["reader"]
    assert r["update_2023"]["matched_calendar_rows"] == 2 and r["update_2023"]["surprise_dates_not_in_calendar"] == []
    assert r["original"]["matched_calendar_rows"] == 1 and r["original"]["calendar_fomc_dates_without_surprise"] == []
    assert r["overlap"]["rows_common"] == 1 and r["overlap"]["columns"]["mps"]["max_abs_diff"] == pytest.approx(0.001)
    assert st.as_of("2020-11-05T19:59:59Z", "MPS.FOMC", table="macro_surprises").empty
    assert len(st.as_of("2020-11-05T20:00:00Z", "MPS.FOMC", table="macro_surprises")) == 1
    # CFTC: Tuesday positions invisible before Friday 15:30 ET; Thanksgiving week -> Monday; '.' -> null
    pw = st.as_of(FAR, None, None, table="positioning_weekly")
    assert st.instruments("positioning_weekly") == ["CFTC.ES", "CFTC.VX"]
    es = pw[pw["instrument_id"] == "CFTC.ES"].sort_values("event_time")
    assert es["event_time"].tolist() == [pd.Timestamp("2020-11-17T00:00Z"), pd.Timestamp("2020-11-24T00:00Z")]
    assert es["available_ts"].tolist() == [pd.Timestamp("2020-11-20T20:30Z"), pd.Timestamp("2020-11-30T20:30Z")]
    assert es["open_interest_all"].tolist() == [2000, 2100] and es["dealer_positions_short_all"].tolist() == [700, 690]
    assert es["pct_of_open_interest_all"].tolist() == [1.5, 1.5] and es["traders_dealer_long_all"].tolist()[1] is pd.NA
    assert es["report_date"].tolist() == es["event_time"].tolist() and (es["cftc_contract_market_code"] == "13874A").all()
    assert st.as_of("2020-11-18T12:00Z", "CFTC.ES", table="positioning_weekly").empty
    assert st.as_of("2020-11-20T20:29:59Z", "CFTC.ES", table="positioning_weekly").empty
    assert len(st.as_of("2020-11-20T20:31Z", "CFTC.ES", table="positioning_weekly")) == 1
    src = m["sources"]["cftc.tff_futures_only"]
    assert src["kind"] == "ASSUMED" and src["reader"]["rows_delayed_past_friday"] == 1
    assert {"cftc/tff_futures_only_ES_VIX.csv", "frbsf/mps_fomc_original.csv", "cboe_indices/VVIX_History.csv"} <= set(m["raw_files"])


def test_session_phase_stamped_on_bars(built: dict) -> None:
    st: Store = built["store"]
    spx = st.as_of(FAR, "SPX", ["session_phase"], table="bars_1m")
    assert len(spx) == 3  # the high<low row is quarantined
    got = dict(zip(spx["event_time"].dt.strftime("%H:%M"), spx["session_phase"]))
    assert got == {"14:30": "rth", "21:00": "rth", "21:10": "post_close"}
    es = st.as_of(FAR, "ES.c.0", ["session_phase"], table="bars_1m")
    for t, ph in zip(es["event_time"], es["session_phase"]):
        assert ph == sessions.classify_session("ES_c0", t)
    assert set(es["session_phase"]) == {"rth", "eth"}
    assert (st.as_of(FAR, "VIX", ["session_phase"])["session_phase"] == "rth").all()
    assert (st.as_of(FAR, None, ["session_phase"], table="futures_daily")["session_phase"] == "rth").all()


def test_delays(built: dict) -> None:
    st: Store = built["store"]
    spx = st.as_of(FAR, "SPX", [], table="bars_1m")
    assert ((spx["available_ts"] - spx["event_time"]) == pd.Timedelta(seconds=61)).all()
    vix = st.as_of(FAR, "VIX", [])
    assert (vix["available_ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "16:30").all()
    cboe = st.as_of(FAR, "VX.F.2020-12-16", [], table="futures_daily")
    assert (cboe["available_ts"].dt.tz_convert("America/Chicago").dt.strftime("%H:%M") == "08:00").all()
    stats = st.as_of(FAR, "VX.F.2020-12-16", [], table="futures_stats")
    assert ((stats["available_ts"] - stats["event_time"]) == pd.Timedelta(seconds=1)).all() or (stats["available_ts"] > stats["event_time"]).all()  # REAL ts_recv
    src = built["manifest"]["sources"]
    assert src["databento.xcbf.vx_statistics"]["kind"] == "REAL"
    for name in ("hf.khanhpham.es_1m", "hf.thillsss.spx_1m", "cboe.vx_contracts"):
        assert src[name]["kind"] == "ASSUMED" and src[name]["note"] and "assumed_delay_seconds" in src[name]


def test_quarantine_rule(built: dict) -> None:
    st: Store = built["store"]
    m = built["manifest"]["quarantine"]
    assert m["by_source"] == {
        "cboe.vix_history": {"low_above_open_close": 1},
        "cboe.vx_contracts": {"partial_null_ohlc": 2},
        "databento.opra.spx_cbbo_1m": {"crossed_quote": 1, "empty_book": 1, "nonpositive_ask": 1, "null_ask": 1},
        "databento.opra.spx_ohlcv_1d": {"zero_volume_trade_bar": 1},
        "databento.xcbf.vx_ohlcv_1d.pub105": {"low_above_open_close": 1},
        "hf.thillsss.spx_1m": {"low_above_open_close": 1},
        "historicaldata.options_eod": {"contract_field_mismatch": 1, "crossed_quote": 1, "partial_null_ohlc": 1,
                                       "unparsable_contract": 1},
    } or m["by_source"]["hf.thillsss.spx_1m"] == {"open_close_above_high": 1}
    assert m["rows"] == 14 and m["rows_salvaged_as_no_trade"] == 1 and m["rows_excluded_from_canonical"] == 13
    # excluded rows are not in canonical; the zero-volume placeholder row is kept with OHLC nulled
    vix = st.as_of(FAR, "VIX", ["close"])
    assert len(vix) == 2
    vx = st.as_of(FAR, "VX.F.2020-12-16", ["open", "high", "low", "close", "settle", "volume"], table="futures_daily")
    assert vx["event_time"].dt.strftime("%m-%d").tolist() == ["11-17", "11-18", "11-19"]
    notrade, normal, salvaged = (vx.iloc[i] for i in range(3))
    assert notrade[["open", "high", "low", "close"]].isna().all() and notrade["volume"] == 0
    assert normal["settle"] == 21.25 and salvaged["settle"] == 21.8
    assert salvaged[["open", "high", "low", "close"]].isna().all() and salvaged["volume"] == 0
    # quarantine file lives outside the canonical root and carries the raw values + a row reference
    q = pq.read_table(built["base"] / "quarantine" / "quarantine.parquet").to_pandas()
    assert not (built["base"] / "canonical" / "quarantine").exists()
    assert set(q.columns) >= {*CONTRACT_COLUMNS, "table", "reason", "salvaged", "raw_row_ref", "open", "high", "low", "close"}
    spx = q[q["source"] == "hf.thillsss.spx_1m"].iloc[0]
    assert spx["raw_row_ref"].endswith("SPX_full_1min_CT.txt#row=1") and spx["high"] == 99 and spx["low"] == 101
    ex = q[(q["source"] == "cboe.vx_contracts") & ~q["salvaged"]].iloc[0]
    assert ex["volume"] == 3 and ex["raw_row_ref"] == "cboe/VX_contracts/VX_2020-12-16.csv#row=3"
    assert hashlib.sha256((built["base"] / "quarantine" / "quarantine.parquet").read_bytes()).hexdigest() == m["sha256"]


@pytest.mark.parametrize("o,h,l,c,v,reason", [
    (10, 11, 9, 10.5, 1, None),
    (np.nan, np.nan, np.nan, np.nan, 0, None),            # no-trade row stays
    (np.nan, np.nan, np.nan, np.nan, np.nan, None),
    (np.nan, np.nan, np.nan, np.nan, 5, "null_ohlc_with_volume"),
    (np.nan, 11, 9, 10, 0, "partial_null_ohlc"),
    (10, 11, 0, 10, 1, "nonpositive_price"),
    (-1, 11, -2, 10, 1, "nonpositive_price"),
    (10, 11, 10.5, 10.6, 1, "low_above_open_close"),
    (10, 10.2, 9, 10.5, 1, "open_close_above_high"),
    (10, 11, 9, 10, -1, "negative_volume"),
])
def test_ohlc_reasons(o: float, h: float, l: float, c: float, v: float, reason: str | None) -> None:
    df = pd.DataFrame({"open": [o], "high": [h], "low": [l], "close": [c], "volume": [v]})
    assert ing.ohlc_reasons(df)[0] == reason


def test_ohlc_reasons_zero_volume_only_for_trade_bar_sources() -> None:
    df = pd.DataFrame({"open": [10.0, 10.0, np.nan], "high": [11.0, 11.0, np.nan], "low": [9.0, 9.0, np.nan],
                       "close": [10.0, 10.0, np.nan], "volume": [0, 0, 0],
                       "source": [ing.OPTION_SOURCE, "cboe.vix_history", ing.OPTION_SOURCE]})
    assert ing.ohlc_reasons(df).tolist() == ["zero_volume_trade_bar", None, None]


def test_ohlc_reasons_settle_and_no_volume_column() -> None:
    df = pd.DataFrame({"open": [1.0], "high": [2.0], "low": [0.5], "close": [1.5], "settle": [-3.0]})
    assert ing.ohlc_reasons(df)[0] == "nonpositive_settle"
    assert ing.ohlc_reasons(df.drop(columns="settle"))[0] is None


def test_split_quarantine_passthrough_without_ohlc() -> None:
    df = pd.DataFrame({"price": [1.0]})
    clean, q = ing.split_quarantine(df)
    assert clean is df and q.empty


def test_manifest_explained_gaps_have_reason_and_source(built: dict) -> None:
    gaps = built["manifest"]["explained_gaps"]
    assert gaps and all(g["reason"] and g["source"] and g["instrument"] and g["date"] for g in gaps)
    vx = {g["instrument"] for g in gaps if g["kind"] == "vendor_placeholder_settlement"}
    assert vx == {f"VX.F.2013-{d}" for d in ("01-16", "02-13", "03-20", "04-17")}
    assert any("settlements/" in g["source"] and "2016-04-20" in g["source"] for g in gaps if g["instrument"] in vx)
    es = [g for g in gaps if g["instrument"] == "ES.c.0"]
    assert {"2014-06-12", "2014-09-25", "2020-03-09", "2020-03-18"} <= {g["date"] for g in es}
    assert any(g["date"] == "2014-12-31" and g["kind"] == "vendor_gap_unflagged" for g in es)
    json.dumps(gaps)  # JSON-serialisable


def test_recon_report_contract(built: dict) -> None:
    snaps = built["base"] / "snapshots"
    sid = built["manifest"]["snapshot_id"]
    rep = json.loads((snaps / f"{sid}.recon.json").read_text())
    assert set(rep) >= {"snapshot_id", "pairs", "threshold", "breaks", "unexplained", "silently_accepted"}
    assert rep["snapshot_id"] == sid and rep["silently_accepted"] == 0 and rep["unexplained"] == []
    es = next(p for p in rep["pairs"] if p["instrument"] == "ES.c.0")
    assert (es["field"], es["n_compared"], es["n_exceed_threshold"]) == ("close", 2, 1)
    vx = next(p for p in rep["pairs"] if p["instrument"].startswith("VX"))
    assert (vx["field"], vx["n_days"], vx["n_compared"], vx["n_exceed_threshold"]) == ("settle", 2, 2, 0)
    (brk,) = rep["breaks"]
    assert brk["explained"] and brk["reason"] and brk["source"] and brk["diff"] == pytest.approx(29.75)
    assert (brk["primary_contract_id"], brk["secondary_contract_id"]) == (111, 222)
    assert rep["threshold"]["ES.c.0/close"]["abs"] == 0.25 and rep["threshold"]["VX/settle"]["justification"]
    # manifest is the newest *.json (the evaluator picks the latest by mtime)
    newest = max(snaps.glob("*.json"), key=lambda p: p.stat().st_mtime_ns)
    assert newest.name == f"{sid}.json"


def test_ingest_is_deterministic(built: dict, tmp_path: Path) -> None:
    m2 = ing.ingest(built["raw"], tmp_path / "canonical", tmp_path / "snapshots")
    assert m2["snapshot_id"] == built["manifest"]["snapshot_id"]
    assert m2["files"] == built["manifest"]["files"]
    assert m2["quarantine"]["sha256"] == built["manifest"]["quarantine"]["sha256"]
    with pytest.raises(SystemExit):  # no clobbering without --rebuild
        ing.ingest(built["raw"], tmp_path / "canonical", tmp_path / "snapshots")
    ing.ingest(built["raw"], tmp_path / "canonical", tmp_path / "snapshots", rebuild=True)


@pytest.mark.parametrize("mode", ["mismatch", "missing"])
def test_unexplained_break_blocks_publication(tmp_path: Path, mode: str) -> None:
    raw = make_raw(tmp_path, vx_mode=mode)
    with pytest.raises(SystemExit, match="NOT published"):
        ing.ingest(raw, tmp_path / "canonical", tmp_path / "snapshots")
    assert not list((tmp_path / "snapshots").glob("*.json"))
    m = ing.ingest(raw, tmp_path / "canonical", tmp_path / "snapshots", rebuild=True, allow_unexplained=True)
    rep = json.loads((tmp_path / "snapshots" / f"{m['snapshot_id']}.recon.json").read_text())
    assert len(rep["unexplained"]) == 1 and rep["silently_accepted"] == 0
    (b,) = rep["unexplained"]
    assert b["field"] == "settle" and not b["explained"] and not b["reason"]
    assert (b["diff"] is None) == (mode == "missing")


def test_recon_cli(built: dict, capsys: pytest.CaptureFixture[str]) -> None:
    base = built["base"]
    assert recon.main(["--canonical", str(base / "canonical")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["unexplained"] == 0 and out["silently_accepted"] == 0 and out["snapshot_id"] == built["manifest"]["snapshot_id"]


def test_es_fut_synthetic(built: dict) -> None:
    st = built["store"]
    assert "ES.F.2020-12-18" in st.instruments("bars_1m") and "ES.F.2020-12-18" in st.instruments("futures_daily")
    assert not [i for i in st.instruments() if "ESZ0" in i or i.count("-") > 2]   # the spread never becomes an instrument
    b = st.as_of(FAR, ["ES.F.2020-12-18"], ["close", "contract_id", "session_phase"], table="bars_1m")
    c0 = st.as_of(FAR, ["ES.c.0"], ["close", "contract_id", "session_phase"], table="bars_1m")
    assert len(b) == len(c0) == 7 and (b["close"].to_numpy() == c0["close"].to_numpy()).all()
    assert b["session_phase"].tolist() == c0["session_phase"].tolist() and (b["contract_id"] == 111).all()
    assert (b["available_ts"] - b["event_time"] == pd.Timedelta(seconds=61)).all()
    d = st.as_of(FAR, ["ES.F.2020-12-18"], ["close", "settle", "session_phase"], table="futures_daily")
    assert len(d) == 3 and d["settle"].isna().all() and (d["session_phase"] == "rth").all()
    assert (d["available_ts"] - d["event_time"] == pd.Timedelta(days=1, seconds=1)).all()
    m = built["manifest"]
    r = m["sources"]["databento.glbx.es_fut_ohlcv_1m"]["reader"]
    assert r["rows_dropped"] == 1 and r["symbols_dropped"] == 1 and r["dropped_symbols_are_spreads"] and r["contracts"] == 1
    assert r["contract_symbols"] == {"ES.F.2020-12-18": "ESZ0"} and r["contract_vendor_ids"] == {"ES.F.2020-12-18": 111}
    assert m["sources"]["databento.glbx.es_fut_ohlcv_1d"]["assumed_delay_seconds"] == 86401
    rep = json.loads((built["base"] / "snapshots" / f"{m['snapshot_id']}.recon.json").read_text())
    (pair,) = [p for p in rep["pairs"] if p["secondary"] == recon.ES_DATED]
    assert pair["n_compared"] == 7 and pair["n_exceed_threshold"] == 0
    # the dated contract is a deferred month here (front window of Dec 2020 starts 2020-09-18): no RTH expected, so
    # the zero-RTH days inside its first..last range (none: all three days have bars) need no entry
    assert not [g for g in m["explained_gaps"] if g["instrument"] == "ES.F.2020-12-18"]


def test_session_instrument_aliases() -> None:
    assert sessions.expected_bar_count("ES.c.0", "2024-03-11", "1m") == sessions.expected_bar_count("ES_c0", "2024-03-11", "1m") == 390
    assert sessions.expected_bar_count("SPX", "2024-03-11", "1m") == 391
    assert sessions.get_session_rules("VX.c.0").instrument == "VX_c0"
    assert sessions.explained_gaps("ES.c.0", "2014-06-12", "2014-06-12")[0]["date"].isoformat() == "2014-06-12"
    assert sessions.classify_session("ES.c.0", "2024-03-11T14:30Z") == "rth"


def test_spx_set_synthetic(built: dict) -> None:
    """INFRA-A-000009: SPX.SET in index_daily: flat rows, the label in `event`, 10:30 ET availability; the other
    index_daily instruments carry a null `event`; the source is documented ASSUMED with its reader counts."""
    st: Store = built["store"]
    m = built["manifest"]
    df = st.as_of(FAR, ["SPX.SET", "VIX3M"], ["open", "high", "low", "close", "event", "session_phase"], table="index_daily")
    s = df[df["instrument_id"] == "SPX.SET"]
    assert len(s) == 3 and (s[["open", "high", "low"]].to_numpy() == s[["close"]].to_numpy()).all()
    assert s["close"].tolist() == [3400.5, 3500.25, 3600.75] and (s["session_phase"] == "rth").all()
    assert s["event"].tolist() == ["SPX_SET_MONTHLY", "SPX_SET_MONTHLY", "SPX_SET_QUARTERLY"]
    assert (s["available_ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "10:30").all()
    assert df.loc[df["instrument_id"] == "VIX3M", "event"].isna().all()
    # visible at 10:30 ET on the expiration date, not at 10:29
    assert len(st.as_of("2020-11-20T15:29:59Z", "SPX.SET", ["close"], table="index_daily")) == 1
    assert len(st.as_of("2020-11-20T15:30:00Z", "SPX.SET", ["close"], table="index_daily")) == 2
    src = m["sources"]["cboe.spx_settlement"]
    assert src["kind"] == "ASSUMED" and src["assumed_delay_seconds"] == 55800.0 and src["table"] == "index_daily"
    assert src["reader"]["rows"] == 3 and src["reader"]["quarterly_rows"] == 1 and src["reader"]["holiday_shifted_dates"] == []
    assert "cboe_spx_settlement/spx_set_2026-11-12.csv" in m["raw_files"]
    from src.data import futures_calendar as fc
    assert fc.es_final_settlement("2020-12-18", store=st) == 3600.75
    assert fc.es_final_settlement("2020-12-18", as_of="2020-12-18T15:29:59Z", store=st) is None


def test_opra_options_synthetic(built: dict) -> None:
    """INFRA-A-000011: options_daily from the OPRA SPX.OPT file: OSI parsing, roots, null symbols, the zero-volume
    quarantine, next-UTC-day availability, series partitions and the SPX.SET expiration coverage note."""
    st: Store = built["store"]
    m = built["manifest"]
    ids = st.instruments("options_daily")
    assert ids == ["SPXO.SPX.2020-10-16.C.3300", "SPXO.SPX.2020-11-20.C.3400", "SPXO.SPX.2020-12-18.P.3000",
                   "SPXO.SPXW.2020-11-18.P.3350.5"]
    df = st.as_of(FAR, ids, None, table="options_daily")
    assert len(df) == 5 and df["source_seq"].tolist() == [0, 1, 6, 7, 2]   # the zero-volume 11-17 row (seq 5) is quarantined
    w = df[df["instrument_id"] == "SPXO.SPXW.2020-11-18.P.3350.5"].iloc[0]
    assert (w["option_root"], w["cp_flag"], w["strike"], w["days_to_expiry"]) == ("SPXW", "P", 3350.5, 1)
    assert str(w["expiry_date"]) == "2020-11-18"
    assert (df["available_ts"] - df["event_time"] == pd.Timedelta(days=1, seconds=1)).all()
    assert len(st.as_of("2020-11-18T00:00:00Z", ids, ["close"], table="options_daily")) == 1   # only the 10-15 row
    assert len(st.as_of("2020-11-18T00:00:01Z", ids, ["close"], table="options_daily")) == 3
    files = sorted(p.relative_to(built["base"] / "canonical").as_posix() for p in (built["base"] / "canonical" / "options_daily").rglob("*.parquet"))
    assert files == ["options_daily/series=SPX.2020-10/year=2020/part-000000.parquet",
                     "options_daily/series=SPX.2020-11/year=2020/part-000000.parquet",
                     "options_daily/series=SPX.2020-12/year=2020/part-000000.parquet",
                     "options_daily/series=SPXW.2020-11/year=2020/part-000000.parquet"]
    src = m["sources"][ing.OPTION_SOURCE]
    assert src["kind"] == "ASSUMED" and src["assumed_delay_seconds"] == 86401 and src["table"] == "options_daily"
    r = src["reader"]
    assert r["rows_raw"] == 8 and r["rows_null_symbol_dropped"] == 1 and r["rows_other_root_dropped"] == 1
    assert r["roots_dropped"] == ["SPXQ"] and r["contracts_by_root"] == {"SPX": 3, "SPXW": 1}
    cov = r["expiration_coverage"]
    assert cov["set_dates_in_window"] == 1 and cov["set_dates_missing_contracts"] == [] and cov["set_dates_with_spx_contracts"] == 1  # 10-16; 11-20 is after the last row
    q = pq.read_table(built["base"] / "quarantine" / "quarantine.parquet").to_pandas()
    qo = q[q["source"] == ing.OPTION_SOURCE]
    assert qo["reason"].tolist() == ["zero_volume_trade_bar"] and qo["instrument_id"].tolist() == ["SPXO.SPX.2020-12-18.P.3000"]
    assert m["tables"]["options_daily"]["partitioning"] == "series"
    assert m["tables"]["options_daily"]["rows_by_instrument"] == {
        "SPXO.SPX.2020-10-16.C.3300": 1, "SPXO.SPX.2020-11-20.C.3400": 2, "SPXO.SPX.2020-12-18.P.3000": 1,
        "SPXO.SPXW.2020-11-18.P.3350.5": 1}


def test_opra_quotes_synthetic(built: dict) -> None:
    """INFRA-A-000012: options_quotes_1m / options_quotes_marks from the OPRA cbbo-1m file: OSI keys as options_daily,
    roots and null symbols dropped, the quote quarantine (crossed, ask 0; a no-bid quote stays), +1 s availability,
    the 09:31 / 16:15 ET marks, purchased days, coverage note, layouts and Store.append routing of a marks row."""
    st: Store = built["store"]
    m = built["manifest"]
    A, B = "SPXO.SPX.2020-11-20.C.3400", "SPXO.SPX.2020-12-18.P.3000"
    assert st.instruments("options_quotes_1m") == [A, B]
    q = st.as_of(FAR, None, None, table="options_quotes_1m")
    assert len(q) == 9 and q["source_seq"].tolist() == [0, 4, 6, 8, 10, 11, 1, 5, 12]
    assert (q["available_ts"] - q["event_time"] == pd.Timedelta(seconds=1)).all()
    b = q[q["instrument_id"] == B]
    assert b["bid"].tolist() == [0.0, 0.0, 0.0] and b["ask"].tolist() == [0.5, 0.55, 0.6]   # no-bid quotes kept
    assert b["bid_size"].tolist() == [10, 10, 0]                                           # NaN bid -> bid 0, size 0
    a = q[q["instrument_id"] == A].iloc[0]
    assert (a["option_root"], a["cp_flag"], a["strike"], str(a["expiry_date"]), a["days_to_expiry"]) == ("SPX", "C", 3400.0, "2020-11-20", 35)
    assert pd.isna(a["last_price"]) and q[q["source_seq"] == 4]["last_price"].tolist() == [31.0]
    assert q["bid_size"].dtype == "Int32" and q["ask_size"].tolist()[0] == 20
    # point in time: the 09:31 sample of 10-16 is invisible at 13:31:00 UTC and visible at 13:31:01
    assert len(st.as_of("2020-10-16T13:31:00Z", [A, B], ["bid"], table="options_quotes_1m")) == 0
    assert len(st.as_of("2020-10-16T13:31:01Z", [A, B], ["bid"], table="options_quotes_1m")) == 2
    mk = st.as_of(FAR, None, None, table="options_quotes_marks")
    assert list(zip(mk["instrument_id"], mk["sample"], mk["source_seq"])) == [
        (A, "open", 0), (A, "close", 6), (A, "open", 8), (A, "close", 10), (A, "open", 11), (B, "open", 1),
        (B, "open", 12)]  # B's 10-16 close is crossed
    assert len(st.as_of("2020-10-16T20:15:00Z", [A, B], ["sample"], table="options_quotes_marks")) == 2
    assert len(st.as_of("2020-10-16T20:15:01Z", [A, B], ["sample"], table="options_quotes_marks")) == 3
    files = sorted(p.relative_to(built["base"] / "canonical").as_posix() for p in (built["base"] / "canonical").rglob("*.parquet")
                   if p.parts[-4].startswith("options_quotes"))
    assert files == ["options_quotes_1m/instrument=SPXO.SPX.2020-11-20.C.3400/year=2020/part-000000.parquet",
                     "options_quotes_1m/instrument=SPXO.SPX.2020-12-18.P.3000/year=2020/part-000000.parquet",
                     "options_quotes_marks/series=SPX.2020-11/year=2020/part-000000.parquet",
                     "options_quotes_marks/series=SPX.2020-12/year=2020/part-000000.parquet"]
    src = m["sources"][ing.QUOTE_SOURCE]
    assert src["kind"] == "ASSUMED" and src["assumed_delay_seconds"] == 1.0
    assert src["tables"] == {"options_quotes_1m": 9, "options_quotes_marks": 7}
    r = src["reader"]
    assert r["rows_raw"] == 15 and r["rows_null_symbol_dropped"] == 1 and r["roots_dropped"] == {"SPXW": 1}
    assert r["quarantine_by_reason"] == {"crossed_quote": 1, "empty_book": 1, "nonpositive_ask": 1, "null_ask": 1}
    assert r["rows_no_bid_from_nan"] == 1 and r["per_day"]["2020-10-19"]["no_bid_from_nan"] == 1
    assert r["days_purchased"] == ["2020-10-16", "2020-10-19", "2020-11-19"]
    assert r["per_day"]["2020-10-16"]["no_bid"] == 2 and r["per_day"]["2020-10-16"]["sample_minutes"] == 3
    cov = r["coverage"]
    assert cov["cycle_pairs_in_window"] == 1 and cov["cycle_pairs_with_quotes"] == 1 and cov["cycle_pairs_missing"] == []
    assert cov["purchased_days_not_cycle_days"] == ["2020-11-19"]
    qq = pq.read_table(built["base"] / "quarantine" / "quarantine.parquet").to_pandas()
    qq = qq[qq["source"] == ing.QUOTE_SOURCE]
    assert sorted(qq["reason"]) == ["crossed_quote", "empty_book", "nonpositive_ask", "null_ask"]
    assert set(qq["table"]) == {"options_quotes_1m"}
    assert qq["raw_row_ref"].str.endswith(("#row=7", "#row=9", "#row=13", "#row=14")).all()
    assert m["tables"]["options_quotes_marks"]["partitioning"] == "series"


def test_opra_quotes_append_routes_marks(built: dict, tmp_path: Path) -> None:
    """A marks row (non-null ``sample``) carries the 1m source string; Store.append routes it to options_quotes_marks."""
    import shutil
    src = built["base"] / "canonical"
    dst = tmp_path / "canonical"
    for t in ("options_quotes_1m", "options_quotes_marks"):
        shutil.copytree(src / t, dst / t)
    for p in dst.rglob("*"):
        if p.is_dir():
            p.chmod(0o755)
    st = Store(dst)
    mk = st.as_of(FAR, None, None, table="options_quotes_marks").iloc[:1].copy()
    one = st.as_of(FAR, None, None, table="options_quotes_1m").iloc[:1].copy()
    for f, off in ((mk, 900), (one, 901)):
        f["source_seq"] = f["source_seq"] + off
    st.append(pd.concat([mk, one], ignore_index=True))
    assert len(st.as_of(FAR, None, None, table="options_quotes_marks")) == 8
    assert len(st.as_of(FAR, None, None, table="options_quotes_1m")) == 10


def test_options_eod_synthetic(built: dict) -> None:
    """INFRA-A-000013: options_eod + rates_daily from the synthetic historicaldata.net directory (vouched for by its
    own SHA256SUMS only): ids, quarantine, next-UTC-day visibility, source_seq rule, series files, rates, recon note."""
    st: Store = built["store"]
    m = built["manifest"]
    ids = st.instruments(ing.EOD_TABLE)
    assert ids == ["OPT.KO.2020-11-20.P.47.5", "OPT.SPY.2020-11-20.C.350", "SPXO.SPX.2020-11-20.C.3400",
                   "SPXO.SPXW.2020-11-18.P.3350.5"]
    assert "SPXO.SPX.2020-11-20.C.3400" in st.instruments("options_daily")   # same id in both tables
    df = st.as_of(FAR, ids, None, table=ing.EOD_TABLE)
    assert len(df) == 6
    assert df["source_seq"].tolist() == [20201118 * 10**7 + 2, 20201117 * 10**7 + 2, 20201117 * 10**7, 20201118 * 10**7,
                                         20201117 * 10**7 + 1, 20201118 * 10**7 + 1]
    assert (df["available_ts"] - df["event_time"] == pd.Timedelta(days=1, seconds=1)).all()
    assert len(st.as_of("2020-11-18T00:00:00Z", ids, [], table=ing.EOD_TABLE)) == 0
    assert len(st.as_of("2020-11-18T00:00:01Z", ids, [], table=ing.EOD_TABLE)) == 3
    w = df[df["instrument_id"] == "SPXO.SPXW.2020-11-18.P.3350.5"]
    assert w["option_root"].tolist() == ["SPXW", "SPXW"] and w["strike"].tolist() == [3350.5, 3350.5]
    assert w["days_to_expiry"].tolist() == [1, 0] and w["settlement_time"].tolist() == ["PM", "PM"]
    first = w.iloc[0]
    assert pd.isna(first["bid"]) and pd.isna(first["bid_size"]) and first["ask"] == 0.5 and first["iv_flag"] == 2
    s = df[df["instrument_id"] == "SPXO.SPX.2020-11-20.C.3400"].iloc[0]
    assert (s["close"], s["volume"], s["open_interest"], s["delta"], s["style"]) == (30.1, 9, 100, 0.6, "E")
    assert str(s["last_trade_date"]) == "2020-11-17" and str(s["expiry_date"]) == "2020-11-20"
    k = df[df["instrument_id"] == "OPT.KO.2020-11-20.P.47.5"].iloc[0]
    assert (k["option_root"], k["cp_flag"], k["strike"], k["style"]) == ("KO", "P", 47.5, "A")
    files = sorted(p.relative_to(built["base"] / "canonical").as_posix()
                   for p in (built["base"] / "canonical" / ing.EOD_TABLE).rglob("*.parquet"))
    assert files == [f"options_eod/series={k}/year=2020/part-000000.parquet"
                     for k in ("KO.2020-11", "SPX.2020-11", "SPXW.2020-11", "SPY.2020-11")]
    src = m["sources"][ing.EOD_SOURCE]
    assert src["kind"] == "ASSUMED" and src["assumed_delay_seconds"] == 86401 and src["table"] == ing.EOD_TABLE
    r = src["reader"]
    assert r["rows_raw"] == 10 and r["rows_kept"] == 6 and r["rows_quarantined"] == 4
    assert r["raw_checksum_list"] == "historicaldata_net/SHA256SUMS"
    assert r["rows_quarantined_by_root"] == {"None": {"unparsable_contract": 1},
                                             "SPX": {"contract_field_mismatch": 1, "crossed_quote": 1, "partial_null_ohlc": 1}}
    assert f"{ing.EOD_DIR}/manifest.json" in m["raw_files"] and f"{ing.EOD_DIR}/2020-11-17_options.csv" in m["raw_files"]
    q = pq.read_table(built["base"] / "quarantine" / "quarantine.parquet").to_pandas()
    qe = q[q["source"] == ing.EOD_SOURCE].sort_values("source_seq")
    assert qe["raw_row_ref"].tolist() == [f"{ing.EOD_DIR}/2020-11-17_options.csv#row={i}" for i in (3, 4, 5, 6)]
    assert qe["instrument_id"].tolist()[2] == "SPX20121" and (qe["table"] == ing.EOD_TABLE).all()
    assert qe[qe["reason"] == "crossed_quote"][["bid", "ask"]].values.tolist() == [[5.0, 4.0]]
    # rates: the null 30Y tenor of 11-17 is skipped; 11-18 carries the vendor's carry-forward date
    rt = st.as_of(FAR, None, None, table=ing.RATES_TABLE)
    assert len(rt) == 13 and m["sources"][ing.RATES_SOURCE]["reader"]["null_tenors_skipped"] == 1
    y30 = rt[rt["instrument_id"] == "RATES.USD.30Y"]
    assert y30["rate_pct"].tolist() == [1.6] and str(y30["carried_forward_from"].iloc[0]) == "2020-11-17"
    # A10: informational comparison only (two contract-days, neither close nor volume equal), never a break
    rep = json.loads((built["base"] / "snapshots" / f"{m['snapshot_id']}.recon.json").read_text())
    o = rep["informational"]["options_daily_vs_options_eod"]
    assert (o["both_traded"], o["volume_equal"], o["close_exact"], o["close_within_1_tick"]) == (2, 0, 0, 0)
    assert o["window"] == ["2020-11-17", "2020-11-18"] and not any("SPXO" in str(b.get("instrument")) for b in rep["breaks"])
