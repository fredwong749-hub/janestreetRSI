"""Static validation of the volatility-model catalogue (docs/09 L7, checklist V7 / V10). Reads no data."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "check_catalog", ROOT / "research/2026-11-15-vol-models/scripts/check_catalog.py"
)
assert _spec and _spec.loader
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def test_catalog_is_valid() -> None:
    assert cc.check(ROOT) == []


def _model(cat: dict, mid: str) -> dict:
    return next(m for m in cat["models"] if m["id"] == mid)


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda c: _model(c, "a2")["clauses"].append("K-F9-9"), "unknown clause K-F9-9"),
        (lambda c: c["features"][0].__setitem__("available_at_rule", ""), "no available_at_rule"),
        (lambda c: c["targets"][0].__setitem__("clauses", []), "declares no killed-card clauses"),
        (lambda c: c["payoffs"][0]["gate_0x"].__setitem__("rule", ""), "no 0x gate rule"),
        (lambda c: c["targets"][0].__setitem__("requires_gate", None), "scored target needs"),
        (lambda c: _model(c, "a3").__setitem__("status", "registered"), "not in features/registry.yaml"),
        (lambda c: c["features"][6].__setitem__("status", "proposed"), "disagrees with features/registry.yaml"),
        (lambda c: _model(c, "a3")["tried"].append({"round": "x", "verdict": "killed"}), "missing"),
        (lambda c: _model(c, "a3")["tried"].append(
            {"round": "x", "ref": "y", "verdict": "maybe", "summary": "s", "do_not_retry_unless": "z"}), "not in enum"),
        (lambda c: c["models"].remove(_model(c, "d4")), "section d4 has no catalog.yaml model"),
        (lambda c: c["models"].append(dict(_model(c, "a3"))), "duplicate id"),
    ],
)
def test_validator_catches(mutate, expected: str) -> None:
    cat = copy.deepcopy(cc.load())
    mutate(cat)
    errs = cc.check(ROOT, cat)
    assert any(expected in e for e in errs), errs
