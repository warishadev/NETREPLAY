"""Network validation: graph checks and the hop-by-hop path simulator."""

import copy
import json
from pathlib import Path

import pytest

from app.schemas import ScenarioAdapter, Topology
from app.services.validation import (ScenarioTopologyError, TopologyGraphError, trace_paths,
                                     validate_scenario_for_topology, validate_topology)

ROOT = Path(__file__).resolve().parents[2]
TOPO = json.loads((ROOT / "data/samples/demo_topology.json").read_text())


def scen(name, **over):
    s = json.loads((ROOT / f"data/samples/demo_scenario_{name}.json").read_text())
    s.update(over)
    return ScenarioAdapter.validate_python(s)


def topo(mutate=None):
    t = copy.deepcopy(TOPO)
    if mutate:
        mutate(t)
    return Topology.model_validate(t)


def node(t, nid):
    return next(n for n in t["nodes"] if n["id"] == nid)


# ---- the demo network is valid ---------------------------------------------

def test_demo_topology_is_valid():
    validate_topology(topo())


def test_demo_scenarios():
    t = topo()
    assert validate_scenario_for_topology(scen("link_failure"), t) == []
    assert validate_scenario_for_topology(scen("route_change"), t) == []
    warnings = validate_scenario_for_topology(scen("one_way_backup"), t)
    assert len(warnings) == 2  # ping and iperf3 return paths
    assert "ping return path h2 → h1 will not work (r2 has no route to 10.0.1.1)" in warnings[0]
    assert "iperf3 return path h4 → h3" in warnings[1]
    assert "expected not to recover" in warnings[0]


def test_paths_follow_the_backup():
    paths = trace_paths(topo(), scen("link_failure"))
    assert paths["before: h1 → h2"] == "h1 → r1 → r2 → h2"
    assert paths["after: h1 → h2"] == "h1 → r1 → r3 → r2 → h2"
    assert paths["after: h2 → h1"] == "h2 → r2 → r3 → r1 → h1"
    one_way = trace_paths(topo(), scen("one_way_backup"))
    assert "✗ r2 has no route to 10.0.1.1" in one_way["after: h2 → h1"]


# ---- broken topologies are rejected with a reason --------------------------

def problems(t):
    with pytest.raises(TopologyGraphError) as exc:
        validate_topology(t)
    return " ".join(exc.value.problems)


def test_split_network():
    def cut(t):  # r3 alone: remove both its links and its interfaces
        t["links"] = [l for l in t["links"] if "r3" not in (l["node_a"], l["node_b"])]
        node(t, "r3")["interfaces"] = [{"name": "r3-eth0", "ip": "10.0.99.1/30"}]
        node(t, "r3")["routes"] = []
        t["nodes"].append({"id": "h9", "type": "host", "interfaces": [{"name": "h9-eth0", "ip": "10.0.99.2/30"}]})
        t["links"].append({"id": "r3-h9", "node_a": "r3", "intf_a": "r3-eth0", "node_b": "h9", "intf_b": "h9-eth0"})
        for r in ("r1", "r2"):
            n = node(t, r)
            n["interfaces"] = [i for i in n["interfaces"] if not i["ip"].startswith(("10.0.13", "10.0.23"))]
    assert "network is split" in problems(topo(cut))


def test_switch_only_loop():
    def loop(t):
        t["links"].append({"id": "s1-s2", "node_a": "s1", "node_b": "s2"})
        t["links"].append({"id": "s1-s2b", "node_a": "s1", "node_b": "s2"})
    assert "loop made only of switches" in problems(topo(loop))


def test_single_switch_link_is_fine():
    def one(t):
        t["links"].append({"id": "s1-s2", "node_a": "s1", "node_b": "s2"})
    validate_topology(topo(one))


def test_gateway_nobody_owns():
    def gw(t):
        node(t, "h1")["default_gateway"] = "10.0.1.253"
    assert "h1: default gateway uses 10.0.1.253, but no node on that link has this address" in problems(topo(gw))


def test_next_hop_nobody_owns():
    def hop(t):
        node(t, "r1")["interfaces"][1]["ip"] = "10.0.12.1/29"  # 10.0.12.5 is now "connected"
        node(t, "r2")["interfaces"][1]["ip"] = "10.0.12.2/29"
        node(t, "r1")["routes"][0]["next_hop"] = "10.0.12.5"
    assert "route to 10.0.2.0/24 uses 10.0.12.5" in problems(topo(hop))


# ---- scenarios on broken routing -------------------------------------------

def scenario_errors(t, s):
    with pytest.raises(ScenarioTopologyError) as exc:
        validate_scenario_for_topology(s, t)
    return " ".join(exc.value.problems)


def test_missing_return_route_before_failure_is_an_error():
    def no_return(t):
        node(t, "r2")["routes"] = []
    msg = scenario_errors(topo(no_return), scen("link_failure"))
    assert "return path h2 → h1 does not work: r2 has no route to 10.0.1.1" in msg


def test_missing_gateway_is_an_error():
    def no_gw(t):
        del node(t, "h2")["default_gateway"]
    assert "h2 has no default gateway" in scenario_errors(topo(no_gw), scen("link_failure"))


def test_routing_loop_is_found():
    def loop(t):
        node(t, "r1")["routes"] = [{"destination": "10.0.2.0/24", "next_hop": "10.0.13.2"}]
        node(t, "r3")["routes"][1] = {"destination": "10.0.2.0/24", "next_hop": "10.0.13.1"}
    assert "routing loop: h1 → r1 → r3 → r1" in scenario_errors(topo(loop), scen("link_failure"))


def test_backup_through_the_failed_link_warns():
    s = scen("link_failure", backup_routes=[
        {"router": "r1", "destination": "10.0.2.0/24", "next_hop": "10.0.12.2"},
        {"router": "r2", "destination": "10.0.1.0/24", "next_hop": "10.0.23.1"}])
    warnings = validate_scenario_for_topology(s, topo())
    assert any("forward path h1 → h2 will not work (r1 has no route to 10.0.2.2)" in w for w in warnings)


def test_bad_references_still_reported():
    s = scen("link_failure", target_link="r1-r9")
    assert "unknown link 'r1-r9'" in scenario_errors(topo(), s)


# ---- failure edge cases (week 4, A) ----------------------------------------

def test_failing_a_host_access_link_warns():
    # demo: h1-s1 is h1's only link, no backup route can help
    w = validate_scenario_for_topology(scen("link_failure", target_link="h1-s1"), topo())
    assert any("h1 has no default gateway (or its gateway's link is down)" in x for x in w)


def test_zero_failover_delay_and_restore_are_fine():
    assert validate_scenario_for_topology(scen("link_failure", failover_delay_s=0), topo()) == []
    assert validate_scenario_for_topology(scen("link_failure", restore_link_at_s=20), topo()) == []


@pytest.mark.parametrize("name", ["parallel-links", "router-ring", "campus-11"])
def test_user_built_examples_are_valid(name):
    d = ROOT / "data" / "topologies" / name
    t = Topology.model_validate_json((d / "topology.json").read_text())
    validate_topology(t)
    s = ScenarioAdapter.validate_json((d / "scenario_link_failure.json").read_text())
    assert validate_scenario_for_topology(s, t) == []
