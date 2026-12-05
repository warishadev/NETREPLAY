"""Learning insights: plain-language explanations of a processed run.

Deterministic rules only (no free text from anywhere else), so an
explanation can never contradict the measurements:
  - outcome "incomplete"     -> one neutral message, nothing else
  - outcome "not_recovered"  -> never a success message
  - outcome "recovered"      -> never a failure-to-recover message
RunResults validation enforces the same rules.

Each insight: {t, kind, text, concept}. `concept` links to a concept card:
static_route, failover_delay, packet_loss, throughput_drop.
"""

from ipaddress import IPv4Interface


def _f(x, digits=1):
    return f"{x:.{digits}f}"


def _host_net(topology, host_id):
    if not topology:
        return None
    for n in topology["nodes"]:
        if n["id"] == host_id and n.get("interfaces"):
            return str(IPv4Interface(n["interfaces"][0]["ip"]).network)
    return None


def _mean_rtt(pings, t_from, t_to):
    vals = [p["latency_ms"] for p in pings if t_from < p["t"] <= t_to and p["latency_ms"] is not None]
    return sum(vals) / len(vals) if vals else None


def _routes_text(routes):
    return ", ".join(f"{r['router']} → {r['destination']} via {r['next_hop']}" for r in routes)


def missing_directions(scenario, topology):
    """Which traffic directions have no backup route (link_failure only)."""
    if scenario.get("type") != "link_failure" or not topology:
        return []
    src, dst = scenario["traffic"]["ping"]["src"], scenario["traffic"]["ping"]["dst"]
    covered = {r["destination"] for r in scenario["backup_routes"]}
    missing = []
    dst_net, src_net = _host_net(topology, dst), _host_net(topology, src)
    if dst_net and dst_net not in covered:
        missing.append(("forward", dst, dst_net))
    if src_net and src_net not in covered:
        missing.append(("return", src, src_net))
    return missing


def generate(results, scenario, topology=None):
    """Return the insight list for a processed results dict."""
    outcome = results["outcome"]
    duration = results["duration_s"]
    events = results["events"]
    s = results["summary"] or {}
    pings = [m for m in results["metrics"] if m["kind"] == "ping"]
    intervals = [m for m in results["metrics"] if m["kind"] == "interval"]
    src, dst = scenario["traffic"]["ping"]["src"], scenario["traffic"]["ping"]["dst"]
    end_t = min(max([e["t"] for e in events], default=duration), duration)

    if outcome == "incomplete" or outcome is None:
        return [{
            "t": end_t, "kind": "incomplete", "concept": None,
            "text": "This run did not produce enough measurements to explain what happened. "
                    "Run it again; if it keeps happening, check the run log.",
        }]

    out = []
    down = next((e for e in events if e["type"] == "link_down"), None)
    switches = [e for e in events if e["type"] == "route_switch"]
    rec = next((e for e in events if e["type"] == "recovery_detected"), None)
    ref_t = down["t"] if down else (switches[0]["t"] if switches else None)

    # 1. Baseline
    before = _mean_rtt(pings, 0, ref_t if ref_t is not None else duration)
    base = s.get("baseline_throughput_mbps")
    text = f"Baseline: {src} reaches {dst} over the normal path, set by static routes."
    details = []
    if before is not None:
        details.append(f"average round-trip time {_f(before)} ms")
    if base is not None:
        details.append(f"throughput {_f(base)} Mbps")
    if details:
        joined = ", ".join(details)
        text += " " + joined[0].upper() + joined[1:] + "."
    out.append({"t": 0.0, "kind": "baseline", "concept": "static_route", "text": text})

    # 2. The disturbance
    if down:
        link = down["details"].get("link", "?")
        out.append({
            "t": down["t"], "kind": "failure", "concept": "packet_loss",
            "text": f"t = {_f(down['t'])} s: link {link} was cut. The routers on that link remove the "
                    f"routes that used it, so packets to {dst} have nowhere to go and are dropped "
                    "(the router answers 'Destination Net Unreachable') until a backup route exists.",
        })
        drop = next((m for m in intervals if m["t"] > down["t"] and m["throughput_mbps"] is not None
                     and base and m["throughput_mbps"] < 0.2 * base), None)
        if drop:
            out.append({
                "t": drop["t"], "kind": "failure", "concept": "throughput_drop",
                "text": f"t = {_f(drop['t'])} s: throughput fell to {_f(drop['throughput_mbps'])} Mbps; "
                        "the TCP connection has no working path.",
            })

    # 3. Route switch(es) - one insight per moment
    if switches:
        first = switches[0]
        routes = [e["details"] for e in switches]
        if down:
            delay = first["t"] - down["t"]
            text = (f"t = {_f(first['t'])} s: after the {_f(delay)} s failover delay, backup routes were "
                    f"installed: {_routes_text(routes)}.")
            concept = "failover_delay"
        else:
            text = (f"t = {_f(first['t'])} s: planned route change, with no failure: "
                    f"{_routes_text(routes)}.")
            concept = "static_route"
        out.append({"t": first["t"], "kind": "route_switch", "concept": concept, "text": text})

    # 4. Outcome
    if outcome == "recovered" and rec:
        rt = s.get("recovery_time_s")
        after = _mean_rtt(pings, rec["t"] + 2.0, duration)
        text = (f"t = {_f(rec['t'])} s: the first ping got through and the next 2 s had no loss. "
                f"Connectivity recovered {_f(rt, 2)} s after the "
                f"{'failure' if down else 'change'}.")
        if before is not None and after is not None and after > before * 1.2:
            text += f" Round-trip time is now about {_f(after, 0)} ms (was {_f(before, 0)} ms): the new path is longer."
        out.append({"t": rec["t"], "kind": "recovery", "concept": "failover_delay" if down else None,
                    "text": text})

        tr = s.get("throughput_recovery_time_s")
        if down and tr is None and base:
            later = [m["throughput_mbps"] for m in intervals
                     if m["t"] > rec["t"] + 2.0 and m["throughput_mbps"] is not None]
            settled = sum(later) / len(later) if later else None
            if settled is not None and settled < 0.8 * base:
                out.append({
                    "t": min(rec["t"] + 3.0, duration), "kind": "recovery", "concept": "throughput_drop",
                    "text": f"After recovery, throughput settled at {_f(settled)} Mbps, "
                            f"{_f(100 * settled / base, 0)}% of the {_f(base)} Mbps before the failure: the "
                            "backup path has less capacity, so throughput never got back to 80% of normal.",
                })
        if down and tr is not None and rt is not None and tr - rt >= 1.5:
            t_tp = min(ref_t + tr, duration)
            out.append({
                "t": max(t_tp, rec["t"]), "kind": "recovery", "concept": "throughput_drop",
                "text": f"Throughput needed {_f(tr)} s to get back to 80% of normal, {_f(tr - rt)} s longer "
                        "than ping. During the outage TCP waited longer and longer between retransmissions "
                        "(exponential backoff), so it only resumed at its next retry, after the path was back.",
            })
    elif outcome == "not_recovered":
        missing = missing_directions(scenario, topology)
        if missing:
            reasons = []
            for direction, host, net in missing:
                if direction == "return":
                    reasons.append(f"no backup route back to {net} (the network of {host}), so replies "
                                   f"from {dst} cannot return")
                else:
                    reasons.append(f"no backup route to {net} (the network of {host}), so requests "
                                   "cannot reach it")
            why = "; ".join(reasons)
            text = (f"Connectivity did not recover before the run ended: {why}. "
                    "Static backup routes are needed in both directions.")
        else:
            text = ("Connectivity did not recover before the run ended: no ping got through followed by "
                    "2 s without loss.")
        t_fail = switches[-1]["t"] if switches else (ref_t or 0.0)
        out.append({"t": t_fail, "kind": "failed_recovery", "concept": "static_route", "text": text})

    # 5. Takeaway
    lost, sent = s.get("pings_lost"), s.get("pings_sent")
    if outcome == "recovered":
        bits = [f"{lost} of {sent} pings lost"] if sent else []
        if s.get("recovery_time_s") is not None:
            bits.append(f"connectivity back in {_f(s['recovery_time_s'], 2)} s")
        if s.get("throughput_recovery_time_s") is not None and down:
            bits.append(f"throughput back in {_f(s['throughput_recovery_time_s'])} s")
        text = "Takeaway: " + ", ".join(bits) + "."
        if down:
            text += " With static routes, the outage lasts at least as long as the failover delay."
        else:
            text += " A planned change on a working network causes little or no loss."
    else:
        text = (f"Takeaway: {lost} of {sent} pings lost and no recovery. A backup path only helps if "
                "routes for it exist in both directions.")
    out.append({"t": end_t, "kind": "takeaway", "concept": None, "text": text})

    out.sort(key=lambda i: i["t"])
    for i in out:
        i["t"] = round(min(max(i["t"], 0.0), duration), 3)
    return out
