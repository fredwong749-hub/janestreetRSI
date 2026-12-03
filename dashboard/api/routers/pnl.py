"""PnL across runs and the judge's D metrics from a gate JSON (DESIGN §4 PnL). Everything here is UNVALIDATED."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from dashboard.api.adapters.runs import read_pnl_daily, sharpe_annual
from dashboard.api.models import PnlJudge, PnlRuns
from dashboard.api.services import ApiError, Services, svc

router = APIRouter(prefix="/api/pnl", tags=["pnl"])

BANNER = ("UNVALIDATED: player-side engine PnL of toy strategies on the public snapshot (CLAUDE.md rule 6); no "
          "hypothesis has passed Gate 0 and 0 scored trials exist (N = 0). Not a result.")


@router.get("/runs", response_model=PnlRuns)
def pnl_runs(ids: str, s: Services = Depends(svc)) -> dict[str, Any]:
    from pathlib import Path

    out = []
    for rid in [x for x in ids.split(",") if x.strip()][:20]:
        rid = rid.strip()
        run = s.runs.get(rid)
        d = Path(run["out_dir"])
        if not (d / "pnl_daily.parquet").is_file():
            raise ApiError(409, "run_not_finished", f"run {rid} has no artifacts (state {run['state']})")
        ser = read_pnl_daily(d)
        pnl = ser.to_numpy(dtype="float64")
        cum = pnl.cumsum()
        import numpy as np

        peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
        st = run.get("stats") or {}
        det = s.runs.detail(rid)
        out.append({"run_id": rid, "strategy": run["strategy"],
                    "dates": [str(x)[:10] for x in ser.index], "cum": cum.tolist(), "daily": pnl.tolist(),
                    "by_instrument": det.get("pnl_by_instrument") or {}, "gross": st.get("gross_pnl"),
                    "costs": s.runs.cost_split(rid), "turnover": st.get("turnover"),
                    "drawdown_max": float((cum - peak).min()) if len(cum) else None,
                    "sharpe_annual": sharpe_annual(pnl)})
    return {"runs": out, "banner": BANNER}


def _item(doc: dict[str, Any], iid: str) -> dict[str, Any] | None:
    for comp in doc.get("components", {}).values():
        for it in comp.get("items") or []:
            if it.get("id") == iid:
                return it
    return None


@router.get("/judge", response_model=PnlJudge)
def judge(file: str | None = None, s: Services = Depends(svc)) -> dict[str, Any]:
    if file:
        name, doc = file, s.gates.get(file)
    else:
        latest = None
        for g in reversed(s.gates.files()):
            if "D" in g["components"]:
                latest = g["file"]
                break
        if latest is None:
            raise ApiError(404, "no_d_gate", "no gate JSON with a D component")
        name, doc = latest, s.gates.get(latest)
    raw = {iid: (_item(doc, iid) or {}).get("metrics") for iid in ("D2", "D5", "D6", "D9", "D10")}
    out: dict[str, Any] = {"file": name, "raw_metrics": {k: v for k, v in raw.items() if v is not None}}
    if raw["D2"]:
        mps = raw["D2"].get("median_path_sharpe") or {}
        paths = (raw["D5"] or {}).get("paths") or []
        out["D2"] = {"cpcv_median_sharpe": mps.get("1x"), "paths": [float(x) for x in paths]}
    if raw["D6"]:
        out["D6"] = {"t": raw["D6"].get("t")}
    if raw["D9"]:
        out["D9"] = {"max_dd": raw["D9"].get("max_drawdown_at_target"), "es975": raw["D9"].get("es975_1d_at_target")}
    if raw["D10"]:
        out["D10"] = {"top5_frac": raw["D10"].get("top5_frac"), "positive_years_frac": raw["D10"].get("positive_years_frac")}
    return out
