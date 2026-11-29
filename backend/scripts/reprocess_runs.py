"""Recompute summary, outcome, recovery event and insights for saved runs.

Use after the processor or insight rules change; the measurements themselves
(ping and iperf3 rows) are kept. Run from backend/ with the venv active:
    python -m scripts.reprocess_runs          # all finished runs
    python -m scripts.reprocess_runs 3 4      # only these run ids
"""

import sys

from sqlalchemy import delete, select

from app.api.serializers import event_out, metric_out
from app.database.init_db import init_db
from app.database.session import SessionLocal
from app.models import tables
from app.schemas import RunResults
from app.services.processor import process

FINISHED = ("completed", "failed", "timeout", "cancelled")


def reprocess(db, run):
    events = [event_out(e) for e in db.scalars(
        select(tables.Event).where(tables.Event.run_id == run.id).order_by(tables.Event.timestamp, tables.Event.id))]
    metrics = [metric_out(m) for m in db.scalars(
        select(tables.Metric).where(tables.Metric.run_id == run.id).order_by(tables.Metric.timestamp, tables.Metric.id))]
    if not metrics:
        return None
    raw = {
        "schema_version": "1.0", "run_id": None, "status": run.status, "outcome": None,
        "duration_s": run.scenario_snapshot["duration_s"],
        "events": [e for e in events if e["type"] != "recovery_detected"],
        "metrics": metrics, "summary": None, "insights": [], "raw": None,
    }
    out = process(raw, run.scenario_snapshot, run.topology_snapshot)
    results = RunResults.model_validate(out)

    db.execute(delete(tables.Event).where(tables.Event.run_id == run.id))
    db.execute(delete(tables.Metric).where(tables.Metric.run_id == run.id))
    db.add_all(tables.Event(run_id=run.id, timestamp=e.t, event_type=e.type, details=e.details)
               for e in results.events)
    db.add_all(tables.Metric(run_id=run.id, timestamp=m.t, kind=m.kind, latency=m.latency_ms,
                             throughput=m.throughput_mbps, packet_loss=m.packet_loss_pct)
               for m in results.metrics)
    old = run.summary or {}
    run.summary = {
        "outcome": results.outcome,
        "stats": results.summary.model_dump(mode="json") if results.summary else None,
        "insights": [i.model_dump(mode="json") for i in results.insights],
        "error": old.get("error"),
    }
    db.commit()
    return results


def main(argv):
    init_db()
    ids = {int(a) for a in argv[1:]}
    with SessionLocal() as db:
        runs = db.scalars(select(tables.Run).where(tables.Run.status.in_(FINISHED)).order_by(tables.Run.id))
        for run in list(runs):
            if ids and run.id not in ids:
                continue
            res = reprocess(db, run)
            if res is None:
                print(f"run {run.id}: no measurements, skipped")
            else:
                rt = res.summary.recovery_time_s if res.summary else None
                print(f"run {run.id}: {res.outcome}, recovery {rt} s, {len(res.insights)} insights")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
