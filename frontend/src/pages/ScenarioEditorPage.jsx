import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { getScenario, getTopology, isMock, saveScenario, validateScenario } from "../api/client.js";
import { useDebounced } from "../lib/useDebounced.js";
import CheckPanel from "../components/CheckPanel.jsx";
import TopologyView from "../components/TopologyView.jsx";
import { ErrorBox, Loading } from "../components/Status.jsx";

// Form values are kept as strings while editing; cleanScenario() makes the JSON.
// Two host pairs whose ends are on different networks, so traffic crosses routers.
function pickPairs(topo) {
  const hosts = topo.nodes.filter((n) => n.type === "host");
  const pairs = [];
  const used = new Set();
  for (const a of hosts) {
    if (used.has(a.id)) continue;
    const b = hosts.find((h) => !used.has(h.id) && h.id !== a.id && !sameSubnet(a.interfaces[0].ip, h.interfaces[0].ip.split("/")[0]));
    if (b) {
      pairs.push([a.id, b.id]);
      used.add(a.id).add(b.id);
    }
  }
  const ids = hosts.map((h) => h.id);
  return [pairs[0] ?? [ids[0] ?? "", ids[1] ?? ""], pairs[1] ?? [ids[2] ?? "", ids[3] ?? ""]];
}

function defaults(topo) {
  const [[ps, pd], [ic, is]] = pickPairs(topo);
  return {
    name: "", description: "", type: "link_failure", duration_s: "30",
    ping_src: ps, ping_dst: pd, iperf_client: ic, iperf_server: is,
    target_link: "", failure_at_s: "10", failover_delay_s: "2", restore_link_at_s: "",
    change_at_s: "10", routes: [{ router: "", destination: "", next_hop: "" }],
  };
}

function fromScenario(s) {
  return {
    name: s.name, description: s.description ?? "", type: s.type, duration_s: String(s.duration_s),
    ping_src: s.traffic.ping.src, ping_dst: s.traffic.ping.dst,
    iperf_client: s.traffic.iperf.client, iperf_server: s.traffic.iperf.server,
    target_link: s.target_link ?? "", failure_at_s: String(s.failure_at_s ?? 10),
    failover_delay_s: String(s.failover_delay_s ?? 2), restore_link_at_s: s.restore_link_at_s != null ? String(s.restore_link_at_s) : "",
    change_at_s: String(s.change_at_s ?? 10),
    routes: structuredClone(s.backup_routes ?? s.route_changes ?? []),
  };
}

export function cleanScenario(f) {
  const num = (v) => (v === "" ? undefined : Number(v));
  const routes = f.routes
    .filter((r) => r.router || r.destination || r.next_hop)
    .map((r) => ({ router: r.router, destination: r.destination.trim(), next_hop: r.next_hop.trim() }));
  const s = {
    schema_version: "1.0", name: f.name.trim(), type: f.type, duration_s: num(f.duration_s),
    traffic: { ping: { src: f.ping_src, dst: f.ping_dst }, iperf: { client: f.iperf_client, server: f.iperf_server } },
  };
  if (f.description.trim()) s.description = f.description.trim();
  if (f.type === "link_failure") {
    Object.assign(s, { target_link: f.target_link, failure_at_s: num(f.failure_at_s),
                       failover_delay_s: num(f.failover_delay_s), backup_routes: routes });
    if (num(f.restore_link_at_s) !== undefined) s.restore_link_at_s = num(f.restore_link_at_s);
  } else {
    Object.assign(s, { change_at_s: num(f.change_at_s), route_changes: routes });
  }
  return s;
}

export default function ScenarioEditorPage() {
  const { id: topologyId, scenarioId } = useParams();
  const [params] = useSearchParams();
  const from = params.get("from");
  const [state, setState] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const load = async () => {
      const topo = (await getTopology(topologyId)).topology_json;
      const src = scenarioId ?? from;
      if (!src) return { topo, form: defaults(topo) };
      const s = (await getScenario(src)).scenario_json;
      const form = fromScenario(s);
      if (!scenarioId) form.name = `${form.name} (copy)`.slice(0, 100);
      return { topo, form };
    };
    load().then(setState).catch(setError);
  }, [topologyId, scenarioId, from]);

  if (isMock) {
    return <section><h1>Scenario editor</h1><p className="muted">The editor needs the backend, which runs on the project VM. This version shows sample data only.</p></section>;
  }
  if (error) return <ErrorBox error={error} />;
  if (!state) return <Loading />;
  return <ScenarioForm topo={state.topo} initial={state.form} topologyId={Number(topologyId)}
                       scenarioId={scenarioId ? Number(scenarioId) : null} />;
}

function ScenarioForm({ topo, initial, topologyId, scenarioId }) {
  const [f, setF] = useState(initial);
  const [check, setCheck] = useState(null);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const navigate = useNavigate();

  const hosts = topo.nodes.filter((n) => n.type === "host").map((n) => n.id);
  const routers = topo.nodes.filter((n) => n.type === "router");
  const clean = useMemo(() => cleanScenario(f), [f]);
  const debounced = useDebounced(clean, 500);

  useEffect(() => {
    let alive = true;
    setChecking(true);
    validateScenario(topologyId, { ...debounced, name: debounced.name || "unnamed" })
      .then((r) => alive && setCheck(r))
      .catch((e) => alive && setCheck({ valid: false, message: e.message, problems: [] }))
      .finally(() => alive && setChecking(false));
    return () => { alive = false; };
  }, [debounced, topologyId]);

  const set = (k) => (e) => setF((cur) => ({ ...cur, [k]: e.target.value }));
  const setRoute = (i, k) => (e) => setF((cur) => {
    const routes = structuredClone(cur.routes);
    routes[i][k] = e.target.value;
    return { ...cur, routes };
  });

  async function save() {
    setSaving(true);
    setSaveError(null);
    try {
      await saveScenario(topologyId, clean, scenarioId);
      navigate(`/topologies/${topologyId}`);
    } catch (e) {
      setSaveError(e);
      setSaving(false);
    }
  }

  const hostSelect = (k) => (
    <select value={f[k]} onChange={set(k)}>
      <option value="">—</option>
      {hosts.map((h) => <option key={h} value={h}>{h}</option>)}
    </select>
  );
  const failure = f.type === "link_failure";

  return (
    <section>
      <h1>{scenarioId ? `Edit scenario #${scenarioId}` : "New scenario"} <small className="muted">on {topo.name}</small></h1>
      <div className="editor">
        <div className="editor-form">
          <fieldset>
            <legend>About</legend>
            <label>Name <input value={f.name} maxLength={100} onChange={set("name")} /></label>
            <label>Description <textarea rows={2} value={f.description} onChange={set("description")} /></label>
            <label>Type
              <select value={f.type} onChange={set("type")}>
                <option value="link_failure">Link failure (cut a link, then install backup routes)</option>
                <option value="route_change">Route change (switch routes, no failure)</option>
              </select>
            </label>
            <label className="inline">Duration (s) <input type="number" min="10" max="120" className="num-input" value={f.duration_s} onChange={set("duration_s")} /></label>
          </fieldset>

          <fieldset>
            <legend>Traffic (two separate host pairs)</legend>
            <div className="row">ping every 0.2 s: {hostSelect("ping_src")} → {hostSelect("ping_dst")}</div>
            <div className="row">iperf3 (TCP): {hostSelect("iperf_client")} → {hostSelect("iperf_server")}</div>
          </fieldset>

          <fieldset>
            <legend>{failure ? "Failure" : "Route change"}</legend>
            {failure ? (
              <>
                <label className="inline">Cut link
                  <select value={f.target_link} onChange={set("target_link")}>
                    <option value="">—</option>
                    {topo.links.map((l) => <option key={l.id} value={l.id}>{l.id} ({l.node_a}–{l.node_b})</option>)}
                  </select>
                </label>
                <div className="row">
                  <label className="inline">at (s) <input type="number" min="8" step="0.5" className="num-input" value={f.failure_at_s} onChange={set("failure_at_s")} /></label>
                  <label className="inline">failover delay (s) <input type="number" min="0" step="0.5" className="num-input" value={f.failover_delay_s} onChange={set("failover_delay_s")} /></label>
                  <label className="inline">bring link back at (s, optional) <input type="number" min="0" step="0.5" className="num-input" value={f.restore_link_at_s} onChange={set("restore_link_at_s")} /></label>
                </div>
              </>
            ) : (
              <label className="inline">Change routes at (s) <input type="number" min="8" step="0.5" className="num-input" value={f.change_at_s} onChange={set("change_at_s")} /></label>
            )}
            <p className="muted">{failure ? "Backup routes installed after the failover delay" : "Routes to install"} (both directions!):</p>
            {f.routes.map((r, i) => {
              const router = routers.find((x) => x.id === r.router);
              return (
                <div key={i} className="row">
                  <select value={r.router} onChange={setRoute(i, "router")}>
                    <option value="">router</option>
                    {routers.map((x) => <option key={x.id} value={x.id}>{x.id}</option>)}
                  </select>
                  <input placeholder="destination, e.g. 10.0.2.0/24" size={18} value={r.destination} onChange={setRoute(i, "destination")} />
                  via
                  <input placeholder="next hop" size={14} value={r.next_hop} onChange={setRoute(i, "next_hop")}
                         list={router ? `nh-${i}` : undefined} />
                  {router && (
                    <datalist id={`nh-${i}`}>
                      {neighbourAddresses(topo, router).map((ip) => <option key={ip} value={ip} />)}
                    </datalist>
                  )}
                  <button className="link-button danger" onClick={() => setF((cur) => ({ ...cur, routes: cur.routes.filter((_, k) => k !== i) }))}>✕</button>
                </div>
              );
            })}
            <button className="link-button" onClick={() => setF((cur) => ({ ...cur, routes: [...cur.routes, { router: "", destination: "", next_hop: "" }] }))}>+ route</button>
          </fieldset>
        </div>

        <div className="editor-side">
          <CheckPanel check={check} checking={checking} />
          <button className="primary" disabled={saving || checking || !check?.valid || !f.name.trim()} onClick={save}>
            {saving ? "Saving…" : scenarioId ? "Save changes" : "Save scenario"}
          </button>
          {!f.name.trim() && <p className="muted small-note">Give the scenario a name to save it.</p>}
          {saveError && <div className="error-box">{saveError.message}</div>}
          <div className="editor-preview">
            <TopologyView topology={topo} compact highlightLinks={failure && f.target_link ? [f.target_link] : []} />
          </div>
        </div>
      </div>
    </section>
  );
}

// Addresses of the router's direct neighbours: the useful next hops.
function neighbourAddresses(topo, router) {
  const nets = router.interfaces.map((i) => i.ip);
  const out = [];
  for (const n of topo.nodes) {
    if (n.id === router.id) continue;
    for (const i of n.interfaces ?? []) {
      const ip = i.ip.split("/")[0];
      if (nets.some((cidr) => sameSubnet(cidr, ip))) out.push(ip);
    }
  }
  return out;
}

function sameSubnet(cidr, ip) {
  const [base, len] = cidr.split("/");
  const toInt = (s) => s.split(".").reduce((a, o) => (a << 8) + Number(o), 0) >>> 0;
  const mask = len === "0" ? 0 : (~0 << (32 - Number(len))) >>> 0;
  return ((toInt(base) & mask) >>> 0) === ((toInt(ip) & mask) >>> 0);
}
