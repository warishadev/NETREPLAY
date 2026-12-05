"""Save chosen runs into the repo (data/demo_runs/) as the demo-day backup.

    cd backend
    python -m scripts.export_demo_runs 17 20 22     # needs the API running

Each file is the full run (GET /runs/{id}/export.json shape: snapshots,
events, metrics, summary, insights). Commit the folder. On any machine,
`python -m scripts.import_demo_runs` loads them without Mininet.
"""

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data" / "demo_runs"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "run"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=int)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    for rid in a.runs:
        with urllib.request.urlopen(f"{a.api}/runs/{rid}/export.json", timeout=30) as r:
            run = json.loads(r.read())
        if run["status"] != "completed" or not run["metrics"]:
            print(f"run {rid}: skipped ({run['status']}, {len(run['metrics'])} metric rows)")
            continue
        name = f"{slug(run['scenario_name'] or 'run')}--run{rid}.json"
        (OUT / name).write_text(json.dumps(run, indent=1))
        print(f"run {rid}: {run['scenario_name']} ({run['outcome']}) -> data/demo_runs/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
