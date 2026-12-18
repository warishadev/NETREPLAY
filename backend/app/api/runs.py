"""Runs: start, poll, list, fetch (with events and metrics)."""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy import select

from app.api.serializers import (event_out, metric_out, run_full_out, run_list_out,
                                 run_status_out, validation_problems)
from app.core.access import Access, get_access
from app.database.session import get_db
from app.models import tables
from app.services import run_manager
from app.services.export import events_csv, metrics_csv
from app.services.validation import ScenarioTopologyError, TopologyGraphError

router = APIRouter(tags=["runs"])


def _run_or_404(db, run_id, access: Access):
    run = db.get(tables.Run, run_id)
    if run is None or not access.sees(run):
        raise HTTPException(404, f"run {run_id} not found")
    return run


def _scenario_name(db, run):
    s = db.get(tables.Scenario, run.scenario_id)
    return s.name if s else (run.scenario_snapshot or {}).get("name")


@router.post("/scenarios/{scenario_id}/runs", status_code=202)
def create_run(scenario_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    """Start a run of this scenario. Returns at once; poll GET /runs/{id}/status.

    On the public server anyone may run a demo scenario; the run belongs to them.
    """
    scenario = db.get(tables.Scenario, scenario_id)
    if scenario is None or not access.sees(scenario):
        raise HTTPException(404, f"scenario {scenario_id} not found")
    topology = db.get(tables.Topology, scenario.topology_id)
    owner = access.new_owner()
    try:
        run = run_manager.start_run(db, scenario, topology, owner=owner)
    except run_manager.Busy:
        raise HTTPException(409, "another run is in progress; try again when it finishes")
    except TopologyGraphError as exc:
        raise HTTPException(422, {"message": "the topology would not work",
                                  "problems": [{"field": None, "message": p} for p in exc.problems]})
    except ScenarioTopologyError as exc:
        raise HTTPException(422, {"message": "scenario does not fit its topology",
                                  "problems": [{"field": None, "message": p} for p in exc.problems]})
    except ValidationError as exc:
        raise HTTPException(422, {"message": "stored topology or scenario is invalid",
                                  "problems": validation_problems(exc)})
    return {"run_id": run.id, "status": run.status}


@router.get("/runs")
def list_runs(scenario_id: int | None = None, db=Depends(get_db), access: Access = Depends(get_access)):
    """All runs this visitor can see, newest first (optionally for one scenario)."""
    q = select(tables.Run).order_by(tables.Run.id.desc())
    if scenario_id is not None:
        q = q.where(tables.Run.scenario_id == scenario_id)
    names = {s.id: s.name for s in db.scalars(select(tables.Scenario))}
    return [run_list_out(r, names.get(r.scenario_id)) for r in db.scalars(q) if access.sees(r)]


@router.get("/runs/{run_id}/status")
def get_run_status(run_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    return run_status_out(_run_or_404(db, run_id, access))


def load_full_run(db, run_id: int, access: Access = Access(public=False, visitor=None)) -> dict:
    """The full run dict (GET /runs/{id} shape); 404 if missing or not visible."""
    run = _run_or_404(db, run_id, access)
    events = db.scalars(select(tables.Event).where(tables.Event.run_id == run_id)
                        .order_by(tables.Event.timestamp, tables.Event.id))
    metrics = db.scalars(select(tables.Metric).where(tables.Metric.run_id == run_id)
                         .order_by(tables.Metric.timestamp, tables.Metric.id))
    return run_full_out(run, _scenario_name(db, run), events, metrics)


@router.get("/runs/{run_id}")
def get_run(run_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    """Full run: status, summary, insights, events, metrics and snapshots."""
    return load_full_run(db, run_id, access)


def _download(content: str, media: str, filename: str) -> Response:
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/runs/{run_id}/export.json")
def export_run_json(run_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    """The whole run as a JSON file (results v1 shape + snapshots)."""
    body = json.dumps(jsonable_encoder(load_full_run(db, run_id, access)), indent=1)
    return _download(body, "application/json", f"netreplay-run-{run_id}.json")


@router.get("/runs/{run_id}/metrics.csv")
def export_run_metrics_csv(run_id: int, kind: Literal["ping", "interval"] | None = Query(None),
                           db=Depends(get_db), access: Access = Depends(get_access)):
    run = load_full_run(db, run_id, access)
    rows = [m for m in run["metrics"] if kind is None or m["kind"] == kind]
    suffix = f"-{kind}" if kind else ""
    return _download(metrics_csv(rows), "text/csv", f"netreplay-run-{run_id}-metrics{suffix}.csv")


@router.get("/runs/{run_id}/events.csv")
def export_run_events_csv(run_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    run = load_full_run(db, run_id, access)
    return _download(events_csv(run["events"]), "text/csv", f"netreplay-run-{run_id}-events.csv")


@router.get("/runs/{run_id}/events")
def get_run_events(run_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    _run_or_404(db, run_id, access)
    rows = db.scalars(select(tables.Event).where(tables.Event.run_id == run_id)
                      .order_by(tables.Event.timestamp, tables.Event.id))
    return [event_out(e) for e in rows]


@router.get("/runs/{run_id}/metrics")
def get_run_metrics(run_id: int, kind: Literal["ping", "interval"] | None = Query(None),
                    db=Depends(get_db), access: Access = Depends(get_access)):
    """Metric rows; ?kind=interval for the 1 s chart rows, ?kind=ping for every probe."""
    _run_or_404(db, run_id, access)
    q = select(tables.Metric).where(tables.Metric.run_id == run_id)
    if kind is not None:
        q = q.where(tables.Metric.kind == kind)
    return [metric_out(m) for m in db.scalars(q.order_by(tables.Metric.timestamp, tables.Metric.id))]
