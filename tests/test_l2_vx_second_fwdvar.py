"""L2-MODULE (BOOK-000001 line L2: the VX second contract vs the SPX-option-implied forward variance, monthly roll, ES
beta-hedged; card research/2026-11-22-book/cards/hypothesis_L2-vx-second-fwdvar.md; brief
docs/decisions/2026-11-22-l2-line-module-brief.md section 2; rulings docs/knowledge/F3/L2-MODULE-rulings.md).

Synthetic fixtures only (no store date is read): ES.c.0 1-minute bars (tests/engine_util-style frames through
src.backtest.scenarios._bars), a synthetic ``futures_daily`` frame of real-calendar VX.F.<expiry> contracts, a synthetic
VIX series, and the signal injected through the strategy's feature-source hook (the engine has no ctx feature hook, so
the adapter lives here, not in src/). Orders, fills and the synthetic P&L identity are asserted; nothing here is a
statistic of the rule on store data.

Scenario (every date a real NYSE session; VX expiries from sessions.vx_expiry; ES quarterly expiry 2023-06-16 with the
INFRA-B-000012 closed-phase SOQ print, tests/test_engine_roll_phase.py):
  z warm-up:   dev(2022-10-28) = +4 but < 250 valid values at the 2022-10-31 decision -> no entry
  2023-05-01   D = 04-28 dev +4 -> z >= 1, flat -> SHORT 4 x VX.F.2023-06-21 (second on D), ES hedge -2 (beta_hat 0.4)
  2023-05-08   D = 05-05 dev NaN -> hold;  2023-05-15  D = 05-12 dev 0 -> z inside the band -> hold
  2023-05-22   roll week (VRO 05-17): close 06-21; D = 05-19 dev -4 -> LONG 4 x VX.F.2023-07-19, ES +2 at the same decision
  2023-06-16   ES.c.0 vendor roll with the SOQ print: the +2 hedge rolls at the last tradable print (no flatten rule)
  2023-06-26   roll week (VRO 06-21): close 07-19; D = 06-23 dev 0 -> flat, ES 0
  2023-07-03   D = 06-30 dev +4 -> SHORT 4 x VX.F.2023-08-16, ES -2 (held to the run end 2023-07-14)
"""
from __future__ import annotations

import datetime as dt
import inspect
import math
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml

from src.backtest.event_driven import DEFAULTS, run
from src.backtest.scenarios import _bars
from src.data.schema import FAR_FUTURE
from src.data.store import Store
from src.etl import sessions as ses
from src.strategies.l2_vx_second_fwdvar import attribution as attr
from src.strategies.l2_vx_second_fwdvar import strategy as mod

REPO = Path(__file__).resolve().parents[1]
NY = "America/New_York"
CT = "America/Chicago"
FAR = pd.Timestamp(FAR_FUTURE).tz_localize("UTC") if pd.Timestamp(FAR_FUTURE).tzinfo is None else pd.Timestamp(FAR_FUTURE)
START, END = dt.date(2022, 4, 4), dt.date(2023, 7, 14)
PIT_END = dt.date(2023, 6, 2)                    # the visibility test's shorter window
DATA_END = dt.date(2023, 7, 31)                  # rows are generated through here (beyond END: PIT material)
ES_EXPIRY = dt.date(2023, 6, 16)                 # sessions.es_quarterly_expiry(2023, 6)
NULL_SETTLE = (dt.date(2023, 5, 10), dt.date(2023, 6, 21))   # (row date, contract expiry) with settle null -> mark at close
C_VX_PER_ES = 0.02                               # synthetic: d settle = -0.02 x d ES  ->  beta_hat = 0.02 x 1000 / 50 = 0.4
ES_JUMP = 50.0                                   # calendar spread at the synthetic ES roll
SESSIONS = ses.trading_days("SPX", "2022-03-28", "2023-08-31")
VX_EXPIRIES = [ses.vx_expiry(y, m) for y in (2022, 2023) for m in range(1, 13)
               if dt.date(2022, 4, 1) <= ses.vx_expiry(y, m) <= dt.date(2023, 10, 31)]
VX_NAMES = [f"VX.F.{e.isoformat()}" for e in VX_EXPIRIES]
OVERRIDES = {dt.date(2022, 10, 28): 4.0, dt.date(2023, 4, 28): 4.0, dt.date(2023, 5, 5): float("nan"),
             dt.date(2023, 5, 12): 0.0, dt.date(2023, 5, 19): -4.0, dt.date(2023, 6, 23): 0.0, dt.date(2023, 6, 30): 4.0}


def _et(day: dt.date, hh: int, mm: int, ss: int = 0) -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.combine(day, dt.time(hh, mm, ss))).tz_localize(NY).tz_convert("UTC")


def _utc_min(day: dt.date, hh: int, mm: int) -> str:
    return _et(day, hh, mm).strftime("%Y-%m-%dT%H:%M")


# ----------------------------------------------------------------------------- synthetic data
def es_closes(bump_after: dt.date | None = None) -> dict[dt.date, float]:
    """Deterministic ES RTH closes per session (quarter ticks); the contract after the June roll trades ES_JUMP higher;
    ``bump_after``: rows dated after it are shifted by +100 (the PIT test's 'different future')."""
    rng = np.random.RandomState(20261122)
    steps = np.round(rng.normal(0.0, 25.0, len(SESSIONS)) * 4) / 4
    closes = 4000.0 + np.cumsum(steps)
    out = {}
    for d, c in zip(SESSIONS, closes):
        v = float(c) + (ES_JUMP if d > ES_EXPIRY else 0.0) + (100.0 if bump_after is not None and d > bump_after else 0.0)
        out[d] = round(v * 4) / 4
    return out


def es_frames(closes: dict[dt.date, float]) -> list[pd.DataFrame]:
    rows_c1: list[tuple[str, float, float, int]] = []
    rows_c2: list[tuple[str, float, float, int]] = []
    prev = 4000.0
    for d in SESSIONS:
        if d > DATA_END:
            break
        c = closes[d]
        if d == ES_EXPIRY:   # expiring contract: two ETH bars then the 08:30 CT SOQ print (phase 'closed' by the calendar)
            rows_c1 += [(_utc_min(d, 9, 28), prev - 1.0, prev - 0.5, 1), (_utc_min(d, 9, 29), prev - 0.5, prev, 1)]
            soq = [(_utc_min(d, 9, 30), prev + 2.0, prev + 2.0, 1)]
            prev = c
            continue
        cid, rows = (1, rows_c1) if d < ES_EXPIRY else (2, rows_c2)
        if d == dt.date(2023, 6, 20):      # the incoming contract's first print: Sunday evening ETH (18:00 ET)
            rows.append((_utc_min(dt.date(2023, 6, 18), 18, 0), prev + ES_JUMP, prev + ES_JUMP + 0.5, 2))
            prev = prev + ES_JUMP
        rows += [(_utc_min(d, 9, 30), prev, prev + 1.0, cid), (_utc_min(d, 9, 32), prev + 2.0, prev + 2.5, cid),
                 (_utc_min(d, 15, 59), c - 0.5, c, cid)]
        prev = c
    return [_bars("ES.c.0", "ES.c.0", rows_c1, tick=0.25, volume=2000),
            _bars("ES.c.0", "ES.c.0", soq, tick=0.25, flat_bar=True, volume=1),
            _bars("ES.c.0", "ES.c.0", rows_c2, tick=0.25, volume=2000)]


def vx_frame(closes: dict[dt.date, float]) -> pd.DataFrame:
    """Cboe-style per-contract rows: settle = 20 + 0.5 k - C_VX_PER_ES x (ES close - 4000) (k = contract index), close =
    the same, open = the previous settle + 0.03; one null settle (R4); available the next calendar day 08:00 CT."""
    recs = []
    seq = 0
    for k, exp in enumerate(VX_EXPIRIES):
        name = f"VX.F.{exp.isoformat()}"
        days = [d for d in SESSIONS if exp - dt.timedelta(days=270) <= d <= min(exp, DATA_END)]
        prev_settle = None
        for d in days:
            settle = round(20.0 + 0.5 * k - C_VX_PER_ES * (closes[d] - 4000.0), 4)
            opn = settle + 0.03 if prev_settle is None else prev_settle + 0.03
            s_col = float("nan") if (d, exp) == NULL_SETTLE else settle
            avail = pd.Timestamp(dt.datetime.combine(d + dt.timedelta(days=1), dt.time(8, 0))).tz_localize(CT).tz_convert("UTC")
            recs.append({"instrument_id": name, "event_time": pd.Timestamp(d).tz_localize("UTC"), "available_ts": avail,
                         "valid_from": pd.Timestamp(d).tz_localize("UTC"), "valid_to": FAR, "knowledge_from": avail,
                         "knowledge_to": FAR, "source": "cboe.vx_contracts", "source_seq": seq,
                         "open": opn, "high": max(opn, settle) + 0.05, "low": min(opn, settle) - 0.05, "close": settle,
                         "settle": s_col, "volume": 1000, "open_interest": 0, "efp": 0,
                         "contract_id": int(exp.strftime("%Y%m%d")), "session_phase": "rth"})
            seq += 1
            prev_settle = settle
    f = pd.DataFrame(recs)
    for c in ("event_time", "available_ts", "valid_from", "knowledge_from"):
        f[c] = pd.DatetimeIndex(f[c]).astype("datetime64[us, UTC]")
    return f


def vix_frame(closes: dict[dt.date, float]) -> pd.DataFrame:
    days = [d for d in SESSIONS if d <= DATA_END]
    ev = pd.DatetimeIndex([pd.Timestamp(d).tz_localize("UTC") for d in days]).astype("datetime64[us, UTC]")
    av = pd.DatetimeIndex([_et(d, 16, 30) for d in days]).astype("datetime64[us, UTC]")
    close = [round(20.0 - 0.01 * (closes[d] - 4000.0), 2) for d in days]
    return pd.DataFrame({"instrument_id": "VIX", "event_time": ev, "available_ts": av, "valid_from": ev, "valid_to": FAR,
                         "knowledge_from": av, "knowledge_to": FAR, "source": "cboe.vix_history",
                         "source_seq": range(len(days)), "open": close, "high": close, "low": close, "close": close,
                         "event": None, "session_phase": "rth"})


def dev_series(bump_after: dt.date | None = None) -> dict[dt.date, float]:
    """The synthetic ``vx_fwdvar_dev_second`` value per chain date D: +1 / -1 alternating (mean 0, sd ~ 1) with the
    scenario's overrides; after ``bump_after`` every value is +4 (the PIT test's 'different future')."""
    out = {}
    for i, d in enumerate(SESSIONS):
        v = 1.0 if i % 2 == 0 else -1.0
        v = OVERRIDES.get(d, v)
        if bump_after is not None and d > bump_after:
            v = 4.0
        out[d] = v
    return out


def make_store(tmp_path: Path, bump_after: dt.date | None = None) -> Store:
    root = tmp_path / "data" / "canonical"      # EVAL_WS=tmp_path makes it the attribution's default store
    root.mkdir(parents=True, exist_ok=True)
    closes = es_closes(bump_after)
    s = Store(root)
    frames = es_frames(closes)
    bars = pd.concat(frames, ignore_index=True)
    bars["source_seq"] = range(len(bars))
    s.append(bars, table="bars_1m")
    s.append(vx_frame(closes), table="futures_daily")
    s.append(vix_frame(closes), table="index_daily")
    return Store(root)


class SeriesFeature(mod.FwdvarSecondFeature):
    """Test adapter: the signal from a date-keyed series instead of the option chain; D = the latest visible Cboe VX
    row date (the feature's same-date rule), the designation from the calendar as in src."""

    def __init__(self, series: dict[dt.date, float]) -> None:
        self.series = dict(series)

    def dev(self, ctx: Any, T: pd.Timestamp, vx: pd.DataFrame, d_vx: dt.date) -> tuple[float, dt.date | None]:
        return float(self.series.get(d_vx, float("nan"))), d_vx


def cfg(end: dt.date = END, **over: Any) -> dict[str, Any]:
    c: dict[str, Any] = {
        "instruments": ["ES.c.0"] + [{"name": n, "table": "futures_daily", "bar_seconds": 86400} for n in VX_NAMES],
        "start": START.isoformat(), "end": end.isoformat(), "table": "bars_1m", "bar_seconds": 60,
        "frictionless": True, "allow_unregistered_snapshot": True, "history_days": 14,
        "risk": {"max_abs_position": {"ES.c.0": 16, "default": 16}, "max_order_qty": 16},
        "adv": {"days": 20, "fallback": 1_000_000}, "fill": {"max_wait_bars": 60},
    }
    for k, v in over.items():
        c[k] = {**c[k], **v} if isinstance(v, dict) and isinstance(c.get(k), dict) else v
    return c


def strategy(series: dict[dt.date, float] | None = None, **kw: Any) -> Any:
    s = mod.STRATEGY(**kw)
    s.feature = SeriesFeature(dev_series() if series is None else series)
    return s


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    tmp = tmp_path_factory.mktemp("l2")
    st = make_store(tmp)
    s = strategy()                       # the engine deep-copies it; the copy records under the same diag_id
    res = run(s, "synthetic", cfg(), 1, store=st)
    return {"tmp": tmp, "store": st, "res": res, "diag": mod.DIAG[s.diag_id]["weekly"]}


def _vx_orders(o: pd.DataFrame) -> pd.DataFrame:
    return o[o["instrument"].str.startswith("VX.F.")].reset_index(drop=True)


# ----------------------------------------------------------------------------- (a) contract
def test_registry_contract_and_pickle() -> None:
    assert mod.CANDIDATE == {"entry_z": 1.0, "lots": 4} and mod.GRID == [mod.CANDIDATE] and mod.GRID[0] is mod.CANDIDATE
    sig = inspect.signature(mod.STRATEGY)
    assert {"params", "size_mult", "train"} <= set(sig.parameters)
    assert sig.parameters["size_mult"].kind is inspect.Parameter.KEYWORD_ONLY
    s = mod.STRATEGY()
    assert s.params == mod.CANDIDATE and s.lots == 4 and s.entry_z == 1.0 and hasattr(s, "on_bar")
    assert mod.STRATEGY(train=[("2013-05-20", "2017-12-31")]).params == mod.CANDIDATE
    assert mod.STRATEGY(mod.GRID[0]).params == mod.CANDIDATE
    with pytest.raises(ValueError):
        mod.STRATEGY({"entry_z": 1.0, "lots": 4, "stop": 0.1})
    with pytest.raises(TypeError):
        mod.STRATEGY([1])
    s2 = pickle.loads(pickle.dumps(strategy()))
    assert s2.params == mod.CANDIDATE and isinstance(s2.feature, SeriesFeature)
    assert mod.VX_TAG == "L2" and mod.HEDGE_TAG == "L2.hedge"
    assert not (REPO / "CANDIDATE.yaml").exists() or yaml.safe_load((REPO / "CANDIDATE.yaml").read_text())["strategy"] != "src.strategies.l2_vx_second_fwdvar"


def test_deterministic_two_runs_same_digest(base: dict[str, Any]) -> None:
    again = run(strategy(), "synthetic", cfg(), 1, store=base["store"])
    assert again.digest() == base["res"].digest()
    assert len(base["res"].orders) > 0


# ----------------------------------------------------------------------------- (b) designation and roll
def test_designation_and_roll_orders(base: dict[str, Any]) -> None:
    o = base["res"].orders
    got = [(str(r.submit_ts), r.instrument, r.side, int(r.qty), r.tag) for r in o.itertuples()]
    want = [
        (str(_et(dt.date(2023, 5, 1), 9, 31, 1)), "VX.F.2023-06-21", "sell", 4, "L2"),
        (str(_et(dt.date(2023, 5, 1), 9, 31, 1)), "ES.c.0", "sell", 2, "L2.hedge"),
        (str(_et(dt.date(2023, 5, 22), 9, 31, 1)), "VX.F.2023-06-21", "buy", 4, "L2"),
        (str(_et(dt.date(2023, 5, 22), 9, 31, 1)), "VX.F.2023-07-19", "buy", 4, "L2"),
        (str(_et(dt.date(2023, 5, 22), 9, 31, 1)), "ES.c.0", "buy", 4, "L2.hedge"),
        (str(_et(dt.date(2023, 6, 26), 9, 31, 1)), "VX.F.2023-07-19", "sell", 4, "L2"),
        (str(_et(dt.date(2023, 6, 26), 9, 31, 1)), "ES.c.0", "sell", 2, "L2.hedge"),
        (str(_et(dt.date(2023, 7, 3), 9, 31, 1)), "VX.F.2023-08-16", "sell", 4, "L2"),
        (str(_et(dt.date(2023, 7, 3), 9, 31, 1)), "ES.c.0", "sell", 2, "L2.hedge"),
    ]
    assert got == want
    assert set(o["status"]) == {"filled"}
    # the held contract is closed at the first roll-week decision after its front's VRO and only then
    s = base["res"].stats
    assert s["n_expiry_settled"] == 0 and s["n_roll_held"] == 1          # no VX roll (dated contracts), one ES roll
    assert s["final_positions"] == {"VX.F.2023-08-16": -4, "ES.c.0": -2}
    p = base["res"].positions
    for exp in VX_EXPIRIES:                                               # never a VX position across a VRO
        name = f"VX.F.{exp.isoformat()}"
        after = p[(p["instrument"] == name) & (p["ts"] >= pd.Timestamp(exp).tz_localize("UTC"))]
        assert (after["position"] == 0).all(), name


def test_es_hedge_rolls_at_the_last_tradable_print(base: dict[str, Any]) -> None:
    """INFRA-B-000012: the +2 hedge held through 2023-06-16 rolls at the 09:29 ET ETH close, not the SOQ print."""
    f = base["res"].fills
    rf = f[f["tag"] == "roll"].reset_index(drop=True)
    assert len(rf) == 2 and list(rf["side"]) == ["sell", "buy"] and list(rf["qty"]) == [2, 2]
    assert list(rf["contract_id"]) == [1, 2] and set(rf["liquidity"]) == {"roll"}
    assert list(rf["ts"]) == [_et(ES_EXPIRY, 9, 29, 59), _et(dt.date(2023, 6, 18), 18, 0)]
    closes = es_closes()
    prev = closes[[d for d in SESSIONS if d < ES_EXPIRY][-1]]
    assert float(rf.loc[0, "price"]) == prev                                   # the 09:29 ET ETH close of the expiring contract
    assert float(rf.loc[1, "price"]) == closes[ES_EXPIRY] + ES_JUMP             # the incoming contract's first print (Sunday ETH)
    soq = f[(f["ts"] == _et(ES_EXPIRY, 9, 30)) & (f["instrument"] == "ES.c.0")]
    assert soq.empty                                                      # the closed-phase print is never filled
    assert (rf["order_id"] == 0).all()


# ----------------------------------------------------------------------------- (c) hedge sizing
BETAS = [-0.2, 0.0, 0.05, 0.125, 0.2, 0.3, 0.375, 0.41, 0.6]


def test_hedge_table_at_four_lots() -> None:
    # card: ES target while SHORT VX = -max(1, rhu(beta x 4)), while LONG VX = +max(...): magnitudes 0 0 1 1 1 1 2 2 2
    assert [mod.hedge_target(b, -1, 4) for b in BETAS] == [0, 0, -1, -1, -1, -1, -2, -2, -2]   # SHORT VX -> short ES
    assert [mod.hedge_target(b, +1, 4) for b in BETAS] == [0, 0, 1, 1, 1, 1, 2, 2, 2]          # LONG VX -> long ES
    assert [mod.hedge_target(b, 0, 4) for b in BETAS] == [0] * len(BETAS)                        # flat -> 0
    assert mod.hedge_target(None, -1, 4) == 0 and mod.hedge_target(float("nan"), -1, 4) == 0


def test_hedge_floor_and_scaled_lots() -> None:
    assert mod.scaled_lots(4, 0.25) == 1 and mod.scaled_lots(4, 2) == 8
    assert [mod.hedge_target(b, -1, 1) for b in BETAS if b > 0] == [-1] * 7    # 1 lot: the floor gives 1 ES for every b > 0
    assert mod.hedge_target(0.41, -1, 8) == -3 and mod.hedge_target(0.41, +1, 8) == 3
    assert mod.hedge_target(0.125, -1, 4) == -1 and mod.hedge_target(0.375, -1, 4) == -2   # round half up at .5


def test_hedge_sign_convention_in_plan() -> None:
    for sgn, es in ((-1, -2), (+1, 2)):
        p = mod.plan(_et(dt.date(2023, 5, 8), 9, 31, 1), float("nan"), "VX.F.2023-06-21", {"VX.F.2023-06-21": sgn * 4}, 0.41, 4)
        assert p["es_target"] == es and p["vx_target_by_contract"] == {"VX.F.2023-06-21": sgn * 4}


# ----------------------------------------------------------------------------- (d) z warm-up, NaN, band
def test_zscore_warm_up_and_moments() -> None:
    hist = [1.0, -1.0] * 124                                   # 248 past values
    assert math.isnan(mod.zscore(hist, 4.0))                   # 249 with the current value: < 250
    hist = [1.0, -1.0] * 125                                   # 249 past values -> 250 with the current
    z = mod.zscore(hist, 4.0)
    xs = np.array(hist + [4.0])
    assert z == pytest.approx((4.0 - xs.mean()) / xs.std(ddof=1))
    assert math.isnan(mod.zscore(hist, float("nan")))
    assert math.isnan(mod.zscore([2.0] * 300, 2.0))            # sd 0 -> undefined
    assert mod.MIN_Z_SESSIONS == 250


def test_no_entry_before_250_valid_values_and_hold_rules(base: dict[str, Any]) -> None:
    o = base["res"].orders
    assert (o["submit_ts"] < _et(dt.date(2023, 5, 1), 9, 31, 1)).sum() == 0   # dev +4 on 2022-10-28 did not enter
    w = {r["date"]: r for r in base["diag"]}
    assert w["2022-10-31"]["z"] != w["2022-10-31"]["z"] and w["2022-10-31"]["n_hist"] < 250
    assert w["2023-05-01"]["z"] >= 1.0 and w["2023-05-01"]["action"] == "enter"
    assert w["2023-05-08"]["z"] != w["2023-05-08"]["z"] and w["2023-05-08"]["action"] == "hold"    # NaN -> hold
    assert abs(w["2023-05-15"]["z"]) < 1.0 and w["2023-05-15"]["action"] == "hold"               # inside the band -> hold
    assert w["2023-05-22"]["roll_week"] and w["2023-05-22"]["action"] == "roll_enter"
    assert w["2023-06-26"]["roll_week"] and w["2023-06-26"]["action"] == "roll_exit"


def test_plan_rules_pure() -> None:
    mon = _et(dt.date(2023, 5, 8), 9, 31, 1)                   # not a roll week
    roll = _et(dt.date(2023, 5, 22), 9, 31, 1)                 # roll week (VRO 2023-05-17)
    flat: dict[str, int] = {}
    assert mod.plan(mon, 1.0, "X", flat, 0.4, 4)["vx_target_by_contract"] == {"X": -4}
    assert mod.plan(mon, -1.0, "X", flat, 0.4, 4)["vx_target_by_contract"] == {"X": 4}
    assert mod.plan(mon, 0.99, "X", flat, 0.4, 4)["vx_target_by_contract"] == {}
    assert mod.plan(mon, float("nan"), "X", flat, 0.4, 4)["vx_target_by_contract"] == {}
    assert mod.plan(mon, -3.0, "Y", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {"X": -4}     # hold whatever z
    assert mod.plan(mon, float("nan"), "Y", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {"X": -4}
    assert mod.plan(roll, float("nan"), "Y", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {}   # exit on NaN too
    assert mod.plan(roll, 0.5, "Y", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {}
    assert mod.plan(roll, 2.0, "Y", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {"Y": -4}
    assert mod.plan(roll, -2.0, "Y", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {"Y": 4}
    assert mod.plan(roll, 2.0, "X", {"X": -4}, 0.4, 4)["vx_target_by_contract"] == {"X": -4}     # same contract: no order
    assert mod.plan(mon, 1.0, None, flat, 0.4, 4)["vx_target_by_contract"] == {}                 # no designation
    p = mod.plan(roll, -2.0, "Y", {"X": -4}, 0.4, 4)
    assert p["roll_week"] and p["es_target"] == 2 and p["action"] == "roll_enter"     # LONG VX -> +2 ES
    assert mod.plan(mon, 1.0, "X", flat, 0.4, 2, entry_z=1.5)["vx_target_by_contract"] == {}
    assert mod.plan(mon, 1.5, "X", flat, 0.4, 2, entry_z=1.5)["vx_target_by_contract"] == {"X": -2}


def test_roll_week_and_decision_instants() -> None:
    exps = [dt.date(2023, 5, 17), dt.date(2023, 6, 21)]
    assert mod.is_roll_week(dt.date(2023, 5, 22), exps) and mod.is_roll_week(dt.date(2023, 6, 26), exps)
    assert not mod.is_roll_week(dt.date(2023, 5, 15), exps) and not mod.is_roll_week(dt.date(2023, 5, 29), exps)
    assert not mod.is_roll_week(dt.date(2023, 6, 19), exps)
    with pytest.raises(ValueError):
        mod.is_roll_week(dt.date(2023, 5, 23), exps)            # not a Monday
    days = ses.trading_days("SPX", "2023-06-12", "2023-07-07")
    got = mod.decision_instants(days)
    assert got == [_et(d, 9, 31) for d in (dt.date(2023, 6, 12), dt.date(2023, 6, 20), dt.date(2023, 6, 26), dt.date(2023, 7, 3))]
    assert mod.weekly_sessions(days)[1] == dt.date(2023, 6, 20)   # Juneteenth Monday -> the Tuesday decides


# ----------------------------------------------------------------------------- (e) visibility
def test_future_rows_do_not_change_past_orders(tmp_path: Path, base: dict[str, Any]) -> None:
    """Appending ES bars, VX rows and feature values dated AFTER the decision instants (a different future) changes
    nothing up to them: the shortened-window run on the base store and on the bumped store are identical, and the full
    run's orders / fills up to the shortened end equal the shortened run's (prefix invariance)."""
    st_bumped = make_store(tmp_path / "bumped", bump_after=PIT_END)
    a = run(strategy(), "synthetic", cfg(end=PIT_END), 1, store=base["store"])
    b = run(strategy(dev_series(bump_after=PIT_END)), "synthetic", cfg(end=PIT_END), 1, store=st_bumped)
    assert a.digest() == b.digest() and len(a.orders) == 5
    cols = ["submit_ts", "instrument", "side", "qty", "tag"]
    full = base["res"].orders
    cut = _et(PIT_END, 16, 0)
    pd.testing.assert_frame_equal(full[full["submit_ts"] <= cut][cols].reset_index(drop=True), a.orders[cols].reset_index(drop=True))
    fcols = ["ts", "instrument", "side", "qty", "price", "tag"]
    ff = base["res"].fills
    pd.testing.assert_frame_equal(ff[ff["ts"] <= cut][fcols].reset_index(drop=True), a.fills[fcols].reset_index(drop=True))


def test_beta_uses_only_rows_before_the_decision(base: dict[str, Any]) -> None:
    w = base["diag"]
    pairs = [r for r in w if r.get("pair") is not None]
    assert len(pairs) >= 52
    for r in pairs:
        assert r["pair"]["vx_end"] < r["date"] and r["pair"]["es_end"] < r["date"]     # settles / closes before the decision
        assert r["pair"]["vx_start"] < r["pair"]["vx_end"]
    first_hedged = next(r for r in w if r["beta"] is not None)
    assert first_hedged["n_pairs"] == 52
    assert w[-1]["beta"] == pytest.approx(C_VX_PER_ES * mod.VX_PV / mod.ES_PV, abs=0.02)   # 0.4 by construction
    # the pure estimator on the recorded pairs reproduces the strategy's beta
    xy = [(r["pair"]["es"], r["pair"]["vx"]) for r in pairs]
    assert mod.beta_hat(xy) == pytest.approx(w[-1]["beta"])
    assert mod.beta_hat(xy[:51]) is None and mod.MIN_HEDGE_WEEKS == 52


def test_beta_hat_pure() -> None:
    x = np.arange(60, dtype=float) - 30.0
    assert mod.beta_hat(list(zip(x * 50.0, -0.4 * x * 50.0))) == pytest.approx(0.4)
    assert mod.beta_hat(list(zip(x * 50.0, +0.3 * x * 50.0))) == pytest.approx(-0.3)   # same-sign slope -> negative beta
    assert mod.hedge_target(mod.beta_hat(list(zip(x * 50.0, +0.3 * x * 50.0))), -1, 4) == 0
    assert mod.beta_hat([(1.0, 1.0)] * 60) is None                                        # no variance in x


# ----------------------------------------------------------------------------- (f) fills and marks
def test_vx_fills_at_the_next_rows_open_and_in_flight_orders_are_not_resent(base: dict[str, Any]) -> None:
    f = base["res"].fills
    vx = f[f["instrument"].str.startswith("VX.F.")].sort_values("ts").reset_index(drop=True)
    assert len(vx) == 5
    assert list(vx["ts"]) == [_et(dt.date(2023, 5, 2), 9, 30), _et(dt.date(2023, 5, 23), 9, 30), _et(dt.date(2023, 5, 23), 9, 30),
                              _et(dt.date(2023, 6, 27), 9, 30), _et(dt.date(2023, 7, 5), 9, 30)]   # Tuesday 08:30 CT open (07-04 holiday -> 07-05)
    rows = base["store"].as_of(pd.Timestamp("2030-01-01T00:00:00Z"), VX_NAMES, ["open", "settle"], table="futures_daily")
    rows["date"] = pd.to_datetime(rows["event_time"], utc=True).dt.date
    for r in vx.itertuples():
        row = rows[(rows["instrument_id"] == r.instrument) & (rows["date"] == pd.Timestamp(r.ts).tz_convert(NY).date())]
        assert float(r.price) == float(row["open"].iloc[0]) and float(r.price) != float(row["settle"].iloc[0])
    o = _vx_orders(base["res"].orders)
    assert len(o) == 5 and o["submit_ts"].nunique() == 4                 # one order per decision, nothing re-sent
    # null settle (2023-05-10, VX.F.2023-06-21 held short) -> marked / settled at the close
    s = base["res"].settlements
    null_day = s[(s["instrument"] == "VX.F.2023-06-21") & (pd.to_datetime(s["ts"], utc=True).dt.tz_convert(NY).dt.date == NULL_SETTLE[0])]
    assert len(null_day) == 1 and null_day["kind"].iloc[0] == "daily"
    row = rows[(rows["instrument_id"] == "VX.F.2023-06-21") & (rows["date"] == NULL_SETTLE[0])]
    assert math.isnan(float(row["settle"].iloc[0]))
    closes = base["store"].as_of(pd.Timestamp("2030-01-01T00:00:00Z"), "VX.F.2023-06-21", ["close"], table="futures_daily")
    closes["date"] = pd.to_datetime(closes["event_time"], utc=True).dt.date
    assert float(null_day["settle_price"].iloc[0]) == float(closes[closes["date"] == NULL_SETTLE[0]]["close"].iloc[0])


# ----------------------------------------------------------------------------- (g) attribution identity
def test_attribution_identity_on_a_costed_synthetic_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    st = make_store(tmp_path)
    monkeypatch.setenv("EVAL_WS", str(tmp_path))
    c = cfg(frictionless=False, costs={"path": "configs/costs.yaml"})
    res = run(strategy(), "synthetic", c, 1, store=st)
    assert res.stats["costs_paid"] > 0
    out = tmp_path / "run"
    out.mkdir()
    res.fills.to_parquet(out / "fills.parquet")
    res.positions.to_parquet(out / "positions.parquet")
    res.pnl_daily.rename("pnl").to_frame().to_parquet(out / "pnl_daily.parquet")
    a = attr.attribute(str(out))
    assert set(a) == {"implied_paid", "realized_harvested", "hedge_cost", "spread_fees"}
    net = a["implied_paid"] - a["realized_harvested"] - a["hedge_cost"] - a["spread_fees"]
    assert net == pytest.approx(res.stats["net_pnl"], abs=1e-6)
    assert a["spread_fees"] == pytest.approx(res.stats["costs_paid"], abs=1e-6)
    hedge = res.fills[res.fills["tag"] == mod.HEDGE_TAG]
    assert len(hedge) == 4 and set(hedge["instrument"]) == {"ES.c.0"}
    assert a["realized_harvested"] != 0.0
    # the hedge leg is the tagged fills plus the engine's roll legs of the same ES position (ruling)
    roll = res.fills[res.fills["tag"] == "roll"]
    assert len(roll) == 2 and set(roll["instrument"]) == {"ES.c.0"}


# ----------------------------------------------------------------------------- (h) size_mult
def test_size_mult_scales_lots_and_hedge(base: dict[str, Any]) -> None:
    assert [mod.STRATEGY(size_mult=m).lots for m in (0.25, 0.5, 1, 2, 4)] == [1, 2, 4, 8, 16]
    assert mod.STRATEGY(size_mult=0.3).lots == 1 and mod.STRATEGY(size_mult=0.375).lots == 2   # round half up, min 1
    with pytest.raises(ValueError):
        mod.STRATEGY(size_mult=0)
    res = run(strategy(size_mult=2.0), "synthetic", cfg(), 1, store=base["store"])
    o = res.orders
    assert list(_vx_orders(o)["qty"]) == [8, 8, 8, 8, 8]
    es = o[o["instrument"] == "ES.c.0"]
    assert list(es["qty"]) == [3, 6, 3, 3] and list(es["side"]) == ["sell", "buy", "sell", "sell"]   # 0.4 x 8 = 3.2 -> 3


# ----------------------------------------------------------------------------- set_lots (review A5; BOOK W2 / W4)
class SetLotsAt(mod.L2VxSecondFwdvar):
    """Calls set_lots inside the run (the engine deep-copies the strategy, so an outside call after the start is lost)."""

    def __init__(self, when: dt.date, lots: int) -> None:
        super().__init__()
        self.when, self.new_lots = when, lots

    def _decide(self, ctx: Any, d: dt.date) -> None:
        if d == self.when:
            self.set_lots(self.new_lots)
        super()._decide(ctx, d)


def test_set_lots_applies_at_the_next_weekly_decision_and_keeps_an_open_position(base: dict[str, Any]) -> None:
    s = SetLotsAt(dt.date(2023, 5, 8), 8)          # called while SHORT 4 x 06-21 is held (entered 05-01)
    s.feature = SeriesFeature(dev_series())
    res = run(s, "synthetic", cfg(), 1, store=base["store"])
    o = res.orders
    got = [(str(r.submit_ts), r.instrument, r.side, int(r.qty), r.tag) for r in o.itertuples()]
    want = [
        (str(_et(dt.date(2023, 5, 1), 9, 31, 1)), "VX.F.2023-06-21", "sell", 4, "L2"),
        (str(_et(dt.date(2023, 5, 1), 9, 31, 1)), "ES.c.0", "sell", 2, "L2.hedge"),
        (str(_et(dt.date(2023, 5, 22), 9, 31, 1)), "VX.F.2023-06-21", "buy", 4, "L2"),      # the open position keeps 4
        (str(_et(dt.date(2023, 5, 22), 9, 31, 1)), "VX.F.2023-07-19", "buy", 8, "L2"),      # the next entry is 8 lots
        (str(_et(dt.date(2023, 5, 22), 9, 31, 1)), "ES.c.0", "buy", 5, "L2.hedge"),         # -2 -> +3 (0.4 x 8 = 3.2 -> 3)
        (str(_et(dt.date(2023, 6, 26), 9, 31, 1)), "VX.F.2023-07-19", "sell", 8, "L2"),
        (str(_et(dt.date(2023, 6, 26), 9, 31, 1)), "ES.c.0", "sell", 3, "L2.hedge"),
        (str(_et(dt.date(2023, 7, 3), 9, 31, 1)), "VX.F.2023-08-16", "sell", 8, "L2"),
        (str(_et(dt.date(2023, 7, 3), 9, 31, 1)), "ES.c.0", "sell", 3, "L2.hedge"),
    ]
    assert got == want
    w = {r["date"]: r for r in mod.DIAG[s.diag_id]["weekly"]}
    assert w["2023-05-01"]["lots"] == 4 and w["2023-05-08"]["lots"] == 8        # the call precedes 05-08's decision: applied there
    assert w["2023-05-08"]["es_target"] == -2 and w["2023-05-15"]["es_target"] == -2   # hedge stays on the held 4 lots
    assert w["2023-05-22"]["lots"] == 8 and w["2023-05-22"]["es_target"] == 3
    with pytest.raises(ValueError):
        mod.STRATEGY().set_lots(0)
    # the pure rule: a held position keeps its lots and its hedge; a fresh entry takes the new lots
    mon = _et(dt.date(2023, 5, 8), 9, 31, 1)
    p = mod.plan(mon, float("nan"), "Y", {"X": -4}, 0.3, 6)
    assert p["vx_target_by_contract"] == {"X": -4} and p["es_target"] == -1          # 0.3 x 4 = 1.2 -> 1
    p = mod.plan(mon, 2.0, "Y", {}, 0.3, 6)
    assert p["vx_target_by_contract"] == {"Y": -6} and p["es_target"] == -2          # 0.3 x 6 = 1.8 -> 2


# ----------------------------------------------------------------------------- the ctx feature path (pure parts)
def test_option_ids_in_windows() -> None:
    """Review A4 / INFRA-B-000014: the selection src/features/runtime._spx_option_ids makes, on the engine's
    point-in-time listing: SPX / SPXW roots, expiry inside an inclusive window, sorted; an off-grid strike is kept."""
    listing = ["SPXO.SPXW.2023-09-11.P.1407", "VIXO.VIX.2023-09-13.C.20", "SPXO.SPX.2023-12-15.P.4000",
               "SPXO.SPXW.2023-09-08.P.4500", "SPXO.SPXW.2023-09-11.C.1206", "SPXO.SPXW.2023-09-15.C.4400",
               "SPXO.SPXW.2023-09-01.C.4400", "SPXO.SPXW.2023-09-18.C.4400", "OPT.SPY.2023-09-08.C.440", "SPXO.bad"]
    win = [(dt.date(2023, 9, 1), dt.date(2023, 9, 15))]
    got = mod.option_ids_in_windows(listing, win)
    assert got == ["SPXO.SPXW.2023-09-01.C.4400", "SPXO.SPXW.2023-09-08.P.4500", "SPXO.SPXW.2023-09-11.C.1206",
                   "SPXO.SPXW.2023-09-11.P.1407", "SPXO.SPXW.2023-09-15.C.4400"]      # bounds inclusive, sorted, off-grid kept
    two = [(dt.date(2023, 9, 10), dt.date(2023, 9, 12)), (dt.date(2023, 12, 1), dt.date(2023, 12, 31))]
    assert mod.option_ids_in_windows(listing, two) == ["SPXO.SPX.2023-12-15.P.4000", "SPXO.SPXW.2023-09-11.C.1206",
                                                        "SPXO.SPXW.2023-09-11.P.1407"]
    assert mod.option_ids_in_windows(listing, []) == [] and mod.option_ids_in_windows([], win) == []
    assert not hasattr(mod, "option_id_grid") and not hasattr(mod, "STRIKE_MAX")
    assert mod.contract_name(np.datetime64("2023-06-21")) == "VX.F.2023-06-21"


def test_feature_dev_requests_exactly_the_listed_ids_in_the_windows() -> None:
    """FwdvarSecondFeature.dev on a hand-built Context: the ids passed to as_of for options_eod are exactly
    option_ids_in_windows(ctx.instruments(options_eod, 'SPXO.'), fwdvar.expiry_windows(D_vx, 1)) and nothing else."""
    from src.backtest.strategy_api import Context
    from src.features import fwdvar

    d_vx = dt.date(2023, 8, 25)
    T = mod.decision_ts(dt.date(2023, 8, 28))
    windows = fwdvar.expiry_windows(np.datetime64(d_vx), 1)
    inside = [f"SPXO.SPXW.{windows[0][0] + dt.timedelta(days=3)}.C.1206", f"SPXO.SPX.{windows[1][1]}.P.4000",
              f"SPXO.SPXW.{windows[0][1]}.P.4495"]
    outside = ["SPXO.SPXW.2023-09-11.C.1206", "SPXO.SPX.2024-06-21.C.5000", "SPXO.SPXW.2010-01-15.P.1000"]
    listing = sorted(inside + outside, reverse=True)
    calls: list[tuple[str, str | None]] = []
    requests: list[tuple[str | None, list[str]]] = []

    def as_of(instruments: Any, fields: Any, table: str | None = None, lookback: Any = None) -> pd.DataFrame:
        requests.append((table, list(instruments) if not isinstance(instruments, str) else [instruments]))
        return pd.DataFrame()

    def instruments(table: str, prefix: str | None = None) -> list[str]:
        calls.append((table, prefix))
        return [i for i in listing if prefix is None or i.startswith(prefix)]

    ctx = Context(lambda: T, as_of, lambda i: 0, lambda o: 0, lambda oid: False, instruments)
    vx = vx_frame(es_closes())
    vx = vx[vx["instrument_id"] == "VX.F.2023-10-18"]
    dev, D = mod.FwdvarSecondFeature().dev(ctx, T, vx, d_vx)
    assert math.isnan(dev) and D is None                       # no option rows -> undefined, by the feature's own rule
    assert calls == [(mod.OPT_TABLE, fwdvar.OPT_PREFIX)]
    opt = [ids for table, ids in requests if table == mod.OPT_TABLE]
    assert opt == [mod.option_ids_in_windows(listing, windows)] and opt[0] == sorted(inside)
    assert [table for table, _ in requests] == [mod.OPT_TABLE, mod.RATES_TABLE]
    assert [ids for table, ids in requests if table == mod.RATES_TABLE] == [[fwdvar.RATE_SHORT, fwdvar.RATE_LONG]]


# ----------------------------------------------------------------------------- configs
def _load(name: str) -> dict[str, Any]:
    return yaml.safe_load((REPO / "configs" / name).read_text(encoding="utf-8"))


def test_run_configs() -> None:
    full, smoke = _load("backtest_l2_vx_second_fwdvar.yaml"), _load("backtest_l2_smoke_2015_2017.yaml")
    screen = _load("backtest_l2_screen_2013_2017.yaml")
    for rc in (full, smoke, screen):
        assert set(rc) <= set(DEFAULTS), sorted(set(rc) - set(DEFAULTS))
        assert rc["instruments"][0] == "ES.c.0" and rc["table"] == "bars_1m" and rc["bar_seconds"] == 60
        names = [e["name"] for e in rc["instruments"][1:]]
        assert all(e == {"name": n, "table": "futures_daily", "bar_seconds": 86400} for e, n in zip(rc["instruments"][1:], names))
        exps = [dt.date.fromisoformat(n[len("VX.F."):]) for n in names]
        assert exps == sorted(exps) and len(set(exps)) == len(exps) and len(exps) >= 140
        assert all(ses.vx_expiry(e.year, e.month) == e for e in exps)
        assert exps[0] == dt.date(2013, 5, 22) and exps[-1] >= dt.date(2025, 6, 18)
        assert rc["costs"] == {"path": "configs/costs.yaml", "version": "costs-1.4.0"}
        assert rc["frictionless"] is False and rc["fill"]["latency_bars"] == 1 and rc["history_days"] == 14
        assert rc["risk"] == {"max_abs_position": {"ES.c.0": 8, "default": 8}, "max_order_qty": 8}
        assert float(rc["initial_cash"]) == 1_000_000 and rc["strategy_phases"] == ["rth"]
    assert str(full["start"]) == "2013-05-20" and str(full["end"]) == "2025-06-30"
    assert str(smoke["start"]) == "2015-03-30" and str(smoke["end"]) == "2017-12-31"
    assert str(screen["start"]) == "2013-05-20" and str(screen["end"]) == "2017-12-31"     # review A3: COMP-L2's config
    assert full["instruments"] == smoke["instruments"] == screen["instruments"]
