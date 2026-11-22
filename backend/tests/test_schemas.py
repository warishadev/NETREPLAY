"""Contract tests for schema v1. Run from backend/:  python -m pytest -q"""

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas import RunResults, ScenarioAdapter, Topology
from app.services.validation import ScenarioTopologyError, validate_scenario_for_topology

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data" / "samples"


def load(name):
    return json.loads((SAMPLES / name).read_text())


@pytest.fixture
def topo():
    return load("demo_topology.json")


@pytest.fixture
def scen():
    return load("demo_scenario_link_failure.json")


@pytest.fixture
def results():
    return load("demo_results.json")


# ---- samples are valid -----------------------------------------------------

def test_samples_valid(topo, scen, results):
    t = Topology.model_validate(topo)
    assert len(t.nodes) == 9
    s = ScenarioAdapter.validate_python(scen)
    validate_scenario_for_topology(s, t)
    validate_scenario_for_topology(
        ScenarioAdapter.validate_python(load("demo_scenario_route_change.json")), t
    )
    r = RunResults.model_validate(results)
    assert r.outcome == "recovered"
    assert r.summary.recovery_time_s == pytest.approx(2.2)


def test_generated_schema_files_up_to_date():
    backend = ROOT / "backend"
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.export_schemas", "--check"], cwd=backend,
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


# ---- topology rules ---------------------------------------------------------

@pytest.mark.parametrize(
    "bad_id",
    ["H1", "router123", "h1;rm", "h 1", "", "$(id)", "../h1", "h1\n"],
)
def test_hostile_or_bad_node_names_rejected(topo, bad_id):
    topo["nodes"][0]["id"] = bad_id
    with pytest.raises(ValidationError):
        Topology.model_validate(topo)


def test_interface_must_match_node(topo):
    topo["nodes"][0]["interfaces"][0]["name"] = "h9-eth0"
    with pytest.raises(ValidationError, match="must be named"):
        Topology.model_validate(topo)


def test_interface_name_max_15_chars(topo):
    topo["nodes"][0]["interfaces"][0]["name"] = "h1-eth1234"  # 4-digit index
    with pytest.raises(ValidationError):
        Topology.model_validate(topo)


def test_max_12_nodes(topo):
    for i in range(4):
        topo["nodes"].append({"id": f"sx{i}", "type": "switch"})
    with pytest.raises(ValidationError):
        Topology.model_validate(topo)


def test_duplicate_node_id(topo):
    topo["nodes"][1]["id"] = "h1"
    topo["nodes"][1]["interfaces"][0]["name"] = "h1-eth1"
    with pytest.raises(ValidationError, match="duplicate node ids"):
        Topology.model_validate(topo)


def test_link_to_unknown_node(topo):
    topo["links"][0]["node_b"] = "s9"
    with pytest.raises(ValidationError, match="unknown node"):
        Topology.model_validate(topo)


def test_switch_end_must_not_name_interface(topo):
    topo["links"][0]["intf_b"] = "s1-eth1"
    with pytest.raises(ValidationError, match="leave the interface out"):
        Topology.model_validate(topo)


def test_unattached_interface(topo):
    topo["links"] = [l for l in topo["links"] if l["id"] != "r3-r2"]
    with pytest.raises(ValidationError, match="not attached"):
        Topology.model_validate(topo)


def test_router_link_subnet_mismatch(topo):
    r3 = next(n for n in topo["nodes"] if n["id"] == "r3")
    r3["interfaces"][1]["ip"] = "10.0.99.1/30"
    r3["routes"][1]["next_hop"] = "10.0.99.2"
    with pytest.raises(ValidationError, match="same subnet"):
        Topology.model_validate(topo)


def test_next_hop_must_be_directly_connected(topo):
    r1 = next(n for n in topo["nodes"] if n["id"] == "r1")
    r1["routes"][0]["next_hop"] = "10.0.23.2"
    with pytest.raises(ValidationError, match="not on any directly connected subnet"):
        Topology.model_validate(topo)


def test_gateway_outside_subnet(topo):
    topo["nodes"][0]["default_gateway"] = "10.0.2.254"
    with pytest.raises(ValidationError, match="not in"):
        Topology.model_validate(topo)


def test_link_property_ranges(topo):
    topo["links"][6]["loss_pct"] = 150
    with pytest.raises(ValidationError):
        Topology.model_validate(topo)


def test_unknown_fields_rejected(topo):
    topo["nodes"][0]["cmd"] = "ifconfig"
    with pytest.raises(ValidationError):
        Topology.model_validate(topo)


# ---- scenario rules ---------------------------------------------------------

def test_scenario_defaults():
    s = ScenarioAdapter.validate_python({
        "name": "x", "type": "link_failure", "target_link": "r1-r2",
        "traffic": {"ping": {"src": "h1", "dst": "h2"}, "iperf": {"client": "h3", "server": "h4"}},
        "backup_routes": [{"router": "r1", "destination": "10.0.2.0/24", "next_hop": "10.0.13.2"}],
    })
    assert (s.failure_at_s, s.failover_delay_s, s.duration_s) == (10, 2, 30)
    assert s.traffic.ping.interval_s == 0.2


def test_switch_after_run_end(scen):
    scen["failure_at_s"] = 29
    with pytest.raises(ValidationError, match="before the run ends"):
        ScenarioAdapter.validate_python(scen)


def test_ping_and_iperf_share_host(scen):
    scen["traffic"]["iperf"]["client"] = "h1"
    with pytest.raises(ValidationError, match="separate host pairs"):
        ScenarioAdapter.validate_python(scen)


def test_backup_route_network_with_host_bits(scen):
    scen["backup_routes"][0]["destination"] = "10.0.2.5/24"
    with pytest.raises(ValidationError):
        ScenarioAdapter.validate_python(scen)


def test_scenario_against_topology(topo, scen):
    t = Topology.model_validate(topo)
    scen["target_link"] = "r1-r9"
    scen["traffic"]["ping"]["dst"] = "s2"
    scen["backup_routes"][0]["router"] = "h3"
    s = ScenarioAdapter.validate_python(scen)
    with pytest.raises(ScenarioTopologyError) as exc:
        validate_scenario_for_topology(s, t)
    assert len(exc.value.problems) == 3


# ---- results rules ----------------------------------------------------------

def test_route_switch_event_needs_router_details(results):
    ev = next(e for e in results["events"] if e["type"] == "route_switch")
    del ev["details"]["router"]
    with pytest.raises(ValidationError):
        RunResults.model_validate(results)


def test_events_must_be_sorted(results):
    results["events"].reverse()
    with pytest.raises(ValidationError, match="sorted"):
        RunResults.model_validate(results)


def test_not_recovered_cannot_claim_recovery(results):
    bad = copy.deepcopy(results)
    bad["outcome"] = "not_recovered"
    with pytest.raises(ValidationError):
        RunResults.model_validate(bad)


def test_valid_not_recovered_run(results):
    r = copy.deepcopy(results)
    r["outcome"] = "not_recovered"
    r["events"] = [e for e in r["events"] if e["type"] != "recovery_detected"]
    r["summary"]["recovery_time_s"] = None
    r["insights"] = [
        {"t": 10.0, "kind": "failure", "text": "Link r1–r2 failed.", "concept": "packet_loss"},
        {"t": 30.0, "kind": "failed_recovery", "text": "No stable recovery before the run ended."},
    ]
    RunResults.model_validate(r)


def test_incomplete_run_only_neutral_insight(results):
    r = copy.deepcopy(results)
    r["outcome"] = "incomplete"
    with pytest.raises(ValidationError, match="incomplete"):
        RunResults.model_validate(r)
