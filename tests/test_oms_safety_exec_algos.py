"""C10: TWAP/VWAP/POV vs hand-computed fixtures; participation cap = costs.yaml (backtest) value, never exceeded."""

from __future__ import annotations

import json
import re
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from src.backtest.costs import CostModel
from src.oms.exec_algos import load_participation_cap, pov, submit_schedule, twap, vwap
from tests.fixtures.oms_safety.helpers import FIXTURES, make_gateway

REPO = Path(__file__).resolve().parents[1]
CASES = json.loads((FIXTURES / "exec_algos_cases.json").read_text())["cases"]


def _run(c, **kw):
    if c["algo"] == "TWAP":
        return twap(c["qty"], c["volumes"], **kw)
    if c["algo"] == "VWAP":
        return vwap(c["qty"], c["volumes"], **kw)
    return pov(c["qty"], c["rate"], c["volumes"], **kw)


def test_cap_is_the_backtest_value():
    cap = load_participation_cap()
    assert cap == Fraction(repr(CostModel.from_yaml().participation_cap)) == Fraction(1, 10)


def test_cap_number_not_duplicated():
    src = (REPO / "src" / "oms" / "exec_algos.py").read_text()
    code = re.sub(r'""".*?"""', "", src, flags=re.S)
    assert not re.search(r"\b0?\.10?\b", code), "participation cap literal duplicated in exec_algos.py"
    assert "participation_cap" not in yaml.safe_load((REPO / "configs" / "risk.yaml").read_text())


def test_cap_follows_costs_yaml(tmp_path):
    cfg = yaml.safe_load((REPO / "configs" / "costs.yaml").read_text())
    cfg["participation_cap"] = 0.05
    p = tmp_path / "costs.yaml"
    p.write_text(yaml.safe_dump(cfg))
    s = twap(100, [1000, 1000], costs_path=p)
    assert s.cap == Fraction(1, 20) and s.qtys == [50, 50]
    s2 = twap(120, [1000, 1000], costs_path=p)
    assert s2.qtys == [50, 50] and s2.unscheduled_qty == 20


@pytest.mark.parametrize("c", CASES, ids=[c["name"] for c in CASES])
def test_fixture_cases(c):
    s = _run(c)
    assert s.qtys == c["expect"], c["why"]  # tolerance: 0 lots per child
    assert s.unscheduled_qty == c["unscheduled"]
    assert s.cap_respected()
    assert sum(s.qtys) + s.unscheduled_qty == c["qty"]


def test_uncapped_tracking_tolerances():
    s = twap(1003, [10_000] * 7)
    assert max(s.qtys) - min(s.qtys) <= 1
    vols = [1200, 800, 3000, 1500, 2500, 1000]
    s = vwap(977, vols)
    tot, cum, done = sum(vols), 0, 0
    for q, v in zip(s.qtys, vols):
        cum += v
        done += q
        assert abs(done - Fraction(977 * cum, tot)) <= Fraction(1, 2)


def test_cap_override_only_tightens():
    assert twap(10, [1000], cap=0.05).cap == Fraction(1, 20)
    with pytest.raises(ValueError):
        twap(10, [1000], cap=0.11)
    with pytest.raises(ValueError):
        twap(10, [1000], cap=0.0)
    with pytest.raises(ValueError):
        pov(10, 0.1000001, [1000])
    with pytest.raises(ValueError):
        pov(10, 0.0, [1000])
    assert pov(10, 0.1, [100]).qtys == [10]  # rate == cap is allowed (boundary)


@pytest.mark.parametrize(
    "args",
    [(-1, [1]), (1.5, [1]), (True, [1]), (10, []), (10, [-1]), (10, [float("nan")])],
)
def test_bad_inputs(args):
    with pytest.raises(ValueError):
        twap(*args)


def test_vwap_zero_profile():
    with pytest.raises(ValueError):
        vwap(10, [0, 0])


@settings(max_examples=400, deadline=None)
@given(
    st.sampled_from(["TWAP", "VWAP", "POV"]),
    st.integers(0, 5000),
    st.lists(st.one_of(st.integers(0, 20_000), st.floats(0, 20_000, allow_nan=False)), min_size=1, max_size=30),
    st.sampled_from([0.01, 0.05, 0.07, 0.1]),
)
def test_cap_never_exceeded(algo, q, vols, rate):
    if algo == "VWAP" and sum(vols) <= 0:
        return
    s = {"TWAP": lambda: twap(q, vols), "VWAP": lambda: vwap(q, vols), "POV": lambda: pov(q, rate, vols)}[algo]()
    cap = load_participation_cap()
    cum_q, cum_v = 0, Fraction(0)
    for c in s.children:
        assert c.qty >= 0
        assert c.qty <= cap * c.bucket_volume
        cum_q += c.qty
        cum_v += c.bucket_volume
        assert cum_q <= cap * cum_v
    assert sum(s.qtys) + s.unscheduled_qty == q and s.unscheduled_qty >= 0


def test_children_go_through_gateway_only():
    gw, venue, audit, clock = make_gateway()
    s = twap(60, [1000] * 3)  # 20 each, under ES max_order_qty 50
    decs = submit_schedule(s, gw, instrument="ES", side="BUY", id_prefix="tw", limit_price=4000.0)
    assert all(d.accepted for d in decs)
    assert [o.qty for o in venue.sent] == [20, 20, 20]
    # a child bigger than the gateway allows is rejected by the gateway, not sent
    big = twap(120, [1000])
    decs = submit_schedule(big, gw, instrument="ES", side="BUY", id_prefix="big", limit_price=4000.0)
    assert "max_order_qty" in decs[0].failed and len(venue.sent) == 3
    # bucket selection and zero-qty children are skipped
    p = pov(10, 0.1, [5, 50, 100])
    decs = submit_schedule(p, gw, instrument="ES", side="SELL", id_prefix="pv", limit_price=4000.0, buckets=[2])
    assert len(decs) == 1 and venue.sent[-1].qty == 5
