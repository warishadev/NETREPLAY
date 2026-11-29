"""Week 3 endpoints: topologies, scenarios, runs list/detail, events, metrics."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.seed_sample import seed
from app.database.session import SessionLocal
from app.main import app

ROOT = Path(__file__).resolve().parents[2]


def sample(name):
    return json.loads((ROOT / "data" / "samples" / name).read_text())


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            seed(db)
        yield c


def test_topologies(client):
    lst = client.get("/topologies").json()
    assert lst[0]["name"] == "demo-9node"
    one = client.get("/topologies/1").json()
    assert len(one["topology_json"]["nodes"]) == 9
    assert client.get("/topologies/999").status_code == 404


def test_create_and_list_scenarios(client):
    r = client.post("/topologies/1/scenarios", json=sample("demo_scenario_one_way_backup.json"))
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["topology_id"] == 1 and created["name"] == "one-way backup (mistake)"
    names = [s["name"] for s in client.get("/topologies/1/scenarios").json()]
    assert "one-way backup (mistake)" in names
    assert client.get(f"/scenarios/{created['id']}").json()["scenario_json"]["type"] == "link_failure"


def test_invalid_scenarios_rejected(client):
    bad = sample("demo_scenario_link_failure.json")
    bad["target_link"] = "r1-r9"
    r = client.post("/topologies/1/scenarios", json=bad)
    assert r.status_code == 422
    assert any("r1-r9" in p["message"] for p in r.json()["detail"]["problems"])

    bad = sample("demo_scenario_link_failure.json")
    bad["failure_at_s"] = 3  # below the 8 s minimum
    r = client.post("/topologies/1/scenarios", json=bad)
    assert r.status_code == 422
    assert r.json()["detail"]["problems"][0]["field"]

    assert client.post("/topologies/999/scenarios", json=sample("demo_scenario_route_change.json")).status_code == 404


def test_run_list_and_detail(client):
    runs = client.get("/runs").json()
    assert runs and runs[-1]["run_id"] == 1
    assert runs[-1]["scenario_name"] == "r1-r2 link failure"
    assert runs[-1]["duration_s"] == 30

    run = client.get("/runs/1").json()
    assert run["outcome"] == "recovered"
    assert run["topology_snapshot"]["name"] == "demo-9node"
    assert len(run["events"]) == 6 and len(run["metrics"]) == 180
    assert run["insights"] and run["insights"][0]["kind"] == "baseline"
    ts = [e["t"] for e in run["events"]]
    assert ts == sorted(ts)

    status = client.get("/runs/1/status").json()
    assert status["status"] == "completed" and "metrics" not in status


def test_events_and_metrics_endpoints(client):
    assert len(client.get("/runs/1/events").json()) == 6
    iv = client.get("/runs/1/metrics", params={"kind": "interval"}).json()
    assert len(iv) == 30 and all(m["kind"] == "interval" for m in iv)
    assert len(client.get("/runs/1/metrics", params={"kind": "ping"}).json()) == 150
    assert client.get("/runs/1/metrics", params={"kind": "bogus"}).status_code == 422
    assert client.get("/runs/999/events").status_code == 404


def test_cors_allows_frontend(client):
    r = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
