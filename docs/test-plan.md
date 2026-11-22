# NETREPLAY test plan (outline)

Owner: C. Filled in week by week; executed in full in week 5 (two rehearsals).

## 1. What is tested

| Area | Owner | How |
|---|---|---|
| JSON contracts (schema v1) | B | `cd backend && python -m pytest -q` (validation, hostile names, outcome rules) |
| Mininet builder and paths | A | `sudo python3 simulation/test_paths.py` (primary, failure, backup) |
| Output parsers (ping, iperf3) | A | unit tests on saved raw output (week 2) |
| Metrics processor and recovery time | B | unit tests on recorded runs against the recovery definition (week 2–3) |
| API endpoints | B | pytest + FastAPI TestClient (week 3) |
| Frontend pages | C | manual checklist below; regression pass in week 5 |
| End to end | All | run → save → view → replay on the VM (week 3 gate) |

## 2. Frontend checklist (manual)

Week 1 (sample data):
- [ ] App starts with `npm run dev`; no errors in the browser console.
- [ ] Navigation: Home, Topologies, Runs, Compare; the active link is highlighted.
- [ ] Unknown URL shows "Page not found"; unknown run id shows a readable error.
- [ ] Topology view draws all 9 nodes and 9 links of `demo_topology.json`.
- [ ] Clicking a router shows its interfaces and static routes; a switch shows "no IP configuration".
- [ ] Run #1 shows outcome "Recovered", recovery time 2.2 s, 10/150 pings lost.
- [ ] Run page marks the failed link r1–r2 as dashed red.
- [ ] Events are listed in time order; insights show their time and concept.

Week 2–3 (charts, real API, replay):
- [ ] Latency, throughput and loss charts match the interval rows of the run.
- [ ] Lost pings appear as gaps, not zeros, in the latency chart.
- [ ] Same pages work with `VITE_API_URL` set (real API) and without (samples).
- [ ] Replay: play, pause, resume, reset; active insight follows the replay time.
- [ ] A run with outcome `not_recovered` never shows a success message.
- [ ] A run with outcome `incomplete` shows only the neutral message.

Week 4 (editor, compare):
- [ ] Editor rejects bad names (e.g. `H1`, `router123`, `h1;rm`) with a clear message.
- [ ] Editor-built topology saves, loads and runs end to end.
- [ ] Compare page shows configuration differences and both recovery times.

## 3. Demo-day checks (week 5)

- [ ] Fresh checkout on the VM: backend, simulation and frontend start from the README.
- [ ] Three recorded demo runs load even if Mininet is unavailable.
- [ ] `sudo mn -c` leaves no stale interfaces after a run.

## 4. Bug reporting

Each bug: steps to reproduce, expected vs actual, screenshot, run id if any. Track in GitHub Issues with the label `frontend`, `backend` or `simulation`.
