"""Research: hypothesis pool, cards, heat map, ranking, features, ML, sweeps, markdown (DESIGN §4 Research)."""
from __future__ import annotations

import importlib.util
import json
import re
from typing import Any

import yaml
from fastapi import APIRouter, Depends

from dashboard.api.adapters.configs import safe_path
from dashboard.api.adapters.knowledge import SAMPLE_LABELS, SAMPLES, verdict
from dashboard.api.models import (
    FeatureEntry, Heatmap, HypothesisDetail, HypothesisSummary, MarkdownDoc, MLInfo, Ranking, Sweep, VolAgent,
)
from dashboard.api.parsers.knowledge import parse_killed
from dashboard.api.services import Services, svc

router = APIRouter(prefix="/api/research", tags=["research"])

RANK_BANNER = ("No model has passed Gate 0: every hypothesis was closed on free evidence (Store.as_of stand-ins in "
               "debates), 0 scored trials, N = 0. The ranking orders the pre-registered K1 line in its pass direction; "
               "it is not a score and no number here is a validated PnL.")


@router.get("/hypotheses", response_model=list[HypothesisSummary])
def hypotheses(family: str | None = None, status: str | None = None, s: Services = Depends(svc)) -> list[dict[str, Any]]:
    return s.knowledge.summaries(family, status)


@router.get("/heatmap", response_model=Heatmap)
def heatmap(s: Services = Depends(svc)) -> dict[str, Any]:
    cat = s.knowledge.catalog()
    rows, cells, thresholds = [], [], {}
    for h in s.knowledge.summaries():
        rows.append({"id": h["id"], "family": h["family"], "title": h["title"], "status": h["status"]})
        c = cat.get(h["id"]) or {}
        hl = c.get("headline") or {}
        thr, direction = hl.get("threshold"), hl.get("direction") or ">="
        thresholds[h["id"]] = thr
        for smp in SAMPLES:
            v = (hl.get("samples") or {}).get(smp)
            label = (hl.get("labels") or {}).get(smp, SAMPLE_LABELS[smp])
            pass_txt = f"pass iff t {direction} {thr}" if thr is not None else "no pre-registered threshold"
            cells.append({"row": h["id"], "col": smp, "value": v, "verdict": verdict(v, thr, direction),
                          "line_id": hl.get("line"), "source": hl.get("source"),
                          "text": f"{hl.get('line', 'K1')} {hl.get('name', '')} | {label}: "
                                  f"{v if v is not None else 'not reported'} | {pass_txt}"})
    return {"rows": rows, "columns": [{"sample": smp, "label": SAMPLE_LABELS[smp]} for smp in SAMPLES], "cells": cells,
            "legend": ("value = the pre-registered K1 (mechanism) statistic, a t-stat (HAC / Newey-West as each card "
                       "reports it); diverging around 0; verdict PASS/FAIL against the row's pre-registered threshold "
                       "and direction; null = the card reports no reading for that sample. Source: "
                       "dashboard/catalog/models.yaml (curated from the killed cards; each cell cites its file)."),
            "thresholds": thresholds}


@router.get("/ranking", response_model=Ranking)
def ranking(s: Services = Depends(svc)) -> dict[str, Any]:
    cat = s.knowledge.catalog()
    items = []
    for h in s.knowledge.summaries():
        c = cat.get(h["id"]) or {}
        hl = c.get("headline") or {}
        smp = hl.get("samples") or {}
        k1 = next((smp.get(k) for k in ("whole", "post2016", "clause", "ex2020", "ex2022") if smp.get(k) is not None), None)
        items.append({"id": h["id"], "title": h["title"], "family": h["family"], "k1_t": k1,
                      "k2_m0": (c.get("k2") or {}).get("m0"), "verdict": c.get("verdict") or h["status"].upper(),
                      "gate0": "not reached", "_dir": hl.get("direction") or ">="})

    def key(it: dict[str, Any]) -> tuple[int, float]:
        v = it["k1_t"]
        if v is None:
            return (1, 0.0)
        return (0, -(v if it["_dir"] == ">=" else -v))

    items.sort(key=key)
    for it in items:
        it.pop("_dir")
    return {"items": items, "banner": RANK_BANNER}


@router.get("/features", response_model=list[FeatureEntry])
def features(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    reg = yaml.safe_load((s.settings.repo / "features" / "registry.yaml").read_text()) or []
    out = []
    for e in reg:
        mod = e.get("module")
        exists = False
        if mod:
            try:
                exists = importlib.util.find_spec(mod) is not None
            except (ImportError, ValueError):
                exists = False
        out.append({**e, "module_exists": exists})
    return out


@router.get("/ml", response_model=MLInfo)
def ml(s: Services = Depends(svc)) -> dict[str, Any]:
    """F4 (ML) candidates: hypothesis cards under docs/knowledge/F4 (none exist as of 2026-11-15)."""
    out = []
    f4 = s.settings.knowledge / "F4"
    for p in sorted(f4.glob("hypothesis_*.md")) if f4.is_dir() else []:
        hid = p.stem.removeprefix("hypothesis_")
        st = s.knowledge.summaries("F4")
        status = next((h["status"] for h in st if h["id"] == hid), "alive")
        out.append({"id": hid, "model": None, "target": None, "features": None, "minbtl": {}, "status": status,
                    "base_card": p.relative_to(s.settings.repo).as_posix()})
    note = None if out else ("No F4 (ML) candidate exists in docs/knowledge/F4; contract: "
                             "~/quant/harness-eval-dev/docs/f4_candidate_contract.md, MinBTL background: "
                             "research/2026-11-12-sweep/R-Papers-014-f4-ml-minbtl.md")
    return {"candidates": out, "note": note}


@router.get("/sweeps", response_model=list[Sweep])
def sweeps(s: Services = Depends(svc)) -> list[dict[str, Any]]:
    out = []
    root = s.settings.repo / "research"
    for d in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        notes = []
        for f in sorted(d.glob("R-*.md")):
            head = "\n".join(f.read_text().split("\n\n", 1)[0].splitlines()[:40])
            kv = parse_killed(head)
            notes.append({"note_id": kv.get("note_id", f.stem), "file": f.relative_to(s.settings.repo).as_posix(),
                          "grade": kv.get("grade"), "claim": kv.get("claim"), "relevance": kv.get("relevance")})
        m = re.match(r"(\d{4}-\d{2}-\d{2})", d.name)
        readme = d / "README.md"
        out.append({"dir": d.relative_to(s.settings.repo).as_posix(), "date": m.group(1) if m else None, "notes": notes,
                    "pool_readme": readme.relative_to(s.settings.repo).as_posix() if readme.is_file() else None})
    return out


VOLAGENT_DIR = "research/2026-11-15-vol-agent"
VOLAGENT_THRESHOLD = 0.5
VOLAGENT_LABEL = ("EXPLORATION - VOL-ML-001 is not a scored trial and holds no ledger slot; out-of-sample CPCV numbers on "
                  "an EOD stand-in, every PnL UNVALIDATED.")


def _va_verdict(sr: float | None, mult: float) -> str:
    if sr is None or mult != 1.0:
        return "NA"
    return "PASS" if sr >= VOLAGENT_THRESHOLD else "FAIL"


def _va_heatmaps(hm: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    rows = [{"id": r["config_id"], "family": r["group"], "title": f"depth {r['max_depth']} · seed {r['seed']}",
             "status": "exploration"} for r in hm["rows"]]
    cols = [{"sample": c["key"], "label": f"{c['payoff']} {c['cost_mult']:g}x" + ("" if c["base_edge"] else " (no base edge)")}
            for c in hm["columns"]]
    cells = []
    for c in hm["cells"]:
        info = " | informational: payoff has no base edge" if c.get("informational") else ""
        cells.append({"row": c["row"], "col": c["col"], "value": c["sr_mean"],
                      "verdict": _va_verdict(c["sr_mean"], float(c["cost_mult"])), "line_id": None,
                      "source": f"{VOLAGENT_DIR}/heatmap.json",
                      "text": f"OOS net SR mean {c['sr_mean']} (paths {c['sr_paths']}), hit {c['hit']}, trades "
                              f"{c['n_trades']}, turnover {c['turnover']}, USD/trade {c['mean_usd_per_trade']}{info}"})
    legend = (f"value = mean out-of-sample net Sharpe over the 5 CPCV paths (block Sharpe of overlapping daily entries); "
              f"diverging around 0; verdict glyph only on the 1x columns: PASS iff SR >= {VOLAGENT_THRESHOLD} at 1x "
              f"costs ({hm.get('cost_version')}). EXPLORATION, N = {hm.get('n_configs_fitted')} fitted configurations.")
    main = {"rows": rows, "columns": cols, "cells": cells, "legend": legend, "thresholds": {}}
    pcols = sorted({(pc["col"], pc["path"]) for pc in hm.get("path_cells", []) if pc["col"].endswith("@1x")})
    pmain = {"rows": rows, "columns": [{"sample": f"{c}#p{p}", "label": f"{c} path {p}"} for c, p in pcols],
             "cells": [{"row": pc["row"], "col": f"{pc['col']}#p{pc['path']}", "value": pc["sr"],
                        "verdict": _va_verdict(pc["sr"], 1.0), "line_id": None, "source": f"{VOLAGENT_DIR}/heatmap.json",
                        "text": f"OOS net SR on CPCV path {pc['path']} at 1x: {pc['sr']}"}
                       for pc in hm.get("path_cells", []) if pc["col"].endswith("@1x")],
             "legend": "per CPCV path, 1x costs; same scale and verdict rule as the main map", "thresholds": {}}
    return main, pmain


#: later rounds (one variable per round, fixed rule): (id, title, directory)
VOLAGENT_ROUNDS = (("round2", "Round 2 — exit/rehedge rule", "research/2026-11-16-vol-round2/run"),)
VOLAGENT_R2_THRESHOLDS = {1.0: 0.5, 2.0: 0.3}


def _va_round(repo: Any, rid: str, title: str, rel: str) -> dict[str, Any]:
    """A round-2+ heat map: rows = configurations, columns = SR at each cost multiple + the 6 CPCV-group SRs at 1x."""
    hp, mp = repo / rel / "heatmap.json", repo / rel / "manifest.json"
    src = f"{rel}/heatmap.json"
    if not hp.is_file():
        return {"id": rid, "title": title, "available": False, "label": "EXPLORATION - no run yet", "source": src}
    hm = json.loads(hp.read_text())
    man = json.loads(mp.read_text()) if mp.is_file() else {}
    q = {x["config"]: x for x in hm.get("qualify", {}).get("per_config", [])}
    mults = hm.get("cost_multiples", [0.0, 1.0, 2.0])
    rows = [{"id": c["id"], "family": f"H={c['H']}", "title": f"{c['H']} · R={c['R']}", "status": "exploration"}
            for c in hm.get("configs", [])]
    cols = [{"sample": f"SR@{m:g}x", "label": f"SR {m:g}x"} for m in mults]
    cols += [{"sample": f"1x by CPCV group#g{g + 1}", "label": f"group {g + 1} SR 1x"}
             for g in range(int(hm.get("cpcv", {}).get("n_groups", 6)))]
    cells = []
    for c in hm.get("cells", []):
        m = float(c["cost_mult"])
        thr = VOLAGENT_R2_THRESHOLDS.get(m)
        verdict = "NA" if thr is None or c["sr_full"] is None else ("PASS" if c["sr_full"] >= thr else "FAIL")
        txt = (f"{c['config']} {c['H']}/{c['R']} at {m:g}x: SR {c['sr_full']} (every CPCV path = full sample, no fit), "
               f"USD/trade {c['mean_usd']}, NW t {c['nw_t']}, DD10 {c['dd10']}, m0 {c['m0']}, DSR N=6 "
               f"{c['dsr_n6'].get('dsr')}, N=70 {c['dsr_n70'].get('dsr')}, option leg {c['option_leg']['mean_usd']}, "
               f"hedge leg {c['hedge_leg']['mean_usd']}")
        cells.append({"row": c["config"], "col": f"SR@{m:g}x", "value": c["sr_full"], "verdict": verdict,
                      "line_id": None, "source": src, "text": txt})
        if m == 1.0:
            for g, v in enumerate(c["sr_groups"]):
                cells.append({"row": c["config"], "col": f"1x by CPCV group#g{g + 1}", "value": v,
                              "verdict": "NA" if v is None else ("PASS" if v > 0 else "FAIL"), "line_id": None,
                              "source": src, "text": f"{c['config']} CPCV group {g + 1} net SR at 1x: {v} (clause: > 0)"})
    legend = ("value = net block Sharpe of the always-short book (no fit: every CPCV path is the full-sample series); "
              "verdict glyph: SR >= 0.5 at 1x, >= 0.3 at 2x, CPCV group SR > 0 at 1x. The configuration verdict is the "
              "full pre-committed rule (qualify). EXPLORATION.")
    by = {(c["config"], float(c["cost_mult"])): c for c in hm.get("cells", [])}
    decomp = []
    for c in hm.get("configs", []):
        w = hm.get("decomposition", {}).get(c["id"], {}).get("whole", {})
        one = by.get((c["id"], 1.0), {})
        decomp.append({"config": c["id"], "H": c["H"], "R": c["R"], "n_trades": w.get("n_trades"),
                       **{k: (w.get(k) or {}).get("mean") for k in ("gross", "pnl_option_leg", "pnl_hedge_leg", "cost",
                                                                  "cost_opt_entry", "cost_opt_exit", "cost_fees", "cost_es")},
                       "es_contracts": w.get("es_contracts_traded_mean"), "m0": w.get("m0"), "dd10_1x": one.get("dd10"),
                       "dsr_n6_1x": (one.get("dsr_n6") or {}).get("dsr"), "dsr_n70_1x": (one.get("dsr_n70") or {}).get("dsr"),
                       "passes": q.get(c["id"], {}).get("passes"), "fails": q.get(c["id"], {}).get("fails", [])})
    run_keys = ("status", "run_id", "code", "versions", "snapshot_id", "wall_s", "rss", "blocks", "exp_hold_calendar")
    return {"id": rid, "title": title, "available": True, "label": hm.get("label", ""), "source": src,
            "study": hm.get("study"), "n_configs": hm.get("n_configs"), "n_cumulative": hm.get("n_cumulative"),
            "window": hm.get("window", []), "cost_version": hm.get("cost_version"), "impact_note": hm.get("impact_note"),
            "blocks": hm.get("blocks", {}), "heatmap": {"rows": rows, "columns": cols, "cells": cells, "legend": legend,
                                                        "thresholds": {}},
            "decomposition": decomp, "qualify": hm.get("qualify", {}), "rules": hm.get("qualify_rules") or [],
            "g1_reproduction": hm.get("g1_reproduction"), "pbo": hm.get("pbo", {}), "minbtl": hm.get("minbtl", {}),
            "verdict": hm.get("qualify", {}).get("verdict"), "run": {k: man.get(k) for k in run_keys if k in man} or None}


@router.get("/volagent", response_model=VolAgent)
def volagent(s: Services = Depends(svc)) -> dict[str, Any]:
    """VOL-ML-001 vol-agent heat map: reads research/2026-11-15-vol-agent/heatmap.json + manifest.json; later rounds
    (VOL-ML-002 exit / rehedge, research/2026-11-16-vol-round2/run/) in ``rounds``."""
    d = s.settings.repo / VOLAGENT_DIR
    hp, mp = d / "heatmap.json", d / "manifest.json"
    rounds = [_va_round(s.settings.repo, *r) for r in VOLAGENT_ROUNDS]
    if not hp.is_file():
        return {"available": False, "label": VOLAGENT_LABEL, "source": f"{VOLAGENT_DIR}/heatmap.json", "rounds": rounds}
    hm = json.loads(hp.read_text())
    man = json.loads(mp.read_text()) if mp.is_file() else {}
    main, pmain = _va_heatmaps(hm)
    baselines = []
    for k, p in hm.get("payoffs", {}).items():
        b = dict(p["baselines"])
        eras = b.pop("eras", {})
        n = b.pop("n_trades", 0)
        baselines.append({"payoff": k, "descr": p["descr"], "hold_sessions": p["hold_sessions"],
                          "base_edge": p["base_edge"], "gross_0x_best_side": p["gross_0x_best_side"], "n_trades": n,
                          "lines": b, "eras": eras})
    run_keys = ("status", "run_id", "code", "versions", "snapshot_id", "wall_s", "rss", "executor", "configs", "feature_matrix")
    return {"available": True, "label": VOLAGENT_LABEL + " " + hm.get("label", ""), "source": f"{VOLAGENT_DIR}/heatmap.json",
            "n_configs_fitted": hm.get("n_configs_fitted"), "n_strategy_variants": hm.get("n_strategy_variants"),
            "window": hm.get("window", []), "cost_version": hm.get("cost_version"), "impact_note": hm.get("impact_note"),
            "rules": {k: hm.get(k) for k in ("mapping", "base_edge_rule", "qualify_rule")},
            "heatmap": main, "path_heatmap": pmain, "baselines": baselines, "pbo": hm.get("pbo", {}),
            "dsr": hm.get("dsr", {}), "minbtl": hm.get("minbtl", {}), "best_1x": hm.get("best_1x"),
            "worst_1x": hm.get("worst_1x"), "qualify": hm.get("qualify", {}),
            "prediction_quality": hm.get("prediction_quality", []),
            "run": {k: man.get(k) for k in run_keys if k in man} or None, "rounds": rounds}


@router.get("/md", response_model=MarkdownDoc)
def md(path: str, s: Services = Depends(svc)) -> dict[str, Any]:
    if any(part.startswith(".") for part in path.replace("\\", "/").split("/") if part not in ("", ".")):
        raise PermissionError("hidden paths are not served")
    p = safe_path(s.settings.repo, path, ("docs", "research", "."), (".md",))
    return {"path": p.relative_to(s.settings.repo.resolve()).as_posix(), "markdown": p.read_text()}


@router.get("/hypotheses/{hid}", response_model=HypothesisDetail)
def hypothesis(hid: str, s: Services = Depends(svc)) -> dict[str, Any]:
    return s.knowledge.get(hid)
