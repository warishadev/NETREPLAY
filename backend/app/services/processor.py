"""Metrics processor: turns the runner's raw measurements into results.

Input: a results dict from simulation/runner.py (events, ping rows, interval
rows with throughput only). Output: the same dict with
  - interval rows completed (loss % and mean RTT of the pings in each second)
  - a recovery_detected event (when recovery happened)
  - summary, outcome
  - insights (app.services.insights), when a topology is given or not

Definitions (fixed in the project plan, see docs/schemas.md):
  reference time   link_down (link_failure) or first route_switch (route_change)
  recovery         first successful ping after the reference time that is
                   followed by 2 s with no lost ping; timestamped at that ping
  recovery_time_s  recovery_detected - reference time
  baseline         mean throughput of intervals starting at or after 2 s
                   (warm-up) and ending at or before the reference time
  throughput recovery  start of the first two consecutive intervals at
                   >= 80% of baseline, minus the reference time
"""

from statistics import mean

from app.services.insights import generate as generate_insights

WARMUP_S = 2.0
CONFIRM_S = 2.0
THROUGHPUT_FRACTION = 0.8
MIN_BASELINE_INTERVALS = 2
MIN_PING_COVERAGE = 0.5  # fewer pings than this share of expected -> incomplete


def _r(x, digits=3):
    return None if x is None else round(x, digits)


def reference_time(events):
    """When the disturbance started, or None."""
    for kind in ("link_down", "route_switch"):
        ts = [e["t"] for e in events if e["type"] == kind]
        if ts:
            return min(ts)
    return None


def fill_intervals(metrics):
    """Add loss % and mean RTT of the pings in (t-1, t] to every interval row."""
    pings = [m for m in metrics if m["kind"] == "ping"]
    for row in metrics:
        if row["kind"] != "interval":
            continue
        window = [p for p in pings if row["t"] - 1.0 < p["t"] <= row["t"]]
        if not window:
            continue
        ok = [p["latency_ms"] for p in window if p["latency_ms"] is not None]
        row["packet_loss_pct"] = round(100.0 * (len(window) - len(ok)) / len(window), 1)
        row["latency_ms"] = round(mean(ok), 2) if ok else None
    return metrics


def find_recovery(pings, ref_t, run_end_t):
    """t of the first successful ping after ref_t followed by CONFIRM_S without loss."""
    after = [p for p in pings if p["t"] > ref_t]
    for i, p in enumerate(after):
        if p["latency_ms"] is None:
            continue
        window_end = p["t"] + CONFIRM_S
        if window_end > run_end_t:
            return None  # not enough run left to confirm
        window = [q for q in after[i + 1:] if q["t"] <= window_end]
        if window and all(q["latency_ms"] is not None for q in window):
            return p["t"]
    return None


def baseline_throughput(intervals, ref_t):
    vals = [m["throughput_mbps"] for m in intervals
            if m["t"] - 1.0 >= WARMUP_S - 0.05 and m["t"] <= ref_t + 0.05
            and m["throughput_mbps"] is not None]
    return (mean(vals), len(vals)) if vals else (None, 0)


def throughput_recovery(intervals, ref_t, baseline):
    if baseline is None or baseline <= 0:
        return None
    target = THROUGHPUT_FRACTION * baseline
    after = [m for m in intervals if m["t"] - 1.0 >= ref_t - 0.5]
    for a, b in zip(after, after[1:]):
        if (a["throughput_mbps"] or 0) >= target and (b["throughput_mbps"] or 0) >= target:
            return max(0.0, (a["t"] - 1.0) - ref_t)
    return None


def process(results, scenario, topology=None):
    """Return a new results dict with intervals, recovery, summary and outcome."""
    out = dict(results)
    metrics = fill_intervals([dict(m) for m in results["metrics"]])
    events = [dict(e) for e in results["events"] if e["type"] != "recovery_detected"]
    pings = [m for m in metrics if m["kind"] == "ping"]
    intervals = [m for m in metrics if m["kind"] == "interval"]

    duration = results["duration_s"]
    interval_s = scenario["traffic"]["ping"].get("interval_s", 0.2)
    ref_t = reference_time(events)
    run_end = max([e["t"] for e in events if e["type"] == "run_end"], default=duration)

    received = [p["latency_ms"] for p in pings if p["latency_ms"] is not None]
    lost = len(pings) - len(received)
    tputs = [m["throughput_mbps"] for m in intervals if m["throughput_mbps"] is not None]

    summary = {
        "avg_latency_ms": _r(mean(received), 2) if received else None,
        "max_latency_ms": _r(max(received), 2) if received else None,
        "avg_throughput_mbps": _r(mean(tputs), 2) if tputs else None,
        "packet_loss_pct": _r(100.0 * lost / len(pings), 2) if pings else None,
        "pings_sent": len(pings),
        "pings_lost": lost,
        "baseline_throughput_mbps": None,
        "route_switch_delay_s": None,
        "recovery_time_s": None,
        "throughput_recovery_time_s": None,
    }

    expected_pings = duration / interval_s
    incomplete = (
        results["status"] != "completed"
        or ref_t is None
        or len(pings) < MIN_PING_COVERAGE * expected_pings
    )

    if ref_t is not None:
        switches = [e["t"] for e in events if e["type"] == "route_switch"]
        if scenario.get("type") == "link_failure" and switches:
            summary["route_switch_delay_s"] = _r(min(switches) - ref_t)
        base, n_base = baseline_throughput(intervals, ref_t)
        if n_base >= MIN_BASELINE_INTERVALS:
            summary["baseline_throughput_mbps"] = _r(base, 2)
            tr = throughput_recovery(intervals, ref_t, base)
            summary["throughput_recovery_time_s"] = _r(tr)
        elif not incomplete:
            incomplete = True  # no reliable baseline

    if incomplete:
        outcome = "incomplete"
    else:
        rec_t = find_recovery(pings, ref_t, run_end)
        if rec_t is None:
            outcome = "not_recovered"
        else:
            outcome = "recovered"
            summary["recovery_time_s"] = _r(rec_t - ref_t)
            events.append({"t": rec_t, "type": "recovery_detected",
                           "details": {"confirmed_until": _r(rec_t + CONFIRM_S)}})
            events.sort(key=lambda e: e["t"])

    out.update(events=events, metrics=metrics, summary=summary, outcome=outcome)
    out["insights"] = generate_insights(out, scenario, topology)
    return out
