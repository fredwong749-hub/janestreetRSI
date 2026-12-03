"""B5 cost model."""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import pytest

from src.backtest.costs import (
    CostBreakdown, CostModel, NonTradablePhase, ParticipationCapExceeded,
)

YAML = Path(__file__).resolve().parents[1] / "configs" / "costs.yaml"


@pytest.fixture(scope="module")
def m() -> CostModel:
    return CostModel.from_yaml(YAML)


def q(m, qty=100, inst="ES", phase="rth_mid", adv=5000.0, sigma=0.015, price=5000.0, **kw):
    return m.quote({"instrument": inst, "qty": qty, **kw}, {"close": price}, phase, adv, sigma=sigma)


def test_version_and_cap(m):
    assert m.version == "costs-1.4.0" and len(m.config_hash) == 64
    assert m.participation_cap == 0.10


def test_decomposition_sums(m):
    b = q(m)
    assert isinstance(b, CostBreakdown)
    assert b.total_expensive == pytest.approx(b.half_spread + max(b.impact_sqrt_Y1, b.impact_almgren) + b.fees)
    assert b.total_sqrt_Y05 == pytest.approx(b.half_spread + b.impact_sqrt_Y05 + b.fees)
    assert b.total_almgren == pytest.approx(b.half_spread + b.impact_almgren + b.fees)
    assert all(v > 0 for v in (b.half_spread, b.impact_sqrt_Y1, b.impact_sqrt_Y05, b.impact_almgren, b.fees))


def test_sqrt_law_and_almgren_at_2pct_sigma_1p5(m):
    b = q(m)                                # 100 / 5000 = 2% of ADV
    assert b.participation == pytest.approx(0.02)
    assert b.bp("impact_sqrt_Y1") == pytest.approx(21.2132, abs=1e-3)      # 1.0*0.015*sqrt(.02)
    assert b.bp("impact_sqrt_Y05") == pytest.approx(10.6066, abs=1e-3)
    assert 10.6 <= b.bp("impact_sqrt_Y05") <= 21.2 + 1e-3
    assert 3.5 <= b.bp("impact_almgren") <= 3.9
    assert b.bp("impact_sqrt_Y1") / b.bp("impact_almgren") > 4          # the 4-5x calibration fact
    assert b.total_expensive == pytest.approx(b.half_spread + b.impact_sqrt_Y1 + b.fees)


def test_almgren_hand_calc(m):
    X_V, s = 0.02, 0.015
    exp = 0.5 * 0.314 * s * X_V * 150**0.25 + 0.142 * s * X_V**0.6
    b = q(m)
    assert b.impact_almgren == pytest.approx(exp * b.notional, rel=1e-12)
    assert 0.600 == m.beta and m.gamma == 0.314 and m.eta == 0.142


def test_almgren_duration_lowers_temporary(m):
    fast = q(m, execution_days=0.25).impact_almgren
    slow = q(m, execution_days=1.0).impact_almgren
    assert fast > slow


def test_both_formulas_independent_of_each_other(m):
    a, b = q(m, qty=100), q(m, qty=400)
    assert b.impact_sqrt_Y1 / a.impact_sqrt_Y1 == pytest.approx(4**1.5)      # notional x sqrt
    assert b.impact_almgren / a.impact_almgren != pytest.approx(4**1.5)


def test_participation_cap_enforced(m):
    q(m, qty=500, adv=5000.0)                                   # exactly 10%: allowed
    with pytest.raises(ParticipationCapExceeded):
        q(m, qty=501, adv=5000.0)
    with pytest.raises(ParticipationCapExceeded):
        q(m, qty=-1000, adv=5000.0)
    kids = m.split_order(-1234, 5000.0)
    assert sum(kids) == -1234 and all(abs(k) <= 500 for k in kids)
    for k in kids:
        q(m, qty=k, adv=5000.0)


def test_session_dependence(m):
    for inst in ("ES", "VX"):
        o, mid, c, e = (q(m, inst=inst, phase=p).half_spread for p in ("rth_open", "rth_mid", "rth_close", "eth"))
        assert o > mid and c > mid and e > mid


def test_session_from_timestamp(m):
    def hs(ts):
        return m.quote({"instrument": "ES", "qty": 10}, {"close": 5000.0, "ts": pd.Timestamp(ts, tz="UTC")}, "rth", 5000.0, sigma=0.01)
    # 2024-07-01 EDT: 13:30Z = 09:30 ET, 15:00Z = 11:00 ET, 19:45Z = 15:45 ET; 2024-01-02 EST: 14:30Z = 09:30 ET
    assert hs("2024-07-01 13:35").session_bucket == "rth_open"
    assert hs("2024-07-01 15:00").session_bucket == "rth_mid"
    assert hs("2024-07-01 19:45").session_bucket == "rth_close"
    assert hs("2024-01-02 14:35").session_bucket == "rth_open"
    assert hs("2024-07-01 15:00").half_spread < hs("2024-07-01 13:35").half_spread
    b = q(m, phase="rth")
    assert b.notes and b.half_spread == q(m, phase="rth_open").half_spread      # conservative fallback


def test_non_tradable_phase(m):
    for ph in ("halt", "closed", "post_close", "pre_open"):
        with pytest.raises(NonTradablePhase):
            q(m, phase=ph)


def test_half_spread_values_in_price_units(m):
    b = q(m, qty=3, phase="rth_mid")
    assert b.half_spread == pytest.approx(3 * 0.5 * 0.25 * 50)
    b = q(m, qty=2, inst="VX", phase="rth_mid", price=18.0, adv=1000.0)
    assert b.half_spread == pytest.approx(2 * 1.0 * 0.05 * 1000)
    assert b.fees == pytest.approx(2 * (1.51 + 0.10 + 0.85))           # costs-1.4.0: CFE customer 1.51 (0.75 ASSUMED before)
    assert q(m, inst="VX.F.2024-05-15", adv=1000.0).half_spread > 0 and q(m, inst="ES.c.0").half_spread > 0


def test_frictionless(m):
    f = m.frictionless()
    assert f.version.startswith("FRICTIONLESS") and f.is_frictionless
    b = q(f)
    assert b.frictionless and b.total_expensive == 0 == b.half_spread == b.fees == b.impact_almgren
    assert not q(m).frictionless and not m.is_frictionless
    with pytest.raises(ParticipationCapExceeded):
        q(f, qty=900)


def test_sigma_required_and_sources(m):
    with pytest.raises(ValueError):
        m.quote({"instrument": "ES", "qty": 1}, {"close": 5000.0}, "rth_mid", 5000.0)
    b = m.quote({"instrument": "ES", "qty": 1}, pd.Series({"close": 5000.0, "sigma": 0.01}), "rth_mid", 5000.0)
    assert b.total_expensive > 0
    with pytest.raises(KeyError):
        q(m, inst="CL")


def test_latency_is_not_a_cost(m):
    assert m.latency_bars == 1
    assert not hasattr(q(m), "latency")


def test_yaml_every_number_sourced(m):
    cfg = m._cfg
    for inst in cfg["instruments"].values():
        for t in inst["half_spread_ticks"].values():
            assert t["source"]
        for f in inst["fees_per_contract_per_side"].values():
            assert f["source"]
        assert inst["tick_size_source"]
    for k in ("sqrt_toth", "almgren2005"):
        assert "attribution" in cfg["impact"][k]
    assert "Almgren" not in cfg["impact"]["sqrt_toth"]["attribution"].replace("NOT Almgren", "")
    assert math.isclose(cfg["impact"]["almgren2005"]["beta"], 3 / 5)


# ----------------------------------------------------------------------------- costs-1.4.0 (INFRA-B-000010): sourced fees + VIXO
VIXO_P = "VIXO.VIX.2020-01-22.P.12"


def test_sourced_fee_numbers_1_4_0(m):
    vx = m.instrument_cfg("VX.F.2024-05-15")["fees_per_contract_per_side"]
    assert vx["exchange"]["value"] == 1.51 and "rules0913246037.pdf" in vx["exchange"]["source"]    # CFE-2024-022 customer
    assert m.fee_per_contract("VX.F.2024-05-15") == pytest.approx(1.51 + 0.10 + 0.85)
    sp = m.instrument_cfg("SPXO.SPXW.2025-01-17.P.5000")["fees_per_contract_per_side"]
    assert sp["exchange"]["value"] == pytest.approx(0.45 + 0.17 + 0.21) and "SR-CBOE-2020-011" in sp["exchange"]["source"]
    assert m.fee_per_contract("SPXO.SPX.2025-06-20.C.6000") == pytest.approx(0.83 + 0.05 + 0.65)
    assert m.fee_per_contract("ES.c.0") == pytest.approx(1.38 + 0.10 + 0.85)                         # ES unchanged


def test_vixo_class_block(m):
    c = m.instrument_cfg(VIXO_P)
    assert c["class"] == "vix_index_options" and c["multiplier"] == 100
    assert c is not m.instrument_cfg("SPXO.SPX.2025-06-20.C.6000")
    f = c["fees_per_contract_per_side"]
    assert f["exchange"]["value"] == 0.45 and "SR-CBOE-2020-011" in f["exchange"]["source"]           # top customer tier
    assert m.fee_per_contract(VIXO_P) == pytest.approx(0.45 + 0.05 + 0.65)
    assert c["half_spread_premium_frac"]["rth_mid"]["value"] == 0.11
    assert "f3_000012_volvol_out.md" in c["half_spread_premium_frac"]["rth_mid"]["source"]
    for b in BUCKETS_ALL:                                                                            # every number sourced
        assert c["half_spread_ticks"][b]["source"] and c["half_spread_premium_frac"][b]["source"]


BUCKETS_ALL = ("rth_open", "rth_mid", "rth_close", "eth")


@pytest.mark.parametrize("phase", BUCKETS_ALL)
def test_vixo_decomposition_every_bucket(m, phase):
    adv, sigma = 400.0, 0.02
    for price in (0.60, 2.40, 4.00):
        b = q(m, qty=3, inst=VIXO_P, phase=phase, adv=adv, sigma=sigma, price=price)
        c = m.instrument_cfg(VIXO_P)
        tick = 0.10 if price >= 3.00 else 0.05
        per_unit = max(c["half_spread_ticks"][phase]["value"] * tick, c["half_spread_premium_frac"][phase]["value"] * price)
        assert b.half_spread == pytest.approx(3 * per_unit * 100)
        s = 0.05                                                                                     # impact_sigma_floor > 0.02
        assert b.impact_sqrt_Y1 == pytest.approx(s * math.sqrt(3 / adv) * 3 * price * 100)
        assert b.impact_sqrt_Y05 == pytest.approx(0.5 * b.impact_sqrt_Y1)
        assert b.fees == pytest.approx(3 * (0.45 + 0.05 + 0.65))
        assert b.total_expensive == pytest.approx(b.half_spread + max(b.impact_sqrt_Y1, b.impact_almgren) + b.fees)
        assert b.session_bucket == phase


def test_vixo_session_dependence_and_cap(m):
    hs = {ph: q(m, qty=1, inst=VIXO_P, phase=ph, adv=400.0, price=0.60).half_spread for ph in BUCKETS_ALL}
    assert hs["rth_mid"] == pytest.approx(0.11 * 0.60 * 100)                                         # measured 11 % of mid
    assert hs["rth_open"] > hs["rth_mid"] and hs["rth_close"] > hs["rth_mid"] and hs["eth"] > hs["rth_close"]
    with pytest.raises(ParticipationCapExceeded):
        q(m, qty=41, inst=VIXO_P, adv=400.0, price=0.60)
    assert q(m.frictionless(), qty=1, inst=VIXO_P, adv=400.0, price=0.60).total_expensive == 0
