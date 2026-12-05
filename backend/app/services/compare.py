"""Compare two saved runs (pure functions; the API wraps them).

Configurations come from each run's own snapshots, so a comparison stays
correct even if the topology or scenario was edited after the run.

Output:
  same_topology / same_scenario   identical snapshots (ignoring name/description)
  differences.topology/.scenario  readable list of what changed: {item, a, b}
  metrics                         side by side, with which run did better
  notes                           short plain-language observations
  intervals                       1 s rows of both runs, for overlay charts
"""

METRICS = [
    # key, label, unit, lower is better?
    ("recovery_time_s", "Recovery time", "s", True),
    ("throughput_recovery_time_s", "Throughput back to 80%", "s", True),
    ("route_switch_delay_s", "Route switch delay", "s", True),
    ("pings_lost", "Pings lost", "", True),
    ("packet_loss_pct", "Packet loss", "%", True),
    ("avg_latency_ms", "Average latency", "ms", True),
    ("max_latency_ms", "Max latency", "ms", True),
    ("baseline_throughput_mbps", "Baseline throughput", "Mbps", False),
    ("avg_throughput_mbps", "Average throughput", "Mbps", False),
]
IGNORED_KEYS = {"name", "description", "schema_version", "label"}
TOLERANCE = 0.05  # differences below 5% (or tiny absolute ones) count as "about the same"


# ---- configuration differences ---------------------------------------------

def _keyed(items, key):
    return {i[key]: i for i in items}


def _diff_dicts(prefix, a, b, out):
    for k in sorted(set(a) | set(b)):
        if k in IGNORED_KEYS:
            continue
        va, vb = a.get(k), b.get(k)
        if va == vb:
            continue
        if isinstance(va, dict) and isinstance(vb, dict):
            _diff_dicts(f"{prefix} · {k}", va, vb, out)
        else:
            out.append({"item": f"{prefix} · {k}", "a": _show(va), "b": _show(vb)})


def _show(v):
    if v is None:
        return "—"
    if isinstance(v, list):
        if v and isinstance(v[0], dict) and "router" in v[0]:
            return "; ".join(f"{r['router']}: {r['destination']} via {r['next_hop']}" for r in v)
        return ", ".join(_show(x) for x in v)
    if isinstance(v, dict):
        return ", ".join(f"{k}={_show(x)}" for k, x in v.items())
    return v


def topology_differences(ta, tb):
    out = []
    na, nb = _keyed(ta["nodes"], "id"), _keyed(tb["nodes"], "id")
    for nid in sorted(set(na) | set(nb)):
        a, b = na.get(nid), nb.get(nid)
        if a is None or b is None:
            n = a or b
            out.append({"item": f"node {nid}", "a": n["type"] if a else "—", "b": n["type"] if b else "—"})
            continue
        if a["type"] != b["type"]:
            out.append({"item": f"node {nid} · type", "a": a["type"], "b": b["type"]})
        ia, ib = _keyed(a.get("interfaces", []), "name"), _keyed(b.get("interfaces", []), "name")
        for name in sorted(set(ia) | set(ib)):
            va, vb = ia.get(name, {}).get("ip"), ib.get(name, {}).get("ip")
            if va != vb:
                out.append({"item": f"node {nid} · {name}", "a": va or "—", "b": vb or "—"})
        if a.get("default_gateway") != b.get("default_gateway"):
            out.append({"item": f"node {nid} · gateway", "a": a.get("default_gateway") or "—",
                        "b": b.get("default_gateway") or "—"})
        ra, rb = _keyed(a.get("routes", []), "destination"), _keyed(b.get("routes", []), "destination")
        for dest in sorted(set(ra) | set(rb)):
            va, vb = ra.get(dest, {}).get("next_hop"), rb.get(dest, {}).get("next_hop")
            if va != vb:
                out.append({"item": f"node {nid} · route to {dest}", "a": f"via {va}" if va else "—",
                            "b": f"via {vb}" if vb else "—"})
    la, lb = _keyed(ta["links"], "id"), _keyed(tb["links"], "id")
    for lid in sorted(set(la) | set(lb)):
        a, b = la.get(lid), lb.get(lid)
        if a is None or b is None:
            l = a or b
            desc = f"{l['node_a']}–{l['node_b']}"
            out.append({"item": f"link {lid}", "a": desc if a else "—", "b": desc if b else "—"})
            continue
        for k in ("node_a", "node_b", "intf_a", "intf_b", "bandwidth_mbps", "delay_ms", "loss_pct"):
            if a.get(k) != b.get(k):
                out.append({"item": f"link {lid} · {k}", "a": _show(a.get(k)), "b": _show(b.get(k))})
    return out


def scenario_differences(sa, sb):
    out = []
    _diff_dicts("scenario", sa, sb, out)
    for d in out:
        d["item"] = d["item"].removeprefix("scenario · ")
    return out


def _same(a, b):
    strip = lambda d: {k: v for k, v in d.items() if k not in IGNORED_KEYS}  # noqa: E731
    return strip(a) == strip(b)


# ---- metrics ---------------------------------------------------------------

def _close(a, b):
    return abs(a - b) <= max(TOLERANCE * max(abs(a), abs(b)), 0.01)


def metric_rows(sa, sb):
    rows = []
    for key, label, unit, lower in METRICS:
        a, b = (sa or {}).get(key), (sb or {}).get(key)
        better = None
        if a is not None and b is not None and not _close(a, b):
            better = "a" if (a < b) == lower else "b"
        elif a is not None and b is None and key.endswith("recovery_time_s"):
            better = "a"  # recovered vs never recovered
        elif b is not None and a is None and key.endswith("recovery_time_s"):
            better = "b"
        rows.append({"key": key, "label": label, "unit": unit, "a": a, "b": b,
                     "delta": None if a is None or b is None else round(b - a, 3), "better": better})
    return rows


def notes(ra, rb, rows, same_topology, same_scenario):
    """A few deterministic sentences about the comparison."""
    A, B = f"run {ra['run_id']}", f"run {rb['run_id']}"
    out = []
    if same_topology and same_scenario:
        out.append("Same topology and same scenario: differences come from run-to-run variation.")
    elif same_topology:
        out.append("Same topology, different scenario settings (see the scenario differences).")
    elif same_scenario:
        out.append("Same scenario settings on different topologies.")
    else:
        out.append("Different topologies and different scenarios.")

    oa, ob = ra.get("outcome"), rb.get("outcome")
    if oa != ob:
        out.append(f"Outcomes differ: {A} {_outcome(oa)}, {B} {_outcome(ob)}.")
    by = {r["key"]: r for r in rows}
    rec = by["recovery_time_s"]
    if rec["a"] is not None and rec["b"] is not None:
        if rec["better"] is None:
            out.append(f"Both recovered in about the same time ({rec['a']:.2f} s and {rec['b']:.2f} s).")
        else:
            fast, slow = (A, B) if rec["better"] == "a" else (B, A)
            out.append(f"{fast} recovered {abs(rec['delta']):.2f} s faster than {slow}.")
    tp = by["throughput_recovery_time_s"]
    for run, v, base in ((A, tp["a"], by["baseline_throughput_mbps"]["a"]),
                         (B, tp["b"], by["baseline_throughput_mbps"]["b"])):
        o = oa if run == A else ob
        if o == "recovered" and v is None and base:
            out.append(f"In {run}, throughput never got back to 80% of its {base:.1f} Mbps baseline: "
                       "the backup path has less capacity.")
    sd = ra.get("scenario_snapshot") or {}, rb.get("scenario_snapshot") or {}
    fa, fb = sd[0].get("failover_delay_s"), sd[1].get("failover_delay_s")
    if fa is not None and fb is not None and fa != fb:
        out.append(f"Failover delay: {fa:g} s in {A} vs {fb:g} s in {B}; with static routes the outage "
                   "lasts at least this long.")
    return out


def _outcome(o):
    return {"recovered": "recovered", "not_recovered": "did not recover",
            "incomplete": "was incomplete"}.get(o, "has no result")


# ---- entry point -----------------------------------------------------------

def run_header(r):
    return {
        "run_id": r["run_id"], "scenario_id": r.get("scenario_id"), "scenario_name": r.get("scenario_name"),
        "topology_name": (r.get("topology_snapshot") or {}).get("name"), "status": r["status"],
        "outcome": r.get("outcome"), "duration_s": r.get("duration_s"), "started_at": r.get("started_at"),
        "summary": r.get("summary"),
    }


def compare(ra, rb):
    """ra/rb: full run dicts (the GET /runs/{id} shape)."""
    ta, tb = ra.get("topology_snapshot") or {}, rb.get("topology_snapshot") or {}
    sa, sb = ra.get("scenario_snapshot") or {}, rb.get("scenario_snapshot") or {}
    same_topology = bool(ta) and _same(ta, tb)
    same_scenario = bool(sa) and _same(sa, sb)
    rows = metric_rows(ra.get("summary"), rb.get("summary"))
    return {
        "runs": [run_header(ra), run_header(rb)],
        "same_topology": same_topology,
        "same_scenario": same_scenario,
        "same_scenario_id": ra.get("scenario_id") == rb.get("scenario_id"),
        "differences": {
            "topology": [] if same_topology else topology_differences(ta, tb) if ta and tb else [],
            "scenario": [] if same_scenario else scenario_differences(sa, sb),
        },
        "metrics": rows,
        "notes": notes(ra, rb, rows, same_topology, same_scenario),
        "intervals": {
            "a": [m for m in ra.get("metrics", []) if m["kind"] == "interval"],
            "b": [m for m in rb.get("metrics", []) if m["kind"] == "interval"],
        },
    }
