"""INFRA-B-000012: a held roll of a continuous series must not die on a non-tradable settlement print.

Defect (RSI-R-000001 "Diagnoses of the mechanical FAILs"; docs/knowledge/RSI-R/judge_diag_roll.json): ``_roll`` closes
the outgoing contract at its last print "whatever its phase" through the fill model, and the real cost model raises
``NonTradablePhase`` for a ``closed`` print. Databento ``ES.c.0`` holds the expiring contract on expiry Fridays; on
2018-06-15 and 2023-06-16 the store carries one extra bar stamped 08:30 CT (13:30 UTC) = the SOQ final-settlement
print, ``session_phase`` 'closed', volume 6 / 1 (docs/infra/bars.md "ES_c0 only"). Any run holding ES.c.0 through
either roll died with ``NonTradablePhase: session phase 'closed' is not tradable``.

Rule (docs/infra/engine.md 'Rolls', rule 1): when the outgoing contract's last print is in ``costs.NON_TRADABLE``, the
close leg is priced at the close of the outgoing contract's last print whose phase is NOT in NON_TRADABLE (same
contract_id), costed by the fill model against that bar, fill ``ts`` = the last second inside that bar (its end - 1 s,
so ``ts.floor('min')`` is the priced bar, the judge's fill-range convention), ``signal_ts = order_ts`` = that bar's
label; the skipped settlement print stays a mark only. A roll whose last print is tradable is unchanged.

ES fixture (UTC; 2023-06-16 is a quarterly expiry Friday, CDT: 13:30 UTC = 08:30 CT; $50/pt):
  contract 1: 06-15 RTH 13:30-13:33, expiry-morning ETH 13:28 / 13:29, then the SOQ print 13:30 (phase 'closed',
              flat 4452, volume 1); contract 2: Sunday 06-18 22:00 ETH open 4500, 06-20 RTH 13:30-13:31.
  buy 1 on bar 06-15 13:30 (now 13:31:01) -> fills at the open of bar 13:32 = 4402.
  close leg at the LAST TRADABLE print = close of 06-16 13:29 = 4448 (not the 13:30 SOQ print 4452),
  ts = 13:29:59 UTC (last second inside the 13:29 bar); open leg at the first print of contract 2 = 4500; final mark 4510:
      pnl = 1*(4448 - 4402)*50 + 1*(4510 - 4500)*50 = 2300 + 500 = 2800.00     (the SOQ print would give 3000)

VX fixture (intraday VX.c.0 bars; 2023-06-21 is a VX final-settlement Wednesday, the expiring contract stops 08:00 CT
= 13:00 UTC CDT; $1000/pt): contract a: 06-20 RTH 13:30-13:33, 06-21 ETH 12:58 / 12:59, settlement print 13:00
(phase 'closed', flat 15.20, volume 1); contract b: 06-22 RTH 13:30-13:32.
  buy 1 on bar 06-20 13:30 -> open of 13:32 = 14.60; close leg at close of 06-21 12:59 = 15.00, ts 12:59:59 UTC; open leg
  at 16.30; final 16.50:  pnl = (15.00 - 14.60)*1000 + (16.50 - 16.30)*1000 = 400 + 200 = 600.00   (print: 800)
"""
from __future__ import annotations

import pandas as pd
import pytest

from src.backtest.accounting import verify_against_fills
from src.backtest.costs import NON_TRADABLE
from src.backtest.event_driven import run
from src.backtest.scenarios import ScriptAt, _bars, _cfg, _store, run_scenario
from src.backtest.strategy_api import BUY, Order

REAL = {"path": "configs/costs.yaml"}

ES_TRADABLE = [("2023-06-15T13:30", 4400, 4401, 1), ("2023-06-15T13:31", 4401, 4402, 1),
               ("2023-06-15T13:32", 4402, 4403, 1), ("2023-06-15T13:33", 4403, 4404, 1),
               ("2023-06-16T13:28", 4445, 4446, 1), ("2023-06-16T13:29", 4446, 4448, 1)]
ES_SOQ = [("2023-06-16T13:30", 4452, 4452, 1)]
ES_IN = [("2023-06-18T22:00", 4500, 4501, 2), ("2023-06-20T13:30", 4505, 4506, 2), ("2023-06-20T13:31", 4506, 4510, 2)]
ES_PNL = (4448 - 4402) * 50.0 + (4510 - 4500) * 50.0  # 2300 + 500 = 2800

VX_A, VX_B = 20230621, 20230719
VX_TRADABLE = [("2023-06-20T13:30", 14.50, 14.55, VX_A), ("2023-06-20T13:31", 14.55, 14.60, VX_A),
               ("2023-06-20T13:32", 14.60, 14.65, VX_A), ("2023-06-20T13:33", 14.70, 14.75, VX_A),
               ("2023-06-21T12:58", 14.90, 14.95, VX_A), ("2023-06-21T12:59", 14.95, 15.00, VX_A)]
VX_SETTLE = [("2023-06-21T13:00", 15.20, 15.20, VX_A)]
VX_IN = [("2023-06-22T13:30", 16.30, 16.35, VX_B), ("2023-06-22T13:31", 16.35, 16.40, VX_B),
         ("2023-06-22T13:32", 16.40, 16.50, VX_B)]
VX_PNL = (15.00 - 14.60) * 1000.0 + (16.50 - 16.30) * 1000.0  # 400 + 200 = 600


def _es_store(tmp_path):
    frames = [_bars("ES.c.0", "ES.c.0", ES_TRADABLE, tick=1.0),
              _bars("ES.c.0", "ES.c.0", ES_SOQ, tick=1.0, flat_bar=True, volume=1),  # phase 'closed' by the calendar
              _bars("ES.c.0", "ES.c.0", ES_IN, tick=1.0)]
    assert list(frames[1]["session_phase"]) == ["closed"] and set(frames[0]["session_phase"]) <= {"rth", "eth"}
    return _store(tmp_path, "es_soq_roll", frames)


def _vx_store(tmp_path):
    frames = [_bars("VX.c.0", "VX.c.0", VX_TRADABLE, tick=0.05),
              _bars("VX.c.0", "VX.c.0", VX_SETTLE, tick=0.05, flat_bar=True, volume=1),
              _bars("VX.c.0", "VX.c.0", VX_IN, tick=0.05)]
    assert list(frames[1]["session_phase"]) == ["closed"] and set(frames[0]["session_phase"]) <= {"rth", "eth"}
    return _store(tmp_path, "vx_settle_roll", frames)


def _roll_fills(r):
    f = r.fills
    return f[f["tag"] == "roll"].reset_index(drop=True)


def _check_common(r, inst: str, pos: int, old_cid: int, new_cid: int, close_ts: str, open_ts: str, sig_ts: str,
                  pv: float) -> pd.DataFrame:
    assert r.stats["n_roll_held"] == 1 and r.stats["final_positions"] == {inst: pos}
    f = r.fills
    sign = f["side"].map({"buy": 1, "sell": -1})
    assert int((sign * f["qty"]).sum()) == pos  # sum of fills = position
    rf = _roll_fills(r)
    assert len(rf) == 2 and list(rf["contract_id"]) == [old_cid, new_cid]
    assert list(rf["side"]) == ["sell", "buy"] and list(rf["qty"]) == [abs(pos)] * 2
    assert list(rf["ts"]) == [pd.Timestamp(close_ts), pd.Timestamp(open_ts)]
    assert list(rf["signal_ts"]) == [pd.Timestamp(sig_ts)] * 2 and (rf["order_ts"] == rf["signal_ts"]).all()
    assert (rf["ts"] > rf["order_ts"]).all() and (rf["order_id"] == 0).all() and set(rf["liquidity"]) == {"roll"}
    assert len(r.orders) == 1
    verify_against_fills(f, 1_000_000, {inst: pv}, float(r.cash.iloc[-1]), r.stats["final_positions"])
    return rf


# ------------------------------------------------------------------------------------------------ ES.c.0 SOQ print
def test_es_soq_roll_frictionless_closes_at_the_last_tradable_print(tmp_path) -> None:
    st = _es_store(tmp_path)
    r = run(ScriptAt({"2023-06-15T13:31:01": [Order("ES.c.0", BUY, 1)]}), "x", _cfg("ES.c.0", "2023-06-15", "2023-06-20"), 1, store=st)
    rf = _check_common(r, "ES.c.0", 1, 1, 2, "2023-06-16T13:29:59Z", "2023-06-18T22:00:00Z", "2023-06-16T13:29:00Z", 50.0)
    assert list(rf["price"]) == [4448.0, 4500.0]  # close of the 13:29 ETH bar, not the 13:30 SOQ print 4452
    assert r.stats["net_pnl"] == pytest.approx(ES_PNL, abs=1e-8) and r.stats["net_pnl"] == pytest.approx(2800.0)
    assert rf[["half_spread", "impact", "fees", "cost_as_cash"]].to_numpy().sum() == 0.0
    # the skipped SOQ print is still a mark: the position row recorded on it carries 4452
    p = r.positions
    soq = p[(p["instrument"] == "ES.c.0") & (p["ts"] == pd.Timestamp("2023-06-16T13:31:01Z"))]
    assert len(soq) == 1 and float(soq["mark"].iloc[0]) == 4452.0 and int(soq["position"].iloc[0]) == 1


def test_es_soq_roll_real_cost_model_is_costed_against_the_tradable_bar(tmp_path) -> None:
    st = _es_store(tmp_path)
    c = _cfg("ES.c.0", "2023-06-15", "2023-06-20", frictionless=False, costs=REAL)
    r = run(ScriptAt({"2023-06-15T13:31:01": [Order("ES.c.0", BUY, 1)]}), "x", c, 1, store=st)  # used to raise NonTradablePhase
    rf = _check_common(r, "ES.c.0", 1, 1, 2, "2023-06-16T13:29:59Z", "2023-06-18T22:00:00Z", "2023-06-16T13:29:00Z", 50.0)
    # the close leg is moved against the seller from 4448 and clipped to the 13:29 bar's range [4445, 4449]
    assert 4445.0 <= rf.loc[0, "price"] < 4448.0 and rf.loc[0, "price"] != 4452.0
    assert 4500.0 < rf.loc[1, "price"] <= 4502.0
    assert rf.loc[0, "half_spread"] == 12.5  # ES eth bucket: 1.0 tick * 0.25 * $50 (configs/costs.yaml), not a 'closed' quote
    assert (rf["fees"] > 0).all() and (rf["impact"] > 0).all()
    assert r.stats["gross_pnl"] == pytest.approx(ES_PNL, abs=1e-8)
    assert r.stats["net_pnl"] == pytest.approx(ES_PNL - r.stats["costs_paid"], abs=1e-8)
    assert r.stats["costs_paid"] == pytest.approx(float((r.fills["half_spread"] + r.fills["impact"] + r.fills["fees"]).sum()))


def test_es_soq_roll_is_deterministic_and_resumable(tmp_path) -> None:
    st = _es_store(tmp_path)
    c = _cfg("ES.c.0", "2023-06-15", "2023-06-20", frictionless=False, costs=REAL)
    s = {"2023-06-15T13:31:01": [Order("ES.c.0", BUY, 1)]}
    r1 = run(ScriptAt(s), "x", c, 1, store=st)
    ck = run(ScriptAt(s), "x", c, 1, store=st, stop_after=7)  # checkpoint on the SOQ print, before the roll
    r2 = run(None, "x", c, 1, store=st, resume=ck)
    assert r1.digest() == r2.digest()


def test_es_roll_at_a_tradable_last_print_is_unchanged(tmp_path) -> None:
    """Without the SOQ print the roll is the common case: out at the last print (13:29), byte-identical to today."""
    st = _store(tmp_path, "es_plain", [_bars("ES.c.0", "ES.c.0", ES_TRADABLE + ES_IN, tick=1.0)])
    r = run(ScriptAt({"2023-06-15T13:31:01": [Order("ES.c.0", BUY, 1)]}), "x", _cfg("ES.c.0", "2023-06-15", "2023-06-20"), 1, store=st)
    rf = _check_common(r, "ES.c.0", 1, 1, 2, "2023-06-16T13:30:00Z", "2023-06-18T22:00:00Z", "2023-06-16T13:29:00Z", 50.0)
    assert list(rf["price"]) == [4448.0, 4500.0] and r.stats["net_pnl"] == pytest.approx(ES_PNL)


# ------------------------------------------------------------------------------------------------ VX.c.0
def test_vx_monthly_roll_scenario_is_byte_identical(tmp_path) -> None:
    """B11 ``vx_monthly_roll`` (last print 11:01 'eth', tradable): hand numbers untouched."""
    out = run_scenario("vx_monthly_roll", tmp_path)
    assert out["match"] and out["actual"]["net_pnl"] == 600.0 and out["actual"]["n_roll_held"] == 1
    assert out["actual_full"]["fills"] == [("2024-03-19T13:32", "buy", 1, 14.60), ("2024-03-20T11:02", "sell", 1, 15.00),
                                      ("2024-03-21T13:30", "buy", 1, 16.30)]


@pytest.mark.parametrize("frictionless", [True, False])
def test_vx_intraday_settlement_print_roll_closes_at_the_last_tradable_print(tmp_path, frictionless) -> None:
    st = _vx_store(tmp_path)
    c = _cfg("VX.c.0", "2023-06-20", "2023-06-22", frictionless=frictionless, costs=REAL)
    r = run(ScriptAt({"2023-06-20T13:31:01": [Order("VX.c.0", BUY, 1)]}), "x", c, 1, store=st)
    rf = _check_common(r, "VX.c.0", 1, VX_A, VX_B, "2023-06-21T12:59:59Z", "2023-06-22T13:30:00Z", "2023-06-21T12:59:00Z", 1000.0)
    if frictionless:
        assert list(rf["price"]) == [15.00, 16.30] and r.stats["net_pnl"] == pytest.approx(VX_PNL, abs=1e-8)
    else:
        assert 14.90 - 1e-9 <= rf.loc[0, "price"] < 15.00 and rf.loc[0, "price"] != 15.20  # inside the 12:59 bar [14.90, 15.05]
        assert r.stats["gross_pnl"] == pytest.approx(VX_PNL, abs=1e-8)
        assert r.stats["net_pnl"] == pytest.approx(VX_PNL - r.stats["costs_paid"], abs=1e-8)


def _judge_fill_in_its_bar(r, st, inst: str) -> None:
    """The judge's own convention (harness b_backtest.fills_outside_bar_range, keyed on ts.floor('min'); the D
    lookahead probe uses the same): every fill's ts.floor('min') is the label of a bar whose [low, high] holds its
    price, and ts > order_ts."""
    bars = st.as_of(pd.Timestamp("2030-01-01T00:00:00Z"), [inst], ["low", "high"], table="bars_1m")
    idx = bars.set_index("event_time")
    for _, f in r.fills.iterrows():
        key = pd.Timestamp(f["ts"]).floor("min")
        assert key in idx.index, (f["tag"], f["ts"])
        lo, hi = float(idx.loc[key, "low"]), float(idx.loc[key, "high"])
        assert lo - 1e-9 <= float(f["price"]) <= hi + 1e-9, (f["tag"], f["ts"], f["price"], lo, hi)
        assert pd.Timestamp(f["ts"]) > pd.Timestamp(f["order_ts"])


@pytest.mark.parametrize("frictionless", [True, False])
def test_es_soq_close_leg_satisfies_the_judges_fill_range_convention(tmp_path, frictionless) -> None:
    """On the store dates a bar exists at the close leg's old ts 13:30 (the SOQ print, range [4452, 4452] here), so a
    leg stamped 13:30 but priced in the 13:29 bar would count as outside its bar; ts 13:29:59 keys to the priced bar."""
    st = _es_store(tmp_path)
    c = _cfg("ES.c.0", "2023-06-15", "2023-06-20", frictionless=frictionless, costs=REAL)
    r = run(ScriptAt({"2023-06-15T13:31:01": [Order("ES.c.0", BUY, 1)]}), "x", c, 1, store=st)
    rf = _roll_fills(r)
    assert pd.Timestamp(rf.loc[0, "ts"]).floor("min") == pd.Timestamp("2023-06-16T13:29:00Z")
    _judge_fill_in_its_bar(r, st, "ES.c.0")


# ------------------------------------------------------------------------------------------------ the guard
def test_phase_set_is_the_cost_models() -> None:
    assert NON_TRADABLE == {"post_close", "pre_open", "halt", "closed"}


def test_no_tradable_print_of_the_outgoing_contract_raises_a_named_roll_error() -> None:
    """Unreachable through the store today (a position in a contract is opened at a tradable print), so the guard is
    exercised on the run state directly: a 'closed' outgoing print with no tradable print of that contract recorded."""
    from src.backtest.event_driven import RollError, _roll, _Run, load_config
    from src.backtest.fills import FillModel

    cfg = load_config(_cfg("ES.c.0", "2023-06-15", "2023-06-20"))
    rs = _Run(cfg, None, 1, "x")
    rs.acct.pos["ES.c.0"] = 1
    t0 = pd.Timestamp("2023-06-16T13:30:00Z")
    old = {"open": 4452.0, "high": 4452.0, "low": 4452.0, "close": 4452.0, "volume": 1, "session_phase": "closed",
           "event_time": t0, "ts_open_ns": t0.value, "ts_end_ns": (t0 + pd.Timedelta(minutes=1)).value, "daily": False}
    t1 = pd.Timestamp("2023-06-18T22:00:00Z")
    new = {**old, "open": 4500.0, "high": 4502.0, "low": 4499.0, "close": 4501.0, "session_phase": "eth", "event_time": t1,
           "ts_open_ns": t1.value, "ts_end_ns": (t1 + pd.Timedelta(minutes=1)).value}
    fm = FillModel(None, {}, True, "sqrt_Y1", "reject")
    with pytest.raises(RollError, match="ES.c.0: held roll out of contract 1 .*'closed'.* no tradable print"):
        _roll(rs, fm, "ES.c.0", old, 1, new, 2, 1_000_000.0, 0.01)
    rs.last_tradable["ES.c.0"] = (7, {**old, "session_phase": "eth"})  # a tradable print, but of another contract
    with pytest.raises(RollError, match="contract 1"):
        _roll(rs, fm, "ES.c.0", old, 1, new, 2, 1_000_000.0, 0.01)
    assert rs.fills == [] and rs.acct.pos["ES.c.0"] == 1
