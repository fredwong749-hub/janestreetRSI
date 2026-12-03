"""INFRA-C-000006 (a): the Pending New ack (35=8 150=A 39=A) is an INSERTION, nothing else.

Proof by subsequence: for every golden legal stream (the 200 pinned ``random_session`` / ``truth`` digests of
``legal_stream_digests.json``, every scenario of ``cancel_replace_streams.json``, the hand-written
``golden_session.json``) and for every seed the property tests draw, the stream produced with the venue's
``pending_new_ack`` flag ON, with its A acks removed, is byte-identical to the stream with the flag OFF (for the
fixtures: to the RECORDED digests / messages, not to a recomputation). Each A ack sits directly before the New /
Rejected ack of the same order and carries the PendingNew status with nothing filled.

The flag-ON streams are pinned as a second golden set (``legal_stream_digests_pending_new.json``). Regenerate it
only in a trial that changes the venue on purpose: ``uv run python -m tests.test_oms_golden_subsequence --write``.
``uv run python -m tests.test_oms_golden_subsequence`` prints the proof summary quoted in the trial record.
"""
from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from src.oms.replay import Oms, random_session, rebuild_from_drop_copy
from src.oms.types import ExecType, ExecutionReport, Message, Order, OrdStatus, message_from_dict
from tests.test_oms_core_cancel_replace import _canon, _digest, _ops, feed, request_session, run_steps, scenarios
from tests.test_oms_core_props import legal_stream, sessions

FIXTURES = Path(__file__).parent / "fixtures" / "oms_core"
DIGESTS = FIXTURES / "legal_stream_digests.json"
DIGESTS_A = FIXTURES / "legal_stream_digests_pending_new.json"
STREAMS = FIXTURES / "cancel_replace_streams.json"
GOLDEN = FIXTURES / "golden_session.json"
PROPS = settings(max_examples=1000, deadline=None, suppress_health_check=[HealthCheck.too_slow], derandomize=True)
E, S = ExecType, OrdStatus


def is_a(m: Message) -> bool:
    return isinstance(m, ExecutionReport) and m.exec_type is E.PENDING_NEW


def strip_a(msgs: list[Message]) -> list[Message]:
    return [m for m in msgs if not is_a(m)]


def check_a_placement(msgs: list[Message]) -> int:
    """Every A ack: PendingNew status, nothing filled, followed at once by the same order's New / Rejected ack,
    and at most one per order. Returns the number of A acks."""
    seen: set[str] = set()
    for i, m in enumerate(msgs):
        if not is_a(m):
            continue
        assert m.ord_status is S.PENDING_NEW and m.cum_qty == 0 and m.leaves_qty == m.order_qty and m.last_qty == 0
        assert m.cl_ord_id not in seen
        seen.add(m.cl_ord_id)
        nxt = msgs[i + 1]
        assert isinstance(nxt, ExecutionReport) and nxt.cl_ord_id == m.cl_ord_id and nxt.exec_type in (E.NEW, E.REJECTED)
        assert m.exec_id != nxt.exec_id and m.transact_time <= nxt.transact_time
    return len(seen)


# ------------------------------------------------------------------------------------ the 200 pinned digests
def _session_cases() -> list[tuple[str, int, dict]]:
    out = []
    for seed in range(40):
        for rej in (0, 3, 4):
            out.append((f"random_session:{seed}:{rej}", seed, {"reject_every": rej}))
        out.append((f"random_session:{seed}:n5a60", seed, {"n_orders": 5, "n_actions": 60}))
    return out


def pending_new_digests() -> dict[str, str]:
    """The second golden set: the same 200 keys, streams generated with ``pending_new_ack=True``."""
    out = {}
    for key, seed, kw in _session_cases():
        _, v, msgs = random_session(seed, pending_new_ack=True, **kw)
        out[key] = _digest(msgs)
        if key.endswith(":n5a60"):
            out[f"truth:{seed}"] = hashlib.sha256(json.dumps(v.truth().orders, sort_keys=True).encode()).hexdigest()
    return out


def subsequence_proof() -> dict[str, int]:
    """Runs the fixture half of the proof; returns the counts quoted in the trial record."""
    want = json.loads(DIGESTS.read_text())["streams"]
    n_streams = n_msgs = n_a = 0
    for key, seed, kw in _session_cases():
        orders, v_off, off = random_session(seed, **kw)
        _, v_on, on = random_session(seed, pending_new_ack=True, **kw)
        assert check_a_placement(on) == len(orders) == v_on.n_pending_new_acks, key
        assert _digest(strip_a(on)) == want[key], key            # == the digest RECORDED before INFRA-C-000005
        assert strip_a(on) == off and v_on.truth() == v_off.truth(), key
        if key.endswith(":n5a60"):
            truth = hashlib.sha256(json.dumps(v_on.truth().orders, sort_keys=True).encode()).hexdigest()
            assert truth == want[f"truth:{seed}"], seed
        n_streams += 1
        n_msgs += len(off)
        n_a += len(on) - len(off)
    g = json.loads(STREAMS.read_text())
    n_sc = 0
    for name, steps in sorted(scenarios().items()):
        v, orders, msgs = run_steps([tuple(s) for s in steps], pending_new_ack=True)
        assert check_a_placement(msgs) == sum(1 for s in steps if s[0] in ("accept", "reject")), name
        assert _canon(strip_a(msgs)) == g[name]["messages"], name
        assert [list(r) for r in v.refused] == g[name]["refused"], name
        assert {k: list(s) for k, s in v.truth().orders.items()} == g[name]["final"], name
        n_sc += 1
        n_msgs += len(strip_a(msgs))
        n_a += len(msgs) - len(strip_a(msgs))
    assert pending_new_digests() == json.loads(DIGESTS_A.read_text())["streams"]
    return {"random_session_streams": n_streams, "truth_digests": 40, "cancel_replace_scenarios": n_sc,
            "messages_compared": n_msgs, "a_acks_inserted": n_a}


def test_every_pinned_stream_is_the_flag_on_stream_without_its_a_acks() -> None:
    counts = subsequence_proof()
    assert counts["random_session_streams"] == 160 and counts["cancel_replace_scenarios"] == len(scenarios())
    print(f"\nsubsequence proof: {counts}")


def test_second_golden_set_is_pinned_and_differs_only_by_a_acks() -> None:
    want = json.loads(DIGESTS_A.read_text())
    assert len(want["streams"]) == 200 and want["streams"] == pending_new_digests()
    old = json.loads(DIGESTS.read_text())["streams"]
    assert set(want["streams"]) == set(old)
    for k in old:  # every stream digest moves (A acks inserted), the venue's final truth does not
        assert (want["streams"][k] == old[k]) == k.startswith("truth:"), k


@pytest.mark.parametrize("name", sorted(scenarios()))
def test_cancel_replace_scenario_with_a_acks_is_legal_and_ends_where_the_venue_does(name: str) -> None:
    v, orders, msgs = run_steps([tuple(s) for s in scenarios()[name]], pending_new_ack=True)
    oms, applied = feed(orders, msgs)  # every message, A acks included, is an Applied legal transition
    assert oms.snapshot() == v.truth()
    assert rebuild_from_drop_copy(v.drop_copy).snapshot().money() == oms.snapshot().money()


def test_hand_written_golden_session_with_a_acks_inserted() -> None:
    """``golden_session.json`` is hand-written (not venue-generated): insert an A ack before each order's first
    message and the outcomes (minus the A acks), positions, cash and order states are the recorded ones."""
    g = json.loads(GOLDEN.read_text())
    msgs = [message_from_dict(d) for d in g["messages"]]
    orders = {o["cl_ord_id"]: Order.from_dict(o) for o in g["orders"]}
    out: list[Message] = []
    seen: set[str] = set()
    for m in msgs:
        if isinstance(m, ExecutionReport) and m.cl_ord_id in orders and m.cl_ord_id not in seen:
            seen.add(m.cl_ord_id)
            o = orders[m.cl_ord_id]
            out.append(ExecutionReport(exec_id=f"A-{o.cl_ord_id}", exec_type=E.PENDING_NEW, ord_status=S.PENDING_NEW,
                                       cl_ord_id=o.cl_ord_id, instrument=o.instrument, side=o.side, order_qty=o.qty,
                                       cum_qty=0, leaves_qty=o.qty, avg_px=Decimal(0), price=o.limit_price))
        out.append(m)
    assert strip_a(out) == msgs and check_a_placement(out) == len(seen) > 0
    oms = Oms()
    for o in orders.values():
        oms.submit(o)
    outcomes = [type(oms.on_report(m)).__name__.lower() for m in out]
    exp = g["expected"]
    assert [x for x, m in zip(outcomes, out, strict=True) if not is_a(m)] == exp["outcomes"]
    assert all(x == "applied" for x, m in zip(outcomes, out, strict=True) if is_a(m))
    snap = oms.snapshot()
    assert snap.positions == exp["positions"] and snap.cash == {k: Decimal(v) for k, v in exp["cash"].items()}
    assert snap.orders == {k: tuple(v) for k, v in exp["orders"].items()}


# ------------------------------------------------------------------------------------ every property-test seed
@PROPS
@given(sessions)
def test_property_sessions_flag_on_minus_a_acks_equals_flag_off(sess) -> None:
    seed, n, acts, rej = sess
    _, v_off, off = legal_stream(seed, n, acts, rej)
    _, v_on, on = legal_stream(seed, n, acts, rej, pending_new_ack=True)
    assert check_a_placement(on) == n
    assert strip_a(on) == off and v_on.truth() == v_off.truth() and strip_a(v_on.drop_copy) == v_off.drop_copy


@PROPS
@given(st.integers(0, 10_000), st.integers(1, 5), _ops, st.sampled_from([0, 0, 3]))
def test_property_request_sessions_flag_on_minus_a_acks_equals_flag_off(seed, n, ops, rej) -> None:
    _, v_off, off = request_session(seed, n, ops, rej)
    _, v_on, on = request_session(seed, n, ops, rej, pending_new_ack=True)
    assert check_a_placement(on) == n
    assert strip_a(on) == off and v_on.truth() == v_off.truth() and v_on.refused == v_off.refused


def _main(argv: list[str]) -> int:
    if "--write" in argv:
        DIGESTS_A.write_text(json.dumps({
            "description": "INFRA-C-000006 second golden set: legal_stream_digests.json keys, streams generated with "
                           "SimVenue(pending_new_ack=True). Stream digests differ (A acks inserted); truth digests equal.",
            "streams": pending_new_digests()}, indent=1, sort_keys=True) + "\n")
        print(f"wrote {DIGESTS_A}")
    print(f"subsequence proof: {subsequence_proof()}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
