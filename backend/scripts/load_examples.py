"""Load the user-built example topologies (data/topologies/*/) into the API,
and optionally run their scenarios one after another.

    cd backend
    python -m scripts.load_examples            # create topologies + scenarios
    python -m scripts.load_examples --run      # ... and run each scenario, print results

Uses only the running API (default http://127.0.0.1:8000), so everything goes
through the same validation as the editor. Safe to repeat: existing topologies
and scenarios (same name) are reused.
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "data" / "topologies"


def call(api, method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(api + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def problems(body):
    d = (body or {}).get("detail", body)
    if isinstance(d, dict):
        return "; ".join(p["message"] for p in d.get("problems", [])) or d.get("message", "")
    return str(d)


def ensure_topology(api, topo):
    _, existing = call(api, "GET", "/topologies")
    for t in existing:
        if t["name"] == topo["name"]:
            return t["id"], "exists"
    status, body = call(api, "POST", "/topologies", topo)
    if status != 201:
        raise SystemExit(f"topology {topo['name']}: {status} {problems(body)}")
    return body["id"], "created"


def ensure_scenario(api, tid, scen):
    _, existing = call(api, "GET", f"/topologies/{tid}/scenarios")
    for s in existing:
        if s["name"] == scen["name"]:
            return s["id"], "exists", []
    status, body = call(api, "POST", f"/topologies/{tid}/scenarios", scen)
    if status != 201:
        raise SystemExit(f"scenario {scen['name']}: {status} {problems(body)}")
    return body["id"], "created", body.get("warnings", [])


def run_and_wait(api, sid, duration):
    status, body = call(api, "POST", f"/scenarios/{sid}/runs")
    while status == 409:  # another run in progress
        time.sleep(5)
        status, body = call(api, "POST", f"/scenarios/{sid}/runs")
    if status != 202:
        return None, f"could not start: {status} {problems(body)}"
    rid = body["run_id"]
    deadline = time.time() + duration + 120
    while time.time() < deadline:
        time.sleep(2)
        _, st = call(api, "GET", f"/runs/{rid}/status")
        if st["status"] not in ("pending", "running"):
            return rid, st
    return rid, {"status": "still running", "outcome": None, "summary": None, "error": None}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--run", action="store_true", help="run every scenario and print the results")
    a = ap.parse_args(argv)

    try:
        call(a.api, "GET", "/health")
    except urllib.error.URLError:
        print(f"Cannot reach the API at {a.api}. Start uvicorn first.")
        return 1

    todo = []
    for d in sorted(p for p in EXAMPLES.iterdir() if (p / "topology.json").exists()):
        topo = json.loads((d / "topology.json").read_text())
        tid, how = ensure_topology(a.api, topo)
        print(f"topology {tid:>3} {topo['name']:<16} {how}")
        for f in sorted(d.glob("scenario_*.json")):
            scen = json.loads(f.read_text())
            sid, how, warnings = ensure_scenario(a.api, tid, scen)
            print(f"  scenario {sid:>3} {scen['name']:<36} {how}")
            for w in warnings:
                print(f"    warning: {w}")
            todo.append((sid, scen))

    if not a.run:
        return 0
    print("\nrunning (one at a time, about 40 s each):")
    for sid, scen in todo:
        rid, st = run_and_wait(a.api, sid, scen["duration_s"])
        if rid is None:
            print(f"  scenario {sid}: {st}")
            continue
        s = st.get("summary") or {}
        print(f"  run {rid:>3} {scen['name']:<36} {st['status']:<9} {st.get('outcome') or '-':<14} "
              f"recovery {s.get('recovery_time_s')} s, throughput back {s.get('throughput_recovery_time_s')} s, "
              f"lost {s.get('pings_lost')}/{s.get('pings_sent')}, baseline {s.get('baseline_throughput_mbps')} Mbps, "
              f"avg {s.get('avg_throughput_mbps')} Mbps" + (f"  ERROR: {st['error']}" if st.get("error") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
