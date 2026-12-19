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

// A random id kept in this browser. On the public server, everything you create
// (topologies, scenarios, runs) is saved under it, so only this browser sees it.
const VISITOR_KEY = "netreplay-visitor-id";

function makeVisitorId() {
  try {
    if (crypto.randomUUID) return crypto.randomUUID();
  } catch { /* fall through */ }
  return `v-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

export const visitorId = (() => {
  try {
    let id = localStorage.getItem(VISITOR_KEY);
    if (!id || !/^[A-Za-z0-9-]{8,64}$/.test(id)) {
      id = makeVisitorId();
      localStorage.setItem(VISITOR_KEY, id);
    }
    return id;
  } catch {
    return makeVisitorId(); // storage blocked: works until the page is reloaded
  }
})();

export class ApiError extends Error {
  constructor(status, detail) {
    const msg = typeof detail === "string" ? detail : detail?.message ?? `request failed (${status})`;
    super(msg);
    this.status = status;
    this.problems = detail?.problems ?? [];
  }
}

async function request(method, path, body) {
  let res;
  try {
    const headers = { "X-Visitor-Id": visitorId };
    res = await fetch(`${API_URL}${path}`, body === undefined ? { method, headers } : {
      method, headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error(`Cannot reach the API at ${API_URL}. Is the backend running?`);
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.status === 429) {
    throw new ApiError(429, "Too many requests in a short time. Wait a minute and try again.");
  }
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? res.statusText);
  return data;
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

// The 1 s chart rows of a run (for small previews).
export async function getRunIntervals(id) {
  if (!USE_MOCK) return get(`/runs/${id}/metrics?kind=interval`);
  const run = await getRun(id);
  return run.metrics.filter((m) => m.kind === "interval");
}

// Start a run; resolves to {run_id, status}. 409 = another run in progress.
export async function startRun(scenarioId) {
  if (USE_MOCK) throw new Error("This needs the backend, which runs Mininet on the project VM. This version shows sample data only.");
  return request("POST", `/scenarios/${scenarioId}/runs`);
}

// Small shape for polling: {run_id, status, outcome, started_at, error, ...}
export async function getRunStatus(id) {
  if (!USE_MOCK) return get(`/runs/${id}/status`);
  const run = await getRun(id);
  return { run_id: run.run_id, status: run.status, outcome: run.outcome, error: null };
}

function needsApi() {
  if (USE_MOCK) throw new Error("This needs the backend, which runs Mininet on the project VM. This version shows sample data only.");
}

// ---- week 4: editor, compare, export ----

export async function validateTopology(topology) {
  needsApi();
  return request("POST", "/topologies/validate", topology);
}

export async function saveTopology(topology, id = null) {
  needsApi();
  return id == null ? request("POST", "/topologies", topology) : request("PUT", `/topologies/${id}`, topology);
}

export async function validateScenario(topologyId, scenario) {
  needsApi();
  return request("POST", `/topologies/${topologyId}/scenarios/validate`, scenario);
}

export async function saveScenario(topologyId, scenario, id = null) {
  needsApi();
  return id == null
    ? request("POST", `/topologies/${topologyId}/scenarios`, scenario)
    : request("PUT", `/scenarios/${id}`, scenario);
}

export async function getScenario(id) {
  if (!USE_MOCK) return get(`/scenarios/${id}`);
  return MOCK.scenarios.find((s) => s.id === Number(id)) ?? notFound("Scenario", id);
}

export async function deleteTopology(id) {
  needsApi();
  return request("DELETE", `/topologies/${id}`);
}

export async function deleteScenario(id) {
  needsApi();
  return request("DELETE", `/scenarios/${id}`);
}

export async function getCompare(a, b) {
  needsApi();
  return get(`/compare?a=${Number(a)}&b=${Number(b)}`);
}

// Download links (plain <a href>); null in sample mode.
export function exportUrl(kind, ...ids) {
  if (USE_MOCK) return null;
  const [a, b] = ids.map(Number);
  const v = `visitor=${encodeURIComponent(visitorId)}`; // links can't send headers
  return {
    runJson: `${API_URL}/runs/${a}/export.json?${v}`,
    runMetricsCsv: `${API_URL}/runs/${a}/metrics.csv?${v}`,
    runEventsCsv: `${API_URL}/runs/${a}/events.csv?${v}`,
    compareCsv: `${API_URL}/compare.csv?a=${a}&b=${b}&${v}`,
  }[kind];
}

// Is this the public server (each visitor sees demos + their own work)? Asked once.
let serverInfo = null;
export function getServerInfo() {
  if (USE_MOCK) return Promise.resolve(null);
  serverInfo ??= get("/health").catch(() => { serverInfo = null; return null; });
  return serverInfo;
}

// {status, runner, public} or throws; in sample mode resolves to null.
export async function getHealth() {
  if (USE_MOCK) return null;
  return get("/health");
}
