"""C8 audit chain: hash chain verification, tamper detection, per-order reconstruction; plus types."""
from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from src.oms import audit
from src.oms.audit import GENESIS, AuditLog, AuditRecord, canonical_json, verify_file, verify_records
from src.oms.replay import Oms, random_session, rebuild_order, replay_messages, with_resends
from src.oms.types import (
    FIX_TAGS, ExecType, ExecutionReport, FillDelta, Order, OrderCancelReject, OrdStatus, OrdType, Side, TimeInForce,
    message_from_dict,
)


def clock():
    n = [0]

    def tick() -> int:
        n[0] += 1
        return n[0]
    return tick


def session_log(seed: int = 5, path: Path | None = None) -> tuple[AuditLog, Oms]:
    orders, v, msgs = random_session(seed, n_orders=5, n_actions=80)
    log = AuditLog(path, clock=clock())
    oms = replay_messages(orders, with_resends(msgs, seed), audit=log)
    log.append("risk_decision", {"cl_ord_id": orders[0].cl_ord_id, "check": "max_order_qty", "limit_value": 50,
                                 "observed": orders[0].qty, "decision": "accept"})
    log.append("kill", {"action": "cancel_all", "actor": "drill", "cl_ord_ids": [o.cl_ord_id for o in orders]})
    return log, oms


def test_chain_verifies_and_links() -> None:
    log, _ = session_log()
    assert log.verify().ok and log.verify(expected_head=log.head(), expected_len=len(log)).ok
    recs = log.records()
    assert recs[0].prev_hash == GENESIS and all(recs[i].prev_hash == recs[i - 1].hash for i in range(1, len(recs)))
    assert AuditLog().head() == GENESIS


@pytest.mark.parametrize("where", [0, 7, -2, -1])
def test_edit_detected(where: int) -> None:
    log, _ = session_log()
    recs = list(log.records())
    i = where % len(recs)
    recs[i] = replace(recs[i], payload={**recs[i].payload, "tampered": True})
    r = verify_records(recs)
    assert not r.ok and r.first_bad_seq == i and "edited" in r.reason
    recs2 = list(log.records())
    recs2[i] = replace(recs2[i], ts_ns=recs2[i].ts_ns + 1)
    assert not verify_records(recs2).ok


def test_reorder_delete_insert_detected() -> None:
    log, _ = session_log()
    recs = list(log.records())
    swapped = recs[:3] + [recs[4], recs[3]] + recs[5:]
    assert not verify_records(swapped).ok
    deleted = recs[:5] + recs[6:]
    r = verify_records(deleted)
    assert not r.ok and r.first_bad_seq == 5
    # re-numbered deletion (attacker fixes seq) still breaks the prev_hash link
    renum = recs[:5] + [replace(x, seq=x.seq - 1) for x in recs[6:]]
    assert not verify_records(renum).ok
    inserted = recs[:2] + [recs[2]] + recs[2:]
    assert not verify_records(inserted).ok


def test_tail_truncation_needs_anchor() -> None:
    log, _ = session_log()
    recs = list(log.records())
    assert verify_records(recs[:-1]).ok                         # chain alone cannot see a cut tail ...
    assert not verify_records(recs[:-1], expected_head=log.head()).ok   # ... an anchored head can
    assert not verify_records(recs[:-1], expected_len=len(recs)).ok


def test_file_persistence_and_tamper(tmp_path: Path) -> None:
    p = tmp_path / "audit.jsonl"
    log, _ = session_log(path=p)
    assert verify_file(p).ok and verify_file(p, expected_head=log.head()).ok
    again = AuditLog.load(p, clock=clock())
    assert again.records() == log.records()
    again.append("status_query", {"cl_ord_id": "C0"})          # appending continues the chain on disk
    assert verify_file(p).ok
    lines = p.read_text().splitlines()
    d = json.loads(lines[3])
    d["payload"]["outcome"] = "rejected" if d["payload"].get("outcome") != "rejected" else "applied"
    lines[3] = json.dumps(d)
    p.write_text("\n".join(lines) + "\n")
    r = verify_file(p)
    assert not r.ok and r.first_bad_seq == 3
    log_fs = AuditLog(tmp_path / "f.jsonl", fsync=True)
    log_fs.append("kill", {"action": "halt", "actor": "ops"})
    assert verify_file(tmp_path / "f.jsonl").ok


def test_reconstruct_every_order_fully() -> None:
    log, oms = session_log(9)
    for root, st in oms.book.states().items():
        recs = log.reconstruct(root)
        kinds = {r.kind for r in recs}
        assert "new_order" in kinds
        assert rebuild_order(log.records(), root) == st
        # every report record about any id of the chain is included
        chain = set(st.chain)
        for r in log.records():
            if r.kind == "report":
                m = r.payload["message"]
                if m["cl_ord_id"] in chain or m.get("orig_cl_ord_id") in chain:
                    assert r in recs
        # the risk decision on order 0 carries its limit value; the kill record names every order
        if root == "C0":
            rd = [r for r in recs if r.kind == "risk_decision"]
            assert rd and rd[0].payload["limit_value"] == 50
        assert any(r.kind == "kill" for r in recs)
    # a kill record naming many orders must not merge their chains
    assert all(r.payload.get("order", {}).get("cl_ord_id") in (None, "C1")
               for r in log.reconstruct("C1") if r.kind == "new_order")


def test_append_validation_and_module_function() -> None:
    log = AuditLog(clock=clock())
    with pytest.raises(ValueError):
        log.append("Bad Kind", {})
    with pytest.raises(TypeError):
        log.append("kill", ["x"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="limit_value"):
        log.append("risk_decision", {"cl_ord_id": "A", "check": "x", "observed": 1, "decision": "reject"})
    with pytest.raises(TypeError):
        log.append("custom_event", {"x": object()})
    payload = {"px": Decimal("1.5"), "side": Side.BUY, "ids": ("a",), "cl_ord_ids": ["A"]}
    r = log.append("custom_event", payload)
    payload["px"] = Decimal(9)                                  # caller mutation after the fact is harmless
    assert r.payload == {"px": "1.5", "side": "1", "ids": ["a"], "cl_ord_ids": ["A"]} and log.verify().ok
    assert AuditRecord.from_json(r.to_json()) == r
    prev = audit.set_default_log(log)
    try:
        rec = audit.append("kill", {"action": "halt", "actor": "safety"})
        assert audit.default_log() is log and rec.seq == 1 and log.verify().ok
    finally:
        audit.set_default_log(prev)
    assert canonical_json({"b": 1, "a": [Decimal("2.0")]}) == '{"a":["2.0"],"b":1}'


# ------------------------------------------------------------------------- types


def test_types_reject_floats_and_bad_values() -> None:
    with pytest.raises(TypeError):
        Order("A", "ES", Side.BUY, 1, OrdType.LIMIT, 5000.25)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Order("A", "ES", Side.BUY, 1.0, OrdType.MARKET)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Order("A", "ES", Side.BUY, True, OrdType.MARKET)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Order("A", "ES", Side.BUY, 0, OrdType.MARKET)
    with pytest.raises(ValueError):
        Order("A", "ES", Side.BUY, 1, OrdType.LIMIT)
    with pytest.raises(ValueError):
        Order("A", "ES", Side.BUY, 1, OrdType.LIMIT, Decimal("NaN"))
    with pytest.raises(TypeError):
        Order("", "ES", Side.BUY, 1, OrdType.MARKET)
    base = ExecutionReport("X", ExecType.NEW, OrdStatus.NEW, "A", "ES", Side.BUY, 1, 0, 1, Decimal(0))
    with pytest.raises(TypeError):
        replace(base, avg_px=0.0)
    with pytest.raises(TypeError):
        replace(base, poss_dup=1)
    with pytest.raises(ValueError):
        replace(base, exec_type="Z")
    with pytest.raises(ValueError):
        OrderCancelReject("a", "b", OrdStatus.NEW, "3")
    with pytest.raises(TypeError):
        FillDelta("k", "ES", 1, 1.0, "A")  # type: ignore[arg-type]
    assert Side.BUY.sign == 1 and Side.SELL.sign == -1


def test_types_round_trip_and_fix_tags() -> None:
    o = Order("A", "ES", Side.SELL, 3, OrdType.LIMIT, Decimal("5000.25"), TimeInForce.IOC)
    assert Order.from_dict(json.loads(json.dumps(o.to_dict()))) == o
    er = ExecutionReport("X1", ExecType.TRADE, OrdStatus.PARTIALLY_FILLED, "A", "ES", Side.SELL, 3, 1, 2,
                         Decimal("5000.25"), 1, Decimal("5000.25"), None, None, Decimal("5000.25"), True, 7, "t")
    d = json.loads(json.dumps(er.to_dict()))
    assert message_from_dict(d) == er
    fix = er.to_fix()
    assert fix[35] == "8" and fix[17] == "X1" and fix[150] == "F" and fix[39] == "1" and fix[14] == "1"
    assert fix[151] == "2" and fix[32] == "1" and fix[31] == "5000.25" and fix[6] == "5000.25" and fix[43] == "Y"
    assert 41 not in fix and 19 not in fix
    cr = OrderCancelReject("A.c", "A", OrdStatus.NEW, "1", "late")
    assert message_from_dict(json.loads(json.dumps(cr.to_dict()))) == cr
    assert FIX_TAGS["exec_ref_id"] == 19 and FIX_TAGS["orig_cl_ord_id"] == 41 and FIX_TAGS["avg_px"] == 6
    assert FillDelta("k", "ES", 1, Decimal(1), "A").to_dict()["px"] == "1"
