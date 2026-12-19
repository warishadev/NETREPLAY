# NETREPLAY: Network Failure Replay and Learning Simulator

**Live:** [netreplay.me](https://netreplay.me): the full app with real Mininet runs, open to everyone

NETREPLAY lets students build a small network, break a link, and watch how traffic
recovers. Every experiment runs in a real emulated network (Mininet), is measured
(ping every 0.2 s, iperf3 throughput every second), saved, explained in plain
language, and can be replayed step by step and compared with other runs.

BSCS semester project by a team of three, built with Mininet, Python (FastAPI,
SQLAlchemy, SQLite) and React (Vite).

## What it does

- **Run experiments:** pick a topology and a scenario (a link failure with backup routes,
  or a planned route change) and run it in Mininet with one click, with live progress.
- **Measure recovery:** latency, throughput and packet loss over time; recovery time
  (first ping after the failure followed by 2 s without loss); throughput recovery
  (back to 80% of normal).
- **Explain:** fixed rules turn the measurements into plain-language explanations that
  always agree with the charts, with concept cards (static routes, failover delay,
  packet loss, TCP behaviour).
- **Replay:** play, pause and scrub through a run; the failed link, backup path, charts,
  events and explanations follow the replay time.
- **Compare:** two runs side by side, with overlaid charts and the differences in
  configuration and results.
- **Build your own:** topology and scenario editors, checked while you type (connected
  network, no switch loops, reachable next hops, forward and return paths), showing where
  packets will go before and after the failure.
- **Browse:** a Home dashboard (animated demo network, key numbers, latest runs,
  experiments to try, topologies) and a Runs page of cards with a throughput preview and
  filters.
- **Export:** runs as JSON or CSV; comparisons as CSV.

## Online

[netreplay.me](https://netreplay.me) runs the full app on an Azure server with real
Mininet. It's public, with no login: the demos are shared and read-only, and what each
visitor creates (topologies, scenarios, runs) is visible only in their own browser, which
can also delete it. One Mininet run happens at a time. Setup and updates:
[docs/cloud-deploy.md](docs/cloud-deploy.md) (scripts in `deploy/cloud/`).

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
| `backend/` | FastAPI app, SQLite models, validation, metrics processor, insights, compare, access rules for the public site, tests, tools (`backend/scripts/`) |
| `simulation/` | Mininet builder, scenario runner, ping/iperf3 parsers, path test, tests |
| `frontend/` | React + Vite app: Home, Topologies, Runs, Compare, editors, replay |
| `schemas/` | Shared JSON Schemas (generated from `backend/app/schemas`) |
| `data/samples/` | Demo topology, scenarios and a sample result |
| `data/topologies/` | Three user-built example topologies with scenarios |
| `data/demo_runs/` | Recorded demo runs (loadable without Mininet) |
| `deploy/cloud/` | Scripts that set up and update the public server |
| `docs/` | Documentation (see below) |

## Quick start (on the VM)

Full setup from a fresh VM: **[docs/vm-setup.md](docs/vm-setup.md)**. On a configured VM:

```bash
# Terminal 1: backend
cd ~/NETREPLAY && source venv/bin/activate && cd backend
uvicorn app.main:app --reload

# Terminal 2: frontend
cd ~/NETREPLAY/frontend && npm run dev
```

Open **http://localhost:5173**. The dot at the top right turns green when the backend is
connected; without a backend the app shows sample data.

The frontend reads the backend address from `frontend/.env`
(`VITE_API_URL=http://127.0.0.1:8000`). This file is not in the repository; create it on
each machine.

First time only (Terminal 3, venv active, in `backend/`):

```bash
python -m app.database.seed_sample      # demo topology + scenarios
python -m scripts.load_examples         # three example topologies
python -m scripts.import_demo_runs      # recorded demo runs
```

Without Mininet (frontend work, laptops): `NETREPLAY_RUNNER=fake uvicorn app.main:app --reload`
runs scenarios on a simulated network with the same timing and output.

## Tests

| What | Command | Result |
|---|---|---|
| Backend (schemas, validation, processor, insights, compare, API, public-site rules) | `cd backend && python -m pytest -q` | 108 passed |
| Simulation (parsers, runner timeline, rebuild) | `python -m pytest -q simulation/tests` (repo root) | 14 passed |
| Mininet paths (primary, failure, backup) | `sudo python3 simulation/test_paths.py` | ALL PASSED |
| Running system | `cd backend && python -m scripts.smoke_test --run` | all checks pass |

Details, results and the manual UI checklist: [docs/testing.md](docs/testing.md).

## Tools (`backend/scripts/`, run with `python -m scripts.<name>` from `backend/`)

| Tool | Use |
|---|---|
| `load_examples [--run]` | Load (and run) the example topologies in `data/topologies/` |
| `repeat_runs <scenario ids> --times N` | Run scenarios several times; summarise variability |
| `export_demo_runs <run ids>` | Save runs into `data/demo_runs/` (commit them) |
| `import_demo_runs` | Load `data/demo_runs/` into the database (no Mininet needed) |
| `smoke_test [--run]` | Check a running API end to end |
| `process_run <folder>` | Process a run made by hand with `simulation/runner.py` |
| `reprocess_runs [ids]` | Recompute summaries and explanations after rule changes |
| `delete_runs <ids>` or `delete_runs --failed` | Delete test runs (asks first; cannot be undone) |
| `export_schemas [--check]` | Regenerate `schemas/` from the backend models (or check they are up to date) |
| `install_sudoers.sh` | Let the backend start Mininet (runner + `mn -c` only) |

## Documentation

| Document | For |
|---|---|
| [docs/user-guide.md](docs/user-guide.md) | Using the app |
| [docs/vm-setup.md](docs/vm-setup.md) | Setting up a VM; troubleshooting |
| [docs/cloud-deploy.md](docs/cloud-deploy.md) | The public server at netreplay.me: setup, updates, HTTPS |
| [docs/api.md](docs/api.md) | API endpoints, validation layers, public-site rules |
| [docs/schemas.md](docs/schemas.md) | JSON formats for topologies, scenarios and results (v1) |
| [docs/odd-topologies.md](docs/odd-topologies.md) | Findings on unusual topologies and failure edge cases |
| [docs/testing.md](docs/testing.md) | How it's tested, results, UI checklist |

## Team

Each member owns one part of the main flow (build → run → measure → explain → replay →
compare), across backend and frontend.

| Name | Area |
|---|---|
| Warisha Irshad | Running experiments: JSON contracts, Mininet builder, runner and parsers, starting runs and live progress, example topologies, odd-topology findings |
| Jamiha Tashfeen | Results, explanations and replay: metrics processor, insights, database, compare and export, recorded demo runs, run page with charts and replay |
| Saleha Eman | Building and checking networks: validation and path simulator, topology and scenario editors, network drawings, Home and Compare pages, online version |

## Key design decisions

- **Static routes only:** failover is a scripted route change after a configurable delay,
  so the effect of the delay is visible and measurable.
- **Explanations never contradict measurements:** they are fixed rules over the measured
  data; a run that did not recover never gets a success message, and an incomplete run
  only gets a neutral message.
- **Runs keep snapshots** of their topology and scenario, so later edits never change
  old results or comparisons.
- **Validation in three layers:** schema (names, ranges), network (connected, no switch
  loops, next hops exist), and paths (before the failure: errors; after: warnings).
- **Public but private:** on netreplay.me nginx marks requests as public and the backend
  keeps each visitor's work under a random browser id, so everyone can use every feature
  without accounts while the demos stay intact.
