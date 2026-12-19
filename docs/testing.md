# NETREPLAY testing

How NETREPLAY is tested, and the results. Automated suites: **108 backend tests, 14
simulation tests, smoke test 17/17 on real Mininet**, all passing.

## Automated tests

| Suite | Command | What it covers | Result |
|---|---|---|---|
| Backend | `cd backend && python -m pytest -q` | Schema v1 and hostile names (`h1;rm`, `$(id)`, `../h1`), network validation (split network, switch loops, missing gateways and next hops, routing loops, missing return paths), metrics processor and recovery definition, explanation rules, compare and CSV safety, every API endpoint, the run lock, failed and frozen runners, demo-run import, public-server access rules | 108 passed |
| Simulation | `python -m pytest -q simulation/tests` (repo root) | Parsers, runner timeline, rebuilding results, watchdog | 14 passed |
| Smoke test | `cd backend && python -m scripts.smoke_test` (`--run` also starts a run) | Every main endpoint on a running backend, end to end | 17/17 passed on real Mininet; 18/18 with a run on a clean checkout |
| Mininet paths | `sudo python3 simulation/test_paths.py` | Each topology: primary path works, failure breaks it, backup path works | All passed (below) |

The backend tests also passed on the public cloud server (Azure, 2026-12-18), including
the six tests for the public-server rules (shared read-only demos, private per-browser
work).

## Mininet path tests

| Topology | Primary path | Failure, no backup | Backup path |
|---|---|---|---|
| demo-9node | ping 5/5, TTL 62, 9.3 Mbps | ping fails ✓ | ping 5/5, TTL 61, 9.2 Mbps |
| parallel-links | 9.4 Mbps, 14 ms | ping fails ✓ | 1.85 Mbps, 51 ms |
| router-ring | 9.3 Mbps, 28 ms | ping fails ✓ | 9.1 Mbps, 53 ms |
| campus-11 | 17.1 Mbps, 14 ms | ping fails ✓ | 9.1 Mbps, 43 ms |

## End-to-end results

| Check | Evidence |
|---|---|
| Real link-failure run saved through the API | recovered in 2.15–2.18 s; repeated runs 2.15 ± 0.02 s |
| Run page: charts, explanations, replay | recorded demo runs (link failure, planned switch, one-way mistake) |
| Two runs compare correctly | link failure (2 s failover) vs "my failure" (1 s): about 1 s faster |
| User-built topology and scenario run end to end | "my failure": recovered in 1.1 s |
| Three user-built topologies | parallel-links, router-ring, campus-11 ([odd-topologies.md](odd-topologies.md)) |
| Public cloud site | netreplay.me: real Mininet run recovered in 2.12 s |

## Problems found and fixed

| Problem | Fix |
|---|---|
| ping stopped at the failure (`-w` exits on the first ICMP error) | `ping -c` |
| ~300 ms latency under load (Mininet's 1000-packet queues) | queues ≈ 20 ms at link rate |
| iperf3 hangs forever without a return path | `timeout -s KILL`, non-blocking waits |
| runs froze when started from the backend | runner detached (no input, own session) |
| runner could stall at shutdown (one-way scenario, intermittent) | events saved while running, backend rebuilds results, watchdog; such a run can take up to ~70 s ([odd-topologies.md](odd-topologies.md) #16) |
| `data/runs` owned by root after manual runs | runner hands back every folder it creates |
| path test assumed backup paths are longer | TTL comparison made informational |
| no explanation when throughput never recovers (slower backup path) | new explanation rule (capacity) |
| editor Remove buttons showed as empty red blocks after the public-mode update | separate style for the delete-confirmation button |

## Manual UI checklist

Run with the backend and frontend started, on a wide screen and a phone.

**Navigation and states**
- [ ] Home, Topologies, Runs, Compare open; the active menu item is highlighted.
- [ ] An unknown URL shows "Page not found"; an unknown run id shows a readable message.
- [ ] With the backend stopped, pages say the backend is not running, with the command.
- [ ] Empty states (no runs, topologies, scenarios, or fewer than 2 runs to compare) each show a next step.

**Run flow**
- [ ] Choosing a scenario describes its steps and highlights the cut link.
- [ ] A run starts, the progress bar moves, and results appear without reloading.
- [ ] Starting a second run while one is going says another run is in progress.
- [ ] A slow run shows "Taking longer than usual" and still finishes.

**Run page**
- [ ] Tiles match the run (about 2.2 s recovery for the demo link failure).
- [ ] Charts: gaps where pings were lost, shading from failure to recovery, hover values, table view.
- [ ] Explanations in time order; a run that didn't recover never shows a success message.
- [ ] Replay: play, pause, reset, speed, slider; failed link red, backup links highlighted.
- [ ] Download JSON, Metrics CSV and Events CSV each download a file.

**Runs, Compare, editors**
- [ ] Runs page: filters (All, Recovered, Did not recover) and a throughput preview on each card.
- [ ] Compare: notes, table with ✓, overlay charts, differences, CSV.
- [ ] Editors: the checker updates while typing; bad names, split networks, switch loops and unknown gateways are refused with a reason; save, edit and duplicate work.

**Public site (netreplay.me)**
- [ ] No login; demos labelled "demo" with no Edit or Delete.
- [ ] Something created in one browser is labelled "yours" and doesn't appear in another browser.
- [ ] Deleting your own topology or scenario asks to confirm and removes its runs too.

## Reporting a bug

Steps to reproduce, expected vs actual, a screenshot, the run id, and the run's
`data/runs/run-<id>/backend.log`.
