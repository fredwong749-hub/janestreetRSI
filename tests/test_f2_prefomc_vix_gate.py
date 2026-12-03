"""F2-000012 (refocus T3): VIX-gated pre-FOMC long ES (the F2-000003 G2 / F2-000011 C1 object in engine terms) —
contract, window planning, gate arithmetic, and the engine path on a synthetic ES / VIX / FOMC store (orders and
fills only; no economics)."""
from __future__ import annotations

import datetime as dt
import inspect
import pickle
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src.backtest.event_driven import DEFAULTS, run
from src.data.schema import FAR_FUTURE
from src.data.store import Store
from src.etl import sessions as ses
from src.strategies.f2_prefomc_vix_gate import strategy as mod
from tests.engine_util import bars

REPO = Path(__file__).resolve().parents[1]
NY = "America/New_York"
FAR = pd.Timestamp(FAR_FUTURE).tz_localize("UTC") if pd.Timestamp(FAR_FUTURE).tzinfo is None else pd.Timestamp(FAR_FUTURE)
DECISION = dt.date(2024, 3, 20)          # a Wednesday 14:00 ET decision
ENTRY = dt.date(2024, 3, 19)             # the NYSE session before (d-1)
GATE_DAY = dt.date(2024, 3, 18)          # t2 = d-2: the VIX close that gates (visible 16:30 ET of t2)
PRIORS = [dt.date(2023, 3, 22), dt.date(2023, 5, 3), dt.date(2023, 6, 14), dt.date(2023, 7, 26), dt.date(2023, 9, 20),
          dt.date(2023, 11, 1), dt.date(2023, 12, 13), dt.date(2024, 1, 31)]


def _et(day: dt.date, hh: int, mm: int, ss: int = 0) -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.combine(day, dt.time(hh, mm, ss))).tz_localize(NY).tz_convert("UTC")


# ----------------------------------------------------------------------------- CANDIDATE.yaml / run config (§1, §2)
# The root CANDIDATE.yaml is the judge's single live handle and lives in the trial's worktree (prawn), where the frozen
# gate ran (seq 241); master keeps no root handle (coordinator rule, as RSI-R-000001 / d2d81a4), so this test skips there.
def _root_handle_of(strategy: str) -> dict | None:
    """The root CANDIDATE.yaml when it is THIS trial's (its ``strategy`` field), else None: master keeps no root handle
    and another trial's branch (e.g. book-000001, F6-000001) carries its own (coordinator ruling 2026-11-22, the
    book-package review (ii)), so a handle-dependent test runs only in its own registered worktree."""
    p = REPO / "CANDIDATE.yaml"
    if not p.exists():
        return None
    c = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return c if c.get("strategy") == strategy else None


def test_candidate_yaml_and_run_config() -> None:
    c = _root_handle_of("src.strategies.f2_prefomc_vix_gate")
    if c is None:
        pytest.skip("registered trial state (root CANDIDATE.yaml of F2-000012) lives in its worktree only; master keeps none and other trials carry their own")
    assert c["trial_id"] == "F2-000012" and c["family"] == "F2_event"
    assert c["strategy"] == "src.strategies.f2_prefomc_vix_gate"
    assert c["config"] == "configs/backtest_f2_prefomc_vix_gate.yaml"
    assert c["fits_in_sample"] is False and c["exposure"] == "directional" and c["tail_hedge"] is None
    assert float(c["intended_size_mult"]) == 1.0 and c["attribution"] == "delta_one"
    rc = yaml.safe_load((REPO / c["config"]).read_text(encoding="utf-8"))
    assert set(rc) <= set(DEFAULTS), sorted(set(rc) - set(DEFAULTS))
    assert rc["instruments"] == ["ES.c.0"] and rc["table"] == "bars_1m"
    assert str(rc["start"]) == "2010-06-01" and str(rc["end"]) == "2025-06-30"
    assert rc["costs"] == {"path": "configs/costs.yaml", "version": "costs-1.4.0"}
    assert rc["frictionless"] is False and rc["fill"]["latency_bars"] == 1
    assert rc["risk"] == {"max_abs_position": mod.LOTS, "max_order_qty": mod.LOTS}
    assert float(rc["initial_cash"]) == 1_000_000


# ----------------------------------------------------------------------------- registry (§2)
def test_registry_contract() -> None:
    assert mod.GRID[0] is mod.CANDIDATE and len(mod.GRID) == 2
    assert mod.CANDIDATE == {"gate": "median", "window": 252}
    assert mod.GRID[1] == {"gate": "level", "level": 20.0}
    sig = inspect.signature(mod.STRATEGY)
    assert "size_mult" in sig.parameters and "train" in sig.parameters and "params" in sig.parameters
    s = mod.STRATEGY()
    assert s.params == mod.CANDIDATE and s.qty == 4
    assert mod.STRATEGY(mod.GRID[1]).params == mod.GRID[1]
    assert mod.STRATEGY(train=[("2010-06-01", "2015-12-31")]).params == mod.CANDIDATE
    assert [mod.STRATEGY(size_mult=m).qty for m in (0.25, 0.5, 1, 2, 4)] == [1, 2, 4, 8, 16]
    with pytest.raises(ValueError):
        mod.STRATEGY({"gate": "median"})
    with pytest.raises(ValueError):
        mod.STRATEGY({"gate": "quantile", "q": 0.5})
    with pytest.raises(TypeError):
        mod.STRATEGY([1])
    assert pickle.loads(pickle.dumps(s)).params == mod.CANDIDATE


# ----------------------------------------------------------------------------- window planning (F2-000003 G0 window)
def test_plan_window_by_release_era() -> None:
    cal = mod.Calendar("2023-01-01", "2024-12-31")
    p = mod.plan_meeting(cal, _et(DECISION, 14, 0))
    assert (p["entry"], p["gate_session"], p["exit"], p["status"]) == (ENTRY, GATE_DAY, DECISION, "planned")
    assert p["entry_sig_min"] == 13 * 60 + 59 and p["exit_sig_min"] == 13 * 60 + 57   # fills 14:01 d-1, 13:59 d
    p1415 = mod.plan_meeting(cal, _et(DECISION, 14, 15))
    assert (p1415["entry_sig_min"], p1415["exit_sig_min"]) == (14 * 60 + 14, 14 * 60 + 12)   # 14:16 / 14:14
    p1230 = mod.plan_meeting(cal, _et(DECISION, 12, 30))
    assert (p1230["entry_sig_min"], p1230["exit_sig_min"]) == (12 * 60 + 29, 12 * 60 + 27)   # 12:31 / 12:29
    assert not p["expiry_fired"]
    pt = mod.plan_meeting(cal, _et(dt.date(2024, 3, 19), 14, 0))      # a Tuesday decision enters on the Monday
    assert pt["entry"] == dt.date(2024, 3, 18) and pt["gate_session"] == dt.date(2024, 3, 15)


def test_expiry_assertion_paths() -> None:
    cal = mod.Calendar("2023-01-01", "2024-12-31")
    x = dt.date(2024, 3, 15)
    assert ses.is_es_expiry(x)
    p = mod.plan_meeting(cal, _et(x, 14, 0))                       # decision on the expiry Friday: window [Thu, Fri]
    assert p["expiry_fired"] and p["status"] == "skipped_expiry_in_window"
    q = mod.plan_meeting(cal, _et(dt.date(2024, 3, 18), 14, 0))    # Monday after: window [Fri, Mon] holds the expiry
    assert q["expiry_fired"] and q["status"] == "skipped_expiry_in_window"
    r = mod.plan_meeting(cal, _et(dt.date(2024, 3, 19), 14, 0))    # Tuesday: window [Mon, Tue] is clear
    assert not r["expiry_fired"] and r["status"] == "planned"


def test_real_calendar_never_fires_the_expiry_assertion() -> None:
    """No window [d-1, d] contains an ES quarterly expiry unless d is the expiry Friday or the session after it;
    the store's scheduled decisions (checked in the card) are never on those days."""
    cal = mod.Calendar()
    for y in range(2010, 2026):
        for m in (3, 6, 9, 12):
            x = ses.es_quarterly_expiry(y, m)
            for k in (0, 1, 2):
                d = cal.shift(x, k)
                p = mod.plan_meeting(cal, _et(d, 14, 0))
                assert p["expiry_fired"] == (k <= 1)


# ----------------------------------------------------------------------------- gate arithmetic (F2-000003 vix_gate)
def test_gate_open_rules() -> None:
    med = mod.CANDIDATE
    assert mod.gate_open(med, 20.0, 13.5) == (True, 13.5)
    assert mod.gate_open(med, 13.5, 13.5) == (True, 13.5)                    # ">=" as in the record
    assert mod.gate_open(med, 13.4, 13.5) == (False, 13.5)
    assert mod.gate_open(med, 30.0, float("nan")) == (False, None)          # median undefined -> flat
    assert mod.gate_open(med, float("nan"), 13.5) == (False, None)
    lvl = mod.GRID[1]
    assert mod.gate_open(lvl, 20.5, float("nan")) == (True, 20.0) and mod.gate_open(lvl, 20.0, 1.0) == (False, 20.0)


def test_gate_value_is_the_d2_close_and_the_252_session_median() -> None:
    cal = mod.Calendar("2023-01-01", "2024-12-31")
    vix = _vix_frame({GATE_DAY: 25.0, ENTRY: 40.0, DECISION: 50.0})
    v, med = mod.gate_value(cal, vix, DECISION)
    assert v == 25.0 and med == 15.0
    # the median window is the 252 sessions ending at d-2 inclusive: 251 earlier closes at 15 + the 25 -> 15
    s = mod.vix_by_session(cal, vix)
    w = s.loc[:GATE_DAY].tail(252)
    assert len(w) == 252 and float(w.median()) == 15.0 and w.iloc[-1] == 25.0
    # a missing close inside the window -> NaN median (the record's min_periods=252)
    hole = _vix_frame({GATE_DAY: 25.0}).query("event_time != @pd.Timestamp('2024-02-05', tz='UTC')")
    v2, med2 = mod.gate_value(cal, hole, DECISION)
    assert v2 == 25.0 and med2 != med2
    assert mod.gate_open(mod.CANDIDATE, v2, med2) == (False, None)
    # fewer than 252 sessions of history -> NaN median
    short = _vix_frame({GATE_DAY: 25.0}, start="2023-06-01")
    assert mod.gate_value(cal, short, DECISION)[1] != mod.gate_value(cal, short, DECISION)[1]


# ----------------------------------------------------------------------------- engine path on a synthetic store
def _vix_frame(overrides: dict[dt.date, float], start: str = "2023-01-02", end: str = "2024-03-22") -> pd.DataFrame:
    days = ses.trading_days("SPX", start, end)
    ev = pd.DatetimeIndex([pd.Timestamp(d).tz_localize("UTC") for d in days]).astype("datetime64[us, UTC]")
    av = pd.DatetimeIndex([_et(d, 16, 30) for d in days]).astype("datetime64[us, UTC]")
    close = [float(overrides.get(d, 15.0)) for d in days]
    return pd.DataFrame({
        "instrument_id": "VIX", "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
        "knowledge_from": av, "knowledge_to": FAR, "source": "cboe.vix_history", "source_seq": range(len(days)),
        "open": close, "high": close, "low": close, "close": close, "event": None, "session_phase": "rth"})


def _fomc_frame(decisions: list[tuple[dt.date, int, int, bool, bool]]) -> pd.DataFrame:
    rows = []
    for i, (d, hh, mm, scheduled, known) in enumerate(decisions):
        ts = _et(d, hh, mm)
        lead = (pd.Timestamp(d) - pd.Timedelta(days=60)).tz_localize("UTC") if scheduled else ts
        rows.append({"instrument_id": "MACRO.FOMC", "event_time": lead, "available_ts": lead, "valid_from": lead,
                     "valid_to": FAR, "knowledge_from": lead, "knowledge_to": FAR, "source": "macro.release_calendar",
                     "source_seq": i, "event": "FOMC_DECISION", "event_ts": ts, "time_known": known,
                     "scheduled": scheduled, "reference_period": None, "time_et": f"{hh:02d}:{mm:02d}",
                     "source_url": "test"})
    f = pd.DataFrame(rows)
    for c in ("event_time", "available_ts", "valid_from", "knowledge_from", "event_ts"):
        f[c] = pd.DatetimeIndex(f[c]).astype("datetime64[us, UTC]")
    return f


def _es_frames() -> list[pd.DataFrame]:
    out, seq = [], 0
    for d in (GATE_DAY, ENTRY, DECISION):
        n = 390
        opens = [5000.0 + 0.25 * (i % 7) for i in range(n)]
        closes = [o + 0.25 for o in opens]
        out.append(bars(opens, closes, start=_et(d, 9, 30), volume=2000, seq0=seq))
        seq += n
    return out


def _store(tmp_path: Path, gate_day_close: float) -> Store:
    (tmp_path / "canonical").mkdir()
    s = Store(tmp_path / "canonical")
    s.append(pd.concat(_es_frames(), ignore_index=True), table="bars_1m")
    s.append(_vix_frame({GATE_DAY: gate_day_close, ENTRY: 99.0, DECISION: 99.0}), table="index_daily")
    rows = [(d, 14, 0, True, True) for d in PRIORS] + [(DECISION, 14, 0, True, True)]
    rows += [(dt.date(2023, 10, 11), 14, 0, False, True), (dt.date(2023, 8, 9), 0, 0, True, False)]  # filtered out
    s.append(_fomc_frame(rows), table="macro_events")
    return Store(tmp_path / "canonical")


def _cfg() -> dict:
    return {"instruments": ["ES.c.0"], "start": str(GATE_DAY), "end": str(DECISION), "frictionless": True,
            "risk": {"max_abs_position": 16, "max_order_qty": 16}, "allow_unregistered_snapshot": True,
            "adv": {"days": 20, "fallback": 1_000_000}}


@pytest.mark.parametrize("v, gated_median, gated_level", [(25.0, True, True), (12.0, False, False), (18.0, True, False),
                                                         (15.0, True, False)])
def test_engine_orders_and_fills(tmp_path: Path, v: float, gated_median: bool, gated_level: bool) -> None:
    store = _store(tmp_path, v)
    for params, gated in ((None, gated_median), (mod.GRID[1], gated_level)):
        res = run(mod.STRATEGY(params), "synthetic", _cfg(), 1, store=store)   # the engine deep-copies the strategy
        if not gated:
            assert res.orders.empty and res.fills.empty
            continue
        o = res.orders
        assert list(o["side"]) == ["buy", "sell"] and list(o["qty"]) == [4, 4]
        assert list(o["submit_ts"]) == [_et(ENTRY, 14, 0, 1), _et(DECISION, 13, 58, 1)]
        f = res.fills
        assert list(f["side"]) == ["buy", "sell"] and list(f["qty"]) == [4, 4]
        assert list(f["ts"]) == [_et(ENTRY, 14, 1), _et(DECISION, 13, 59)]
        assert res.stats["final_positions"].get("ES.c.0", 0) == 0


def test_scheduled_decisions_filter(tmp_path: Path) -> None:
    store = _store(tmp_path, 18.0)
    inst = _et(ENTRY, 14, 0, 1)
    rows = store.as_of(inst, "MACRO.FOMC", ["event_ts", "scheduled", "time_known"], table="macro_events")
    dec = mod.scheduled_decisions(rows)
    assert [t.tz_convert(NY).date() for t in dec] == PRIORS + [DECISION]        # unscheduled / time-unknown rows out
    vix = store.as_of(inst, "VIX", ["close"], table="index_daily")             # the d-1 close is not yet visible
    cal = mod.Calendar("2023-01-01", "2024-12-31")
    assert mod.gate_value(cal, vix, DECISION) == (18.0, 15.0)
    assert mod.vix_by_session(cal, vix).loc[ENTRY] != mod.vix_by_session(cal, vix).loc[ENTRY]


def test_engine_size_mult_scales_orders(tmp_path: Path) -> None:
    store = _store(tmp_path, 25.0)
    res = run(mod.STRATEGY(size_mult=2.0), "synthetic", _cfg(), 1, store=store)
    assert list(res.fills["qty"]) == [8, 8]
