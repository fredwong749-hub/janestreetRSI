"""Two-source reconciliation report (``data/snapshots/<snapshot_id>.recon.json``, written by src.validate.recon)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def read_recon(snapshots: Path, snapshot_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{64}", snapshot_id):
        raise KeyError(snapshot_id)
    p = snapshots / f"{snapshot_id}.recon.json"
    if not p.is_file():
        raise FileNotFoundError(f"{p.name} not found")
    return json.loads(p.read_text())
