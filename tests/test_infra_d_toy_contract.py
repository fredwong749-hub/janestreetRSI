"""INFRA-D-000001: the toy wrapped in the Rubric D candidate contract (docs/rubric_d_player_interface.md §1-§2).

Interface tests only: CANDIDATE.yaml fields, the registry exports (CANDIDATE, GRID, STRATEGY signature), size_mult
scaling (unit level and through the engine on a synthetic ES/SPX store), the run config keys, and that at CANDIDATE
the wrapper issues exactly the toy's orders."""
from __future__ import annotations


def _candidate_path(root):
    """The root CANDIDATE.yaml when it is the toy's own handle, else the committed example: master keeps no root handle
    and a registered trial's branch carries ITS handle (coordinator ruling 2026-11-22, the book-package review (ii))."""
    from pathlib import Path
    import yaml as _yaml
    root = Path(root)
    live = root / "CANDIDATE.yaml"
    example = root / "docs" / "infra" / "CANDIDATE.example.infra_d_toy.yaml"
    if live.exists():
        c = _yaml.safe_load(live.read_text(encoding="utf-8")) or {}
        if c.get("strategy") == "src.strategies.infra_d_toy":
            return live
    return example

import importlib
import inspect
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src.backtest.event_driven import DEFAULTS, run
from src.backtest.strategy_api import BUY, Context, Order
from src.strategies.infra_d_toy import strategy as mod
from src.strategies.toy_fixed.strategy import STRATEGY as TOY
from tests.test_vec_vs_event import DAYS, _cfg, _synthetic

REPO = Path(__file__).resolve().parents[1]
LEDGER_N_CONFIGS = 3           # TRIAL_LEDGER.jsonl prereg INFRA-D-000001 payload.n_configs
DATA_CUTOFF = pd.Timestamp("2025-06-30")


@pytest.fixture(scope="module")
def candidate() -> dict:
    return yaml.safe_load((_candidate_path(REPO)).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def run_config(candidate: dict) -> dict:
    return yaml.safe_load((REPO / candidate["config"]).read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- CANDIDATE.yaml (§1)
def test_candidate_yaml_fields(candidate: dict) -> None:
    assert candidate["trial_id"] == "INFRA-D-000001"
    assert candidate["family"] == "INFRA-D"
    assert candidate["strategy"] == "src.strategies.infra_d_toy"
    assert candidate["config"] == "configs/backtest_infra_d_toy.yaml"
    assert candidate["fits_in_sample"] is False
    assert candidate["exposure"] in ("short_vol", "long_vol", "neutral", "directional")
    assert candidate["tail_hedge"] is None
    assert float(candidate["intended_size_mult"]) == 1.0
    assert candidate["attribution"] == "delta_one"
    assert (REPO / candidate["config"]).is_file()


def test_candidate_module_resolves_from_yaml(candidate: dict) -> None:
    m = importlib.import_module(candidate["strategy"])
    assert m.STRATEGY is mod.STRATEGY and m.GRID is mod.GRID and m.CANDIDATE is mod.CANDIDATE


# ----------------------------------------------------------------------------- run config (§2)
def test_run_config_uses_engine_keys_only_and_ends_before_cutoff(run_config: dict) -> None:
    assert set(run_config) <= set(DEFAULTS) | {"store_root"}, sorted(set(run_config) - set(DEFAULTS))
    assert pd.Timestamp(run_config["end"]) <= DATA_CUTOFF
    assert pd.Timestamp(run_config["start"]) < pd.Timestamp(run_config["end"])
    assert float(run_config["initial_cash"]) > 0
    assert run_config["instruments"] == ["ES.c.0"]
    assert run_config["costs"] == {"path": "configs/costs.yaml", "version": "costs-1.4.0"}
    assert run_config["frictionless"] is False
    assert run_config["risk"] == {"max_abs_position": 1, "max_order_qty": 1}


def test_run_config_is_the_toy_config(run_config: dict) -> None:
    toy = yaml.safe_load((REPO / "configs" / "backtest_toy.yaml").read_text(encoding="utf-8"))
    assert run_config == toy


# ----------------------------------------------------------------------------- registry (§2)
def test_grid_is_candidate_plus_alternatives() -> None:
    assert isinstance(mod.CANDIDATE, dict) and mod.CANDIDATE
    assert isinstance(mod.GRID, list) and len(mod.GRID) >= 3
    assert len(mod.GRID) == LEDGER_N_CONFIGS
    assert mod.GRID[0] is mod.CANDIDATE
    assert all(isinstance(g, dict) and set(g) == set(mod.CANDIDATE) for g in mod.GRID)
    assert len({tuple(sorted(g.items())) for g in mod.GRID}) == len(mod.GRID), "grid members must differ"


def test_strategy_signature_matches_contract() -> None:
    sig = inspect.signature(mod.STRATEGY)
    p = sig.parameters
    assert list(p) == ["params", "size_mult", "train"]
    assert p["params"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD and p["params"].default is None
    assert p["size_mult"].kind is inspect.Parameter.KEYWORD_ONLY and p["size_mult"].default == 1.0
    assert p["train"].kind is inspect.Parameter.KEYWORD_ONLY and p["train"].default is None


def test_strategy_factory_returns_fresh_engine_strategies() -> None:
    a, b = mod.STRATEGY(), mod.STRATEGY()
    assert a is not b and callable(a.on_bar)
    assert a.params == mod.CANDIDATE and a.qty == 1 and a.target == 0
    for g in mod.GRID:
        s = mod.STRATEGY(g)
        assert s.params == g
    assert mod.STRATEGY(mod.GRID[1]).reeval == 10
    assert mod.STRATEGY(mod.GRID[2]).lag == pd.Timedelta(minutes=60)
    assert mod.STRATEGY(train=[("2024-01-02", "2024-06-28")]).params == mod.CANDIDATE  # accepted, ignored


def test_strategy_rejects_unknown_params() -> None:
    with pytest.raises(ValueError, match="unknown parameter"):
        mod.STRATEGY({"size": 1, "lookback_days": 3})
    with pytest.raises(TypeError):
        mod.STRATEGY([1, 2, 3])  # type: ignore[arg-type]


@pytest.mark.parametrize("m,want", [(0.25, 1), (0.5, 1), (1.0, 1), (2.0, 2), (4.0, 4), (2.4, 2), (2.5, 2), (2.6, 3)])
def test_size_mult_scales_to_whole_contracts_min_one(m: float, want: int) -> None:
    assert mod.scaled_qty(1, m) == want
    assert mod.STRATEGY(size_mult=m).qty == want


def test_size_mult_scales_the_submitted_order() -> None:
    sent: list[Order] = []
    ctx = Context(lambda: pd.Timestamp("2024-03-04T15:05:61Z".replace(":61", ":01")), lambda *a, **k: pd.DataFrame(),
                  lambda inst: 0, lambda o: sent.append(o) or 1, lambda oid: True)
    s = mod.STRATEGY(size_mult=3.0)
    s._move_to(ctx, s.qty)
    assert sent == [Order("ES.c.0", BUY, 3)]
    s._move_to(ctx, 0)
    assert sent[-1].qty == 3 and sent[-1].side == "sell"


# ----------------------------------------------------------------------------- through the engine
@pytest.fixture(scope="module")
def synthetic_store(tmp_path_factory: pytest.TempPathFactory):
    return _synthetic(tmp_path_factory.mktemp("infra_d_toy"))


def test_candidate_reproduces_the_toy_fills_exactly(synthetic_store) -> None:
    toy = run(TOY(), "toy", _cfg(), 1, store=synthetic_store)
    cand = run(mod.STRATEGY(), "toy", _cfg(), 1, store=synthetic_store)
    assert len(toy.fills) > 0
    pd.testing.assert_frame_equal(toy.fills, cand.fills)
    pd.testing.assert_series_equal(toy.pnl_daily, cand.pnl_daily)
    assert cand.digest() == toy.digest()


def test_size_mult_two_doubles_every_fill_under_scaled_risk(synthetic_store) -> None:
    """D11: the judge scales risk.max_abs_position / max_order_qty with size_mult; fills must scale with it."""
    one = run(mod.STRATEGY(), "toy", _cfg(), 1, store=synthetic_store)
    two = run(mod.STRATEGY(size_mult=2.0), "toy", _cfg(risk={"max_abs_position": 2, "max_order_qty": 2}), 1,
              store=synthetic_store)
    assert len(two.fills) == len(one.fills) > 0
    assert (two.fills["qty"].to_numpy() == 2 * one.fills["qty"].to_numpy()).all()
    assert list(two.fills["ts"]) == list(one.fills["ts"])
    assert int((two.orders["status"] == "rejected").sum()) == 0
    assert two.stats["final_positions"] == {}


def test_size_mult_quarter_still_trades_one_contract(synthetic_store) -> None:
    q = run(mod.STRATEGY(size_mult=0.25), "toy", _cfg(), 1, store=synthetic_store)
    one = run(mod.STRATEGY(), "toy", _cfg(), 1, store=synthetic_store)
    assert q.digest() == one.digest()


def test_grid_alternatives_run_and_differ_from_the_candidate(synthetic_store) -> None:
    base = run(mod.STRATEGY(), "toy", _cfg(), 1, store=synthetic_store)
    for g in mod.GRID[1:]:
        r = run(mod.STRATEGY(g), "toy", _cfg(), 1, store=synthetic_store)
        assert len(r.pnl_daily) == len(DAYS)
        assert r.stats["final_positions"] == {}
        assert r.digest() != base.digest()
