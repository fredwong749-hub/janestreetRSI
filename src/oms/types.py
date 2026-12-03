"""OMS value types: Order, ExecutionReport (FIX 35=8), OrderCancelReject (FIX 35=9), FillDelta.

Quantities are ``int`` (contracts). Prices are ``decimal.Decimal``; floats are refused at
construction so no float drift can enter an invariant. Field names map to FIX tags via
``FIX_TAGS``; enum values are the FIX wire values.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final


class Side(StrEnum):
    BUY = "1"
    SELL = "2"

    @property
    def sign(self) -> int:
        return 1 if self is Side.BUY else -1


class OrdType(StrEnum):
    MARKET = "1"
    LIMIT = "2"


class TimeInForce(StrEnum):
    DAY = "0"
    GTC = "1"
    IOC = "3"
    FOK = "4"


class ExecType(StrEnum):
    """FIX tag 150. PARTIAL_FILL/FILL are FIX 4.2 values; TRADE ('F') is the FIX 4.4+ value.
    All three are trades; the state machine treats them alike (with a 4.2 consistency check)."""

    NEW = "0"
    PARTIAL_FILL = "1"
    FILL = "2"
    DONE_FOR_DAY = "3"
    CANCELED = "4"
    REPLACED = "5"
    PENDING_CANCEL = "6"
    STOPPED = "7"
    REJECTED = "8"
    SUSPENDED = "9"
    PENDING_NEW = "A"
    CALCULATED = "B"
    EXPIRED = "C"
    RESTATED = "D"
    PENDING_REPLACE = "E"
    TRADE = "F"
    TRADE_CORRECT = "G"
    TRADE_CANCEL = "H"
    ORDER_STATUS = "I"


class OrdStatus(StrEnum):
    """FIX tag 39."""

    NEW = "0"
    PARTIALLY_FILLED = "1"
    FILLED = "2"
    DONE_FOR_DAY = "3"
    CANCELED = "4"
    REPLACED = "5"
    PENDING_CANCEL = "6"
    STOPPED = "7"
    REJECTED = "8"
    SUSPENDED = "9"
    PENDING_NEW = "A"
    CALCULATED = "B"
    EXPIRED = "C"
    ACCEPTED_FOR_BIDDING = "D"
    PENDING_REPLACE = "E"


TERMINAL: Final = frozenset({OrdStatus.FILLED, OrdStatus.CANCELED, OrdStatus.REJECTED, OrdStatus.EXPIRED})
PENDING: Final = frozenset({OrdStatus.PENDING_CANCEL, OrdStatus.PENDING_REPLACE})
TRADE_EXEC_TYPES: Final = frozenset({ExecType.TRADE, ExecType.PARTIAL_FILL, ExecType.FILL})

FIX_TAGS: Final[dict[str, int]] = {
    "cl_ord_id": 11, "orig_cl_ord_id": 41, "exec_id": 17, "exec_ref_id": 19, "exec_type": 150,
    "ord_status": 39, "instrument": 55, "side": 54, "order_qty": 38, "price": 44, "cum_qty": 14,
    "leaves_qty": 151, "last_qty": 32, "last_px": 31, "avg_px": 6, "poss_dup": 43,
    "transact_time": 60, "text": 58, "ord_type": 40, "tif": 59, "response_to": 434,
}


def _int(name: str, v: Any) -> None:
    if not isinstance(v, int) or isinstance(v, bool):
        raise TypeError(f"{name} must be int, got {type(v).__name__}")


def _dec(name: str, v: Any, optional: bool = False) -> None:
    if v is None and optional:
        return
    if not isinstance(v, Decimal):
        raise TypeError(f"{name} must be Decimal (no float), got {type(v).__name__}")
    if not v.is_finite():
        raise ValueError(f"{name} must be finite")


def _id(name: str, v: Any, optional: bool = False) -> None:
    if v is None and optional:
        return
    if not isinstance(v, str) or not v:
        raise TypeError(f"{name} must be a non-empty str")


def _to_jsonable(obj: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for f in fields(obj):
        v = getattr(obj, f.name)
        out[f.name] = str(v) if isinstance(v, (Decimal, StrEnum)) else v
    return out


@dataclass(frozen=True, slots=True)
class Order:
    cl_ord_id: str
    instrument: str
    side: Side
    qty: int
    ord_type: OrdType = OrdType.LIMIT
    limit_price: Decimal | None = None
    tif: TimeInForce = TimeInForce.DAY

    def __post_init__(self) -> None:
        _id("cl_ord_id", self.cl_ord_id)
        _id("instrument", self.instrument)
        _int("qty", self.qty)
        if self.qty <= 0:
            raise ValueError("qty must be > 0")
        object.__setattr__(self, "side", Side(self.side))
        object.__setattr__(self, "ord_type", OrdType(self.ord_type))
        object.__setattr__(self, "tif", TimeInForce(self.tif))
        _dec("limit_price", self.limit_price, optional=True)
        if (self.ord_type is OrdType.LIMIT) != (self.limit_price is not None):
            raise ValueError("limit orders need limit_price; market orders must not have one")

    def to_dict(self) -> dict[str, Any]:
        return _to_jsonable(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Order:
        lp = d.get("limit_price")
        return cls(d["cl_ord_id"], d["instrument"], Side(d["side"]), int(d["qty"]), OrdType(d["ord_type"]),
                   None if lp is None else Decimal(lp), TimeInForce(d["tif"]))


@dataclass(frozen=True, slots=True)
class ExecutionReport:
    """FIX ExecutionReport (35=8). Field -> tag in ``FIX_TAGS``."""

    exec_id: str            # 17
    exec_type: ExecType     # 150
    ord_status: OrdStatus   # 39
    cl_ord_id: str          # 11
    instrument: str         # 55
    side: Side              # 54
    order_qty: int          # 38
    cum_qty: int            # 14
    leaves_qty: int         # 151
    avg_px: Decimal         # 6
    last_qty: int = 0       # 32
    last_px: Decimal | None = None      # 31
    orig_cl_ord_id: str | None = None   # 41
    exec_ref_id: str | None = None      # 19
    price: Decimal | None = None        # 44
    poss_dup: bool = False              # 43
    transact_time: int = 0              # 60, ns since epoch UTC
    text: str = ""                      # 58

    def __post_init__(self) -> None:
        _id("exec_id", self.exec_id)
        _id("cl_ord_id", self.cl_ord_id)
        _id("instrument", self.instrument)
        _id("orig_cl_ord_id", self.orig_cl_ord_id, optional=True)
        _id("exec_ref_id", self.exec_ref_id, optional=True)
        object.__setattr__(self, "exec_type", ExecType(self.exec_type))
        object.__setattr__(self, "ord_status", OrdStatus(self.ord_status))
        object.__setattr__(self, "side", Side(self.side))
        for n in ("order_qty", "cum_qty", "leaves_qty", "last_qty", "transact_time"):
            _int(n, getattr(self, n))
        _dec("avg_px", self.avg_px)
        _dec("last_px", self.last_px, optional=True)
        _dec("price", self.price, optional=True)
        if not isinstance(self.poss_dup, bool):
            raise TypeError("poss_dup must be bool")

    def to_dict(self) -> dict[str, Any]:
        d = _to_jsonable(self)
        d["msg_type"] = "8"
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ExecutionReport:
        def dec(k: str) -> Decimal | None:
            return None if d.get(k) is None else Decimal(d[k])
        return cls(
            exec_id=d["exec_id"], exec_type=ExecType(d["exec_type"]), ord_status=OrdStatus(d["ord_status"]),
            cl_ord_id=d["cl_ord_id"], instrument=d["instrument"], side=Side(d["side"]),
            order_qty=int(d["order_qty"]), cum_qty=int(d["cum_qty"]), leaves_qty=int(d["leaves_qty"]),
            avg_px=Decimal(d["avg_px"]), last_qty=int(d.get("last_qty", 0)), last_px=dec("last_px"),
            orig_cl_ord_id=d.get("orig_cl_ord_id"), exec_ref_id=d.get("exec_ref_id"), price=dec("price"),
            poss_dup=bool(d.get("poss_dup", False)), transact_time=int(d.get("transact_time", 0)),
            text=d.get("text", ""),
        )

    def to_fix(self) -> dict[int, str]:
        """Tag -> wire value (35=8 included); None fields omitted."""
        out = {35: "8"}
        for f in fields(self):
            v = getattr(self, f.name)
            if v is None:
                continue
            out[FIX_TAGS[f.name]] = ("Y" if v else "N") if isinstance(v, bool) else str(v)
        return out


@dataclass(frozen=True, slots=True)
class OrderCancelReject:
    """FIX OrderCancelReject (35=9): a cancel (434=1) or replace (434=2) request was refused.
    ``cl_ord_id`` is the request's id, ``orig_cl_ord_id`` the live order's id."""

    cl_ord_id: str
    orig_cl_ord_id: str
    ord_status: OrdStatus
    response_to: str = "1"
    text: str = ""

    def __post_init__(self) -> None:
        _id("cl_ord_id", self.cl_ord_id)
        _id("orig_cl_ord_id", self.orig_cl_ord_id)
        object.__setattr__(self, "ord_status", OrdStatus(self.ord_status))
        if self.response_to not in ("1", "2"):
            raise ValueError("response_to must be '1' (cancel) or '2' (replace)")

    def to_dict(self) -> dict[str, Any]:
        d = _to_jsonable(self)
        d["msg_type"] = "9"
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> OrderCancelReject:
        return cls(d["cl_ord_id"], d["orig_cl_ord_id"], OrdStatus(d["ord_status"]), d.get("response_to", "1"),
                   d.get("text", ""))


Message = ExecutionReport | OrderCancelReject


def message_from_dict(d: dict[str, Any]) -> Message:
    return OrderCancelReject.from_dict(d) if d.get("msg_type") == "9" else ExecutionReport.from_dict(d)


@dataclass(frozen=True, slots=True)
class FillDelta:
    """A signed change to a position caused by a trade, bust or correction. ``key`` is unique per
    delta (derived from the ExecID that caused it); the position keeper ignores repeated keys."""

    key: str
    instrument: str
    signed_qty: int
    px: Decimal
    cl_ord_id: str

    def __post_init__(self) -> None:
        _id("key", self.key)
        _int("signed_qty", self.signed_qty)
        _dec("px", self.px)

    def to_dict(self) -> dict[str, Any]:
        return _to_jsonable(self)
