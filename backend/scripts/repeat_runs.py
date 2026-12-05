"""Run scenarios several times through the API and summarise the variability.

    cd backend
    python -m scripts.repeat_runs 1 2 3 --times 3            # demo scenarios, 3 runs each
    python -m scripts.repeat_runs 1 --times 5 --write         # also save docs/demo-variability.md

Runs go one at a time (about 40 s each) through the running API, so they are
saved like any other run and show up in the app.
"""

import argparse
import statistics
import sys
from datetime import date
from pathlib import Path

from scripts.load_examples import call, run_and_wait

ROOT = Path(__file__).resolve().parents[2]
KEYS = [("recovery_time_s", "Recovery (s)"), ("throughput_recovery_time_s", "Throughput back (s)"),
        ("pings_lost", "Pings lost"), ("avg_latency_ms", "Avg latency (ms)"),
        ("avg_throughput_mbps", "Avg throughput (Mbps)")]


def spread(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return "—"
    if len(vals) == 1:
        return f"{vals[0]:g}"
    sd = statistics.stdev(vals)
    return f"{statistics.mean(vals):.2f} ± {sd:.2f} (min {min(vals):g}, max {max(vals):g})"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("scenarios", nargs="+", type=int, help="scenario ids")
    ap.add_argument("--times", type=int, default=3)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--write", action="store_true", help="save docs/demo-variability.md")
    a = ap.parse_args(argv)

    report = [f"# Demo scenario variability ({date.today().isoformat()})", "",
              f"Each scenario run {a.times} times through the API on the VM. Values: mean ± standard deviation.", ""]
    for sid in a.scenarios:
        status, scen = call(a.api, "GET", f"/scenarios/{sid}")
        if status != 200:
            print(f"scenario {sid}: not found")
            continue
        name, duration = scen["name"], scen["scenario_json"]["duration_s"]
        print(f"\nscenario {sid}: {name}")
        rows = []
        for i in range(a.times):
            rid, st = run_and_wait(a.api, sid, duration)
            if not isinstance(st, dict):  # could not start: st is a message
                st = {"status": f"not started ({st})", "outcome": None, "summary": None}
            s = st.get("summary") or {}
            rows.append((rid, st.get("status"), st.get("outcome"), s))
            print(f"  {i + 1}/{a.times} run {rid}: {rows[-1][1]} {rows[-1][2]} "
                  + ", ".join(f"{label} {s.get(k)}" for k, label in KEYS))
        outcomes = [r[2] for r in rows]
        counts = {o: outcomes.count(o) for o in dict.fromkeys(outcomes)}
        print("  summary: " + ", ".join(f"{o}: {n}" for o, n in counts.items()))
        for k, label in KEYS:
            print(f"    {label:<22} {spread([r[3].get(k) for r in rows])}")

        report += [f"## Scenario {sid}: {name}", "",
                   f"Runs: {', '.join(str(r[0]) for r in rows)} · outcomes: "
                   + ", ".join(f"{o} ×{n}" for o, n in counts.items()), "",
                   "| Measure | Value |", "|---|---|"]
        report += [f"| {label} | {spread([r[3].get(k) for r in rows])} |" for k, label in KEYS]
        report.append("")

    if a.write:
        out = ROOT / "docs" / "demo-variability.md"
        out.write_text("\n".join(report) + "\n")
        print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
