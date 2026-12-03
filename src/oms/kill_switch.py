"""Kill switch as an independent OS process with a manual-only re-arm (Rubric C5).

Layout::

    OMS process                                   kill-switch process (spawned, separate PID)
    -----------                                   ------------------------------------------
    KillSwitch.trigger()  --TRIP-->  cmd queue -> sets the shared ``engaged`` flag
                                                  writes a one-time re-arm code to the operator
                                                  channel file (mode 0600, out of band)
    listener thread      <--ENGAGED-- evt queue <-
      gateway.cancel_all()  (cancel for every open order), measures elapsed, audits
    RiskGateway.submit() reads ``engaged`` from shared memory on EVERY order -> rejects

* The gateway reads the flag straight from shared memory, so new orders are rejected the moment the
  kill process sets it, even if the OMS listener thread is stuck. If the kill process dies,
  :meth:`KillSwitch.is_engaged` returns True (fail closed).
* Re-arm is decided inside the kill process and needs ALL of: a named human operator (not an
  automated principal), the exact confirmation phrase ``RE-ARM <switch_id> TRIP <n>``, and the
  one-time code of the CURRENT trip, read by a person from the operator channel. Nothing in ``src/``
  calls :meth:`KillSwitch.rearm`; there is no timer, retry or auto-recovery path. Codes are
  single-use; a code from an earlier trip never works.
* Every action (trigger, engage + cancels + elapsed time, each re-arm attempt) is audited.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import multiprocessing as mp
import os
import queue
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

from src.oms.risk_gateway import AUTOMATED_PRINCIPALS, DEFAULT_RISK_PATH, InMemoryAudit

AuditAppend = Callable[[str, dict], None]


def rearm_phrase(switch_id: str, trip_seq: int) -> str:
    return f"RE-ARM {switch_id} TRIP {trip_seq}"


def _h(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _kill_process_main(switch_id: str, engaged: Any, cmd_q: Any, evt_q: Any, channel_path: str) -> None:
    """Body of the independent kill-switch process. Owns the flag and the re-arm decision."""
    trip_seq = 0
    code_hash: str | None = None
    used: set[str] = set()
    evt_q.put(("READY", os.getpid()))
    while True:
        cmd = cmd_q.get()
        op = cmd[0]
        if op == "STOP":
            return
        if op == "TRIP":
            _, req_id, reason, source, t0 = cmd
            engaged.set()
            t_flag = time.monotonic()
            if code_hash is None:  # a new trip; a re-trip while engaged keeps the outstanding code
                trip_seq += 1
                code = secrets.token_hex(8)
                code_hash = _h(code)
                tmp = channel_path + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    json.dump({"switch_id": switch_id, "trip_seq": trip_seq, "code": code,
                               "phrase": rearm_phrase(switch_id, trip_seq), "reason": reason}, f)
                os.replace(tmp, channel_path)
            evt_q.put(("ENGAGED", req_id, trip_seq, reason, source, t0, t_flag))
        elif op == "REARM":
            _, req_id, operator, code, phrase = cmd
            if not engaged.is_set() or code_hash is None:
                ok, why = False, "not engaged"
            elif not isinstance(operator, str) or operator.strip().lower() in AUTOMATED_PRINCIPALS:
                ok, why = False, f"automatic re-arm refused: operator {operator!r} is not a named human"
            elif phrase != rearm_phrase(switch_id, trip_seq):
                ok, why = False, "confirmation phrase does not match the current trip"
            elif not isinstance(code, str) or _h(code) in used:
                ok, why = False, "re-arm code missing or already used"
            elif _h(code) != code_hash:
                ok, why = False, "re-arm code does not match the current trip"
            else:
                ok, why = True, "re-armed by human operator"
                used.add(code_hash)
                code_hash = None
                engaged.clear()
            evt_q.put(("REARM_RESULT", req_id, ok, why, trip_seq, operator))


@dataclass
class DrillRecord:
    trip_seq: int
    reason: str
    elapsed_s: float  # trigger() call -> flag set AND every cancel issued
    flag_latency_s: float  # trigger() call -> flag set in the kill process
    cancelled: list[str] = field(default_factory=list)
    within_budget: bool = True


@dataclass(frozen=True)
class RearmResult:
    ok: bool
    why: str
    trip_seq: int


class KillSwitch:
    """Handle in the OMS process. Pass it to ``RiskGateway(kill_switch=...)`` and :meth:`attach` the gateway."""

    def __init__(
        self,
        switch_id: str = "ks-1",
        *,
        audit_append: AuditAppend | None = None,
        channel_dir: str | Path | None = None,
        risk_path: str | Path = DEFAULT_RISK_PATH,
    ) -> None:
        self.switch_id = switch_id
        self.audit_append: AuditAppend = audit_append if audit_append is not None else InMemoryAudit()
        self.max_seconds = float(yaml.safe_load(Path(risk_path).read_text())["kill_switch"]["max_seconds"])
        cdir = Path(channel_dir) if channel_dir is not None else Path(tempfile.mkdtemp(prefix="killswitch-"))
        self.operator_channel = cdir / f"{switch_id}.rearm.json"
        self._ctx = mp.get_context("spawn")
        self._engaged = self._ctx.Event()
        self._cmd_q = self._ctx.Queue()
        self._evt_q = self._ctx.Queue()
        self._proc: Any = None
        self.pid: int | None = None
        self._listener: threading.Thread | None = None
        self._cancel: Callable[[str], list[str]] | None = None
        self._ids = itertools.count(1)
        self._waiters: dict[int, tuple[threading.Event, list[Any]]] = {}
        self._wlock = threading.Lock()
        self._stopping = False
        self.drills: list[DrillRecord] = []

    # ---- lifecycle ---------------------------------------------------------------------------
    def start(self, timeout: float = 30.0) -> "KillSwitch":
        self._proc = self._ctx.Process(
            target=_kill_process_main,
            args=(self.switch_id, self._engaged, self._cmd_q, self._evt_q, str(self.operator_channel)),
            name=f"kill-switch-{self.switch_id}",
            daemon=True,
        )
        self._proc.start()
        msg = self._evt_q.get(timeout=timeout)
        assert msg[0] == "READY"
        self.pid = int(msg[1])
        self._listener = threading.Thread(target=self._listen, name="kill-switch-listener", daemon=True)
        self._listener.start()
        self.audit_append("kill_switch_started", {"switch_id": self.switch_id, "pid": self.pid, "max_seconds": self.max_seconds})
        return self

    def stop(self) -> None:
        self._stopping = True
        if self._proc is not None and self._proc.is_alive():
            self._cmd_q.put(("STOP",))
            self._proc.join(timeout=5)
            if self._proc.is_alive():
                self._proc.kill()
        if self._listener is not None:
            self._listener.join(timeout=2)

    def attach(self, gateway: Any) -> None:
        """Wire the cancel path: on trip, ``gateway.cancel_all`` is called for every open order."""
        self._cancel = gateway.cancel_all

    def is_engaged(self) -> bool:
        """Read on every order by the gateway. Not started or dead process = engaged (fail closed)."""
        if self._proc is None or not self._proc.is_alive():
            return True
        return self._engaged.is_set()

    # ---- commands ----------------------------------------------------------------------------
    def _request(self, cmd: tuple, timeout: float) -> list[Any]:
        req_id = next(self._ids)
        ev, box = threading.Event(), []
        with self._wlock:
            self._waiters[req_id] = (ev, box)
        self._cmd_q.put((cmd[0], req_id) + cmd[1:])
        if not ev.wait(timeout):
            raise TimeoutError(f"kill switch did not answer {cmd[0]} within {timeout}s")
        return box

    def trigger(self, reason: str, source: str = "human", timeout: float = 5.0) -> DrillRecord:
        t0 = time.monotonic()
        self.audit_append("kill_trigger", {"switch_id": self.switch_id, "reason": reason, "source": source, "t0": t0})
        box = self._request(("TRIP", reason, source, t0), timeout)
        return box[0]

    def rearm(self, operator: str, code: str | None, phrase: str | None, timeout: float = 5.0) -> RearmResult:
        """Manual re-arm. Fails unless a named human supplies the current trip's code and phrase."""
        self.audit_append("kill_rearm_attempt", {"switch_id": self.switch_id, "operator": operator})
        box = self._request(("REARM", operator, code, phrase), timeout)
        return box[0]

    # ---- listener (OMS side) -----------------------------------------------------------------
    def _resolve(self, req_id: int, value: Any) -> None:
        with self._wlock:
            ev, box = self._waiters.pop(req_id, (None, None))
        if ev is not None:
            box.append(value)
            ev.set()

    def _listen(self) -> None:
        while not self._stopping:
            try:
                msg = self._evt_q.get(timeout=0.2)
            except queue.Empty:
                if self._proc is None or not self._proc.is_alive():
                    if not self._stopping:
                        self.audit_append("kill_switch_process_dead", {"switch_id": self.switch_id})
                    return
                continue
            if msg[0] == "ENGAGED":
                _, req_id, trip_seq, reason, source, t0, t_flag = msg
                ids: list[str] = []
                cancel_error = ""
                if self._cancel is not None:
                    try:
                        ids = list(self._cancel(f"KILL_SWITCH:{reason}"))
                    except Exception as e:  # the flag is already set; record the failure loudly
                        cancel_error = f"{type(e).__name__}: {e}"
                t_done = time.monotonic()
                rec = DrillRecord(trip_seq, reason, t_done - t0, t_flag - t0, ids)
                rec.within_budget = rec.elapsed_s < self.max_seconds and not cancel_error
                self.drills.append(rec)
                self.audit_append(
                    "kill_engaged",
                    {
                        "switch_id": self.switch_id,
                        "trip_seq": trip_seq,
                        "reason": reason,
                        "source": source,
                        "flag_latency_s": rec.flag_latency_s,
                        "elapsed_s": rec.elapsed_s,
                        "max_seconds": self.max_seconds,
                        "within_budget": rec.within_budget,
                        "cancelled": ids,
                        "n_cancelled": len(ids),
                        "cancel_error": cancel_error,
                    },
                )
                self._resolve(req_id, rec)
            elif msg[0] == "REARM_RESULT":
                _, req_id, ok, why, trip_seq, operator = msg
                self.audit_append(
                    "kill_rearm", {"switch_id": self.switch_id, "ok": ok, "why": why, "trip_seq": trip_seq, "operator": operator}
                )
                self._resolve(req_id, RearmResult(ok, why, trip_seq))
