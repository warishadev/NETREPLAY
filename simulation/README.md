# simulation/ — Mininet side (Member A)

Runs with the **system Python as root** (`sudo python3`), not the backend venv:
Mininet is installed system-wide. Only the standard library and Mininet are used.

| File | What it does |
|---|---|
| `builder.py` | Builds a Mininet network from a topology JSON (schema v1): hosts, standalone OVS switches, Linux routers with IP forwarding, the exact interface names/IPs from the JSON, default gateways, static routes, and TCLink bandwidth/delay/loss. |
| `test_paths.py` | Week 1 gate: tests the primary path, then the failure with no backup (ping must fail), then the backup path (ping and iperf3 work, TTL one lower). |
| `runner.py` | Runs one scenario (link_failure or route_change): continuous ping (0.2 s) and iperf3 (1 s intervals), failure/route switches on schedule, writes `results.json` (schema v1) + raw output into a work directory. |
| `parsers.py` | Turns raw `ping -D -O` and `iperf3 -f m` text into rows with `t` = seconds from t0. |
| `tests/` | Parser tests and a runner timeline test with a fake network (no root): `python -m pytest -q simulation/tests` |

## Commands

```bash
cd ~/NETREPLAY
sudo mn -c                                          # clean leftovers first

sudo python3 simulation/test_paths.py               # demo topology + demo scenario
sudo python3 simulation/test_paths.py --cli         # same, then open the Mininet CLI

sudo python3 simulation/builder.py data/samples/demo_topology.json   # just open the network

# one full run (30 s) -> data/runs/manual-1/results.json
sudo python3 simulation/runner.py \
    --topology data/samples/demo_topology.json \
    --scenario data/samples/demo_scenario_link_failure.json \
    --workdir data/runs/manual-1
```

Runner exit codes: 0 completed, 1 failed, 3 timeout, 4 cancelled. `results.json`
is always written. The backend adds interval loss/latency, recovery time,
summary, outcome and insights.

Inside the CLI, useful checks: `h1 ping -c 3 h2`, `r1 ip route`, `r1 ip addr`, `links`.

## Notes

- `Network.set_link(link_id, up=False)` cuts both ends of a link. Like a real router,
  Linux then removes the routes that used that link, so during the failure r1 answers
  pings with "Destination Net Unreachable" until the backup route is installed.
- `Network.set_route(router, destination, next_hop)` installs or replaces a route.
- Each `route_switch` event carries the real time its route was installed (r1, then r2).
