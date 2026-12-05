"""Delete chosen runs (e.g. failed test runs before a demo).

    cd backend
    python -m scripts.delete_runs 2 8 9          # shows them, asks before deleting
    python -m scripts.delete_runs --failed       # every run that did not complete

Removes the run, its events and metrics from the database and its folder
data/runs/run-<id>/. Topologies and scenarios are kept. Cannot be undone.
Safe while the backend is running, but not while a run is in progress.
"""

import argparse
import shutil
import sys

from sqlalchemy import delete, select

from app.core import config
from app.database.session import SessionLocal
from app.models import tables

ACTIVE = ("pending", "running")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*", type=int, help="run ids to delete")
    ap.add_argument("--failed", action="store_true", help="select every run whose status is not 'completed'")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    a = ap.parse_args(argv)
    if not a.runs and not a.failed:
        ap.error("give run ids, or --failed")

    with SessionLocal() as db:
        q = select(tables.Run).order_by(tables.Run.id)
        runs = [r for r in db.scalars(q)
                if r.id in a.runs or (a.failed and r.status != "completed")]
        missing = sorted(set(a.runs) - {r.id for r in runs})
        if missing:
            print(f"not found: {missing}")
        busy = [r.id for r in runs if r.status in ACTIVE]
        if busy:
            print(f"refusing: runs {busy} are still {'/'.join(ACTIVE)}")
            return 1
        if not runs:
            print("nothing to delete")
            return 0

        names = {s.id: s.name for s in db.scalars(select(tables.Scenario))}
        print("These runs will be deleted:")
        for r in runs:
            s = r.summary or {}
            print(f"  run {r.id:>3}  {r.status:<9} {str(s.get('outcome') or '-'):<14} {names.get(r.scenario_id, '?')}")
        if not a.yes and input("Type 'yes' to delete them: ").strip().lower() != "yes":
            print("cancelled, nothing deleted")
            return 0

        ids = [r.id for r in runs]
        db.execute(delete(tables.Event).where(tables.Event.run_id.in_(ids)))
        db.execute(delete(tables.Metric).where(tables.Metric.run_id.in_(ids)))
        db.execute(delete(tables.Run).where(tables.Run.id.in_(ids)))
        db.commit()
    for rid in ids:
        shutil.rmtree(config.RUNS_DIR / f"run-{rid}", ignore_errors=True)
    print(f"deleted {len(ids)} run(s): {ids}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
