"""Compare two canonical roots up to a cutoff date (judge runbook, docs/infra/store.md "Lockbox build").

    uv run python scripts/verify_public_prefix.py --player data/canonical --lockbox <judge>/lockbox/canonical \\
        --cutoff 2025-06-30 [--json report.json]

For every partition ``<table>/instrument=<id>/year=<YYYY>/part-NNNNNN.parquet`` (``series=<key>`` for series-partitioned tables such as ``options_daily``):

* ``year < cutoff year``: the two files must be byte-identical (sha256).
* ``year == cutoff year``: the rows at or before ``cutoff 23:59:59 UTC`` must be identical (schema, values, order)
  in both files; the lockbox file may hold more rows after the cutoff. "At or before" uses the row's own date, the
  rule lockbox_split used to derive the public set and the lockbox ingest uses to drop rows: ``event_time`` for
  every table except ``macro_events`` (the release instant ``event_ts``; ``event_time`` is 60 days earlier for
  scheduled rows) and ``futures_stats`` (``available_ts`` = the vendor ``ts_recv`` the public split cut on).
* ``year > cutoff year``: the player must not have the partition at all.
* ``--all-rows``: apply the row comparison to every partition instead of the byte check (use it when a
  schedule-lead source such as the macro calendar is longer in the lockbox raw store, which puts later releases
  into an earlier year's partition; the report then says which rows differ instead of just "bytes differ").

A lockbox partition absent from the player is a difference when it holds rows at or before the cutoff. Exit 0 when
the prefix is identical, 1 otherwise; the report lists each difference with its kind. Reads only the two roots.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

PART_RE = re.compile(r"^(?P<table>[^/]+)/(?:instrument|series)=(?P<instrument>[^/]+)/year=(?P<year>\d{4})/(?P<file>part-\d+\.parquet)$")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parts(root: Path) -> dict[str, int]:
    """relpath -> partition year for every part file under ``root``."""
    out: dict[str, int] = {}
    for p in sorted(root.rglob("*.parquet")):
        rel = p.relative_to(root).as_posix()
        m = PART_RE.match(rel)
        if m:
            out[rel] = int(m["year"])
    return out


#: column that carries the row's own date (the public-split truncation rule); default event_time
PREFIX_COLUMN = {"macro_events": "event_ts", "futures_stats": "available_ts"}


def _prefix(path: Path, cutoff: pd.Timestamp, table: str) -> pa.Table:
    t = pq.read_table(path)
    col = PREFIX_COLUMN.get(table, "event_time")
    return t.filter(pc.less_equal(t.column(col), pa.scalar(cutoff.to_pydatetime(), pa.timestamp("us", "UTC"))))


def compare_roots(player: Path, lockbox: Path, cutoff: pd.Timestamp, all_rows: bool = False) -> dict[str, object]:
    """Compare the public prefix of ``lockbox`` with ``player``; see the module docstring for the rules."""
    cutoff_year = cutoff.year
    a, b = _parts(player), _parts(lockbox)
    diffs: list[dict[str, object]] = []
    checked = {"bytes": 0, "rows": 0}
    for rel, year in a.items():
        if year > cutoff_year:
            diffs.append({"kind": "player_after_cutoff", "file": rel})
            continue
        if rel not in b:
            diffs.append({"kind": "missing_in_lockbox", "file": rel})
            continue
        if year < cutoff_year and not all_rows:
            checked["bytes"] += 1
            ha, hb = _sha256(player / rel), _sha256(lockbox / rel)
            if ha != hb:
                diffs.append({"kind": "bytes_differ", "file": rel, "player_sha256": ha, "lockbox_sha256": hb})
            continue
        checked["rows"] += 1
        table = rel.split("/", 1)[0]
        ta, tb = _prefix(player / rel, cutoff, table), _prefix(lockbox / rel, cutoff, table)
        if ta.schema != tb.schema:
            diffs.append({"kind": "schema_differs", "file": rel, "player": str(ta.schema), "lockbox": str(tb.schema)})
        elif not ta.equals(tb):
            diffs.append({"kind": "rows_differ", "file": rel, "player_rows": ta.num_rows, "lockbox_rows": tb.num_rows})
    for rel, year in b.items():
        if rel in a or year > cutoff_year:
            continue
        n = _prefix(lockbox / rel, cutoff, rel.split("/", 1)[0]).num_rows if year == cutoff_year else pq.read_metadata(lockbox / rel).num_rows
        if n:
            diffs.append({"kind": "missing_in_player", "file": rel, "lockbox_rows_to_cutoff": n})
    by_kind: dict[str, int] = {}
    for d in diffs:
        by_kind[str(d["kind"])] = by_kind.get(str(d["kind"]), 0) + 1
    return {
        "player": str(player), "lockbox": str(lockbox), "cutoff_utc": str(cutoff), "all_rows": all_rows,
        "player_partitions": len(a), "lockbox_partitions": len(b), "checked": checked,
        "identical": not diffs, "differences": len(diffs), "by_kind": dict(sorted(by_kind.items())), "details": diffs,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--player", type=Path, required=True, help="the player's canonical root (public build)")
    ap.add_argument("--lockbox", type=Path, required=True, help="the judge's lockbox canonical root")
    ap.add_argument("--cutoff", required=True, metavar="YYYY-MM-DD", help="compare rows up to this date 23:59:59 UTC")
    ap.add_argument("--json", type=Path, default=None, help="write the full report here")
    ap.add_argument("--all-rows", action="store_true", help="row comparison for every partition (no byte check)")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.cutoff):
        ap.error("--cutoff must be YYYY-MM-DD")
    cutoff = pd.Timestamp(f"{args.cutoff}T23:59:59", tz="UTC")
    rep = compare_roots(args.player.expanduser().resolve(), args.lockbox.expanduser().resolve(), cutoff, args.all_rows)
    if args.json is not None:
        args.json.write_text(json.dumps(rep, indent=1) + "\n")
    summary = {k: v for k, v in rep.items() if k != "details"}
    print(json.dumps(summary, indent=1))
    for d in rep["details"][:20]:
        print(f"  {d['kind']}: {d['file']}", file=sys.stderr)
    if len(rep["details"]) > 20:
        print(f"  ... {len(rep['details']) - 20} more (see --json)", file=sys.stderr)
    return 0 if rep["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
