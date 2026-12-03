"""RSI-MONET-001 (trial RSI-R-000001): the v006 monetisation candidate src/strategies/rsi_monet_v006.

Contract tests run without the store; the ``@needs_store`` tests read the real canonical layer (skipped when absent)
and stay cheap (a handful of forecasts, no engine run).
"""
from __future__ import annotations

import datetime as dt
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.strategies import rsi_monet_v006 as pkg
from src.strategies.rsi_monet_v006 import ctx_adapter as ca
from src.strategies.rsi_monet_v006 import strategy as stg

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "canonical"
needs_store = pytest.mark.skipif(not (STORE / "bars_1m").exists() or not (STORE / "options_eod").exists(),
                                 reason="canonical store (bars_1m, options_eod) not present")


# These three pin the REGISTERED trial state of RSI-R-000001 (code_sha 0223ee2: v006 as it was then, r-bar phi 0.1909,
# a root CANDIDATE.yaml). They hold in the trial's worktree, where the frozen gate runs; on master v006 and r-bar moved
# with PLAYER-RSI-004 and no root CANDIDATE.yaml is kept (coordinator rule), so they are skipped there.
def _is_own_handle() -> bool:
    """True only when the root CANDIDATE.yaml is RSI-R-000001's: another trial's branch carries its own handle
    (coordinator ruling 2026-11-22, the book-package review (ii))."""
    p = ROOT / "CANDIDATE.yaml"
    if not p.exists():
        return False
    c = yaml.safe_load(p.read_text()) or {}
    return c.get("trial_id") == "RSI-R-000001" or c.get("strategy") == "src.strategies.rsi_monet_v006"


registered_trial = pytest.mark.skipif(not _is_own_handle(),
                                      reason="registered trial state lives in the RSI-R-000001 worktree, not on master or another trial's branch")


@registered_trial
def test_v006_pipeline_is_a_byte_copy():
    a = (ROOT / "rsi/versions/v006/pipeline.py").read_bytes()
    b = (ROOT / "src/strategies/rsi_monet_v006/v006_pipeline.py").read_bytes()
    assert a == b


@registered_trial
def test_params_and_phi_equal_the_harness_files():
    p = json.loads((ROOT / "rsi/versions/v006/params.json").read_text())
    assert ca.V006_PARAMS == {k: v for k, v in p.items() if not k.startswith("_")}
    assert ca.PHI == json.loads((ROOT / "rsi/versions/r-bar/params.json").read_text())["phi"]


def test_calendar_copy_equals_fake_api():
    from rsi._testing import fake_api as fa

    assert ca.UNSCHEDULED_CLOSURES == fa.UNSCHEDULED_CLOSURES
    assert (ca.HISTORY_START, ca.TEST_END, ca.CALENDAR_HORIZON) == (fa.HISTORY_START, fa.TEST_END, fa.CALENDAR_HORIZON)
    assert inspect.getsource(ca.Calendar.known_at) == inspect.getsource(fa.Calendar.known_at)
    c1, c2 = ca.Calendar.from_payload(ca.calendar_payload()), fa.Calendar.from_payload(fa.calendar_payload())
    for d in ("2012-10-26", "2012-10-29", "2018-11-30", "2018-12-03", "2021-03-01"):
        day = dt.date.fromisoformat(d)
        assert c1.known_at(day) == c2.known_at(day)


def test_trading_cutoff_is_the_scheduled_close():
    assert ca.trading_cutoff("2021-03-01") == pd.Timestamp("2021-03-01 21:00", tz="UTC")      # EST 16:00
    assert ca.trading_cutoff("2021-07-01") == pd.Timestamp("2021-07-01 20:00", tz="UTC")      # EDT 16:00
    assert ca.trading_cutoff("2021-11-26") == pd.Timestamp("2021-11-26 18:00", tz="UTC")      # early close 13:00 EST


def test_bind_drops_rows_after_the_cutoff():
    T = pd.Timestamp("2021-03-01 21:00", tz="UTC")
    df = pd.DataFrame({"event_time": [T - pd.Timedelta(minutes=2), T - pd.Timedelta(minutes=1)],
                       "available_ts": [T - pd.Timedelta(seconds=59), T + pd.Timedelta(seconds=1)],
                       "knowledge_from": [T - pd.Timedelta(seconds=59), T + pd.Timedelta(seconds=1)],
                       "valid_from": [T - pd.Timedelta(minutes=2), T - pd.Timedelta(minutes=1)], "x": [1, 2]})
    assert ca.bind(df, T)["x"].tolist() == [1]


def test_adapter_has_no_metadata_or_feature_path():
    f = ca.Forecaster()
    ctx = f.ctx_for(object(), "2021-03-01")
    with pytest.raises(NotImplementedError):
        ctx.data.instruments("options_eod")
    with pytest.raises(NotImplementedError):
        ctx.features(["rv_rth_30m"])
    assert ctx.next_session() == dt.date(2021, 3, 2)
    assert ctx.params == ca.V006_PARAMS


def test_option_ids_cover_the_v006_band():
    ids = ca.option_ids(pd.Timestamp("2021-02-26"), 3811.15)
    ks = sorted({float(i.split(".", 4)[4]) for i in ids})
    assert ks[0] >= 3811.15 * 0.95 and ks[-1] <= 3811.15 * 1.05 and all(k % 5 == 0 for k in ks)
    exps = sorted({i.split(".")[2] for i in ids})
    assert exps[0] == "2021-02-27" and exps[-1] == "2021-04-02"
    assert {i.split(".")[1] for i in ids} == {"SPX", "SPXW"}


def test_candidate_contract():
    assert stg.K_BY_QUANTILE, "k must be preregistered from explore before any run"
    assert stg.GRID[0] is stg.CANDIDATE and len(stg.GRID) == 3
    assert {g["k_quantile"] for g in stg.GRID} == set(stg.K_BY_QUANTILE)
    sig = inspect.signature(stg.STRATEGY)
    assert {"params", "size_mult", "train"} <= set(sig.parameters)
    assert pkg.STRATEGY is stg.STRATEGY and pkg.GRID is stg.GRID and pkg.CANDIDATE is stg.CANDIDATE
    with pytest.raises(ValueError):
        stg.STRATEGY({"k_quantile": 0.6})
    with pytest.raises(ValueError):
        stg.STRATEGY({"bogus": 1})
    assert [stg.STRATEGY(size_mult=m).qty for m in (0.25, 0.5, 1, 2, 4)] == [1, 2, 5, 10, 20]
    k = [stg.STRATEGY(g).k for g in stg.GRID]
    assert k[1] < k[0] < k[2]


@registered_trial
def test_candidate_yaml_and_config():
    c = yaml.safe_load((ROOT / "CANDIDATE.yaml").read_text())
    assert c["trial_id"] == "RSI-R-000001" and c["family"] == "RSI-R"
    assert c["strategy"] == "src.strategies.rsi_monet_v006"
    assert c["config"] == "configs/backtest_rsi_monet_v006.yaml" and c["fits_in_sample"] is False
    cfg = yaml.safe_load((ROOT / c["config"]).read_text())
    assert cfg["end"] <= "2025-06-30" and cfg["costs"]["version"] == "costs-1.4.0"
    assert yaml.safe_load((ROOT / "configs/costs.yaml").read_text())["version"] == "costs-1.4.0"
    names = [e if isinstance(e, str) else e["name"] for e in cfg["instruments"]]
    assert names[0] == stg.HEDGE
    uni = stg.parse_universe(names)
    assert len(uni) >= 48 and all(len(v) >= 20 for v in uni.values())


def test_signal_and_delta():
    assert stg.signal(0.3, 0.2) == 1 and stg.signal(-0.3, 0.2) == -1 and stg.signal(0.1, 0.2) == 0
    assert stg.signal(float("nan"), 0.2) == 0
    dc, dp = stg.straddle_delta(4000.0, 4000.0, 0.0004)
    assert 0.5 < dc < 0.51 and -0.5 < dp < -0.49 and abs(dc + dp - (2 * dc - 1)) < 1e-12


def test_parse_universe_needs_both_legs():
    u = stg.parse_universe(["ES.c.0", "SPXO.SPX.2021-04-16.C.3900", "SPXO.SPX.2021-04-16.P.3900",
                            "SPXO.SPX.2021-04-16.C.3925"])
    assert u == {"2021-04-16": [3900.0]}


@needs_store
def test_incremental_load_rv_equals_the_verbatim_stage():
    from rsi._testing import fake_api as fa
    from src.data.store import Store
    from src.strategies.rsi_monet_v006 import v006_pipeline as v

    st = Store(STORE)
    f = ca.Forecaster()
    cal = fa.Calendar.from_payload(fa.calendar_payload())
    for d in ("2021-03-03", "2021-03-04", "2021-03-08"):
        T = ca.trading_cutoff(d)
        mine = f.load_rv(f.ctx_for(ca.StoreSource(st, T), d), ca.StoreSource(st, T))
        mine.pop("_close_series")
        c = fa.Ctx(fa.Sample(dt.date.fromisoformat(d), T), fa.DataView(st, T), {}, {}, "v006", cal)
        ref = v.load_rv(c, c.sample, {})
        assert mine["dates"] == ref["dates"] and mine["close_px"] == ref["close_px"]
        for k in ("rv", "rsn", "gap2"):
            np.testing.assert_array_equal(np.array(mine[k]), np.array(ref[k]))


@needs_store
def test_forecast_reads_nothing_after_the_cutoff():
    """The IV2 chain is D-1's (the D chain is not visible at 16:00) and the forecast equals itself when the source
    clock is hours later (every read is bound to the cutoff)."""
    from src.data.store import Store

    st = Store(STORE)
    d = "2021-03-03"
    T = ca.trading_cutoff(d)
    a = ca.Forecaster().forecast(ca.StoreSource(st, T), d)
    b = ca.Forecaster().forecast(ca.StoreSource(st, T + pd.Timedelta(hours=6)), d)
    assert a["stages"]["implied_var"]["chain_date"] == "2021-03-02"
    assert a["s"] == b["s"] and a["h_rth"] == b["h_rth"] and a["iv2_cc"] == b["iv2_cc"]
    assert np.isfinite(a["s"])
