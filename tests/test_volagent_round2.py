"""VOL-ML-002 round 2: H / R switches on synthetic chains, manifest-first enforcement, G1 reproduction."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src.volagent import payoffs as PY
from src.volagent import round2 as R2

REPO = Path(__file__).resolve().parents[1]
CFG = REPO / "src" / "volagent" / "configs_round2.yaml"
ROUND1 = REPO / "research" / "2026-11-15-vol-agent" / "heatmap.json"


def _ncdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs(S: float, K: float, tau: float, sig: float, call: bool) -> tuple[float, float]:
    d1 = (math.log(S / K) + 0.5 * sig * sig * tau) / (sig * math.sqrt(tau))
    d2 = d1 - sig * math.sqrt(tau)
    if call:
        return S * _ncdf(d1) - K * _ncdf(d2), _ncdf(d1)
    return K * _ncdf(-d2) - S * _ncdf(-d1), _ncdf(d1) - 1.0


def synthetic(n_days: int = 140, seed: int = 3, vol: float = 0.18, spread: float = 0.6):
    """Business-day sessions, third-Friday AM monthlies, a 5-point strike grid, Black quotes +/- ``spread`` / 2."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2015-01-02", periods=n_days)
    S = 2000.0 * np.exp(np.cumsum(rng.normal(0, 0.01, n_days)))
    fridays = list(pd.date_range("2015-01-01", "2016-12-31", freq="WOM-3FRI"))
    rows = []
    for t, d in enumerate(days):
        for e in fridays:
            dte = (e - d).days
            if dte <= 0 or dte > 75:
                continue
            tau = max(dte - 6.5 / 24, 0.02) / 365.0
            for K in np.arange(round(S[t] / 5) * 5 - 50, round(S[t] / 5) * 5 + 55, 5.0):
                for cp in (0, 1):
                    px, dl = _bs(S[t], K, tau, vol, cp == 0)
                    rows.append((d, 0, e, cp, K, max(px - spread / 2, 0.05), px + spread / 2, S[t], dl, vol, 0))
    chain = pd.DataFrame(rows, columns=["date", "root", "exp", "cp", "K", "bid", "ask", "und", "delta", "iv", "src"])
    sess = days.to_numpy().astype("datetime64[D]")
    settle = {np.datetime64(e.date(), "D"): float(S[min(np.searchsorted(sess, np.datetime64(e.date(), "D")), n_days - 1)])
              for e in fridays}
    window = (sess >= sess[0]) & (sess <= sess[n_days - 60])
    inp = R2.Inputs(PY.Chain(chain), sess, S, settle, window, {"snapshot_id": "synthetic"})
    return inp, chain


@pytest.fixture(scope="module")
def syn():
    inp, chain = synthetic()
    paths = R2.build_paths(inp, np.flatnonzero(inp.window))
    return inp, chain, paths


def cp_() -> PY.CostParams:
    return PY.cost_params()


# ------------------------------------------------------------------------------------------- G1 == P1
def test_g1_equals_p1_bit_for_bit_on_synthetic(syn):
    inp, chain, paths = syn
    g1 = R2.evaluate_config("G1", "H22", "D", paths, inp, cp_(), integer_diag=True)
    res = R2.check_g1_rowwise(g1, inp, cp_())
    assert res["gross_bit_equal"] and res["cost_bit_equal"] and res["same_valid_rows"]
    assert g1.trades["valid"].sum() > 20


def test_cost_components_sum_to_cost_and_daily_book_telescopes(syn):
    inp, _, paths = syn
    for H in R2.H_VALUES:
        for R in R2.R_VALUES:
            run = R2.evaluate_config("X", H, R, paths, inp, cp_())
            t = run.trades[run.trades["valid"]]
            comp = t["cost_opt_entry"] + t["cost_opt_exit"] + t["cost_fees"] + t["cost_es"]
            assert np.allclose(comp, t["cost"], atol=1e-9)
            assert np.allclose(t["pnl_option_leg"] + t["pnl_hedge_leg"], t["gross"], atol=1e-9)
            assert run.book_gross.sum() == pytest.approx(t["gross"].sum(), abs=1e-6)
            assert run.book_cost.sum() == pytest.approx(t["cost"].sum(), abs=1e-6)


# ------------------------------------------------------------------------------------------- R switches
def test_band_target_rule():
    assert R2._target("B", 3, 0.05, 0.0) == 0.0                       # inside the band: no trade
    assert R2._target("B", 3, 0.25, 0.0) == pytest.approx(0.15)        # to the lower edge of delta +/- 0.10
    assert R2._target("B", 3, 0.10, 0.30) == pytest.approx(0.20)       # to the upper edge
    assert R2._target("B", 3, float("nan"), 0.30) == 0.30              # no delta: carry
    assert R2._target("B", 0, 0.10, 0.0) == 0.0                        # |0 - 0.10| is not > 0.10


def test_weekly_phase_from_entry():
    for k in range(12):
        h = R2._target("W", k, 0.4, 0.1)
        assert h == (0.4 if k % 5 == 0 else 0.1)
    assert R2._target("D", 7, 0.4, 0.1) == 0.4
    assert R2._target("D", 7, float("nan"), 0.1) == 0.1


def test_weekly_and_band_trade_less_than_daily(syn):
    inp, _, paths = syn
    d = R2.evaluate_config("D", "H22", "D", paths, inp, cp_()).trades
    w = R2.evaluate_config("W", "H22", "W", paths, inp, cp_()).trades
    b = R2.evaluate_config("B", "H22", "B", paths, inp, cp_()).trades
    v = d["valid"]
    assert (w.loc[v, "n_rehedges"] <= 5).all()                         # k = 0, 5, 10, 15, 20 on a 22-session hold
    assert w.loc[v, "es_contracts_traded"].mean() < d.loc[v, "es_contracts_traded"].mean()
    assert b.loc[v, "es_contracts_traded"].mean() < d.loc[v, "es_contracts_traded"].mean()
    # same option leg: only the hedge differs
    assert np.array_equal(w.loc[v, "pnl_option_leg"].to_numpy(), d.loc[v, "pnl_option_leg"].to_numpy())


def test_weekly_rehedge_days_on_one_path(syn):
    inp, _, paths = syn
    ep = next(iter(paths.values()))
    t = R2.run_rule(ep, "H22", "W", cp_())
    # daily contributions: ES cost is booked only on k % 5 == 0 sessions and on the exit unwind
    es_unit = cp_().opt_mult / cp_().es_mult * cp_().es_side
    k_cost = [k for k, c in enumerate(t.daily_cost) if c > 0]
    entry_opt = 100 * (ep.hic + ep.hip) + 2 * cp_().opt_fee_side
    assert t.daily_cost[0] >= entry_opt - 1e-9
    for k in k_cost[1:-1]:
        assert k % 5 == 0
    assert es_unit > 0


# ------------------------------------------------------------------------------------------- EXP
def test_exp_settles_at_set_without_exit_fee(syn):
    inp, _, paths = syn
    c = cp_()
    n_checked = n_split = 0
    for i, ep in paths.items():
        t = R2.run_rule(ep, "EXP", "D", c)
        if t is None:
            continue
        n_checked += 1
        assert t.cost_opt_exit == 0.0
        assert t.cost_fees == pytest.approx(2 * c.opt_fee_side)
        assert t.pnl_option_leg == pytest.approx(100 * ((ep.mic + ep.mip) - abs(ep.set_val - ep.K)))
        # ES is flat at the last session before the SET date (the last path snapshot), and the SET day books only
        # the option settlement
        last = int(ep.js[-1])
        assert inp.days[last] < ep.exp and inp.days[last + 1] >= ep.exp
        assert t.daily_j[-1] == ep.set_j and t.daily_cost[-1] == 0.0
        assert t.hold_sessions == ep.set_j - (i + 1)
        ks = len(ep.js) - 1 - R2.SPLIT_TAU
        if np.isfinite(ep.mid_c[ks]) and np.isfinite(ep.mid_p[ks]):
            n_split += 1
            assert t.split_a + t.split_b == pytest.approx(t.gross)
        else:
            assert np.isnan(t.split_a)
    assert n_checked > 10 and n_split > 5


def test_exp_hold_calendar_uses_no_prices(syn):
    inp, chain, _ = syn
    a = R2.exp_hold_calendar(inp)
    chain2 = chain.assign(bid=chain["bid"] * 3.0, ask=chain["ask"] * 3.0 + 1.0)
    inp2 = R2.Inputs(PY.Chain(chain2), inp.days, inp.close * 1.5, inp.settle, inp.window, inp.meta)
    assert R2.exp_hold_calendar(inp2) == a
    assert 20 <= a["block"] <= 45


def test_integer_es_rounds_to_whole_contracts(syn):
    inp, _, paths = syn
    g1 = R2.evaluate_config("G1", "H22", "D", paths, inp, cp_(), integer_diag=True)
    t = g1.trades[g1.trades["valid"]]
    book = t["es_contracts_traded_int"] * R2.INT_LOTS
    assert np.allclose(book, np.round(book), atol=1e-9)


# ------------------------------------------------------------------------------------------- manifest first
def test_configs_file_is_grid_a():
    cfg = R2.load_configs(CFG)
    assert [(c["id"], c["H"], c["R"]) for c in cfg["configs"]] == [
        ("G1", "H22", "D"), ("G2", "H22", "W"), ("G3", "H22", "B"), ("G4", "EXP", "D"), ("G5", "EXP", "W"),
        ("G6", "EXP", "B")]
    assert cfg["n_configs"] == 6 and cfg["n_cumulative"] == 70 and cfg["max_configs"] == 6
    assert len(cfg["qualify_rules"]) == 8


def test_refuses_more_than_six(tmp_path):
    cfg = yaml.safe_load(CFG.read_text())
    cfg["configs"].append({"id": "G7", "H": "H22", "R": "D"})
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(R2.RunRefused):
        R2.load_configs(p)
    cfg["configs"] = cfg["configs"][:6]
    cfg["max_configs"] = 7
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(R2.RunRefused):
        R2.load_configs(p)


def test_refuses_off_axis_and_retuned_band(tmp_path):
    cfg = yaml.safe_load(CFG.read_text())
    cfg["configs"][1]["R"] = "M"
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(R2.RunRefused):
        R2.load_configs(p)
    cfg = yaml.safe_load(CFG.read_text())
    cfg["band_width"] = 0.15
    p.write_text(yaml.safe_dump(cfg))
    with pytest.raises(R2.RunRefused):
        R2.load_configs(p)


def test_variant_log_cap(tmp_path):
    cfg = R2.load_configs(CFG)
    out = tmp_path / "run"
    out.mkdir()
    (out / "variant_log.jsonl").write_text(json.dumps({"config_hash": "deadbeef00000000"}) + "\n")
    with pytest.raises(R2.RunRefused):
        R2.check_study_cap(cfg, out)
    (out / "variant_log.jsonl").write_text("".join(json.dumps({"config_hash": R2.config_hash(c)}) + "\n"
                                                   for c in cfg["configs"]) * 2)
    assert len(R2.check_study_cap(cfg, out)) == 6                      # re-runs of the same 6 keep N at 6


# ------------------------------------------------------------------------------------------- G1 reproduction
def test_round1_control_numbers_match_round1_heatmap():
    rc = R2.load_configs(CFG)["round1_control"]
    b = json.loads(ROUND1.read_text())["payoffs"]["P1"]["baselines"]
    assert b["n_trades"] == rc["n_trades"]
    assert round(b["short_0x"]["mean_usd"], 2) == rc["gross_mean_usd"]
    assert round(b["short_0x"]["mean_usd"] - b["short_1x"]["mean_usd"], 2) == rc["cost_mean_usd"]
    assert (b["short_0x"]["sr"], b["short_1x"]["sr"], b["short_2x"]["sr"]) == (rc["sr_0x"], rc["sr_1x"], rc["sr_2x"])


def test_check_g1_stops_on_a_cent(syn):
    inp, _, paths = syn
    g1 = R2.evaluate_config("G1", "H22", "D", paths, inp, cp_())
    cfg = R2.load_configs(CFG)
    with pytest.raises(R2.G1Mismatch):                                 # synthetic numbers are not round 1's
        R2.check_g1(g1, cfg, round1=Path("/nonexistent"))


def test_run_stops_before_other_cells_on_g1_mismatch(syn, tmp_path):
    inp, _, _ = syn
    cfg = R2.load_configs(CFG)
    out = tmp_path / "run"
    with pytest.raises(R2.G1Mismatch):
        R2.run_study(cfg, str(CFG), out, inp)
    man = json.loads((out / "manifest.json").read_text())
    assert man["status"] == "stopped: G1 mismatch"
    assert not (out / "heatmap.json").exists()
    assert len(R2.read_variant_log(out)) == 6                          # the attempt is logged


def test_full_study_on_synthetic_is_deterministic(tmp_path, monkeypatch):
    inp, _ = synthetic(n_days=320, seed=5)
    cfg = R2.load_configs(CFG)
    monkeypatch.setattr(R2, "check_g1", lambda g1, cfg, round1=None: {
        "reproduced": True, "got": {}, "expected_configs": {}, "expected_round1_heatmap": {}, "mismatches": []})
    outs = []
    for k in range(2):
        out = tmp_path / f"run{k}"
        hm, man = R2.run_study(cfg, str(CFG), out, inp)
        outs.append(out)
        assert man["status"] == "complete"
        assert len(hm["cells"]) == 18 and len(hm["qualify"]["per_config"]) == 6
        c = hm["cells"][0]
        assert len(c["sr_paths"]) == 5 and len(c["sr_groups"]) == 6
        assert len(set(c["sr_paths"])) == 1                            # no fit: every CPCV path is the full sample
    for f in ("heatmap.json", "summary.md", "trades.parquet"):
        assert (outs[0] / f).read_bytes() == (outs[1] / f).read_bytes(), f


@pytest.mark.skipif(not (REPO / "var" / "volagent" / "chain.parquet").exists(), reason="needs the cached base inputs")
def test_g1_reproduces_round1_on_real_cache():                        # pragma: no cover - data-dependent
    cfg = R2.load_configs(CFG)
    inp = R2.load_inputs(tuple(cfg["window"]))
    paths = R2.build_paths(inp, np.flatnonzero(inp.window))
    g1 = R2.evaluate_config("G1", "H22", "D", paths, inp, cp_())
    res = R2.check_g1(g1, cfg)
    assert res["reproduced"]
