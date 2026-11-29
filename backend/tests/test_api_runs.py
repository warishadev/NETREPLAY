"""Run endpoint tests: a stand-in runner copies the sample results (no Mininet)."""

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.session import SessionLocal
from app.database.seed_sample import seed
from app.main import app
from app.services import run_manager

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "samples" / "demo_results.json"


def copy_sample_runner(topology, scenario, workdir):
    code = ("import shutil, sys, time; time.sleep(1); "
            f"shutil.copy({str(SAMPLE)!r}, sys.argv[1] + '/results.json')")
    return [sys.executable, "-c", code, str(workdir)]


def failing_runner(topology, scenario, workdir):
    return [sys.executable, "-c", "import sys; print('boom'); sys.exit(1)"]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            seed(db)  # demo topology id 1, scenario id 1, sample run id 1
        yield c


@pytest.fixture(autouse=True)
def no_sudo(monkeypatch):
    monkeypatch.setattr(run_manager, "cleanup_command", lambda: None)
    monkeypatch.setattr(run_manager, "runner_command", copy_sample_runner)


def wait_done(client, run_id, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/runs/{run_id}/status").json()
        if body["status"] not in ("pending", "running"):
            return body
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} still {body['status']}")


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_run_saved_through_api(client):
    r = client.post("/scenarios/1/runs")
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]

    busy = client.post("/scenarios/1/runs")
    assert busy.status_code == 409  # one run at a time

    body = wait_done(client, run_id)
    assert body["status"] == "completed", body
    assert body["outcome"] == "recovered"
    assert body["summary"]["recovery_time_s"] == pytest.approx(2.2)
    assert body["summary"]["pings_lost"] == 10
    assert body["error"] is None

    from app.models import tables
    with SessionLocal() as db:
        run = db.get(tables.Run, run_id)
        assert run.topology_snapshot["name"] == "demo-9node"
        assert run.raw_ping and run.raw_iperf
        n_events = db.query(tables.Event).filter_by(run_id=run_id).count()
        n_metrics = db.query(tables.Metric).filter_by(run_id=run_id).count()
    assert n_events == 6 and n_metrics == 180

    again = client.post("/scenarios/1/runs")  # lock released after the run
    assert again.status_code == 202
    wait_done(client, again.json()["run_id"])


def test_failed_runner_is_reported(client, monkeypatch):
    monkeypatch.setattr(run_manager, "runner_command", failing_runner)
    run_id = client.post("/scenarios/1/runs").json()["run_id"]
    body = wait_done(client, run_id)
    assert body["status"] == "failed"
    assert "exited with code 1" in body["error"]


def test_not_found(client):
    assert client.post("/scenarios/999/runs").status_code == 404
    assert client.get("/runs/999").status_code == 404
