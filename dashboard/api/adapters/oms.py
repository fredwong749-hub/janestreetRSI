"""OMS: the lifecycle model and in-process paper sessions (``WiredOms.build`` + ``SimExchangeLink``/``SimVenue``).

A session is the player's own object graph (risk gateway -> core book -> sim venue, one hash-chained audit log) with a
JSONL mirror under ``dashboard/var/oms/<session>/audit.jsonl``. Trading is enabled with a deploy-gate ticket issued
in-process for build ``dashboard-sim-<id>`` (two named approvals labelled as the dashboard's paper session). The
sim venue never fills by itself, so the dashboard fills on submit: a MARKET order fills in full at the session's
reference price; a LIMIT order fills at its limit if it crosses the reference (buy limit >= ref, sell limit <= ref),
otherwise it rests until cancelled. Reference prices are synthetic (default ES 4000, VX 20: the values of the
player's own OMS tests), never market data.
"""
from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import fields as dc_fields
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

DEFAULT_REF_PRICES = {"ES": 4000.0, "VX": 20.0}
_SID = re.compile(r"^s-[0-9a-f]{10}$")


def _status_name(s: Any) -> str:
    return getattr(s, "name", str(s))


def risk_checks_table() -> list[dict[str, str]]:
    """The check table of ``src.oms.risk_gateway``'s module docstring (``name   description`` rows)."""
    from src.oms import risk_gateway

    doc = risk_gateway.__doc__ or ""
    out = []
    for line in doc.splitlines():
        m = re.match(r"^([a-z_]+)\s{2,}(.+)$", line)
        if m:
            out.append({"name": m.group(1), "description": m.group(2).strip()})
    return out


def oms_model(repo: Path) -> dict[str, Any]:
    from src.oms import exec_algos
    from src.oms.state_machine import transition_triples
    from src.oms.types import FIX_TAGS, TERMINAL, ExecType, OrdStatus

    def ev(k: Any) -> str:
        return k.name if isinstance(k, ExecType) else str(k)

    tr = [{"from": f.name, "event": ev(k), "to": t.name} for f, k, t in transition_triples()]
    algos = [n for n in ("twap", "vwap", "pov") if callable(getattr(exec_algos, n, None))]
    return {
        "states": [s.name for s in OrdStatus],
        "transitions": tr,
        "terminal": sorted(s.name for s in TERMINAL),
        "fix_tags": dict(FIX_TAGS),
        "risk_checks": risk_checks_table(),
        "limits": yaml.safe_load((repo / "configs" / "risk.yaml").read_text()),
        "exec_algos": algos,
        "state_names": {s.name: s.value for s in OrdStatus},
        "event_names": {e.name: e.value for e in ExecType},
    }


def candidate_info(repo: Path, catalog: Path) -> dict[str, Any]:
    from src.oms.deploy_gate import DeployManifest, EnableTicket

    c = yaml.safe_load((catalog / "oms_contract.yaml").read_text())
    live_p = repo / "CANDIDATE.yaml"
    live = yaml.safe_load(live_p.read_text()) if live_p.is_file() else None
    return {
        "contract": c["candidate_fields"],
        "example_yaml": c["example_yaml"],
        "live": live,
        "deploy_gate": {"fields": [f.name for f in dc_fields(DeployManifest)]},
        "enable_ticket": {"fields": [f.name for f in dc_fields(EnableTicket)]},
        "prereg_fields": c.get("prereg_fields"),
    }


class SimSession:
    def __init__(self, sid: str, root: Path, repo: Path, seed: int | None, ref_prices: dict[str, float] | None) -> None:
        from src.oms.audit import AuditLog
        from src.oms.deploy_gate import Approval, DeployGate, DeployManifest, NodeReport
        from src.oms.risk_gateway import RiskLimits, resolve_instrument_key
        from src.oms.wiring import SimExchangeLink, WiredOms

        self.sid = sid
        self.dir = root / sid
        self.dir.mkdir(parents=True, exist_ok=True)
        self.created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.seed = seed
        self.ref_prices = dict(ref_prices or DEFAULT_REF_PRICES)
        self.lock = threading.RLock()
        self.events: list[dict[str, Any]] = []
        self.orders: dict[str, dict[str, Any]] = {}
        self.fills: list[dict[str, Any]] = []
        self.kill_triggered = False
        self._n = 0
        self._audit_seen = 0
        costs_path = repo / "configs" / "costs.yaml"
        limits = RiskLimits.from_yaml(repo / "configs" / "risk.yaml", costs_path)
        costs_cfg = yaml.safe_load(costs_path.read_text())
        mult = {}
        for inst in self.ref_prices:
            key = resolve_instrument_key(inst, costs_cfg)
            if key in limits.instruments:
                mult[inst] = Decimal(repr(limits.instruments[key].multiplier))
        self.audit_path = self.dir / "audit.jsonl"
        self.log = AuditLog(self.audit_path)
        self.link = SimExchangeLink()
        self.w = WiredOms.build(self.log, limits, self.link, multipliers=mult, costs_path=costs_path)
        for inst, px in self.ref_prices.items():
            self.w.gateway.set_reference_price(inst, float(px))
        build = f"dashboard-sim-{sid}"
        m = DeployManifest(build_id=build, files={}, nodes=("dashboard",),
                           approvals=(Approval("dashboard-sim-deployer", "deployer"), Approval("dashboard-sim-reviewer", "reviewer")))
        d = DeployGate(audit_append=self.w.audit_append).authorize(m, [NodeReport("dashboard", build, {}, {})])
        if not d.ok:
            raise RuntimeError(f"sim deploy ticket refused: {d.problems}")
        self.w.enable_trading(d.ticket)
        (self.dir / "session.json").write_text(json.dumps({"session_id": sid, "created_at": self.created_at,
                                                           "seed": seed, "ref_prices": self.ref_prices}, indent=1))
        self._emit_audit()

    # ------------------------------------------------------------------ events
    def _emit(self, typ: str, data: dict[str, Any]) -> None:
        self.events.append({"n": len(self.events), "type": typ, "data": data})

    def _emit_audit(self) -> None:
        recs = self.log.records()
        for r in recs[self._audit_seen:]:
            self._emit("audit", {"seq": r.seq, "kind": r.kind, "hash": r.hash})
        self._audit_seen = len(recs)

    # ------------------------------------------------------------------ actions
    def submit(self, instrument: str, side: str, qty: int, typ: str, limit_price: float | None, tag: str | None) -> dict[str, Any]:
        from src.oms.risk_gateway import OrderIntent

        with self.lock:
            self._n += 1
            oid = f"{self.sid}-o{self._n}"
            ot = "MARKET" if typ == "market" else "LIMIT"
            intent = OrderIntent(oid, instrument, side, float(qty), ot, None if ot == "MARKET" else limit_price)
            dec = self.w.submit(intent)
            checks = [{"name": c.name, "ok": bool(c.passed), "observed": _js(c.value), "limit": _js(c.limit),
                       "detail": c.detail} for c in dec.checks]
            self._emit("risk", {"order_id": oid, "ok": dec.accepted, "failed": list(dec.failed)})
            row = {"order_id": oid, "instrument": instrument, "side": side, "qty": qty, "type": typ,
                   "limit_price": limit_price, "tag": tag, "accepted": dec.accepted, "status": "REJECTED_BY_RISK",
                   "filled_qty": 0, "avg_px": None, "submitted_at": datetime.now(timezone.utc).isoformat()}
            self.orders[oid] = row
            if dec.accepted:
                self.w.pump()
                ref = self.ref_prices.get(instrument)
                px = None
                if ot == "MARKET":
                    px = ref
                elif ref is not None and limit_price is not None and (
                        (side == "BUY" and limit_price >= ref) or (side == "SELL" and limit_price <= ref)):
                    px = limit_price
                if px is not None:
                    v = self.link.venue
                    v.fill(oid, int(qty), Decimal(repr(float(px))))
                    self.w.pump()
                    self.fills.append({"order_id": oid, "instrument": instrument, "side": side, "qty": int(qty),
                                       "price": float(px), "ts": datetime.now(timezone.utc).isoformat()})
                    self._emit("fill", self.fills[-1])
                    self._emit("position", {"instrument": instrument, "qty": self.w.oms.positions.position(instrument)})
                self._refresh(oid)
            self._emit("order", dict(row))
            self._emit_audit()
            return {"order_id": oid, "risk_decision": {"ok": dec.accepted, "checks": checks}, "status": row["status"]}

    def _refresh(self, oid: str) -> None:
        row = self.orders[oid]
        if not row["accepted"]:
            return
        st = self.w.state(oid)
        row["status"] = _status_name(st.ord_status)
        row["filled_qty"] = int(st.cum_qty)
        row["avg_px"] = float(st.avg_px) if st.cum_qty else None

    def cancel(self, oid: str) -> dict[str, Any]:
        with self.lock:
            if oid not in self.orders:
                raise KeyError(oid)
            row = self.orders[oid]
            if not row["accepted"]:
                return {"ok": False, "status": row["status"]}
            dec = self.w.cancel(oid, reason="dashboard")
            self.w.pump()
            self._refresh(oid)
            self._emit("order", dict(row))
            self._emit_audit()
            return {"ok": bool(dec.accepted), "status": row["status"]}

    def kill(self) -> dict[str, Any]:
        with self.lock:
            self.w.cancel_all("dashboard kill switch", actor="dashboard")
            self.w.gateway.halt("KILL_SWITCH:dashboard", source="dashboard")
            self.w.pump()
            for oid in self.orders:
                self._refresh(oid)
                self._emit("order", dict(self.orders[oid]))
            self.kill_triggered = True
            self._emit_audit()
            return {"ok": True}

    # ------------------------------------------------------------------ views
    def positions(self) -> list[dict[str, Any]]:
        pos: dict[str, tuple[int, float]] = {}
        for f in self.fills:
            q, avg = pos.get(f["instrument"], (0, 0.0))
            dq = f["qty"] if f["side"] == "BUY" else -f["qty"]
            nq = q + dq
            if q == 0 or (q > 0) == (dq > 0):
                avg = (avg * abs(q) + f["price"] * abs(dq)) / abs(nq) if nq else 0.0
            elif nq == 0:
                avg = 0.0
            elif (nq > 0) != (q > 0):
                avg = f["price"]
            pos[f["instrument"]] = (nq, avg)
        keeper = self.w.oms.positions.positions()
        out = []
        for inst in sorted(set(keeper) | {k for k, (q, _) in pos.items() if q}):
            q = int(keeper.get(inst, 0))
            out.append({"instrument": inst, "qty": q, "avg_px": pos.get(inst, (0, None))[1] if q else None})
        return out

    def info(self) -> dict[str, Any]:
        with self.lock:
            recs = self.log.records()
            head = recs[-1] if recs else None
            state = "killed" if self.kill_triggered else ("trading" if self.w.gateway.trading_enabled else "disabled")
            return {"session_id": self.sid, "created_at": self.created_at, "state": state, "n_orders": len(self.orders),
                    "n_fills": len(self.fills), "positions": self.positions(),
                    "cash": float(self.w.oms.positions.cash()),
                    "kill_switch": {"armed": True, "triggered": self.kill_triggered},
                    "audit_head": {"seq": head.seq if head else -1, "hash": head.hash if head else ""},
                    "ref_prices": self.ref_prices}


def _js(v: Any) -> Any:
    if isinstance(v, (frozenset, set, tuple)):
        return list(v)
    if isinstance(v, float) and v != v:
        return None
    if isinstance(v, (str, int, float, bool, list, dict)) or v is None:
        return v
    return repr(v)


def audit_rows(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            d = json.loads(line)
            out.append({"seq": d["seq"], "ts_ns": d["ts_ns"], "kind": d["kind"], "payload": d["payload"],
                        "prev_hash": d["prev_hash"], "hash": d["hash"]})
    return out


class OmsService:
    def __init__(self, repo: Path, var: Path, catalog: Path) -> None:
        self.repo = repo
        self.root = var / "oms"
        self.root.mkdir(parents=True, exist_ok=True)
        self.catalog = catalog
        self.sessions: dict[str, SimSession] = {}
        self._lock = threading.Lock()

    def create(self, seed: int | None, ref_prices: dict[str, float] | None) -> str:
        sid = f"s-{uuid.uuid4().hex[:10]}"
        s = SimSession(sid, self.root, self.repo, seed, ref_prices)
        with self._lock:
            self.sessions[sid] = s
        return sid

    def get(self, sid: str) -> SimSession:
        s = self.sessions.get(sid)
        if s is None:
            raise KeyError(sid)
        return s

    def audit_path(self, sid: str) -> Path:
        if not _SID.match(sid):
            raise KeyError(sid)
        p = self.root / sid / "audit.jsonl"
        if sid not in self.sessions and not p.is_file():
            raise KeyError(sid)
        return p

    def archived_info(self, sid: str) -> dict[str, Any]:
        p = self.audit_path(sid)
        rows = audit_rows(p)
        meta_p = self.root / sid / "session.json"
        meta = json.loads(meta_p.read_text()) if meta_p.is_file() else {}
        n_fills = sum(1 for r in rows if r["kind"] == "report" and r["payload"].get("outcome") == "applied"
                      and str((r["payload"].get("message") or {}).get("exec_type")) in ("F", "1", "2"))
        return {"session_id": sid, "created_at": meta.get("created_at", ""), "state": "archived",
                "n_orders": sum(1 for r in rows if r["kind"] == "new_order"), "n_fills": n_fills, "positions": [],
                "cash": 0.0, "kill_switch": {"armed": False, "triggered": any(r["kind"] == "kill" for r in rows)},
                "audit_head": {"seq": rows[-1]["seq"] if rows else -1, "hash": rows[-1]["hash"] if rows else ""},
                "ref_prices": meta.get("ref_prices")}

    def list(self) -> list[dict[str, Any]]:
        out = [s.info() for s in self.sessions.values()]
        live = set(self.sessions)
        for d in sorted(self.root.iterdir()) if self.root.is_dir() else []:
            if d.is_dir() and _SID.match(d.name) and d.name not in live and (d / "audit.jsonl").is_file():
                out.append(self.archived_info(d.name))
        out.sort(key=lambda x: x["created_at"], reverse=True)
        return out

    def info(self, sid: str) -> dict[str, Any]:
        s = self.sessions.get(sid)
        return s.info() if s is not None else self.archived_info(sid)

    def verify(self, sid: str) -> dict[str, Any]:
        from src.oms.audit import verify_file

        p = self.audit_path(sid)
        rows = audit_rows(p)
        res = verify_file(p)
        return {"ok": res.ok, "n": res.n_records, "head_hash": rows[-1]["hash"] if rows else "",
                "first_bad_seq": res.first_bad_seq, "reason": res.reason or None}
