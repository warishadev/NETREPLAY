"""Check a running NETREPLAY API end to end (regression test before a demo).

    cd backend
    python -m scripts.smoke_test            # read-only checks, ~2 s
    python -m scripts.smoke_test --run      # plus one real run of scenario 1 (~40 s)

Prints PASS/FAIL per check and exits non-zero if anything failed.
"""

import argparse
import json
import sys
from pathlib import Path

from scripts.load_examples import call, run_and_wait

ROOT = Path(__file__).resolve().parents[2]
results = []


def check(name, ok, detail=""):
    ok = bool(ok)
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--run", action="store_true", help="also start one real run of scenario 1")
    a = ap.parse_args(argv)
    api = a.api

    try:
        st, h = call(api, "GET", "/health")
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] API reachable — {exc}. Start uvicorn first.")
        return 1
    check("health", st == 200 and h.get("status") == "ok", f"runner mode: {h.get('runner')}")

    st, topos = call(api, "GET", "/topologies")
    check("list topologies", st == 200 and len(topos) >= 1, f"{len(topos)} topologies")
    demo = next((t for t in topos if t["name"] == "demo-9node"), None)
    check("demo topology present", demo is not None)
    if demo:
        st, scens = call(api, "GET", f"/topologies/{demo['id']}/scenarios")
        check("demo scenarios", st == 200 and len(scens) >= 1, ", ".join(s["name"] for s in scens))
        st, v = call(api, "POST", "/topologies/validate", demo["topology_json"])
        check("validate demo topology", st == 200 and v["valid"])
        one_way = json.loads((ROOT / "data/samples/demo_scenario_one_way_backup.json").read_text())
        st, v = call(api, "POST", f"/topologies/{demo['id']}/scenarios/validate", one_way)
        check("one-way backup gets warnings", st == 200 and v["valid"] and len(v["warnings"]) == 2)
        bad = dict(demo["topology_json"], nodes=[dict(demo["topology_json"]["nodes"][0], id="h1;rm")]
                   + demo["topology_json"]["nodes"][1:])
        st, v = call(api, "POST", "/topologies/validate", bad)
        check("hostile node name rejected", st == 200 and not v["valid"])

    st, runs = call(api, "GET", "/runs")
    done = [r for r in runs if r["status"] == "completed"] if st == 200 else []
    check("list runs", st == 200, f"{len(runs)} runs, {len(done)} completed")
    outcomes = {r["outcome"] for r in done}
    check("runs with both outcomes exist", {"recovered", "not_recovered"} <= outcomes,
          f"outcomes: {sorted(o for o in outcomes if o)}")
    if done:
        rid = done[0]["run_id"]
        st, full = call(api, "GET", f"/runs/{rid}")
        check(f"run {rid} detail", st == 200 and full["events"] and full["metrics"] and full["insights"],
              f"{len(full['events'])} events, {len(full['metrics'])} metrics, {len(full['insights'])} insights")
        st, _ = call(api, "GET", f"/runs/{rid}/events")
        check("events endpoint", st == 200)
        st, iv = call(api, "GET", f"/runs/{rid}/metrics?kind=interval")
        check("metrics endpoint (interval)", st == 200 and all(m["kind"] == "interval" for m in iv))
        for path in (f"/runs/{rid}/export.json", f"/runs/{rid}/metrics.csv", f"/runs/{rid}/events.csv"):
            import urllib.request
            with urllib.request.urlopen(api + path, timeout=30) as r:
                check(f"download {path.split('/')[-1]}", r.status == 200 and "attachment" in r.headers.get("Content-Disposition", ""))
    if len(done) >= 2:
        a_id, b_id = done[0]["run_id"], done[1]["run_id"]
        st, c = call(api, "GET", f"/compare?a={a_id}&b={b_id}")
        check(f"compare {a_id} vs {b_id}", st == 200 and len(c["metrics"]) == 9 and c["notes"], c["notes"][0] if st == 200 else "")
    st, e = call(api, "GET", "/runs/999999")
    check("unknown run gives 404", st == 404)

    if a.run and demo:
        print("starting one real run of the first demo scenario (about 40 s)…")
        rid, s = run_and_wait(api, scens[0]["id"], scens[0]["scenario_json"]["duration_s"])
        ok = isinstance(s, dict) and s.get("status") == "completed" and s.get("outcome") == "recovered"
        rec = (s.get("summary") or {}).get("recovery_time_s") if isinstance(s, dict) else None
        check(f"real run {rid}", ok, f"{s.get('status') if isinstance(s, dict) else s}, recovery {rec} s")

    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
