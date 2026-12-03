"""INFRA-C-000005, core half: the sim venue's request-level cancel / replace (deterministic acks, rejects and
the fill-after-request races) through the state machine, with (a) golden streams for every new path,
(b) byte-identity of the pre-existing golden legal streams (``random_session`` / ``drive`` / ``golden_session``),
(c) C1 / C2 property tests extended to the new paths and (d) the edge probe: which table edges the new
paths exercise, and that injected illegal variants on them are all rejected."""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.oms.replay import CANCEL_MODES, Oms, SimVenue, drive, make_orders, random_session, rebuild_from_drop_copy
from src.oms.state_machine import TRANSITIONS, Applied, OrderBook, Rejected, transition_triples
from src.oms.types import ExecutionReport, Message, Order, OrderCancelReject, OrdStatus, OrdType, Side
from tests.test_oms_core_props import _mutants, assert_applied_is_legal, assert_quantity_invariants, key_of

FIXTURES = Path(__file__).parent / "fixtures" / "oms_core"
STREAMS = FIXTURES / "cancel_replace_streams.json"
DIGESTS = FIXTURES / "legal_stream_digests.json"
S = OrdStatus
PX, P2 = Decimal("5000.25"), Decimal("4999.75")
PROPS = settings(max_examples=600, deadline=None, suppress_health_check=[HealthCheck.too_slow], derandomize=True)


# ------------------------------------------------------------------------------------ scenario DSL
Step = tuple
ORDER = Order("A", "ES", Side.BUY, 10, OrdType.LIMIT, PX)
ORDER_B = Order("B", "VX", Side.SELL, 4, OrdType.MARKET, None)


def run_steps(steps: list[Step], pending_new_ack: bool = False) -> tuple[SimVenue, list[Order], list[Message]]:
    """Replay a scenario on a fresh venue; returns (venue, orders submitted, messages in send order)."""
    v, orders = SimVenue(pending_new_ack=pending_new_ack), []
    for s in steps:
        op, args = s[0], s[1:]
        if op == "submit":           # the OMS books the order; the venue has not seen it yet
            orders.append(ORDER if args[0] == "A" else ORDER_B)
        elif op == "accept":
            v.accept(ORDER if args[0] == "A" else ORDER_B)
        elif op == "reject":
            v.reject(ORDER if args[0] == "A" else ORDER_B)
        elif op == "fill":
            v.fill(args[0], args[1], Decimal(args[2]))
        elif op == "cancel":
            v.request_cancel(args[0], args[1])
        elif op == "replace":
            cl, new_cl, qty, px, mode = args
            v.request_replace(cl, new_cl, qty, None if px is None else Decimal(px), mode)
        elif op == "pending_cancel":
            v.pending_cancel(args[0])
        elif op == "pending_replace":
            v.pending_replace(args[0], args[1], args[2], Decimal(args[3]))
        else:
            raise ValueError(op)
    return v, orders, list(v.sent)


def scenarios() -> dict[str, list[Step]]:
    out: dict[str, list[Step]] = {}
    for mode in CANCEL_MODES:
        out[f"cancel/{mode}/new"] = [("submit", "A"), ("accept", "A"), ("cancel", "A", mode)]
        out[f"cancel/{mode}/partial"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 3, "5000.25"), ("cancel", "A", mode)]
        out[f"cancel/{mode}/one_left"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 9, "5000.25"), ("cancel", "A", mode)]
        out[f"replace/{mode}/new"] = [("submit", "A"), ("accept", "A"), ("replace", "A", "A2", 8, "4999.75", mode)]
        out[f"replace/{mode}/partial_up"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 3, "5000.25"),
                                             ("replace", "A", "A2", 12, "4999.75", mode)]
        out[f"replace/{mode}/partial_to_cum"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 3, "5000.25"),
                                                 ("replace", "A", "A2", 3, "4999.75", mode)]
        out[f"replace/{mode}/market"] = [("submit", "B"), ("accept", "B"), ("replace", "B", "B2", 6, None, mode)]
        out[f"replace/{mode}/chained"] = [("submit", "A"), ("accept", "A"), ("replace", "A", "A2", 8, "4999.75", mode),
                                          ("replace", "A", "A3", 9, "5000.00", mode), ("cancel", "A", mode)]
    out["cancel/finished"] = [("submit", "A"), ("accept", "A"), ("cancel", "A", "immediate"), ("cancel", "A", "pending")]
    out["cancel/filled"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 10, "5000.25"), ("cancel", "A", "immediate")]
    out["cancel/queued_before_ack"] = [("submit", "A"), ("cancel", "A", "pending"), ("accept", "A")]
    out["cancel/queued_then_rejected"] = [("submit", "A"), ("cancel", "A", "pending"), ("reject", "A")]
    out["cancel/coalesce_while_replace_pending"] = [("submit", "A"), ("accept", "A"), ("pending_replace", "A", "A2", 8, "4999.75"),
                                                    ("cancel", "A", "pending")]
    out["cancel/refused_while_pending_reject_mode"] = [("submit", "A"), ("accept", "A"), ("pending_cancel", "A"), ("cancel", "A", "reject")]
    out["replace/queued_before_ack"] = [("submit", "A"), ("replace", "A", "A2", 8, "4999.75", "late_partial_fill"), ("accept", "A")]
    out["replace/finished"] = [("submit", "A"), ("accept", "A"), ("cancel", "A", "immediate"), ("replace", "A", "A2", 8, "4999.75", "pending")]
    out["replace/duplicate_new_id"] = [("submit", "A"), ("accept", "A"), ("replace", "A", "A", 8, "4999.75", "immediate")]
    out["replace/below_filled"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 5, "5000.25"), ("replace", "A", "A2", 4, "4999.75", "pending")]
    out["replace/refused_while_pending"] = [("submit", "A"), ("accept", "A"), ("pending_cancel", "A"), ("replace", "A", "A2", 8, "4999.75", "immediate")]
    out["replace/late_partial_fill_overtakes_qty"] = [("submit", "A"), ("accept", "A"), ("fill", "A", 3, "5000.25"),
                                                      ("replace", "A", "A2", 5, "4999.75", "late_partial_fill")]
    return out


def feed(orders: list[Order], msgs: list[Message]) -> tuple[Oms, list[Applied]]:
    oms, applied = Oms(), []
    for o in orders:
        oms.submit(o)
    for m in msgs:
        r = oms.on_report(m)
        assert isinstance(r, Applied), (m, r)
        assert_applied_is_legal(r)
        assert_quantity_invariants(r.before, r.after, key_of(m))
        applied.append(r)
    return oms, applied


def _canon(msgs: list[Message]) -> list[dict]:
    return json.loads(json.dumps([m.to_dict() for m in msgs], sort_keys=True, default=str))


# ------------------------------------------------------------------------------------ golden streams
@pytest.mark.parametrize("name", sorted(scenarios()))
def test_cancel_replace_golden_stream(name: str) -> None:
    """Every request path produces exactly the recorded messages, each is a legal transition, and the OMS
    ends where the venue says it ends."""
    g = json.loads(STREAMS.read_text())[name]
    v, orders, msgs = run_steps([tuple(s) for s in scenarios()[name]])
    assert _canon(msgs) == g["messages"]
    assert [list(r) for r in v.refused] == g["refused"]
    oms, applied = feed(orders, msgs)
    assert oms.snapshot() == v.truth()
    assert {k: list(s) for k, s in v.truth().orders.items()} == g["final"]
    assert [[r.before.ord_status.name, key_of(r.message), r.after.ord_status.name] for r in applied] == g["edges"]
    # drop-copy rebuild of the same stream agrees on money (a queued request has no message to rebuild from)
    assert rebuild_from_drop_copy(v.drop_copy).snapshot().money() == oms.snapshot().money()


def test_golden_stream_fixture_matches_scenarios() -> None:
    assert set(json.loads(STREAMS.read_text())) == set(scenarios())


def test_unknown_mode_is_refused() -> None:
    v = SimVenue()
    v.accept(ORDER)
    with pytest.raises(ValueError):
        v.request_cancel("A", "sometimes")
    with pytest.raises(ValueError):
        v.request_replace("A", "A2", 8, P2, "maybe")


def test_race_sequences_are_what_the_docs_say() -> None:
    """Spelled out: fill lands after the cancel was sent (partial -> Canceled with CumQty>0; full -> 35=9 Filled)."""
    v, orders, msgs = run_steps([("submit", "A"), ("accept", "A"), ("cancel", "A", "late_partial_fill")])
    assert [m.exec_type.name for m in msgs if isinstance(m, ExecutionReport)] == ["NEW", "PENDING_CANCEL", "TRADE", "CANCELED"]
    assert msgs[-1].cum_qty == 5 and msgs[-1].ord_status is S.CANCELED
    v, orders, msgs = run_steps([("submit", "A"), ("accept", "A"), ("cancel", "A", "late_full_fill")])
    assert [type(m).__name__ for m in msgs] == ["ExecutionReport"] * 3 + ["OrderCancelReject"]
    assert msgs[2].ord_status is S.FILLED and msgs[-1].ord_status is S.FILLED
    v, orders, msgs = run_steps([("submit", "A"), ("accept", "A"), ("replace", "A", "A2", 12, "4999.75", "late_partial_fill")])
    assert [getattr(m, "exec_type", None) and m.exec_type.name for m in msgs] == ["NEW", "PENDING_REPLACE", "TRADE", "REPLACED"]
    assert msgs[-1].cl_ord_id == "A2" and msgs[-1].order_qty == 12 and msgs[-1].cum_qty == 5
    v, orders, msgs = run_steps([("submit", "A"), ("accept", "A"), ("replace", "A", "A2", 12, "4999.75", "late_full_fill")])
    assert isinstance(msgs[-1], OrderCancelReject) and msgs[-1].response_to == "2" and msgs[-1].ord_status is S.FILLED


# ------------------------------------------------------------------------------------ byte identity
def _digest(msgs: list[Message]) -> str:
    return hashlib.sha256(json.dumps([m.to_dict() for m in msgs], sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def legal_stream_digests() -> dict[str, str]:
    out = {}
    for seed in range(40):
        for rej in (0, 3, 4):
            _, v, msgs = random_session(seed, reject_every=rej)
            out[f"random_session:{seed}:{rej}"] = _digest(msgs)
        _, v, msgs = random_session(seed, n_orders=5, n_actions=60)
        out[f"random_session:{seed}:n5a60"] = _digest(msgs)
        out[f"truth:{seed}"] = hashlib.sha256(json.dumps(v.truth().orders, sort_keys=True).encode()).hexdigest()
    return out


def test_existing_golden_legal_streams_are_byte_identical() -> None:
    """The digests were recorded on the commit BEFORE the request API existed (4f122aa). ``random_session``,
    ``drive``, ``legal_ops``, ``do`` and the venue primitives are untouched, so every stream is identical."""
    want = json.loads(DIGESTS.read_text())
    assert legal_stream_digests() == want["streams"]
    assert hashlib.sha256((FIXTURES / "golden_session.json").read_bytes()).hexdigest() == want["golden_session_sha256"]
    assert len(want["streams"]) == 200


def test_random_session_still_has_no_pending_new_ack() -> None:
    """The A ack is emitted only when the venue is configured to (INFRA-C-000006 ``pending_new_ack``); the
    default stays off so every golden stream above is unchanged."""
    _, v, msgs = random_session(3)
    assert not any(isinstance(m, ExecutionReport) and m.exec_type.name == "PENDING_NEW" for m in msgs)
    assert v.refused == [] and v._queued == {} and v.n_pending_new_acks == 0
    _, v2, msgs2 = random_session(3, pending_new_ack=True)
    assert sum(isinstance(m, ExecutionReport) and m.exec_type.name == "PENDING_NEW" for m in msgs2) == 6 == v2.n_pending_new_acks


# ------------------------------------------------------------------------------------ property tests (C1 / C2)
_ops = st.lists(st.tuples(st.integers(0, 1 << 16), st.sampled_from(["fill", "cancel", "replace", "bust", "correct", "restate", "drive"]),
                          st.sampled_from(CANCEL_MODES), st.integers(0, 1 << 16)), min_size=1, max_size=40)


def request_session(seed: int, n: int, ops: list, reject_every: int, pending_new_ack: bool = False
                    ) -> tuple[list[Order], SimVenue, list[Message]]:
    """Legal activity mixing the request API with the primitive ops (``drive``): deterministic in its inputs."""
    orders = make_orders(n, seed)
    v = SimVenue(pending_new_ack=pending_new_ack)
    drive(v, orders, [], reject_every)
    roots = [o.cl_ord_id for o in orders]
    k = 0
    for i, op, mode, x in ops:
        root = roots[i % len(roots)]
        o = v.o(root)
        if op == "drive":  # a primitive legal op (the pre-existing fuzz vocabulary) on an existing root
            ops_legal = v.legal_ops(o.cl)
            if ops_legal:
                v.do(o.cl, ops_legal[x % len(ops_legal)], x >> 3)
        elif op == "cancel":
            v.request_cancel(o.cl, mode)
        elif op == "replace":
            k += 1
            qty = max(o.cum, 1) + x % 15
            px = None if o.price is None else o.price + Decimal("0.25") * (x % 9 - 4)
            v.request_replace(o.cl, f"{root}.q{k}", qty, px, mode)
        elif op in ("fill", "bust", "correct", "restate") and op in v.legal_ops(o.cl):
            v.do(o.cl, op, x)
    return orders, v, list(v.sent)


@PROPS
@given(st.integers(0, 10_000), st.integers(1, 5), _ops, st.sampled_from([0, 0, 3]))
def test_c1_c2_request_paths_all_applied_and_match_venue(seed, n, ops, rej) -> None:
    orders, v, msgs = request_session(seed, n, ops, rej)
    oms, _ = feed(orders, msgs)
    assert oms.snapshot() == v.truth()


@PROPS
@given(st.integers(0, 10_000), st.integers(1, 5), _ops, st.sampled_from([0, 0, 3]))
def test_c1_c2_request_paths_with_pending_new_acks_all_applied_and_match_venue(seed, n, ops, rej) -> None:
    """INFRA-C-000006: the same request-path property with the venue sending Pending New acks."""
    orders, v, msgs = request_session(seed, n, ops, rej, pending_new_ack=True)
    oms, _ = feed(orders, msgs)
    assert oms.snapshot() == v.truth()


@PROPS
@given(st.integers(0, 10_000), st.integers(1, 4), _ops, st.integers(0, 1 << 20), st.integers(0, 1 << 20))
def test_c1_illegal_variants_on_request_paths_rejected(seed, n, ops, pos, salt) -> None:
    orders, v, msgs = request_session(seed, n, ops, 0)
    ers = [i for i, m in enumerate(msgs) if isinstance(m, ExecutionReport)]
    j = ers[pos % len(ers)]
    book = OrderBook()
    for o in orders:
        book.add(o)
    for i, m in enumerate(msgs):
        if i == j:
            muts = _mutants(msgs[j], salt)
            before = book.states()
            r = book.apply(muts[salt % len(muts)])
            assert isinstance(r, Rejected), r
            assert book.states() == before
        if isinstance(m, OrderCancelReject):
            # a 35=9 claiming a different OrdStatus than the state machine derives is illegal too
            wrong = replace(m, cl_ord_id=m.cl_ord_id + ".x", ord_status=next(s for s in S if s is not m.ord_status))
            before = book.states()
            assert isinstance(book.apply(wrong), Rejected)
            assert book.states() == before
        assert isinstance(book.apply(m), Applied)
    assert {k: s.summary() for k, s in book.states().items()} == v.truth().orders


# ------------------------------------------------------------------------------------ edge probe
#: Table edges the request API drives (the "new edges" of INFRA-C-000005: no table change, these existing
#: edges are now reachable through a REQUEST rather than only through hand-written venue calls).
REQUEST_EDGES = {
    ("NEW", "PENDING_CANCEL", "PENDING_CANCEL"), ("NEW", "PENDING_REPLACE", "PENDING_REPLACE"),
    ("NEW", "CANCELED", "CANCELED"), ("NEW", "REPLACED", "NEW"), ("NEW", "CANCEL_REJECT", "NEW"),
    ("PARTIALLY_FILLED", "PENDING_CANCEL", "PENDING_CANCEL"), ("PARTIALLY_FILLED", "PENDING_REPLACE", "PENDING_REPLACE"),
    ("PARTIALLY_FILLED", "CANCELED", "CANCELED"), ("PARTIALLY_FILLED", "REPLACED", "PARTIALLY_FILLED"),
    ("PARTIALLY_FILLED", "REPLACED", "FILLED"), ("PARTIALLY_FILLED", "CANCEL_REJECT", "PARTIALLY_FILLED"),
    ("PENDING_CANCEL", "TRADE", "PENDING_CANCEL"), ("PENDING_CANCEL", "TRADE", "FILLED"),
    ("PENDING_CANCEL", "CANCELED", "CANCELED"), ("PENDING_CANCEL", "CANCEL_REJECT", "NEW"),
    ("PENDING_CANCEL", "CANCEL_REJECT", "PARTIALLY_FILLED"),
    ("PENDING_REPLACE", "TRADE", "PENDING_REPLACE"), ("PENDING_REPLACE", "TRADE", "FILLED"),
    ("PENDING_REPLACE", "REPLACED", "NEW"), ("PENDING_REPLACE", "REPLACED", "PARTIALLY_FILLED"),
    ("PENDING_REPLACE", "REPLACED", "FILLED"), ("PENDING_REPLACE", "CANCELED", "CANCELED"),
    ("PENDING_REPLACE", "CANCEL_REJECT", "NEW"), ("PENDING_REPLACE", "CANCEL_REJECT", "PARTIALLY_FILLED"),
    ("FILLED", "CANCEL_REJECT", "FILLED"), ("CANCELED", "CANCEL_REJECT", "CANCELED"),
}


def edges_hit_by_scenarios() -> set[tuple[str, str, str]]:
    hit = set()
    for name, steps in scenarios().items():
        v, orders, msgs = run_steps(steps)
        _, applied = feed(orders, msgs)
        hit |= {(r.before.ord_status.name, str(key_of(r.message)).split(".")[-1] if not isinstance(key_of(r.message), str) else key_of(r.message),
                 r.after.ord_status.name) for r in applied}
    return {(a, getattr(b, "name", b), c) for a, b, c in hit}


def test_edge_probe_request_paths_cover_every_request_edge() -> None:
    table = {(a.name, getattr(b, "name", b), c.name) for a, b, c in transition_triples()}
    assert REQUEST_EDGES <= table
    hit = edges_hit_by_scenarios()
    missing = REQUEST_EDGES - hit
    assert not missing, missing
    # report (the numbers quoted in the trial record)
    print(f"\nedge probe: table={len(table)} request_edges={len(REQUEST_EDGES)} hit_by_golden_scenarios={len(hit & table)}")
    assert len(table) == 69  # the table itself did not change in this trial


def test_table_unchanged_in_this_trial() -> None:
    assert sum(len(row) for row in TRANSITIONS.values()) == 54 and len(transition_triples()) == 69
