# NETREPLAY API (v0.4, week 4)

Base URL: `http://127.0.0.1:8000` · interactive docs at `/docs`. JSON shapes follow
`docs/schemas.md` (schema v1). CORS allows the frontend at `localhost:5173`.

| Method & path | What it does | Errors |
|---|---|---|
| `GET /health` | `{status, runner}` (runner = `mininet` or `fake`) | |
| `GET /topologies` | List: `[{id, name, description, topology_json, created_at}]` | |
| `POST /topologies/validate` | Check a topology without saving (editor): `{valid, message, problems}`; always 200 | |
| `POST /topologies` | Body = a topology (schema v1). Schema + network checks; returns the saved topology (201) | 409 name taken, 422 |
| `GET /topologies/{id}` | One topology | 404 |
| `PUT /topologies/{id}` | Replace a topology. Refused if any of its scenarios would stop working | 404, 409 `{message, problems:[{field: "scenario '…'", message}]}`, 422 |
| `DELETE /topologies/{id}` | Delete (only when it has no scenarios) | 404, 409 |
| `GET /topologies/{id}/scenarios` | Scenarios of a topology: `[{id, topology_id, name, description, scenario_json, created_at}]` | 404 |
| `POST /topologies/{id}/scenarios/validate` | Check a scenario without saving: `{valid, message, problems, warnings, paths}`; `paths` = hop-by-hop routes before/after the event, e.g. `"after: h1 → h2": "h1 → r1 → r3 → r2 → h2"`; always 200 | 404 |
| `POST /topologies/{id}/scenarios` | Body = a scenario JSON (schema v1). Validated against the schema and the topology; returns the saved scenario + `warnings` (201) | 404, 422 `{message, problems:[{field, message}]}` |
| `GET /scenarios/{id}` | One scenario | 404 |
| `PUT /scenarios/{id}` | Replace a scenario (past runs keep their snapshot) | 404, 422 |
| `DELETE /scenarios/{id}` | Delete (only when it has no runs) | 404, 409 |
| `POST /scenarios/{id}/runs` | Start a run; returns at once `{run_id, status: "pending"}` (202) | 404, 409 busy, 422 |
| `GET /runs/{id}/status` | Small shape for polling every ~1 s: `{run_id, scenario_id, status, outcome, started_at, completed_at, summary, error}` | 404 |
| `GET /runs?scenario_id=` | Runs, newest first: status shape + `scenario_name`, `duration_s` | |
| `GET /runs/{id}` | Full run: status shape + `scenario_name, duration_s, insights, events, metrics, topology_snapshot, scenario_snapshot` | 404 |
| `GET /runs/{id}/events` | `[{t, type, details}]` | 404 |
| `GET /runs/{id}/metrics?kind=interval\|ping` | `[{t, kind, latency_ms, throughput_mbps, packet_loss_pct}]` | 404, 422 bad kind |
| `GET /runs/{id}/export.json` | Download the full run (results v1 shape + snapshots) | 404 |
| `GET /runs/{id}/metrics.csv?kind=` | Download metric rows as CSV | 404 |
| `GET /runs/{id}/events.csv` | Download events as CSV | 404 |
| `GET /compare?a=&b=` | Compare two finished runs: `runs` (headers), `same_topology`, `same_scenario`, `same_scenario_id`, `differences.topology/.scenario` (`[{item, a, b}]`, from each run's snapshots), `metrics` (`[{key, label, unit, a, b, delta, better: "a"\|"b"\|null}]`, within 5% = no winner), `notes` (sentences), `intervals.a/.b` (1 s rows for overlay charts) | 404, 409 still running, 422 same run |
| `GET /compare.csv?a=&b=` | The comparison as CSV (metrics, outcomes, differences) | as above |

## Validation (app/services/validation.py)

| Layer | Examples | Result |
|---|---|---|
| Schema v1 | node names `[a-z0-9_-]{1,8}`, interface names ≤ 15 chars, ≤ 12 nodes, link bandwidth/delay/loss ranges, unknown fields | 422 |
| Network | split network, loop made only of switches, gateway or next hop that no node owns | 422 |
| Scenario paths **before** the event | forward or return path missing, routing loop, host without gateway | 422 |
| Scenario paths **after** the event | backup routes that do not restore both directions | `warnings` (run allowed, expected not to recover) |

Run status: `pending → running → completed | failed | timeout | cancelled`.
Outcome (after processing): `recovered | not_recovered | incomplete`.
`error` is a readable message when a run failed (e.g. sudoers rule missing).

CSV cells starting with `= + - @` are prefixed with `'` so spreadsheets never run them as formulas.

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

## Public server mode

When the backend is reached through the public server's nginx
(`deploy/cloud/nginx-netreplay.conf`), every request carries `X-NetReplay-Public: 1`, and
the app sends `X-Visitor-Id` (a random id kept in the browser; download links pass it as
`?visitor=`). Rules (`backend/app/core/access.py`):

| | Demo items (`owner` empty) | Your items | Other visitors' items |
|---|---|---|---|
| See, run, compare, export | yes | yes | no (404) |
| Edit or delete | no (403) | yes | no (404) |

- Topologies and scenarios include `"read_only": true` for items you can't change.
- Creating needs a visitor id (400 without one). New items, and runs you start (also on demo
  scenarios), belong to you.
- Deleting your own topology also deletes its scenarios and their runs; deleting your own
  scenario deletes its runs.
- `GET /health` includes `"public": true` in this mode.

Without that header (the VM, or scripts run on the server) everything works as before:
full access, `read_only` is always `false`, and anything created is a demo item.
