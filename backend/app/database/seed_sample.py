"""Insert the demo topology, scenario and one sample run into SQLite.

Run from backend/ with the venv active:
    python -m app.database.seed_sample

Every file is validated against the v1 models first, so this doubles as
the week-1 check that the contracts and the tables fit together.
Running it twice is safe: an existing 'demo-9node' topology is skipped.
"""

from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.database.init_db import init_db
from app.database.session import SessionLocal
from app.models import tables
from app.schemas import RunResults, ScenarioAdapter, Topology
from app.services.validation import validate_scenario_for_topology

SAMPLES = Path(__file__).resolve().parents[3] / "data" / "samples"


def load_samples():
    topology = Topology.model_validate_json((SAMPLES / "demo_topology.json").read_text())
    scenario = ScenarioAdapter.validate_json(
        (SAMPLES / "demo_scenario_link_failure.json").read_text()
    )
    results = RunResults.model_validate_json((SAMPLES / "demo_results.json").read_text())
    validate_scenario_for_topology(scenario, topology)
    return topology, scenario, results


def seed(db) -> int | None:
    topology, scenario, results = load_samples()

    existing = db.scalar(select(tables.Topology).where(tables.Topology.name == topology.name))
    if existing is not None:
        print(f"Topology '{topology.name}' already exists (id={existing.id}); nothing to do.")
        return None

    topo_json = topology.model_dump(mode="json", exclude_none=True)
    scen_json = scenario.model_dump(mode="json", exclude_none=True)

    topo_row = tables.Topology(
        name=topology.name, description=topology.description, topology_json=topo_json
    )
    db.add(topo_row)
    db.flush()  # assigns topo_row.id

    scen_row = tables.Scenario(
        topology_id=topo_row.id,
        name=scenario.name,
        description=scenario.description,
        scenario_json=scen_json,
    )
    db.add(scen_row)
    db.flush()

    started = tables.utcnow()
    run_row = tables.Run(
        scenario_id=scen_row.id,
        topology_snapshot=topo_json,
        scenario_snapshot=scen_json,
        status=results.status,
        started_at=started,
        completed_at=started + timedelta(seconds=results.duration_s),
        summary={
            "outcome": results.outcome,
            "stats": results.summary.model_dump(mode="json") if results.summary else None,
            "insights": [i.model_dump(mode="json") for i in results.insights],
        },
        raw_ping=results.raw.ping if results.raw else None,
        raw_iperf=results.raw.iperf if results.raw else None,
    )
    db.add(run_row)
    db.flush()

    db.add_all(
        tables.Event(run_id=run_row.id, timestamp=e.t, event_type=e.type, details=e.details)
        for e in results.events
    )
    db.add_all(
        tables.Metric(
            run_id=run_row.id,
            timestamp=m.t,
            kind=m.kind,
            latency=m.latency_ms,
            throughput=m.throughput_mbps,
            packet_loss=m.packet_loss_pct,
        )
        for m in results.metrics
    )
    db.commit()
    return run_row.id


def main():
    init_db()
    with SessionLocal() as db:
        run_id = seed(db)
        if run_id is not None:
            print("Inserted sample run id:", run_id)
        for model in (tables.Topology, tables.Scenario, tables.Run, tables.Event, tables.Metric):
            count = db.scalar(select(func.count()).select_from(model))
            print(f"{model.__tablename__:<11} {count} rows")


if __name__ == "__main__":
    main()
