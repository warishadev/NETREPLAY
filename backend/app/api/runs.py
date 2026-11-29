"""Run endpoints (week 2): start a run, follow its status."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from app.database.session import get_db
from app.models import tables
from app.services import run_manager
from app.services.validation import ScenarioTopologyError

router = APIRouter(tags=["runs"])


def run_status(run: tables.Run) -> dict:
    summary = run.summary or {}
    return {
        "run_id": run.id,
        "scenario_id": run.scenario_id,
        "status": run.status,
        "outcome": summary.get("outcome"),
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "summary": summary.get("stats"),
        "error": summary.get("error"),
    }


@router.post("/scenarios/{scenario_id}/runs", status_code=202)
def create_run(scenario_id: int, db=Depends(get_db)):
    """Start a run of this scenario. Returns at once; poll GET /runs/{id}."""
    scenario = db.get(tables.Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(404, f"scenario {scenario_id} not found")
    topology = db.get(tables.Topology, scenario.topology_id)
    try:
        run = run_manager.start_run(db, scenario, topology)
    except run_manager.Busy:
        raise HTTPException(409, "another run is in progress; try again when it finishes")
    except ScenarioTopologyError as exc:
        raise HTTPException(422, {"message": "scenario does not fit its topology",
                                  "problems": exc.problems})
    except ValidationError as exc:
        raise HTTPException(422, {"message": "stored topology or scenario is invalid",
                                  "problems": [e["msg"] for e in exc.errors()]})
    return {"run_id": run.id, "status": run.status}


@router.get("/runs/{run_id}")
def get_run_status(run_id: int, db=Depends(get_db)):
    run = db.get(tables.Run, run_id)
    if run is None:
        raise HTTPException(404, f"run {run_id} not found")
    return run_status(run)
