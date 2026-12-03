"""Synthetic options_daily fixtures and option scenarios (INFRA-B-000007). Docs: docs/infra/scenarios.md 'Options'.

``options_daily`` is owned by INFRA-A-000011 (src/data/schema.py). Until that branch is merged this module registers a
fixture TableSpec that follows the SHARED CONTRACT word for word (contract columns + open/high/low/close/volume +
option_root, expiry_date, cp_flag, strike, days_to_expiry; NO session_phase, NO contract_id) with ``setdefault``: once
the real spec exists it wins and nothing here changes it.

Every scenario builds a tiny Store under ``tmp_dir/<name>/canonical``, runs ``event_driven.run`` with a scripted
strategy and returns ``(expected, actual, ctx)``; ``expected`` is HAND-COMPUTED from the fixture numbers (the
arithmetic is in each docstring and in docs/infra/scenarios.md), never copied from the engine.
"""
from __future__ import annotations

import datetime as dt
import math
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa

from src.backtest.event_driven import ExpiryError, run
from src.backtest.options import OPTION_SOURCE, OPTION_TABLE, parse_option_id
from src.backtest.scenarios import FAR, ScriptAt, _actual, _bars, _eq
from src.backtest.strategy_api import BUY, SELL, Order
from src.data.schema import TABLES, TableSpec, _f

OPTIONS_DAILY_FIXTURE_SPEC = TableSpec(
    OPTION_TABLE,
    (
        _f("open", pa.float64()), _f("high", pa.float64()), _f("low", pa.float64()),
        _f("close", pa.float64()), _f("volume", pa.int64()),
        _f("option_root", pa.string()), _f("expiry_date", pa.date32()), _f("cp_flag", pa.string()),
        _f("strike", pa.float64()), _f("days_to_expiry", pa.int32()),
    ),
    "TEST FIXTURE (INFRA-B-000007) mirroring the shared options_daily contract; the real spec is INFRA-A-000011's.",
)
TABLES.setdefault(OPTION_TABLE, OPTIONS_DAILY_FIXTURE_SPEC)

DAILY_DELAY = pd.Timedelta(seconds=86_401)  # available_ts = next UTC day 00:00 + 1 s (shared contract)


def option_rows(inst: str, rows: list[tuple[str, float, float, float, float, int]], *, seq0: int = 0,
                expiry_override: str | None = None) -> pd.DataFrame:
    """options_daily rows: (UTC date, open, high, low, close, volume); option columns from the id."""
    oid = parse_option_id(inst)
    ev = pd.DatetimeIndex([pd.Timestamp(r[0] + "T00:00:00Z") for r in rows]).as_unit("us")
    av = ev + DAILY_DELAY
    exp = dt.date.fromisoformat(expiry_override) if expiry_override else oid.expiry
    return pd.DataFrame({
        "instrument_id": inst, "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
        "knowledge_from": av, "knowledge_to": FAR, "source": OPTION_SOURCE, "source_seq": range(seq0, seq0 + len(rows)),
        "open": [float(r[1]) for r in rows], "high": [float(r[2]) for r in rows], "low": [float(r[3]) for r in rows],
        "close": [float(r[4]) for r in rows], "volume": [int(r[5]) for r in rows],
        "option_root": oid.root, "expiry_date": [exp] * len(rows), "cp_flag": oid.cp, "strike": oid.strike,
        "days_to_expiry": [(oid.expiry - dt.date.fromisoformat(r[0])).days for r in rows],
    })


def index_rows(inst: str, rows: list[tuple[str, float]], *, avail: str, event: str | None = None,
               seq0: int = 0) -> pd.DataFrame:
    """index_daily flat rows (open = high = low = close), available at ``avail`` (UTC HH:MM) on the same date."""
    ev = pd.DatetimeIndex([pd.Timestamp(r[0] + "T00:00:00Z") for r in rows]).as_unit("us")
    av = pd.DatetimeIndex([pd.Timestamp(f"{r[0]}T{avail}:00Z") for r in rows]).as_unit("us")
    v = [float(r[1]) for r in rows]
    return pd.DataFrame({
        "instrument_id": inst, "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
        "knowledge_from": av, "knowledge_to": FAR, "source": "scenario.synthetic", "source_seq": range(seq0, seq0 + len(rows)),
        "open": v, "high": v, "low": v, "close": v, "event": event, "session_phase": "rth",
    })


def make_store(tmp: str | Path, name: str, options: list[pd.DataFrame], index: list[pd.DataFrame],
               bars: list[pd.DataFrame] | None = None) -> Any:
    from src.data.store import Store

    root = Path(tmp) / name / "canonical"
    root.mkdir(parents=True, exist_ok=True)
    s = Store(root)
    s.append(pd.concat(options, ignore_index=True), table=OPTION_TABLE)
    if index:
        s.append(pd.concat(index, ignore_index=True), table="index_daily")
    if bars:
        frame = pd.concat(bars, ignore_index=True)
        frame["source_seq"] = range(len(frame))
        s.append(frame, table="bars_1m")
    return Store(root)


def opt_cfg(instruments: list[Any], start: str, end: str, **over: Any) -> dict[str, Any]:
    c: dict[str, Any] = {"instruments": instruments, "start": start, "end": end, "frictionless": True,
                         "allow_unregistered_snapshot": True, "risk": {"max_abs_position": 5, "max_order_qty": 5},
                         "fill": {"max_wait_bars": 60}}
    c.update(over)
    return c


def spec(name: str) -> dict[str, Any]:
    return {"name": name, "table": OPTION_TABLE, "bar_seconds": 86400}


# ---------------------------------------------------------------------------------------------- the fixtures
SPX_C = "SPXO.SPX.2025-06-20.C.6000"     # AM-settled monthly, expiry Friday 2025-06-20 (third Friday)
SPXW_P = "SPXO.SPXW.2025-06-18.P.6000"   # PM-settled, expiry Wednesday 2025-06-18
SPXW_C = "SPXO.SPXW.2025-06-18.C.6100"   # PM-settled, expires out of the money

# SPX AM call: trading in an AM-settled SPX option ends the business day before expiry (Thu 06-19 is Juneteenth, a
# market holiday), so the last row is Wed 06-18 and the final settlement comes from the synthetic expiry event.
SPX_C_ROWS = [("2025-06-12", 28.00, 29.00, 27.00, 28.50, 800), ("2025-06-13", 29.00, 31.50, 28.50, 31.00, 1200),
              ("2025-06-16", 32.00, 36.00, 31.50, 35.00, 2000), ("2025-06-17", 34.00, 35.00, 25.00, 26.00, 1500),
              ("2025-06-18", 25.00, 27.00, 20.00, 22.00, 3000)]
SET_0620 = 6010.25
SPXW_P_ROWS = [("2025-06-13", 9.00, 10.00, 8.50, 9.50, 4000), ("2025-06-16", 12.00, 13.00, 9.50, 10.00, 5000),
               ("2025-06-17", 11.00, 16.00, 10.50, 15.00, 6000), ("2025-06-18", 14.00, 25.00, 5.00, 19.00, 9000)]
SPXW_C_ROWS = [("2025-06-13", 3.50, 3.80, 3.00, 3.20, 3000), ("2025-06-16", 3.00, 3.20, 2.40, 2.50, 4000),
               ("2025-06-17", 2.40, 2.60, 1.10, 1.20, 5000), ("2025-06-18", 1.00, 1.10, 0.05, 0.05, 8000)]
SPX_CLOSE_0618 = 5980.50


def _index_fixture(set_dates: list[tuple[str, float]] | None = None) -> list[pd.DataFrame]:
    sets = [("2025-05-16", 5950.00), ("2025-06-20", SET_0620)] if set_dates is None else set_dates
    return [index_rows("SPX.SET", sets, avail="14:30", event="SPX_SET_MONTHLY"),            # 10:30 EDT (ASSUMED)
            index_rows("SPX", [("2025-06-16", 6030.00), ("2025-06-17", 6000.00), ("2025-06-18", SPX_CLOSE_0618)],
                       avail="20:15")]


def spx_call_am_expiry(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Buy 1 SPXO.SPX.2025-06-20.C.6000 ($100/pt), real costs (configs/costs.yaml costs-1.2.0; SPXO proxy numbers as 1.1.0), hold to the AM SET.
    Decision on the 06-13 row event (ctx.now = 06-14 00:00:01 UTC) -> eligible from the first row labelled >= that =
    the 06-16 row, fill at its open 32.00, ts 06-16 09:30 EDT = 13:30 UTC.
    Cost quote (price = the row's close 35.00, bucket rth_open): ADV = mean volume of the previous rows (800 + 1200) / 2
    = 1000 (cap floor(0.10 * 1000) = 100 >= 1); sigma = fallback 0.01 (2 closes <= min_days) floored at 0.05;
      half spread = max(1 tick (0.10 at >= 3.00), 0.02 * 35.00 = 0.70) * 100 = 70.00
      impact sqrt Y=1 = 0.05 * sqrt(1/1000) * 35.00 * 100 = 5.533985905294664  (> Almgren 0.49)
      fees = 0.83 + 0.05 + 0.65 = 1.53 (costs-1.4.0 sourced SPXO exchange fee; 1.30 before)
      fill price = 32.00 + (70.00 + 5.533985905294664) / 100 = 32.75533985905295 (inside [31.50, 36.00])
    Daily settlement at the close: 06-16 (35.00 - 32.75533985905295) * 100 - 1.53 = 222.936014094705;
    06-17 (26 - 35) * 100 = -900; 06-18 (22 - 26) * 100 = -400. Last row 06-18 < expiry 06-20: synthetic expiry event
    (06-21 00:00:01 UTC), payoff = max(SET 6010.25 - 6000, 0) = 10.25, settlement fill sell 1 @ 10.25, ts 06-20 16:15
    EDT = 20:15 UTC: 06-20 (10.25 - 22) * 100 = -1175. Net = (10.25 - 32.75533985905295) * 100 - 1.53
    = -2252.063985905295; costs_paid = 77.06398590529466."""
    st = make_store(tmp, "spx_call_am_expiry", [option_rows(SPX_C, SPX_C_ROWS)], _index_fixture())
    decisions = [("2025-06-14T00:00:01", BUY, 1)]
    cfg = opt_cfg([spec(SPX_C)], "2025-06-12", "2025-06-20", frictionless=False,
                  costs={"path": "configs/costs.yaml", "version": "costs-1.4.0"})
    res = run(_script(decisions, SPX_C), "scenario", cfg, 1, store=st)
    px = 32.00 + (70.00 + 0.05 * math.sqrt(1 / 1000) * 35.00 * 100) / 100
    expected = {
        "net_pnl": (10.25 - px) * 100 - 1.53, "final_positions": {}, "n_expiry_settled": 1,
        "fills_by_instrument": [("2025-06-16T13:30", SPX_C, "buy", 1, px), ("2025-06-20T20:15", SPX_C, "sell", 1, 10.25)],
        "settlements_by_instrument": [("2025-06-12T20:15", SPX_C, 28.50, "daily"), ("2025-06-13T20:15", SPX_C, 31.00, "daily"),
                                      ("2025-06-16T20:15", SPX_C, 35.00, "daily"), ("2025-06-17T20:15", SPX_C, 26.00, "daily"),
                                      ("2025-06-18T20:15", SPX_C, 22.00, "daily"), ("2025-06-20T20:15", SPX_C, 10.25, "expiry")],
        "pnl_daily": {"2025-06-12": 0.0, "2025-06-13": 0.0, "2025-06-16": (35.00 - px) * 100 - 1.53,
                      "2025-06-17": -900.0, "2025-06-18": -400.0, "2025-06-20": -1175.0},
        "costs_paid": 70.00 + 0.05 * math.sqrt(1 / 1000) * 35.00 * 100 + 1.53,
        "order_status": ["filled"],
    }
    return expected, _act(res, SPX_C), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": SPX_C}


def spxw_put_pm_expiry(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Short 1 SPXO.SPXW.2025-06-18.P.6000 to the PM close, frictionless; run end 06-19 so the expiry-date row (visible
    06-19 00:00:01 UTC) is streamed. Sell on the 06-13 row event (now 06-14 00:00:01) -> eligible from the first row
    labelled >= that = 06-16 -> fills at its open 12.00 (ts 13:30 UTC; the premium 1200 is received in cash).
    06-13: position 0 -> 0. 06-16 settles at close 10.00: -1 * (10.00 - 12.00) * 100 = +200.
    06-17 settles 15.00: -1 * (15.00 - 10.00) * 100 = -500.
    06-18 is the expiry row (PM-settled options trade on expiry day): no daily settlement; final settlement at the SPX
    official close of 06-18 (index_daily SPX) 5980.50: payoff = max(6000 - 5980.50, 0) = 19.50 (NOT the row's UTC-day
    close 19.00); buy 1 @ 19.50, ts 16:15 EDT = 20:15 UTC: -1 * (19.50 - 15.00) * 100 = -450.
    Net = (12.00 - 19.50) * 100 = -750 (the short pays the payoff)."""
    st = make_store(tmp, "spxw_put_pm_expiry", [option_rows(SPXW_P, SPXW_P_ROWS)], _index_fixture())
    decisions = [("2025-06-14T00:00:01", SELL, 1)]
    cfg = opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-19")
    res = run(_script(decisions, SPXW_P), "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": (12.00 - 19.50) * 100, "final_positions": {}, "n_expiry_settled": 1,
        "fills_by_instrument": [("2025-06-16T13:30", SPXW_P, "sell", 1, 12.00), ("2025-06-18T20:15", SPXW_P, "buy", 1, 19.50)],
        "settlements_by_instrument": [("2025-06-13T20:15", SPXW_P, 9.50, "daily"), ("2025-06-16T20:15", SPXW_P, 10.00, "daily"),
                                      ("2025-06-17T20:15", SPXW_P, 15.00, "daily"), ("2025-06-18T20:15", SPXW_P, 19.50, "expiry")],
        "pnl_daily": {"2025-06-13": 0.0, "2025-06-16": 200.0, "2025-06-17": -500.0, "2025-06-18": -450.0},
    }
    return expected, _act(res, SPXW_P), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": SPXW_P}


ES_ROWS = [("2025-06-13T13:30", 6060, 6061, 1), ("2025-06-13T13:31", 6061, 6062, 1),
           ("2025-06-16T13:30", 6050, 6051, 1), ("2025-06-16T13:31", 6051, 6052, 1),
           ("2025-06-17T13:30", 6040, 6038, 1), ("2025-06-17T13:31", 6038, 6035, 1),
           ("2025-06-18T13:30", 6030, 6025, 1), ("2025-06-18T13:31", 6025, 6020, 1)]


def option_with_es_hedge(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """One book: long 1 SPXO.SPXW.2025-06-18.P.6000 (options_daily, daily rows visible next day 00:00:01 UTC) + long 1
    ES.c.0 (bars_1m, 61 s delay) as the delta hedge, frictionless, run 06-13..06-19. Both orders are sent on the
    option's 06-13 row event (now 06-14 00:00:01 UTC, a Saturday; ES has printed on 06-13 so it is not 'no_bars_yet').
    ES: first bar labelled >= now is 06-16 13:30 -> buy @ 6050 (booked 13:31:01). Option: first row labelled >= now is
    the 06-16 row -> buy @ 12.00, ts 13:30 UTC (booked 06-17 00:00:01, after the ES fill of the same ts).
    pnl_daily by New York date of the settlement instant:
      06-13: ES settles 6062 (13:31 bar, position 0) 0; option settles 9.50 (20:15 UTC, position 0) 0 -> 0
      06-16: ES (6052 - 6050) * 50 = +100 at 13:31; option (10.00 - 12.00) * 100 = -200 at 20:15 -> -100
      06-17: ES (6035 - 6052) * 50 = -850; option (15.00 - 10.00) * 100 = +500 -> -350
      06-18: ES (6020 - 6035) * 50 = -750 (run end settles the open RTH session); option expiry payoff
             max(6000 - 5980.50, 0) = 19.50: (19.50 - 15.00) * 100 = +450 -> -300
    Net -750 = option (19.50 - 12.00) * 100 = 750 + ES (6020 - 6050) * 50 = -1500. Final position ES 1."""
    bars = [_bars("ES.c.0", "ES.c.0", ES_ROWS, tick=1.0)]
    st = make_store(tmp, "option_with_es_hedge", [option_rows(SPXW_P, SPXW_P_ROWS)], _index_fixture(), bars)
    decisions = [("2025-06-14T00:00:01", BUY, 1)]
    script = ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1), Order("ES.c.0", BUY, 1)]})
    cfg = opt_cfg(["ES.c.0", spec(SPXW_P)], "2025-06-13", "2025-06-19")
    res = run(script, "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": -750.0, "final_positions": {"ES.c.0": 1}, "n_expiry_settled": 1,
        "pnl_by_instrument": {"ES.c.0": (6020 - 6050) * 50.0, SPXW_P: (19.50 - 12.00) * 100},
        "fills_by_instrument": [("2025-06-16T13:30", "ES.c.0", "buy", 1, 6050.0), ("2025-06-16T13:30", SPXW_P, "buy", 1, 12.00),
                                ("2025-06-18T20:15", SPXW_P, "sell", 1, 19.50)],
        "settlements_by_instrument": [("2025-06-13T13:31", "ES.c.0", 6062.0, "daily"), ("2025-06-13T20:15", SPXW_P, 9.50, "daily"),
                                      ("2025-06-16T13:31", "ES.c.0", 6052.0, "daily"), ("2025-06-16T20:15", SPXW_P, 10.00, "daily"),
                                      ("2025-06-17T13:31", "ES.c.0", 6035.0, "daily"), ("2025-06-17T20:15", SPXW_P, 15.00, "daily"),
                                      ("2025-06-18T13:31", "ES.c.0", 6020.0, "daily"), ("2025-06-18T20:15", SPXW_P, 19.50, "expiry")],
        "pnl_daily": {"2025-06-13": 0.0, "2025-06-16": -100.0, "2025-06-17": -350.0, "2025-06-18": -300.0},
        "order_status": ["filled", "filled"],
    }
    es_daily_hand = {"2025-06-13": 0.0, "2025-06-16": 100.0, "2025-06-17": -850.0, "2025-06-18": -750.0}
    return expected, _act(res, SPXW_P), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": SPXW_P,
                                         "es_daily_hand": es_daily_hand}


def option_zero_payoff(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Long 1 SPXO.SPXW.2025-06-18.C.6100, frictionless, expires out of the money; run end = the expiry date 06-18, so
    the 06-18 row (visible 06-19 00:00:01) is NOT streamed and the synthetic expiry event settles it (same price, same
    ts as the row path). Buy on the 06-13 row event (06-14 00:00:01) -> fills at the 06-16 open 3.00.
    06-13: 0. 06-16: (2.50 - 3.00) * 100 = -50. 06-17: (1.20 - 2.50) * 100 = -130. 06-18 expiry: SPX close 5980.50 <
    6100, payoff max(5980.50 - 6100, 0) = 0: the settlement fill sells 1 @ 0.00 (a zero price is a valid settlement),
    the settlements row (kind expiry, price 0) is written and the position closes: (0 - 1.20) * 100 = -120.
    Net = -3.00 * 100 = -300 (the whole premium)."""
    st = make_store(tmp, "option_zero_payoff", [option_rows(SPXW_C, SPXW_C_ROWS)], _index_fixture())
    decisions = [("2025-06-14T00:00:01", BUY, 1)]
    cfg = opt_cfg([spec(SPXW_C)], "2025-06-13", "2025-06-18")
    res = run(_script(decisions, SPXW_C), "scenario", cfg, 1, store=st)
    expected = {
        "net_pnl": -300.0, "final_positions": {}, "n_expiry_settled": 1,
        "fills_by_instrument": [("2025-06-16T13:30", SPXW_C, "buy", 1, 3.00), ("2025-06-18T20:15", SPXW_C, "sell", 1, 0.0)],
        "settlements_by_instrument": [("2025-06-13T20:15", SPXW_C, 3.20, "daily"), ("2025-06-16T20:15", SPXW_C, 2.50, "daily"),
                                      ("2025-06-17T20:15", SPXW_C, 1.20, "daily"), ("2025-06-18T20:15", SPXW_C, 0.0, "expiry")],
        "pnl_daily": {"2025-06-13": 0.0, "2025-06-16": -50.0, "2025-06-17": -130.0, "2025-06-18": -120.0},
    }
    return expected, _act(res, SPXW_C), {"store": st, "cfg": cfg, "res": res, "decisions": decisions, "inst": SPXW_C}


def option_missing_set(tmp: str | Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """The SPX AM call of ``spx_call_am_expiry``, frictionless, but the store's SPX.SET series has no 2025-06-20 row
    (only 2025-05-16). Long 1 into the expiry -> the synthetic expiry event finds no SET value: ExpiryError (no silent
    fallback to the SPX close or the option's last print; the position is never carried past expiry)."""
    st = make_store(tmp, "option_missing_set", [option_rows(SPX_C, SPX_C_ROWS)],
                    _index_fixture(set_dates=[("2025-05-16", 5950.00)]))
    decisions = [("2025-06-14T00:00:01", BUY, 1)]
    cfg = opt_cfg([spec(SPX_C)], "2025-06-12", "2025-06-20")
    try:
        run(_script(decisions, SPX_C), "scenario", cfg, 1, store=st)
        actual: dict[str, Any] = {"error": None, "message": ""}
    except ExpiryError as e:
        actual = {"error": "ExpiryError", "message": str(e)}
    return {"error": "ExpiryError"}, actual, {"store": st, "cfg": cfg, "decisions": decisions, "inst": SPX_C}


def _script(decisions: list[tuple[str, str, int]], inst: str) -> ScriptAt:
    return ScriptAt({t: [Order(inst, side, q)] for t, side, q in decisions})


def _act(res: Any, inst: str) -> dict[str, Any]:
    a = _actual(res, inst)
    a["costs_paid"] = float(res.stats["costs_paid"])
    return a


OPTION_SCENARIOS = {
    "spx_call_am_expiry": spx_call_am_expiry,
    "spxw_put_pm_expiry": spxw_put_pm_expiry,
    "option_with_es_hedge": option_with_es_hedge,
    "option_zero_payoff": option_zero_payoff,
    "option_missing_set": option_missing_set,
}


def run_option_scenario(name: str, tmp: str | Path) -> dict[str, Any]:
    expected, full, ctx = OPTION_SCENARIOS[name](tmp)
    actual = {k: full.get(k) for k in expected}
    return {"expected": expected, "actual": actual, "match": _eq(expected, actual), "actual_full": full, "ctx": ctx}
