"""INFRA-C-000005, wired half: per-order cancel / replace through ONE object graph (facade -> gateway -> bridge ->
core book -> exchange), every sim answer mode including the fill-after-request races, the exposure re-price after
a replace, the C4 invariants as property tests (Σ fills = Δ position, no exposure leak, hash-chain continuity),
and the AST wiring rule: the facade may call the gateway's cancel / replace but never the venue, the bridge, the
link or the core command API directly."""
from __future__ import annotations

import ast
import textwrap
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.oms.audit import AuditLog
from src.oms.replay import CANCEL_MODES, RecoveryPending, rebuild_order, replay_records
from src.oms.risk_gateway import OrderIntent, RiskLimits
from src.oms.state_machine import Applied
from src.oms.types import ExecType, OrdStatus
from src.oms.wiring import SimExchangeLink, WiredOms
from tests.fixtures.oms_safety.helpers import FakeClock
from tests.test_oms_core_props import assert_applied_is_legal
from tests.test_oms_wiring_session import I, kinds, ticket

REPO = Path(__file__).resolve().parents[1]
WIRING = REPO / "src" / "oms" / "wiring.py"
D = Decimal
S = OrdStatus
PROPS = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow], derandomize=True)


def _counter():
    n = [0]

    def tick() -> int:
        n[0] += 1
        return n[0]
    return tick


def build(cancel_mode: str = "immediate", replace_mode: str = "immediate", *, link: SimExchangeLink | None = None
          ) -> tuple[WiredOms, SimExchangeLink, FakeClock]:
    link = link or SimExchangeLink(cancel_mode=lambda _c: cancel_mode, replace_mode=lambda _c: replace_mode)
    clock = FakeClock()
    w = WiredOms.build(AuditLog(clock=_counter()), RiskLimits.from_yaml(), link, clock=clock)
    w.gateway.set_reference_price("ES", 4000.0)
    w.gateway.set_reference_price("VX", 20.0)
    w.enable_trading(ticket(w))
    return w, link, clock


def check_graph(w: WiredOms, link: SimExchangeLink) -> None:
    """The C4 invariants on the wired graph once every venue message was delivered."""
    v = link.venue
    assert w.snapshot() == v.truth()                                         # book + keeper == exchange
    for inst in set(w.oms.positions.positions()) | set(w.gateway.positions):
        assert w.gateway.positions.get(inst, 0.0) == float(w.oms.positions.position(inst))  # Σ fills = Δ position
    working = {r: float(s.leaves_qty) for r, s in w.oms.book.states().items() if not s.is_terminal}
    assert w.gateway.open_orders == working                                  # no exposure leak, no forgotten order
    assert w.gateway.pending_requests == {}                                  # every request was answered
    for r, s in w.oms.book.states().items():
        if not s.is_terminal and s.limit_price is not None:
            assert w.gateway._open[r].price == float(s.limit_price)          # exposure priced at the live limit
    assert w.audit.verify().ok                                               # one chain, intact
    for r in w.oms.book.states():
        assert rebuild_order(w.audit.records(), r) == w.state(r)


# ------------------------------------------------------------------------------------ golden: every mode
@pytest.mark.parametrize("replace_mode", CANCEL_MODES)
@pytest.mark.parametrize("cancel_mode", CANCEL_MODES)
def test_replace_then_cancel_every_mode(cancel_mode: str, replace_mode: str) -> None:
    w, link, clock = build(cancel_mode, replace_mode)
    assert w.submit(I("a", "BUY", 10)).accepted
    w.pump()
    clock.advance(1)
    d = w.replace("a", new_qty=12, new_limit=4001.0)
    assert d.accepted and w.gateway.pending_requests == {"a": "replace"}
    assert w.gateway.exposure("ES", "BUY") == 12.0                           # max(old 10, new 12) while pending
    # INFRA-C-000006: the pending flag is journaled (``pending_state``) before the request leaves
    assert [r.kind for r in w.audit.records()][-4:] == ["risk_decision", "pending_state", "replace_request", "order_replace_routed"]
    assert link.replaces == [("a", "a.r1", 12, D("4001.0"))]
    n = w.pump()
    assert n >= 1
    st = w.state("a")
    expect = {"immediate": (S.NEW, 12, 0), "pending": (S.NEW, 12, 0), "reject": (S.NEW, 10, 0),
              "late_partial_fill": (S.PARTIALLY_FILLED, 12, 5), "late_full_fill": (S.FILLED, 10, 10)}[replace_mode]
    assert (st.ord_status, st.order_qty, st.cum_qty) == expect
    assert st.cl_ord_id == ("a.r1" if st.order_qty == 12 else "a")
    check_graph(w, link)
    if st.is_terminal:
        return
    assert w.gateway._open["a"].price == float(st.limit_price)             # re-priced after Replaced, unchanged after 35=9
    clock.advance(1)
    d = w.cancel("a.r1" if st.cl_ord_id == "a.r1" else "a")                 # any id of the chain
    assert d.accepted and w.gateway.pending_requests == {"a": "cancel"} and link.cancels[-1] == st.cl_ord_id
    w.pump()
    st2 = w.state("a")
    if cancel_mode == "reject":
        assert st2.ord_status is st.ord_status and w.gateway.open_orders == {"a": float(st.leaves_qty)}
    elif cancel_mode == "late_full_fill":
        assert st2.ord_status is S.FILLED and w.gateway.open_orders == {}
    else:
        assert st2.ord_status is S.CANCELED and w.gateway.open_orders == {}
        if cancel_mode == "late_partial_fill":
            assert st2.cum_qty > st.cum_qty                                  # the race: filled some, then Canceled
    check_graph(w, link)
    assert {"cancel_request", "cancel_sent", "pending_resolved", "gateway_sync"} <= set(kinds(w))


def test_exposure_reprice_after_replace_is_what_the_next_order_sees() -> None:
    """Backlog item 2: after an accepted replace the capital / position checks use the replaced size and price."""
    w, link, clock = build()
    assert w.submit(I("a", "BUY", 10, px=4000.0)).accepted
    w.pump()
    clock.advance(1)
    assert w.replace("a", new_qty=4, new_limit=4100.0).accepted
    assert w.gateway.exposure("ES", "BUY") == 10.0                           # still the old size until the venue answers
    w.pump()
    assert w.state("a").order_qty == 4 and w.state("a").limit_price == D("4100.0")
    clock.advance(1)
    d = w.submit(I("b", "BUY", 1))
    assert d.accepted and d.check("position_limit").value == 4 + 1
    assert d.check("capital").value == (4 * 4100.0 + 1 * 4000.0) * 50
    upd = [r.payload for r in w.audit.records() if r.kind == "open_order_updated"][-1]
    assert (upd["qty"], upd["price"], upd["prev_qty"], upd["prev_price"]) == (4.0, 4100.0, 10.0, 4000.0)


def test_replace_is_refused_like_a_new_order_when_limits_bind() -> None:
    w, link, clock = build()
    assert w.submit(I("a", "BUY", 10)).accepted
    w.pump()
    clock.advance(1)
    d = w.replace("a", new_qty=51)
    assert not d.accepted and d.failed == ("max_order_qty",)
    assert link.replaces == [] and "replace_request" not in kinds(w)
    assert w.state("a").order_qty == 10 and w.gateway.pending_requests == {}
    rd = [r.payload for r in w.audit.records() if r.kind == "risk_decision"][-1]
    assert rd["action"] == "replace" and rd["cl_ord_id"] == "a" and rd["limit_value"] == 50.0 and rd["observed"] == 51.0
    assert w.audit.verify().ok and any(r.kind == "risk_decision" and r.payload["action"] == "replace" for r in w.audit.reconstruct("a"))


class DelayedLink(SimExchangeLink):
    """A link whose new orders sit on the wire until ``flush()``: the exchange has not acknowledged them yet."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.wire = []

    def send_new(self, order):
        self.wire.append(order)

    def flush(self):
        for o in self.wire:
            super().send_new(o)
        self.wire.clear()


def test_cancel_before_the_ack_is_queued_at_the_venue_and_answered_after_it() -> None:
    link = DelayedLink(cancel_mode=lambda _c: "pending")
    w, link, clock = build(link=link)
    assert w.submit(I("a")).accepted and link.venue.sent == []              # PendingNew: the ack is still on the wire
    d = w.cancel("a")
    assert d.accepted and link.cancels == ["a"] and link.venue.sent == [] and w.gateway.pending_requests == {"a": "cancel"}
    assert link.venue._queued == {"a": ("request_cancel", ("pending",))}
    link.flush()                                                             # the exchange sees the order: New, then the queued cancel
    assert [m.exec_type for m in link.venue.sent] == [ExecType.NEW, ExecType.PENDING_CANCEL, ExecType.CANCELED]
    w.pump()
    assert w.state("a").ord_status is S.CANCELED and w.gateway.open_orders == {} and w.gateway.pending_requests == {}
    check_graph(w, link)
    # a queued request on an order the exchange then rejects is dropped (nothing to cancel) and listed
    link2 = DelayedLink(reject=lambda o: True)
    w2, link2, _ = build(link=link2)
    assert w2.submit(I("r")).accepted and w2.replace("r", new_qty=2).accepted
    link2.flush()
    w2.pump()
    assert w2.state("r").ord_status is S.REJECTED and link2.venue.refused == [("r", "queued_request", "order rejected")]
    check_graph(w2, link2)


def test_cancel_and_replace_refusals_never_reach_book_or_venue() -> None:
    w, link, clock = build()
    assert not w.cancel("ghost").accepted and not w.replace("ghost", new_qty=1).accepted
    assert w.submit(I("a")).accepted
    w.pump()
    clock.advance(1)
    assert w.replace("a", new_qty=11).accepted
    d = w.replace("a", new_qty=12)                                           # second request while one is pending
    assert not d.accepted and d.failed == ("no_request_pending",) and len(link.replaces) == 1
    assert kinds(w).count("replace_request") == 1
    w.pump()
    link.venue.fill("a.r1", 11, D("4000"))
    w.pump()
    assert w.state("a").ord_status is S.FILLED
    assert not w.cancel("a").accepted                                        # done: not an open order any more
    assert link.cancels == []
    check_graph(w, link)


def test_recovery_pending_rolls_back_the_gateway_and_sends_nothing() -> None:
    w, link, clock = build()
    assert w.submit(I("a")).accepted
    w.pump()
    w.oms.mark_unknown("link lost")
    clock.advance(1)
    with pytest.raises(RecoveryPending):
        w.replace("a", new_qty=11)
    assert link.replaces == [] and w.gateway.pending_requests == {} and w.audit.records()[-1].kind == "replace_not_sent"
    with pytest.raises(RecoveryPending):
        w.cancel("a")
    assert link.cancels == [] and w.gateway.pending_requests == {} and w.audit.records()[-1].kind == "cancel_not_sent"
    assert w.audit.verify().ok


def test_restart_keeps_replaced_size_and_price_in_the_gateway_view() -> None:
    log = AuditLog(clock=_counter())
    link = SimExchangeLink()
    clock = FakeClock()
    w = WiredOms.build(log, RiskLimits.from_yaml(), link, clock=clock)
    w.gateway.set_reference_price("ES", 4000.0)
    w.enable_trading(ticket(w))
    assert w.submit(I("a", "BUY", 10)).accepted
    w.pump()
    clock.advance(1)
    assert w.replace("a", new_qty=6, new_limit=4050.0).accepted
    w.pump()
    w2 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices={"ES": 4000.0})
    assert w2.gateway.open_orders == {"a": 6.0} and w2.gateway._open["a"].price == 4050.0 and w2.gateway._open["a"].intent.qty == 6.0
    assert replay_records(log.records()).snapshot() == w.snapshot() == w2.snapshot()
    assert rebuild_order(log.records(), "a") == rebuild_order(log.records(), "a.r1") == w2.state("a")


# ------------------------------------------------------------------------------------ property: C4 invariants
_ops = st.lists(st.tuples(st.sampled_from(["submit", "cancel", "replace", "fill", "bust", "pump"]), st.integers(0, 1 << 16),
                          st.sampled_from(CANCEL_MODES)), min_size=1, max_size=30)


@PROPS
@given(_ops)
def test_c4_invariants_hold_under_random_cancel_replace_activity(ops) -> None:
    modes: dict[str, str] = {}
    link = SimExchangeLink(cancel_mode=lambda c: modes.get(c, "immediate"), replace_mode=lambda c: modes.get(c, "immediate"))
    w, link, clock = build(link=link)
    v = link.venue
    roots: list[str] = []
    for k, (op, x, mode) in enumerate(ops):
        clock.advance(0.2)
        if op == "submit" or not roots:
            cid = f"o{k}"
            side = "BUY" if x % 3 else "SELL"
            d = w.submit(OrderIntent(cid, "ES", side, 1 + x % 20, "LIMIT", 4000.0 + (x % 7 - 3) * 0.25))
            if d.accepted:
                roots.append(cid)
            continue
        root = roots[x % len(roots)]
        modes[root] = mode
        modes[w.state(root).cl_ord_id] = mode
        if op == "cancel":
            w.cancel(root)
        elif op == "replace":
            st_ = w.state(root)
            w.replace(root, new_qty=st_.cum_qty + 1 + x % 10, new_limit=float(st_.limit_price) + (x % 5 - 2) * 0.25)
        elif op == "fill" and v.knows(root) and not v.o(root).done and v.o(root).status is not S.PENDING_NEW:
            o = v.o(root)
            v.fill(o.cl, 1 + x % (o.qty - o.cum), D("4000.5"))
        elif op == "bust" and v.knows(root) and v.o(root).fills:
            o = v.o(root)
            v.bust(o.cl, sorted(o.fills)[x % len(o.fills)])
        elif op == "pump":
            w.pump()
        # between pumps the gateway never counts less than the book's working quantity for an order it holds
        for r, s in w.oms.book.states().items():
            if not s.is_terminal and r in w.gateway._open:
                assert w.gateway._open[r].working()[0] >= 0
    # deliver everything, then every applied report is a legal edge and the whole graph agrees
    for m in v.sent[w.received_seq:]:
        r = w.on_report(m)
        assert isinstance(r, Applied), r
        assert_applied_is_legal(r)
    w.received_seq = len(v.sent)
    check_graph(w, link)
    assert sum(w.oms.positions.positions().values()) == sum(v.truth().positions.values())


# ------------------------------------------------------------------------------------ the AST wiring rule
#: What the facade (``WiredOms``) may call on the gateway; everything that routes an order lives behind these.
GATEWAY_ENTRY = {"submit", "cancel", "replace", "cancel_all"}
#: Calls the facade must NEVER make: the venue adapter methods, the link, the bridge, the core command API.
FORBIDDEN_CALLS = {"submit_new_order", "cancel_order", "replace_order", "send_new", "send_cancel", "send_replace",
                   "request_cancel", "request_replace", "accept", "reject", "fill", "cancel", "replace", "pending_cancel",
                   "pending_replace", "reject_cancel", "expire", "restate", "bust", "correct"}
#: Receivers the facade may not route through (``self.gateway`` is the only allowed order path).
FORBIDDEN_RECEIVERS = {"bridge", "link", "venue", "oms", "_RiskGateway__venue"}


def wiring_rule_violations(source: str) -> list[str]:
    """The rule, as code: inside class ``WiredOms`` no call may (a) be one of the venue / link / bridge / core
    command methods unless its receiver is ``self.gateway`` (then only ``submit`` / ``cancel`` / ``replace`` /
    ``cancel_all``), (b) have the bridge, the link, a venue or the core ``oms`` as receiver when it is a routing
    verb, or (c) touch the gateway's private venue. Outside the class, ``submit_new_order`` / ``cancel_order`` /
    ``replace_order`` may be DEFINED (the bridge) but never called."""
    tree = ast.parse(source)
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"submit_new_order", "cancel_order", "replace_order"}:
                out.append(f"{node.lineno}: venue method {node.func.attr} called")
        if isinstance(node, ast.Attribute) and node.attr == "_RiskGateway__venue":
            out.append(f"{node.lineno}: private venue reached")
    facade = next((n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == "WiredOms"), None)
    if facade is None:
        return out
    for node in ast.walk(facade):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        name, recv = node.func.attr, node.func.value
        chain = ast.unparse(recv)
        receiver_tail = chain.split(".")[-1]
        if chain == "self.gateway":
            if name in FORBIDDEN_CALLS and name not in GATEWAY_ENTRY:
                out.append(f"{node.lineno}: WiredOms calls gateway.{name}")
            continue
        if name in FORBIDDEN_CALLS and (receiver_tail in FORBIDDEN_RECEIVERS or chain.startswith("self.") or chain == "venue"):
            out.append(f"{node.lineno}: WiredOms calls {chain}.{name} directly")
    return out


def test_wiring_obeys_the_rule() -> None:
    assert wiring_rule_violations(WIRING.read_text()) == []


@pytest.mark.parametrize("snippet,expect", [
    ("self.bridge.cancel_order(cid)", "venue method cancel_order called"),
    ("self.bridge.replace_order(cid, n, q, p)", "venue method replace_order called"),
    ("self.bridge.submit_new_order(intent)", "venue method submit_new_order called"),
    ("self.link.send_cancel(cid)", "WiredOms calls self.link.send_cancel directly"),
    ("self.link.send_replace(cid, n, q, p)", "WiredOms calls self.link.send_replace directly"),
    ("self.oms.request_cancel(cid)", "WiredOms calls self.oms.request_cancel directly"),
    ("self.oms.request_replace(cid, n, q, p)", "WiredOms calls self.oms.request_replace directly"),
    ("self.link.venue.cancel(cid)", "WiredOms calls self.link.venue.cancel directly"),
    ("self.gateway._RiskGateway__venue.cancel_order(cid)", "private venue reached"),
    ("self.gateway.on_fill(cid, 1, 1.0)", None),           # a non-routing gateway call is fine
    ("self.gateway.cancel(cid)", None),                     # the allowed per-order path
    ("self.gateway.replace(cid, new_qty=q)", None),
])
def test_rule_rejects_direct_calls_from_the_facade(snippet: str, expect: str | None) -> None:
    src = textwrap.dedent(f"""
        class OmsVenueBridge:
            def cancel_order(self, cid): pass
            def replace_order(self, cid, n, q, p): pass
            def submit_new_order(self, intent): pass
        class WiredOms:
            def hack(self, cid, n=None, q=None, p=None, intent=None):
                {snippet}
    """)
    hits = wiring_rule_violations(src)
    if expect is None:
        assert hits == []
    else:
        assert any(expect in h for h in hits), hits


def test_rule_allows_the_bridge_to_define_but_not_call() -> None:
    src = "class OmsVenueBridge:\n    def cancel_order(self, cid):\n        self.oms.request_cancel(cid)\n"
    assert wiring_rule_violations(src) == []   # the bridge is the venue adapter: it may talk to the core and the link
    src2 = "def helper(b):\n    b.cancel_order('x')\n"
    assert wiring_rule_violations(src2) == ["2: venue method cancel_order called"]


def test_facade_public_surface_routes_only_through_the_gateway() -> None:
    tree = ast.parse(WIRING.read_text())
    facade = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == "WiredOms")
    for fn in (n for n in facade.body if isinstance(n, ast.FunctionDef) and n.name in ("submit", "cancel", "replace", "cancel_all")):
        calls = {ast.unparse(c.func) for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)}
        routing = {c for c in calls if c.split(".")[-1] in ("submit", "cancel", "replace", "cancel_all")}
        assert routing == {f"self.gateway.{fn.name}"}, (fn.name, calls)


def test_sim_link_modes_are_per_order_and_default_immediate() -> None:
    link = SimExchangeLink(cancel_mode=lambda c: "pending" if c == "slow" else "immediate")
    w, link, clock = build(link=link)
    assert w.submit(I("slow")).accepted and w.submit(I("fast")).accepted
    w.pump()
    w.cancel("slow"); w.cancel("fast")
    types = [m.exec_type for m in link.venue.sent[2:]]
    assert types == [ExecType.PENDING_CANCEL, ExecType.CANCELED, ExecType.CANCELED]
    w.pump()
    check_graph(w, link)
