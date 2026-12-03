"""B2: determinism, checkpoint/resume, CLI."""
from __future__ import annotations

import json

import pandas as pd
import pytest
import yaml

from src.backtest.event_driven import Checkpoint, ConfigError, config_hash, load_config, main, run
from src.backtest.strategy_api import BUY, SELL, Order
from tests.engine_util import CLOSES, OPENS, Scripted, bars, cfg, make_store
from tests.test_engine_known_answers import three_trades


@pytest.fixture()
def st(tmp_path):
    return make_store(tmp_path, [bars(OPENS, CLOSES)])


COSTED = cfg(frictionless=False, costs={"path": "configs/costs_stub.yaml"})


def test_same_inputs_same_bytes(st) -> None:
    strat = three_trades()
    a, b = run(strat, "x", COSTED, 7, store=st), run(strat, "x", COSTED, 7, store=st)
    assert a.digest() == b.digest()
    pd.testing.assert_frame_equal(a.fills, b.fills)
    pd.testing.assert_series_equal(a.pnl_daily, b.pnl_daily)
    assert a.config_hash == b.config_hash == config_hash(load_config(COSTED))
    assert (a.snapshot_id, a.seed, a.engine_version) == ("x", 7, b.engine_version)
    assert not strat.seen  # the engine ran its own copy of the strategy


def test_digest_changes_with_the_run(st) -> None:
    base = run(three_trades(), "x", COSTED, 1, store=st).digest()
    other = Scripted({1: [Order("ES.c.0", BUY, 1)]})
    assert run(other, "x", COSTED, 1, store=st).digest() != base


@pytest.mark.parametrize("k", [1, 3, 5, 9])
def test_resume_from_checkpoint_is_identical(st, k, tmp_path) -> None:
    full = run(three_trades(), "x", COSTED, 3, store=st)
    ck = run(three_trades(), "x", COSTED, 3, store=st, stop_after=k)
    assert isinstance(ck, Checkpoint) and ck.step == k
    p = tmp_path / "ck.pkl"
    ck.save(p)
    res = run(three_trades(), "x", COSTED, 3, store=st, resume=Checkpoint.load(p))
    assert res.digest() == full.digest()
    pd.testing.assert_frame_equal(res.positions, full.positions)
    pd.testing.assert_frame_equal(res.orders, full.orders)
    assert res.stats == full.stats


def test_checkpoint_must_match(st) -> None:
    ck = run(three_trades(), "x", COSTED, 3, store=st, stop_after=2)
    with pytest.raises(ConfigError):
        run(three_trades(), "x", COSTED, 4, store=st, resume=ck)
    with pytest.raises(ConfigError):
        run(three_trades(), "x", {**COSTED, "end": "2024-03-05"}, 3, store=st, resume=ck)


def test_unknown_snapshot_and_bad_config(st) -> None:
    with pytest.raises(ConfigError):
        run(three_trades(), "nope", {k: v for k, v in COSTED.items() if k != "allow_unregistered_snapshot"}, 1, store=st)
    for bad in ({"bogus": 1}, {"instruments": []}, {"fill": {"latency_bars": -1}}, {"fill": {"model": "mid"}}):
        with pytest.raises(ConfigError):
            load_config({**cfg(), **bad})
    with pytest.raises(ConfigError):
        run(three_trades(), "x", {**COSTED, "costs": {"path": "configs/does_not_exist.yaml"}}, 1, store=st)
    with pytest.raises(ConfigError):
        run(three_trades(), "x", {**COSTED, "costs": {"path": "configs/costs_stub.yaml", "version": "v999"}}, 1, store=st)


def test_cli_run_and_resume(st, tmp_path, monkeypatch, capsys) -> None:
    import src.strategies as strategies_pkg  # noqa: F401
    conf = {**COSTED, "store_root": str(st.root)}
    cp = tmp_path / "cfg.yaml"
    cp.write_text(yaml.safe_dump(conf))
    # an unregistered snapshot is allowed by config; give the id explicitly
    out1, out2, ckp = tmp_path / "o1", tmp_path / "o2", tmp_path / "ck.pkl"
    monkeypatch.setattr("src.backtest.event_driven._load_strategy", lambda name: three_trades())
    st_snap = "toy-snap"
    assert main(["--strategy", "x", "--config", str(cp), "--seed", "1", "--snapshot", st_snap, "--out", str(out1)]) == 0
    s1 = json.loads((out1 / "summary.json").read_text())
    assert main(["--strategy", "x", "--config", str(cp), "--seed", "1", "--snapshot", st_snap, "--out", str(out2),
                 "--stop-after", "4", "--checkpoint", str(ckp)]) == 0
    assert "checkpoint at step 4" in capsys.readouterr().out
    assert main(["--strategy", "x", "--config", str(cp), "--seed", "1", "--snapshot", st_snap, "--out", str(out2),
                 "--resume", "--checkpoint", str(ckp)]) == 0
    s2 = json.loads((out2 / "summary.json").read_text())
    assert s1["digest"] == s2["digest"]
    for f in ("fills", "pnl_daily", "positions", "orders", "settlements"):
        assert (out1 / f"{f}.parquet").read_bytes() == (out2 / f"{f}.parquet").read_bytes()
