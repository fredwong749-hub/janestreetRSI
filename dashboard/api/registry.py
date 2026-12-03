"""The dashboard's own run / job registry (sqlite, ``dashboard/var/registry.sqlite``).

The only thing the dashboard writes besides OMS sim audit files (DESIGN §1.2: everything else is displayed as is).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RUN_COLS = ("run_id", "strategy", "config_path", "config_hash", "snapshot_id", "seed", "engine_version", "state",
            "started_at", "finished_at", "out_dir", "stats", "origin", "job_id", "wall_s", "error", "created_at")
JOB_COLS = ("job_id", "kind", "state", "started_at", "finished_at", "ref", "argv", "log_path", "pid", "returncode",
            "created_at", "cwd", "env")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, strategy TEXT NOT NULL, config_path TEXT NOT NULL, config_hash TEXT, snapshot_id TEXT,
  seed INTEGER NOT NULL, engine_version TEXT, state TEXT NOT NULL, started_at TEXT, finished_at TEXT,
  out_dir TEXT NOT NULL, stats TEXT, origin TEXT NOT NULL, job_id TEXT, wall_s REAL, error TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  job_id TEXT PRIMARY KEY, kind TEXT NOT NULL, state TEXT NOT NULL, started_at TEXT, finished_at TEXT, ref TEXT,
  argv TEXT, log_path TEXT, pid INTEGER, returncode INTEGER, created_at TEXT NOT NULL, cwd TEXT, env TEXT
);
CREATE INDEX IF NOT EXISTS runs_strategy ON runs(strategy);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Registry:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # ------------------------------------------------------------------ generic
    def _insert(self, table: str, cols: tuple[str, ...], row: dict[str, Any]) -> None:
        vals = [json.dumps(row[c]) if c in ("stats", "argv", "env") and row.get(c) is not None else row.get(c) for c in cols]
        with self._lock:
            self._db.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)

    def _update(self, table: str, key: str, kid: str, fields: dict[str, Any]) -> None:
        if not fields:
            return
        sets, vals = [], []
        for k, v in fields.items():
            sets.append(f"{k} = ?")
            vals.append(json.dumps(v) if k in ("stats", "argv", "env") and v is not None else v)
        with self._lock:
            self._db.execute(f"UPDATE {table} SET {', '.join(sets)} WHERE {key} = ?", [*vals, kid])

    @staticmethod
    def _row(r: sqlite3.Row | None) -> dict[str, Any] | None:
        if r is None:
            return None
        d = dict(r)
        for k in ("stats", "argv", "env"):
            if d.get(k) is not None:
                d[k] = json.loads(d[k])
        return d

    # ------------------------------------------------------------------ runs
    def insert_run(self, row: dict[str, Any]) -> None:
        row.setdefault("created_at", utcnow())
        self._insert("runs", RUN_COLS, row)

    def update_run(self, run_id: str, **fields: Any) -> None:
        self._update("runs", "run_id", run_id, fields)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._row(self._db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone())

    def run_by_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._row(self._db.execute("SELECT * FROM runs WHERE job_id = ?", (job_id,)).fetchone())

    def list_runs(self, strategy: str | None = None, offset: int = 0, limit: int = 100) -> tuple[list[dict[str, Any]], int]:
        where, args = ("WHERE strategy = ?", [strategy]) if strategy else ("", [])
        with self._lock:
            total = self._db.execute(f"SELECT COUNT(*) FROM runs {where}", args).fetchone()[0]
            rows = self._db.execute(f"SELECT * FROM runs {where} ORDER BY created_at DESC, run_id DESC LIMIT ? OFFSET ?",
                                    [*args, limit, offset]).fetchall()
        return [self._row(r) for r in rows], int(total)  # type: ignore[misc]

    # ------------------------------------------------------------------ jobs
    def insert_job(self, row: dict[str, Any]) -> None:
        row.setdefault("created_at", utcnow())
        self._insert("jobs", JOB_COLS, row)

    def update_job(self, job_id: str, **fields: Any) -> None:
        self._update("jobs", "job_id", job_id, fields)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._row(self._db.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone())

    def list_jobs(self, state: str | None = None) -> list[dict[str, Any]]:
        where, args = ("WHERE state = ?", [state]) if state else ("", [])
        with self._lock:
            rows = self._db.execute(f"SELECT * FROM jobs {where} ORDER BY created_at DESC, job_id DESC", args).fetchall()
        return [self._row(r) for r in rows]  # type: ignore[misc]
