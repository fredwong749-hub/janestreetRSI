"""European cash-settled SPX index options as engine instruments (INFRA-B-000007; docs/infra/engine.md 'Options').

Instrument id (shared contract with INFRA-A-000011, table ``options_daily``)::

    SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>      e.g. SPXO.SPXW.2025-06-20.P.5900, SPXO.SPX.2025-06-20.C.5002.5

``root`` is ``SPX`` (AM-settled standard monthly, final settlement = the Cboe SET of the expiry date, ``index_daily``
``SPX.SET``) or ``SPXW`` (PM-settled, final settlement = the SPX official close of the expiry date, ``index_daily``
``SPX``). The strike is printed as the shortest decimal (``5000``, ``5002.5``; ``5000.0`` / ``05000`` are not ids).
Multiplier 100 USD per index point. Pure functions only: no data access.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

OPTION_PREFIX = "SPXO."
OPTION_ROOT = "SPXO"
OPTION_ROOTS = ("SPX", "SPXW")
OPTION_TABLE = "options_daily"
OPTION_SOURCE = "databento.opra.spx_ohlcv_1d"
OPTION_MULTIPLIER = 100.0
#: final settlement source by root: (index_daily instrument, field)
SETTLEMENT_SOURCE = {"SPX": ("SPX.SET", "close"), "SPXW": ("SPX", "close")}
#: option columns of an options_daily row (shared contract)
OPTION_COLUMNS = ("option_root", "expiry_date", "cp_flag", "strike", "days_to_expiry")

_ID = re.compile(r"^SPXO\.([A-Z]+)\.(\d{4}-\d{2}-\d{2})\.([A-Z])\.([0-9.]+)$")


class OptionIdError(ValueError):
    """A ``SPXO.*`` id that does not follow the contract."""


@dataclass(frozen=True)
class OptionId:
    root: str          # SPX | SPXW
    expiry: dt.date
    cp: str            # C | P
    strike: float

    @property
    def am_settled(self) -> bool:
        return self.root == "SPX"


def is_option(instrument: str) -> bool:
    return instrument.startswith(OPTION_PREFIX)


def strike_str(strike: float) -> str:
    """Shortest decimal print of a strike (``5000.0`` -> ``'5000'``, ``5002.5`` -> ``'5002.5'``)."""
    r = repr(float(strike))
    return r[:-2] if r.endswith(".0") else r


def option_id(root: str, expiry: dt.date | str, cp: str, strike: float) -> str:
    day = expiry if isinstance(expiry, str) else expiry.isoformat()
    return f"{OPTION_PREFIX}{root}.{day}.{cp}.{strike_str(strike)}"


def parse_option_id(instrument: str) -> OptionId:
    """Parse and validate a ``SPXO.<root>.<YYYY-MM-DD>.<C|P>.<strike>`` id; :class:`OptionIdError` otherwise."""
    m = _ID.match(instrument)
    if not m:
        raise OptionIdError(f"{instrument!r}: option ids are SPXO.<SPX|SPXW>.<YYYY-MM-DD>.<C|P>.<strike>")
    root, day, cp, k = m.groups()
    if root not in OPTION_ROOTS:
        raise OptionIdError(f"{instrument!r}: unknown option root {root!r} (known: {list(OPTION_ROOTS)})")
    if cp not in ("C", "P"):
        raise OptionIdError(f"{instrument!r}: call/put flag must be C or P, got {cp!r}")
    try:
        expiry = dt.date.fromisoformat(day)
    except ValueError as e:
        raise OptionIdError(f"{instrument!r}: bad expiry date {day!r}") from e
    try:
        strike = float(k)
    except ValueError as e:
        raise OptionIdError(f"{instrument!r}: bad strike {k!r}") from e
    if not strike > 0 or strike_str(strike) != k:
        raise OptionIdError(f"{instrument!r}: strike must be a positive shortest decimal (e.g. 5000, 5002.5), "
                            f"got {k!r} (canonical {strike_str(strike)!r})")
    return OptionId(root, expiry, cp, strike)


def payoff(oid: OptionId, settlement: float) -> float:
    """Cash-settlement value per unit of a European option at the final settlement index value."""
    if oid.cp == "C":
        return max(settlement - oid.strike, 0.0)
    return max(oid.strike - settlement, 0.0)
