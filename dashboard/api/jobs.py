"""Subprocess job runner: one log file per job under ``dashboard/var/jobs/``, state in the sqlite registry.

A job is queued, then started when fewer than ``max_concurrent`` jobs run (engine runs take GBs of RAM). A watcher
thread waits for the process, records the exit code and calls the job's ``on_exit`` hook (the runs adapter parses
``summary.json`` there). Cancel sends SIGTERM to the job's process group. On startup, jobs left ``running`` by a
previous server whose pid is gone are marked failed.
"""
from __future__ import annotations

import os
import signal
import subprocess
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from dashboard.api.registry import Registry, utcnow

TERMINAL = frozenset({"succeeded", "failed", "cancelled"})


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


class JobRunner:
    def __init__(self, registry: Registry, var: Path, max_concurrent: int = 2) -> None:
        self.reg = registry
        self.dir = var / "jobs"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.max_concurrent = max_concurrent
        self._lock = threading.RLock()
        self._procs: dict[str, subprocess.Popen[bytes]] = {}
        self._hooks: dict[str, Callable[[str, int | None, str], None]] = {}
        self._queue: list[str] = []
        self._cancelled: set[str] = set()

    # ------------------------------------------------------------------ lifecycle
    def recover(self) -> int:
        n = 0
        for j in self.reg.list_jobs():
            if j["state"] == "running" and not _alive(j.get("pid")):
                self.reg.update_job(j["job_id"], state="failed", finished_at=utcnow(), returncode=None)
                self._append_log(j["job_id"], "[dashboard] process gone after a server restart: marked failed")
                n += 1
            elif j["state"] == "queued":
                self.reg.update_job(j["job_id"], state="cancelled", finished_at=utcnow())
                n += 1
        return n

    def submit(self, kind: str, argv: list[str], ref: str | None, *, cwd: Path, env: dict[str, str] | None = None,
               on_exit: Callable[[str, int | None, str], None] | None = None, job_id: str | None = None) -> str:
        job_id = job_id or f"j-{uuid.uuid4().hex[:12]}"
        log_path = self.dir / f"{job_id}.log"
        log_path.touch()
        self.reg.insert_job({"job_id": job_id, "kind": kind, "state": "queued", "ref": ref, "argv": argv,
                             "log_path": str(log_path), "cwd": str(cwd), "env": env or {}})
        if on_exit is not None:
            self._hooks[job_id] = on_exit
        with self._lock:
            self._queue.append(job_id)
        self._pump()
        return job_id

    def _running(self) -> int:
        return sum(1 for p in self._procs.values() if p.poll() is None)

    def _pump(self) -> None:
        with self._lock:
            while self._queue and self._running() < self.max_concurrent:
                jid = self._queue.pop(0)
                if jid in self._cancelled:
                    continue
                self._start(jid)

    def _start(self, job_id: str) -> None:
        j = self.reg.get_job(job_id)
        assert j is not None
        env = {**os.environ, **(j.get("env") or {})}
        log = open(j["log_path"], "ab", buffering=0)
        log.write(f"[dashboard] {utcnow()} $ {' '.join(j['argv'])}\n".encode())
        try:
            proc = subprocess.Popen(j["argv"], cwd=j["cwd"], env=env, stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            log.write(f"[dashboard] failed to start: {e}\n".encode())
            log.close()
            self.reg.update_job(job_id, state="failed", started_at=utcnow(), finished_at=utcnow())
            self._fire(job_id, None, "failed")
            return
        self._procs[job_id] = proc
        self.reg.update_job(job_id, state="running", started_at=utcnow(), pid=proc.pid)
        threading.Thread(target=self._wait, args=(job_id, proc, log), name=f"job-{job_id}", daemon=True).start()

    def _wait(self, job_id: str, proc: subprocess.Popen[bytes], log: Any) -> None:
        rc = proc.wait()
        state = "cancelled" if job_id in self._cancelled else ("succeeded" if rc == 0 else "failed")
        try:
            log.write(f"[dashboard] {utcnow()} exit {rc} -> {state}\n".encode())
        finally:
            log.close()
        self._fire(job_id, rc, state)
        with self._lock:
            self._procs.pop(job_id, None)
        self._pump()

    def _fire(self, job_id: str, rc: int | None, state: str) -> None:
        hook = self._hooks.pop(job_id, None)
        if hook is not None:
            try:
                hook(job_id, rc, state)
            except Exception as e:  # a hook failure is logged in the job, never swallowed silently
                self._append_log(job_id, f"[dashboard] on_exit hook failed: {type(e).__name__}: {e}")
                if state == "succeeded":
                    state = "failed"
        self.reg.update_job(job_id, state=state, finished_at=utcnow(), returncode=rc)

    def cancel(self, job_id: str) -> bool:
        j = self.reg.get_job(job_id)
        if j is None:
            raise KeyError(job_id)
        if j["state"] in TERMINAL:
            return False
        self._cancelled.add(job_id)
        with self._lock:
            if job_id in self._queue:
                self._queue.remove(job_id)
                self.reg.update_job(job_id, state="cancelled", finished_at=utcnow())
                self._fire(job_id, None, "cancelled")
                return True
            proc = self._procs.get(job_id)
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        return True

    def wait(self, job_id: str, timeout: float | None = None) -> str:
        """Block until the job reaches a terminal state (tests / seeding)."""
        import time

        t0 = time.monotonic()
        while True:
            j = self.reg.get_job(job_id)
            if j and j["state"] in TERMINAL and job_id not in self._procs and job_id not in self._hooks:
                return j["state"]
            if timeout is not None and time.monotonic() - t0 > timeout:
                return j["state"] if j else "missing"
            time.sleep(0.1)

    # ------------------------------------------------------------------ logs
    def _append_log(self, job_id: str, line: str) -> None:
        with open(self.dir / f"{job_id}.log", "a") as fh:
            fh.write(line + "\n")

    def log_path(self, job_id: str) -> Path:
        j = self.reg.get_job(job_id)
        if j is None:
            raise KeyError(job_id)
        return Path(j["log_path"])

    def tail(self, job_id: str, n: int = 200) -> list[str]:
        p = self.log_path(job_id)
        try:
            with p.open("rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 256 * 1024))
                data = fh.read().decode("utf-8", "replace")
        except OSError:
            return []
        return data.splitlines()[-n:]

    def running_count(self) -> int:
        return len(self.reg.list_jobs("running")) + len(self.reg.list_jobs("queued"))
