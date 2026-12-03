"""C4: risk gateway boundary tests (every 15c3-5 check at limit and limit +/- epsilon) + architecture test."""

from __future__ import annotations

import ast
import dataclasses
import math
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from src.oms.risk_gateway import (
    OrderIntent,
    RiskGateway,
    RiskLimits,
    SimVenue,
    resolve_instrument_key,
)
from tests.fixtures.oms_safety.helpers import FakeClock, intent, limits, make_gateway, risk_cfg, ticket

REPO = Path(__file__).resolve().parents[1]
EPS = 1e-6


def _ok(gw: RiskGateway, o: OrderIntent) -> bool:
    return gw.submit(o).accepted


def _failed(gw: RiskGateway, o: OrderIntent) -> tuple[str, ...]:
    return gw.submit(o).failed


# ---------------------------------------------------------------------------------- config
def test_limits_load_and_multiplier_from_costs():
    lim = RiskLimits.from_yaml()
    assert lim.version.startswith("risk-")
    assert len(lim.config_hash) == 64
    assert lim.instruments["ES"].multiplier == 50 and lim.instruments["VX"].multiplier == 1000
    assert "multiplier" not in (REPO / "configs" / "risk.yaml").read_text().split("instruments:")[1].split("max_order_notional")[0]


# ---------------------------------------------------------------------------------- boundaries
def test_max_order_qty_boundary():
    gw, *_ = make_gateway()
    assert _ok(gw, intent(qty=50))  # == limit
    assert _ok(gw, intent(qty=49))  # limit - 1 lot
    assert "max_order_qty" in _failed(gw, intent(qty=51))  # limit + 1 lot (smallest unit)
    assert "order_sanity" in _failed(gw, intent(qty=50 + EPS))  # limit + eps: not a whole contract


def test_max_notional_boundary():
    lim = limits(max_order_notional_usd=8_000_000)  # 40 ES @ 4000 x 50
    gw, *_ = make_gateway(lim)
    assert _ok(gw, intent(qty=40, px=4000.0))
    assert _ok(gw, intent(qty=40, px=4000.0 - EPS))
    d = gw.submit(intent(qty=40, px=4000.0 + EPS))
    assert not d.accepted and d.failed == ("max_notional",)
    assert d.check("max_notional").limit == 8_000_000
    assert "max_notional" in _failed(gw, intent(qty=40, px=4000.25))


def test_price_collar_boundary_both_sides():
    gw, *_ = make_gateway()  # ref 4000, collar 5% -> band 200
    for px in (4200.0, 4200.0 - EPS, 3800.0, 3800.0 + EPS, 4000.0):
        assert _ok(gw, intent(px=px)), px
    for px in (4200.0 + EPS, 3800.0 - EPS, 4200.25):
        assert _failed(gw, intent(px=px)) == ("price_collar",), px


def test_market_order_uses_reference_price():
    gw, venue, *_ = make_gateway()
    d = gw.submit(intent(ord_type="MARKET", qty=2))
    assert d.accepted and d.check("max_notional").value == 2 * 4000.0 * 50
    assert d.check("price_collar").value == 0


def test_position_limit_boundary_long_and_short():
    gw, *_ = make_gateway()  # ES max_position 200
    gw.set_position("ES", 150)
    assert _ok(gw, intent(qty=50))  # projected 200 == limit
    assert _failed(gw, intent(qty=1)) == ("position_limit",)  # open buy 50 counts: 201
    gw2, *_ = make_gateway()
    gw2.set_position("ES", 151)
    assert _failed(gw2, intent(qty=50)) == ("position_limit",)
    gw2.set_position("ES", 150 + EPS)
    assert _failed(gw2, intent(qty=50)) == ("position_limit",)
    gw2.set_position("ES", 150 - EPS)
    assert _ok(gw2, intent(qty=50))
    gw3, *_ = make_gateway()
    gw3.set_position("ES", -150)
    assert _ok(gw3, intent(side="SELL", qty=50))
    assert _failed(gw3, intent(side="SELL", qty=1)) == ("position_limit",)
    assert _ok(gw3, intent(side="BUY", qty=50))  # reducing side is fine


def test_position_limit_after_fill_and_cancel():
    gw, venue, audit, _ = make_gateway()
    o = intent(qty=50)
    assert _ok(gw, o)
    gw.on_fill(o.client_order_id, 20, 4000.0)
    assert gw.positions["ES"] == 20 and gw.open_orders[o.client_order_id] == 30
    gw.on_fill(o.client_order_id, 30, 4000.0)
    assert gw.positions["ES"] == 50 and o.client_order_id not in gw.open_orders
    gw.on_fill("nope", 1, 1.0)
    assert "fill_unknown_order" in audit.kinds()
    o2 = intent(qty=50)
    assert _ok(gw, o2)
    gw.on_order_done(o2.client_order_id)
    gw.on_order_done(o2.client_order_id)  # second ack is a no-op
    assert gw.open_orders == {}


def test_rate_limit_sliding_window_boundary():
    gw, _, _, clock = make_gateway()  # 20 per 1.0 s
    t0 = clock.t
    for _ in range(20):
        assert _ok(gw, intent())
    assert _failed(gw, intent()) == ("rate_limit",)  # 21st inside the window
    clock.t = t0 + 1.0 - EPS
    assert _failed(gw, intent()) == ("rate_limit",)
    clock.t = t0 + 1.0  # oldest ones leave the window exactly at +window
    assert _ok(gw, intent())
    clock.t = t0 + 1.0 + EPS
    assert _ok(gw, intent())


def test_rate_limit_counts_only_accepted():
    gw, _, _, clock = make_gateway()
    for _ in range(50):
        assert not _ok(gw, intent(qty=999))
    for _ in range(20):
        assert _ok(gw, intent())


def test_restricted_list():
    gw, *_ = make_gateway(limits(restricted=["ES"]))
    assert _failed(gw, intent()) == ("restricted_list",)
    assert _ok(gw, intent(instrument="VX", px=20.0))
    gw2, *_ = make_gateway(limits(restricted=["VX.F.2025-07-16"]))
    gw2.set_reference_price("VX.F.2025-07-16", 20.0)
    gw2.set_reference_price("VX.F.2025-08-20", 20.0)
    assert _failed(gw2, intent(instrument="VX.F.2025-07-16", px=20.0)) == ("restricted_list",)
    assert _ok(gw2, intent(instrument="VX.F.2025-08-20", px=20.0))


def test_capital_boundary():
    # position 100 ES @ 4000 x 50 = 20M; + 1 lot @ 4000 = 200k
    gw, *_ = make_gateway(limits(max_capital_usd=20_200_000))
    gw.set_position("ES", 100)
    assert gw.check(intent(qty=1, px=4000.0)).accepted
    assert gw.check(intent(qty=1, px=4000.0 - EPS)).accepted
    assert gw.check(intent(qty=1, px=4000.0 + EPS)).failed == ("capital",)
    assert _ok(gw, intent(qty=1, px=4000.0))
    assert _failed(gw, intent(qty=1, px=3800.0)) == ("capital",)  # open order now counts
    gw.set_position("ES", 0)  # flat positions do not count
    assert _ok(gw, intent(qty=1, px=3800.0))


def test_capital_fails_closed_without_price_for_held_position():
    gw, *_ = make_gateway()
    gw.set_position("VX.F.2025-07-16", 3)  # no reference price for it
    d = gw.submit(intent())
    assert d.failed == ("capital",) and "no reference price" in d.check("capital").detail
    gw2, *_ = make_gateway()
    gw2.set_position("NQ", 1)  # instrument with no limits at all
    assert _failed(gw2, intent()) == ("capital",)


def test_daily_loss_boundary():
    gw, *_ = make_gateway()  # 250,000
    for pnl in (-250_000.0, -250_000.0 + 0.01, 0.0, 1e6):
        gw.set_daily_pnl(pnl)
        assert gw.check(intent()).accepted, pnl
    for pnl in (-250_000.01, -250_000.0 - EPS * 1e3, -1e9):
        gw.set_daily_pnl(pnl)
        assert gw.check(intent()).failed == ("daily_loss",), pnl


# ---------------------------------------------------------------------------------- gating checks
def test_trading_disabled_until_deploy_ticket():
    gw, venue, audit, _ = make_gateway(enabled=False)
    assert _failed(gw, intent()) == ("trading_enabled",)
    with pytest.raises(PermissionError):
        gw.enable_trading("forged")
    t = ticket()
    with pytest.raises(PermissionError):
        gw.enable_trading(dataclasses.replace(t, build_id="other"))  # tampered
    gw.enable_trading(t)
    assert gw.trading_enabled and _ok(gw, intent())
    with pytest.raises(PermissionError):
        make_gateway(enabled=False)[0].enable_trading(t)  # single use
    gw.disable_trading("eod")
    assert _failed(gw, intent()) == ("trading_enabled",)
    assert venue.sent and len(venue.sent) == 1


class _KS:
    def __init__(self, v):
        self.v = v

    def is_engaged(self):
        if isinstance(self.v, Exception):
            raise self.v
        return self.v


def test_kill_switch_flag_and_fail_closed():
    assert _ok(make_gateway(kill_switch=_KS(False))[0], intent())
    assert _failed(make_gateway(kill_switch=_KS(True))[0], intent()) == ("kill_switch",)
    assert _failed(make_gateway(kill_switch=_KS(RuntimeError("dead")))[0], intent()) == ("kill_switch",)


def test_halt_and_human_only_clear():
    gw, *_ = make_gateway()
    gw.halt("ALERT:X", source="alerts")
    assert _failed(gw, intent()) == ("halt",)
    for who in ("system", "alerts", "", "  AUTO "):
        with pytest.raises(PermissionError):
            gw.clear_halt("ALERT:X", who)
    assert gw.halts == {"ALERT:X": "alerts"}
    gw.clear_halt("ALERT:X", "alice")
    assert _ok(gw, intent())


@pytest.mark.parametrize(
    "o",
    [
        OrderIntent("s1", "ES", "BUYY", 1, "LIMIT", 4000.0),
        OrderIntent("s2", "ES", "BUY", 1, "STOP", 4000.0),
        OrderIntent("s3", "ES", "BUY", 0, "LIMIT", 4000.0),
        OrderIntent("s4", "ES", "BUY", -1, "LIMIT", 4000.0),
        OrderIntent("s5", "ES", "BUY", math.nan, "LIMIT", 4000.0),
        OrderIntent("s6", "ES", "BUY", math.inf, "LIMIT", 4000.0),
        OrderIntent("s7", "ES", "BUY", 1.5, "LIMIT", 4000.0),
        OrderIntent("s8", "ES", "BUY", True, "LIMIT", 4000.0),
        OrderIntent("s9", "ES", "BUY", 1, "LIMIT", None),
        OrderIntent("s10", "ES", "BUY", 1, "LIMIT", math.nan),
        OrderIntent("s11", "ES", "BUY", 1, "LIMIT", -4000.0),
        OrderIntent("s12", "ES", "BUY", 1, "MARKET", 4000.0),
        OrderIntent("s13", "ES", "BUY", "1", "LIMIT", 4000.0),  # type: ignore[arg-type]
    ],
)
def test_malformed_orders_rejected(o):
    gw, venue, *_ = make_gateway()
    assert gw.submit(o).failed == ("order_sanity",)
    assert venue.sent == []


def test_unknown_instrument_and_missing_reference():
    gw, *_ = make_gateway()
    assert _failed(gw, intent(instrument="NQ")) == ("known_instrument",)
    cfg = risk_cfg()
    del cfg["instruments"]["VX"]
    gw2, *_ = make_gateway(RiskLimits.from_dict(cfg))
    assert _failed(gw2, intent(instrument="VX", px=20.0)) == ("known_instrument",)
    gw3, *_ = make_gateway(refs=False)
    assert _failed(gw3, intent()) == ("reference_price",)


def test_duplicate_open_client_order_id_rejected():
    gw, venue, *_ = make_gateway()
    assert _ok(gw, intent(cid="dup"))
    assert _failed(gw, intent(cid="dup")) == ("duplicate_client_order_id",)
    assert len(venue.sent) == 1


def test_every_decision_audited_with_limit_values():
    gw, venue, audit, _ = make_gateway()
    gw.submit(intent())
    gw.submit(intent(qty=51))
    gw.check(intent())
    decs = [p for k, p in audit.records if k in ("risk_decision", "risk_check")]
    assert len(decs) == 3
    for p in decs:
        assert p["limits_version"] == gw.limits.version and p["limits_hash"] == gw.limits.config_hash
        names = {c["name"] for c in p["checks"]}
        assert {"max_order_qty", "max_notional", "price_collar", "position_limit", "rate_limit", "capital", "daily_loss"} <= names
        assert all(c["limit"] is not None for c in p["checks"])
    q = next(c for c in decs[1]["checks"] if c["name"] == "max_order_qty")
    assert q == {"name": "max_order_qty", "passed": False, "value": 51.0, "limit": 50.0, "detail": ""}
    assert len(venue.sent) == 1  # check() never routes


def test_cancel_all_cancels_every_open_order():
    gw, venue, audit, _ = make_gateway()
    ids: list[str] = []
    for _ in range(5):
        o = intent()
        assert _ok(gw, o)
        ids.append(o.client_order_id)
    assert sorted(gw.cancel_all("test")) == sorted(ids)
    assert sorted(venue.cancelled) == sorted(ids)
    assert ("cancel_all" in audit.kinds())


def test_resolve_instrument_key_matches_costmodel():
    from src.backtest.costs import CostModel

    m = CostModel.from_yaml()
    import yaml

    cfg = yaml.safe_load((REPO / "configs" / "costs.yaml").read_text())
    for s in ("ES", "ES.c.0", "VX", "VX.F.2025-07-16", "VX_c0"):
        assert cfg["instruments"][resolve_instrument_key(s, cfg)] is not None
        assert m.instrument_cfg(s) == cfg["instruments"][resolve_instrument_key(s, cfg)]
    assert resolve_instrument_key("NQ", cfg) is None


# ---------------------------------------------------------------------------------- architecture
VENUE_METHODS = {"submit_new_order", "cancel_order", "replace_order"}


def _src_files():
    return sorted((REPO / "src").rglob("*.py"))


def test_architecture_no_send_path_bypasses_gateway():
    """Static: the venue's send/cancel/replace methods are called ONLY inside RiskGateway.submit / cancel_all /
    replace (the per-order ``cancel`` narrows ``cancel_all``), and nothing outside risk_gateway.py touches the
    private venue attribute."""
    calls = []
    for f in _src_files():
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and "__venue" in node.attr and f.name != "risk_gateway.py":
                calls.append((f.name, "private venue access"))
            if isinstance(node, ast.Name) and "__venue" in node.id:
                calls.append((f.name, "private venue name"))
        # map each call to its enclosing function
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(fn):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in VENUE_METHODS:
                    calls.append((f.name, fn.name, node.func.attr, ast.unparse(node.func.value)))
    allowed = {
        ("risk_gateway.py", "submit", "submit_new_order", "self.__venue"),
        ("risk_gateway.py", "cancel_all", "cancel_order", "self.__venue"),
        ("risk_gateway.py", "replace", "replace_order", "self.__venue"),
    }
    # SimVenue defines the methods but does not call them; a call anywhere else is a bypass
    assert set(calls) == allowed, calls


def test_architecture_submit_routes_only_after_accept():
    """Static: inside submit, the venue call is reached only after `if not dec.accepted: return`."""
    src = (REPO / "src" / "oms" / "risk_gateway.py").read_text()
    body = src.split("def submit(self, intent: OrderIntent)")[1].split("\n    def ")[0]
    assert body.index("if not dec.accepted:") < body.index("return dec") < body.index("submit_new_order")


def test_architecture_exec_algos_use_gateway_submit():
    tree = ast.parse((REPO / "src" / "oms" / "exec_algos.py").read_text())
    attrs = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert "submit" in attrs and not (attrs & VENUE_METHODS)


def test_architecture_venue_not_reachable_by_public_attribute():
    gw, venue, *_ = make_gateway()
    public = {k: v for k, v in vars(gw).items() if not k.startswith("_RiskGateway__")}
    assert all(v is not venue for v in public.values())


@settings(max_examples=300, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["ES", "VX", "NQ", "ES.c.0"]),
            st.sampled_from(["BUY", "SELL", "HOLD"]),
            st.one_of(st.integers(-5, 120), st.floats(allow_nan=True, allow_infinity=True)),
            st.sampled_from(["LIMIT", "MARKET"]),
            st.one_of(st.none(), st.floats(min_value=-10, max_value=6000)),
            st.floats(min_value=0, max_value=0.2),
            st.floats(min_value=-400_000, max_value=10_000),
        ),
        max_size=40,
    )
)
def test_runtime_every_routed_order_was_accepted(orders):
    """Runtime spy: what reaches the venue == exactly the accepted decisions, in order."""
    clock = FakeClock()
    gw, venue, audit, _ = make_gateway(clock=clock)
    gw.set_reference_price("ES.c.0", 4000.0)
    accepted = []
    for i, (inst, side, qty, ot, px, dt, pnl) in enumerate(orders):
        clock.advance(dt)
        gw.set_daily_pnl(pnl)
        px = None if ot == "MARKET" else px
        d = gw.submit(OrderIntent(f"f{i}", inst, side, qty, ot, px))
        if d.accepted:
            accepted.append(f"f{i}")
    assert [o.client_order_id for o in venue.sent] == accepted
    routed = [p["client_order_id"] for k, p in audit.records if k == "order_routed"]
    ok = [p["client_order_id"] for k, p in audit.records if k == "risk_decision" and p["accepted"]]
    assert routed == ok == accepted


def test_simvenue_records():
    v = SimVenue()
    v.submit_new_order(OrderIntent("a", "ES", "BUY", 1))
    v.cancel_order("a")
    assert v.sent[0].client_order_id == "a" and v.cancelled == ["a"]


def test_decision_check_lookup():
    gw, *_ = make_gateway()
    d = gw.check(intent())
    assert d.check("daily_loss").passed
    with pytest.raises(KeyError):
        d.check("no_such_check")
