"""``TRIAL_LEDGER.jsonl``: read-only view + hash-chain verification.

The chain rule is reimplemented here (the judge's ``eval/ledger.py`` is not imported): every record has exactly the
keys seq, ts, kind, trial_id, family, payload, prev_hash, hash; seq = line index; prev_hash links to the previous
record's hash (64 zeros for genesis); ``hash = sha256(prev_hash + "\\n" + canonical(record without 'hash'))`` with
``canonical = json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)``. The dashboard never writes the
ledger.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Any

GENESIS_PREV = "0" * 64
KEYS = frozenset({"seq", "ts", "kind", "trial_id", "family", "payload", "prev_hash", "hash"})
KINDS = frozenset({"genesis", "prereg", "gate", "adopt", "rollback", "lockbox", "audit", "note"})
PREREG_REQUIRED = ("hypothesis", "single_change", "mechanism", "expected_gates", "config_hash", "snapshot_id", "code_sha")
STRATEGY_FAMILY = re.compile(r"^F[1-4]")


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def record_hash(prev_hash: str, record_without_hash: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + "\n" + canonical(record_without_hash)).encode("utf-8")).hexdigest()


def verify_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Chain check. ``first_bad_seq`` = the line index (0-based = expected seq) of the first bad record."""
    prev = GENESIS_PREV
    seen_prereg: set[str] = set()
    if not records:
        return {"ok": False, "n": 0, "head_seq": -1, "head_hash": "", "first_bad_seq": 0, "error": "ledger is empty"}
    for i, rec in enumerate(records):
        err = None
        if not isinstance(rec, dict) or set(rec) != KEYS:
            err = f"line {i + 1}: keys differ from {sorted(KEYS)}"
        elif rec["seq"] != i:
            err = f"line {i + 1}: seq {rec['seq']} != {i} (reordered or deleted line)"
        elif rec["kind"] not in KINDS:
            err = f"line {i + 1}: unknown kind {rec['kind']!r}"
        elif (i == 0) != (rec["kind"] == "genesis"):
            err = f"line {i + 1}: genesis must be exactly the first record"
        elif rec["prev_hash"] != prev:
            err = f"line {i + 1}: prev_hash mismatch (chain broken)"
        elif record_hash(prev, {k: v for k, v in rec.items() if k != "hash"}) != rec["hash"]:
            err = f"line {i + 1}: hash mismatch (record rewritten)"
        elif rec["kind"] == "prereg":
            missing = [k for k in PREREG_REQUIRED if k not in rec["payload"]]
            if missing or not rec["trial_id"] or rec["trial_id"] in seen_prereg:
                err = f"line {i + 1}: invalid prereg (missing {missing} / empty or duplicate trial_id)"
            seen_prereg.add(rec["trial_id"])
        if err:
            return {"ok": False, "n": i, "head_seq": i - 1, "head_hash": prev, "first_bad_seq": i, "error": err}
        prev = rec["hash"]
    return {"ok": True, "n": len(records), "head_seq": records[-1]["seq"], "head_hash": prev, "first_bad_seq": None,
            "error": None}


def scored_trials(records: list[dict[str, Any]]) -> dict[str, int]:
    """``n_trials`` = strategy preregs (families F1-F4; the judge's ``count_trials`` excludes INFRA-*);
    ``n_scored`` = those with at least one ``gate`` record (the N the honesty banner shows)."""
    pre = {r["trial_id"] for r in records if r.get("kind") == "prereg" and STRATEGY_FAMILY.match(str(r.get("family", "")))}
    gated = {r["trial_id"] for r in records if r.get("kind") == "gate" and r.get("trial_id") in pre}
    return {"n_trials": len(pre), "n_scored": len(gated)}


class LedgerService:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._sig: tuple[int, int] | None = None
        self._records: list[dict[str, Any]] = []
        self._parse_error: str | None = None

    def records(self) -> list[dict[str, Any]]:
        try:
            st = self.path.stat()
        except OSError:
            self._records, self._sig, self._parse_error = [], None, f"ledger not found: {self.path}"
            return []
        sig = (st.st_size, st.st_mtime_ns)
        with self._lock:
            if sig != self._sig:
                recs: list[dict[str, Any]] = []
                self._parse_error = None
                for n, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
                    try:
                        recs.append(json.loads(line))
                    except json.JSONDecodeError as e:
                        self._parse_error = f"line {n}: malformed JSON ({e})"
                        break
                self._records, self._sig = recs, sig
            return self._records

    def verify(self) -> dict[str, Any]:
        recs = self.records()
        res = verify_records(recs)
        if self._parse_error and res["ok"]:
            res.update(ok=False, first_bad_seq=len(recs), error=self._parse_error)
        res.update(scored_trials(recs))
        return res

    def query(self, kind: str | None, family: str | None, trial_id: str | None) -> list[dict[str, Any]]:
        out = self.records()
        if kind:
            out = [r for r in out if r.get("kind") == kind]
        if family:
            out = [r for r in out if str(r.get("family", "")).startswith(family)]
        if trial_id:
            out = [r for r in out if r.get("trial_id") == trial_id]
        return out
