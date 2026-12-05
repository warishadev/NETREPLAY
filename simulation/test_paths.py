"""Week 1 gate: test the primary and the backup path separately.

    sudo mn -c
    sudo python3 simulation/test_paths.py
    sudo python3 simulation/test_paths.py --cli      # open the Mininet CLI at the end

Defaults to the demo files in data/samples/. Other files:
    sudo python3 simulation/test_paths.py <topology.json> <link_failure_scenario.json>

Stages (each must pass):
  1. Primary path: ping and iperf3 work with the normal routes.
  2. Failure, no backup: the target link is cut and nothing else changes,
     so ping must FAIL. This proves the next stage really uses the backup.
  3. Backup path: the scenario's backup routes are installed; ping and
     iperf3 work again. The number of routers on the path is printed for
     information (longer in the demo, equal for parallel links or a ring).
"""

import json
import re
import sys
from pathlib import Path

from mininet.log import setLogLevel

from builder import Network, load_topology

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TOPO = ROOT / "data" / "samples" / "demo_topology.json"
DEFAULT_SCEN = ROOT / "data" / "samples" / "demo_scenario_link_failure.json"

PING_COUNT = 5
IPERF_SECONDS = 5


def ping(net, src, dst):
    out = net.node(src).cmd(f"ping -c {PING_COUNT} -i 0.2 -W 1 {net.host_ip(dst)}")
    m = re.search(r"(\d+) packets transmitted, (\d+) received", out)
    received = int(m.group(2)) if m else 0
    ttls = [int(x) for x in re.findall(r"ttl=(\d+)", out)]
    rtts = [float(x) for x in re.findall(r"time=([\d.]+) ms", out)]
    return {
        "received": received,
        "ttl": ttls[-1] if ttls else None,
        "avg_rtt_ms": round(sum(rtts) / len(rtts), 2) if rtts else None,
        "raw": out,
    }


def iperf(net, client, server):
    srv = net.node(server)
    srv.cmd("iperf3 -s -D -1 -I /tmp/netreplay_iperf.pid; sleep 0.5")
    out = net.node(client).cmd(f"iperf3 -c {net.host_ip(server)} -t {IPERF_SECONDS} -f m")
    srv.cmd("kill $(cat /tmp/netreplay_iperf.pid) 2>/dev/null; rm -f /tmp/netreplay_iperf.pid")
    m = re.search(r"([\d.]+) Mbits/sec\s+receiver", out)
    return {"mbps": float(m.group(1)) if m else None, "raw": out}


def show(label, result, ok):
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {label}: " + ", ".join(
        f"{k}={v}" for k, v in result.items() if k != "raw"))
    if not ok:
        print(result["raw"].strip())
    return ok


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    open_cli = "--cli" in argv
    topo_path = Path(args[0]) if len(args) > 0 else DEFAULT_TOPO
    scen_path = Path(args[1]) if len(args) > 1 else DEFAULT_SCEN

    setLogLevel("warning")
    topo = load_topology(topo_path)
    scen = json.loads(scen_path.read_text())
    if scen.get("type") != "link_failure":
        print("the scenario must be a link_failure scenario")
        return 2

    p_src, p_dst = scen["traffic"]["ping"]["src"], scen["traffic"]["ping"]["dst"]
    i_cli, i_srv = scen["traffic"]["iperf"]["client"], scen["traffic"]["iperf"]["server"]
    link = scen["target_link"]

    print(f"Topology: {topo['name']}   ping {p_src}->{p_dst}   iperf3 {i_cli}->{i_srv}")
    results = []
    net = Network(topo)
    try:
        net.start()

        print("\n--- Stage 1: primary path ---")
        p1 = ping(net, p_src, p_dst)
        results.append(show("ping", p1, p1["received"] >= PING_COUNT - 1))
        i1 = iperf(net, i_cli, i_srv)
        results.append(show("iperf3", i1, bool(i1["mbps"])))

        print(f"\n--- Stage 2: link {link} cut, no backup routes yet ---")
        net.set_link(link, up=False)
        p2 = ping(net, p_src, p_dst)
        results.append(show("ping must fail", p2, p2["received"] == 0))

        print("\n--- Stage 3: backup routes installed ---")
        for r in scen["backup_routes"]:
            err = net.set_route(r["router"], r["destination"], r["next_hop"]).strip()
            print(f"  {r['router']}: {r['destination']} via {r['next_hop']}" + (f"  ERROR: {err}" if err else ""))
        p3 = ping(net, p_src, p_dst)
        results.append(show("ping", p3, p3["received"] >= PING_COUNT - 1))
        # Information only: a backup path is not always longer. Parallel links
        # or a ring can give the same number of routers (same TTL).
        if p1["ttl"] is not None and p3["ttl"] is not None:
            diff = p1["ttl"] - p3["ttl"]
            print(f"[info] routers on the path: primary {64 - p1['ttl']}, backup {64 - p3['ttl']}"
                  + (" (same length: parallel link or equal-length detour)" if diff == 0 else ""))
        i3 = iperf(net, i_cli, i_srv)
        results.append(show("iperf3", i3, bool(i3["mbps"])))

        if open_cli:
            from mininet.cli import CLI
            print("\nOpening the Mininet CLI (backup routes are active). Type 'exit' to finish.")
            CLI(net.net)
    finally:
        net.stop()

    passed = sum(results)
    print(f"\n{'ALL PASSED' if all(results) else 'SOME CHECKS FAILED'}: {passed}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
