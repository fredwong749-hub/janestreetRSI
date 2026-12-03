"""Critical alerts that HALT new orders (Rubric C11).

Knight Capital's 97 "BNET reject" e-mails were not designed as alerts and nobody watched them. Here a
critical alert is wired to the gateway: :meth:`AlertManager.raise_alert` calls ``gateway.halt`` FIRST,
then notifies; a failing notifier can never prevent the halt. Critical kinds cannot be downgraded by
the caller. A halt stays until a named human clears it (``gateway.clear_halt``).

Critical kinds: ``RECON_BREAK``, ``STALE_MARKET_DATA``, ``LOSS_LIMIT``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

import yaml

from src.oms.risk_gateway import DEFAULT_RISK_PATH, InMemoryAudit

AuditAppend = Callable[[str, dict], None]

CRITICAL_KINDS = frozenset({"RECON_BREAK", "STALE_MARKET_DATA", "LOSS_LIMIT"})
SEVERITIES = ("INFO", "WARNING", "CRITICAL")


@dataclass(frozen=True)
class Alert:
    kind: str
    severity: str
    detail: str
    key: str = ""  # e.g. instrument; halt reason = "ALERT:<kind>[:<key>]"

    @property
    def halt_reason(self) -> str:
        return f"ALERT:{self.kind}" + (f":{self.key}" if self.key else "")


class AlertManager:
    def __init__(
        self,
        gateway: Any,
        *,
        audit_append: AuditAppend | None = None,
        notifiers: Iterable[Callable[[Alert], None]] = (),
        clock: Callable[[], float] = time.monotonic,
        risk_path: str | Path = DEFAULT_RISK_PATH,
    ) -> None:
        cfg = yaml.safe_load(Path(risk_path).read_text())
        self.gateway = gateway
        self.audit_append: AuditAppend = audit_append if audit_append is not None else InMemoryAudit()
        self.notifiers = list(notifiers)
        self.clock = clock
        self.stale_after_s = float(cfg["alerts"]["stale_market_data_seconds"])
        self.daily_loss_limit = float(cfg["daily_loss_limit_usd"])
        self.raised: list[Alert] = []

    def raise_alert(self, alert: Alert) -> Alert:
        if alert.kind in CRITICAL_KINDS and alert.severity != "CRITICAL":
            alert = Alert(alert.kind, "CRITICAL", alert.detail, alert.key)  # never downgraded
        if alert.severity not in SEVERITIES:
            alert = Alert(alert.kind, "CRITICAL", f"unknown severity {alert.severity!r}: {alert.detail}", alert.key)
        if alert.severity == "CRITICAL":
            self.gateway.halt(alert.halt_reason, source="alerts")  # halt BEFORE anything that can fail
        self.raised.append(alert)
        self.audit_append(
            "alert", {"kind": alert.kind, "severity": alert.severity, "detail": alert.detail, "key": alert.key,
                      "halted": alert.severity == "CRITICAL"}
        )
        for n in self.notifiers:
            try:
                n(alert)
            except Exception as e:
                self.audit_append("alert_notify_failed", {"kind": alert.kind, "error": f"{type(e).__name__}: {e}"})
        return alert

    # ---- monitors ----------------------------------------------------------------------------
    def check_market_data(self, instruments: Iterable[str] | None = None, now: float | None = None) -> list[Alert]:
        """Reference price older than ``stale_market_data_seconds`` (or absent) -> critical."""
        t = self.clock() if now is None else now
        names = list(instruments) if instruments is not None else list(self.gateway.ref_price_ts)
        out = []
        for inst in names:
            ts = self.gateway.ref_price_ts.get(inst)
            age = None if ts is None else t - ts
            if age is None or age > self.stale_after_s:
                out.append(
                    self.raise_alert(Alert("STALE_MARKET_DATA", "CRITICAL", f"{inst}: age {age} s > {self.stale_after_s} s", inst))
                )
        return out

    def check_recon(self, report: Any) -> list[Alert]:
        """Any reconciliation break -> critical; busts/corrections alone -> warning (sign-off still blocked)."""
        if report.breaks:
            ids = [i.item_id for i in report.breaks]
            return [self.raise_alert(Alert("RECON_BREAK", "CRITICAL", f"{len(ids)} break(s): {ids}", report.trade_date))]
        if report.review_items:
            ids = [i.item_id for i in report.review_items]
            return [self.raise_alert(Alert("RECON_REVIEW", "WARNING", f"review items: {ids}", report.trade_date))]
        return []

    def check_daily_loss(self, daily_pnl: float) -> list[Alert]:
        """Loss strictly above the risk.yaml limit -> critical (the gateway's own check rejects too)."""
        loss = -float(daily_pnl)
        if loss > self.daily_loss_limit:
            return [self.raise_alert(Alert("LOSS_LIMIT", "CRITICAL", f"loss {loss} > limit {self.daily_loss_limit}"))]
        return []
