// Data access for the whole UI. Every page goes through these functions.
//
// Without VITE_API_URL: sample mode, reads the shared files in data/samples/.
// With VITE_API_URL=http://127.0.0.1:8000 in frontend/.env: B's FastAPI
// (see docs/api.md). Pages call the same functions either way.

import demoTopology from "../../../data/samples/demo_topology.json";
import demoScenario from "../../../data/samples/demo_scenario_link_failure.json";
import demoRouteChange from "../../../data/samples/demo_scenario_route_change.json";
import demoOneWay from "../../../data/samples/demo_scenario_one_way_backup.json";
import demoResults from "../../../data/samples/demo_results.json";

const API_URL = import.meta.env.VITE_API_URL;
const USE_MOCK = !API_URL;

const MOCK = {
  topologies: [{ id: 1, name: demoTopology.name, description: demoTopology.description, topology_json: demoTopology }],
  scenarios: [
    { id: 1, topology_id: 1, name: demoScenario.name, scenario_json: demoScenario },
    { id: 2, topology_id: 1, name: demoRouteChange.name, scenario_json: demoRouteChange },
    { id: 3, topology_id: 1, name: demoOneWay.name, scenario_json: demoOneWay },
  ],
  runs: [{
    ...demoResults,
    run_id: 1,
    scenario_id: 1,
    scenario_name: demoScenario.name,
    topology_snapshot: demoTopology,
    scenario_snapshot: demoScenario,
  }],
};

export class ApiError extends Error {
  constructor(status, detail) {
    const msg = typeof detail === "string" ? detail : detail?.message ?? `request failed (${status})`;
    super(msg);
    this.status = status;
    this.problems = detail?.problems ?? [];
  }
}

async function request(method, path) {
  let res;
  try {
    res = await fetch(`${API_URL}${path}`, { method });
  } catch {
    throw new Error(`Cannot reach the API at ${API_URL}. Is the backend running?`);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, body?.detail ?? res.statusText);
  return body;
}

const get = (path) => request("GET", path);

function notFound(what, id) {
  return Promise.reject(new Error(`${what} ${id} not found`));
}

export const isMock = USE_MOCK;

export async function listTopologies() {
  return USE_MOCK ? MOCK.topologies : get("/topologies");
}

export async function getTopology(id) {
  if (!USE_MOCK) return get(`/topologies/${id}`);
  return MOCK.topologies.find((t) => t.id === Number(id)) ?? notFound("Topology", id);
}

export async function listScenarios(topologyId) {
  if (!USE_MOCK) return get(`/topologies/${topologyId}/scenarios`);
  return MOCK.scenarios.filter((s) => s.topology_id === Number(topologyId));
}

export async function listRuns() {
  return USE_MOCK ? MOCK.runs : get("/runs");
}

export async function getRun(id) {
  if (!USE_MOCK) return get(`/runs/${id}`);
  return MOCK.runs.find((r) => r.run_id === Number(id)) ?? notFound("Run", id);
}

// Start a run; resolves to {run_id, status}. 409 = another run in progress.
export async function startRun(scenarioId) {
  if (USE_MOCK) throw new Error("Running needs the backend API (set VITE_API_URL).");
  return request("POST", `/scenarios/${scenarioId}/runs`);
}

// Small shape for polling: {run_id, status, outcome, started_at, error, ...}
export async function getRunStatus(id) {
  if (!USE_MOCK) return get(`/runs/${id}/status`);
  const run = await getRun(id);
  return { run_id: run.run_id, status: run.status, outcome: run.outcome, error: null };
}
