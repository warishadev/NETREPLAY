# NETREPLAY test plan

Results go in [test-report.md](test-report.md).

## 1. What is tested

| Area | Owner | How |
|---|---|---|
| JSON contracts, validation, processor, insights, compare, API | B | `cd backend && python -m pytest -q` |
| Parsers, runner timeline, rebuild, watchdog | A | `python -m pytest -q simulation/tests` (repo root) |
| Mininet paths (primary, failure, backup) | A | `sudo python3 simulation/test_paths.py [topology scenario]` |
| Running system (API end to end) | B | `cd backend && python -m scripts.smoke_test --run` |
| Variability of demo scenarios | A | `python -m scripts.repeat_runs 1 2 3 --times 3 --write` |
| Frontend | C | regression checklist below, every page, before each rehearsal |
| Clean checkout | All | fresh clone following docs/vm-setup.md, then all of the above |

## 2. UI regression checklist (C)

Run with the backend and frontend started; tick every line before a rehearsal.

**Navigation and states**
- [ ] Home, Topologies, Runs, Compare open; the active menu item is highlighted.
- [ ] Unknown URL shows "Page not found"; unknown run id shows a readable message.
- [ ] With the backend stopped, pages show "The backend is not running" with the command.
- [ ] Empty states: no runs / no topologies / no scenarios / fewer than 2 runs to compare each show a next step.

**Run flow**
- [ ] Topology page: choosing a scenario describes its steps and highlights the cut link.
- [ ] Run starts, progress bar moves, results appear without reloading.
- [ ] Starting a second run while one is going shows "Another run is in progress".
- [ ] A slow run shows "Taking longer than usual" and still finishes.
- [ ] A failed run shows "did not finish normally" with the reason and what to do.

**Run page**
- [ ] Tiles match the run (recovery ≈ 2.2 s for the demo link failure).
- [ ] Latency gaps where pings were lost; loss bars only during the outage; shading from failure to recovery.
- [ ] Hover shows a crosshair and values in all three charts; "Show the numbers as a table" works.
- [ ] Explanations in time order; a "not recovered" run never shows a success message; "incomplete" shows only the neutral message.
- [ ] "Concept: …" opens and closes a card.
- [ ] Replay: play, pause, resume, reset, speed, slider; red failed link, blue backup links, charts and explanations follow.
- [ ] Download JSON / Metrics CSV / Events CSV each download a file.

**Compare**
- [ ] Two runs: notes, table with ✓, three overlay charts (blue solid, orange dashed, end labels), differences, CSV.
- [ ] Same scenario twice → "Same topology and same scenario".

**Editors**
- [ ] New topology: add nodes, interfaces, routes, links; checker updates while typing; preview draws.
- [ ] Bad name (e.g. `H1;rm`), split network, switch loop, unknown gateway are refused with a reason.
- [ ] Save works only when valid; edit and duplicate work.
- [ ] Editing a topology in a way that breaks one of its scenarios is refused, naming the scenario.
- [ ] New scenario: hosts default to different networks; one-way backup gives warnings and ✗ paths; save; run.

## 3. Rehearsals (all)

Follow [demo-script.md](demo-script.md) start to finish, timed, twice (week 5 day 4 and day 5).
Log problems in its rehearsal table; fix only bugs, no new features.

## 4. Bug reporting

Steps to reproduce, expected vs actual, screenshot, run id, and the run's `data/runs/run-<id>/backend.log`.
Track in GitHub Issues with the label `frontend`, `backend` or `simulation`.
