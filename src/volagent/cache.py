"""Derived artefacts of the volatility agent under ``var/volagent/`` (git-ignored by a ``.gitignore`` the module writes
into that directory). These files are OUTPUTS computed from ``Store.as_of`` reads (``data.py``); they are never
canonical data and nothing here reads ``data/raw`` or ``data/canonical``. Re-running ``python -m src.volagent.cache``
rebuilds them from the store.
"""
from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
VAR = REPO / "var" / "volagent"
BASE_FILES = ("spx", "index", "vx", "macro", "set", "chain")


def ensure_dir(d: Path = VAR) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    if not gi.exists():
        gi.write_text("*\n")
    return d


def path(name: str, d: Path = VAR) -> Path:
    return d / f"{name}.parquet"


def write(name: str, df: pd.DataFrame, d: Path = VAR) -> Path:
    ensure_dir(d)
    p = path(name, d)
    df.to_parquet(p, index=True)
    return p


def read(name: str, d: Path = VAR) -> pd.DataFrame:
    """Read a DERIVED artefact written by :func:`write` (never canonical data)."""
    return pd.read_parquet(path(name, d))


def build_base(store_root: str | None = None, d: Path = VAR) -> dict:
    """Extract every base input from the store once (wall ~2-4 min, RSS ~3 GB) and record provenance."""
    from src.volagent import data as D

    t0 = time.time()
    st = D.store(store_root)
    meta: dict = {"snapshot_id": D.snapshot_id(st), "cutoff": str(D.CUTOFF), "window": [str(D.START.date()), str(D.END.date())]}
    spx = D.load_spx(st)
    write("spx", spx, d)
    write("index", D.load_index(st), d)
    write("vx", D.load_vx(st), d)
    write("macro", D.load_macro(st), d)
    write("set", D.load_set(st).to_frame(), d)
    chain, stats = D.load_chain(st, progress=True)
    write("chain", chain, d)
    meta.update({"chain": stats, "chain_rows": len(chain), "spx_sessions": len(spx),
                 "wall_s": round(time.time() - t0, 1),
                 "max_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2)})
    (ensure_dir(d) / "base_meta.json").write_text(json.dumps(meta, indent=1, default=str))
    return meta


def base_meta(d: Path = VAR) -> dict:
    return json.loads((d / "base_meta.json").read_text())


if __name__ == "__main__":   # pragma: no cover
    ap = argparse.ArgumentParser(description="extract the volatility agent's base inputs via Store.as_of")
    ap.add_argument("--store", default=None)
    a = ap.parse_args()
    print(json.dumps(build_base(a.store), indent=1, default=str))
