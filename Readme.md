# NETREPLAY: Network Failure Replay and Learning Simulator

NETREPLAY lets students build a small network, break a link, and watch how traffic
recovers. Every experiment runs in a real emulated network (Mininet), is measured
(ping every 0.2 s, iperf3 throughput every second), saved, explained in plain
language, and can be replayed step by step and compared with other runs.

BSCS semester project by a team of three, built on an Ubuntu VM with Mininet, Python
(FastAPI, SQLAlchemy, SQLite) and React (Vite).

## Status

Development is complete. All five weeks of the plan are done and tested on the VM:

| Check | Result |
|---|---|
| Backend tests | 102 passed |
| Simulation tests | 14 passed |
| Smoke test on real Mininet | 17/17 checks passed |
| Clean checkout with the simulated runner | all tests and smoke checks passed, frontend builds |

Recorded demo runs in `data/demo_runs/`:

| Run | Scenario | Result |
|---|---|---|
| 17 | Link failure with backup routes | recovered in 2.17 s |
| 21 | Planned route change (no failure) | recovered in 0.10 s |
| 29 | Backup route on one side only | not recovered (replies have no way back) |

Known issue: the runner can stall during the one-way scenario. The cause is unknown, but
it is contained: events are saved as they happen, a watchdog resumes the runner, and the
backend rebuilds the results. See finding 16 in
[docs/odd-topologies.md](docs/odd-topologies.md).

## What it does

- **Home page:** an animated demo network showing a link failing and traffic taking the
  backup route, your latest runs with their recovery times, and three experiments to try.
  The header shows whether the backend is connected (or that sample data is shown).
- **Run experiments:** pick a topology and a scenario (a link failure with backup routes,
  or a planned route change) and run it in Mininet with one click.
- **Measure recovery:** latency, throughput and packet loss over time; recovery time
  (first ping after the failure followed by 2 s without loss); throughput recovery
  (back to 80% of normal).
- **Explain:** deterministic insights that always agree with the measurements, with
  concept cards (static routes, failover delay, packet loss, TCP behaviour).
- **Replay:** play, pause, scrub through a run; the failed link, backup path, charts,
  events and explanations follow the replay time.
- **Compare:** two runs side by side, with differences in configuration and results.
- **Build your own:** form-based topology and scenario editors, checked while you type
  (connected network, no switch loops, reachable next hops, forward and return paths),
  showing where packets will go before and after the failure.
- **Export:** runs as JSON or CSV; comparisons as CSV.

## How it fits together

```text
 React app (frontend/)  ──HTTP──▶  FastAPI (backend/)  ──sudo──▶  runner (simulation/)
   pages, charts,                  validation, runs,               Mininet network,
   replay, editors                 metrics, insights,              ping + iperf3,
                                   compare, export                 failure on schedule
                                        │                                 │
                                   SQLite (data/netreplay.db)     data/runs/run-<id>/
```

| Folder | Contents |
|---|---|
| `backend/` | FastAPI app, SQLite models, validation, metrics processor, insights, compare, tests, tools (`backend/scripts/`) |
| `simulation/` | Mininet builder, scenario runner, ping/iperf3 parsers, path test, tests |
| `frontend/` | React + Vite app: Home, Topologies, Runs, Compare, editors, replay |
| `schemas/` | Shared JSON Schemas (generated from `backend/app/schemas`) |
| `data/samples/` | Demo topology, scenarios and a sample result |
| `data/topologies/` | Three user-built example topologies with scenarios |
| `data/demo_runs/` | Recorded demo runs (backup for demo day, loadable without Mininet) |
| `docs/` | Documentation (see below) |

## Quick start

Full setup from a fresh VM: **[docs/vm-setup.md](docs/vm-setup.md)**. On a configured VM:

```bash
# Terminal 1: backend
cd ~/NETREPLAY && source venv/bin/activate && cd backend
uvicorn app.main:app --reload

# Terminal 2: frontend
cd ~/NETREPLAY/frontend && npm run dev
```
Open **http://localhost:5173**. The dot at the top right turns green when the backend is
connected. If the backend is not running, the app shows sample data instead.

The frontend reads the backend address from `frontend/.env`
(`VITE_API_URL=http://127.0.0.1:8000`). This file is not in the repository; create it on
each machine.

First time only (Terminal 3, venv active, in `backend/`):
```bash
python -m app.database.seed_sample      # demo topology + scenario
python -m scripts.load_examples         # three example topologies
python -m scripts.import_demo_runs      # recorded demo runs
```

Without Mininet (frontend work, laptops): `NETREPLAY_RUNNER=fake uvicorn app.main:app --reload`
runs scenarios on a simulated network with the same timing and output.

## Online version (Vercel)

The frontend can be published on Vercel as a read-only showcase. Vercel cannot run
Mininet or the backend (they need root access and a Linux VM), so the online version
runs in **sample mode**: it shows the demo topology, its scenarios and the recorded
sample run with full replay, charts, events and explanations. Running experiments,
the editors and Compare need the backend on the VM, and the online version says so.

Deploy once:
1. Sign in at vercel.com with GitHub and choose **Add New → Project**.
2. Import the `NETREPLAY` repository.
3. Set **Root Directory** to `frontend`. Vercel detects Vite (build `npm run build`,
   output `dist`).
4. Do **not** add `VITE_API_URL`; without it the app uses sample mode.
5. Click **Deploy**. Every push to `main` redeploys automatically.

`frontend/vercel.json` sends every page address to the app, so links such as
`/runs/1` also work when opened directly or refreshed. The sample data is read from
`data/samples/` at build time, so leave "Include files outside the Root Directory"
switched on in the project settings (it is on by default).

## Tests

| What | Command | Expected |
|---|---|---|
| Backend (schemas, validation, processor, insights, compare, API) | `cd backend && python -m pytest -q` | all pass |
| Simulation (parsers, runner timeline, rebuild) | `python -m pytest -q simulation/tests` (from repo root) | all pass |
| Mininet paths (primary, failure, backup) | `sudo python3 simulation/test_paths.py` | ALL PASSED |
| Running system | `cd backend && python -m scripts.smoke_test --run` | all checks pass |

## Tools (`backend/scripts/`, run with `python -m scripts.<name>` from `backend/`)

| Tool | Use |
|---|---|
| `load_examples [--run]` | Load (and run) the example topologies in `data/topologies/` |
| `repeat_runs <scenario ids> --times N [--write]` | Run scenarios several times; summarise variability |
| `export_demo_runs <run ids>` | Save runs into `data/demo_runs/` (commit them) |
| `import_demo_runs` | Load `data/demo_runs/` into the database (no Mininet needed) |
| `smoke_test [--run]` | Check a running API end to end |
| `process_run <folder>` | Process a run made by hand with `simulation/runner.py` |
| `reprocess_runs [ids]` | Recompute summaries/insights after rule changes |
| `delete_runs <ids>` or `delete_runs --failed` | Delete test runs before a demo (asks first; cannot be undone) |
| `export_schemas [--check]` | Regenerate `schemas/` from the backend models (or check they are up to date) |
| `install_sudoers.sh` | Let the backend start Mininet (runner + `mn -c` only) |

## Documentation

| Document | For |
|---|---|
| [docs/vm-setup.md](docs/vm-setup.md) | Setting up a VM; troubleshooting |
| [docs/user-guide.md](docs/user-guide.md) | Using the app |
| [docs/demo-script.md](docs/demo-script.md) | The demo, step by step, with a backup plan |
| [docs/api.md](docs/api.md) | API endpoints, validation layers |
| [docs/schemas.md](docs/schemas.md) | JSON contracts (schema v1, frozen) |
| [docs/odd-topologies.md](docs/odd-topologies.md) | Findings on unusual topologies and failure edge cases |
| [docs/demo-variability.md](docs/demo-variability.md) | Repeated demo runs: how much results vary |
| [docs/test-plan.md](docs/test-plan.md) | Test plan |
| [docs/test-report.md](docs/test-report.md) | Test results |

## Team

| Member | Name | Area |
|---|---|---|
| A | Warisha Irshad | Simulation: Mininet builder, runner, parsers, odd topologies |
| B | Jamiha Tashfeen | Backend and metrics: API, database, validation, processor, insights, compare |
| C | Saleha Eman | Frontend and demo: charts, replay, compare page, editors, demo script |

## Key design decisions

- **Static routes only:** failover is a scripted route change after a configurable delay,
  so the effect of the delay is visible and measurable.
- **Explanations never contradict measurements:** insights are fixed rules over the
  measured data; a run that did not recover never gets a success message, and an
  incomplete run only gets a neutral message.
- **Runs keep snapshots** of their topology and scenario, so later edits never change
  old results or comparisons.
- **Validation in three layers:** schema (names, ranges), network (connected, no switch
  loops, next hops exist), and paths (before the failure: errors; after: warnings).
