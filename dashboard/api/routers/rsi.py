"""RSI tracker endpoints (DASH-RSI-001; docs/dashboard/RSI-TRACKER.md). All read-only; the client polls every 5-10 s.

``/api/rsi/architecture``  the two loops as a graph (outer nodes, inner step nodes with counts and the current step of
                           every in-flight version, zone rows with sample counts and the per-version events)
``/api/rsi/evolution``     versions grouped by harness revision, parent edges, status and score
``/api/rsi/live``          the in-flight round: step timeline, running eval.rsi processes, hub agents, message log
``/api/rsi/journal``       rsi/journal.jsonl with the chain check
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends

from dashboard.api.adapters.rsi import AUDIT_EVERY, ROLES, STEPS, RsiPaths, RsiService
from dashboard.api.routers import overview as ov
from dashboard.api.services import Services, svc

router = APIRouter(prefix="/api/rsi", tags=["rsi"])

_svc_lock = threading.Lock()
_svc_by_repo: dict[str, RsiService] = {}


def rsi_service(s: Services = Depends(svc)) -> RsiService:
    key = str(s.settings.repo)
    with _svc_lock:
        if key not in _svc_by_repo:
            _svc_by_repo[key] = RsiService(RsiPaths.resolve(s.settings.repo))
        return _svc_by_repo[key]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------------------------------------- hub (cached)
HUB_CACHE_S = 2.0
_hub: dict[str, Any] = {"t": -1e18, "v": None}
_hub_lock = threading.Lock()


def hub_activity() -> tuple[dict[str, Any] | None, str | None]:
    now = time.monotonic()
    with _hub_lock:
        if now - _hub["t"] < HUB_CACHE_S and _hub["v"] is not None:
            return _hub["v"]
        try:
            v: tuple[dict[str, Any] | None, str | None] = (ov.hub_fetch(ov.HUB_URL), None)
        except Exception as e:  # noqa: BLE001 — hub down: the tracker shows it, never a 5xx
            v = (None, f"{type(e).__name__}: {e}"[:300])
        _hub.update(t=now, v=v)
        return v


def agent_role(name: str) -> str:
    n = name.lower()
    if n.startswith("rsi-round"):
        return "proposer"
    if n.startswith("rsi-critic"):
        return "critic"
    if n.startswith("judge-rsi") or n.startswith("judge-"):
        return "judge engineer"
    if n.startswith("player-rsi"):
        return "player engineer"
    if n.startswith("audit-rsi"):
        return "auditor"
    if n.startswith("dash-"):
        return "dashboard"
    if "janestreet" in n or n.startswith("coord") or n.endswith("#main"):
        return "coordinator"
    return "worker"


def hub_agents(act: dict[str, Any] | None, limit: int = 24) -> list[dict[str, Any]]:
    if not act:
        return []
    last_msg: dict[str, dict[str, Any]] = {}
    for m in act.get("messages") or []:
        last_msg[str(m.get("sender"))] = m
    out = []
    for a in act.get("agents") or []:
        status = str(a.get("status") or "unknown")
        name = str(a.get("name") or "?")
        if status == "gone":
            continue
        tx = a.get("tx") or {}
        orca = a.get("orca") or {}
        lm = last_msg.get(name)
        out.append({
            "name": name, "role": agent_role(name), "status": status, "model": tx.get("model"),
            "task": ov._clip(orca.get("title") or tx.get("title"), 120),
            "last_tool": tx.get("last_tool"), "last_text": ov._clip(tx.get("last_text"), 200),
            "age_s": float(a["age"]) if isinstance(a.get("age"), (int, float)) else None,
            "last_message": {"ts": lm.get("ts"), "type": lm.get("type"), "text": ov._clip(lm.get("text"), 200)} if lm else None,
        })
    rank = {"working": 0, "waiting": 1, "idle": 2}
    rsi_first = {"proposer": 0, "critic": 1, "coordinator": 2, "judge engineer": 3, "player engineer": 3, "auditor": 3}
    out.sort(key=lambda r: (rank.get(r["status"], 3), rsi_first.get(r["role"], 5),
                            r["age_s"] if r["age_s"] is not None else 1e18, r["name"]))
    return out[:limit]


def hub_messages(act: dict[str, Any] | None, n: int = 50) -> list[dict[str, Any]]:
    msgs = sorted((act or {}).get("messages") or [], key=lambda m: int(m.get("id") or 0))[-n:]
    return [{"id": m.get("id"), "ts": m.get("ts"), "from": m.get("sender"), "to": m.get("recipient"),
             "type": m.get("type"), "subject": ov._clip(m.get("text"), 240), "reply_to": m.get("reply_to")}
            for m in reversed(msgs)]


# ------------------------------------------------------------------------------------------------- ledger (rsi)
def ledger_rsi(s: Services, n: int = 12) -> list[dict[str, Any]]:
    out = []
    try:
        recs = s.ledger.records()
    except Exception:  # noqa: BLE001
        return out
    for r in recs:
        if r.get("kind") not in ("note", "prereg", "gate", "adopt", "audit"):
            continue
        blob = json.dumps(r.get("payload") or {}, ensure_ascii=False)
        if not re.search(r"\brsi\b|RSI-|rsi/|journal", blob, re.I):
            continue
        out.append({"seq": r.get("seq"), "ts": r.get("ts"), "kind": r.get("kind"), "trial_id": r.get("trial_id"),
                    "text": ov._clip(blob, 220)})
    return out[-n:][::-1]


# ------------------------------------------------------------------------------------------------- outer loop
def outer_loop(rsi: RsiService, s: Services, model: dict[str, Any]) -> list[dict[str, Any]]:
    revs = rsi.revisions()
    cur = revs[-1]
    rounds = [r for r in model["journal"] if str(r.get("rules_revision") or "H1") == cur["id"]]
    n_rounds = len(rounds)
    next_audit = (n_rounds // AUDIT_EVERY + 1) * AUDIT_EVERY
    audits = [r for r in ledger_rsi(s, 200) if r["kind"] == "audit"]
    proposals = [r for r in revs if r.get("status") and re.search(r"propos", str(r["status"]), re.I)
                 and not re.search(r"adopted", str(r["status"]), re.I)]
    adopted = [r for r in revs if r.get("status") and re.search(r"adopted", str(r["status"]), re.I)]
    return [
        {"id": "auditor", "label": "Auditor", "state": "waiting" if n_rounds < next_audit else "due",
         "lines": [f"every {AUDIT_EVERY} rounds · {n_rounds} under {cur['id']}",
                   f"next at round {next_audit}" + (f" · last audit seq {audits[0]['seq']}" if audits else " · none yet")]},
        {"id": "proposal", "label": "Proposal", "state": "open" if proposals else "none",
         "lines": [f"{len(proposals)} open", "agents and audits propose"]},
        {"id": "decision", "label": "Decision", "state": "done" if adopted else "waiting",
         "lines": ["the human", f"adopted {adopted[-1]['id']} {adopted[-1].get('date') or ''}".strip() if adopted else "nothing adopted"]},
        {"id": "engineer", "label": "Engineer", "state": "done" if adopted else "waiting",
         "lines": [f"applied {adopted[-1]['id']}" if adopted else "—", "judge + player build tasks"]},
        {"id": "harness", "label": f"Harness {cur['id']}", "state": "in_force", "revision": cur["id"],
         "lines": ["in force" + (f" · since {cur['date']}" if cur.get("date") else ""), ov._clip(cur.get("title"), 80) or ""]},
    ]


def round_chain(v: dict[str, Any] | None, procs_for: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The Analysis strip: proposer → critic → runner steps → gate → record for one round."""
    if not v:
        return []
    by = {x["id"]: x for x in v["steps"]}

    def node(kind: str, label: str, who: str, step: str | None, state: str | None = None) -> dict[str, Any]:
        st = by.get(step, {}) if step else {}
        return {"kind": kind, "label": label, "who": who, "step": step, "state": state or st.get("state", "pending"),
                "line": st.get("line"), "ts": st.get("ts"), "elapsed_s": st.get("elapsed_s")}

    vis = by.get("visibility", {})
    return [
        node("version", v["id"], f"parent {v.get('parent') or '—'}", None, "pass"),
        node("proposer", "proposer", str(v.get("author") or ROLES["proposer"]["who"]), "propose"),
        node("critic", "critic", ov._clip(vis.get("who"), 60) or ROLES["critic"]["who"], "visibility"),
        *[node("runner", s, "python -m eval.rsi " + s, s) for s in ("lint", "smoke", "early", "explore", "decide", "rerun")],
        node("gate", "gate", ROLES["evaluator"]["who"], "gate"),
        node("record", "record", "rsi/journal.jsonl", "record"),
    ]


# ------------------------------------------------------------------------------------------------- endpoints
@router.get("/architecture")
def architecture(s: Services = Depends(svc), rsi: RsiService = Depends(rsi_service)) -> dict[str, Any]:
    m = rsi.model()
    vs = m["versions"]
    flight = rsi.in_flight(vs)
    champ = next((v for v in vs if v["id"] == m["champion"]), None)
    inner = []
    for st in STEPS:
        through = [v["id"] for v in vs if not v["reference"]
                   and next(x for x in v["steps"] if x["id"] == st["id"])["state"] in ("pass", "fail")]
        here = [{"version": v["id"], "state": next(x for x in v["steps"] if x["id"] == st["id"])["state"]}
                for v in flight if v["current_step"] == st["id"]]
        inner.append({**st, "role_label": ROLES[st["role"]]["label"], "who": ROLES[st["role"]]["who"],
                      "model": ROLES[st["role"]]["model"], "count": len(through), "current": here})
    events = rsi.events(vs)
    chain_v = flight[-1] if flight else (next((v for v in vs if v["id"] == str(m["journal"][-1].get("version"))), None)
                                         if m["journal"] else None)
    return {
        "generated_at": _now(), "source": str(rsi.p.player), "split": rsi.p.split,
        "champion": {"id": m["champion"], "score": champ["score"] if champ else None,
                     "title": champ["title"] if champ else None},
        "outer": outer_loop(rsi, s, m),
        "inner": inner,
        "in_flight": [{"id": v["id"], "current_step": v["current_step"], "parent": v["parent"]} for v in flight],
        "zones": rsi.zones(),
        "events": events,
        "chain": {"version": chain_v["id"] if chain_v else None, "nodes": round_chain(chain_v, m["procs"])},
        "not_shown": ["decide / rerun / gate per-sample results (judge-private)", "test zone dates and results (sealed)"],
    }


@router.get("/evolution")
def evolution(rsi: RsiService = Depends(rsi_service)) -> dict[str, Any]:
    m = rsi.model()
    revs = rsi.revisions()
    ids = [r["id"] for r in revs]
    groups: dict[str, list[dict[str, Any]]] = {h: [] for h in ids}
    for v in m["versions"]:
        groups.setdefault(v["rules_revision"], []).append(v)
    order = ids + [h for h in groups if h not in ids]
    nodes = [{k: v[k] for k in ("id", "parent", "title", "hypothesis", "changes", "expected_change", "created",
                                 "author", "rules_revision", "reference", "status", "status_source", "journal_status",
                                 "score", "steps", "current_step", "lesson", "what_happened")} for v in m["versions"]]
    edges = [{"from": v["parent"], "to": v["id"], "accepted": v["status"] in ("champion", "accepted")}
             for v in m["versions"] if v.get("parent")]
    rev_meta = {r["id"]: r for r in revs}
    return {
        "generated_at": _now(), "champion": m["champion"],
        "revisions": [{"id": h, "title": rev_meta.get(h, {}).get("title"), "date": rev_meta.get(h, {}).get("date"),
                       "status": rev_meta.get(h, {}).get("status"), "versions": [v["id"] for v in groups.get(h, [])]}
                      for h in order],
        "nodes": nodes, "edges": edges, "noise": rsi.noise(),
        "score_note": "paired QLIKE difference d = opponent − candidate (> 0: the candidate forecasts better) on the "
                      "deepest zone reached: decide vs the champion (its one agent-visible line), else explore vs the parent",
    }


@router.get("/live")
def live(s: Services = Depends(svc), rsi: RsiService = Depends(rsi_service)) -> dict[str, Any]:
    m = rsi.model()
    flight = rsi.in_flight(m["versions"])
    cur = flight[-1] if flight else None
    act, err = hub_activity()
    return {
        "generated_at": _now(), "champion": m["champion"],
        "round": None if not cur else {
            "version": cur["id"], "parent": cur["parent"], "title": cur["title"], "author": cur["author"],
            "rules_revision": cur["rules_revision"], "current_step": cur["current_step"], "steps": cur["steps"],
            "score": cur["score"]},
        "others_in_flight": [v["id"] for v in flight[:-1]],
        "processes": m["procs"],
        "hub": {"available": act is not None, "error": err, "source": ov.HUB_URL},
        "agents": hub_agents(act),
        "messages": hub_messages(act),
        "tasks": rsi.tasks_lines(8),
        "ledger": ledger_rsi(s),
        "journal_tail": m["journal"][-3:][::-1],
    }


@router.get("/journal")
def journal(rsi: RsiService = Depends(rsi_service)) -> dict[str, Any]:
    recs, ver = rsi.journal()
    return {"generated_at": _now(), "verify": ver, "records": recs[::-1]}
