"""Compare two saved runs: GET /compare?a=<run id>&b=<run id>."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.runs import load_full_run
from app.core.access import Access, get_access
from app.database.session import get_db
from app.services.compare import compare
from app.services.export import compare_csv

router = APIRouter(tags=["compare"])

FINISHED = ("completed", "failed", "timeout", "cancelled")


def _compare(db, a: int, b: int, access: Access) -> dict:
    if a == b:
        raise HTTPException(422, "choose two different runs")
    ra, rb = load_full_run(db, a, access), load_full_run(db, b, access)
    for r in (ra, rb):
        if r["status"] not in FINISHED:
            raise HTTPException(409, f"run {r['run_id']} is still {r['status']}")
    return compare(ra, rb)


@router.get("/compare")
def compare_runs(a: int = Query(..., description="first run id"),
                 b: int = Query(..., description="second run id"), db=Depends(get_db),
                 access: Access = Depends(get_access)):
    """Configurations (from each run's snapshots), differences, same-topology and
    same-scenario flags, metrics side by side, notes, and both runs' 1 s intervals."""
    return _compare(db, a, b, access)


@router.get("/compare.csv")
def compare_runs_csv(a: int = Query(...), b: int = Query(...), db=Depends(get_db),
                     access: Access = Depends(get_access)):
    return Response(compare_csv(_compare(db, a, b, access)), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="netreplay-compare-{a}-{b}.csv"'})
