"""Judge gate history: every ``docs/audits/gates/*.json`` (components -> items), displayed as written."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+\.json$")


class GatesService:
    def __init__(self, gates_dir: Path) -> None:
        self.dir = gates_dir
        self._lock = threading.Lock()
        self._sig: tuple | None = None
        self._docs: list[tuple[str, dict[str, Any]]] = []

    def _load(self) -> list[tuple[str, dict[str, Any]]]:
        files = sorted(self.dir.glob("*.json")) if self.dir.is_dir() else []
        sig = tuple((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in files)
        with self._lock:
            if sig != self._sig:
                docs = []
                for p in files:
                    try:
                        d = json.loads(p.read_text())
                    except (OSError, json.JSONDecodeError):
                        continue
                    if isinstance(d, dict) and isinstance(d.get("components"), dict):
                        docs.append((p.name, d))
                docs.sort(key=lambda x: (str(x[1].get("ts", "")), x[0]))
                self._docs, self._sig = docs, sig
            return self._docs

    def files(self) -> list[dict[str, Any]]:
        out = []
        for name, d in self._load():
            comps = {c: {"pass": int(v.get("pass", 0)), "total": int(v.get("total", 0)), "version": v.get("version")}
                     for c, v in sorted(d["components"].items())}
            led = d.get("ledger") or {}
            out.append({"file": name, "ts": str(d.get("ts", "")), "workspace": d.get("workspace"),
                        "evaluator": d.get("evaluator"), "components": comps, "ledger_head_seq": led.get("head_seq")})
        return out

    def get(self, name: str) -> dict[str, Any]:
        if not SAFE_NAME.match(name):
            raise KeyError(name)
        for n, d in self._load():
            if n == name:
                return d
        raise KeyError(name)

    def latest(self, full_only: bool = True) -> tuple[str, dict[str, Any]] | None:
        """Newest gate JSON (by ts); with ``full_only`` the newest one that ran all of A-D."""
        docs = self._load()
        for name, d in reversed(docs):
            if not full_only or all(c in d["components"] for c in "ABCD"):
                return name, d
        return docs[-1] if docs else None

    def item_series(self, item: str, limit: int | None) -> list[dict[str, Any]]:
        pts = []
        for name, d in self._load():
            for comp in d["components"].values():
                for it in comp.get("items") or []:
                    if it.get("id") == item:
                        pts.append({"ts": str(d.get("ts", "")), "file": name, "status": str(it.get("status")),
                                    "elapsed_s": it.get("elapsed_s"), "peak_rss_mb": it.get("peak_rss_mb"),
                                    "metrics": it.get("metrics") if isinstance(it.get("metrics"), dict) else None})
        return pts[-limit:] if limit else pts

    def rebuild_logs(self) -> list[dict[str, Any]]:
        """Canonical rebuilds recorded as gate logs (``*_rebuild_*.log``: GNU time output + the ingest JSON)."""
        out = []
        for p in sorted(self.dir.glob("*rebuild*.log")) if self.dir.is_dir() else []:
            txt = p.read_text(errors="replace")
            sid = re.findall(r'"snapshot_id":\s*"([0-9a-f]{64})"', txt)
            wall = re.search(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([\d:.]+)", txt)
            rss = re.search(r"Maximum resident set size \(kbytes\): (\d+)", txt)
            m = re.match(r"(\d{4}-\d{2}-\d{2})_(.+)\.log$", p.name)
            out.append({"ts": (m.group(1) + "T00:00:00+00:00") if m else "", "snapshot_id": sid[-1] if sid else None,
                        "trigger": m.group(2) if m else p.stem, "wall_s": _hms(wall.group(1)) if wall else None,
                        "peak_rss_gb": round(int(rss.group(1)) / 2**20, 2) if rss else None,
                        "source": "gate-log", "ref": f"docs/audits/gates/{p.name}"})
        return out


def _hms(s: str) -> float:
    parts = [float(x) for x in s.split(":")]
    sec = 0.0
    for x in parts:
        sec = sec * 60 + x
    return round(sec, 2)


def hms_to_s(s: str) -> float:
    return _hms(s)
