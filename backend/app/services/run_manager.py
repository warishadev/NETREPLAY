"""Starts and supervises simulation runs (the privileged wrapper).

Rules (project plan):
  - only validated topology + scenario JSON is passed to the runner, as files;
    nothing from the API request becomes part of a command line
  - each run gets its own working directory: data/runs/run-<id>/
  - one run at a time (a lock + a database check)
  - `mn -c` before and after every run
  - a time limit; the runner also stops itself (duration + 40 s)
"""

import importlib.util
import json
import logging
import subprocess
import sys
import threading
import traceback

from sqlalchemy import select

from app.core import config
from app.database.session import SessionLocal
from app.models import tables
from app.schemas import RunResults, ScenarioAdapter, Topology
from app.services.processor import process
from app.services.validation import validate_scenario_for_topology, validate_topology

log = logging.getLogger("netreplay.runs")

ACTIVE = ("pending", "running")
_lock = threading.Lock()


class Busy(Exception):
    """Another run is pending or running."""


# ---- commands --------------------------------------------------------------

def runner_command(topology_path, scenario_path, workdir):
    args = ["--topology", str(topology_path), "--scenario", str(scenario_path),
            "--workdir", str(workdir)]
    if config.RUNNER_MODE == "fake":
        return [sys.executable, str(config.SIM_DIR / "fake_run.py"), *args]
    return ["sudo", "-n", config.SYSTEM_PYTHON, str(config.SIM_DIR / "runner.py"), *args]


def cleanup_command():
    if config.RUNNER_MODE == "fake":
        return None
    return ["sudo", "-n", config.MN, "-c"]


def _cleanup(logfile):
    cmd = cleanup_command()
    if cmd is None:
        return
    try:
        subprocess.run(cmd, stdout=logfile, stderr=subprocess.STDOUT, timeout=60, check=False,
                       stdin=subprocess.DEVNULL, start_new_session=True)
    except Exception:  # noqa: BLE001 - cleanup must never crash the run thread
        traceback.print_exc(file=logfile)


# ---- public API ------------------------------------------------------------

def start_run(db, scenario_row, topology_row, owner=None):
    """Validate, create the run row, and start it in a background thread."""
    topology = Topology.model_validate(topology_row.topology_json)
    scenario = ScenarioAdapter.validate_python(scenario_row.scenario_json)
    validate_topology(topology)  # raises TopologyGraphError
    validate_scenario_for_topology(scenario, topology)  # warnings are fine, errors raise

    # Wait briefly: a run that has just saved its results releases the lock
    # a few milliseconds later. A run still in progress keeps it.
    if not _lock.acquire(timeout=1.0):
        raise Busy()
    try:
        if db.scalar(select(tables.Run).where(tables.Run.status.in_(ACTIVE))) is not None:
            raise Busy()
        topo_json = topology.model_dump(mode="json", exclude_none=True)
        scen_json = scenario.model_dump(mode="json", exclude_none=True)
        run = tables.Run(
            scenario_id=scenario_row.id,
            topology_snapshot=topo_json,
            scenario_snapshot=scen_json,
            status="pending",
            owner=owner,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
    except BaseException:
        _lock.release()
        raise

    thread = threading.Thread(
        target=_execute, args=(run.id, topo_json, scen_json), name=f"run-{run.id}", daemon=True
    )
    thread.start()
    return run


def mark_interrupted_runs():
    """At startup: runs left pending/running by a crash or restart are failed."""
    with SessionLocal() as db:
        for run in db.scalars(select(tables.Run).where(tables.Run.status.in_(ACTIVE))):
            run.status = "failed"
            run.completed_at = tables.utcnow()
            run.summary = {"outcome": None, "stats": None, "insights": [],
                           "error": "backend stopped during the run"}
        db.commit()


# ---- the run thread --------------------------------------------------------

def _execute(run_id, topo_json, scen_json):
    workdir = config.RUNS_DIR / f"run-{run_id}"
    db = SessionLocal()
    try:
        workdir.mkdir(parents=True, exist_ok=True)
        (workdir / "topology.json").write_text(json.dumps(topo_json, indent=1))
        (workdir / "scenario.json").write_text(json.dumps(scen_json, indent=1))
        run = db.get(tables.Run, run_id)
        run.status = "running"
        run.started_at = tables.utcnow()
        db.commit()

        with open(workdir / "backend.log", "w") as logfile:
            _cleanup(logfile)
            status, error = _run_runner(workdir, scen_json, logfile)
            _cleanup(logfile)
        _save(db, run, workdir, topo_json, scen_json, status, error)
    except Exception as exc:  # noqa: BLE001
        log.exception("run %s crashed", run_id)
        db.rollback()
        run = db.get(tables.Run, run_id)
        if run is not None:
            run.status = "failed"
            run.completed_at = tables.utcnow()
            run.summary = {"outcome": None, "stats": None, "insights": [],
                           "error": f"backend error: {type(exc).__name__}: {exc}"}
            db.commit()
    finally:
        db.close()
        _lock.release()


def _run_runner(workdir, scen_json, logfile):
    """Run the runner; returns (status or None, error or None)."""
    cmd = runner_command(workdir / "topology.json", workdir / "scenario.json", workdir)
    logfile.write("$ " + " ".join(cmd) + "\n")
    logfile.flush()
    timeout = scen_json["duration_s"] + config.TIMEOUT_MARGIN_S
    # Detach the runner from the terminal uvicorn was started in: no keyboard
    # input and its own session. Otherwise Linux can stop (freeze) the whole
    # run when a process in it touches that terminal from the background.
    proc = subprocess.Popen(cmd, stdout=logfile, stderr=subprocess.STDOUT, cwd=workdir,
                            stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            proc.terminate()  # sudo relays SIGTERM to the runner when allowed
            proc.wait(timeout=10)
        except (PermissionError, subprocess.TimeoutExpired):
            pass
        return "timeout", f"runner did not finish within {timeout:g} s"
    if rc != 0 and not (workdir / "results.json").exists():
        if "password is required" in _tail(workdir / "backend.log"):
            return "failed", "sudo needs a password: install the sudoers rule (backend/scripts/install_sudoers.sh)"
        return "failed", f"runner exited with code {rc} and wrote no results (see backend.log)"
    return None, None


def _rebuild(workdir, scen_json):
    """simulation/results_io.rebuild_from_workdir, loaded by path (standard library only)."""
    try:
        sim = str(config.SIM_DIR)
        if sim not in sys.path:
            sys.path.append(sim)  # results_io imports parsers from the same folder
        spec = importlib.util.spec_from_file_location("netreplay_results_io", config.SIM_DIR / "results_io.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.rebuild_from_workdir(workdir, scen_json)
    except Exception:  # noqa: BLE001 - rebuilding is best effort
        log.exception("could not rebuild results in %s", workdir)
        return None


def _tail(path, n=4000):
    try:
        return path.read_text()[-n:]
    except OSError:
        return ""


def _save(db, run, workdir, topo_json, scen_json, status, error):
    results_path = workdir / "results.json"
    meta_path = workdir / "meta.json"
    if error is None and meta_path.exists():
        error = json.loads(meta_path.read_text()).get("error")

    rebuilt = False
    if not results_path.exists():
        # The runner did not write results (e.g. it froze while shutting down).
        # If the traffic phase finished, the measurements are complete on disk:
        # rebuild the results from them instead of losing the run.
        raw = _rebuild(workdir, scen_json)
        if raw is not None:
            results_path.write_text(json.dumps(raw))
            rebuilt = True
            if raw["status"] == "completed":
                status = None  # keep "completed": the experiment itself finished
                error = ("the runner did not shut down cleanly; results were rebuilt from the "
                         "measurements it saved (they are complete)")

    if not results_path.exists():
        run.status = status or "failed"
        run.completed_at = tables.utcnow()
        run.summary = {"outcome": None, "stats": None, "insights": [], "error": error}
        db.commit()
        return

    raw = json.loads(results_path.read_text())
    if status is not None:  # backend timeout overrides the runner's own status
        raw["status"] = status
    processed = process(raw, scen_json, topo_json)
    results = RunResults.model_validate(processed)

    db.add_all(
        tables.Event(run_id=run.id, timestamp=e.t, event_type=e.type, details=e.details)
        for e in results.events
    )
    db.add_all(
        tables.Metric(run_id=run.id, timestamp=m.t, kind=m.kind, latency=m.latency_ms,
                      throughput=m.throughput_mbps, packet_loss=m.packet_loss_pct)
        for m in results.metrics
    )
    run.status = results.status
    run.completed_at = tables.utcnow()
    run.raw_ping = results.raw.ping if results.raw else None
    run.raw_iperf = results.raw.iperf if results.raw else None
    run.summary = {
        "outcome": results.outcome,
        "stats": results.summary.model_dump(mode="json") if results.summary else None,
        "insights": [i.model_dump(mode="json") for i in results.insights],
        "error": error,
    }
    db.commit()
