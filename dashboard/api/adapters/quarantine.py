"""Quarantine explorer: ``data/quarantine/quarantine.parquet`` read with pyarrow dataset filters.

The quarantine file lives outside ``data/canonical`` (ingest writes it there on purpose), so reading it directly does
not bypass the Store; it is never a strategy input. Rule texts come from ``src.etl.ingest`` (the code that applies
them) and are cut to the clause naming each reason.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pyarrow.compute as pc
import pyarrow.dataset as ds

from dashboard.api.adapters.store import json_value

OHLC_REASON_TEXT = {
    "partial_null_ohlc": "some but not all of open/high/low/close are null",
    "null_ohlc_with_volume": "all four OHLC null while volume > 0",
    "nonpositive_price": "a price <= 0",
    "low_above_open_close": "low > min(open, close)",
    "open_close_above_high": "max(open, close) > high",
    "negative_volume": "volume < 0",
    "zero_volume_trade_bar": "volume 0 on a trade-bar source (a vendor bar exists only when something traded)",
    "nonpositive_settle": "settle <= 0",
}


def _rule_strings() -> dict[str, str]:
    from src.etl import ingest

    return {
        "options_quotes_1m": ingest.QUOTE_QUARANTINE_RULE,
        "options_eod:historicaldata": ingest.EOD_QUARANTINE_RULE,
        "options_eod:optionsdx": ingest.ODX_QUARANTINE_RULE,
    }


def _clause(rule: str, reason: str) -> str | None:
    """The comma/semicolon-delimited clause of ``rule`` that names ``reason``."""
    for part in re.split(r"[;,]\s+(?![^()]*\))", rule):
        if reason in part:
            return part.strip().rstrip(".")
    return None


def rules_for(by_source: dict[str, dict[str, int]]) -> list[dict[str, str]]:
    from src.etl.ingest import SOURCES

    strings = _rule_strings()
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for src, reasons in sorted(by_source.items()):
        spec = SOURCES.get(src)
        table = spec.table if spec else "?"
        if table == "options_eod":
            rule = strings["options_eod:optionsdx" if src.startswith("optionsdx") else "options_eod:historicaldata"]
        else:
            rule = strings.get(table, "")
        for reason in sorted(reasons):
            if (table, reason) in seen:
                continue
            seen.add((table, reason))
            text = OHLC_REASON_TEXT.get(reason) or (_clause(rule, reason) if rule else None) or rule or reason
            out.append({"table": table, "reason": reason, "text": text})
    return out


class QuarantineService:
    COLUMNS = ("instrument_id", "event_time", "available_ts", "source", "source_seq", "table", "open", "high", "low",
               "close", "settle", "volume", "bid", "ask", "reason", "salvaged", "raw_row_ref")

    def __init__(self, path: Path) -> None:
        self.path = path

    def exists(self) -> bool:
        return self.path.is_file()

    def rows(self, source: str | None, reason: str | None, table: str | None, offset: int, limit: int) -> dict[str, Any]:
        dset = ds.dataset(self.path, format="parquet")
        flt = None
        for col, val in (("source", source), ("reason", reason), ("table", table)):
            if val:
                e = pc.field(col) == val
                flt = e if flt is None else flt & e
        names = [c for c in self.COLUMNS if c in dset.schema.names]
        tbl = dset.to_table(columns=names, filter=flt)
        total = tbl.num_rows
        page = tbl.slice(offset, limit)
        cols = [page.column(c).to_pylist() for c in names]
        items = [{c: json_value(v) for c, v in zip(names, row)} for row in zip(*cols)] if cols else []
        columns = [{"name": c, "dtype": str(dset.schema.field(c).type)} for c in names]
        return {"items": items, "total": total, "offset": offset, "limit": limit, "columns": columns}
