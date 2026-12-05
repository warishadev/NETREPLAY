"""Topology/scenario create, check, edit, delete through the API."""

import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.seed_sample import seed
from app.database.session import SessionLocal
from app.main import app

ROOT = Path(__file__).resolve().parents[2]

# A small user-built network: h1 - r1 - r2 - h2 (no switches).
LINE = {
    "schema_version": "1.0", "name": "line-2-routers",
    "nodes": [
        {"id": "h1", "type": "host", "interfaces": [{"name": "h1-eth0", "ip": "10.1.1.10/24"}], "default_gateway": "10.1.1.1"},
        {"id": "h2", "type": "host", "interfaces": [{"name": "h2-eth0", "ip": "10.1.2.10/24"}], "default_gateway": "10.1.2.1"},
        {"id": "h3", "type": "host", "interfaces": [{"name": "h3-eth0", "ip": "10.1.3.10/24"}], "default_gateway": "10.1.3.1"},
        {"id": "h4", "type": "host", "interfaces": [{"name": "h4-eth0", "ip": "10.1.4.10/24"}], "default_gateway": "10.1.4.1"},
        {"id": "r1", "type": "router", "interfaces": [
            {"name": "r1-eth0", "ip": "10.1.1.1/24"}, {"name": "r1-eth1", "ip": "10.1.12.1/30"},
            {"name": "r1-eth2", "ip": "10.1.3.1/24"}],
         "routes": [{"destination": "10.1.2.0/24", "next_hop": "10.1.12.2"},
                    {"destination": "10.1.4.0/24", "next_hop": "10.1.12.2"}]},
        {"id": "r2", "type": "router", "interfaces": [
            {"name": "r2-eth0", "ip": "10.1.2.1/24"}, {"name": "r2-eth1", "ip": "10.1.12.2/30"},
            {"name": "r2-eth2", "ip": "10.1.4.1/24"}],
         "routes": [{"destination": "10.1.1.0/24", "next_hop": "10.1.12.1"},
                    {"destination": "10.1.3.0/24", "next_hop": "10.1.12.1"}]},
    ],
    "links": [
        {"id": "h1-r1", "node_a": "h1", "intf_a": "h1-eth0", "node_b": "r1", "intf_b": "r1-eth0"},
        {"id": "h3-r1", "node_a": "h3", "intf_a": "h3-eth0", "node_b": "r1", "intf_b": "r1-eth2"},
        {"id": "r1-r2", "node_a": "r1", "intf_a": "r1-eth1", "node_b": "r2", "intf_b": "r2-eth1", "bandwidth_mbps": 10},
        {"id": "h2-r2", "node_a": "h2", "intf_a": "h2-eth0", "node_b": "r2", "intf_b": "r2-eth0"},
        {"id": "h4-r2", "node_a": "h4", "intf_a": "h4-eth0", "node_b": "r2", "intf_b": "r2-eth2"},
    ],
}

ROUTE_CHANGE = {
    "schema_version": "1.0", "name": "line change", "type": "route_change", "duration_s": 20,
    "traffic": {"ping": {"src": "h1", "dst": "h2"}, "iperf": {"client": "h3", "server": "h4"}},
    "change_at_s": 10,
    "route_changes": [{"router": "r1", "destination": "10.1.2.0/24", "next_hop": "10.1.12.2"}],
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            seed(db)
        yield c


def detail(r):
    return " ".join(p["message"] for p in r.json()["detail"]["problems"])


@pytest.mark.parametrize("bad", ["h1;rm", "$(id)", "../h1", "H1", "router123", "h 1", "h1\n", ""])
def test_hostile_node_names_rejected(client, bad):
    t = copy.deepcopy(LINE)
    t["nodes"][0]["id"] = bad
    r = client.post("/topologies", json=t)
    assert r.status_code == 422
    check = client.post("/topologies/validate", json=t).json()
    assert check["valid"] is False and check["problems"]


def test_create_user_topology_and_scenario(client):
    assert client.post("/topologies/validate", json=LINE).json()["valid"] is True
    r = client.post("/topologies", json=LINE)
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert client.post("/topologies", json=LINE).status_code == 409  # same name

    check = client.post(f"/topologies/{tid}/scenarios/validate", json=ROUTE_CHANGE).json()
    assert check["valid"] is True, check
    assert check["paths"]["before: h1 → h2"] == "h1 → r1 → r2 → h2"

    s = client.post(f"/topologies/{tid}/scenarios", json=ROUTE_CHANGE)
    assert s.status_code == 201 and s.json()["warnings"] == []


def test_broken_networks_rejected(client):
    t = copy.deepcopy(LINE)
    t["name"] = "no-way-back"
    t["nodes"][5]["routes"] = []  # r2 forgets every route
    assert client.post("/topologies", json=t).status_code == 201  # the topology itself is fine...
    tid = client.get("/topologies").json()[-1]["id"]
    r = client.post(f"/topologies/{tid}/scenarios", json=ROUTE_CHANGE)  # ...but no traffic can return
    assert r.status_code == 422
    assert "return path h2 → h1 does not work: r2 has no route" in detail(r)

    loop = copy.deepcopy(LINE)
    loop["name"] = "bad-gateway"
    loop["nodes"][0]["default_gateway"] = "10.1.1.254"
    r = client.post("/topologies", json=loop)
    assert r.status_code == 422 and "no node on that link has this address" in detail(r)


def test_edit_that_breaks_a_scenario_is_refused(client):
    tid = next(t["id"] for t in client.get("/topologies").json() if t["name"] == "line-2-routers")
    t = copy.deepcopy(LINE)
    t["description"] = "renamed description only"
    assert client.put(f"/topologies/{tid}", json=t).status_code == 200

    t["nodes"] = [n for n in t["nodes"] if n["id"] != "h4"]
    t["links"] = [l for l in t["links"] if l["id"] != "h4-r2"]
    t["nodes"][-1]["interfaces"] = t["nodes"][-1]["interfaces"][:2]
    t["nodes"][-2]["routes"] = t["nodes"][-2]["routes"][:1]
    r = client.put(f"/topologies/{tid}", json=t)
    assert r.status_code == 409
    assert "line change" in r.json()["detail"]["problems"][0]["field"]


def test_delete_rules(client):
    tid = next(t["id"] for t in client.get("/topologies").json() if t["name"] == "line-2-routers")
    assert client.delete(f"/topologies/{tid}").status_code == 409  # has a scenario
    sid = client.get(f"/topologies/{tid}/scenarios").json()[0]["id"]
    assert client.delete(f"/scenarios/{sid}").status_code == 204
    assert client.delete(f"/topologies/{tid}").status_code == 204
    assert client.get(f"/topologies/{tid}").status_code == 404
    assert client.delete("/scenarios/1").status_code == 409  # the demo scenario has runs


def test_scenario_warnings_for_one_way_backup(client):
    one_way = json.loads((ROOT / "data/samples/demo_scenario_one_way_backup.json").read_text())
    check = client.post("/topologies/1/scenarios/validate", json=one_way).json()
    assert check["valid"] is True
    assert len(check["warnings"]) == 2 and "expected not to recover" in check["warnings"][0]
