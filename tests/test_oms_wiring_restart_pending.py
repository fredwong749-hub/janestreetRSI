"""INFRA-C-000006 (b): the gateway's pending cancel / replace flag survives a restart.

The gateway writes a ``pending_state`` record to the one hash-chained audit log on every change of the flag
(set before the request leaves, rollback, resolve, restore); ``WiredOms.restore`` replays the journal
(``wiring.pending_from_log``) and puts the flag back with ``RiskGateway.restore_pending``.

Scenario shape: submit, ack delivered, then a cancel (or a replace) request is sent and the process is KILLED
after the request and before the answer was delivered. Two timings: the venue answered while the OMS was down
(the answer arrives in the recovery gap fill) or the request was still on the wire (the answer arrives after
recovery, through ``pump``). Every venue answer mode is covered. After the restart: the flag is back, exposure
is what it was before the kill, a second request is refused locally (no duplicate cancel / replace is sent),
and once the answer is in it is applied exactly once, the flag clears once, and the graph is consistent.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from src.oms.audit import AuditLog
from src.oms.replay import CANCEL_MODES
from src.oms.risk_gateway import RiskLimits
from src.oms.state_machine import Duplicate
from src.oms.types import ExecType, ExecutionReport, OrderCancelReject, message_from_dict
from src.oms.wiring import SimExchangeLink, WiredOms, pending_from_log
from tests.fixtures.oms_safety.helpers import FakeClock
from tests.test_oms_wiring_cancel_replace import _counter, check_graph
from tests.test_oms_wiring_session import I, ticket

D = Decimal
REF = {"ES": 4000.0, "VX": 20.0}
ANSWERS = (ExecType.CANCELED, ExecType.REPLACED)


class HoldLink(SimExchangeLink):
    """Cancels / replaces stay on the wire until :meth:`release` (the venue has not seen them yet)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.wire: list[tuple] = []

    def send_cancel(self, cl_ord_id):
        self.cancels.append(cl_ord_id)
        self.wire.append(("cancel", cl_ord_id))

    def send_replace(self, cl_ord_id, new_cl_ord_id, qty, price):
        self.replaces.append((cl_ord_id, new_cl_ord_id, qty, price))
        self.wire.append(("replace", cl_ord_id, new_cl_ord_id, qty, price))

    def release(self) -> None:
        for req in self.wire:
            if req[0] == "cancel":
                self.venue.request_cancel(req[1], self.cancel_mode(req[1]))
            else:
                self.venue.request_replace(*req[1:], self.replace_mode(req[1]))
        self.wire.clear()


def _start(link: SimExchangeLink) -> tuple[WiredOms, AuditLog, FakeClock]:
    log, clock = AuditLog(clock=_counter()), FakeClock()
    w = WiredOms.build(log, RiskLimits.from_yaml(), link, clock=clock)
    for k, v in REF.items():
        w.gateway.set_reference_price(k, v)
    w.enable_trading(ticket(w))
    assert w.submit(I("a", "BUY", 10)).accepted
    w.pump()
    clock.advance(1)
    return w, log, clock


def _answers_applied(log: AuditLog) -> list[str]:
    """Every APPLIED request answer in the whole log (both process lives)."""
    out = []
    for r in log.records():
        if r.kind == "report" and r.payload["outcome"] == "applied":
            m = message_from_dict(r.payload["message"])
            if isinstance(m, OrderCancelReject) or (isinstance(m, ExecutionReport) and m.exec_type in ANSWERS):
                out.append(m.exec_id if isinstance(m, ExecutionReport) else f"35=9:{m.cl_ord_id}")
    return out


def _resolved(log: AuditLog) -> list[dict]:
    return [r.payload for r in log.records() if r.kind == "pending_resolved"]


@pytest.mark.parametrize("mode", CANCEL_MODES)
@pytest.mark.parametrize("timing", ["answered_while_down", "answered_after_recovery"])
def test_restart_with_pending_cancel(timing: str, mode: str) -> None:
    link = (SimExchangeLink if timing == "answered_while_down" else HoldLink)(cancel_mode=lambda _c: mode)
    w, log, clock = _start(link)
    assert w.cancel("a").accepted and w.gateway.pending_requests == {"a": "cancel"} and link.cancels == ["a"]
    assert log.records()[-1].kind == "cancel_sent"
    # ---- KILL: the answer (if any) sits in venue.sent, undelivered; the old graph is gone
    del w
    w2 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices=REF)
    assert w2.gateway.pending_requests == {"a": "cancel"}                       # restored from the journal
    assert w2.gateway.exposure("ES", "BUY") == 10.0
    d = w2.cancel("a")                                                          # a second cancel is refused locally
    assert not d.accepted and d.failed == ("no_cancel_pending",) and link.cancels == ["a"]
    rep = w2.recover()
    assert not rep.unresolved
    if timing == "answered_after_recovery":
        assert w2.gateway.pending_requests == {"a": "cancel"}                   # still waiting: nothing answered yet
        link.release()
        w2.pump()
    # ---- the answer was applied once, the flag cleared once, nothing was sent twice
    assert len(_answers_applied(log)) == 1 and link.cancels == ["a"]
    assert [p["request"] for p in _resolved(log)] == ["cancel"]
    assert w2.gateway.pending_requests == {}
    st = w2.state("a")
    assert w2.gateway.open_orders == ({"a": 10.0} if mode == "reject" else {})   # 35=9: the order keeps working
    assert w2.gateway.exposure("ES", "BUY") == (0.0 if st.is_terminal else float(st.leaves_qty))
    check_graph(w2, link)
    # replaying the answer (resend, PossDup) changes nothing and resolves nothing
    for m in link.venue.sent:
        if isinstance(m, OrderCancelReject) or m.exec_type in ANSWERS:
            assert isinstance(w2.on_report(m), Duplicate)
    assert w2.gateway.resolve_pending("a", "again") is False and len(_resolved(log)) == 1
    # a second restart finds nothing pending
    w3 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices=REF)
    assert w3.gateway.pending_requests == {} and w3.gateway.open_orders == w2.gateway.open_orders


@pytest.mark.parametrize("mode", CANCEL_MODES)
@pytest.mark.parametrize("timing", ["answered_while_down", "answered_after_recovery"])
def test_restart_with_pending_replace(timing: str, mode: str) -> None:
    link = (SimExchangeLink if timing == "answered_while_down" else HoldLink)(replace_mode=lambda _c: mode)
    w, log, clock = _start(link)
    assert w.replace("a", new_qty=12, new_limit=4001.0).accepted
    pre = (w.gateway.pending_requests, w.gateway.exposure("ES", "BUY"), w.gateway._capital_in_use())
    assert pre[:2] == ({"a": "replace"}, 12.0)                                  # max(old 10, new 12) while pending
    del w                                                                       # ---- KILL
    w2 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices=REF)
    assert (w2.gateway.pending_requests, w2.gateway.exposure("ES", "BUY"), w2.gateway._capital_in_use()) == pre
    assert w2.gateway._open["a"].pending_replace == ("a.r1", 12.0, 4001.0)
    w2.enable_trading(ticket(w2))
    d = w2.replace("a", new_qty=11)                                             # refused locally, nothing sent
    assert not d.accepted and d.failed == ("no_request_pending",) and len(link.replaces) == 1
    d = w2.cancel("a")      # a cancel of an order whose REPLACE is pending is allowed (as before the restart)
    assert d.accepted and link.cancels == ["a"] and w2.gateway.pending_requests == {"a": "cancel"}
    rep = w2.recover()
    assert not rep.unresolved
    if timing == "answered_after_recovery":
        link.release()
    w2.pump()
    assert link.replaces == [("a", "a.r1", 12, D("4001.0"))] and link.cancels == ["a"]
    assert w2.gateway.pending_requests == {} and len(_resolved(log)) >= 1
    check_graph(w2, link)
    w3 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices=REF)
    assert w3.gateway.pending_requests == {} and w3.gateway.open_orders == w2.gateway.open_orders


@pytest.mark.parametrize("mode", CANCEL_MODES)
@pytest.mark.parametrize("timing", ["answered_while_down", "answered_after_recovery"])
def test_restart_with_pending_replace_answer_applied_once_exposure_repriced(timing: str, mode: str) -> None:
    """Replace only (no cancel after the restart): the answer is applied once and the exposure follows it."""
    link = (SimExchangeLink if timing == "answered_while_down" else HoldLink)(replace_mode=lambda _c: mode)
    w, log, clock = _start(link)
    assert w.replace("a", new_qty=12, new_limit=4001.0).accepted
    del w                                                                       # ---- KILL
    w2 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices=REF)
    assert w2.gateway.pending_requests == {"a": "replace"} and w2.gateway.exposure("ES", "BUY") == 12.0
    w2.recover()
    if timing == "answered_after_recovery":
        assert w2.gateway.pending_requests == {"a": "replace"}
        link.release()
        w2.pump()
    assert len(_answers_applied(log)) == 1 and [p["request"] for p in _resolved(log)] == ["replace"]
    assert len(link.replaces) == 1 and link.cancels == []
    st = w2.state("a")
    expect = {"immediate": (12, 0), "pending": (12, 0), "reject": (10, 0), "late_partial_fill": (12, 5),
              "late_full_fill": (10, 10)}[mode]
    assert (st.order_qty, st.cum_qty) == expect
    assert w2.gateway.exposure("ES", "BUY") == (0.0 if st.is_terminal else float(st.leaves_qty))
    if not st.is_terminal:
        assert w2.gateway._open["a"].price == float(st.limit_price)             # 4001 after Replaced, 4000 after 35=9
    check_graph(w2, link)


def test_kill_switch_cancel_over_a_pending_replace_restores_both_flags() -> None:
    link = HoldLink()
    w, log, clock = _start(link)
    assert w.replace("a", new_qty=12, new_limit=4001.0).accepted
    assert w.cancel_all("kill drill") == ["a"]
    o = w.gateway._open["a"]
    flags = (o.pending_cancel, o.pending_replace)
    assert flags == (True, ("a.r1", 12.0, 4001.0))
    del w
    w2 = WiredOms.restore(log, RiskLimits.from_yaml(), link, clock=clock, ref_prices=REF)
    o2 = w2.gateway._open["a"]
    assert (o2.pending_cancel, o2.pending_replace) == flags and w2.gateway.exposure("ES", "BUY") == 12.0
    w2.recover()
    link.release()
    w2.pump()
    assert w2.gateway.pending_requests == {} and link.cancels == ["a"]
    check_graph(w2, link)


def test_journal_replay_rules() -> None:
    """``pending_from_log``: the last ``pending_state`` wins; an applied answer clears even when the gateway's
    clearing record is missing (crash between the core's report record and the gateway's record);
    ``restore_pending`` is idempotent and skips orders that are not open."""
    link = HoldLink()
    w, log, clock = _start(link)
    assert w.cancel("a").accepted
    assert pending_from_log(log.records(), w.root_of) == {"a": (True, None)}
    link.release()
    w.pump()
    recs = log.records()
    assert pending_from_log(recs, w.root_of) == {}
    clear = [r for r in recs if r.kind == "pending_state" and not r.payload["pending_cancel"]]
    assert len(clear) == 1
    assert pending_from_log([r for r in recs if r is not clear[0]], w.root_of) == {}   # the answer alone clears it
    # restore_pending: open order -> set once (journaled), then no-op; unknown order -> skipped
    w2, log2, _ = _start(HoldLink())
    n = len(log2.records())
    assert w2.gateway.restore_pending("a", True, None) is True
    assert w2.gateway.restore_pending("a", True, None) is False
    assert [r.kind for r in log2.records()[n:]] == ["pending_state"]
    assert w2.gateway.restore_pending("ghost", True, None) is False and log2.records()[-1].kind == "pending_restore_skipped"
    assert log.verify().ok and log2.verify().ok


def test_a_35_9_answer_clears_through_orig_cl_ord_id() -> None:
    """A 35=9 carries the REQUEST id as ClOrdID: the journal replay maps it to the order by OrigClOrdID."""
    link = HoldLink(cancel_mode=lambda _c: "reject")
    w, log, clock = _start(link)
    assert w.cancel("a").accepted
    link.release()
    w.pump()
    recs = [r for r in log.records() if not (r.kind == "pending_state" and not r.payload["pending_cancel"])]
    assert pending_from_log(recs, w.root_of) == {}
