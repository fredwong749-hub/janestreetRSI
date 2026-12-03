"""Overview tiles and the honesty banners (DESIGN §1.8), every number computed from data at request time."""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, Depends

from dashboard.api.models import HubAgents, Overview
from dashboard.api.services import Services, svc

router = APIRouter(prefix="/api", tags=["overview"])
TOY_STRATEGIES = frozenset({"toy_fixed", "toy_mixed", "infra_d_toy"})


def gate0_passes(records: list[dict[str, Any]]) -> list[str]:
    """Strategy trials (F1-F4) with a ledger ``gate`` record whose payload says gate 0 (or higher) passed."""
    out = []
    for r in records:
        if r.get("kind") != "gate" or not str(r.get("family", ""))[:2] in ("F1", "F2", "F3", "F4"):
            continue
        p = r.get("payload") or {}
        res = str(p.get("result", p.get("verdict", p.get("status", "")))).upper()
        if res in ("PASS", "PASSED", "ADOPT", "OK") or p.get("passed") is True:
            out.append(str(r.get("trial_id")))
    return out


def banners(s: Services, counts: dict[str, int], ver: dict[str, Any], audit: dict[str, Any] | None) -> list[str]:
    out = []
    if audit:
        comp = audit["components"]
        abc_full = all(c in comp and comp[c]["pass"] == comp[c]["total"] for c in "ABC")
        parts = ", ".join(f"{c} {comp[c]['pass']}/{comp[c]['total']}" for c in "ABCD" if c in comp)
        why = ("A/B/C are at full marks, but no strategy has been scored by the frozen evaluator" if abc_full
               else "A/B/C are not all at full marks (CLAUDE.md rule 6)")
        out.append(f"All PnL is UNVALIDATED (player side): latest full frozen audit {audit['file']} ({parts}); {why}.")
    else:
        out.append("All PnL is UNVALIDATED (player side): no full A-D gate audit found in docs/audits/gates.")
    closed = counts.get("killed", 0) + counts.get("closed", 0)
    out.append(f"{closed} hypotheses closed of {counts.get('total', 0)} in the knowledge forest "
               f"({counts.get('alive', 0)} alive, {counts.get('held', 0)} held, {counts.get('blocked', 0)} blocked); "
               f"{ver.get('n_scored', 0)} scored trials, N = {ver.get('n_scored', 0)} "
               f"({ver.get('n_trials', 0)} strategy pre-registrations in the ledger).")
    passed = gate0_passes(s.ledger.records())
    out.append("No model has passed Gate 0." if not passed
               else f"Gate 0 passed in the ledger by: {', '.join(sorted(set(passed)))}.")
    strategies = {r["strategy"] for r in s.registry.list_runs(None, 0, 100000)[0]}
    if not strategies or strategies <= TOY_STRATEGIES:
        n = s.registry.list_runs(None, 0, 1)[1]
        out.append(f"Toy strategies are the only engine runs ({n} runs in the dashboard registry"
                   + (f": {', '.join(sorted(strategies))})." if strategies else ")."))
    else:
        out.append(f"Engine runs include non-toy strategies: {', '.join(sorted(strategies - TOY_STRATEGIES))} (UNVALIDATED).")
    return out


@router.get("/overview", response_model=Overview)
def overview(s: Services = Depends(svc)) -> dict[str, Any]:
    comp = s.manifests.current if s.manifests.ready else None
    counts = s.knowledge.counts()
    ver = s.ledger.verify()
    latest = s.gates.latest(full_only=True)
    audit = None
    if latest:
        name, doc = latest
        audit = {"file": name, "ts": str(doc.get("ts", "")),
                 "components": {c: {"pass": int(v.get("pass", 0)), "total": int(v.get("total", 0))}
                                for c, v in sorted(doc["components"].items())}}
    srcs = comp.sources if comp else {}
    q = comp.quarantine if comp else {}
    running = len(s.registry.list_jobs("running")) + len(s.registry.list_jobs("queued"))
    return {
        "snapshot_id": comp.snapshot_id if comp else None,
        "snapshot_created_at": comp.header.get("created_at") if comp else None,
        "code_sha": comp.header.get("code_sha") if comp else None,
        "tables": len(comp.tables) if comp else 0,
        "rows_total": sum(t.rows for t in comp.tables.values()) if comp else 0,
        "quarantine_rows": int((q or {}).get("rows", 0)),
        "sources": {"real": sum(1 for e in srcs.values() if e.get("kind") == "REAL"),
                    "assumed": sum(1 for e in srcs.values() if e.get("kind") == "ASSUMED")},
        "hypotheses": {"closed": counts.get("killed", 0) + counts.get("closed", 0), "alive": counts.get("alive", 0),
                       "held": counts.get("held", 0), "blocked": counts.get("blocked", 0), "N": int(ver.get("n_scored", 0)),
                       "total": counts.get("total", 0), "killed": counts.get("killed", 0)},
        "ledger": {"head_seq": int(ver.get("head_seq", -1)), "head_hash": str(ver.get("head_hash", "")),
                   "chain_ok": bool(ver.get("ok"))},
        "latest_audit": audit,
        "jobs_running": running,
        "banners": banners(s, counts, ver, audit),
        "manifest_ready": s.manifests.ready,
    }


# --------------------------------------------------------------------------------------------- hub agents (proxy)
#: Orca hub activity feed; read-only, local. Override with DASH_HUB_URL (tests stub the fetcher instead).
HUB_URL = os.environ.get("DASH_HUB_URL", "http://127.0.0.1:8901")
HUB_CACHE_S = 2.0
HUB_TIMEOUT_S = 1.0
TEXT_MAX = 300


def _fetch_hub(url: str, timeout: float = HUB_TIMEOUT_S) -> dict[str, Any]:
    with urllib.request.urlopen(f"{url.rstrip('/')}/api/activity", timeout=timeout) as r:  # noqa: S310 (fixed local URL)
        return json.loads(r.read().decode("utf-8"))


#: replaced in tests; signature (url) -> activity JSON
hub_fetch: Callable[[str], dict[str, Any]] = _fetch_hub
_hub_cache: dict[str, Any] = {"t": -1e18, "v": None}
_hub_lock = threading.Lock()


def _clip(x: Any, n: int = TEXT_MAX) -> str | None:
    if x is None:
        return None
    s = " ".join(str(x).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def hub_agents_payload(activity: dict[str, Any]) -> list[dict[str, Any]]:
    """Live agents only (status != gone), working first, then most recently active."""
    out = []
    for a in activity.get("agents") or []:
        status = str(a.get("status") or "unknown")
        if status == "gone":
            continue
        tx = a.get("tx") or {}
        orca = a.get("orca") or {}
        out.append({
            "name": str(a.get("name") or "?"), "status": status, "kind": a.get("kind"),
            "task": _clip(orca.get("title") or tx.get("title"), 120),
            "last_tool": tx.get("last_tool"), "last_tool_arg": _clip(tx.get("last_tool_arg"), 160),
            "last_text": _clip(tx.get("last_text")),
            "age_s": float(a["age"]) if isinstance(a.get("age"), (int, float)) else None,
            "cpu": float(a["cpu"]) if isinstance(a.get("cpu"), (int, float)) else None,
            "rss_mb": float(a["rss_mb"]) if isinstance(a.get("rss_mb"), (int, float)) else None,
        })
    rank = {"working": 0, "waiting": 1, "idle": 2}
    out.sort(key=lambda r: (rank.get(r["status"], 3), r["age_s"] if r["age_s"] is not None else 1e18, r["name"]))
    return out


@router.get("/overview/agents", response_model=HubAgents)
def overview_agents() -> dict[str, Any]:
    """Live agents from the Orca hub, cached 2 s; when the hub is down: ``available = false`` and the error, never 5xx."""
    now = time.monotonic()
    with _hub_lock:
        if now - _hub_cache["t"] < HUB_CACHE_S and _hub_cache["v"] is not None:
            return _hub_cache["v"]
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            v = {"available": True, "error": None, "source": HUB_URL, "fetched_at": stamp,
                 "agents": hub_agents_payload(hub_fetch(HUB_URL))}
        except Exception as e:  # noqa: BLE001 — hub down / bad JSON: the Overview shows the error, the API stays up
            v = {"available": False, "error": f"{type(e).__name__}: {e}"[:300], "source": HUB_URL, "fetched_at": stamp,
                 "agents": []}
        _hub_cache.update(t=now, v=v)
        return v
