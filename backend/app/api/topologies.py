"""Topologies and scenarios: create, read, update, delete, and check.

Every write is validated in three layers:
  1. schema v1 (names, interface names, ranges, references)       -> 422
  2. network checks (connected, no switch loops, next hops exist)  -> 422
  3. for scenarios: forward/return paths before the event          -> 422
     (paths that fail only after the event come back as warnings)
Edits that would break a saved scenario are refused (409), as decided in the
design (a scenario is tied to its topology's node and link ids).
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from pydantic import ValidationError
from sqlalchemy import func, select

from app.api.serializers import scenario_out, topology_out, validation_problems
from app.database.session import get_db
from app.models import tables
from app.schemas import ScenarioAdapter, Topology
from app.services.validation import (ScenarioTopologyError, TopologyGraphError, trace_paths,
                                     validate_scenario_for_topology, validate_topology)

router = APIRouter(tags=["topologies"])


def _problems(messages):
    return [{"field": None, "message": m} for m in messages]


def _topology_or_404(db, topology_id):
    t = db.get(tables.Topology, topology_id)
    if t is None:
        raise HTTPException(404, f"topology {topology_id} not found")
    return t


def _scenario_or_404(db, scenario_id):
    s = db.get(tables.Scenario, scenario_id)
    if s is None:
        raise HTTPException(404, f"scenario {scenario_id} not found")
    return s


def _check_topology(body) -> Topology:
    """Schema + network checks; raises 422 with every problem."""
    try:
        topology = Topology.model_validate(body)
    except ValidationError as exc:
        raise HTTPException(422, {"message": "invalid topology", "problems": validation_problems(exc)})
    try:
        validate_topology(topology)
    except TopologyGraphError as exc:
        raise HTTPException(422, {"message": "this network would not work", "problems": _problems(exc.problems)})
    return topology


def _check_scenario(body, topology: Topology):
    """Schema + checks against the topology; returns (scenario, warnings) or raises 422."""
    try:
        scenario = ScenarioAdapter.validate_python(body)
    except ValidationError as exc:
        raise HTTPException(422, {"message": "invalid scenario", "problems": validation_problems(exc)})
    try:
        warnings = validate_scenario_for_topology(scenario, topology)
    except ScenarioTopologyError as exc:
        raise HTTPException(422, {"message": "scenario does not fit this topology",
                                  "problems": _problems(exc.problems)})
    return scenario, warnings


def _name_taken(db, name, except_id=None):
    q = select(tables.Topology).where(func.lower(tables.Topology.name) == name.lower())
    return any(t.id != except_id for t in db.scalars(q))


# ---- topologies ------------------------------------------------------------

@router.get("/topologies")
def list_topologies(db=Depends(get_db)):
    return [topology_out(t) for t in db.scalars(select(tables.Topology).order_by(tables.Topology.id))]


@router.post("/topologies/validate")
def check_topology(body: dict = Body(...)):
    """Check a topology without saving it (for the editor). Always 200."""
    try:
        _check_topology(body)
    except HTTPException as exc:
        return {"valid": False, **exc.detail}
    return {"valid": True, "message": "this network looks good", "problems": []}


@router.post("/topologies", status_code=201)
def create_topology(body: dict = Body(..., description="A topology (schema v1)"), db=Depends(get_db)):
    topology = _check_topology(body)
    if _name_taken(db, topology.name):
        raise HTTPException(409, f"a topology named '{topology.name}' already exists")
    row = tables.Topology(name=topology.name, description=topology.description,
                          topology_json=topology.model_dump(mode="json", exclude_none=True))
    db.add(row)
    db.commit()
    db.refresh(row)
    return topology_out(row)


@router.get("/topologies/{topology_id}")
def get_topology(topology_id: int, db=Depends(get_db)):
    return topology_out(_topology_or_404(db, topology_id))


@router.put("/topologies/{topology_id}")
def update_topology(topology_id: int, body: dict = Body(...), db=Depends(get_db)):
    """Replace a topology. Refused if any of its scenarios would stop working."""
    row = _topology_or_404(db, topology_id)
    topology = _check_topology(body)
    if _name_taken(db, topology.name, except_id=topology_id):
        raise HTTPException(409, f"a topology named '{topology.name}' already exists")
    broken = []
    for s in db.scalars(select(tables.Scenario).where(tables.Scenario.topology_id == topology_id)):
        try:
            validate_scenario_for_topology(ScenarioAdapter.validate_python(s.scenario_json), topology)
        except (ScenarioTopologyError, ValidationError) as exc:
            reason = exc.problems[0] if isinstance(exc, ScenarioTopologyError) else str(exc)
            broken.append({"field": f"scenario '{s.name}'", "message": reason})
    if broken:
        raise HTTPException(409, {"message": "this change would break saved scenarios; "
                                             "edit or delete them first, or save as a new topology",
                                  "problems": broken})
    row.name = topology.name
    row.description = topology.description
    row.topology_json = topology.model_dump(mode="json", exclude_none=True)
    db.commit()
    db.refresh(row)
    return topology_out(row)


@router.delete("/topologies/{topology_id}", status_code=204)
def delete_topology(topology_id: int, db=Depends(get_db)):
    row = _topology_or_404(db, topology_id)
    n = db.scalar(select(func.count()).select_from(tables.Scenario)
                  .where(tables.Scenario.topology_id == topology_id))
    if n:
        raise HTTPException(409, f"this topology has {n} scenario(s); delete them first")
    db.delete(row)
    db.commit()
    return Response(status_code=204)


# ---- scenarios -------------------------------------------------------------

@router.get("/topologies/{topology_id}/scenarios")
def list_scenarios(topology_id: int, db=Depends(get_db)):
    _topology_or_404(db, topology_id)
    rows = db.scalars(select(tables.Scenario).where(tables.Scenario.topology_id == topology_id)
                      .order_by(tables.Scenario.id))
    return [scenario_out(s) for s in rows]


@router.post("/topologies/{topology_id}/scenarios/validate")
def check_scenario(topology_id: int, body: dict = Body(...), db=Depends(get_db)):
    """Check a scenario against this topology without saving. Always 200.

    Also returns the hop-by-hop paths before and after the event, so the
    editor can show students where packets will go.
    """
    topology = Topology.model_validate(_topology_or_404(db, topology_id).topology_json)
    try:
        scenario, warnings = _check_scenario(body, topology)
    except HTTPException as exc:
        return {"valid": False, **exc.detail, "warnings": [], "paths": {}}
    return {"valid": True, "message": "this scenario can run", "problems": [],
            "warnings": warnings, "paths": trace_paths(topology, scenario)}


@router.post("/topologies/{topology_id}/scenarios", status_code=201)
def create_scenario(topology_id: int, body: dict = Body(..., description="A scenario (schema v1)"),
                    db=Depends(get_db)):
    """Validate a scenario (schema v1 + against this topology) and save it."""
    topology = Topology.model_validate(_topology_or_404(db, topology_id).topology_json)
    scenario, warnings = _check_scenario(body, topology)
    row = tables.Scenario(topology_id=topology_id, name=scenario.name,
                          description=scenario.description,
                          scenario_json=scenario.model_dump(mode="json", exclude_none=True))
    db.add(row)
    db.commit()
    db.refresh(row)
    return {**scenario_out(row), "warnings": warnings}


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db=Depends(get_db)):
    return scenario_out(_scenario_or_404(db, scenario_id))


@router.put("/scenarios/{scenario_id}")
def update_scenario(scenario_id: int, body: dict = Body(...), db=Depends(get_db)):
    """Replace a scenario. Past runs keep their own snapshot, so they are unaffected."""
    row = _scenario_or_404(db, scenario_id)
    topology = Topology.model_validate(_topology_or_404(db, row.topology_id).topology_json)
    scenario, warnings = _check_scenario(body, topology)
    row.name = scenario.name
    row.description = scenario.description
    row.scenario_json = scenario.model_dump(mode="json", exclude_none=True)
    db.commit()
    db.refresh(row)
    return {**scenario_out(row), "warnings": warnings}


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(scenario_id: int, db=Depends(get_db)):
    row = _scenario_or_404(db, scenario_id)
    n = db.scalar(select(func.count()).select_from(tables.Run).where(tables.Run.scenario_id == scenario_id))
    if n:
        raise HTTPException(409, f"this scenario has {n} saved run(s), which refer to it; it cannot be deleted")
    db.delete(row)
    db.commit()
    return Response(status_code=204)
