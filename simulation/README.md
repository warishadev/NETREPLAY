# simulation/ — Mininet side (Member A)

Runs with the **system Python as root** (`sudo python3`), not the backend venv:
Mininet is installed system-wide. Only the standard library and Mininet are used.

| File | What it does |
|---|---|
| `builder.py` | Builds a Mininet network from a topology JSON (schema v1): hosts, standalone OVS switches, Linux routers with IP forwarding, the exact interface names/IPs from the JSON, default gateways, static routes, and TCLink bandwidth/delay/loss. |
| `test_paths.py` | Week 1 gate: tests the primary path, then the failure with no backup (ping must fail), then the backup path (ping and iperf3 work, TTL one lower). |

## Commands

```bash
cd ~/NETREPLAY
sudo mn -c                                          # clean leftovers first

sudo python3 simulation/test_paths.py               # demo topology + demo scenario
sudo python3 simulation/test_paths.py --cli         # same, then open the Mininet CLI

sudo python3 simulation/builder.py data/samples/demo_topology.json   # just open the network
```

Inside the CLI, useful checks: `h1 ping -c 3 h2`, `r1 ip route`, `r1 ip addr`, `links`.

## Notes for the runner (week 2)

- `Network.set_link(link_id, up=False)` cuts both ends of a link. Like a real router,
  Linux then removes the routes that used that link, so during the failure r1 answers
  pings with "Destination Net Unreachable" until the backup route is installed.
- `Network.set_route(router, destination, next_hop)` installs or replaces a route.
- The link-failure runner will reuse these: baseline → `set_link(down)` at
  `failure_at_s` → wait `failover_delay_s` → `set_route` for each backup route,
  logging each step with seconds from t0.
