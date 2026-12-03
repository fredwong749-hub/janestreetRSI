"""C9: Knight test. Trading cannot be enabled when any node's code/config hash differs from the manifest
or a dead/flagged code path is present - 100% of injected cases."""

from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path

import pytest

from src.oms.deploy_gate import Approval, DeployGate, DeployManifest, NodeReport, verify_ticket
from src.oms.risk_gateway import InMemoryAudit
from tests.fixtures.oms_safety.helpers import FIXTURES, intent, make_gateway

NODES = tuple(f"smars-{i}" for i in range(1, 9))  # Knight had 8 SMARS servers
FILES = ("smars_router.py", "node.yaml")
BUILD = "smars-2012.08.01"
FLAGS = {"RLP": True}
APPROVALS = (Approval("alice", "deployer"), Approval("bob", "reviewer"))


@pytest.fixture()
def fleet(tmp_path):
    roots = {}
    for n in NODES:
        r = tmp_path / n
        shutil.copytree(FIXTURES / "deploy_node", r)
        roots[n] = r
    manifest = DeployManifest.build(
        FIXTURES / "deploy_node", FILES, build_id=BUILD, nodes=NODES, flags=FLAGS,
        retired_flags=frozenset({"POWER_PEG"}), forbidden_symbols=frozenset({"power_peg"}), approvals=APPROVALS,
    )
    return roots, manifest


def _reports(roots, flags=None, build=BUILD, files=FILES, **over):
    out = []
    for n, r in roots.items():
        fl = over.get(n, {}).get("flags", flags or FLAGS)
        out.append(NodeReport.from_dir(n, r, over.get(n, {}).get("files", files), build_id=over.get(n, {}).get("build", build), flags=fl))
    return out


def _refused(manifest, reports):
    d = DeployGate().authorize(manifest, reports)
    gw, venue, *_ = make_gateway(enabled=False)
    if d.ticket is not None:
        gw.enable_trading(d.ticket)
    blocked = not gw.trading_enabled and "trading_enabled" in gw.submit(intent()).failed and venue.sent == []
    return (not d.ok) and d.ticket is None and blocked, d


def test_consistent_fleet_enables_trading(fleet):
    roots, manifest = fleet
    audit = InMemoryAudit()
    d = DeployGate(audit).authorize(manifest, _reports(roots))
    assert d.ok and d.problems == () and d.ticket is not None
    gw, venue, *_ = make_gateway(enabled=False)
    gw.enable_trading(d.ticket)
    assert gw.submit(intent()).accepted
    assert audit.records[0][0] == "deploy_gate" and audit.records[0][1]["ok"]


def _inject_cases():
    """(name, mutate(roots, tmp) -> (manifest_override_kw, reports_kw))"""
    cases = []
    for n in NODES:
        cases.append((f"stale_code:{n}", n, "code"))
        cases.append((f"stale_config:{n}", n, "config"))
        cases.append((f"missing_file:{n}", n, "missing"))
        cases.append((f"extra_file:{n}", n, "extra"))
        cases.append((f"old_build:{n}", n, "build"))
        cases.append((f"retired_flag:{n}", n, "retired_flag"))
        cases.append((f"unknown_flag:{n}", n, "unknown_flag"))
        cases.append((f"flag_value:{n}", n, "flag_value"))
        cases.append((f"flag_missing:{n}", n, "flag_missing"))
        cases.append((f"dead_code:{n}", n, "dead_code"))
        cases.append((f"node_absent:{n}", n, "absent"))
        cases.append((f"node_duplicate:{n}", n, "duplicate"))
    return cases


@pytest.mark.parametrize("name,node,how", _inject_cases(), ids=[c[0] for c in _inject_cases()])
def test_injected_inconsistency_blocks_enable(fleet, name, node, how):
    roots, manifest = fleet
    r = roots[node]
    files = FILES
    over: dict = {}
    if how == "code":
        (r / "smars_router.py").write_text((r / "smars_router.py").read_text() + "\n# hotfix\n")
    elif how == "config":
        (r / "node.yaml").write_text((r / "node.yaml").read_text().replace("true", "false"))
    elif how == "missing":
        (r / "smars_router.py").unlink()
    elif how == "extra":
        shutil.copy(FIXTURES / "deploy_node" / "smars_router.py", r / "extra.py")
        over[node] = {"files": FILES + ("extra.py",)}
    elif how == "build":
        over[node] = {"build": "smars-2012.07.31"}
    elif how == "retired_flag":
        over[node] = {"flags": {**FLAGS, "POWER_PEG": True}}
    elif how == "unknown_flag":
        over[node] = {"flags": {**FLAGS, "SMARS_LEGACY": False}}
    elif how == "flag_value":
        over[node] = {"flags": {"RLP": False}}
    elif how == "flag_missing":
        over[node] = {"flags": {}}
    elif how == "dead_code":
        shutil.copy(FIXTURES / "legacy_power_peg.py", r / "smars_router.py")
    reps = _reports(roots, files=files, **over)
    if how == "absent":
        reps = [x for x in reps if x.node_id != node]
    elif how == "duplicate":
        reps.append(next(x for x in reps if x.node_id == node))
    refused, d = _refused(manifest, reps)
    assert refused, (name, d.problems)
    assert any(node in p for p in d.problems), d.problems


def test_dead_code_detected_even_if_manifest_hashes_it(fleet, tmp_path):
    """The dead path is in the approved build itself (hash matches): the symbol check still refuses."""
    roots, _ = fleet
    for r in roots.values():
        shutil.copy(FIXTURES / "legacy_power_peg.py", r / "legacy.py")
    m = DeployManifest.build(roots[NODES[0]], FILES + ("legacy.py",), build_id=BUILD, nodes=NODES, flags=FLAGS,
                             forbidden_symbols=frozenset({"power_peg"}), approvals=APPROVALS)
    refused, d = _refused(m, _reports(roots, files=FILES + ("legacy.py",)))
    assert refused and sum("dead code path power_peg" in p for p in d.problems) == len(NODES)


def test_unexpected_node(fleet, tmp_path):
    roots, manifest = fleet
    reps = _reports(roots) + [NodeReport("smars-9", BUILD, dict(manifest.files), FLAGS)]
    refused, d = _refused(manifest, reps)
    assert refused and any("smars-9: not in manifest" in p for p in d.problems)


@pytest.mark.parametrize(
    "approvals",
    [(), (Approval("alice", "deployer"),), (Approval("alice", "deployer"), Approval("alice", "reviewer")),
     (Approval("alice", "deployer"), Approval("ci", "reviewer")), (Approval("bob", "reviewer"),),
     (Approval("system", "deployer"), Approval("bob", "reviewer"))],
)
def test_deploy_without_second_human_reviewer_refused(fleet, approvals):
    roots, manifest = fleet
    m = dataclasses.replace(manifest, approvals=approvals)
    refused, d = _refused(m, _reports(roots))
    assert refused and any(p.startswith("approval") for p in d.problems)


def test_ticket_cannot_be_forged_or_reused(fleet):
    roots, manifest = fleet
    t = DeployGate().authorize(manifest, _reports(roots)).ticket
    assert verify_ticket(dataclasses.replace(t, manifest_digest="0" * 64)) == (False, "bad ticket signature")
    assert verify_ticket(dataclasses.replace(t, mac="0" * 64))[0] is False
    assert verify_ticket(object()) == (False, "not an EnableTicket")
    assert verify_ticket(t)[0] is True
    assert verify_ticket(t) == (False, "ticket already used")


def test_manifest_digest_changes_with_content(fleet):
    _, m = fleet
    assert m.digest() != dataclasses.replace(m, nodes=m.nodes[:-1]).digest()
    assert m.digest() == DeployManifest.build(FIXTURES / "deploy_node", FILES, build_id=BUILD, nodes=NODES, flags=FLAGS,
                                              retired_flags=frozenset({"POWER_PEG"}), forbidden_symbols=frozenset({"power_peg"}),
                                              approvals=APPROVALS).digest()
