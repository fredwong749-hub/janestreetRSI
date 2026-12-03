"""Quote-based fills and marks for SPX index options (INFRA-B-000008): config, clock ordering, eligibility in both
cases, no-bid rule, close-sample marks, Result counts / digest, checkpoint across quote events, costs-1.2.0, the four
hand-computed scenarios, the B6 twin and the judge rule (JUDGE-QUOTES) checked against the store.
Docs: docs/infra/engine.md 'Options: quote fills (INFRA-B-000008)', docs/infra/scenarios.md."""
from __future__ import annotations

import hashlib
import math
import pickle
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.backtest.costs import CostModel
from src.backtest.event_driven import Checkpoint, ConfigError, ENGINE_VERSION, load_config, run
from src.backtest.option_twin import option_leg_pnl
from src.backtest.scenarios import ScriptAt
from src.backtest.strategy_api import BUY, SELL, Order
from tests.fixtures.quote_scenarios import (P_PX, Q_C, Q_C_QUOTES, Q_C_ROWS, Q_FEES, Q_HALF, Q_IMPACT, Q_W, Q_W_QUOTES,
                                            Q_W_ROWS, QUOTE_SCENARIOS, QUOTE_TABLE, REAL, make_quote_store, qcfg, qspec,
                                            quote_rows, run_quote_scenario)
from tests.fixtures.options_scenarios import OPTION_SCENARIOS, option_rows

REPO = Path(__file__).resolve().parents[1]
COSTS = REPO / "configs" / "costs.yaml"
UTC = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


def _store(tmp: Path, name: str = "q", quotes: list | None = None, rows: list | None = None, inst: str = Q_C):
    return make_quote_store(tmp, name, [option_rows(inst, rows or Q_C_ROWS)],
                            [quote_rows(inst, quotes if quotes is not None else Q_C_QUOTES)])


# ----------------------------------------------------------------------------- scenarios (hand numbers)
@pytest.mark.parametrize("name", list(QUOTE_SCENARIOS))
def test_quote_scenario_matches_hand_numbers(name: str, tmp_path: Path) -> None:
    r = run_quote_scenario(name, tmp_path)
    assert r["match"], {k: (r["expected"][k], r["actual"][k]) for k in r["expected"] if r["expected"][k] != r["actual"][k]}


def test_hand_numbers_spelled_out() -> None:
    """Recomputed from the fixture rows, independently of the scenario module's constants."""
    imp = 0.05 * math.sqrt(1 / ((900 + 1100) / 2)) * ((66.10 + 66.90) / 2) * 100
    assert imp == pytest.approx(10.514573, abs=1e-6) and Q_IMPACT == pytest.approx(imp, abs=1e-12)
    assert 66.50 + (40.00 + imp) / 100 > 66.90                          # clipped to the ask
    assert (67.90 - 66.90) * 100 - 1.53 - imp == pytest.approx(87.955427, abs=1e-6)
    assert (10.25 - 66.90) * 100 - 1.53 - imp == pytest.approx(-5677.044573, abs=1e-6)
    px = 61.00 - (112.00 + 0.05 * math.sqrt(1 / 1175) * 56.00 * 100) / 100
    assert px == pytest.approx(P_PX, abs=1e-12) and 55.0 < px < 63.0
    assert ((64.60 + 65.40) / 2, (67.50 + 68.30) / 2, 0.10 / 2) == pytest.approx((65.00, 67.90, 0.05))
    assert (5930 - 5960) * 50 + (62.00 - 66.90) * 100 == pytest.approx(-1990.0)


@pytest.mark.parametrize("name", list(QUOTE_SCENARIOS))
def test_b4_identities(name: str, tmp_path: Path) -> None:
    res = run_quote_scenario(name, tmp_path)["ctx"]["res"]
    st = res.stats
    assert math.fsum(st["pnl_by_instrument"].values()) == pytest.approx(st["net_pnl"], abs=1e-9)
    assert math.fsum(st["gross_by_instrument"].values()) == pytest.approx(st["gross_pnl"], abs=1e-9)
    assert math.fsum(st["costs_by_instrument"].values()) == pytest.approx(st["costs_paid"], abs=1e-9)
    assert float(res.pnl_daily.sum()) + st["pnl_after_last_settlement"] == pytest.approx(st["net_pnl"], abs=1e-9)
    f = res.fills
    assert (f["ts"] > f["order_ts"]).all()  # never a signal-bar fill
    q = st["quotes"]
    assert sum(q["fills_by_quote_source"].values()) == len(f)
    assert sum(q["settlements_by_mark_source"].values()) == len(res.settlements)
    assert math.fsum(q["spread_cost_by_quote_source"].values()) == pytest.approx(float(f["half_spread"].sum()), abs=1e-12)
    # one settlement per (instrument, New York date)
    nyd = pd.DatetimeIndex(res.settlements["ts"]).tz_convert("America/New_York").date
    assert not pd.Series(list(zip(res.settlements["instrument"], nyd))).duplicated().any()


# ----------------------------------------------------------------------------- judge rule, checked against the store
@pytest.mark.parametrize("name", list(QUOTE_SCENARIOS))
def test_judge_rule_against_store(name: str, tmp_path: Path) -> None:
    """JUDGE-QUOTES rule (contract + coordinator ruling): every cbbo fill = the store's open sample ask (buy) / bid
    (sell) of its date, spread cost (ask-bid)/2*100*qty on costed runs (0 frictionless); no cbbo sell at bid 0; every
    cbbo settlement = the close sample mid; no trade_close settlement on a date with a close sample (expiry exempt);
    no proxy fill when a FILLABLE open sample existed strictly after order_ts and before the fill."""
    c = run_quote_scenario(name, tmp_path)["ctx"]
    res, st, cfg = c["res"], c["store"], load_config(c["cfg"])
    qs = st.as_of(UTC(cfg["end"]) + pd.Timedelta(days=1), c["inst"], None, table=QUOTE_TABLE)
    qs = qs.assign(day=pd.DatetimeIndex(qs["event_time"]).tz_convert("America/New_York").date)
    opens, closes = qs[qs["sample"] == "open"], qs[qs["sample"] == "close"]
    f = res.fills[res.fills["instrument"] == c["inst"]]
    for _, row in f[f["quote_source"] == "cbbo"].iterrows():
        o = opens[opens["event_time"] == row["ts"]]
        assert len(o) == 1
        want = float(o["ask"].iloc[0]) if row["side"] == BUY else float(o["bid"].iloc[0])
        assert abs(float(row["price"]) - want) <= 1e-9
        assert row["side"] == BUY or float(o["bid"].iloc[0]) > 0
        spread = (float(o["ask"].iloc[0]) - float(o["bid"].iloc[0])) / 2 * 100 * int(row["qty"])
        assert abs(float(row["half_spread"]) - (0.0 if cfg["frictionless"] else spread)) <= 1e-9
    orders = res.orders.set_index("order_id")
    for _, row in f[f["quote_source"] == "proxy"].iterrows():
        sub = pd.Timestamp(orders.loc[row["order_id"], "submit_ts"])
        between = opens[(opens["event_time"] > sub) & (opens["event_time"] < row["ts"])]
        fillable = between if row["side"] == BUY else between[between["bid"] > 0]
        assert fillable.empty, (row.to_dict(), fillable)
    s = res.settlements[res.settlements["instrument"] == c["inst"]]
    exp_day = pd.Timestamp(c["inst"].split(".")[2]).date()
    for _, row in s.iterrows():
        day = pd.Timestamp(row["ts"]).tz_convert("America/New_York").date()
        cl = closes[closes["day"] == day]
        if row["mark_source"] == "cbbo":
            b, a = float(cl["bid"].iloc[0]), float(cl["ask"].iloc[0])
            assert abs(float(row["settle_price"]) - ((b + a) / 2 if b > 0 else a / 2)) <= 1e-9
            assert pd.Timestamp(row["ts"]) == cl["event_time"].iloc[0]
        elif row["mark_source"] == "trade_close":
            assert cl.empty or day == exp_day


# ----------------------------------------------------------------------------- B6 twin
@pytest.mark.parametrize("name", list(QUOTE_SCENARIOS))
def test_twin_equals_engine(name: str, tmp_path: Path) -> None:
    c = run_quote_scenario(name, tmp_path)["ctx"]
    cfg = load_config(c["cfg"])
    cm = None if cfg["frictionless"] else CostModel.from_yaml(COSTS)
    twin, diag = option_leg_pnl(c["store"], cfg, c["inst"], c["decisions"], cm)
    res = c["res"]
    eng_leg = res.stats["pnl_by_instrument"][c["inst"]]
    assert abs(diag["total"] - eng_leg) <= 1e-12 * max(1.0, abs(eng_leg))
    eng = res.pnl_daily.copy()
    eng.index = pd.DatetimeIndex(eng.index).astype("datetime64[ns, UTC]")
    if "es_daily_hand" in c:
        es = pd.Series(c["es_daily_hand"])
        es.index = pd.DatetimeIndex(pd.to_datetime(es.index)).tz_localize("UTC").astype("datetime64[ns, UTC]")
        twin = twin.add(es, fill_value=0.0)
    twin = twin.reindex(eng.index)
    assert twin.notna().all() and len(twin) == len(eng)
    assert float(np.max(np.abs(twin.to_numpy() - eng.to_numpy()))) <= 1e-12 * max(1.0, float(eng.abs().max()))
    assert diag["costs"] == pytest.approx(res.stats["costs_paid"], abs=1e-12)
    eng_px = res.fills.loc[(res.fills["instrument"] == c["inst"]) & (res.fills["liquidity"] != "expiry"), "price"].tolist()
    assert max((abs(a - b[3]) for a, b in zip(eng_px, diag["fills"])), default=0.0) <= 1e-12
    assert [b[4] for b in diag["fills"]] == res.fills.loc[(res.fills["instrument"] == c["inst"])
                                                           & (res.fills["liquidity"] != "expiry"), "quote_source"].tolist()


# ----------------------------------------------------------------------------- clock / eligibility
def test_event_ordering_on_a_quoted_day(tmp_path: Path) -> None:
    """On a quoted date D the instrument's events are: the daily row of D-1 at D 00:00:01 UTC, the 09:31 ET open
    sample (+1 s), the 16:15 ET close sample (+1 s); D's own daily row comes at D+1 00:00:01."""
    res = run(ScriptAt({}), "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21"), 1, store=_store(tmp_path))
    ts = [t.strftime("%m-%dT%H:%M:%S") for t in res.positions["ts"]]
    assert ts == ["05-16T00:00:01", "05-16T13:31:01", "05-16T20:15:01", "05-17T00:00:01", "05-19T13:31:01",
                  "05-19T20:15:01", "05-20T00:00:01", "05-21T00:00:01"]
    assert res.stats["n_bars"] == len(ts)


@pytest.mark.parametrize("clock, fill_ts, source", [
    # next date IS quoted: decided on the 05-16 row event (05-17 00:00:01) -> the 05-19 09:31 ET sample
    ("2025-05-17T00:00:01", "2025-05-19T13:31", "cbbo"),
    # decided on the 05-15 row event (05-16 00:00:01) -> the 05-16 09:31 sample of that same date
    ("2025-05-16T00:00:01", "2025-05-16T13:31", "cbbo"),
    # decided at the 05-16 open sample (13:31:01): the sample itself is not eligible, 05-16's row is not an
    # opportunity (quoted date), so the next one is the 05-19 open sample
    ("2025-05-16T13:31:01", "2025-05-19T13:31", "cbbo"),
    # next date NOT quoted: decided at the 05-19 close sample (20:15:01) -> the 05-20 row labelled 05-20 00:00, proxy
    ("2025-05-19T20:15:01", "2025-05-20T13:30", "proxy"),
    # decided on the 05-19 row event (05-20 00:00:01): 05-20 row is labelled before it -> the 05-21 row, proxy
    ("2025-05-20T00:00:01", "2025-05-21T13:30", "proxy"),
])
def test_eligibility_both_cases(clock: str, fill_ts: str, source: str, tmp_path: Path) -> None:
    res = run(ScriptAt({clock: [Order(Q_C, BUY, 1)]}), "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-22"), 1,
              store=_store(tmp_path))
    f = res.fills.iloc[0]
    assert pd.Timestamp(f["ts"]).strftime("%Y-%m-%dT%H:%M") == fill_ts and f["quote_source"] == source
    assert f["ts"] > f["order_ts"]


def test_latency_two_days(tmp_path: Path) -> None:
    """latency_bars 2: threshold now + 1 day; decided 05-16 00:00:01 -> first opportunity >= 05-17 00:00:01 = 05-19."""
    res = run(ScriptAt({"2025-05-16T00:00:01": [Order(Q_C, BUY, 1)]}), "scenario",
              qcfg([qspec(Q_C)], "2025-05-15", "2025-05-22", fill={"latency_bars": 2}), 1, store=_store(tmp_path))
    assert pd.Timestamp(res.fills["ts"].iloc[0]) == UTC("2025-05-19T13:31")


# ----------------------------------------------------------------------------- no bid
def test_no_bid_sell_expires_after_max_wait(tmp_path: Path) -> None:
    st = _store(tmp_path, "nb", Q_W_QUOTES, Q_W_ROWS, Q_W)
    script = ScriptAt({"2025-05-16T00:00:01": [Order(Q_W, BUY, 1)], "2025-05-17T00:00:01": [Order(Q_W, SELL, 1)]})
    res = run(script, "scenario", qcfg([qspec(Q_W)], "2025-05-15", "2025-05-21", fill={"max_wait_bars": 0}), 1, store=st)
    assert list(res.orders["status"]) == ["filled", "expired"]
    assert list(res.orders["reason"]) == ["", "no_bid_within_max_wait"]
    assert res.stats["final_positions"] == {Q_W: 1} and res.stats["quotes"]["n_no_bid_waits"] == 1


def test_no_bid_buy_fills_at_ask_and_short_sell_waits(tmp_path: Path) -> None:
    st = _store(tmp_path, "nb2", Q_W_QUOTES, Q_W_ROWS, Q_W)
    res = run(ScriptAt({"2025-05-17T00:00:01": [Order(Q_W, BUY, 1)]}), "scenario",
              qcfg([qspec(Q_W)], "2025-05-15", "2025-05-21"), 1, store=st)
    assert float(res.fills["price"].iloc[0]) == 0.10 and res.fills["quote_source"].iloc[0] == "cbbo"
    res = run(ScriptAt({"2025-05-17T00:00:01": [Order(Q_W, SELL, 1)]}), "scenario",
              qcfg([qspec(Q_W)], "2025-05-15", "2025-05-21"), 1, store=st)
    assert res.fills["quote_source"].iloc[0] == "proxy" and float(res.fills["price"].iloc[0]) == 0.10


def test_off_grid_sample_times_amendment(tmp_path: Path) -> None:
    """Contract amendment (2025 vendor sampling): open = the first sample in 09:31-09:35 ET, close = the last in
    16:00-16:15 ET. The engine uses each marks row's own event_time: fill ts 09:34 ET (13:34 UTC), mark ts 16:00 ET
    (20:00 UTC); eligibility counts the open row whatever its minute."""
    qq = [("2025-05-16", "open", 63.40, 64.20, "13:33"), ("2025-05-16", "close", 64.60, 65.40, "20:00"),
          ("2025-05-19", "open", 66.10, 66.90, "13:34"), ("2025-05-19", "close", 67.50, 68.30, "20:00")]
    st = _store(tmp_path, "offgrid", qq)
    res = run(ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1)]}), "scenario",
              qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21"), 1, store=st)
    assert pd.Timestamp(res.fills["ts"].iloc[0]) == UTC("2025-05-19T13:34") and res.fills["price"].iloc[0] == 66.90
    s = res.settlements[res.settlements["mark_source"] == "cbbo"]
    assert [pd.Timestamp(t) for t in s["ts"]] == [UTC("2025-05-16T20:00"), UTC("2025-05-19T20:00")]
    # decided at the 05-16 close-sample event (16:00 ET + 1 s): the next opportunity is the 05-19 open sample (09:34 ET)
    res2 = run(ScriptAt({"2025-05-16T20:00:01": [Order(Q_C, BUY, 1)]}), "scenario",
               qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21"), 1, store=st)
    assert pd.Timestamp(res2.fills["ts"].iloc[0]) == UTC("2025-05-19T13:34")


# ----------------------------------------------------------------------------- limit orders on quotes
def test_limit_orders_against_the_quote(tmp_path: Path) -> None:
    st = _store(tmp_path)
    lo = run(ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1, type="limit", limit_price=66.80, ttl_bars=1)]}),
             "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-22"), 1, store=st)
    assert lo.fills.empty and list(lo.orders["status"]) == ["expired"]  # ask 66.90 > 66.80, no passive fill
    hi = run(ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1, type="limit", limit_price=67.00)]}),
             "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-22"), 1, store=st)
    assert float(hi.fills["price"].iloc[0]) == 66.90 and hi.fills["liquidity"].iloc[0] == "marketable_limit"


# ----------------------------------------------------------------------------- marks / expiry
def test_am_expiry_date_samples_ignored_and_daily_row_not_double_settled(tmp_path: Path) -> None:
    r = run_quote_scenario("option_quote_fill_am_expiry", tmp_path)
    res = r["ctx"]["res"]
    s = res.settlements
    assert not ((s["mark_source"] == "cbbo") & (pd.DatetimeIndex(s["ts"]) >= UTC("2025-06-20"))).any()
    assert list(s["mark_source"]).count("cbbo") == 2 and list(s["kind"]).count("expiry") == 1
    # the 05-19 daily row (visible 05-20 00:00:01) keeps the position marked at the close-sample mid
    pos = res.positions.set_index("ts")
    assert float(pos.loc[UTC("2025-05-20T00:00:01"), "mark"]) == pytest.approx(67.90)


def test_close_sample_without_daily_row_settles(tmp_path: Path) -> None:
    """A quoted date on which the contract did not trade (no daily row) is still settled at its close-sample mid."""
    rows = [r for r in Q_C_ROWS if r[0] != "2025-05-19"]
    st = _store(tmp_path, "norow", rows=rows)
    res = run(ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1)]}), "scenario",
              qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21"), 1, store=st)
    s = res.settlements
    assert list(zip(s["ts"].dt.strftime("%m-%d"), s["settle_price"], s["mark_source"]))[2] == ("05-19", 67.90, "cbbo")
    assert res.pnl_daily[UTC("2025-05-19")] == pytest.approx(100.0)


# ----------------------------------------------------------------------------- byte identity / config
GOLDEN = {  # Result.digest() of the pre-INFRA-B-000008 engine (ENGINE_VERSION 1.2.0), captured before any edit
    # re-captured at costs-1.4.0 (INFRA-B-000010): the only real-cost scenario, SPXO fee 1.30 -> 1.53 (engine unchanged;
    # 1.3.0-era digest 478fa6b5afced436d8147742681540f5eda29f125e8edfda712dcabf6598c21d; hand numbers in options_scenarios)
    "spx_call_am_expiry": "8f0efa95a71d5c7d5c7b5aa5c3515f176948c535fec93f6d3f2a984416b25bb5",
    "spxw_put_pm_expiry": "e5d6caead9f56e84ae0d56fcdabfc75b2234568b1ae444a8d9b1fa85baf6cb58",
    "option_with_es_hedge": "d35c4cc3ad587823dde9274ffa2f6b45eb8a09754eb9a20ec677c48dcb77b336",
    "option_zero_payoff": "3afb7873537e474b014ba5d82c73ce460b6396be9162b793e07f9cf17bf4808f",
}
GOLDEN_B11 = {
    "vx_monthly_roll": "6b2d291ef917934d277892e1064eccf85998b196492ee8942e3591355a479be9",
    "vx_expiry_soq": "9b0c6cd9ff5adc94d3c26599aee4b249d93773e43dca5347fd9f8b79a884c2d5",
    "es_quarterly_roll": "319046ab4cd2981234d51d72d50bd7044ee20b59b3dd9a0c6fd65a7ae894e884",
    "opening_auction": "5846e0d77e035a8e513e1ac29913ab10133b996a1a5f0d3635e9dd0b7f760eab",
    "trading_halt": "ca56910da7f19fc3619895b6ace7a0b8b957e64e35644f194a4fdd5d88407fc5",
    "cme_early_close": "fc101e3344ce37565bd9c23f998af5cf2fa1316c05ffc62cf8ca1772b0d023e0",
    "mixed_es_vx_daily": "af79ccbba59bc78d6aed176e4acd6e94dd973fba53cc88977c33dfd3f0551540",
}


@pytest.mark.parametrize("name", list(GOLDEN))
def test_without_quotes_byte_identical(name: str, tmp_path: Path) -> None:
    res = OPTION_SCENARIOS[name](tmp_path)[2]["res"]
    assert res.digest() == GOLDEN[name]
    assert "quote_source" not in res.fills.columns and "mark_source" not in res.settlements.columns
    assert "quotes" not in res.stats and res.quote_counts is None


@pytest.mark.parametrize("name", list(GOLDEN_B11))
def test_b11_scenarios_byte_identical(name: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import src.backtest.scenarios as S

    got = {}
    orig = S.run

    def spy(*a, **k):
        got["r"] = orig(*a, **k)
        return got["r"]

    monkeypatch.setattr(S, "run", spy)
    S.SCENARIOS[name](tmp_path)
    assert got["r"].digest() == GOLDEN_B11[name]


def test_quotes_key_with_no_quote_rows_equals_proxy_numbers(tmp_path: Path) -> None:
    """A declared quote table with no rows in the window: every fill is proxy, the numbers equal the unquoted run."""
    st = _store(tmp_path, "empty", quotes=[("2025-01-17", "open", 1.0, 1.2)])  # out of window
    script = ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1)]})
    a = run(script, "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-22"), 1, store=st)
    b = run(script, "scenario", qcfg([qspec(Q_C, quotes=False)], "2025-05-15", "2025-05-22"), 1, store=st)
    assert a.stats["net_pnl"] == b.stats["net_pnl"] and a.pnl_daily.equals(b.pnl_daily)
    assert list(a.fills["quote_source"]) == ["proxy"] and a.digest() != b.digest()


def test_config_errors(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="quotes are only supported"):
        load_config(qcfg([{"name": "ES.c.0", "quotes": QUOTE_TABLE}], "2025-05-15", "2025-05-21"))
    with pytest.raises(ConfigError, match="quotes must be a table name"):
        load_config(qcfg([{**qspec(Q_C), "quotes": 3}], "2025-05-15", "2025-05-21"))
    st = _store(tmp_path, "crossed", quotes=[("2025-05-16", "open", 64.20, 63.40)])
    with pytest.raises(ConfigError, match="violates the contract"):
        run(ScriptAt({}), "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21"), 1, store=st)
    st = _store(tmp_path, "dup", quotes=[("2025-05-16", "open", 63.4, 64.2), ("2025-05-16", "open", 63.5, 64.2)])
    with pytest.raises(ConfigError, match="several quote rows"):
        run(ScriptAt({}), "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21"), 1, store=st)


def test_cost_file_without_quote_mult_is_config_error(tmp_path: Path) -> None:
    y = yaml.safe_load(COSTS.read_text())
    del y["instruments"]["SPXO"]["quote_half_spread_mult"]
    p = tmp_path / "costs_nomult.yaml"
    p.write_text(yaml.safe_dump(y))
    with pytest.raises(ConfigError, match="quote_half_spread_mult"):
        run(ScriptAt({}), "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21", frictionless=False,
                                          costs={"path": str(p), "version": None}), 1, store=_store(tmp_path))


# ----------------------------------------------------------------------------- costs-1.2.0 / D2 scaling
def _without_exchange_fee(block: dict) -> dict:
    out = {k: v for k, v in block.items() if k != "fees_per_contract_per_side"}
    out["fees"] = {k: v for k, v in block["fees_per_contract_per_side"].items() if k != "exchange"}
    return out


def test_costs_120_blocks() -> None:
    cm = CostModel.from_yaml(COSTS)
    assert cm.version == "costs-1.4.0" and cm.quote_half_spread_mult(Q_C) == 1.0
    old = subprocess.run(["git", "show", "805e272:configs/costs.yaml"], cwd=REPO, capture_output=True)
    if old.returncode == 0:  # costs-1.1.0: ES / VX byte-identical, SPXO = 1.1.0 + the two quote keys
        y0, y1 = yaml.safe_load(old.stdout), yaml.safe_load(COSTS.read_bytes())
        assert y0["version"] == "costs-1.1.0"
        assert y0["instruments"]["ES"] == y1["instruments"]["ES"]
        assert _without_exchange_fee(y0["instruments"]["VX"]) == _without_exchange_fee(y1["instruments"]["VX"])  # 1.4.0: fee only
        s1 = dict(y1["instruments"]["SPXO"])
        assert set(s1) - set(y0["instruments"]["SPXO"]) == {"quote_half_spread_mult", "quote_fill"}
        # costs-1.3.0 (INFRA-B-000009) moved only the rth proxy tick floor 1 -> 2; every other 1.1.0 key is unchanged
        # costs-1.4.0 (INFRA-B-000010) replaced the ASSUMED exchange fee 0.60 by the sourced 0.83
        assert _without_exchange_fee({k: v for k, v in s1.items() if k in y0["instruments"]["SPXO"] and k != "half_spread_ticks"}) == \
            _without_exchange_fee({k: v for k, v in y0["instruments"]["SPXO"].items() if k != "half_spread_ticks"})
        assert y0["instruments"]["SPXO"]["fees_per_contract_per_side"]["exchange"]["value"] == 0.60
        assert s1["fees_per_contract_per_side"]["exchange"]["value"] == 0.83
        t0, t1 = y0["instruments"]["SPXO"]["half_spread_ticks"], s1["half_spread_ticks"]
        assert {b: t["value"] for b, t in t0.items()} == {"rth_open": 1.0, "rth_mid": 1.0, "rth_close": 1.0, "eth": 2.0}
        assert {b: t["value"] for b, t in t1.items()} == {"rth_open": 2.0, "rth_mid": 2.0, "rth_close": 2.0, "eth": 2.0}
        assert t1["eth"] == t0["eth"]
        assert hashlib.sha256(old.stdout).hexdigest() != cm.config_hash


def test_d2_scaled_spread_goes_to_cash(tmp_path: Path) -> None:
    """The D2 2x leg scales quote_half_spread_mult: the cbbo fill stays at the ask, half_spread doubles and the extra
    (mult - 1) x spread is cost_as_cash, so net falls by exactly that (plus 2x impact / fees as the judge scales them;
    here only the multiplier is changed)."""
    y = yaml.safe_load(COSTS.read_text())
    y["instruments"]["SPXO"]["quote_half_spread_mult"]["value"] = 2.0
    p = tmp_path / "costs_x2.yaml"
    p.write_text(yaml.safe_dump(y))
    st = _store(tmp_path)
    script = ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1)]})
    base = run(script, "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21", frictionless=False, costs=REAL), 1, store=st)
    x2 = run(script, "scenario", qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21", frictionless=False,
                                      costs={"path": str(p), "version": None}), 1, store=st)
    f1, f2 = base.fills.iloc[0], x2.fills.iloc[0]
    assert f1["price"] == f2["price"] == 66.90
    assert f1["half_spread"] == pytest.approx(Q_HALF) and f2["half_spread"] == pytest.approx(2 * Q_HALF)
    assert f1["cost_as_cash"] == pytest.approx(Q_IMPACT) and f2["cost_as_cash"] == pytest.approx(Q_IMPACT + Q_HALF)
    assert x2.stats["net_pnl"] - base.stats["net_pnl"] == pytest.approx(-Q_HALF, abs=1e-9)
    assert f1["fees"] == pytest.approx(Q_FEES)


# ----------------------------------------------------------------------------- B2 determinism / checkpoint
@pytest.mark.parametrize("name", ["option_quote_with_es_hedge", "option_quote_no_bid", "option_quote_fill_am_expiry"])
def test_determinism_and_resume_across_quote_events(name: str, tmp_path: Path) -> None:
    c = run_quote_scenario(name, tmp_path)["ctx"]
    full = c["res"]
    if name == "option_quote_with_es_hedge":
        script = ScriptAt({"2025-05-17T00:00:01": [Order(Q_C, BUY, 1), Order("ES.c.0", BUY, 1)]})
    else:
        script = ScriptAt({})
        for t, s, q in c["decisions"]:
            script.script.setdefault(t, []).append(Order(c["inst"], s, q))
    assert run(script, "scenario", c["cfg"], 1, store=c["store"]).digest() == full.digest()
    n = int(full.stats["n_bars"])
    for k in range(1, n):
        ck = run(script, "scenario", c["cfg"], 1, store=c["store"], stop_after=k)
        assert isinstance(ck, Checkpoint) and ck.step == k
        res = run(script, "scenario", c["cfg"], 1, store=c["store"], resume=pickle.loads(pickle.dumps(ck)))
        assert res.digest() == full.digest(), k
        assert res.stats["quotes"] == full.stats["quotes"]


def test_digest_covers_quote_marks(tmp_path: Path) -> None:
    """A different close-sample mid with position 0 changes no fill and no pnl_daily value, but the digest moves
    (settlement prices / mark sources are hashed in a quote run)."""
    qa = Q_C_QUOTES
    qb = [(d, s, b + 0.10, a + 0.10) if (d, s) == ("2025-05-16", "close") else (d, s, b, a) for d, s, b, a in qa]
    cfg = qcfg([qspec(Q_C)], "2025-05-15", "2025-05-21")
    a = run(ScriptAt({}), "scenario", cfg, 1, store=_store(tmp_path, "a", qa))
    b = run(ScriptAt({}), "scenario", cfg, 1, store=_store(tmp_path, "b", qb))
    assert a.pnl_daily.equals(b.pnl_daily) and a.fills.equals(b.fills)
    assert a.digest() != b.digest()


def test_engine_version() -> None:
    assert ENGINE_VERSION == "1.3.0"
