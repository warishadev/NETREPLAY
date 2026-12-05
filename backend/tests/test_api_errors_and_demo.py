"""Error shapes and importing recorded demo runs."""

import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.seed_sample import seed
from app.database.session import SessionLocal
from app.main import app
from scripts.import_demo_runs import import_file

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        with SessionLocal() as db:
            seed(db)
        yield c


def test_request_errors_have_message_and_problems(client):
    r = client.get("/runs/1/metrics", params={"kind": "bogus"})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert d["message"] == "invalid request" and d["problems"][0]["field"] == "kind"
    r = client.get("/compare", params={"a": 1})
    assert r.status_code == 422 and r.json()["detail"]["problems"][0]["field"] == "b"
    r = client.get("/runs/not-a-number")
    assert r.status_code == 422 and "problems" in r.json()["detail"]


def test_simple_errors_stay_plain(client):
    assert client.get("/runs/99999").json()["detail"] == "run 99999 not found"


def full_run(name):
    r = json.loads((ROOT / "data/samples/demo_results.json").read_text())
    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())
    scen = json.loads((ROOT / "data/samples/demo_scenario_link_failure.json").read_text())
    topo["name"] = name
    r.update(run_id=77, scenario_id=1, scenario_name=scen["name"], status="completed", error=None,
             topology_snapshot=topo, scenario_snapshot=scen, duration_s=30,
             started_at="2026-12-05T10:00:00", completed_at="2026-12-05T10:00:40")
    return r


def test_import_demo_run(client, tmp_path):
    f = tmp_path / "demo-link-failure--run77.json"
    f.write_text(json.dumps(full_run("demo-imported")))
    with SessionLocal() as db:
        msg = import_file(db, f)
        assert msg.startswith("imported as run") and "'demo-imported'" in msg
        assert import_file(db, f).startswith("skipped")  # idempotent
    rid = int(msg.split("run ")[1].split()[0])
    run = client.get(f"/runs/{rid}").json()
    assert run["outcome"] == "recovered" and len(run["metrics"]) == 180 and run["insights"]
    assert any(t["name"] == "demo-imported" for t in client.get("/topologies").json())


def test_import_rejects_a_broken_snapshot(tmp_path):
    bad = full_run("broken-net")
    bad["topology_snapshot"]["nodes"][0]["id"] = "H1;rm"
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(bad))
    with SessionLocal() as db, pytest.raises(Exception):
        import_file(db, f)


def test_delete_runs_tool(client, tmp_path):
    from scripts.delete_runs import main as delete_main
    f = tmp_path / "to-delete--run88.json"
    f.write_text(json.dumps(full_run("delete-me")))
    with SessionLocal() as db:
        msg = import_file(db, f)
    rid = int(msg.split("run ")[1].split()[0])
    assert client.get(f"/runs/{rid}").status_code == 200
    assert delete_main([str(rid), "--yes"]) == 0
    assert client.get(f"/runs/{rid}").status_code == 404
    assert delete_main(["999999", "--yes"]) == 0  # nothing to delete
