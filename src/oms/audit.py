"""Append-only, hash-chained audit log.

Record (one JSON object per line when persisted)::

    {"seq": int, "ts_ns": int, "kind": str, "payload": {...}, "prev_hash": hex64, "hash": hex64}

``hash = sha256(f"{seq}|{ts_ns}|{kind}|{canonical_json(payload)}|{prev_hash}")``; the first record's
``prev_hash`` is ``GENESIS`` (64 zeros). ``canonical_json`` = sorted keys, compact separators,
Decimal/Enum as strings. ``verify()`` detects any edit, reorder, insertion or deletion in the middle;
a truncated tail is detected only against an external anchor (``verify(expected_head=..)``).

Kinds and required payload keys (``REQUIRED``); any other ``[a-z_]+`` kind is accepted as is:

- ``new_order``      {"order": Order.to_dict()}
- ``cancel_request`` {"cl_ord_id"}
- ``replace_request`` {"cl_ord_id", "new_cl_ord_id", "qty", "price"}
- ``status_query``   {"cl_ord_id"}                      (FIX OrderStatusRequest 35=H)
- ``report``         {"message": msg.to_dict(), "outcome": applied|duplicate|rejected, "reason"}
- ``risk_decision``  {"cl_ord_id", "check", "limit_value", "observed", "decision"}  decision accept|reject
- ``kill``           {"action", "actor"}  (optional "cl_ord_ids": list of orders cancelled)
- ``session_down``   {"reason", "unknown": [cl_ord_id, ...]}
- ``status_confirmed`` {"cl_ord_id"}
- ``recovery_resolved`` {"cl_ord_id", "resolution"}

Other modules log through the plain function ``append(kind, payload)`` (default log, swappable with
``set_default_log``).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Final

GENESIS: Final = "0" * 64

REQUIRED: Final[dict[str, frozenset[str]]] = {
    "new_order": frozenset({"order"}),
    "cancel_request": frozenset({"cl_ord_id"}),
    "replace_request": frozenset({"cl_ord_id", "new_cl_ord_id", "qty", "price"}),
    "status_query": frozenset({"cl_ord_id"}),
    "report": frozenset({"message", "outcome"}),
    "risk_decision": frozenset({"cl_ord_id", "check", "limit_value", "observed", "decision"}),
    "kill": frozenset({"action", "actor"}),
    "session_down": frozenset({"reason", "unknown"}),
    "status_confirmed": frozenset({"cl_ord_id"}),
    "recovery_resolved": frozenset({"cl_ord_id", "resolution"}),
}
_KIND_RE: Final = re.compile(r"^[a-z][a-z0-9_]*$")
#: payload keys whose values name an order (used by reconstruct)
ID_KEYS: Final = ("cl_ord_id", "orig_cl_ord_id", "new_cl_ord_id")


def _default(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    raise TypeError(f"not JSON-serializable: {type(o).__name__}")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_default,
                      allow_nan=False)


def record_hash(seq: int, ts_ns: int, kind: str, payload: dict[str, Any], prev_hash: str) -> str:
    body = f"{seq}|{ts_ns}|{kind}|{canonical_json(payload)}|{prev_hash}"
    return hashlib.sha256(body.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class AuditRecord:
    seq: int
    ts_ns: int
    kind: str
    payload: dict[str, Any]
    prev_hash: str
    hash: str

    def to_json(self) -> str:
        return canonical_json({"seq": self.seq, "ts_ns": self.ts_ns, "kind": self.kind, "payload": self.payload,
                               "prev_hash": self.prev_hash, "hash": self.hash})

    @classmethod
    def from_json(cls, line: str) -> AuditRecord:
        d = json.loads(line)
        return cls(d["seq"], d["ts_ns"], d["kind"], d["payload"], d["prev_hash"], d["hash"])


@dataclass(frozen=True, slots=True)
class VerifyResult:
    ok: bool
    n_records: int
    first_bad_seq: int | None = None
    reason: str = ""


def verify_records(records: Iterable[AuditRecord], expected_head: str | None = None,
                   expected_len: int | None = None) -> VerifyResult:
    prev = GENESIS
    n = 0
    for i, r in enumerate(records):
        n = i + 1
        if r.seq != i:
            return VerifyResult(False, n, i, f"seq {r.seq} at position {i} (reorder/insert/delete)")
        if r.prev_hash != prev:
            return VerifyResult(False, n, i, "prev_hash does not link to the previous record")
        if record_hash(r.seq, r.ts_ns, r.kind, r.payload, r.prev_hash) != r.hash:
            return VerifyResult(False, n, i, "hash mismatch (record edited)")
        prev = r.hash
    if expected_len is not None and n != expected_len:
        return VerifyResult(False, n, n, f"length {n} != anchored length {expected_len} (truncated?)")
    if expected_head is not None and prev != expected_head:
        return VerifyResult(False, n, n, "head hash differs from the anchor (truncated or rewritten)")
    return VerifyResult(True, n)


def ids_in(payload: Any) -> set[str]:
    """All order ids named in a payload (recursive over dicts/lists)."""
    out: set[str] = set()
    if isinstance(payload, dict):
        for k, v in payload.items():
            if k in ID_KEYS and isinstance(v, str):
                out.add(v)
            elif k == "cl_ord_ids" and isinstance(v, list):
                out.update(x for x in v if isinstance(x, str))
            else:
                out |= ids_in(v)
    elif isinstance(payload, list):
        for v in payload:
            out |= ids_in(v)
    return out


def _links(payload: Any) -> list[tuple[str, str]]:
    """(orig, new) id pairs that join a replace chain."""
    out: list[tuple[str, str]] = []
    if isinstance(payload, dict):
        orig = payload.get("orig_cl_ord_id") or (payload.get("cl_ord_id") if "new_cl_ord_id" in payload else None)
        new = payload.get("new_cl_ord_id") or (payload.get("cl_ord_id") if "orig_cl_ord_id" in payload else None)
        if isinstance(orig, str) and isinstance(new, str) and orig != new:
            out.append((orig, new))
        for v in payload.values():
            out += _links(v)
    elif isinstance(payload, list):
        for v in payload:
            out += _links(v)
    return out


def reconstruct_records(records: Iterable[AuditRecord], cl_ord_id: str) -> list[AuditRecord]:
    """Every record about the order chain containing ``cl_ord_id`` (any id of the chain), in log order."""
    recs = list(records)
    chain = {cl_ord_id}
    changed = True
    while changed:
        changed = False
        for r in recs:
            for a, b in _links(r.payload):
                if (a in chain) != (b in chain):
                    chain |= {a, b}
                    changed = True
    return [r for r in recs if ids_in(r.payload) & chain]


class AuditLog:
    """In-memory hash chain, optionally mirrored line-by-line to ``path`` (append mode)."""

    def __init__(self, path: Path | str | None = None, clock: Callable[[], int] | None = None,
                 fsync: bool = False) -> None:
        self._records: list[AuditRecord] = []
        self._path = None if path is None else Path(path)
        self._clock = clock or time.time_ns
        self._fsync = fsync
        if self._path is not None and self._path.exists():
            with self._path.open() as fh:
                self._records = [AuditRecord.from_json(x) for x in fh if x.strip()]

    @classmethod
    def load(cls, path: Path | str, clock: Callable[[], int] | None = None) -> AuditLog:
        """Open an existing file (not verified here: call ``verify()``)."""
        return cls(path, clock)

    def append(self, kind: str, payload: dict[str, Any]) -> AuditRecord:
        if not isinstance(kind, str) or not _KIND_RE.match(kind):
            raise ValueError(f"bad audit kind {kind!r}")
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dict")
        missing = REQUIRED.get(kind, frozenset()) - payload.keys()
        if missing:
            raise ValueError(f"audit {kind} payload missing {sorted(missing)}")
        clean = json.loads(canonical_json(payload))  # freeze a canonical copy (caller can't mutate it later)
        seq = len(self._records)
        prev = self._records[-1].hash if self._records else GENESIS
        ts = int(self._clock())
        rec = AuditRecord(seq, ts, kind, clean, prev, record_hash(seq, ts, kind, clean, prev))
        self._records.append(rec)
        if self._path is not None:
            with self._path.open("a") as fh:
                fh.write(rec.to_json() + "\n")
                fh.flush()
                if self._fsync:
                    import os
                    os.fsync(fh.fileno())
        return rec

    def records(self) -> tuple[AuditRecord, ...]:
        return tuple(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def head(self) -> str:
        return self._records[-1].hash if self._records else GENESIS

    def verify(self, expected_head: str | None = None, expected_len: int | None = None) -> VerifyResult:
        return verify_records(self._records, expected_head, expected_len)

    def reconstruct(self, cl_ord_id: str) -> list[AuditRecord]:
        return reconstruct_records(self._records, cl_ord_id)


def verify_file(path: Path | str, expected_head: str | None = None) -> VerifyResult:
    with Path(path).open() as fh:
        recs = [AuditRecord.from_json(x) for x in fh if x.strip()]
    return verify_records(recs, expected_head)


_default_log = AuditLog()


def default_log() -> AuditLog:
    return _default_log


def set_default_log(log: AuditLog) -> AuditLog:
    """Swap the process-wide log; returns the previous one."""
    global _default_log
    prev, _default_log = _default_log, log
    return prev


def append(kind: str, payload: dict[str, Any]) -> AuditRecord:
    """Plain-function entry point for other OMS modules (risk gateway, kill switch, alerts)."""
    return _default_log.append(kind, payload)
