"""Three-way end-of-day reconciliation: OMS vs drop-copy vs broker statement (Rubric C7).

Each source is a list of execution records (FIX ExecType: ``F`` trade, ``H`` trade cancel = bust,
``G`` trade correct). A source is first reduced to its EFFECTIVE trade set: busts remove the referenced
trade, corrections replace its qty/price. The three effective sets are then compared trade by trade
(keyed by the original ``exec_id``), and end-of-day positions are compared too.

Every difference becomes a :class:`ReconItem`. Two classes:

* breaks (anything that disagrees, is missing, duplicated, orphaned or mis-positioned) - can never be
  acknowledged away; the day cannot be signed off until a clean re-run;
* review items (``BUST``, ``CORRECTION``) - listed even when all three sources agree, and block
  sign-off until a named human acknowledges each one.

:func:`sign_off` refuses while any break exists or any review item is unacknowledged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from src.oms.risk_gateway import is_human_principal

SOURCES = ("oms", "dropcopy", "statement")
REVIEW_KINDS = frozenset({"BUST", "CORRECTION"})
PRICE_TOL = 1e-9

AuditAppend = Callable[[str, dict], None]


@dataclass(frozen=True)
class ExecRecord:
    exec_id: str
    order_id: str
    instrument: str
    side: str  # BUY | SELL
    qty: float
    price: float
    exec_type: str = "F"  # F trade, H bust, G correction
    ref_exec_id: str | None = None  # for H/G: the trade being busted/corrected

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ExecRecord":
        return cls(
            str(d["exec_id"]), str(d.get("order_id", "")), str(d.get("instrument", "")), str(d.get("side", "")),
            float(d.get("qty", 0.0)), float(d.get("price", 0.0)), str(d.get("exec_type", "F")), d.get("ref_exec_id"),
        )


@dataclass(frozen=True)
class ReconItem:
    kind: str
    key: str  # trade exec_id, or instrument for positions
    sources: tuple[str, ...]
    detail: str

    @property
    def item_id(self) -> str:
        return f"{self.kind}:{self.key}:{'+'.join(self.sources)}"

    @property
    def is_break(self) -> bool:
        return self.kind not in REVIEW_KINDS


@dataclass(frozen=True)
class ReconReport:
    trade_date: str
    items: tuple[ReconItem, ...]
    positions: Mapping[str, Mapping[str, float]]  # source -> instrument -> qty

    @property
    def breaks(self) -> tuple[ReconItem, ...]:
        return tuple(i for i in self.items if i.is_break)

    @property
    def review_items(self) -> tuple[ReconItem, ...]:
        return tuple(i for i in self.items if not i.is_break)

    @property
    def signoff_blocked(self) -> bool:
        return bool(self.items)

    def kinds(self) -> set[str]:
        return {i.kind for i in self.items}


class SignOffBlocked(RuntimeError):
    pass


@dataclass(frozen=True)
class SignOff:
    trade_date: str
    operator: str
    acknowledged: Mapping[str, str] = field(default_factory=dict)


def effective_trades(records: Iterable[ExecRecord], source: str) -> tuple[dict[str, ExecRecord], list[ReconItem]]:
    trades: dict[str, ExecRecord] = {}
    items: list[ReconItem] = []
    adjustments: list[ExecRecord] = []
    seen: set[str] = set()
    for r in records:
        if r.exec_id in seen:
            items.append(ReconItem("DUPLICATE_EXEC_ID", r.exec_id, (source,), f"exec_id {r.exec_id} appears twice in {source}"))
            continue
        seen.add(r.exec_id)
        if r.exec_type == "F":
            trades[r.exec_id] = r
        elif r.exec_type in ("H", "G"):
            adjustments.append(r)
        else:
            items.append(ReconItem("UNKNOWN_EXEC_TYPE", r.exec_id, (source,), f"exec_type {r.exec_type!r}"))
    for r in adjustments:
        ref = r.ref_exec_id
        if ref is None or ref not in trades:
            kind = "ORPHAN_BUST" if r.exec_type == "H" else "ORPHAN_CORRECTION"
            items.append(ReconItem(kind, str(ref), (source,), f"{r.exec_id} references unknown/removed trade {ref}"))
            continue
        if r.exec_type == "H":
            del trades[ref]
            items.append(ReconItem("BUST", ref, (source,), f"busted by {r.exec_id}"))
        else:
            old = trades[ref]
            trades[ref] = ExecRecord(old.exec_id, old.order_id, old.instrument, old.side, r.qty, r.price, "F")
            items.append(
                ReconItem("CORRECTION", ref, (source,), f"corrected by {r.exec_id}: qty {old.qty}->{r.qty} px {old.price}->{r.price}")
            )
    return trades, items


def _positions(opening: Mapping[str, float], trades: Mapping[str, ExecRecord]) -> dict[str, float]:
    pos = {k: float(v) for k, v in opening.items()}
    for t in trades.values():
        pos[t.instrument] = pos.get(t.instrument, 0.0) + (t.qty if t.side == "BUY" else -t.qty)
    return pos


def reconcile(
    trade_date: str,
    oms: Iterable[ExecRecord],
    dropcopy: Iterable[ExecRecord],
    statement: Iterable[ExecRecord],
    *,
    opening_positions: Mapping[str, float] | None = None,
    statement_positions: Mapping[str, float] | None = None,
    audit_append: AuditAppend | None = None,
) -> ReconReport:
    opening = dict(opening_positions or {})
    eff: dict[str, dict[str, ExecRecord]] = {}
    items: list[ReconItem] = []
    for name, recs in zip(SOURCES, (oms, dropcopy, statement)):
        eff[name], its = effective_trades(recs, name)
        items.extend(its)

    for key in sorted(set().union(*(eff[s].keys() for s in SOURCES))):
        have = {s: eff[s].get(key) for s in SOURCES}
        missing = [s for s in SOURCES if have[s] is None]
        for s in missing:
            items.append(ReconItem(f"MISSING_IN_{s.upper()}", key, (s,), f"trade {key} absent from {s}"))
        present = [(s, r) for s, r in have.items() if r is not None]
        base_s, base = present[0]
        for s, r in present[1:]:
            for fld, kind in (("instrument", "INSTRUMENT_MISMATCH"), ("side", "SIDE_MISMATCH"), ("order_id", "ORDER_ID_MISMATCH")):
                if getattr(r, fld) != getattr(base, fld):
                    items.append(ReconItem(kind, key, (base_s, s), f"{fld}: {getattr(base, fld)!r} vs {getattr(r, fld)!r}"))
            if r.qty != base.qty:
                items.append(ReconItem("QTY_MISMATCH", key, (base_s, s), f"qty {base.qty} vs {r.qty}"))
            if abs(r.price - base.price) > PRICE_TOL:
                items.append(ReconItem("PRICE_MISMATCH", key, (base_s, s), f"price {base.price} vs {r.price}"))

    positions = {s: _positions(opening, eff[s]) for s in SOURCES}
    if statement_positions is not None:
        positions["statement_stated"] = {k: float(v) for k, v in statement_positions.items()}
    insts = sorted(set().union(*(p.keys() for p in positions.values())))
    names = list(positions)
    for inst in insts:
        vals = {s: positions[s].get(inst, 0.0) for s in names}
        if len(set(vals.values())) > 1:
            items.append(ReconItem("POSITION_MISMATCH", inst, tuple(names), ", ".join(f"{s}={v:g}" for s, v in vals.items())))

    rep = ReconReport(trade_date, tuple(items), positions)
    if audit_append is not None:
        audit_append(
            "recon_report",
            {"trade_date": trade_date, "n_items": len(items), "n_breaks": len(rep.breaks), "items": [i.item_id for i in items]},
        )
    return rep


def sign_off(report: ReconReport, operator: str, acknowledged: Mapping[str, str] | None = None, *, audit_append: AuditAppend | None = None) -> SignOff:
    """End-of-day sign-off. Refuses breaks, unacknowledged busts/corrections and automated operators."""
    ack = dict(acknowledged or {})
    why = []
    if not is_human_principal(operator):
        why.append(f"operator {operator!r} is not a named human")
    if report.breaks:
        why.append(f"{len(report.breaks)} break(s): {[i.item_id for i in report.breaks]}")
    pending = [i.item_id for i in report.review_items if not str(ack.get(i.item_id, "")).strip()]
    if pending:
        why.append(f"unacknowledged review items: {pending}")
    if audit_append is not None:
        audit_append("recon_signoff", {"trade_date": report.trade_date, "operator": operator, "ok": not why, "why": why})
    if why:
        raise SignOffBlocked("; ".join(why))
    return SignOff(report.trade_date, operator, ack)
