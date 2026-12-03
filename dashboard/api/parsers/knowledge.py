"""Parsers for the knowledge forest (docs/knowledge/F*/): failure-library records, hypothesis cards, K-line tables.

(a) ``parse_killed``   ``killed/<id>.md``: ``key: value`` lines, continuation lines indented; a repeated key (an
                       ``r`` re-kill appended to its base card) is kept as ``key``, ``key#2``, ...
(b) ``parse_card``     ``hypothesis_<id>.md``: the 8 bold-labelled fields (``**mechanism (...):** text``), each
                       running to the next bold field label or heading; missing fields are absent
(c) ``parse_klines``   markdown tables whose rows start with a K-rule id (``K1``, ``K1-a``, ``K0-c coverage``, ``S1-a``,
                       ``F-m2``) or that have a ``line | value | status`` header -> ``KLine`` dicts; the statistic is
                       inferred from the text (t / m0 / % / bp / share); what cannot be read keeps ``value: None``
(d) ``status_of``      killed iff ``killed/<id>.md`` (or the base id's file for an ``r`` variant) exists, else the
                       catalog's status (alive / held / blocked), else ``alive``
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

CARD_FIELDS = ("hypothesis_id", "mechanism", "exact_change", "expected_rubric_move", "falsification", "cost_version",
               "budget", "prior_art")
_KEY_LINE = re.compile(r"^([a-z_][a-z0-9_]*):\s?(.*)$")
_FIELD_RE = re.compile(r"^\*\*(" + "|".join(CARD_FIELDS) + r")\b[^*]*?:?\*\*:?\s*(.*)$")
_BOLD_LABEL = re.compile(r"^\*\*[a-z_]+\b[^*]*:\*\*")
_ROW_ID = re.compile(r"^(?:\*\*)?`?((?:K\d+[a-z]?|S\d+|F)(?:[-′'][A-Za-z0-9]+)*|K\d+′?)`?(?:\*\*)?(?=$|[\s,:(])")
_NUM = r"([−\-+]?\d+(?:[.,]\d+)*(?:\.\d+)?)"
HYP_ID = re.compile(r"^F\d-\d{6}r?$")


def _num(s: str) -> float | None:
    try:
        return float(s.replace("−", "-").replace(",", ""))
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------- (a)
def parse_killed(text: str) -> dict[str, str]:
    """``key: value`` records with indented continuation lines -> {key: value} (whitespace-joined)."""
    out: dict[str, str] = {}
    key: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if key is None:
            return
        k, n = key, 2
        while k in out:
            k = f"{key}#{n}"
            n += 1
        out[k] = " ".join(x.strip() for x in buf if x.strip())

    for raw in text.splitlines():
        m = _KEY_LINE.match(raw)
        if m and not raw.startswith((" ", "\t")):
            flush()
            key, buf = m.group(1), [m.group(2)]
        elif key is not None:
            buf.append(raw)
    flush()
    return out


# ------------------------------------------------------------------------------------------------- (b)
def parse_card(text: str) -> dict[str, str]:
    """The 8 fields of a hypothesis card; the first occurrence of each label wins."""
    out: dict[str, str] = {}
    cur: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if cur is not None and cur not in out:
            out[cur] = "\n".join(buf).strip()

    for line in text.splitlines():
        m = _FIELD_RE.match(line)
        if m:
            flush()
            cur, buf = m.group(1), [m.group(2)]
            continue
        if cur is not None and (line.startswith("#") or _BOLD_LABEL.match(line)):
            flush()
            cur, buf = None, []
            continue
        if cur is not None:
            buf.append(line)
    flush()
    return out


# ------------------------------------------------------------------------------------------------- (c)
def _tables(text: str) -> list[list[list[str]]]:
    """Markdown tables as lists of rows (header first, separator dropped)."""
    tables, cur = [], []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 3:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            cur.append(cells)
        else:
            if cur:
                tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def _strip(s: str) -> str:
    return re.sub(r"[*`]", "", s).strip()


def infer_statistic(text: str) -> tuple[str, float | None]:
    """(statistic, value) read from a cell's text: t first, then m0, bp, %, share."""
    t = _strip(text)
    pats = [
        ("t", rf"(?:NW(?:\(\d\))?\s*|HAC\s*)?\bt\s*(?:=|:)?\s*{_NUM}"),
        ("t", rf"\d\s*\(\s*{_NUM}\s*\)"),
        ("ratio", rf"\bm[0₀]\s*(?:=|:)?\s*{_NUM}"),
        ("bp", rf"{_NUM}\s*bp\b"),
        ("pct", rf"{_NUM}\s*%"),
        ("share", rf"\bshare\b[^0-9−\-+]*{_NUM}"),
    ]
    for stat, pat in pats:
        m = re.search(pat, t)
        if m:
            return stat, _num(m.group(1))
    if re.search(r"\bt\b", t):
        return "t", None
    if re.search(r"\bm[0₀]\b", t):
        return "ratio", None
    if "bp" in t:
        return "bp", None
    if "%" in t:
        return "pct", None
    return "other", None


def threshold_of(text: str) -> tuple[float | None, str]:
    """KILL condition text -> (threshold, pass direction). ``t < 2`` (kill) -> (2, '>='); ``t > −2`` -> (−2, '<=')."""
    t = _strip(text).replace("≥", ">=").replace("≤", "<=").replace("−", "-")
    m = re.search(r"(?:\bt|\bm[0₀]|SR|DD10|share|skew)\s*(<=|>=|<|>)\s*([-+]?\d+(?:\.\d+)?)", t)
    if not m:
        return None, ">="
    op, val = m.group(1), float(m.group(2))
    kill_words = re.search(r"KILL|STOP|fail", t, re.I) is not None and re.search(r"KILL unless|pass", t, re.I) is None
    if op in ("<", "<="):
        return val, (">=" if kill_words or op == "<" else "<=")
    return val, ("<=" if kill_words or op == ">" else ">=")


def _verdict(cells: list[str]) -> str:
    txt = " ".join(_strip(c) for c in cells).upper()
    if re.search(r"\bFAIL(S|ED)?\b|\bKILL\b|\bSTOP\b|\bTRUE\b(?=.*KILL)", txt):
        return "FAIL"
    if re.search(r"\bPASS(ES|ED)?\b|\bOK\b", txt):
        return "PASS"
    return "NA"


def _sample(text: str) -> str:
    t = _strip(text)
    m = re.search(r"(ex[- ]20\d\d(?:-\d\d)?(?:-H\d)?|\d{4}\s*[–-]\s*\d{2,4}|POST|post-?\d{4})", t)
    return m.group(1).replace(" ", "") if m else "whole"


def parse_klines(text: str, source: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    rules: dict[str, tuple[float | None, str]] = {}
    for tbl in _tables(text):
        header = [_strip(c).lower() for c in tbl[0]]
        is_result = len(header) >= 2 and header[0] in ("line", "rule", "k", "test", "check") and any(
            h in ("value", "status", "result", "verdict", "reading", "measured") for h in header)
        is_rule = any("kill" in h or "stop" in h or "condition" in h for h in header)
        for row in tbl[1:]:
            if not row:
                continue
            first = _strip(row[0])
            m = _ROW_ID.match(first)
            if not m and not is_result:
                continue
            lid = m.group(1) if m else first.split(" ")[0][:24]
            if not lid or lid == "F":
                continue
            name = first[len(lid):].strip(" :—-") if m else first
            body = " | ".join(row[1:])
            if is_rule:
                thr, direction = threshold_of(row[-1])
                rules[lid] = (thr, direction)
                stat, _ = infer_statistic(row[-1])
                out.append({"id": lid, "name": name or (_strip(row[1])[:80] if len(row) > 1 else ""), "sample": _sample(row[-1]),
                            "statistic": stat, "value": None, "threshold": thr, "direction": direction,
                            "verdict": "NA", "text": _strip(" | ".join(row))[:2000], "source": source, "_rule": True})
                continue
            value_cell = row[1] if len(row) > 1 else ""
            stat, val = infer_statistic(value_cell)
            if val is None and len(row) > 2:
                stat2, val2 = infer_statistic(body)
                if val2 is not None:
                    stat, val = stat2, val2
            out.append({"id": lid, "name": name, "sample": _sample(first + " " + value_cell), "statistic": stat,
                        "value": val, "threshold": None, "direction": ">=", "verdict": _verdict(row[1:]),
                        "text": _strip(" | ".join(row))[:2000], "source": source})
    for line in out:  # result rows inherit the rule row's threshold / direction
        if line.pop("_rule", False):
            continue
        base = line["id"]
        thr = rules.get(base) or rules.get(base.split("-")[0])
        if thr is not None and line["threshold"] is None:
            line["threshold"], line["direction"] = thr
    return out


def parse_ledger_klines(payload: dict[str, Any], ref: str) -> list[dict[str, Any]]:
    """K-lines from a ledger note payload (``{"K1": "...text...", ...}``)."""
    out = []
    for k, v in payload.items():
        if not re.fullmatch(r"K\d+[a-z]?(?:-[a-z])?", str(k)) or not isinstance(v, str):
            continue
        stat, val = infer_statistic(v)
        out.append({"id": k, "name": "ledger note", "sample": _sample(v), "statistic": stat, "value": val,
                    "threshold": None, "direction": ">=", "verdict": _verdict([v]), "text": v[:2000], "source": ref})
    return out


# ------------------------------------------------------------------------------------------------- (d)
def base_id(hid: str) -> str:
    return hid[:-1] if hid.endswith("r") else hid


def status_of(hid: str, family_dir: Path, catalog_status: str | None) -> str:
    killed = family_dir / "killed"
    if (killed / f"{hid}.md").is_file() or (killed / f"{base_id(hid)}.md").is_file():
        return "killed"
    if catalog_status in ("alive", "held", "blocked", "closed"):
        return catalog_status
    return "alive"


CAUSE_MAP = [
    (r"no-mechanism|state-shorts", "no-mechanism"),
    (r"cost", "cost"),
    (r"forecast-fails", "forecast-fails"),
    (r"D9|tail", "D9"),
    (r"D10|concentration", "D10"),
    (r"D2-below|D2\b", "D2"),
    (r"beta", "beta"),
]


def cause_classes(cause: str) -> list[str]:
    """Cause classes named in the first sentence of a killed card's ``cause`` (before the first '. ')."""
    head = re.split(r"\.\s", cause, maxsplit=1)[0]
    found = [cls for pat, cls in CAUSE_MAP if re.search(pat, head, re.I)]
    seen: list[str] = []
    for c in found:
        if c not in seen:
            seen.append(c)
    return seen or (["other"] if head else [])
