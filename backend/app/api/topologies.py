"""Topologies and scenarios: create, read, update, delete, and check.

Every write is validated in three layers:
  1. schema v1 (names, interface names, ranges, references)       -> 422
  2. network checks (connected, no switch loops, next hops exist)  -> 422
  3. for scenarios: forward/return paths before the event          -> 422
     (paths that fail only after the event come back as warnings)
Edits that would break a saved scenario are refused (409), as decided in the
design (a scenario is tied to its topology's node and link ids).

On the public server (app/core/access.py) each visitor sees the demos plus their
own items, can only change or delete their own, and deleting their own topology
or scenario also deletes what belongs to it (scenarios, runs).
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from pydantic import ValidationError
from sqlalchemy import func, select

from app.api.serializers import scenario_out, topology_out, validation_problems
from app.core.access import Access, get_access
from app.database.session import get_db
from app.models import tables
from app.schemas import ScenarioAdapter, Topology
from app.services.validation import (ScenarioTopologyError, TopologyGraphError, trace_paths,
                                     validate_scenario_for_topology, validate_topology)

router = APIRouter(tags=["topologies"])


def _problems(messages):
    return [{"field": None, "message": m} for m in messages]


def _topology_or_404(db, topology_id, access: Access):
    t = db.get(tables.Topology, topology_id)
    if t is None or not access.sees(t):
        raise HTTPException(404, f"topology {topology_id} not found")
    return t


def _scenario_or_404(db, scenario_id, access: Access):
    s = db.get(tables.Scenario, scenario_id)
    if s is None or not access.sees(s):
        raise HTTPException(404, f"scenario {scenario_id} not found")
    return s


def _t_out(t, access: Access):
    return topology_out(t, read_only=access.read_only(t))


def _s_out(s, access: Access):
    return scenario_out(s, read_only=access.read_only(s))


def _delete_runs(db, scenario_ids):
    """Delete these scenarios' runs with their events and metrics (public server only)."""
    if not scenario_ids:
        return
    run_ids = list(db.scalars(select(tables.Run.id).where(tables.Run.scenario_id.in_(scenario_ids))))
    if run_ids:
        active = db.scalar(select(func.count()).select_from(tables.Run).where(
            tables.Run.id.in_(run_ids), tables.Run.status.in_(("pending", "running"))))
        if active:
            raise HTTPException(409, "a run of this is still in progress; wait for it to finish")
        for model in (tables.Event, tables.Metric):
            for row in db.scalars(select(model).where(model.run_id.in_(run_ids))):
                db.delete(row)
        for row in db.scalars(select(tables.Run).where(tables.Run.id.in_(run_ids))):
            db.delete(row)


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


def _name_taken(db, name, access: Access, except_id=None):
    """Names must be unique among the topologies this visitor can see."""
    q = select(tables.Topology).where(func.lower(tables.Topology.name) == name.lower())
    return any(t.id != except_id and access.sees(t) for t in db.scalars(q))


# ---- topologies ------------------------------------------------------------

@router.get("/topologies")
def list_topologies(db=Depends(get_db), access: Access = Depends(get_access)):
    rows = db.scalars(select(tables.Topology).order_by(tables.Topology.id))
    return [_t_out(t, access) for t in rows if access.sees(t)]


@router.post("/topologies/validate")
def check_topology(body: dict = Body(...)):
    """Check a topology without saving it (for the editor). Always 200."""
    try:
        _check_topology(body)
    except HTTPException as exc:
        return {"valid": False, **exc.detail}
    return {"valid": True, "message": "this network looks good", "problems": []}


@router.post("/topologies", status_code=201)
def create_topology(body: dict = Body(..., description="A topology (schema v1)"), db=Depends(get_db),
                    access: Access = Depends(get_access)):
    topology = _check_topology(body)
    if _name_taken(db, topology.name, access):
        raise HTTPException(409, f"a topology named '{topology.name}' already exists")
    row = tables.Topology(name=topology.name, description=topology.description,
                          topology_json=topology.model_dump(mode="json", exclude_none=True),
                          owner=access.new_owner())
    db.add(row)
    db.commit()
    db.refresh(row)
    return _t_out(row, access)


@router.get("/topologies/{topology_id}")
def get_topology(topology_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    return _t_out(_topology_or_404(db, topology_id, access), access)


@router.put("/topologies/{topology_id}")
def update_topology(topology_id: int, body: dict = Body(...), db=Depends(get_db),
                    access: Access = Depends(get_access)):
    """Replace a topology. Refused if any of its scenarios would stop working."""
    row = _topology_or_404(db, topology_id, access)
    access.require_change(row, "topology")
    topology = _check_topology(body)
    if _name_taken(db, topology.name, access, except_id=topology_id):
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
    return _t_out(row, access)


@router.delete("/topologies/{topology_id}", status_code=204)
def delete_topology(topology_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    row = _topology_or_404(db, topology_id, access)
    access.require_change(row, "topology")
    scenarios = list(db.scalars(select(tables.Scenario).where(tables.Scenario.topology_id == topology_id)))
    if access.public:
        _delete_runs(db, [s.id for s in scenarios])
        for s in scenarios:
            db.delete(s)
    elif scenarios:
        raise HTTPException(409, f"this topology has {len(scenarios)} scenario(s); delete them first")
    db.delete(row)
    db.commit()
    return Response(status_code=204)


# ---- scenarios -------------------------------------------------------------

@router.get("/topologies/{topology_id}/scenarios")
def list_scenarios(topology_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    _topology_or_404(db, topology_id, access)
    rows = db.scalars(select(tables.Scenario).where(tables.Scenario.topology_id == topology_id)
                      .order_by(tables.Scenario.id))
    return [_s_out(s, access) for s in rows if access.sees(s)]


@router.post("/topologies/{topology_id}/scenarios/validate")
def check_scenario(topology_id: int, body: dict = Body(...), db=Depends(get_db),
                   access: Access = Depends(get_access)):
    """Check a scenario against this topology without saving. Always 200.

    Also returns the hop-by-hop paths before and after the event, so the
    editor can show students where packets will go.
    """
    topology = Topology.model_validate(_topology_or_404(db, topology_id, access).topology_json)
    try:
        scenario, warnings = _check_scenario(body, topology)
    except HTTPException as exc:
        return {"valid": False, **exc.detail, "warnings": [], "paths": {}}
    return {"valid": True, "message": "this scenario can run", "problems": [],
            "warnings": warnings, "paths": trace_paths(topology, scenario)}


@router.post("/topologies/{topology_id}/scenarios", status_code=201)
def create_scenario(topology_id: int, body: dict = Body(..., description="A scenario (schema v1)"),
                    db=Depends(get_db), access: Access = Depends(get_access)):
    """Validate a scenario (schema v1 + against this topology) and save it.

    On the public server anyone may add their own scenario to a demo topology.
    """
    topology = Topology.model_validate(_topology_or_404(db, topology_id, access).topology_json)
    scenario, warnings = _check_scenario(body, topology)
    row = tables.Scenario(topology_id=topology_id, name=scenario.name,
                          description=scenario.description,
                          scenario_json=scenario.model_dump(mode="json", exclude_none=True),
                          owner=access.new_owner())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {**_s_out(row, access), "warnings": warnings}


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    return _s_out(_scenario_or_404(db, scenario_id, access), access)


@router.put("/scenarios/{scenario_id}")
def update_scenario(scenario_id: int, body: dict = Body(...), db=Depends(get_db),
                    access: Access = Depends(get_access)):
    """Replace a scenario. Past runs keep their own snapshot, so they are unaffected."""
    row = _scenario_or_404(db, scenario_id, access)
    access.require_change(row, "scenario")
    topology = Topology.model_validate(_topology_or_404(db, row.topology_id, access).topology_json)
    scenario, warnings = _check_scenario(body, topology)
    row.name = scenario.name
    row.description = scenario.description
    row.scenario_json = scenario.model_dump(mode="json", exclude_none=True)
    db.commit()
    db.refresh(row)
    return {**_s_out(row, access), "warnings": warnings}


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(scenario_id: int, db=Depends(get_db), access: Access = Depends(get_access)):
    row = _scenario_or_404(db, scenario_id, access)
    access.require_change(row, "scenario")
    if access.public:
        _delete_runs(db, [scenario_id])
    else:
        n = db.scalar(select(func.count()).select_from(tables.Run).where(tables.Run.scenario_id == scenario_id))
        if n:
            raise HTTPException(409, f"this scenario has {n} saved run(s), which refer to it; it cannot be deleted")
    db.delete(row)
    db.commit()
    return Response(status_code=204)
