"""Run the metrics processor on a run folder and print the result.

For checking runs made by hand with simulation/runner.py (no API needed):
    cd backend && python -m scripts.process_run ../data/runs/manual-rc

Reads results.json + scenario (scenario.json in the folder, or --scenario),
prints outcome, summary, events and insights; --write saves processed.json next to it.
"""

import argparse
import json
import sys
from pathlib import Path

from app.schemas import RunResults
from app.services.processor import process


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("--scenario", help="scenario JSON (default: <workdir>/scenario.json)")
    ap.add_argument("--topology", help="topology JSON for richer insights (default: <workdir>/topology.json if present)")
    ap.add_argument("--write", action="store_true", help="save <workdir>/processed.json")
    a = ap.parse_args(argv)

    wd = Path(a.workdir)
    scen_path = Path(a.scenario) if a.scenario else wd / "scenario.json"
    if not scen_path.exists():
        print(f"no scenario file: {scen_path} (pass --scenario)")
        return 2
    topo_path = Path(a.topology) if a.topology else wd / "topology.json"
    topology = json.loads(topo_path.read_text()) if topo_path.exists() else None
    out = process(json.loads((wd / "results.json").read_text()), json.loads(scen_path.read_text()), topology)
    RunResults.model_validate(out)

    print("status: ", out["status"])
    print("outcome:", out["outcome"])
    for k, v in out["summary"].items():
        print(f"  {k:<27} {v}")
    print("events:")
    for e in out["events"]:
        print(f"  {e['t']:7.3f}  {e['type']:<18} {json.dumps(e['details']) if e['details'] else ''}")
    print("insights:")
    for i in out["insights"]:
        print(f"  {i['t']:7.3f}  [{i['kind']}] {i['text']}")
    if a.write:
        (wd / "processed.json").write_text(json.dumps(out, indent=1))
        print("wrote", wd / "processed.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
