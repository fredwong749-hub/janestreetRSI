"""RSI tracker (DASH-RSI-001): the two-layer RSI loop of docs/architecture/10 + 11 read from files, read-only.

Sources (never written):

* the player checkout that runs the loop (``rsi/versions/*/version.json``, ``rsi/runs/<id>/*_summary.json`` and
  ``decide_line.json``, ``rsi/journal.jsonl``, ``rsi/noise.json``, ``rsi/HARNESS_REVISIONS.md``, ``TASKS.md``).
  ``rsi/runs`` is git-ignored, so a dashboard running from a worktree reads the main checkout
  (``~/quant/quant-vol-rsi``) unless ``DASH_RSI_PLAYER`` says otherwise;
* the judge repo's zone lists (``eval/rsi/zones/<split>/*.json``; only ``n`` and the strata counts are read);
* the visibility critic's verdicts (``~/quant/ext/rsi-critic/<id>_visibility.json``);
* ``/proc`` for running ``python -m eval.rsi <cmd>`` / ``eval.rsi.gate`` processes.

Deliberately NOT read: the judge-private decide / rerun / gate per-sample files, the test zone's dates (only its
count from the sealed list header), the per-sample ``explore.jsonl`` (8 MB; the summaries carry what is shown).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

MAIN_CHECKOUT = Path.home() / "quant" / "quant-vol-rsi"
JUDGE_DEFAULT = Path.home() / "quant" / "harness-eval-dev"
CRITIC_DEFAULT = Path.home() / "quant" / "ext" / "rsi-critic"

#: inner-loop steps in order (docs/10 §一轮; docs/11 §6). ``role`` = who does it; ``zone`` = the zone it touches.
STEPS: list[dict[str, Any]] = [
    {"id": "parent", "label": "Pick parent", "role": "proposer", "zone": None},
    {"id": "diagnose", "label": "Diagnose", "role": "proposer", "zone": "explore"},
    {"id": "propose", "label": "Propose", "role": "proposer", "zone": None},
    {"id": "lint", "label": "Lint", "role": "runner", "zone": None},
    {"id": "smoke", "label": "Smoke", "role": "runner", "zone": "explore"},
    {"id": "visibility", "label": "Visibility", "role": "critic", "zone": None},
    {"id": "early", "label": "Early elimination", "role": "runner", "zone": "explore"},
    {"id": "explore", "label": "Explore", "role": "runner", "zone": "explore"},
    {"id": "decide", "label": "Decide", "role": "runner", "zone": "decide"},
    {"id": "rerun", "label": "Re-run", "role": "runner", "zone": "decide"},
    {"id": "gate", "label": "Gate", "role": "evaluator", "zone": "gate"},
    {"id": "record", "label": "Record", "role": "coordinator", "zone": None},
]
STEP_IDS = [s["id"] for s in STEPS]
RUNNER_STEPS = ("lint", "smoke", "visibility", "early", "explore", "decide", "rerun", "gate")
#: who plays each role (H1: Orca workers; the runner is the coordinator running eval.rsi; the gate is the judge user)
ROLES: dict[str, dict[str, str]] = {
    "proposer": {"label": "RSI proposer", "who": "Orca worker rsi-round-*", "model": "claude-opus-5-5"},
    "critic": {"label": "Visibility critic", "who": "Orca worker rsi-critic-*", "model": "claude-opus-5-5"},
    "runner": {"label": "Runner", "who": "coordinator · python -m eval.rsi", "model": "code"},
    "evaluator": {"label": "Gate evaluator", "who": "judge user · eval.rsi.gate", "model": "code"},
    "coordinator": {"label": "Coordinator", "who": "journal append", "model": "code"},
}
ZONES: list[dict[str, Any]] = [
    {"id": "explore", "label": "Explore", "sub": "agent and loop", "file": "explore.json"},
    {"id": "decide", "label": "Decide", "sub": "loop; the agent gets one line", "file": "decide.json"},
    {"id": "gate", "label": "Gate", "sub": "evaluator only", "file": "gate.json"},
    {"id": "test", "label": "Test", "sub": "nobody until the end (sealed)", "file": "test_tail.json"},
    {"id": "live", "label": "Live", "sub": "after the gate: monetisation (Rubric D + lockbox)", "file": None},
]
#: H1 fallback when the judge repo is not readable (docs/rsi/MEASUREMENT.md, TASKS 2026-11-16 07:20)
ZONE_N_FALLBACK = {"explore": 1202, "decide": 1023, "gate": 1195, "test": 374}
AUDIT_EVERY = 8
REFERENCE_PREFIX = "r-"
BASELINE = "v001"

_STEP_WORD = re.compile(r"\b(lint|smoke|visibility|early|explore|decide|rerun|re-run|gate)\b[^;,.]{0,24}?"
                        r"\b(OK|PASS(?:ED)?|FAIL(?:ED)?|passed|failed)\b")
_D_RE = re.compile(r"\bd=([-+0-9.eE]+)")


# ----------------------------------------------------------------------------------------------- small helpers
def _json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _mtime(p: Path) -> str | None:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    except OSError:
        return None


def _clip(x: Any, n: int = 300) -> str | None:
    if x is None:
        return None
    s = " ".join(str(x).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and x == x else None


#: TASKS.md stamps are the coordinator's wall clock without a zone
TASKS_TZ = os.environ.get("DASH_TASKS_TZ", "America/Los_Angeles")


def tasks_ts(stamp: str) -> str | None:
    """``2026-11-16 20:40`` (coordinator local time) → ISO UTC."""
    try:
        from zoneinfo import ZoneInfo

        t = datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(TASKS_TZ))
        return t.astimezone(timezone.utc).isoformat(timespec="seconds")
    except (ValueError, KeyError, ImportError):
        return None


def is_reference(vid: str) -> bool:
    return vid.startswith(REFERENCE_PREFIX)


def _vkey(vid: str) -> tuple[int, int, str]:
    m = re.match(r"^v(\d+)$", vid)
    return (1, int(m.group(1)), vid) if m else (0, 0, vid)


# ------------------------------------------------------------------------------------------------ /proc scan
def parse_eval_argv(argv: list[str]) -> dict[str, Any] | None:
    """``[..python, -m, eval.rsi, decide, --version, v002, ...]`` → {command, version, champion}; None otherwise.
    Only the python process itself counts (``uv run`` / ``timeout`` wrappers carry the same argv tail)."""
    if not argv or "python" not in os.path.basename(argv[0]):
        return None
    try:
        i = argv.index("-m")
    except ValueError:
        return None
    if i + 1 >= len(argv):
        return None
    mod = argv[i + 1]
    rest = argv[i + 2:]

    def opt(name: str) -> str | None:
        for j, a in enumerate(rest):
            if a == name and j + 1 < len(rest):
                return rest[j + 1]
            if a.startswith(name + "="):
                return a.split("=", 1)[1]
        return None

    if mod == "eval.rsi.gate":
        return {"command": "gate", "version": opt("--version"), "champion": opt("--champion")}
    if mod == "eval.rsi" and rest and not rest[0].startswith("-"):
        return {"command": rest[0], "version": opt("--version"), "champion": opt("--champion")}
    return None


def _proc_list(root: Path = Path("/proc")) -> list[dict[str, Any]]:
    """Every process whose argv is an eval.rsi command, with its elapsed seconds (from /proc/<pid>/stat)."""
    out: list[dict[str, Any]] = []
    try:
        uptime = float((root / "uptime").read_text().split()[0])
        hz = os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return out
    for d in root.iterdir():
        if not d.name.isdigit():
            continue
        try:
            raw = (d / "cmdline").read_bytes()
        except OSError:
            continue
        if b"eval.rsi" not in raw:
            continue
        argv = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        info = parse_eval_argv(argv)
        if not info:
            continue
        try:
            stat = (d / "stat").read_text()
            start = int(stat.rsplit(")", 1)[1].split()[19]) / hz
            elapsed = max(0.0, uptime - start)
        except (OSError, ValueError, IndexError):
            elapsed = None
        out.append({"pid": int(d.name), **info, "elapsed_s": elapsed, "argv": " ".join(argv)[:400]})
    return dedupe_procs(out)


def dedupe_procs(procs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per (command, version, champion): the oldest pid, the others listed (an exec'd child repeats argv)."""
    by: dict[tuple, dict[str, Any]] = {}
    for p in sorted(procs, key=lambda p: p["pid"]):
        k = (p.get("command"), p.get("version"), p.get("champion"))
        if k in by:
            by[k]["pids"].append(p["pid"])
        else:
            by[k] = {**p, "pids": [p["pid"]]}
    return list(by.values())


#: replaced in tests; () -> [{pid, command, version, champion, elapsed_s, argv}]
proc_lister: Callable[[], list[dict[str, Any]]] = _proc_list


# ------------------------------------------------------------------------------------------------ the service
@dataclass
class RsiPaths:
    player: Path
    judge: Path
    critic: Path
    split: str = "h1s1"

    @classmethod
    def resolve(cls, repo: Path) -> RsiPaths:
        env = os.environ.get("DASH_RSI_PLAYER")
        if env:
            player = Path(env).expanduser()
        elif (repo / "rsi" / "runs").is_dir() or not (MAIN_CHECKOUT / "rsi").is_dir():
            player = repo
        else:
            player = MAIN_CHECKOUT
        return cls(player=player,
                   judge=Path(os.environ.get("DASH_RSI_JUDGE", JUDGE_DEFAULT)).expanduser(),
                   critic=Path(os.environ.get("DASH_RSI_CRITIC", CRITIC_DEFAULT)).expanduser(),
                   split=os.environ.get("DASH_RSI_SPLIT", "h1s1"))


class RsiService:
    def __init__(self, paths: RsiPaths) -> None:
        self.p = paths
        self._zone_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    # ---------------------------------------------------------------- files
    @property
    def rsi(self) -> Path:
        return self.p.player / "rsi"

    def versions_meta(self) -> dict[str, dict[str, Any]]:
        out = {}
        vd = self.rsi / "versions"
        if not vd.is_dir():
            return out
        for d in sorted(vd.iterdir()):
            meta = _json(d / "version.json") if d.is_dir() else None
            if isinstance(meta, dict):
                meta.setdefault("id", d.name)
                meta["_mtime"] = _mtime(d / "version.json")
                out[d.name] = meta
        return out

    def journal(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        p = self.rsi / "journal.jsonl"
        recs: list[dict[str, Any]] = []
        prev, ok, why = "", True, "ok"
        try:
            lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError:
            lines = []
        for i, ln in enumerate(lines, 1):
            try:
                r = json.loads(ln)
            except ValueError:
                ok, why = False, f"line {i} is not JSON"
                break
            if ok and (r.get("prev_sha") != prev or r.get("seq") != i):
                ok, why = False, f"line {i}: chain broken"
            prev = hashlib.sha256(ln.encode("utf-8")).hexdigest()
            recs.append(r)
        return recs, {"ok": ok, "reason": why, "n": len(recs), "path": str(p)}

    def run_files(self, vid: str) -> dict[str, Any]:
        d = self.rsi / "runs" / vid
        out: dict[str, Any] = {}
        for name in ("smoke_summary", "early_summary", "explore_summary", "decide_summary", "rerun_summary"):
            j = _json(d / f"{name}.json")
            if isinstance(j, dict):
                j.setdefault("ts", _mtime(d / f"{name}.json"))
                out[name.removesuffix("_summary")] = j
        dl = _json(d / "decide_line.json")
        if isinstance(dl, dict):
            dl.setdefault("ts", _mtime(d / "decide_line.json"))
            out["decide_line"] = dl
        return out

    def critic(self, vid: str) -> dict[str, Any] | None:
        p = self.p.critic / f"{vid}_visibility.json"
        j = _json(p)
        if isinstance(j, dict):
            j.setdefault("ts", _mtime(p))
            return j
        return None

    def tasks_lines(self, limit: int = 12) -> list[str]:
        try:
            text = (self.p.player / "TASKS.md").read_text(encoding="utf-8")
        except OSError:
            return []
        out = [ln.strip()[2:] for ln in text.splitlines() if ln.startswith("- ")]
        return out[:limit]

    def tasks_steps(self, vid: str) -> dict[str, dict[str, Any]]:
        """Step verdicts the coordinator wrote in TASKS.md for this version (the runner prints early / rerun / gate
        to stdout only, so the task log is their only player-side trace before the journal line)."""
        out: dict[str, dict[str, Any]] = {}
        for ln in self.tasks_lines(60):
            first = re.search(r"\b(v\d{3,}|r-[a-z][a-z0-9-]*)\b", ln)
            if not first or first.group(1) != vid:  # the round's subject is the first version named (not its parent)
                continue
            ts = None
            m = re.match(r"\*\*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", ln)
            if m:
                ts = tasks_ts(m.group(1))
            for sm in _STEP_WORD.finditer(ln):
                step = "rerun" if sm.group(1) == "re-run" else sm.group(1)
                if step in out:
                    continue
                word = sm.group(2).upper()
                tail = re.split(r";", ln[sm.start(): sm.start() + 90])[0].strip()
                if tail.count("(") > tail.count(")"):
                    tail += ")"
                out[step] = {"state": "pass" if word.startswith(("OK", "PASS")) else "fail", "ts": ts,
                             "line": _clip(tail, 120), "source": "TASKS.md"}
        return out

    def zones(self) -> list[dict[str, Any]]:
        out = []
        zdir = self.p.judge / "eval" / "rsi" / "zones" / self.p.split
        for z in ZONES:
            row = {k: z[k] for k in ("id", "label", "sub")}
            row.update(n=None, strata=None, source=None, sealed=z["id"] == "test")
            if z["file"]:
                f = zdir / z["file"]
                info = self._zone_info(f)
                if info:
                    row.update(n=info.get("n"), strata=info.get("strata"), source=str(f),
                               sealed=bool(info.get("sealed", row["sealed"])))
                else:
                    row.update(n=ZONE_N_FALLBACK.get(z["id"]), source="fallback (H1 counts, TASKS 2026-11-16)")
            out.append(row)
        return out

    def _zone_info(self, f: Path) -> dict[str, Any] | None:
        """Only the header fields (n, strata counts, sealed); the sample list is never returned."""
        try:
            mt = f.stat().st_mtime
        except OSError:
            return None
        hit = self._zone_cache.get(str(f))
        if hit and hit[0] == mt:
            return hit[1]
        j = _json(f)
        if not isinstance(j, dict):
            return None
        strata = j.get("strata")
        info = {"n": j.get("n"), "sealed": j.get("sealed"),
                "strata": {k: v for k, v in strata.items() if isinstance(v, int)} if isinstance(strata, dict) else None}
        self._zone_cache[str(f)] = (mt, info)
        return info

    def revisions(self) -> list[dict[str, Any]]:
        try:
            text = (self.rsi / "HARNESS_REVISIONS.md").read_text(encoding="utf-8")
        except OSError:
            return [{"id": "H1", "title": "", "date": None, "status": "unknown"}]
        out = []
        parts = re.split(r"^## (H\d+(?:\.\d+)?)\s*[—-]\s*(.*)$", text, flags=re.M)
        for i in range(1, len(parts) - 2, 3):
            hid, head, body = parts[i], parts[i + 1].strip(), parts[i + 2]
            dm = re.search(r"\((\d{4}-\d{2}-\d{2})\)\s*$", head)
            sm = re.search(r"\*\*Status:\*\*\s*(.+)", body)
            out.append({"id": hid, "title": re.sub(r"\s*\(\d{4}-\d{2}-\d{2}\)\s*$", "", head),
                        "date": dm.group(1) if dm else None, "status": _clip(sm.group(1), 200) if sm else None})
        return out or [{"id": "H1", "title": "", "date": None, "status": "unknown"}]

    def noise(self) -> dict[str, Any] | None:
        j = _json(self.rsi / "noise.json")
        if not isinstance(j, dict):
            return None
        return {k: j.get(k) for k in ("version", "split_id", "zone", "n", "se_by_n", "deterministic", "ts")}

    # ---------------------------------------------------------------- per-version step states
    def steps_for(self, vid: str, meta: dict[str, Any], runs: dict[str, Any], journal_rec: dict[str, Any] | None,
                  procs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        st: dict[str, dict[str, Any]] = {s: {"state": "pending", "ts": None, "line": None, "source": None}
                                         for s in STEP_IDS}
        created = meta.get("created") or meta.get("_mtime")
        for s in ("parent", "diagnose", "propose"):
            st[s] = {"state": "pass", "ts": meta.get("_mtime") or created, "source": "version.json",
                     "line": {"parent": f"parent {meta.get('parent') or '—'}",
                              "diagnose": _clip(meta.get("hypothesis"), 140),
                              "propose": _clip(meta.get("title"), 140)}[s]}
        sm = runs.get("smoke")
        if sm:
            lint = sm.get("lint") or {}
            lint_ok = bool(lint.get("ok", True))
            st["lint"] = {"state": "pass" if lint_ok else "fail", "ts": sm.get("ts"), "source": "smoke_summary.json",
                          "line": ("lint OK" if lint_ok else "lint FAIL: " + "; ".join(map(str, lint.get("errors") or [])))
                          + (f" · changed stages {', '.join(lint.get('changed_stages') or [])}" if lint.get("changed_stages") else "")}
            ident = (sm.get("identical") or {}).get("reason")
            st["smoke"] = {"state": "pass" if sm.get("passed") else "fail", "ts": sm.get("ts"),
                           "source": "smoke_summary.json",
                           "line": f"smoke {'PASS' if sm.get('passed') else 'FAIL'} n={sm.get('n')}" + (f" · {ident}" if ident else "")}
        cr = self.critic(vid)
        if cr:
            res = str(cr.get("result", ""))
            stt = "pass" if "PASS" in res.upper() else "fail" if "FAIL" in res.upper() else "unknown"
            st["visibility"] = {"state": stt, "ts": cr.get("ts"), "source": f"{vid}_visibility.json",
                                "line": _clip(f"{res} · {cr.get('identifiable', '')}".strip(" ·"), 140),
                                "who": _clip(cr.get("critic"), 120)}
        for s in ("early", "explore"):
            j = runs.get(s)
            if j:
                v = j.get("verdict") or {}
                stats = j.get("stats") or {}
                st[s] = {"state": "pass" if v.get("passed") else "fail", "ts": j.get("ts"), "source": f"{s}_summary.json",
                         "line": _clip(f"{s} {'PASS' if v.get('passed') else 'FAIL'}"
                                       + (f" d={stats['mean']:.4g} se={stats['se']:.3g} d/se={stats['t']:.2f}"
                                          if all(isinstance(stats.get(k), (int, float)) for k in ("mean", "se", "t")) else "")
                                       + (f" ({v.get('reason')})" if v.get("reason") else ""), 160)}
        dl = runs.get("decide_line") or runs.get("decide")
        if dl:
            v = dl.get("verdict") or {}
            st["decide"] = {"state": "pass" if v.get("passed") else "fail", "ts": dl.get("ts"),
                            "source": "decide_line.json", "line": _clip(dl.get("line") or v.get("reason"), 200)}
        rr = runs.get("rerun")
        if rr:
            v = rr.get("verdict") or {}
            st["rerun"] = {"state": "pass" if v.get("passed") else "fail", "ts": rr.get("ts"),
                           "source": "rerun_summary.json", "line": _clip(v.get("reason"), 160)}
        # the coordinator's task log fills the steps the runner only prints (early / rerun / gate)
        for s, rec in self.tasks_steps(vid).items():
            if st[s]["state"] in ("pending", "unknown"):
                st[s] = rec
        if st["early"]["state"] == "pending" and st["explore"]["state"] in ("pass", "fail"):
            st["early"] = {"state": "pass", "ts": None, "source": "implied",
                           "line": "passed (implied: explore runs only after early)"}
        if journal_rec:
            status = str(journal_rec.get("status", ""))
            st["record"] = {"state": "pass", "ts": journal_rec.get("ts"), "source": "journal.jsonl",
                            "line": _clip(f"{status}: {journal_rec.get('what_happened', '')}", 200)}
            if status.startswith("rejected:"):
                bad = status.split(":", 1)[1]
                bad = {"expected_change": "lint", "structure": "smoke", "budget": "decide"}.get(bad, bad)
                if bad in st:
                    if st[bad]["state"] != "fail":
                        st[bad] = {**st[bad], "state": "fail", "source": st[bad].get("source") or "journal.jsonl"}
                    after = STEP_IDS[STEP_IDS.index(bad) + 1:-1]
                    for s in after:
                        if st[s]["state"] == "pending":
                            st[s]["state"] = "skipped"
            elif status == "eliminated":
                for s in STEP_IDS[:-1]:
                    if st[s]["state"] == "pending":
                        st[s]["state"] = "skipped"
            elif status == "accepted":
                for s in STEP_IDS[:-1]:
                    if st[s]["state"] in ("pending", "unknown"):
                        st[s] = {**st[s], "state": "pass", "source": st[s].get("source") or "journal.jsonl"}
        # a running eval.rsi process for this version overrides its step
        for p in procs:
            if p.get("version") == vid and p.get("command") in st:
                el = p.get("elapsed_s")
                started = (datetime.now(timezone.utc).timestamp() - el) if isinstance(el, (int, float)) else None
                st[p["command"]] = {**st[p["command"]], "state": "running", "elapsed_s": el, "pid": p.get("pid"),
                                    "source": "/proc", "ts": datetime.fromtimestamp(started, timezone.utc)
                                    .isoformat(timespec="seconds") if started else st[p["command"]].get("ts")}
        # a step after a failed one cannot run
        failed = False
        for s in STEP_IDS[:-1]:
            if failed and st[s]["state"] == "pending":
                st[s]["state"] = "skipped"
            failed = failed or st[s]["state"] == "fail"
        out = []
        for s in STEPS:
            row = {"id": s["id"], "label": s["label"], "role": s["role"], "zone": s["zone"], **st[s["id"]]}
            out.append(row)
        return out

    @staticmethod
    def current_step(steps: list[dict[str, Any]]) -> str | None:
        for s in steps:
            if s["state"] == "running":
                return s["id"]
        for s in steps:
            if s["state"] == "fail":
                return None
        for s in steps:
            if s["state"] in ("pending", "unknown"):
                return s["id"]
        return None

    @staticmethod
    def score(runs: dict[str, Any]) -> dict[str, Any] | None:
        """Paired QLIKE difference (opponent − candidate; > 0 = candidate better) on the deepest zone reached:
        decide (the one agent-visible line, vs champion) else explore (vs parent) else early."""
        dl = runs.get("decide_line")
        if dl and dl.get("line"):
            m = _D_RE.search(str(dl["line"]))
            if m:
                try:
                    return {"d": float(m.group(1)), "zone": "decide", "vs": dl.get("champion"), "t": None}
                except ValueError:
                    pass
        for s in ("explore", "early"):
            j = runs.get(s)
            stats = (j or {}).get("stats") or {}
            if isinstance(stats.get("mean"), (int, float)):
                vs = None if j.get("baseline") else (j.get("parent") or None)
                return {"d": float(stats["mean"]), "zone": "explore", "vs": vs,
                        "t": _num(stats.get("t")), "baseline": bool(j.get("baseline")), "step": s}
        return None

    # ---------------------------------------------------------------- the model
    def model(self) -> dict[str, Any]:
        metas = self.versions_meta()
        jrecs, jver = self.journal()
        try:
            procs = proc_lister()
        except Exception:  # noqa: BLE001 — /proc unreadable: no live process info, never a 5xx
            procs = []
        last_rec: dict[str, dict[str, Any]] = {}
        for r in jrecs:
            last_rec[str(r.get("version"))] = r
        champion = BASELINE
        for r in jrecs:
            if r.get("status") == "accepted":
                champion = str(r.get("version"))
        if jrecs and jrecs[-1].get("champion") and jrecs[-1].get("status") != "accepted":
            champion = str(jrecs[-1]["champion"]) if jrecs[-1]["champion"] in metas else champion
        versions = []
        for vid in sorted(metas, key=_vkey):
            meta = metas[vid]
            runs = self.run_files(vid)
            rec = last_rec.get(vid)
            steps = self.steps_for(vid, meta, runs, rec, procs)
            if is_reference(vid):
                status, status_src = "reference", "rule (r-* never a champion)"
            elif vid == champion:
                status, status_src = "champion", "journal" if jrecs else "baseline by definition"
            elif rec:
                s = str(rec.get("status", ""))
                status = "accepted" if s == "accepted" else "rejected"
                status_src = "journal"
            elif vid == BASELINE:
                status, status_src = "accepted", "baseline"
            elif any(s["state"] == "fail" for s in steps):
                status, status_src = "rejected", "latest run summary (no journal line yet)"
            else:
                status, status_src = "undecided", "in flight (no journal line yet)"
            versions.append({
                "id": vid, "parent": meta.get("parent"), "title": meta.get("title"), "hypothesis": meta.get("hypothesis"),
                "changes": meta.get("changes") or [], "expected_change": meta.get("expected_change"),
                "created": meta.get("created"), "author": meta.get("author"),
                "rules_revision": meta.get("rules_revision") or "H1", "reference": is_reference(vid),
                "status": status, "status_source": status_src, "journal_status": rec.get("status") if rec else None,
                "score": self.score(runs), "steps": steps, "current_step": None if rec or is_reference(vid) or vid == BASELINE else self.current_step(steps),
                "lesson": rec.get("lesson") if rec else None, "what_happened": rec.get("what_happened") if rec else None,
            })
        return {"versions": versions, "champion": champion, "journal": jrecs, "journal_verify": jver, "procs": procs}

    def in_flight(self, versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [v for v in versions if not v["reference"] and v["id"] != BASELINE and v["journal_status"] is None
                and v["status"] not in ("champion",)]

    def events(self, versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """One event per (version, step that touched a zone) with its timestamp; sorted by time."""
        out = []
        for v in versions:
            for s in v["steps"]:
                if s.get("zone") and s["state"] in ("pass", "fail", "running") and s["id"] not in ("diagnose",):
                    out.append({"version": v["id"], "step": s["id"], "zone": s["zone"], "state": s["state"],
                                "ts": s.get("ts")})
        out.sort(key=lambda e: (e["ts"] or "9999", e["version"]))
        return out
