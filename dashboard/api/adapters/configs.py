"""Config / markdown file access, path-restricted (no traversal outside the allowed roots)."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path
from typing import Any

import yaml


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def safe_path(repo: Path, rel: str, roots: tuple[str, ...], suffixes: tuple[str, ...]) -> Path:
    """``rel`` resolved under ``repo``; must stay inside one of ``roots`` (repo-relative) and end in a suffix."""
    if not rel or "\x00" in rel:
        raise PermissionError("empty path")
    p = (repo / rel).resolve()
    repo_r = repo.resolve()
    ok_root = any(p == (repo_r / r).resolve() or (repo_r / r).resolve() in p.parents for r in roots)
    if not ok_root:
        raise PermissionError(f"path outside {roots}: {rel}")
    if not p.name.endswith(suffixes):
        raise PermissionError(f"suffix not allowed: {rel}")
    if not p.is_file():
        raise FileNotFoundError(rel)
    return p


def config_file(repo: Path, rel: str) -> dict[str, Any]:
    p = safe_path(repo, rel, ("configs",), (".yaml", ".yml"))
    return {"path": p.relative_to(repo.resolve()).as_posix(), "yaml": p.read_text(), "sha256": sha256_file(p)}


def yaml_version(p: Path) -> str | None:
    try:
        v = (yaml.safe_load(p.read_text()) or {}).get("version")
    except (OSError, yaml.YAMLError):
        return None
    return None if v is None else str(v)


def git_history(repo: Path, rel: str, n: int = 20) -> list[str]:
    """``<date> <short sha> <subject>`` lines of the commits touching ``rel`` (local git, no network)."""
    try:
        out = subprocess.run(["git", "-C", str(repo), "log", f"-n{n}", "--format=%ad %h %s", "--date=short", "--", rel],
                             capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line for line in out.splitlines() if line.strip()]


def version_comment_history(p: Path) -> list[str]:
    """Fallback history: the ``1.x.y (TASK): ...`` fragments of the ``version:`` line comment."""
    for line in p.read_text().splitlines():
        if line.startswith("version:") and "#" in line:
            return [s.strip() for s in re.split(r";\s*", line.split("#", 1)[1]) if s.strip()]
    return []
