"""Validate research/2026-11-15-vol-models/catalog.yaml (docs/09 L7; checklist V7 / V10).

Pure static check: reads catalog.yaml, CATALOG.md, MODEL-MAP.md, features/registry.yaml and the killed-card
paths. Reads no data. Usage:  python research/2026-11-15-vol-models/scripts/check_catalog.py [repo_root]
Exit 0 and prints "OK ..." when valid; exit 1 with one line per problem otherwise.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent.parent  # research/2026-11-15-vol-models
TRIED_KEYS = {"round", "ref", "verdict", "summary", "do_not_retry_unless"}
FEATURE_STATUS = {"registered", "proposed", "spec_submitted"}


def _ids(item: dict[str, Any]) -> list[str]:
    cid = item.get("catalog_id", item["id"])
    return cid if isinstance(cid, list) else [cid]


def load() -> dict[str, Any]:
    return yaml.safe_load((HERE / "catalog.yaml").read_text(encoding="utf-8"))


def check(root: Path, cat: dict[str, Any] | None = None) -> list[str]:
    errs: list[str] = []
    cat = load() if cat is None else cat
    catalog_md = (HERE / "CATALOG.md").read_text(encoding="utf-8")
    modelmap_md = (HERE / "MODEL-MAP.md").read_text(encoding="utf-8")
    registry = yaml.safe_load((root / "features/registry.yaml").read_text(encoding="utf-8")) or []
    reg_names = {e["name"] for e in registry}
    enums = cat["enums"]
    clauses = cat["clauses"]
    store_keys = set(cat["store_inputs"])

    for key, c in clauses.items():
        if c.get("external"):
            continue
        if not (root / c["card"]).is_file():
            errs.append(f"clause {key}: card {c['card']} missing")

    def clause_refs(where: str, refs: list[str]) -> None:
        for r in refs:
            if r not in clauses:
                errs.append(f"{where}: unknown clause {r}")

    def tried_ok(where: str, tried: list[dict[str, Any]]) -> None:
        for i, t in enumerate(tried):
            missing = TRIED_KEYS - set(t)
            if missing:
                errs.append(f"{where}: tried[{i}] missing {sorted(missing)}")
            if t.get("verdict") not in enums["verdict"]:
                errs.append(f"{where}: tried[{i}] verdict {t.get('verdict')!r} not in enum")

    # a model is either a "### a1." section or a row "| c4 |" of a family table (the GARCH family is a table)
    catalog_sections = set(re.findall(r"^### ([a-h]\d+)\.", catalog_md, flags=re.M))
    catalog_sections |= set(re.findall(r"^\| ([a-h]\d+) \|", catalog_md, flags=re.M))
    seen: set[str] = set()
    model_ids: set[str] = set()
    for m in cat["models"]:
        mid = m["id"]
        where = f"model {mid}"
        if mid in seen:
            errs.append(f"{where}: duplicate id")
        seen.add(mid)
        model_ids.add(mid)
        for field in ("family", "status", "role"):
            if m.get(field) not in enums[field]:
                errs.append(f"{where}: {field} {m.get(field)!r} not in enum")
        for cid in _ids(m):
            if cid not in catalog_sections:
                errs.append(f"{where}: no '### {cid}.' section or '| {cid} |' row in CATALOG.md")
        row = mid.replace("p", "′") if re.fullmatch(r"[a-h]\d+p", mid) else mid.replace("-", "–")
        if m["status"] != "covered" and f"| {row} |" not in modelmap_md:
            errs.append(f"{where}: no MODEL-MAP §1 row '| {row} |'")
        for s in m["inputs"]:
            if s not in store_keys:
                errs.append(f"{where}: unknown store input {s}")
        if m["status"] == "registered" and m.get("registry_name") not in reg_names:
            errs.append(f"{where}: registered but {m.get('registry_name')!r} not in features/registry.yaml")
        if m["status"] == "covered" and m.get("covered_by") is None:
            errs.append(f"{where}: covered without covered_by")
        clause_refs(where, m["clauses"])
        tried_ok(where, m["tried"])
    for m in cat["models"]:
        if m.get("covered_by") and m["covered_by"] not in model_ids:
            errs.append(f"model {m['id']}: covered_by {m['covered_by']} unknown")

    # every CATALOG section is reachable from some model row (V7: catalogue fully mapped)
    mapped = {cid for m in cat["models"] for cid in _ids(m)}
    for sec in sorted(catalog_sections - mapped):
        errs.append(f"CATALOG.md section {sec} has no catalog.yaml model")

    feat_ids = {f["id"] for f in cat["features"]}
    for f in cat["features"]:
        where = f"feature {f['id']}"
        if f["status"] not in FEATURE_STATUS:
            errs.append(f"{where}: status {f['status']!r}")
        if (f["status"] == "registered") != (f["id"] in reg_names):
            errs.append(f"{where}: status {f['status']} disagrees with features/registry.yaml")
        if not f.get("available_at_rule", "").strip():
            errs.append(f"{where}: no available_at_rule (V1)")
        if not f.get("inputs"):
            errs.append(f"{where}: no store inputs")
        for s in f.get("inputs", []):
            if s not in store_keys:
                errs.append(f"{where}: unknown store input {s}")
        for mid in f["from_models"]:
            if mid not in model_ids:
                errs.append(f"{where}: from_models {mid} unknown")
        for d in f.get("depends_on", []):
            if d not in feat_ids:
                errs.append(f"{where}: depends_on {d} unknown")
        clause_refs(where, f["clauses"])
    if len(cat["features"]) > 12:
        errs.append(f"features: {len(cat['features'])} > 12 (MODEL-MAP §2.2 cap)")

    payoff_ids = {p["id"] for p in cat["payoffs"]}
    gates = {p["gate_0x"]["id"] for p in cat["payoffs"] if p.get("gate_0x")}
    for p in cat["payoffs"]:
        where = f"payoff {p['id']}"
        if not p["clauses"]:
            errs.append(f"{where}: declares no killed-card clauses (V2)")
        if not p.get("gate_0x", {}).get("rule"):
            errs.append(f"{where}: no 0x gate rule (V2 / K-F1-3r)")
        clause_refs(where, p["clauses"])
        tried_ok(where, p["tried"])
    for t in cat["targets"]:
        where = f"target {t['id']}"
        if not t["clauses"]:
            errs.append(f"{where}: declares no killed-card clauses (V2)")
        clause_refs(where, t["clauses"])
        if t["payoff"] is not None and t["payoff"] not in payoff_ids:
            errs.append(f"{where}: payoff {t['payoff']} unknown")
        if t["scored"] and (t["payoff"] is None or t.get("requires_gate") not in gates):
            errs.append(f"{where}: scored target needs a payoff and its 0x gate")
        tried_ok(where, t["tried"])
    for b in cat["benchmarks"]:
        if b not in model_ids:
            errs.append(f"benchmark {b} unknown")
    return errs


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent.parent
    errs = check(root)
    for e in errs:
        print(e)
    if errs:
        return 1
    cat = load()
    print(f"OK models={len(cat['models'])} features={len(cat['features'])} "
          f"targets={len(cat['targets'])} payoffs={len(cat['payoffs'])} clauses={len(cat['clauses'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
