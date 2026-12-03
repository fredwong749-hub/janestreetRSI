"""Synthetic options_quotes_marks fixtures and quote-fill scenarios (INFRA-B-000008). Docs: docs/infra/scenarios.md
'Options: quote fills' and docs/infra/engine.md 'Options: quote fills (INFRA-B-000008)'.

``options_quotes_marks`` is owned by INFRA-A-000012 (src/data/schema.py). Until that branch is merged this module
registers a test-only TableSpec that follows the SHARED CONTRACT (contract columns + the five option columns + bid, ask,
bid_size, ask_size, last_price, last_size + sample) with ``TABLES.setdefault``: once the real spec exists it wins.

Every scenario returns ``(expected, actual, ctx)``; ``expected`` is HAND-COMPUTED from the fixture numbers below (the
arithmetic is in each docstring and in docs/infra/scenarios.md), never copied from the engine. Dates are May 2025
(EDT = UTC-4): the 09:31 ET open sample is 13:31 UTC, the 16:15 ET close sample 20:15 UTC, the nominal daily-row
open 09:30 ET = 13:30 UTC. Purchased (quoted) days in the fixture: 2025-05-16 (the May SET expiry Friday) and
2025-05-19 (the next trading day, the cycle's entry day), plus 2025-06-20 (the June expiry date, ignored for the AM
option). Every other date has no quote rows.
"""
from __future__ import annotations

import datetime as dt
import math
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa

from src.backtest.event_driven import run
from src.backtest.options import parse_option_id
from src.backtest.scenarios import FAR, ScriptAt, _actual, _bars, _eq
from src.backtest.strategy_api import BUY, SELL, Order
from src.data.schema import TABLES, TableSpec, _f
from tests.fixtures.options_scenarios import _index_fixture, make_store, option_rows

QUOTE_TABLE = "options_quotes_marks"
QUOTE_SOURCE = "databento.opra.spx_cbbo_1m"
OPTIONS_QUOTES_MARKS_FIXTURE_SPEC = TableSpec(
    QUOTE_TABLE,
    (
        _f("option_root", pa.string()), _f("expiry_date", pa.date32()), _f("cp_flag", pa.string()),
        _f("strike", pa.float64()), _f("days_to_expiry", pa.int32()),
        _f("bid", pa.float64()), _f("ask", pa.float64()), _f("bid_size", pa.int32()), _f("ask_size", pa.int32()),
        _f("last_price", pa.float64()), _f("last_size", pa.int32()), _f("sample", pa.string()),
    ),
    "TEST FIXTURE (INFRA-B-000008) mirroring the shared options_quotes_marks contract; the real spec is INFRA-A-000012's.",
)
TABLES.setdefault(QUOTE_TABLE, OPTIONS_QUOTES_MARKS_FIXTURE_SPEC)

SAMPLE_UTC = {"open": "13:31", "close": "20:15"}  # EDT: 09:31 / 16:15 ET


def quote_rows(inst: str, rows: list[tuple[Any, ...]], *, seq0: int = 0) -> pd.DataFrame:
    """options_quotes_marks rows: (NY date, sample 'open'|'close', bid, ask[, UTC 'HH:MM']); event_time = the sample
    minute (default 09:31 / 16:15 EDT; the 2025 amendment: open = first sample in 09:31-09:35 ET, close = last in
    16:00-16:15 ET, so a row may carry another minute), available_ts = event_time + 1 s (shared contract, ASSUMED)."""
    oid = parse_option_id(inst)
    ev = pd.DatetimeIndex([pd.Timestamp(f"{r[0]}T{r[4] if len(r) > 4 else SAMPLE_UTC[r[1]]}:00Z") for r in rows]).as_unit("us")
    av = ev + pd.Timedelta(seconds=1)
    return pd.DataFrame({
        "instrument_id": inst, "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
        "knowledge_from": av, "knowledge_to": FAR, "source": QUOTE_SOURCE, "source_seq": range(seq0, seq0 + len(rows)),
        "option_root": oid.root, "expiry_date": [oid.expiry] * len(rows), "cp_flag": oid.cp, "strike": oid.strike,
        "days_to_expiry": [(oid.expiry - dt.date.fromisoformat(r[0])).days for r in rows],
        "bid": [float(r[2]) for r in rows], "ask": [float(r[3]) for r in rows],
        "bid_size": [10] * len(rows), "ask_size": [10] * len(rows),
        "last_price": [float("nan")] * len(rows), "last_size": [0] * len(rows), "sample": [r[1] for r in rows],
    })


def make_quote_store(tmp: str | Path, name: str, options: list[pd.DataFrame], quotes: list[pd.DataFrame],
                     bars: list[pd.DataFrame] | None = None) -> Any:
    from src.data.store import Store

    st = make_store(tmp, name, options, _index_fixture(), bars)
    root = Path(tmp) / name / "canonical"
    Store(root).append(pd.concat(quotes, ignore_index=True), table=QUOTE_TABLE)
    return Store(root)


def qspec(name: str, quotes: bool = True) -> dict[str, Any]:
    d: dict[str, Any] = {"name": name, "table": "options_daily", "bar_seconds": 86400}
    if quotes:
        d["quotes"] = QUOTE_TABLE
    return d


def qcfg(instruments: list[Any], start: str, end: str, **over: Any) -> dict[str, Any]:
    c: dict[str, Any] = {"instruments": instruments, "start": start, "end": end, "frictionless": True,
                         "allow_unregistered_snapshot": True, "risk": {"max_abs_position": 5, "max_order_qty": 5},
                         "fill": {"max_wait_bars": 60}}
    c.update(over)
    return c


REAL = {"path": "configs/costs.yaml", "version": "costs-1.4.0"}

# ---------------------------------------------------------------------------------------------- fixture numbers
Q_C = "SPXO.SPX.2025-06-20.C.6000"     # AM-settled June monthly; trades its last on 06-18 (06-19 holiday)
Q_C_ROWS = [("2025-05-15", 60.00, 62.00, 58.00, 61.00, 900), ("2025-05-16", 62.00, 66.00, 61.00, 65.00, 1100),
            ("2025-05-19", 64.00, 70.00, 63.00, 68.00, 1500), ("2025-05-20", 67.00, 69.00, 60.00, 62.00, 1200),
            ("2025-05-21", 61.00, 63.00, 55.00, 56.00, 800), ("2025-06-18", 20.00, 24.00, 18.00, 22.00, 3000)]
Q_C_QUOTES = [("2025-05-16", "open", 63.40, 64.20), ("2025-05-16", "close", 64.60, 65.40),
              ("2025-05-19", "open", 66.10, 66.90), ("2025-05-19", "close", 67.50, 68.30),
              # the June expiry date: an AM option stopped trading the day before; the stream ignores these
              ("2025-06-20", "open", 9.80, 10.60), ("2025-06-20", "close", 9.90, 10.70)]
Q_W = "SPXO.SPX.2025-06-20.C.6800"     # deep OTM wing: no bid on the entry day
Q_W_ROWS = [("2025-05-15", 0.20, 0.25, 0.15, 0.20, 50), ("2025-05-16", 0.15, 0.20, 0.10, 0.15, 40),
            ("2025-05-19", 0.10, 0.10, 0.05, 0.05, 20), ("2025-05-20", 0.10, 0.15, 0.05, 0.10, 30)]
Q_W_QUOTES = [("2025-05-16", "open", 0.05, 0.15), ("2025-05-16", "close", 0.05, 0.15),
              ("2025-05-19", "open", 0.00, 0.10), ("2025-05-19", "close", 0.00, 0.10)]
SET_0620 = 6010.25

# hand cost numbers of the 05-19 09:31 quote buy (real costs): mid (66.10 + 66.90) / 2 = 66.50; ADV = (900 + 1100)/2
# = 1000 (rows dated before 05-19); sigma = fallback 0.01 (2 closes <= min_days 5) floored at 0.05
Q_MID = (66.10 + 66.90) / 2
Q_HALF = (66.90 - 66.10) / 2 * 100                                  # 40.00
Q_IMPACT = 0.05 * math.sqrt(1 / 1000) * Q_MID * 100                  # sqrt Y=1 = 10.514573...
Q_FEES = 0.83 + 0.05 + 0.65                                         # 1.53 (costs-1.4.0; 1.30 before)
# want = 66.50 + (40.00 + 10.51) / 100 = 67.005 > ask -> clipped to the ask 66.90; the impact is cost_as_cash


def option_quote_fill_am_expiry(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Long 1 SPXO.SPX.2025-06-20.C.6000 bought at the 09:31 ask of the entry day 05-19, real costs (costs-1.2.0),
    held to the AM SET. Decision on the 05-16 row event (ctx.now = Sat 05-17 00:00:01 UTC): fill opportunities of the
    contract in event order are 05-15 row, 05-16 open sample, 05-19 open sample, 05-20 row, 05-21 row, 06-18 row (the
    05-16 / 05-19 rows are not opportunities: those dates have an open sample); the first one at or after 05-17
    00:00:01 is the 05-19 13:31 UTC open sample -> buy 1 @ ask 66.90, ts 05-19 13:31 UTC, quote_source cbbo,
    half_spread (66.90 - 66.10)/2 * 100 = 40.00, impact 0.05 * sqrt(1/1000) * 66.50 * 100 = 10.514573 (cost_as_cash),
    fees 1.53.
    Settlements (20:15 UTC = 16:15 EDT): 05-15 row trade close 61.00 (position 0); 05-16 close sample mid
    (64.60 + 65.40)/2 = 65.00 (position 0, cbbo); 05-19 close mid (67.50 + 68.30)/2 = 67.90 (cbbo):
    (67.90 - 66.90) * 100 - 1.53 - 10.514573 = 87.955427; 05-20 trade close 62.00: (62.00 - 67.90) * 100 = -590;
    05-21 56.00: -600; 06-18 22.00: -3400; the 06-20 samples are ignored (AM expiry date); synthetic expiry event
    06-21 00:00:01: payoff max(6010.25 - 6000, 0) = 10.25, sell 1 @ 10.25, ts 06-20 20:15: (10.25 - 22) * 100 = -1175.
    Net = (10.25 - 66.90) * 100 - 1.53 - 10.514573 = -5677.044573; costs_paid 40.00 + 10.514573 + 1.53."""
    st = make_quote_store(tmp, "option_quote_fill_am_expiry", [option_rows(Q_C, Q_C_ROWS)], [quote_rows(Q_C, Q_C_QUOTES)])
    decisions = [("2025-05-17T00:00:01", BUY, 1)]
    cfg = qcfg([qspec(Q_C)], "2025-05-15", "2025-06-20", frictionless=False, costs=REAL)
    res = run(ScriptAt({t: [Order(Q_C, s, q)] for t, s, q in decisions}), "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": (10.25 - 66.90) * 100 - Q_FEES - Q_IMPACT, "final_positions": {}, "n_expiry_settled": 1,
        "fills_by_instrument": [("2025-05-19T13:31", Q_C, "buy", 1, 66.90), ("2025-06-20T20:15", Q_C, "sell", 1, 10.25)],
        "quote_sources": ["cbbo", "expiry"],
        "settlements_by_instrument": [("2025-05-15T20:15", Q_C, 61.00, "daily"), ("2025-05-16T20:15", Q_C, 65.00, "daily"),
                                      ("2025-05-19T20:15", Q_C, 67.90, "daily"), ("2025-05-20T20:15", Q_C, 62.00, "daily"),
                                      ("2025-05-21T20:15", Q_C, 56.00, "daily"), ("2025-06-18T20:15", Q_C, 22.00, "daily"),
                                      ("2025-06-20T20:15", Q_C, 10.25, "expiry")],
        "mark_sources": ["trade_close", "cbbo", "cbbo", "trade_close", "trade_close", "trade_close", "payoff"],
        "pnl_daily": {"2025-05-15": 0.0, "2025-05-16": 0.0, "2025-05-19": (67.90 - 66.90) * 100 - Q_FEES - Q_IMPACT,
                      "2025-05-20": -590.0, "2025-05-21": -600.0, "2025-06-18": -3400.0, "2025-06-20": -1175.0},
        "costs_paid": Q_HALF + Q_IMPACT + Q_FEES,
        "spread_cost_by_quote_source": {"cbbo": Q_HALF, "expiry": 0.0},
        "order_status": ["filled"],
    }
    return expected, _qact(res, Q_C), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": Q_C}


def option_quote_no_bid(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Deep OTM wing SPXO.SPX.2025-06-20.C.6800, frictionless (a quote fill is still at the ask / bid; all cost
    fields 0). Buy 1 decided on the 05-15 row event (now 05-16 00:00:01): first opportunity = the 05-16 open sample
    -> buy @ ask 0.15, ts 05-16 13:31. Sell 1 decided on the 05-16 row event (now 05-17 00:00:01): eligible at the
    05-19 open sample, bid 0.00 -> NOT fillable (no_bid; n_no_bid_waits 1), the order waits; the next opportunity is
    the 05-20 daily row (05-20 has no quotes) -> proxy fill at its open 0.10, ts 05-20 13:30, quote_source proxy.
    Settlements: 05-15 trade close 0.20 (position 0) 0; 05-16 close mid (0.05 + 0.15)/2 = 0.10: (0.10 - 0.15) * 100
    = -5; 05-19 close bid 0 -> ask/2 = 0.05: (0.05 - 0.10) * 100 = -5; 05-20 the sell realises (0.10 - 0.05) * 100 =
    +5, then the row settles at its close 0.10 with position 0. Net = (0.10 - 0.15) * 100 = -5."""
    st = make_quote_store(tmp, "option_quote_no_bid", [option_rows(Q_W, Q_W_ROWS)], [quote_rows(Q_W, Q_W_QUOTES)])
    decisions = [("2025-05-16T00:00:01", BUY, 1), ("2025-05-17T00:00:01", SELL, 1)]
    cfg = qcfg([qspec(Q_W)], "2025-05-15", "2025-05-21")
    res = run(ScriptAt({t: [Order(Q_W, s, q)] for t, s, q in decisions}), "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": -5.0, "final_positions": {}, "n_expiry_settled": 0,
        "fills_by_instrument": [("2025-05-16T13:31", Q_W, "buy", 1, 0.15), ("2025-05-20T13:30", Q_W, "sell", 1, 0.10)],
        "quote_sources": ["cbbo", "proxy"],
        "settlements_by_instrument": [("2025-05-15T20:15", Q_W, 0.20, "daily"), ("2025-05-16T20:15", Q_W, 0.10, "daily"),
                                      ("2025-05-19T20:15", Q_W, 0.05, "daily"), ("2025-05-20T20:15", Q_W, 0.10, "daily")],
        "mark_sources": ["trade_close", "cbbo", "cbbo", "trade_close"],
        "pnl_daily": {"2025-05-15": 0.0, "2025-05-16": -5.0, "2025-05-19": -5.0, "2025-05-20": 5.0},
        "costs_paid": 0.0, "n_no_bid_waits": 1,
        "order_status": ["filled", "filled"],
    }
    return expected, _qact(res, Q_W), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": Q_W}


# proxy exit of option_quote_mixed_days on the 05-21 row: premium for the quote = the row close 56.00, bucket rth_open:
# half spread max(0.10, 0.02 * 56.00) * 100 = 112.00; ADV = (900 + 1100 + 1500 + 1200)/4 = 1175; sigma fallback
# floored at 0.05: impact 0.05 * sqrt(1/1175) * 56.00 * 100; price 61.00 - (112.00 + impact)/100 (inside [55, 63])
P_HALF = max(0.10, 0.02 * 56.00) * 100
P_IMPACT = 0.05 * math.sqrt(1 / 1175) * 56.00 * 100
P_PX = 61.00 - (P_HALF + P_IMPACT) / 100


def option_quote_mixed_days(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """The call of option_quote_fill_am_expiry, real costs: entry on the purchased day 05-19 at the 09:31 ask 66.90
    (cbbo, as there), exit on an UNpurchased day through the proxy. Sell decided on the 05-19 row event (now 05-20
    00:00:01): the 05-20 row is labelled 05-20 00:00 < now, so the first opportunity is the 05-21 row -> proxy fill
    at 61.00 - (112.00 + 0.05 * sqrt(1/1175) * 56.00 * 100)/100 = 59.79831..., ts 05-21 13:30, fees 1.53.
    pnl_daily: 05-15 0; 05-16 0; 05-19 (67.90 - 66.90) * 100 - 1.53 - 10.514573 = 87.955427; 05-20 (62 - 67.90) * 100
    = -590; 05-21 (P_PX - 62.00) * 100 - 1.53 (position 0 at the 56.00 settlement). Run 05-15..05-22.
    Net = (P_PX - 66.90) * 100 - 3.06 - 10.514573. Spread cost by source: cbbo 40.00, proxy 112.00."""
    st = make_quote_store(tmp, "option_quote_mixed_days", [option_rows(Q_C, Q_C_ROWS)], [quote_rows(Q_C, Q_C_QUOTES)])
    decisions = [("2025-05-17T00:00:01", BUY, 1), ("2025-05-20T00:00:01", SELL, 1)]
    cfg = qcfg([qspec(Q_C)], "2025-05-15", "2025-05-22", frictionless=False, costs=REAL)
    res = run(ScriptAt({t: [Order(Q_C, s, q)] for t, s, q in decisions}), "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": (P_PX - 66.90) * 100 - 2 * Q_FEES - Q_IMPACT, "final_positions": {}, "n_expiry_settled": 0,
        "fills_by_instrument": [("2025-05-19T13:31", Q_C, "buy", 1, 66.90), ("2025-05-21T13:30", Q_C, "sell", 1, P_PX)],
        "quote_sources": ["cbbo", "proxy"],
        "settlements_by_instrument": [("2025-05-15T20:15", Q_C, 61.00, "daily"), ("2025-05-16T20:15", Q_C, 65.00, "daily"),
                                      ("2025-05-19T20:15", Q_C, 67.90, "daily"), ("2025-05-20T20:15", Q_C, 62.00, "daily"),
                                      ("2025-05-21T20:15", Q_C, 56.00, "daily")],
        "mark_sources": ["trade_close", "cbbo", "cbbo", "trade_close", "trade_close"],
        "pnl_daily": {"2025-05-15": 0.0, "2025-05-16": 0.0, "2025-05-19": (67.90 - 66.90) * 100 - Q_FEES - Q_IMPACT,
                      "2025-05-20": -590.0, "2025-05-21": (P_PX - 62.00) * 100 - Q_FEES},
        "costs_paid": Q_HALF + Q_IMPACT + Q_FEES + P_HALF + P_IMPACT + Q_FEES,
        "spread_cost_by_quote_source": {"cbbo": Q_HALF, "proxy": P_HALF},
        "order_status": ["filled", "filled"],
    }
    return expected, _qact(res, Q_C), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": Q_C}


ES_Q_ROWS = [("2025-05-16T13:30", 5950, 5952, 1), ("2025-05-16T13:31", 5952, 5955, 1),
             ("2025-05-19T13:30", 5960, 5962, 1), ("2025-05-19T13:31", 5962, 5964, 1),
             ("2025-05-20T13:30", 5940, 5935, 1), ("2025-05-20T13:31", 5935, 5930, 1)]


def option_quote_with_es_hedge(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """One book: ES.c.0 (bars_1m, 61 s delay; listed first) + the quoted call Q_C, frictionless, run 05-15..05-21.
    Both orders on the option's 05-16 row event (now Sat 05-17 00:00:01; ES printed 05-16, so not no_bars_yet).
    05-19 13:31:01 UTC is a TIE: the ES 13:30 bar and the option's 09:31 ET open sample are both visible then; the
    clock orders ties by config order, so ES fills first (buy @ 5960, ts 13:30), then the option at the ask 66.90
    (ts 13:31; frictionless: all cost fields 0).
    pnl_daily by New York date of the settlement instant:
      05-15 option trade close 61.00, position 0 -> 0
      05-16 ES 5955 (13:31, position 0) 0; option cbbo 65.00 (position 0) 0 -> 0
      05-19 ES (5964 - 5960) * 50 = +200 at 13:31; option cbbo mid 67.90: (67.90 - 66.90) * 100 = +100 -> +300
      05-20 ES (5930 - 5964) * 50 = -1700 (run end settles the open session); option trade close 62.00:
            (62.00 - 67.90) * 100 = -590 -> -2290
    Net -1990 = ES (5930 - 5960) * 50 = -1500 + option (62.00 - 66.90) * 100 = -490. Final positions ES 1, option 1."""
    bars = [_bars("ES.c.0", "ES.c.0", ES_Q_ROWS, tick=1.0)]
    st = make_quote_store(tmp, "option_quote_with_es_hedge", [option_rows(Q_C, Q_C_ROWS)], [quote_rows(Q_C, Q_C_QUOTES)], bars)
    decisions = [("2025-05-17T00:00:01", BUY, 1)]
    script = ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1), Order("ES.c.0", BUY, 1)]})
    cfg = qcfg(["ES.c.0", qspec(Q_C)], "2025-05-15", "2025-05-21")
    res = run(script, "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": -1990.0, "final_positions": {"ES.c.0": 1, Q_C: 1}, "n_expiry_settled": 0,
        "pnl_by_instrument": {"ES.c.0": (5930 - 5960) * 50.0, Q_C: (62.00 - 66.90) * 100},
        "fills_by_instrument": [("2025-05-19T13:30", "ES.c.0", "buy", 1, 5960.0), ("2025-05-19T13:31", Q_C, "buy", 1, 66.90)],
        "quote_sources": ["bar", "cbbo"],
        "settlements_by_instrument": [("2025-05-15T20:15", Q_C, 61.00, "daily"),
                                      ("2025-05-16T13:31", "ES.c.0", 5955.0, "daily"), ("2025-05-16T20:15", Q_C, 65.00, "daily"),
                                      ("2025-05-19T13:31", "ES.c.0", 5964.0, "daily"), ("2025-05-19T20:15", Q_C, 67.90, "daily"),
                                      ("2025-05-20T13:31", "ES.c.0", 5930.0, "daily"), ("2025-05-20T20:15", Q_C, 62.00, "daily")],
        "mark_sources": ["trade_close", "bar", "cbbo", "bar", "cbbo", "bar", "trade_close"],
        "pnl_daily": {"2025-05-15": 0.0, "2025-05-16": 0.0, "2025-05-19": 300.0, "2025-05-20": -2290.0},
        "costs_paid": 0.0,
        "order_status": ["filled", "filled"],
    }
    es_daily_hand = {"2025-05-16": 0.0, "2025-05-19": 200.0, "2025-05-20": -1700.0}
    return expected, _qact(res, Q_C), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": Q_C,
                                       "es_daily_hand": es_daily_hand}


def _qact(res: Any, inst: str) -> dict[str, Any]:
    a = _actual(res, inst)
    a["costs_paid"] = float(res.stats["costs_paid"])
    a["quote_sources"] = [str(x) for x in res.fills["quote_source"]]
    a["mark_sources"] = [str(x) for x in res.settlements["mark_source"]]
    q = res.stats["quotes"]
    a["spread_cost_by_quote_source"] = {k: float(v) for k, v in q["spread_cost_by_quote_source"].items()}
    a["n_no_bid_waits"] = int(q["n_no_bid_waits"])
    return a


QUOTE_SCENARIOS = {
    "option_quote_fill_am_expiry": option_quote_fill_am_expiry,
    "option_quote_no_bid": option_quote_no_bid,
    "option_quote_mixed_days": option_quote_mixed_days,
    "option_quote_with_es_hedge": option_quote_with_es_hedge,
}


def run_quote_scenario(name: str, tmp: str | Path) -> dict[str, Any]:
    expected, full, ctx = QUOTE_SCENARIOS[name](tmp)
    actual = {k: full.get(k) for k in expected}
    return {"expected": expected, "actual": actual, "match": _eq(expected, actual), "actual_full": full, "ctx": ctx}
