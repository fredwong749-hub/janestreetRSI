"""Paths and runtime settings of the dashboard backend.

Every path the backend touches is resolved here once. A worktree of the player repo has an empty
``data/canonical`` (the canonical layer, quarantine and the trial ledger are not versioned), so the data
root and the ledger fall back to the main checkout ``~/quant/quant-vol-rsi`` -- the same rule the research
scripts follow (``docs/knowledge/F3/README.md``). Environment overrides (all optional):

``DASH_REPO``         code root (default: the repo this file lives in)
``DASH_DATA_ROOT``    directory holding ``canonical/``, ``snapshots/``, ``quarantine/``
``DASH_LEDGER``       path of ``TRIAL_LEDGER.jsonl``
``DASH_RAW_ROOT``     raw root (only ``CUTOFF.json`` and ``SHA256SUMS`` are read)
``DASH_VAR``          runtime dir (sqlite registry, job logs, run outputs, OMS sessions)
``DASH_STORE_CACHE_MB`` slice-cache budget of the process-wide ``Store`` (default 1024)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from src.data.schema import TABLES

REPO_DEFAULT = Path(__file__).resolve().parents[2]
MAIN_CHECKOUT = Path.home() / "quant" / "quant-vol-rsi"


def _has_tables(canonical: Path) -> bool:
    return canonical.is_dir() and any((canonical / t).is_dir() for t in TABLES)


def _data_root(repo: Path) -> Path:
    env = os.environ.get("DASH_DATA_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    if _has_tables(repo / "data" / "canonical"):
        return repo / "data"
    if _has_tables(MAIN_CHECKOUT / "data" / "canonical"):
        return MAIN_CHECKOUT / "data"
    return repo / "data"


def _ledger(repo: Path) -> Path:
    env = os.environ.get("DASH_LEDGER")
    if env:
        return Path(env).expanduser().resolve()
    own = repo / "TRIAL_LEDGER.jsonl"
    if own.is_file():
        return own
    return MAIN_CHECKOUT / "TRIAL_LEDGER.jsonl"


@dataclass(frozen=True)
class Settings:
    repo: Path
    data_root: Path
    ledger_path: Path
    raw_root: Path
    var: Path
    store_cache_mb: float = 1024.0
    #: parse the newest manifest in a background thread at startup (tests may turn it off and call load())
    background_manifest: bool = True
    #: tests: replace the engine subprocess argv (list of str; ``{out}`` etc. are formatted in)
    run_argv_override: tuple[str, ...] | None = None
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def canonical(self) -> Path:
        return self.data_root / "canonical"

    @property
    def snapshots(self) -> Path:
        return self.data_root / "snapshots"

    @property
    def quarantine_file(self) -> Path:
        return self.data_root / "quarantine" / "quarantine.parquet"

    @property
    def knowledge(self) -> Path:
        return self.repo / "docs" / "knowledge"

    @property
    def gates_dir(self) -> Path:
        return self.repo / "docs" / "audits" / "gates"

    @property
    def catalog(self) -> Path:
        return Path(__file__).resolve().parents[1] / "catalog"

    @property
    def registry_db(self) -> Path:
        return self.var / "registry.sqlite"

    @property
    def eval_ws(self) -> Path | None:
        """``EVAL_WS`` for engine subprocesses: the workspace whose ``data/`` holds the canonical layer, when it is
        not the code repo (a worktree). ``src.backtest.event_driven`` reads ``$EVAL_WS/data/canonical``."""
        return None if self.data_root == self.repo / "data" else self.data_root.parent

    def with_(self, **kw: object) -> Settings:
        return replace(self, **kw)  # type: ignore[arg-type]

    @classmethod
    def from_env(cls) -> Settings:
        repo = Path(os.environ.get("DASH_REPO", REPO_DEFAULT)).expanduser().resolve()
        var = Path(os.environ.get("DASH_VAR", repo / "dashboard" / "var")).expanduser().resolve()
        raw = Path(os.environ.get("DASH_RAW_ROOT", Path.home() / "quant" / "data" / "raw")).expanduser()
        return cls(repo=repo, data_root=_data_root(repo), ledger_path=_ledger(repo), raw_root=raw, var=var,
                   store_cache_mb=float(os.environ.get("DASH_STORE_CACHE_MB", "1024")))
