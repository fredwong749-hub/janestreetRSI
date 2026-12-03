"""C7: three-way recon. Injected busts/corrections/breaks are 100% listed and block sign-off; 0 undetected."""

from __future__ import annotations

import json
import random

import pytest

from src.oms.recon import ExecRecord, SignOffBlocked, reconcile, sign_off
from src.oms.risk_gateway import InMemoryAudit
from tests.fixtures.oms_safety.helpers import FIXTURES

DAY = json.loads((FIXTURES / "recon_clean_day.json").read_text())
SRC = ("oms", "dropcopy", "statement")


def _clean():
    return {s: [dict(t) for t in DAY["trades"]] for s in SRC}, dict(DAY["closing_positions"])


def _run(feeds, closing, audit=None):
    return reconcile(
        DAY["trade_date"],
        *[[ExecRecord.from_dict(d) for d in feeds[s]] for s in SRC],
        opening_positions=DAY["opening_positions"],
        statement_positions=closing,
        audit_append=audit,
    )


def test_clean_day_signs_off():
    audit = InMemoryAudit()
    rep = _run(*_clean(), audit=audit)
    assert rep.items == () and not rep.signoff_blocked
    assert rep.positions["oms"] == {"ES": 6, "VX.F.2025-07-16": 4}
    so = sign_off(rep, "alice", audit_append=audit)
    assert so.operator == "alice"
    assert [k for k, _ in audit.records] == ["recon_report", "recon_signoff"]


def test_signoff_refuses_automated_operator():
    rep = _run(*_clean())
    with pytest.raises(SignOffBlocked):
        sign_off(rep, "system")


# ------------------------------------------------------------------ injections
def _trades(feed):
    return [t for t in feed if t.get("exec_type", "F") == "F"]


def _inj_missing(feeds, closing, rng):
    s = rng.choice(SRC)
    ids = [t["exec_id"] for t in feeds[s]]
    t = rng.choice([t for t in _trades(feeds[s]) if ids.count(t["exec_id"]) == 1])  # not a duplicated one
    feeds[s].remove(t)
    return {("MISSING_IN_" + s.upper(), t["exec_id"])}


def _inj_field(kind, fld, mutate):
    def f(feeds, closing, rng):
        s = rng.choice(SRC)
        t = rng.choice(_trades(feeds[s]))
        t[fld] = mutate(t[fld])
        return {(kind, t["exec_id"])}

    return f


def _inj_duplicate(feeds, closing, rng):
    s = rng.choice(SRC)
    t = rng.choice(feeds[s])
    feeds[s].append(dict(t))
    return {("DUPLICATE_EXEC_ID", t["exec_id"])}


def _inj_bust(feeds, closing, rng, where=None):
    t = rng.choice(DAY["trades"])
    srcs = where or rng.choice([SRC, ("dropcopy",), ("statement",), ("oms",), ("dropcopy", "statement")])
    for s in srcs:
        feeds[s].append({"exec_id": f"B-{t['exec_id']}-{s}", "exec_type": "H", "ref_exec_id": t["exec_id"],
                         "order_id": t["order_id"], "instrument": t["instrument"], "side": t["side"], "qty": 0, "price": 0})
    return {("BUST", t["exec_id"])}


def _inj_correction(feeds, closing, rng):
    t = rng.choice(DAY["trades"])
    srcs = rng.choice([SRC, ("dropcopy",), ("statement", "oms")])
    for s in srcs:
        feeds[s].append({"exec_id": f"C-{t['exec_id']}-{s}", "exec_type": "G", "ref_exec_id": t["exec_id"],
                         "order_id": t["order_id"], "instrument": t["instrument"], "side": t["side"],
                         "qty": t["qty"], "price": t["price"] + 0.25})
    return {("CORRECTION", t["exec_id"])}


def _inj_position(feeds, closing, rng):
    inst = rng.choice(sorted(closing))
    closing[inst] += rng.choice([-1, 1, 3])
    return {("POSITION_MISMATCH", inst)}


def _inj_orphan(feeds, closing, rng):
    s = rng.choice(SRC)
    et = rng.choice(["H", "G"])
    feeds[s].append({"exec_id": f"X-{rng.random()}", "exec_type": et, "ref_exec_id": "NOPE", "qty": 1, "price": 1})
    return {("ORPHAN_BUST" if et == "H" else "ORPHAN_CORRECTION", "NOPE")}


def _inj_unknown_type(feeds, closing, rng):
    s = rng.choice(SRC)
    feeds[s].append({"exec_id": "U1", "exec_type": "Z", "qty": 1, "price": 1})
    return {("UNKNOWN_EXEC_TYPE", "U1")}


INJECTORS = {
    "missing": _inj_missing,
    "qty": _inj_field("QTY_MISMATCH", "qty", lambda q: q + 1),
    "price": _inj_field("PRICE_MISMATCH", "price", lambda p: p + 0.05),
    "side": _inj_field("SIDE_MISMATCH", "side", lambda s: "SELL" if s == "BUY" else "BUY"),
    "instrument": _inj_field("INSTRUMENT_MISMATCH", "instrument", lambda i: i + "X"),
    "order_id": _inj_field("ORDER_ID_MISMATCH", "order_id", lambda o: o + "X"),
    "duplicate": _inj_duplicate,
    "bust": _inj_bust,
    "correction": _inj_correction,
    "position": _inj_position,
    "orphan": _inj_orphan,
    "unknown_type": _inj_unknown_type,
}


def _detected(rep):
    return {(i.kind, i.key) for i in rep.items}


@pytest.mark.parametrize("name", sorted(INJECTORS))
def test_each_injection_kind_detected_and_blocks(name):
    rng = random.Random(name)
    for _ in range(40):
        feeds, closing = _clean()
        want = INJECTORS[name](feeds, closing, rng)
        rep = _run(feeds, closing)
        assert want <= _detected(rep), (name, want, _detected(rep))
        assert rep.signoff_blocked
        with pytest.raises(SignOffBlocked):
            sign_off(rep, "alice")


def test_random_multi_injection_zero_undetected():
    """1-4 simultaneous injections per day. Injections can interact (a bust of a trade another injection
    removed shows up as ORPHAN_BUST), so here 'detected' means: an item is listed at the injected key."""
    rng = random.Random(20250627)
    injected = undetected = 0
    for _ in range(500):
        feeds, closing = _clean()
        want = set()
        for name in rng.sample(sorted(INJECTORS), rng.randint(1, 4)):
            want |= INJECTORS[name](feeds, closing, rng)
        rep = _run(feeds, closing)
        keys = {i.key for i in rep.items}
        injected += len(want)
        undetected += sum(1 for _, k in want if k not in keys)
        assert rep.signoff_blocked
        with pytest.raises(SignOffBlocked):
            sign_off(rep, "alice")
    assert injected > 500 and undetected == 0


def test_agreed_bust_is_review_item_only_and_needs_human_ack():
    feeds, closing = _clean()
    _inj_bust(feeds, closing, random.Random(1), where=SRC)
    bust = [t for t in feeds["oms"] if t.get("exec_type") == "H"][0]
    t = next(x for x in DAY["trades"] if x["exec_id"] == bust["ref_exec_id"])
    sgn = 1 if t["side"] == "BUY" else -1
    closing[t["instrument"]] -= sgn * t["qty"]
    rep = _run(feeds, closing)
    assert rep.breaks == () and {i.kind for i in rep.items} == {"BUST"} and len(rep.review_items) == 3
    with pytest.raises(SignOffBlocked):
        sign_off(rep, "alice")
    with pytest.raises(SignOffBlocked):
        sign_off(rep, "alice", {rep.review_items[0].item_id: "ok"})  # partial ack
    with pytest.raises(SignOffBlocked):
        sign_off(rep, "alice", {i.item_id: "  " for i in rep.items})  # blank ack
    with pytest.raises(SignOffBlocked):
        sign_off(rep, "auto", {i.item_id: "ok" for i in rep.items})
    so = sign_off(rep, "alice", {i.item_id: "broker bust confirmed by phone" for i in rep.items})
    assert len(so.acknowledged) == 3


def test_agreed_correction_review_only():
    feeds, closing = _clean()
    t = DAY["trades"][0]
    for s in SRC:
        feeds[s].append({"exec_id": f"C-{s}", "exec_type": "G", "ref_exec_id": t["exec_id"], "order_id": t["order_id"],
                         "instrument": t["instrument"], "side": t["side"], "qty": t["qty"], "price": t["price"] + 0.25})
    rep = _run(feeds, closing)
    assert rep.breaks == () and rep.kinds() == {"CORRECTION"} and rep.signoff_blocked
    sign_off(rep, "carol", {i.item_id: "price correction from broker" for i in rep.items})


def test_bust_in_one_source_is_also_a_break():
    feeds, closing = _clean()
    feeds["dropcopy"].append({"exec_id": "B1", "exec_type": "H", "ref_exec_id": "E3", "qty": 0, "price": 0})
    rep = _run(feeds, closing)
    assert ("BUST", "E3") in _detected(rep) and ("MISSING_IN_DROPCOPY", "E3") in _detected(rep)
    assert ("POSITION_MISMATCH", "ES") in _detected(rep)
    assert rep.breaks


def test_no_statement_positions_given():
    feeds, _ = _clean()
    rep = reconcile(DAY["trade_date"], *[[ExecRecord.from_dict(d) for d in feeds[s]] for s in SRC],
                    opening_positions=DAY["opening_positions"])
    assert rep.items == () and "statement_stated" not in rep.positions
