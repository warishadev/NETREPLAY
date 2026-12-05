"""Build results.json from a run folder (standard library only).

Shared by runner.py (normal end of a run) and the backend (rebuilding the
results when the runner did not shut down cleanly). Everything needed is
written to the run folder while the run is going:
    start.json     t0 (wall clock) and when ping/iperf3 started
    events.jsonl   one event per line, written the moment it happens
    ping.txt       raw ping output        iperf.txt   raw iperf3 output
"""

import json
from pathlib import Path

from parsers import iperf_error, parse_iperf, parse_ping

PING_INTERVAL_S = 0.2


def build_results(scen, status, events, t0_wall, iperf_offset, raw_ping, raw_iperf):
    """Return (results dict, metric row counts, iperf error or None)."""
    duration = scen["duration_s"]
    limit = duration + 1.0
    metrics = []
    if t0_wall is not None:
        interval = scen["traffic"]["ping"].get("interval_s", PING_INTERVAL_S)
        for r in parse_ping(raw_ping, t0_wall, interval):
            if r["t"] <= limit:
                lost = r["rtt_ms"] is None
                metrics.append({"t": r["t"], "kind": "ping", "latency_ms": r["rtt_ms"],
                                "throughput_mbps": None, "packet_loss_pct": 100.0 if lost else 0.0})
        for r in parse_iperf(raw_iperf, iperf_offset):
            if r["t"] <= limit:
                metrics.append({"t": r["t"], "kind": "interval", "latency_ms": None,
                                "throughput_mbps": r["mbps"], "packet_loss_pct": None})
    metrics.sort(key=lambda m: (m["t"], m["kind"] == "interval"))

    events = sorted((dict(e) for e in events), key=lambda e: e["t"])
    for e in events:
        e["t"] = max(0.0, min(e["t"], limit))
    results = {
        "schema_version": "1.0", "run_id": None, "status": status, "outcome": None,
        "duration_s": duration, "events": events, "metrics": metrics, "summary": None,
        "insights": [], "raw": {"ping": raw_ping, "iperf": raw_iperf},
    }
    counts = {"ping_rows": sum(m["kind"] == "ping" for m in metrics),
              "interval_rows": sum(m["kind"] == "interval" for m in metrics)}
    return results, counts, iperf_error(raw_iperf)


def read_events(workdir):
    path = Path(workdir) / "events.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # a line cut off mid-write
    return out


def traffic_finished(raw_ping, scen):
    """True when ping got through its whole schedule (its summary line exists)."""
    return "packets transmitted" in raw_ping


def rebuild_from_workdir(workdir, scen):
    """Results from the files a stuck/killed runner left behind, or None.

    Status is "completed" when the traffic phase finished (the measurements
    are complete; only the shutdown failed), otherwise "timeout".
    """
    wd = Path(workdir)
    start = wd / "start.json"
    if not start.exists():
        return None
    s = json.loads(start.read_text())
    raw_ping = (wd / "ping.txt").read_text() if (wd / "ping.txt").exists() else ""
    raw_iperf = (wd / "iperf.txt").read_text() if (wd / "iperf.txt").exists() else ""
    events = read_events(wd)
    finished = traffic_finished(raw_ping, scen)
    if finished and not any(e["type"] == "run_end" for e in events):
        events.append({"t": scen["duration_s"], "type": "run_end",
                       "details": {"note": "added when rebuilding: the runner did not shut down cleanly"}})
    results, _, _ = build_results(scen, "completed" if finished else "timeout", events,
                                  s["t0_wall"], s.get("iperf_offset_s", 0.0), raw_ping, raw_iperf)
    return results
