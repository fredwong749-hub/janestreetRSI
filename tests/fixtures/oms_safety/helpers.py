"""Shared helpers for tests/test_oms_safety_*.py (imported as tests.fixtures.oms_safety.helpers)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.oms.deploy_gate import Approval, DeployGate, DeployManifest, NodeReport
from src.oms.risk_gateway import DEFAULT_RISK_PATH, InMemoryAudit, OrderIntent, RiskGateway, RiskLimits, SimVenue

FIXTURES = Path(__file__).resolve().parent


class FakeClock:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def risk_cfg() -> dict[str, Any]:
    return yaml.safe_load(Path(DEFAULT_RISK_PATH).read_text())


def limits(**overrides: Any) -> RiskLimits:
    cfg = risk_cfg()
    for k, v in overrides.items():
        cfg[k] = v
    return RiskLimits.from_dict(cfg)


def ticket() -> Any:
    m = DeployManifest(build_id="t", files={}, nodes=("n1",), approvals=(Approval("alice", "deployer"), Approval("bob", "reviewer")))
    d = DeployGate().authorize(m, [NodeReport("n1", "t", {}, {})])
    assert d.ok, d.problems
    return d.ticket


def make_gateway(lim: RiskLimits | None = None, *, enabled: bool = True, refs: bool = True, **kw: Any):
    venue = SimVenue()
    audit = InMemoryAudit()
    clock = kw.pop("clock", FakeClock())
    gw = RiskGateway(lim or limits(), venue, audit_append=audit, clock=clock, **kw)
    if refs:
        gw.set_reference_price("ES", 4000.0)
        gw.set_reference_price("VX", 20.0)
    if enabled:
        gw.enable_trading(ticket())
    return gw, venue, audit, clock


_n = [0]


def intent(instrument: str = "ES", side: str = "BUY", qty: float = 1, ord_type: str = "LIMIT", px: float | None = 4000.0, cid: str | None = None) -> OrderIntent:
    _n[0] += 1
    if ord_type == "MARKET" and px == 4000.0:
        px = None
    return OrderIntent(cid or f"o{_n[0]}", instrument, side, qty, ord_type, px, 0.0)
