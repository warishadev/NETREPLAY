"""Turn database rows into the JSON shapes the frontend uses (docs/schemas.md)."""

from app.models import tables


def topology_out(t: tables.Topology, read_only: bool = False) -> dict:
    return {"id": t.id, "name": t.name, "description": t.description,
            "topology_json": t.topology_json, "created_at": t.created_at,
            "read_only": read_only}


def scenario_out(s: tables.Scenario, read_only: bool = False) -> dict:
    return {"id": s.id, "topology_id": s.topology_id, "name": s.name,
            "description": s.description, "scenario_json": s.scenario_json,
            "created_at": s.created_at, "read_only": read_only}


def event_out(e: tables.Event) -> dict:
    return {"t": e.timestamp, "type": e.event_type, "details": e.details or {}}


def metric_out(m: tables.Metric) -> dict:
    return {"t": m.timestamp, "kind": m.kind, "latency_ms": m.latency,
            "throughput_mbps": m.throughput, "packet_loss_pct": m.packet_loss}


def run_status_out(run: tables.Run) -> dict:
    """Small shape for polling while a run is in progress."""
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


def run_list_out(run: tables.Run, scenario_name: str | None) -> dict:
    return {**run_status_out(run), "scenario_name": scenario_name,
            "duration_s": (run.scenario_snapshot or {}).get("duration_s")}


def run_full_out(run: tables.Run, scenario_name, events, metrics) -> dict:
    """Everything the run page needs, in the results-v1 shape plus run info."""
    summary = run.summary or {}
    return {
        **run_list_out(run, scenario_name),
        "schema_version": "1.0",
        "insights": summary.get("insights") or [],
        "events": [event_out(e) for e in events],
        "metrics": [metric_out(m) for m in metrics],
        "topology_snapshot": run.topology_snapshot,
        "scenario_snapshot": run.scenario_snapshot,
    }


def validation_problems(exc) -> list[dict]:
    """Pydantic errors as plain JSON (field path + message)."""
    return [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
