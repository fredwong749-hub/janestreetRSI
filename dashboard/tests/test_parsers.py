"""Knowledge parsers on the repo's own files (they are the fixtures) + synthetic edge cases."""
from __future__ import annotations

from pathlib import Path

import yaml

from dashboard.api.parsers.knowledge import (
    cause_classes, infer_statistic, parse_card, parse_killed, parse_klines, status_of, threshold_of,
)
from dashboard.api.settings import REPO_DEFAULT

K = REPO_DEFAULT / "docs" / "knowledge"


def test_killed_record_multiline():
    d = parse_killed((K / "F3" / "killed" / "F3-000013.md").read_text())
    assert d["id"] == "F3-000013" and d["killed_on"] == "2026-11-15" and d["trials_spent"] == "0"
    assert d["cause"].startswith("no-mechanism (K1-a, K1-b).") and "+0.0210 (t 0.47)" in d["cause"]
    assert "  " not in d["title"] and d["title"].endswith("2010-2023")   # continuation joined
    assert {"evidence", "votes", "nearest_alive", "do_not_retry_unless"} <= set(d)


def test_killed_record_repeated_keys_for_rekill():
    d = parse_killed((K / "F3" / "killed" / "F3-000006.md").read_text())
    assert "cause" in d and "cause#2" in d and d["cause#2"].startswith("no-mechanism (K1, mark-free)")


def test_killed_record_synthetic():
    d = parse_killed("id: X\ncause: a\n       b: still cause\nvotes: v\n")
    assert d == {"id": "X", "cause": "a b: still cause", "votes": "v"}


def test_card_eight_fields():
    f = parse_card((K / "F3" / "hypothesis_F3-000013.md").read_text())
    assert set(f) == {"hypothesis_id", "mechanism", "exact_change", "expected_rubric_move", "falsification",
                      "cost_version", "budget", "prior_art"}
    assert f["hypothesis_id"] == "F3-000013" and f["budget"].startswith("3 (G0, G1, G2)")
    f1 = parse_card((K / "F1" / "hypothesis_F1-000001.md").read_text())
    assert f1["hypothesis_id"] == "F1-000001" and f1["cost_version"].startswith("costs-1.0.0")


def test_card_tolerates_missing_fields():
    f = parse_card("# x\n\n**hypothesis_id:** Z\n\n**budget:** 3\n\n## Sources\n- a\n")
    assert f == {"hypothesis_id": "Z", "budget": "3"}


def test_klines_from_debate_rule_and_result_tables():
    lines = parse_klines((K / "F3" / "debate_2026-11-15_F3-000013.md").read_text(), "x")
    ids = {ln["id"] for ln in lines}
    assert {"K0-a", "K1-a", "K1-b", "K2", "K5"} <= ids
    k1a_rule = next(ln for ln in lines if ln["id"] == "K1-a" and ln["value"] is None)
    assert k1a_rule["threshold"] == 2.0 and k1a_rule["direction"] == ">=" and k1a_rule["statistic"] == "t"
    k2 = next(ln for ln in lines if ln["id"] == "K2" and ln["threshold"] is not None)
    assert k2["threshold"] == 3.0
    assert all(ln["source"] == "x" for ln in lines)
    assert all(set(ln) == {"id", "name", "sample", "statistic", "value", "threshold", "direction", "verdict", "text", "source"}
               for ln in lines)


def test_klines_from_out_file_and_unparsable_keeps_text():
    lines = parse_klines((K / "F1" / "debate_2026-11-11_F1-000001.md").read_text())
    fm2 = [ln for ln in lines if ln["id"] == "F-m2"]
    assert fm2 and any(ln["verdict"] == "FAIL" for ln in fm2)
    junk = parse_klines("| line | value | status |\n|---|---|---|\n| K9 weird | no numbers here | ? |\n")
    assert junk == [{"id": "K9", "name": "weird", "sample": "whole", "statistic": "other", "value": None, "threshold": None,
                     "direction": ">=", "verdict": "NA", "text": "K9 weird | no numbers here | ?", "source": None}]


def test_infer_statistic_and_threshold():
    assert infer_statistic("+0.0210 (+0.47)") == ("t", 0.47)
    assert infer_statistic("NW t −1.95") == ("t", -1.95)
    assert infer_statistic("m0 0.89") == ("ratio", 0.89)
    assert infer_statistic("+29.2 bp gated") == ("bp", 29.2)
    assert infer_statistic("DD10 27.8 %") == ("pct", 27.8)
    assert threshold_of("R ≤ 0 or NW t < 2 on 2010–2023 → KILL") == (2.0, ">=")
    assert threshold_of("KILL unless NW t ≤ −2 on A AND B") == (-2.0, "<=")


def test_status_and_cause_classes(tmp_path: Path):
    fam = tmp_path / "F9"
    (fam / "killed").mkdir(parents=True)
    (fam / "killed" / "F9-000001.md").write_text("id: F9-000001\n")
    assert status_of("F9-000001", fam, None) == "killed"
    assert status_of("F9-000001r", fam, "alive") == "killed"          # an r re-open lives in its base card's file
    assert status_of("F9-000002", fam, "held") == "held"
    assert status_of("F9-000003", fam, None) == "alive"
    assert cause_classes("forecast-fails + D9-tail + mostly-beta. The published ...") == ["forecast-fails", "D9", "beta"]
    assert cause_classes("cost-dominated (K2, first failing rule)") == ["cost"]


def test_catalog_covers_the_forest_and_cites_sources():
    cat = yaml.safe_load((REPO_DEFAULT / "dashboard" / "catalog" / "models.yaml").read_text())["models"]
    ids = {m["id"] for m in cat}
    forest = {p.stem.removeprefix("hypothesis_") for p in K.glob("F*/hypothesis_*.md")} | {p.stem for p in K.glob("F*/killed/*.md")}
    assert forest <= ids, forest - ids
    for m in cat:
        h = m["headline"]
        assert set(h["samples"]) == {"whole", "post2016", "ex2020", "ex2022", "clause"}
        assert h["source"] and (REPO_DEFAULT / h["source"].split(" ")[0]).is_file(), m["id"]
        assert set(m["cause_class"]) <= {"no-mechanism", "cost", "forecast-fails", "D9", "D10", "D2", "beta", "other"}
        if any(v is not None for v in h["samples"].values()):
            assert h["direction"] in (">=", "<=")
    f13 = next(m for m in cat if m["id"] == "F3-000013")
    assert f13["headline"]["samples"]["whole"] == 0.47 and f13["k2"]["m0"] == 0.89
