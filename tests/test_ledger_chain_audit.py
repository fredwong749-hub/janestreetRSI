"""REDTEAM-001: independent re-implementation of the TRIAL_LEDGER.jsonl chain rule (docs/05 §1 ledger protocol,
eval/ledger.py in the judge repo) so the player tree carries its own tamper check.

Invariants encoded (each must hold for every record forever, so this test never needs a threshold update):
* line i holds seq i-1 (gapless, genesis first, exactly one genesis), no blank lines;
* keys are exactly {seq, ts, kind, trial_id, family, payload, prev_hash, hash};
* kind in the judge's KINDS set;
* prev_hash == previous record's hash and hash == sha256(prev_hash + "\\n" + canonical(record without hash));
* ts never decreases;
* prereg records carry the seven required payload keys, a trial_id, and no trial_id is pre-registered twice;
* every gate / adopt / rollback / lockbox record names a trial_id pre-registered at a lower seq.

The real ledger is read only (never written). It lives in the MAIN checkout (git-ignored, so worktrees usually lack it);
``TRIAL_LEDGER`` in the environment overrides the path. A synthetic tampered ledger proves the checker detects rewrites.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MAIN_LEDGER = Path("/home/fredw/quant/quant-vol-rsi/TRIAL_LEDGER.jsonl")
GENESIS_PREV = "0" * 64
KINDS = frozenset({"genesis", "prereg", "gate", "adopt", "rollback", "lockbox", "audit", "note"})
KEYS = frozenset({"seq", "ts", "kind", "trial_id", "family", "payload", "prev_hash", "hash"})
PREREG_REQUIRED = ("hypothesis", "single_change", "mechanism", "expected_gates", "config_hash", "snapshot_id", "code_sha")
RESULT_KINDS = frozenset({"gate", "adopt", "rollback", "lockbox"})


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def record_hash(prev_hash: str, body: dict) -> str:
    return hashlib.sha256((prev_hash + "\n" + canonical(body)).encode("utf-8")).hexdigest()


def check_chain(text: str) -> list[str]:
    """Return every invariant violation found (empty list = ledger consistent)."""
    problems: list[str] = []
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    prev = GENESIS_PREV
    last_ts = ""
    preregs: dict[str, int] = {}
    for i, line in enumerate(lines, start=1):
        if not line.strip():
            problems.append(f"line {i}: blank line")
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"line {i}: malformed JSON ({exc})")
            continue
        if not isinstance(rec, dict) or set(rec) != KEYS:
            problems.append(f"line {i}: keys {sorted(rec) if isinstance(rec, dict) else type(rec).__name__} != contract")
            continue
        if rec["seq"] != i - 1:
            problems.append(f"line {i}: seq {rec['seq']} != {i - 1}")
        if rec["kind"] not in KINDS:
            problems.append(f"line {i}: unknown kind {rec['kind']!r}")
        if (i == 1) != (rec["kind"] == "genesis"):
            problems.append(f"line {i}: genesis placement wrong")
        if rec["prev_hash"] != prev:
            problems.append(f"line {i}: prev_hash mismatch")
        body = {k: v for k, v in rec.items() if k != "hash"}
        if record_hash(prev, body) != rec["hash"]:
            problems.append(f"line {i}: hash mismatch (record rewritten)")
        if rec["ts"] < last_ts:
            problems.append(f"line {i}: ts {rec['ts']} earlier than previous {last_ts}")
        last_ts = max(last_ts, rec["ts"])
        if rec["kind"] == "prereg":
            missing = [k for k in PREREG_REQUIRED if k not in rec["payload"]]
            if missing:
                problems.append(f"line {i}: prereg missing {missing}")
            if not rec["trial_id"]:
                problems.append(f"line {i}: prereg without trial_id")
            elif rec["trial_id"] in preregs:
                problems.append(f"line {i}: duplicate prereg {rec['trial_id']}")
            else:
                preregs[rec["trial_id"]] = rec["seq"]
        elif rec["kind"] in RESULT_KINDS:
            if rec["trial_id"] not in preregs:
                problems.append(f"line {i}: {rec['kind']} for {rec['trial_id']!r} without an earlier prereg")
        prev = rec["hash"]
    if not lines:
        problems.append("ledger is empty (no genesis)")
    return problems


def _ledger_path() -> Path | None:
    for cand in (os.environ.get("TRIAL_LEDGER"), REPO / "TRIAL_LEDGER.jsonl", MAIN_LEDGER):
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


def test_real_ledger_chain_is_consistent() -> None:
    path = _ledger_path()
    if path is None:
        pytest.skip("no TRIAL_LEDGER.jsonl reachable (set TRIAL_LEDGER=<path>)")
    problems = check_chain(path.read_text(encoding="utf-8"))
    assert problems == [], f"{path}: {problems[:10]}"


def _mini_ledger() -> list[dict]:
    recs = []
    prev = GENESIS_PREV
    rows = [
        ("genesis", "", "", {"note": "genesis"}),
        ("prereg", "INFRA-X-000001", "INFRA-X", {k: "x" for k in PREREG_REQUIRED}),
        ("gate", "INFRA-X-000001", "INFRA-X", {"result": "PASS"}),
        ("adopt", "INFRA-X-000001", "INFRA-X", {"merge": "abc"}),
    ]
    for seq, (kind, tid, fam, payload) in enumerate(rows):
        rec = {"seq": seq, "ts": f"2026-01-01T00:00:0{seq}+00:00", "kind": kind, "trial_id": tid, "family": fam,
               "payload": payload, "prev_hash": prev}
        rec["hash"] = record_hash(prev, rec)
        recs.append(rec)
        prev = rec["hash"]
    return recs


def _text(recs: list[dict]) -> str:
    return "".join(canonical(r) + "\n" for r in recs)


def test_checker_accepts_a_valid_synthetic_chain() -> None:
    assert check_chain(_text(_mini_ledger())) == []


def test_checker_detects_rewrite_delete_reorder_and_orphan() -> None:
    good = _mini_ledger()
    rewritten = json.loads(json.dumps(good)); rewritten[1]["payload"]["hypothesis"] = "edited"
    assert any("hash mismatch" in p for p in check_chain(_text(rewritten)))
    deleted = good[:1] + good[2:]
    assert any("seq" in p or "prev_hash" in p for p in check_chain(_text(deleted)))
    reordered = [good[0], good[2], good[1], good[3]]
    assert check_chain(_text(reordered)) != []
    orphan = good[:1] + good[2:3]
    probs = check_chain(_text(orphan))
    assert any("without an earlier prereg" in p for p in probs)
    truncated = good[:3]   # trailing deletion is NOT detectable by the chain alone: that is what the judge head mirror is for
    assert check_chain(_text(truncated)) == []
