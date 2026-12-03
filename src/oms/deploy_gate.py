"""Deployment consistency gate, the "Knight test" (Rubric C9).

Knight Capital, 1 Aug 2012 (SEC Rel. No. 34-70694): one of eight SMARS servers kept old code, a
repurposed flag woke the retired "Power Peg" path, and no second technician reviewed the deploy.
Trading may only be enabled through :meth:`DeployGate.authorize`, which refuses when ANY of:

* an expected node did not report, or an unexpected node did;
* a node's build id differs from the manifest;
* any node's file hash differs from the manifest (missing, extra or changed code/config file);
* a node sets a flag that is retired (dead code path) or unknown to the manifest (repurposed flag),
  or a live flag's value differs from the manifest;
* a forbidden (dead) symbol is defined in any deployed Python file on any node;
* the manifest lacks two distinct human approvals (a deployer and a different reviewer).

On success it issues a single-use :class:`EnableTicket` (HMAC with a per-process secret) that
:meth:`src.oms.risk_gateway.RiskGateway.enable_trading` verifies with :func:`verify_ticket`.
"""

from __future__ import annotations

import ast
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

AuditAppend = Callable[[str, dict], None]

_SECRET = secrets.token_bytes(32)
_USED_NONCES: set[str] = set()
_AUTOMATED = {"", "system", "auto", "automatic", "ci", "bot", "cron", "deploy_bot"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hash_tree(root: str | Path, relpaths: Iterable[str]) -> dict[str, str]:
    """``{relpath: sha256}`` for the listed files under ``root``; a missing file hashes to ``MISSING``."""
    root = Path(root)
    out = {}
    for rel in relpaths:
        p = root / rel
        out[rel] = sha256_file(p) if p.is_file() else "MISSING"
    return out


def defined_symbols(root: str | Path, relpaths: Iterable[str]) -> frozenset[str]:
    """Every function/class name defined in the listed ``.py`` files (AST, no import)."""
    names: set[str] = set()
    for rel in relpaths:
        p = Path(root) / rel
        if not (rel.endswith(".py") and p.is_file()):
            continue
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
    return frozenset(names)


@dataclass(frozen=True)
class Approval:
    name: str
    role: str  # "deployer" | "reviewer"


@dataclass(frozen=True)
class DeployManifest:
    build_id: str
    files: Mapping[str, str]  # relpath -> sha256
    nodes: tuple[str, ...]
    flags: Mapping[str, bool] = field(default_factory=dict)  # live flags and their expected values
    retired_flags: frozenset[str] = frozenset()  # flags whose code paths were removed: must not exist anywhere
    forbidden_symbols: frozenset[str] = frozenset()  # dead code paths that must not be defined anywhere
    approvals: tuple[Approval, ...] = ()

    def digest(self) -> str:
        body = {
            "build_id": self.build_id,
            "files": dict(sorted(self.files.items())),
            "nodes": list(self.nodes),
            "flags": dict(sorted(self.flags.items())),
            "retired_flags": sorted(self.retired_flags),
            "forbidden_symbols": sorted(self.forbidden_symbols),
            "approvals": [(a.name, a.role) for a in self.approvals],
        }
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

    @classmethod
    def build(cls, root: str | Path, relpaths: Iterable[str], **kw: Any) -> "DeployManifest":
        rel = list(relpaths)
        return cls(files=hash_tree(root, rel), **kw)


@dataclass(frozen=True)
class NodeReport:
    node_id: str
    build_id: str
    files: Mapping[str, str]
    flags: Mapping[str, bool]
    symbols: frozenset[str] = frozenset()

    @classmethod
    def from_dir(cls, node_id: str, root: str | Path, relpaths: Iterable[str], *, build_id: str, flags: Mapping[str, bool]) -> "NodeReport":
        rel = list(relpaths)
        return cls(node_id, build_id, hash_tree(root, rel), dict(flags), defined_symbols(root, rel))


@dataclass(frozen=True)
class EnableTicket:
    build_id: str
    manifest_digest: str
    issued_at: float
    nonce: str
    mac: str


@dataclass(frozen=True)
class GateDecision:
    ok: bool
    problems: tuple[str, ...]
    ticket: EnableTicket | None


def _mac(build_id: str, digest: str, issued_at: float, nonce: str) -> str:
    msg = f"{build_id}|{digest}|{issued_at!r}|{nonce}".encode()
    return hmac.new(_SECRET, msg, hashlib.sha256).hexdigest()


def verify_ticket(ticket: Any) -> tuple[bool, str]:
    """Valid iff issued by this process's DeployGate, untampered and not used before. Consumes it."""
    if not isinstance(ticket, EnableTicket):
        return False, "not an EnableTicket"
    want = _mac(ticket.build_id, ticket.manifest_digest, ticket.issued_at, ticket.nonce)
    if not hmac.compare_digest(want, ticket.mac):
        return False, "bad ticket signature"
    if ticket.nonce in _USED_NONCES:
        return False, "ticket already used"
    _USED_NONCES.add(ticket.nonce)
    return True, f"build {ticket.build_id}"


class DeployGate:
    def __init__(self, audit_append: AuditAppend | None = None) -> None:
        self.audit_append: AuditAppend = audit_append if audit_append is not None else (lambda k, p: None)

    @staticmethod
    def problems(manifest: DeployManifest, reports: Iterable[NodeReport]) -> list[str]:
        reps = list(reports)
        out: list[str] = []
        names = [a.name.strip().lower() for a in manifest.approvals]
        deployers = {a.name.strip().lower() for a in manifest.approvals if a.role == "deployer"}
        reviewers = {a.name.strip().lower() for a in manifest.approvals if a.role == "reviewer"}
        if any(n in _AUTOMATED for n in names):
            out.append("approval: automated principal cannot approve a deploy")
        if not deployers or not (reviewers - deployers):
            out.append("approval: needs a deployer and a DIFFERENT human reviewer")

        seen: dict[str, int] = {}
        for r in reps:
            seen[r.node_id] = seen.get(r.node_id, 0) + 1
        for n in manifest.nodes:
            if n not in seen:
                out.append(f"node {n}: did not report")
        for n, c in seen.items():
            if n not in manifest.nodes:
                out.append(f"node {n}: not in manifest")
            if c > 1:
                out.append(f"node {n}: reported {c} times")

        for r in reps:
            if r.build_id != manifest.build_id:
                out.append(f"node {r.node_id}: build {r.build_id} != {manifest.build_id}")
            for rel in sorted(set(manifest.files) | set(r.files)):
                want, got = manifest.files.get(rel), r.files.get(rel)
                if want is None:
                    out.append(f"node {r.node_id}: unexpected file {rel}")
                elif got != want:
                    out.append(f"node {r.node_id}: hash mismatch {rel} ({(got or 'MISSING')[:12]} != {want[:12]})")
            for flag, val in sorted(r.flags.items()):
                if flag in manifest.retired_flags:
                    out.append(f"node {r.node_id}: retired flag {flag} present (dead code path)")
                elif flag not in manifest.flags:
                    out.append(f"node {r.node_id}: unknown flag {flag} (possible repurposed flag)")
                elif bool(val) != bool(manifest.flags[flag]):
                    out.append(f"node {r.node_id}: flag {flag}={val} != manifest {manifest.flags[flag]}")
            for flag in sorted(set(manifest.flags) - set(r.flags)):
                out.append(f"node {r.node_id}: flag {flag} missing")
            for sym in sorted(r.symbols & manifest.forbidden_symbols):
                out.append(f"node {r.node_id}: dead code path {sym} is deployed")
        return out

    def authorize(self, manifest: DeployManifest, reports: Iterable[NodeReport]) -> GateDecision:
        reps = list(reports)
        probs = self.problems(manifest, reps)
        ticket = None
        if not probs:
            issued, nonce = time.time(), secrets.token_hex(16)
            digest = manifest.digest()
            ticket = EnableTicket(manifest.build_id, digest, issued, nonce, _mac(manifest.build_id, digest, issued, nonce))
        self.audit_append(
            "deploy_gate",
            {
                "build_id": manifest.build_id,
                "manifest_digest": manifest.digest(),
                "nodes": [r.node_id for r in reps],
                "ok": not probs,
                "problems": probs,
            },
        )
        return GateDecision(not probs, tuple(probs), ticket)
