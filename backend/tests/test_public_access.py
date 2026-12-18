"""The public server: each visitor sees the demos plus their own items only.

nginx marks every request it forwards with X-NetReplay-Public: 1; the app sends
X-Visitor-Id. Requests without the public header (the VM, scripts on the
server) keep full access.
"""

import copy

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.seed_sample import seed
from app.database.session import SessionLocal
from app.main import app
from app.models import tables
from test_api_topologies import LINE, ROUTE_CHANGE

ALICE = {"X-NetReplay-Public": "1", "X-Visitor-Id": "alice-1234-abcd"}
BOB = {"X-NetReplay-Public": "1", "X-Visitor-Id": "bob-5678-efgh"}
ANON = {"X-NetReplay-Public": "1"}


def named(name):
    t = copy.deepcopy(LINE)
    t["name"] = name
    return t


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            seed(db)
        yield c


@pytest.fixture(scope="module")
def demo_id(client):
    """A topology created without the public header is a demo item."""
    r = client.post("/topologies", json=named("pub-demo"))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_demo_is_visible_to_everyone_and_read_only(client, demo_id):
    for who in (ALICE, BOB, ANON):
        r = client.get(f"/topologies/{demo_id}", headers=who)
        assert r.status_code == 200 and r.json()["read_only"] is True
    assert client.get(f"/topologies/{demo_id}").json()["read_only"] is False  # VM / scripts

    assert client.put(f"/topologies/{demo_id}", json=named("pub-demo"), headers=ALICE).status_code == 403
    assert client.delete(f"/topologies/{demo_id}", headers=ALICE).status_code == 403


def test_own_topology_is_private(client):
    r = client.post("/topologies", json=named("alice-net"), headers=ALICE)
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert r.json()["read_only"] is False

    assert client.get(f"/topologies/{tid}", headers=ALICE).status_code == 200
    assert client.get(f"/topologies/{tid}", headers=BOB).status_code == 404
    assert client.get(f"/topologies/{tid}", headers=ANON).status_code == 404
    assert tid in [t["id"] for t in client.get("/topologies", headers=ALICE).json()]
    assert tid not in [t["id"] for t in client.get("/topologies", headers=BOB).json()]

    # Bob may use the same name; names are unique per visitor.
    assert client.post("/topologies", json=named("alice-net"), headers=BOB).status_code == 201
    assert client.post("/topologies", json=named("alice-net"), headers=ALICE).status_code == 409

    assert client.put(f"/topologies/{tid}", json=named("alice-net"), headers=BOB).status_code == 404


def test_writes_need_a_visitor_id(client):
    assert client.post("/topologies", json=named("anon-net"), headers=ANON).status_code == 400
    bad = {**ALICE, "X-Visitor-Id": "x; drop"}
    assert client.post("/topologies", json=named("anon-net"), headers=bad).status_code == 400


def test_scenario_on_a_demo_topology_is_private(client, demo_id):
    r = client.post(f"/topologies/{demo_id}/scenarios", json=ROUTE_CHANGE, headers=ALICE)
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    alice_ids = [s["id"] for s in client.get(f"/topologies/{demo_id}/scenarios", headers=ALICE).json()]
    bob_ids = [s["id"] for s in client.get(f"/topologies/{demo_id}/scenarios", headers=BOB).json()]
    assert sid in alice_ids and sid not in bob_ids
    assert client.delete(f"/scenarios/{sid}", headers=BOB).status_code == 404


def test_runs_are_private_and_deleted_with_their_scenario(client, demo_id):
    sid = client.post(f"/topologies/{demo_id}/scenarios", json={**ROUTE_CHANGE, "name": "alice run me"},
                      headers=ALICE).json()["id"]
    with SessionLocal() as db:
        run = tables.Run(scenario_id=sid, topology_snapshot={}, scenario_snapshot={"name": "x"},
                         status="completed", owner=ALICE["X-Visitor-Id"])
        db.add(run)
        db.commit()
        run_id = run.id
        db.add(tables.Event(run_id=run_id, timestamp=0.0, event_type="run_start", details={}))
        db.commit()

    assert client.get(f"/runs/{run_id}/status", headers=ALICE).status_code == 200
    assert client.get(f"/runs/{run_id}/status", headers=BOB).status_code == 404
    assert client.get(f"/runs/{run_id}/events.csv?visitor=alice-1234-abcd",
                      headers=ANON).status_code == 200  # download links carry the id
    assert run_id not in [r["run_id"] for r in client.get("/runs", headers=BOB).json()]

    assert client.delete(f"/scenarios/{sid}", headers=ALICE).status_code == 204
    with SessionLocal() as db:
        assert db.get(tables.Run, run_id) is None
        assert not list(db.scalars(select(tables.Event).where(tables.Event.run_id == run_id)))


def test_deleting_own_topology_deletes_its_scenarios(client):
    tid = client.post("/topologies", json=named("alice-temp"), headers=ALICE).json()["id"]
    client.post(f"/topologies/{tid}/scenarios", json=ROUTE_CHANGE, headers=ALICE)
    assert client.delete(f"/topologies/{tid}", headers=ALICE).status_code == 204
    assert client.get(f"/topologies/{tid}", headers=ALICE).status_code == 404
