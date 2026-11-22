// Data access for the whole UI. Every page goes through these functions.
//
// Week 1-2: mock mode returns the shared sample files from data/samples/.
// Week 3:   set VITE_API_URL (e.g. http://127.0.0.1:8000) in frontend/.env and
//           the same functions call B's FastAPI instead. Pages don't change.

import demoTopology from "../../../data/samples/demo_topology.json";
import demoScenario from "../../../data/samples/demo_scenario_link_failure.json";
import demoResults from "../../../data/samples/demo_results.json";

const API_URL = import.meta.env.VITE_API_URL;
const USE_MOCK = !API_URL;

const MOCK = {
  topologies: [{ id: 1, name: demoTopology.name, description: demoTopology.description, topology_json: demoTopology }],
  scenarios: [{ id: 1, topology_id: 1, name: demoScenario.name, scenario_json: demoScenario }],
  runs: [{
    ...demoResults,
    run_id: 1,
    scenario_id: 1,
    scenario_name: demoScenario.name,
    topology_snapshot: demoTopology,
    scenario_snapshot: demoScenario,
  }],
};

async function get(path) {
  const res = await fetch(`${API_URL}${path}`);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText} for ${path}`);
  return res.json();
}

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

export async function listRuns() {
  return USE_MOCK ? MOCK.runs : get("/runs");
}

export async function getRun(id) {
  if (!USE_MOCK) return get(`/runs/${id}`);
  return MOCK.runs.find((r) => r.run_id === Number(id)) ?? notFound("Run", id);
}
