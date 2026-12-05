"""GET /compare and the export endpoints, on runs made by the stand-in runner."""

import csv
import io
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.seed_sample import seed
from app.database.session import SessionLocal
from app.main import app
from app.services import run_manager

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "samples" / "demo_results.json"


def copy_sample_runner(topology, scenario, workdir):
    code = f"import shutil, sys; shutil.copy({str(SAMPLE)!r}, sys.argv[1] + '/results.json')"
    return [sys.executable, "-c", code, str(workdir)]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            seed(db)
        yield c


@pytest.fixture(scope="module")
def two_runs(client):
    mp = pytest.MonkeyPatch()
    mp.setattr(run_manager, "cleanup_command", lambda: None)
    mp.setattr(run_manager, "runner_command", copy_sample_runner)
    ids = []
    for _ in range(2):
        r = client.post("/scenarios/1/runs")
        while r.status_code == 409:
            time.sleep(0.2)
            r = client.post("/scenarios/1/runs")
        ids.append(r.json()["run_id"])
        for _ in range(100):
            if client.get(f"/runs/{ids[-1]}/status").json()["status"] not in ("pending", "running"):
                break
            time.sleep(0.1)
    mp.undo()
    return ids


def test_compare_two_saved_runs(client, two_runs):
    a, b = two_runs
    r = client.get("/compare", params={"a": a, "b": b})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["same_topology"] and c["same_scenario"] and c["same_scenario_id"]
    assert [x["run_id"] for x in c["runs"]] == [a, b]
    assert c["runs"][0]["topology_name"] == "demo-9node"
    rec = next(m for m in c["metrics"] if m["key"] == "recovery_time_s")
    assert rec["a"] == rec["b"] == pytest.approx(2.2)
    assert len(c["intervals"]["a"]) == 30


def test_compare_errors(client, two_runs):
    a, _ = two_runs
    assert client.get("/compare", params={"a": a, "b": a}).status_code == 422
    assert client.get("/compare", params={"a": a, "b": 999}).status_code == 404
    assert client.get("/compare", params={"a": a}).status_code == 422


def test_exports(client, two_runs):
    a, b = two_runs
    j = client.get(f"/runs/{a}/export.json")
    assert j.status_code == 200 and "attachment" in j.headers["content-disposition"]
    assert j.json()["run_id"] == a and len(j.json()["metrics"]) == 180

    m = client.get(f"/runs/{a}/metrics.csv", params={"kind": "interval"})
    rows = list(csv.reader(io.StringIO(m.text)))
    assert rows[0][0] == "t_s" and len(rows) == 31
    e = client.get(f"/runs/{a}/events.csv")
    assert "link_down" in e.text

    c = client.get("/compare.csv", params={"a": a, "b": b})
    assert c.status_code == 200 and c.headers["content-type"].startswith("text/csv")
    assert f"run {a}" in c.text.splitlines()[0]
