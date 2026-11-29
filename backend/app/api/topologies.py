"""Topologies and their scenarios (read + scenario create; topology CRUD is week 4)."""

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app.api.serializers import scenario_out, topology_out, validation_problems
from app.database.session import get_db
from app.models import tables
from app.schemas import ScenarioAdapter, Topology
from app.services.validation import ScenarioTopologyError, validate_scenario_for_topology

router = APIRouter(tags=["topologies"])


def _topology_or_404(db, topology_id):
    t = db.get(tables.Topology, topology_id)
    if t is None:
        raise HTTPException(404, f"topology {topology_id} not found")
    return t


@router.get("/topologies")
def list_topologies(db=Depends(get_db)):
    return [topology_out(t) for t in db.scalars(select(tables.Topology).order_by(tables.Topology.id))]


@router.get("/topologies/{topology_id}")
def get_topology(topology_id: int, db=Depends(get_db)):
    return topology_out(_topology_or_404(db, topology_id))


@router.get("/topologies/{topology_id}/scenarios")
def list_scenarios(topology_id: int, db=Depends(get_db)):
    _topology_or_404(db, topology_id)
    rows = db.scalars(select(tables.Scenario).where(tables.Scenario.topology_id == topology_id)
                      .order_by(tables.Scenario.id))
    return [scenario_out(s) for s in rows]


@router.post("/topologies/{topology_id}/scenarios", status_code=201)
def create_scenario(topology_id: int, body: dict = Body(..., description="A scenario (schema v1)"),
                    db=Depends(get_db)):
    """Validate a scenario (schema v1 + against this topology) and save it."""
    topo_row = _topology_or_404(db, topology_id)
    try:
        scenario = ScenarioAdapter.validate_python(body)
    except ValidationError as exc:
        raise HTTPException(422, {"message": "invalid scenario", "problems": validation_problems(exc)})
    topology = Topology.model_validate(topo_row.topology_json)
    try:
        validate_scenario_for_topology(scenario, topology)
    except ScenarioTopologyError as exc:
        raise HTTPException(422, {"message": "scenario does not fit this topology",
                                  "problems": [{"field": None, "message": p} for p in exc.problems]})
    row = tables.Scenario(topology_id=topology_id, name=scenario.name,
                          description=scenario.description,
                          scenario_json=scenario.model_dump(mode="json", exclude_none=True))
    db.add(row)
    db.commit()
    db.refresh(row)
    return scenario_out(row)


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db=Depends(get_db)):
    s = db.get(tables.Scenario, scenario_id)
    if s is None:
        raise HTTPException(404, f"scenario {scenario_id} not found")
    return scenario_out(s)
