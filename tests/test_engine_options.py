"""SPX index options as engine instruments (INFRA-B-000007): parser, payoff, premium accounting, costs block,
scenarios (hand-computed), vectorised twin, determinism / checkpoint, rejects. Docs: docs/infra/engine.md 'Options'."""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import pickle
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.backtest.accounting import Account, point_value
from src.backtest.costs import CostModel
from src.backtest.event_driven import (Checkpoint, ConfigError, ExpiryError, config_hash, expiry_date, instrument_spec,
                                       load_config, pnl_by_instrument, run)
from src.backtest.fills import instrument_kind
from src.backtest.option_twin import option_leg_pnl
from src.backtest.options import OptionIdError, option_id, parse_option_id, payoff, strike_str
from src.backtest.scenarios import ScriptAt
from src.backtest.strategy_api import BUY, SELL, Order
from tests.fixtures.options_scenarios import (OPTION_SCENARIOS, SPX_C, SPX_C_ROWS, SPXW_P, SPXW_P_ROWS, _index_fixture,
                                              make_store, opt_cfg, option_rows, run_option_scenario, spec)

REPO = Path(__file__).resolve().parents[1]
COSTS = REPO / "configs" / "costs.yaml"
REAL = {"path": "configs/costs.yaml", "version": "costs-1.4.0"}


# ----------------------------------------------------------------------------- parser
@pytest.mark.parametrize("inst, root, exp, cp, k", [
    ("SPXO.SPX.2025-06-20.C.5000", "SPX", dt.date(2025, 6, 20), "C", 5000.0),
    ("SPXO.SPXW.2025-06-20.P.5900", "SPXW", dt.date(2025, 6, 20), "P", 5900.0),
    ("SPXO.SPXW.2024-01-03.P.4987.5", "SPXW", dt.date(2024, 1, 3), "P", 4987.5),
    ("SPXO.SPX.2025-06-20.C.5002.5", "SPX", dt.date(2025, 6, 20), "C", 5002.5),
    ("SPXO.SPXW.2025-06-20.C.10000.25", "SPXW", dt.date(2025, 6, 20), "C", 10000.25),
])
def test_parse_option_id(inst: str, root: str, exp: dt.date, cp: str, k: float) -> None:
    o = parse_option_id(inst)
    assert (o.root, o.expiry, o.cp, o.strike) == (root, exp, cp, k)
    assert option_id(root, exp, cp, k) == inst
    assert expiry_date(inst) == exp
    assert instrument_kind(inst) == "index_option"
    assert point_value(inst) == 100.0


@pytest.mark.parametrize("bad", [
    "SPXO.VIX.2025-06-20.C.20",          # bad root
    "SPXO.SPXQ.2025-06-20.C.5000",       # bad root
    "SPXO.SPX.2025-06-20.X.5000",        # bad call/put flag
    "SPXO.SPX.2025-02-30.C.5000",        # bad date
    "SPXO.SPX.20250620.C.5000",          # date format
    "SPXO.SPX.2025-06-20.C.5000.0",      # not the shortest decimal
    "SPXO.SPX.2025-06-20.C.05000",       # leading zero
    "SPXO.SPX.2025-06-20.C.0",           # strike must be positive
    "SPXO.SPX.2025-06-20.C",             # missing strike
    "SPXO.SPX.2025-06-20.C.5e3",         # not a decimal
])
def test_parse_option_id_rejects(bad: str) -> None:
    with pytest.raises(OptionIdError):
        parse_option_id(bad)
    with pytest.raises(ConfigError):
        expiry_date(bad)
    with pytest.raises(ConfigError):
        load_config(opt_cfg([spec(bad)], "2025-06-12", "2025-06-20"))


def test_strike_str_shortest_decimal() -> None:
    assert [strike_str(x) for x in (5000.0, 5002.5, 4987.5, 0.5, 10000.25)] == ["5000", "5002.5", "4987.5", "0.5", "10000.25"]


def test_instrument_spec_resolves_like_a_vx_daily_instrument() -> None:
    cfg = load_config(opt_cfg([spec("SPXO.SPX.2025-06-20.C.5000")], "2025-06-12", "2025-06-20"))
    sp = instrument_spec(cfg, "SPXO.SPX.2025-06-20.C.5000")
    assert sp["table"] == "options_daily" and sp["bar_seconds"] == 86400 and sp["daily"]
    assert sp["session"] == {"tz": "America/New_York", "open": "09:30", "settle": "16:15"}


# ----------------------------------------------------------------------------- payoff
def test_payoff_both_flags() -> None:
    c, p = parse_option_id("SPXO.SPX.2025-06-20.C.6000"), parse_option_id("SPXO.SPXW.2025-06-20.P.6000")
    assert payoff(c, 6010.25) == 10.25 and payoff(c, 5990.0) == 0.0 and payoff(c, 6000.0) == 0.0
    assert payoff(p, 5980.5) == 19.5 and payoff(p, 6010.0) == 0.0


# ----------------------------------------------------------------------------- accounting
def test_premium_accounting_identities() -> None:
    """A long option pays the premium in cash up front; held to expiry net = (payoff - premium) * pv - fees; the three
    pnl decompositions agree after every event; a zero settlement price is a valid closing fill."""
    acct = Account(1000.0, {"O": 100.0})
    acct.apply_fill("O", 1, 2, 3.00, 2.60)          # buy 2 @ 3.00: premium 600 out of cash, fees 2.60
    assert acct.cash == pytest.approx(1000.0 - 600.0 - 2.60)
    acct.set_mark("O", 2.50)
    acct.settle("O", 2.50)                           # daily mark (settled pnl ledger)
    assert acct.vm_account == pytest.approx(2 * (2.50 - 3.00) * 100)
    acct.apply_fill("O", -1, 2, 0.0, 0.0)            # expires worthless: settlement fill at 0
    acct.check()
    assert acct.pos["O"] == 0 and acct.pnl_total() == pytest.approx(-600.0 - 2.60)
    assert acct.vm_account - acct.fees == pytest.approx(acct.pnl_total())
    with pytest.raises(ValueError):
        acct.apply_fill("O", 1, 1, -0.05, 0.0)
    with pytest.raises(ValueError):
        acct.apply_fill("O", 1, 1, float("nan"), 0.0)


# ----------------------------------------------------------------------------- costs
def test_costs_version_and_hash_change() -> None:
    cm = CostModel.from_yaml(COSTS)
    assert cm.version == "costs-1.4.0"
    assert cm.config_hash == hashlib.sha256(COSTS.read_bytes()).hexdigest()
    old = subprocess.run(["git", "show", "8881510:configs/costs.yaml"], cwd=REPO, capture_output=True)
    if old.returncode == 0:  # the pre-INFRA-B-000007 file: costs-1.0.0, a different hash, same ES / VX blocks
        y0, y1 = yaml.safe_load(old.stdout), yaml.safe_load(COSTS.read_bytes())
        assert y0["version"] == "costs-1.0.0" and hashlib.sha256(old.stdout).hexdigest() != cm.config_hash
        assert y0["instruments"]["ES"] == y1["instruments"]["ES"]
        v0, v1 = y0["instruments"]["VX"], y1["instruments"]["VX"]  # costs-1.4.0: only the VX exchange fee moved (0.75 -> 1.51)
        assert {k: v for k, v in v0.items() if k != "fees_per_contract_per_side"} == \
            {k: v for k, v in v1.items() if k != "fees_per_contract_per_side"}
        f0, f1 = v0["fees_per_contract_per_side"], v1["fees_per_contract_per_side"]
        assert f0["clearing"] == f1["clearing"] and f0["broker"] == f1["broker"]
        assert (f0["exchange"]["value"], f1["exchange"]["value"]) == (0.75, 1.51)
        assert "SPXO" not in y0["instruments"] and "VIXO" not in y0["instruments"]
    c = load_config(opt_cfg([spec(SPX_C)], "2025-06-12", "2025-06-20", frictionless=False, costs=REAL))
    assert config_hash(c) != config_hash({**c, "costs": {"path": "configs/costs_stub.yaml", "version": None}})


def test_spxo_cost_block_numbers() -> None:
    cm = CostModel.from_yaml(COSTS)
    ts = pd.Timestamp("2025-06-16T13:30Z")  # 09:30 EDT -> rth_open
    q = lambda price, qty=1, sigma=0.01, adv=1000.0: cm.quote(
        {"instrument": SPX_C, "side": "buy", "qty": qty}, {"close": price, "ts": ts}, "rth", adv, sigma=sigma)
    b = q(35.00)
    assert b.session_bucket == "rth_open"
    assert b.half_spread == pytest.approx(0.02 * 35.00 * 100)                    # 2% of premium
    assert b.impact_sqrt_Y1 == pytest.approx(0.05 * math.sqrt(1 / 1000) * 35.00 * 100)  # sigma floored at 0.05
    assert b.fees == pytest.approx(0.83 + 0.05 + 0.65)                         # costs-1.4.0 sourced exchange fee (0.60 ASSUMED before)
    assert q(2.00).half_spread == pytest.approx(2 * 0.05 * 100)                   # 2-tick floor (costs-1.3.0+; 0.05 below 3.00) > 2% * 2.00
    assert q(4.00).half_spread == pytest.approx(2 * 0.10 * 100)                   # 2-tick floor (costs-1.3.0+; 0.10 at >= 3.00) > 2% * 4.00
    assert q(35.00, sigma=0.30).impact_sqrt_Y1 == pytest.approx(0.30 * math.sqrt(1 / 1000) * 35.00 * 100)
    assert q(35.00, qty=3).half_spread == pytest.approx(3 * 70.0)
    with pytest.raises(Exception):
        q(35.00, qty=200)                                                         # 20% of ADV > cap 10%
    es = cm.quote({"instrument": "ES.c.0", "side": "buy", "qty": 1}, {"close": 5000.0, "ts": ts}, "rth", 1e6, sigma=0.01)
    assert es.half_spread == pytest.approx(1.0 * 0.25 * 50) and es.fees == pytest.approx(2.33)  # ES unchanged


# ----------------------------------------------------------------------------- scenarios (hand numbers)
@pytest.mark.parametrize("name", list(OPTION_SCENARIOS))
def test_option_scenario_matches_hand_numbers(name: str, tmp_path: Path) -> None:
    r = run_option_scenario(name, tmp_path)
    assert r["match"], {k: (r["expected"][k], r["actual"][k]) for k in r["expected"] if r["expected"][k] != r["actual"][k]}


def test_hand_numbers_spelled_out() -> None:
    """The scenario expectations recomputed here from the fixture rows, independently of the scenario module."""
    px = 32.00 + (0.02 * 35.00 * 100 + 0.05 * math.sqrt(1 / ((800 + 1200) / 2)) * 35.00 * 100) / 100
    assert px == pytest.approx(32.75533985905295, abs=1e-12)
    assert (10.25 - px) * 100 - 1.53 == pytest.approx(-2252.063985905295, abs=1e-9)
    assert (12.00 - 19.50) * 100 == -750.0 and (6000 - 5980.50) == 19.50
    assert (19.50 - 12.00) * 100 + (6020 - 6050) * 50 == -750.0
    assert -3.00 * 100 == -300.0


@pytest.mark.parametrize("name", ["spx_call_am_expiry", "spxw_put_pm_expiry", "option_with_es_hedge", "option_zero_payoff"])
def test_b4_identities_per_instrument(name: str, tmp_path: Path) -> None:
    r = run_option_scenario(name, tmp_path)
    res = r["ctx"]["res"]
    st = res.stats
    assert math.fsum(st["pnl_by_instrument"].values()) == pytest.approx(st["net_pnl"], abs=1e-9)
    assert math.fsum(st["gross_by_instrument"].values()) == pytest.approx(st["gross_pnl"], abs=1e-9)
    assert math.fsum(st["costs_by_instrument"].values()) == pytest.approx(st["costs_paid"], abs=1e-9)
    assert float(res.pnl_daily.sum()) + st["pnl_after_last_settlement"] == pytest.approx(st["net_pnl"], abs=1e-9)
    exp = res.fills[res.fills["liquidity"] == "expiry"]
    assert len(exp) == 1 and (exp["order_id"] == 0).all() and (exp["tag"] == "expiry").all()
    assert float(exp[["half_spread", "impact", "fees", "cost_as_cash"]].to_numpy().sum()) == 0.0
    assert list(res.settlements["kind"]).count("expiry") == 1


# ----------------------------------------------------------------------------- B6 twin
@pytest.mark.parametrize("name", ["spx_call_am_expiry", "spxw_put_pm_expiry", "option_with_es_hedge", "option_zero_payoff"])
def test_twin_equals_engine(name: str, tmp_path: Path) -> None:
    r = run_option_scenario(name, tmp_path)
    c = r["ctx"]
    cfg = load_config(c["cfg"])
    cm = None if cfg["frictionless"] else CostModel.from_yaml(COSTS)
    twin, diag = option_leg_pnl(c["store"], cfg, c["inst"], c["decisions"], cm)
    res = c["res"]
    eng_leg = res.stats["pnl_by_instrument"][c["inst"]]
    assert abs(diag["total"] - eng_leg) <= 1e-12 * max(1.0, abs(eng_leg))
    eng = res.pnl_daily.copy()
    eng.index = pd.DatetimeIndex(eng.index).astype("datetime64[ns, UTC]")
    if "es_daily_hand" in c:  # mixed book: engine daily = twin option leg + the hand ES leg
        es = pd.Series(c["es_daily_hand"])
        es.index = pd.DatetimeIndex(pd.to_datetime(es.index)).tz_localize("UTC").astype("datetime64[ns, UTC]")
        twin = twin.add(es, fill_value=0.0)
    twin = twin.reindex(eng.index)
    assert twin.notna().all() and len(twin) == len(eng)
    assert float(np.max(np.abs(twin.to_numpy() - eng.to_numpy()))) <= 1e-12 * max(1.0, float(eng.abs().max()))
    if cm is not None:
        assert diag["costs"] == pytest.approx(res.stats["costs_paid"], abs=1e-12)


# ----------------------------------------------------------------------------- B2 determinism / checkpoint
def test_option_book_determinism_and_resume(tmp_path: Path) -> None:
    r = run_option_scenario("option_with_es_hedge", tmp_path / "a")
    c = r["ctx"]
    script = ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1), Order("ES.c.0", BUY, 1)]})
    full = c["res"]
    again = run(script, "scenario", c["cfg"], 1, store=c["store"])
    assert again.digest() == full.digest()
    n = int(full.stats["n_bars"])
    for k in (1, 3, 5, n - 2, n - 1):
        ck = run(script, "scenario", c["cfg"], 1, store=c["store"], stop_after=k)
        assert isinstance(ck, Checkpoint) and ck.step == k
        ck = pickle.loads(pickle.dumps(ck))
        res = run(script, "scenario", c["cfg"], 1, store=c["store"], resume=ck)
        assert res.digest() == full.digest(), k


def test_resume_across_synthetic_expiry_event(tmp_path: Path) -> None:
    r = run_option_scenario("spx_call_am_expiry", tmp_path)
    c = r["ctx"]
    script = ScriptAt({"2025-06-14T00:00:01": [Order(SPX_C, BUY, 1)]})
    n = int(c["res"].stats["n_bars"])
    assert n == len(SPX_C_ROWS) + 1  # five rows + the synthetic expiry event
    for k in range(1, n):
        ck = run(script, "scenario", c["cfg"], 1, store=c["store"], stop_after=k)
        assert run(script, "scenario", c["cfg"], 1, store=c["store"], resume=ck).digest() == c["res"].digest()


def test_digest_covers_option_rows(tmp_path: Path) -> None:
    """A different SET (only the expiry settlement fill and the expiry pnl_daily row change) changes the digest."""
    st2 = make_store(tmp_path, "set2", [option_rows(SPX_C, SPX_C_ROWS)],
                     _index_fixture(set_dates=[("2025-06-20", 6011.25)]))
    st1 = make_store(tmp_path, "set1", [option_rows(SPX_C, SPX_C_ROWS)], _index_fixture())
    cfg = opt_cfg([spec(SPX_C)], "2025-06-12", "2025-06-20")
    script = ScriptAt({"2025-06-14T00:00:01": [Order(SPX_C, BUY, 1)]})
    a, b = run(script, "scenario", cfg, 1, store=st1), run(script, "scenario", cfg, 1, store=st2)
    assert b.stats["net_pnl"] - a.stats["net_pnl"] == pytest.approx(100.0)
    assert a.digest() != b.digest()


# ----------------------------------------------------------------------------- rules / rejects
def test_end_on_expiry_date_equals_end_after(tmp_path: Path) -> None:
    """A run ending ON the expiry date does not stream the expiry row (visible next day 00:00:01 UTC): the synthetic
    expiry event books the same final settlement as the row path of a longer run."""
    st = make_store(tmp_path, "endexp", [option_rows(SPXW_P, SPXW_P_ROWS)], _index_fixture())
    script = ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, SELL, 1)]})
    a = run(script, "scenario", opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-18"), 1, store=st)
    b = run(script, "scenario", opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-25"), 1, store=st)
    assert a.stats["net_pnl"] == b.stats["net_pnl"] == -750.0
    assert a.pnl_daily.to_dict() == b.pnl_daily.to_dict()
    assert a.settlements.equals(b.settlements) and a.digest() == b.digest()


def test_run_ending_before_expiry_carries_the_option(tmp_path: Path) -> None:
    st = make_store(tmp_path, "early", [option_rows(SPXW_P, SPXW_P_ROWS)], _index_fixture())
    script = ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1)]})
    res = run(script, "scenario", opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-17"), 1, store=st)
    assert res.stats["final_positions"] == {SPXW_P: 1} and res.stats["n_expiry_settled"] == 0
    # the 06-17 row is visible 06-18 00:00:01, after the run end: the last streamed row is 06-16 (close 10.00)
    assert res.stats["net_pnl"] == pytest.approx((10.00 - 12.00) * 100)


def test_order_after_expiry_rejected_and_pending_expired(tmp_path: Path) -> None:
    st = make_store(tmp_path, "after", [option_rows(SPXW_P, SPXW_P_ROWS)], _index_fixture())
    # sent on the 06-17 row event (06-18 00:00:01): eligible from the 06-19 row, which does not exist -> pending at the
    # expiry -> 'contract_expired'. Sent on the expiry row's own event (06-19 00:00:01): on_bar runs before the final
    # settlement (step 5 before 6), so it is pending and expires too. Orders after that are rejected 'contract_expired'
    # (same code path as futures, tests/test_engine_expiry.py).
    script = ScriptAt({"2025-06-18T00:00:01": [Order(SPXW_P, BUY, 1)], "2025-06-19T00:00:01": [Order(SPXW_P, BUY, 1)]})
    res = run(script, "scenario", opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-19"), 1, store=st)
    assert list(res.orders["status"]) == ["expired", "expired"]
    assert list(res.orders["reason"]) == ["contract_expired", "contract_expired"]


def test_no_adv_reject_first_row(tmp_path: Path) -> None:
    """An order is only accepted after the contract has streamed a row (else 'no_bars_yet'), so its eligible row always
    has at least one row of volume history; 'no_adv' is the case where that history is all zero volume (ADV 0)."""
    rows = [("2025-06-13", 9.00, 10.00, 8.50, 9.50, 0), ("2025-06-16", 12.00, 13.00, 9.50, 10.00, 5000),
            ("2025-06-17", 11.00, 16.00, 10.50, 15.00, 6000), ("2025-06-18", 14.00, 25.00, 5.00, 19.00, 9000)]
    st = make_store(tmp_path, "noadv", [option_rows(SPXW_P, rows)], _index_fixture())
    cfg = opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-19", frictionless=False, costs=REAL)
    res = run(ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1)]}), "scenario", cfg, 1, store=st)
    assert list(res.orders["status"]) == ["rejected"] and list(res.orders["reason"]) == ["no_adv"]
    # frictionless: no cost model, no ADV rule -> fills at the 06-16 open
    res_f = run(ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1)]}), "scenario",
                opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-19"), 1, store=st)
    assert list(res_f.orders["status"]) == ["filled"] and float(res_f.fills["price"].iloc[0]) == 12.00


def test_participation_cap_reject(tmp_path: Path) -> None:
    rows = [("2025-06-13", 9.00, 10.00, 8.50, 9.50, 15), ("2025-06-16", 12.00, 13.00, 9.50, 10.00, 5000),
            ("2025-06-17", 11.00, 16.00, 10.50, 15.00, 6000)]
    st = make_store(tmp_path, "cap", [option_rows(SPXW_P, rows)], _index_fixture())
    cfg = opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-17", frictionless=False, costs=REAL)
    res = run(ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 2)]}), "scenario", cfg, 1, store=st)
    assert list(res.orders["reason"]) == ["participation_cap"]  # floor(0.10 * 15) = 1 < 2
    res1 = run(ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1)]}), "scenario", cfg, 1, store=st)
    assert list(res1.orders["status"]) == ["filled"]


def test_zero_volume_row_not_fillable(tmp_path: Path) -> None:
    rows = [("2025-06-13", 9.00, 10.00, 8.50, 9.50, 4000), ("2025-06-16", 12.00, 12.00, 12.00, 12.00, 0),
            ("2025-06-17", 11.00, 16.00, 10.50, 15.00, 6000)]
    st = make_store(tmp_path, "zv", [option_rows(SPXW_P, rows)], _index_fixture())
    res = run(ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1)]}), "scenario",
              opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-18"), 1, store=st)
    assert list(res.fills["price"]) == [11.00, 19.50]  # (expiry fill: run end = expiry date) skipped the zero-volume 06-16 row, filled at the 06-17 open
    assert pd.Timestamp(res.fills["ts"].iloc[0]) == pd.Timestamp("2025-06-17T13:30Z")


def test_expiry_date_column_mismatch_is_config_error(tmp_path: Path) -> None:
    st = make_store(tmp_path, "mm", [option_rows(SPXW_P, SPXW_P_ROWS, expiry_override="2025-06-20")], _index_fixture())
    with pytest.raises(ConfigError, match="expiry_date"):
        run(ScriptAt({}), "scenario", opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-19"), 1, store=st)


def test_missing_spx_close_for_spxw_is_expiry_error(tmp_path: Path) -> None:
    idx = _index_fixture()[:1]  # SET only, no index_daily SPX
    st = make_store(tmp_path, "nospx", [option_rows(SPXW_P, SPXW_P_ROWS)], idx)
    with pytest.raises(ExpiryError, match="SPX close"):
        run(ScriptAt({"2025-06-14T00:00:01": [Order(SPXW_P, BUY, 1)]}), "scenario",
            opt_cfg([spec(SPXW_P)], "2025-06-13", "2025-06-19"), 1, store=st)


def test_flat_option_needs_no_settlement_value(tmp_path: Path) -> None:
    st = make_store(tmp_path, "flat", [option_rows(SPX_C, SPX_C_ROWS)], _index_fixture()[1:])
    res = run(ScriptAt({}), "scenario", opt_cfg([spec(SPX_C)], "2025-06-12", "2025-06-20"), 1, store=st)
    assert res.stats["n_expiry_settled"] == 0 and res.stats["net_pnl"] == 0.0


def test_pnl_by_instrument_formula_with_zero_price_fill() -> None:
    fills = pd.DataFrame({"instrument": [SPX_C, SPX_C], "side": [BUY, SELL], "qty": [1, 1], "price": [3.0, 0.0],
                          "fees": [1.3, 0.0], "cost_as_cash": [0.0, 0.0], "half_spread": [5.0, 0.0], "impact": [1.0, 0.0]})
    out = pnl_by_instrument(fills, {SPX_C: 100.0}, {}, {})
    assert out["net"][SPX_C] == pytest.approx(-301.3) and out["costs"][SPX_C] == pytest.approx(7.3)
