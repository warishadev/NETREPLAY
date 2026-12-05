# NETREPLAY test report

Results of the tests in [test-plan.md](test-plan.md), on the project VM (Ubuntu,
Python 3.14, Mininet 2.3, Open vSwitch 3.7).

## Automated tests

| Suite | Command | Result | Date |
|---|---|---|---|
| Backend | `cd backend && python -m pytest -q` | 101 passed | 2026-12-05 (expected after week 5 upload) |
| Simulation | `python -m pytest -q simulation/tests` | 13 passed | 2026-12-05 |
| Smoke test (running system) | `python -m scripts.smoke_test --run` | _fill in_ | |
| Clean checkout (fresh clone, docs/vm-setup.md) | all of the above | _fill in_ | |

Backend tests cover: schema v1 and hostile names (`h1;rm`, `$(id)`, `../h1`, …), network
validation (split network, switch loops, missing gateways/next hops, routing loops,
missing return paths), the metrics processor and recovery definition, insight rules
(outcome agreement), compare and CSV safety, every API endpoint, the run lock (409),
failed and frozen runners, and importing recorded demo runs.

## Mininet path tests (`simulation/test_paths.py`)

| Topology | Primary path | Failure, no backup | Backup path |
|---|---|---|---|
| demo-9node | ping 5/5, TTL 62, 9.3 Mbps | ping fails ✓ | ping 5/5, TTL 61, 9.2 Mbps |
| parallel-links | 9.4 Mbps, 14 ms | ping fails ✓ | 1.85 Mbps, 51 ms |
| router-ring | 9.3 Mbps, 28 ms | ping fails ✓ | 9.1 Mbps, 53 ms |
| campus-11 | 17.1 Mbps, 14 ms | ping fails ✓ | 9.1 Mbps, 43 ms |

## End-to-end runs through the API

| Gate | Evidence |
|---|---|
| Week 2: real link-failure run saved through the API | runs 3–5: recovered, 2.15–2.18 s |
| Week 3: MVP on a real saved run (run page, insights, replay) | runs 6, 7, 10 in the app |
| Week 4: two runs compare correctly | compare 6 vs 12, 4 vs 5 |
| Week 4: user-built topology + scenario run end to end | `my-demo` / `my failure`: recovered in 1.1 s |
| Week 4: three user-built topologies | runs 12–14 (docs/odd-topologies.md) |

Variability of the demo scenarios: [demo-variability.md](demo-variability.md).

## Problems found and fixed during testing

| Problem | Fix |
|---|---|
| ping stopped at the failure (`-w` exits on the first ICMP error) | `ping -c` |
| ~300 ms latency under load (Mininet's 1000-packet queues) | queues ≈ 20 ms at link rate |
| iperf3 hangs forever without a return path | `timeout -s KILL`, non-blocking waits |
| runs froze when started from the backend | runner detached (no stdin, own session) |
| runner could still freeze at shutdown (one-way scenario, intermittent) | events/measurements saved while running; backend rebuilds the results; Python stack dumped to the log for diagnosis |
| `data/runs` owned by root after manual runs | runner hands back every folder it creates |
| path test assumed backup paths are longer | TTL comparison made informational |
| no explanation when throughput never recovers (slower backup path) | new insight rule |
