"""Engine introspection: version, cost / risk configs with hashes, run configs, the strategies registry.

Strategies are found as ``src/strategies/<dir>/strategy.py`` and imported as ``src.strategies.<dir>.strategy`` to
read ``STRATEGY`` / ``CANDIDATE`` / ``GRID`` (rubric_d_player_interface.md §2). Nothing is executed beyond import.
"""
from __future__ import annotations

import importlib
import inspect
import json
from pathlib import Path
from typing import Any

from dashboard.api.adapters.configs import git_history, sha256_file, version_comment_history, yaml_version


def _jsonable(x: Any) -> Any:
    try:
        return json.loads(json.dumps(x, default=str))
    except (TypeError, ValueError):
        return repr(x)


def default_config(repo: Path, name: str) -> str | None:
    for cand in (f"backtest_{name}.yaml", f"backtest_{name.removesuffix('_fixed')}.yaml"):
        if (repo / "configs" / cand).is_file():
            return f"configs/{cand}"
    return None


def strategies(repo: Path) -> list[dict[str, Any]]:
    out = []
    base = repo / "src" / "strategies"
    for d in sorted(p for p in base.iterdir() if p.is_dir() and (p / "strategy.py").is_file()) if base.is_dir() else []:
        info: dict[str, Any] = {"name": d.name, "dir": f"src/strategies/{d.name}", "has_candidate": False,
                                "has_grid": False, "grid_size": 0, "candidate": None, "doc": None,
                                "default_config": default_config(repo, d.name)}
        try:
            mod = importlib.import_module(f"src.strategies.{d.name}.strategy")
        except Exception as e:  # an unimportable strategy is shown, not hidden
            info["doc"] = f"import failed: {type(e).__name__}: {e}"
            out.append(info)
            continue
        cand = getattr(mod, "CANDIDATE", None)
        grid = getattr(mod, "GRID", None)
        info["has_candidate"] = isinstance(cand, dict)
        info["candidate"] = _jsonable(cand) if isinstance(cand, dict) else None
        info["has_grid"] = isinstance(grid, list)
        info["grid_size"] = len(grid) if isinstance(grid, list) else 0
        doc = inspect.getdoc(mod) or ""
        info["doc"] = doc.split("\n\n", 1)[0][:600] if doc else None
        out.append(info)
    return out


def engine_info(repo: Path) -> dict[str, Any]:
    from src.backtest.event_driven import ENGINE_VERSION

    costs = repo / "configs" / "costs.yaml"
    risk = repo / "configs" / "risk.yaml"
    hist = git_history(repo, "configs/costs.yaml") or version_comment_history(costs)
    configs = [{"name": p.stem, "path": f"configs/{p.name}"} for p in sorted((repo / "configs").glob("*.yaml"))]
    return {
        "engine_version": ENGINE_VERSION,
        "costs": {"version": yaml_version(costs), "path": "configs/costs.yaml", "sha256": sha256_file(costs), "history": hist},
        "risk": {"version": yaml_version(risk), "path": "configs/risk.yaml", "sha256": sha256_file(risk),
                 "history": git_history(repo, "configs/risk.yaml")},
        "configs": configs,
        "strategies": strategies(repo),
    }
