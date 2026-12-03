"""Knowledge forest (docs/knowledge/F*/) + the curated catalog (dashboard/catalog/models.yaml).

The forest is re-scanned when any file's mtime changes. Hypothesis ids come from ``hypothesis_<id>.md`` and
``killed/<id>.md``; the catalog adds curated numbers but never invents an id.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

import yaml

from dashboard.api.parsers.knowledge import (
    HYP_ID, base_id, cause_classes, parse_card, parse_killed, parse_klines, status_of,
)

SAMPLES = ("whole", "post2016", "ex2020", "ex2022", "clause")
SAMPLE_LABELS = {"whole": "whole sample", "post2016": "post-2016/2017 (post-publication)", "ex2020": "ex-2020",
                 "ex2022": "ex-2022", "clause": "clause reading"}


def _date(s: str | None) -> str | None:
    if not s:
        return None
    m = re.search(r"\d{4}-\d{2}-\d{2}", s)
    return m.group(0) if m else s[:40]


def _int(s: str | None) -> int:
    m = re.search(r"\d+", s or "")
    return int(m.group(0)) if m else 0


class KnowledgeService:
    def __init__(self, repo: Path, catalog: Path) -> None:
        self.repo = repo
        self.root = repo / "docs" / "knowledge"
        self.catalog_path = catalog / "models.yaml"
        self._lock = threading.Lock()
        self._sig: tuple | None = None
        self._hyps: dict[str, dict[str, Any]] = {}
        self._catalog: dict[str, dict[str, Any]] = {}

    def _signature(self) -> tuple:
        files = sorted(self.root.rglob("*.md")) if self.root.is_dir() else []
        sig = [(p.as_posix(), p.stat().st_mtime_ns) for p in files]
        if self.catalog_path.is_file():
            sig.append((self.catalog_path.as_posix(), self.catalog_path.stat().st_mtime_ns))
        return tuple(sig)

    def _rel(self, p: Path) -> str:
        return p.relative_to(self.repo).as_posix()

    def catalog(self) -> dict[str, dict[str, Any]]:
        self._load()
        return self._catalog

    def _load(self) -> dict[str, dict[str, Any]]:
        sig = self._signature()
        with self._lock:
            if sig == self._sig:
                return self._hyps
            cat = {}
            if self.catalog_path.is_file():
                for m in (yaml.safe_load(self.catalog_path.read_text()) or {}).get("models", []):
                    cat[m["id"]] = m
            hyps: dict[str, dict[str, Any]] = {}
            for fam_dir in sorted(p for p in self.root.glob("F*") if p.is_dir()):
                ids = {p.stem.removeprefix("hypothesis_") for p in fam_dir.glob("hypothesis_*.md")}
                ids |= {p.stem for p in (fam_dir / "killed").glob("*.md")} if (fam_dir / "killed").is_dir() else set()
                for hid in sorted(i for i in ids if HYP_ID.match(i)):
                    hyps[hid] = self._build(hid, fam_dir, cat.get(hid))
            self._hyps, self._catalog, self._sig = hyps, cat, sig
            return hyps

    def _build(self, hid: str, fam_dir: Path, cat: dict[str, Any] | None) -> dict[str, Any]:
        base = base_id(hid)
        card = fam_dir / f"hypothesis_{hid}.md"
        killed = fam_dir / "killed" / f"{hid}.md"
        if not killed.is_file():
            killed = fam_dir / "killed" / f"{base}.md"
        debates = sorted(fam_dir.glob(f"debate_*_{base}.md"))
        debate = (debates[-1] if hid.endswith("r") else debates[0]) if debates else None
        stem = hid.lower().replace("-", "_")
        outs = sorted(p for p in (fam_dir / "scripts").glob(f"{stem}_*_out.md")) if (fam_dir / "scripts").is_dir() else []
        if not hid.endswith("r"):
            outs = [p for p in outs if not p.name.startswith(stem + "r")]
        kr = parse_killed(killed.read_text()) if killed.is_file() else {}
        is_r_rekill = hid.endswith("r") and "cause#2" in kr
        sfx = "#2" if is_r_rekill else ""
        title = (cat or {}).get("title") or kr.get("title") or self._heading(card) or hid
        cause = kr.get("cause" + sfx) or kr.get("cause") or ""
        return {
            "id": hid, "family": fam_dir.name, "title": title,
            "status": status_of(hid, fam_dir, (cat or {}).get("status")),
            "killed_on": _date(kr.get("killed_on" + sfx) or kr.get("killed_on")),
            "killed_by": (kr.get("killed_by" + sfx) or kr.get("killed_by") or None),
            "cause_class": (cat or {}).get("cause_class") or (cause_classes(cause) if cause else None),
            "trials_spent": _int(kr.get("trials_spent" + sfx) or kr.get("trials_spent")),
            "nearest_alive": kr.get("nearest_alive" + sfx) or kr.get("nearest_alive"),
            "files": {"card": self._rel(card) if card.is_file() else None,
                      "debate": self._rel(debate) if debate else None,
                      "killed": self._rel(killed) if killed.is_file() else None,
                      "outputs": [self._rel(p) for p in outs], "debates": [self._rel(p) for p in debates]},
            "_cause": cause,
        }

    @staticmethod
    def _heading(p: Path) -> str | None:
        if not p.is_file():
            return None
        for line in p.read_text().splitlines():
            if line.startswith("# "):
                return re.sub(r"^#\s*(Hypothesis card\s*)?", "", line).strip()
        return None

    # ------------------------------------------------------------------ queries
    def summaries(self, family: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        out = []
        for h in self._load().values():
            if family and h["family"] != family:
                continue
            if status and h["status"] != status:
                continue
            out.append({k: v for k, v in h.items() if not k.startswith("_")})
        return out

    def get(self, hid: str) -> dict[str, Any]:
        hyps = self._load()
        if hid not in hyps:
            raise KeyError(hid)
        h = hyps[hid]
        out = {k: v for k, v in h.items() if not k.startswith("_")}
        files = h["files"]

        def read(rel: str | None) -> str | None:
            return (self.repo / rel).read_text() if rel else None

        card_md, debate_md, killed_md = read(files["card"]), read(files["debate"]), read(files["killed"])
        fields = parse_card(card_md) if card_md else {}
        lines = []
        cat = self._catalog.get(hid)
        if cat:
            lines.extend(catalog_lines(cat))
        if debate_md:
            lines.extend(parse_klines(debate_md, files["debate"]))
        for rel in files["outputs"]:
            lines.extend(parse_klines((self.repo / rel).read_text(), rel))
        out.update(fields={k: fields.get(k) for k in ("hypothesis_id", "mechanism", "exact_change", "expected_rubric_move",
                                                       "falsification", "cost_version", "budget", "prior_art")},
                   kill_record=parse_killed(killed_md) if killed_md else {},
                   lines=lines, markdown={"card": card_md, "debate": debate_md, "killed": killed_md}, catalog=cat)
        return out

    def counts(self) -> dict[str, int]:
        c = {"killed": 0, "alive": 0, "held": 0, "blocked": 0, "closed": 0}
        for h in self._load().values():
            c[h["status"]] = c.get(h["status"], 0) + 1
        c["total"] = len(self._hyps)
        return c


def catalog_lines(cat: dict[str, Any]) -> list[dict[str, Any]]:
    """The curated headline cells (+ k2 m0) of one catalog entry as KLine dicts."""
    h = cat.get("headline") or {}
    out = []
    thr, direction = h.get("threshold"), h.get("direction") or ">="
    for s in SAMPLES:
        v = (h.get("samples") or {}).get(s)
        label = (h.get("labels") or {}).get(s, SAMPLE_LABELS[s])
        out.append({"id": str(h.get("line", "K1")), "name": str(h.get("name", "")), "sample": s,
                    "statistic": h.get("statistic", "t"), "value": v, "threshold": thr, "direction": direction,
                    "verdict": verdict(v, thr, direction), "text": f"{label}: {v if v is not None else 'not reported'}",
                    "source": h.get("source")})
    k2 = cat.get("k2") or {}
    if k2.get("m0") is not None:
        out.append({"id": "K2", "name": "edge-death multiple m0 (gross / 1x cost)", "sample": "whole",
                    "statistic": "ratio", "value": k2["m0"], "threshold": 3.0, "direction": ">=",
                    "verdict": verdict(k2["m0"], 3.0, ">="), "text": f"m0 {k2['m0']}", "source": k2.get("source")})
    return out


def verdict(v: float | None, thr: float | None, direction: str) -> str:
    if v is None or thr is None:
        return "NA"
    return "PASS" if (v >= thr if direction == ">=" else v <= thr) else "FAIL"
