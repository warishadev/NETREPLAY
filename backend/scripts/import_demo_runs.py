"""Load the recorded demo runs (data/demo_runs/*.json) into the database.

    cd backend
    python -m scripts.import_demo_runs

No Mininet and no running API needed. For each file, the topology and the
scenario are found by name (or created from the run's own snapshots, with the
normal validation), then the run is inserted with its events, metrics,
summary and insights. Safe to repeat: a file that was already imported is
skipped. The app shows these runs like any other run.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.database.init_db import init_db
from app.database.session import SessionLocal
from app.models import tables
from app.schemas import RunResults, ScenarioAdapter, Topology
from app.services.validation import validate_scenario_for_topology, validate_topology

DEMO = Path(__file__).resolve().parents[2] / "data" / "demo_runs"


def _dt(v):
    return datetime.fromisoformat(v) if v else None


def _topology(db, snap):
    row = db.scalar(select(tables.Topology).where(tables.Topology.name == snap["name"]))
    if row is None:
        t = Topology.model_validate(snap)
        validate_topology(t)
        row = tables.Topology(name=t.name, description=t.description,
                              topology_json=t.model_dump(mode="json", exclude_none=True))
        db.add(row)
        db.flush()
    return row


def _scenario(db, topo_row, snap):
    row = db.scalar(select(tables.Scenario).where(tables.Scenario.topology_id == topo_row.id,
                                                  tables.Scenario.name == snap["name"]))
    if row is None:
        s = ScenarioAdapter.validate_python(snap)
        validate_scenario_for_topology(s, Topology.model_validate(topo_row.topology_json))
        row = tables.Scenario(topology_id=topo_row.id, name=s.name, description=s.description,
                              scenario_json=s.model_dump(mode="json", exclude_none=True))
        db.add(row)
        db.flush()
    return row


def import_file(db, path):
    run = json.loads(path.read_text())
    already = [r for r in db.scalars(select(tables.Run))
               if (r.summary or {}).get("demo_file") == path.name]
    if already:
        return f"skipped (already imported as run {already[0].id})"
    results = RunResults.model_validate({
        "schema_version": "1.0", "status": run["status"], "outcome": run["outcome"],
        "duration_s": run["duration_s"], "events": run["events"], "metrics": run["metrics"],
        "summary": run["summary"], "insights": run["insights"]})
    topo = _topology(db, run["topology_snapshot"])
    scen = _scenario(db, topo, run["scenario_snapshot"])
    row = tables.Run(scenario_id=scen.id, topology_snapshot=run["topology_snapshot"],
                     scenario_snapshot=run["scenario_snapshot"], status=results.status,
                     started_at=_dt(run.get("started_at")), completed_at=_dt(run.get("completed_at")),
                     summary={"outcome": results.outcome,
                              "stats": results.summary.model_dump(mode="json") if results.summary else None,
                              "insights": [i.model_dump(mode="json") for i in results.insights],
                              "error": None, "demo_file": path.name})
    db.add(row)
    db.flush()
    db.add_all(tables.Event(run_id=row.id, timestamp=e.t, event_type=e.type, details=e.details)
               for e in results.events)
    db.add_all(tables.Metric(run_id=row.id, timestamp=m.t, kind=m.kind, latency=m.latency_ms,
                             throughput=m.throughput_mbps, packet_loss=m.packet_loss_pct)
               for m in results.metrics)
    db.commit()
    return f"imported as run {row.id} ({results.outcome}) under '{topo.name}' / '{scen.name}'"


def main():
    init_db()
    files = sorted(DEMO.glob("*.json"))
    if not files:
        print(f"no demo runs in {DEMO}")
        return 1
    with SessionLocal() as db:
        for f in files:
            try:
                print(f"{f.name}: {import_file(db, f)}")
            except Exception as exc:  # noqa: BLE001 - report and continue with the others
                db.rollback()
                print(f"{f.name}: FAILED {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
