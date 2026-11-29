# NETREPLAY API (v0.3, week 3)

Base URL: `http://127.0.0.1:8000` · interactive docs at `/docs`. JSON shapes follow
`docs/schemas.md` (schema v1). CORS allows the frontend at `localhost:5173`.

| Method & path | What it does | Errors |
|---|---|---|
| `GET /health` | `{status, runner}` (runner = `mininet` or `fake`) | |
| `GET /topologies` | List: `[{id, name, description, topology_json, created_at}]` | |
| `GET /topologies/{id}` | One topology | 404 |
| `GET /topologies/{id}/scenarios` | Scenarios of a topology: `[{id, topology_id, name, description, scenario_json, created_at}]` | 404 |
| `POST /topologies/{id}/scenarios` | Body = a scenario JSON (schema v1). Validated against the schema and the topology; returns the saved scenario (201) | 404, 422 `{message, problems:[{field, message}]}` |
| `GET /scenarios/{id}` | One scenario | 404 |
| `POST /scenarios/{id}/runs` | Start a run; returns at once `{run_id, status: "pending"}` (202) | 404, 409 busy, 422 |
| `GET /runs/{id}/status` | Small shape for polling every ~1 s: `{run_id, scenario_id, status, outcome, started_at, completed_at, summary, error}` | 404 |
| `GET /runs?scenario_id=` | Runs, newest first: status shape + `scenario_name`, `duration_s` | |
| `GET /runs/{id}` | Full run: status shape + `scenario_name, duration_s, insights, events, metrics, topology_snapshot, scenario_snapshot` | 404 |
| `GET /runs/{id}/events` | `[{t, type, details}]` | 404 |
| `GET /runs/{id}/metrics?kind=interval\|ping` | `[{t, kind, latency_ms, throughput_mbps, packet_loss_pct}]` | 404, 422 bad kind |

Run status: `pending → running → completed | failed | timeout | cancelled`.
Outcome (after processing): `recovered | not_recovered | incomplete`.
`error` is a readable message when a run failed (e.g. sudoers rule missing).

## Running without Mininet (frontend work)

```bash
NETREPLAY_RUNNER=fake uvicorn app.main:app --reload
```
Runs then use a simulated network: no root needed, same timing and output shape.

## Backend tools (from backend/, venv active)

| Command | Use |
|---|---|
| `python -m app.database.seed_sample` | Insert the demo topology, scenario and sample run |
| `python -m scripts.process_run <run folder> [--scenario F] [--topology F]` | Process a run made by hand with `simulation/runner.py` and print outcome + insights |
| `python -m scripts.reprocess_runs [ids]` | Recompute summary/outcome/insights for saved runs after rule changes |
| `sh scripts/install_sudoers.sh` | One-time: let the backend start the runner and `mn -c` without a password |
