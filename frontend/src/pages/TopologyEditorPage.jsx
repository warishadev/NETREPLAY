import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { getTopology, isMock, saveTopology, validateTopology } from "../api/client.js";
import { useDebounced } from "../lib/useDebounced.js";
import CheckPanel from "../components/CheckPanel.jsx";
import TopologyView from "../components/TopologyView.jsx";
import { ErrorBox, Loading } from "../components/Status.jsx";

const MAX_NODES = 12;
const PREFIX = { host: "h", switch: "s", router: "r" };
const ID_RE = /^[a-z0-9_-]{1,8}$/;

const BLANK = { schema_version: "1.0", name: "", description: "", nodes: [], links: [] };

// ---- pure helpers ----------------------------------------------------------

function nextId(nodes, type) {
  const used = new Set(nodes.map((n) => n.id));
  for (let i = 1; ; i++) if (!used.has(`${PREFIX[type]}${i}`)) return `${PREFIX[type]}${i}`;
}

function newNode(nodes, type) {
  const id = nextId(nodes, type);
  if (type === "switch") return { id, type };
  if (type === "host") return { id, type, interfaces: [{ name: `${id}-eth0`, ip: "" }], default_gateway: "" };
  return { id, type, interfaces: [{ name: `${id}-eth0`, ip: "" }], routes: [] };
}

function nextIntfName(node) {
  const nums = (node.interfaces ?? []).map((i) => Number(i.name.split("-eth")[1])).filter((n) => !isNaN(n));
  return `${node.id}-eth${nums.length ? Math.max(...nums) + 1 : 0}`;
}

function renameNode(topo, oldId, newId) {
  const rn = (name) => (name && name.startsWith(`${oldId}-eth`) ? `${newId}-eth${name.slice(oldId.length + 4)}` : name);
  return {
    ...topo,
    nodes: topo.nodes.map((n) =>
      n.id !== oldId ? n : { ...n, id: newId, interfaces: n.interfaces?.map((i) => ({ ...i, name: rn(i.name) })) }
    ),
    links: topo.links.map((l) => ({
      ...l,
      node_a: l.node_a === oldId ? newId : l.node_a,
      node_b: l.node_b === oldId ? newId : l.node_b,
      intf_a: l.node_a === oldId ? rn(l.intf_a) : l.intf_a,
      intf_b: l.node_b === oldId ? rn(l.intf_b) : l.intf_b,
    })),
  };
}

// The JSON that is sent: empty optional fields removed, numbers as numbers.
export function cleanTopology(t) {
  const num = (v) => (v === "" || v == null ? undefined : Number(v));
  const out = {
    schema_version: "1.0",
    name: t.name.trim(),
    ...(t.description?.trim() ? { description: t.description.trim() } : {}),
    nodes: t.nodes.map((n) => {
      if (n.type === "switch") return { id: n.id, type: n.type };
      const base = { id: n.id, type: n.type, interfaces: n.interfaces.map((i) => ({ name: i.name, ip: i.ip.trim() })) };
      if (n.type === "host") return n.default_gateway?.trim() ? { ...base, default_gateway: n.default_gateway.trim() } : base;
      return { ...base, routes: n.routes.map((r) => ({ destination: r.destination.trim(), next_hop: r.next_hop.trim() })) };
    }),
    links: t.links.map((l) => {
      const o = { id: l.id, node_a: l.node_a, node_b: l.node_b };
      if (l.intf_a) o.intf_a = l.intf_a;
      if (l.intf_b) o.intf_b = l.intf_b;
      for (const k of ["bandwidth_mbps", "delay_ms", "loss_pct"]) {
        if (num(l[k]) !== undefined) o[k] = num(l[k]);
      }
      return o;
    }),
  };
  return out;
}

// Only what can be drawn safely while the user is still typing.
function previewable(t) {
  const ok = t.nodes.filter((n, i, all) => ID_RE.test(n.id) && all.findIndex((m) => m.id === n.id) === i);
  const ids = new Set(ok.map((n) => n.id));
  const links = t.links.filter((l) => ids.has(l.node_a) && ids.has(l.node_b) && l.node_a !== l.node_b)
    .map((l, i) => ({ ...l, id: l.id || `link${i + 1}` }));
  return ok.length ? { name: t.name || "new topology", nodes: ok, links } : null;
}

// ---- page ------------------------------------------------------------------

export default function TopologyEditorPage() {
  const { id } = useParams(); // edit mode when present
  const [params] = useSearchParams();
  const from = params.get("from"); // duplicate an existing topology
  const [topo, setTopo] = useState(null);
  const [loadError, setLoadError] = useState(null);

  useEffect(() => {
    const src = id ?? from;
    if (!src) {
      setTopo(structuredClone(BLANK));
      return;
    }
    getTopology(src)
      .then((row) => {
        const t = structuredClone(row.topology_json);
        t.description ??= "";
        for (const n of t.nodes) {
          if (n.type === "host") n.default_gateway ??= "";
          if (n.type === "router") n.routes ??= [];
        }
        if (!id) t.name = `${t.name}-copy`.slice(0, 100);
        setTopo(t);
      })
      .catch(setLoadError);
  }, [id, from]);

  if (isMock) {
    return (
      <section>
        <h1>Topology editor</h1>
        <p className="muted">The editor needs the backend, which runs on the project VM. This version shows sample data only.</p>
      </section>
    );
  }
  if (loadError) return <ErrorBox error={loadError} />;
  if (!topo) return <Loading />;
  return <Editor initial={topo} topologyId={id ? Number(id) : null} />;
}

function Editor({ initial, topologyId }) {
  const [t, setT] = useState(initial);
  const [check, setCheck] = useState(null);
  const [checking, setChecking] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const [saving, setSaving] = useState(false);
  const navigate = useNavigate();

  const clean = useMemo(() => cleanTopology(t), [t]);
  const debounced = useDebounced(clean, 500);

  useEffect(() => {
    if (!debounced.nodes.length) {
      setCheck(null);
      return undefined;
    }
    let alive = true;
    setChecking(true);
    validateTopology(debounced)
      .then((r) => alive && setCheck(r))
      .catch((e) => alive && setCheck({ valid: false, message: e.message, problems: [] }))
      .finally(() => alive && setChecking(false));
    return () => {
      alive = false;
    };
  }, [debounced]);

  const update = (fn) => setT((cur) => fn(structuredClone(cur)));
  const setNode = (i, fn) => update((c) => { fn(c.nodes[i]); return c; });
  const setLink = (i, fn) => update((c) => { fn(c.links[i]); return c; });

  async function save() {
    setSaving(true);
    setSaveError(null);
    try {
      const row = await saveTopology(clean, topologyId);
      navigate(`/topologies/${row.id}`);
    } catch (e) {
      setSaveError(e);
      setSaving(false);
    }
  }

  const nodeIds = t.nodes.map((n) => n.id);
  const usedIntfs = new Set(t.links.flatMap((l) => [l.intf_a, l.intf_b]).filter(Boolean));
  const preview = previewable(t);

  return (
    <section>
      <h1>{topologyId ? `Edit topology #${topologyId}` : "New topology"}</h1>
      <div className="editor">
        <div className="editor-form">
          <fieldset>
            <legend>About</legend>
            <label>Name <input value={t.name} maxLength={100} onChange={(e) => update((c) => { c.name = e.target.value; return c; })} /></label>
            <label>Description <textarea rows={2} value={t.description} onChange={(e) => update((c) => { c.description = e.target.value; return c; })} /></label>
          </fieldset>

          <fieldset>
            <legend>Nodes ({t.nodes.length}/{MAX_NODES})</legend>
            {t.nodes.map((n, i) => (
              <div key={i} className={`node-card node-${n.type}`}>
                <div className="row">
                  <span className="type-tag">{n.type}</span>
                  <label className="inline">Name
                    <input className={ID_RE.test(n.id) ? "" : "bad"} value={n.id} maxLength={8} size={9}
                           onChange={(e) => {
                             const v = e.target.value.toLowerCase();
                             if (t.nodes.some((m, k) => k !== i && m.id === v)) return; // names must stay unique
                             setT((cur) => renameNode(cur, n.id, v));
                           }}
                           title="lowercase letters, digits, _ or -, up to 8 characters" />
                  </label>
                  <button className="link-button danger" onClick={() => update((c) => {
                    c.links = c.links.filter((l) => l.node_a !== n.id && l.node_b !== n.id);
                    c.nodes.splice(i, 1);
                    return c;
                  })}>Remove</button>
                </div>
                {n.type !== "switch" && (
                  <div className="sub">
                    {n.interfaces.map((intf, j) => (
                      <div key={j} className="row">
                        <code className="intf">{intf.name}</code>
                        <input placeholder="IP/prefix, e.g. 10.0.1.1/24" value={intf.ip} size={18}
                               onChange={(e) => setNode(i, (nn) => { nn.interfaces[j].ip = e.target.value; })} />
                        {n.type === "router" && n.interfaces.length > 1 && (
                          <button className="link-button danger" onClick={() => update((c) => {
                            const name = c.nodes[i].interfaces[j].name;
                            c.nodes[i].interfaces.splice(j, 1);
                            for (const l of c.links) {
                              if (l.intf_a === name) l.intf_a = "";
                              if (l.intf_b === name) l.intf_b = "";
                            }
                            return c;
                          })}>✕</button>
                        )}
                      </div>
                    ))}
                    {n.type === "router" && n.interfaces.length < 8 && (
                      <button className="link-button" onClick={() => setNode(i, (nn) => { nn.interfaces.push({ name: nextIntfName(nn), ip: "" }); })}>
                        + interface
                      </button>
                    )}
                    {n.type === "host" && (
                      <label className="inline">Default gateway
                        <input placeholder="e.g. 10.0.1.254" size={14} value={n.default_gateway}
                               onChange={(e) => setNode(i, (nn) => { nn.default_gateway = e.target.value; })} />
                      </label>
                    )}
                    {n.type === "router" && (
                      <div className="routes">
                        <span className="muted">Static routes</span>
                        {n.routes.map((r, j) => (
                          <div key={j} className="row">
                            <input placeholder="destination, e.g. 10.0.2.0/24" size={18} value={r.destination}
                                   onChange={(e) => setNode(i, (nn) => { nn.routes[j].destination = e.target.value; })} />
                            via
                            <input placeholder="next hop, e.g. 10.0.12.2" size={14} value={r.next_hop}
                                   onChange={(e) => setNode(i, (nn) => { nn.routes[j].next_hop = e.target.value; })} />
                            <button className="link-button danger" onClick={() => setNode(i, (nn) => { nn.routes.splice(j, 1); })}>✕</button>
                          </div>
                        ))}
                        <button className="link-button" onClick={() => setNode(i, (nn) => { nn.routes.push({ destination: "", next_hop: "" }); })}>+ route</button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
            <div className="row">
              {["host", "switch", "router"].map((type) => (
                <button key={type} className="secondary small" disabled={t.nodes.length >= MAX_NODES}
                        onClick={() => update((c) => { c.nodes.push(newNode(c.nodes, type)); return c; })}>
                  + {type}
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend>Links ({t.links.length})</legend>
            {t.links.length > 0 && (
              <table className="link-table">
                <thead>
                  <tr><th>Id</th><th>From</th><th>Interface</th><th>To</th><th>Interface</th><th>Mbps</th><th>Delay ms</th><th>Loss %</th><th /></tr>
                </thead>
                <tbody>
                  {t.links.map((l, i) => (
                    <tr key={i}>
                      <td><input size={8} value={l.id} maxLength={17} placeholder="auto"
                                 onChange={(e) => setLink(i, (ll) => { ll.id = e.target.value.toLowerCase(); })} /></td>
                      {["a", "b"].map((end) => {
                        const nodeKey = `node_${end}`, intfKey = `intf_${end}`;
                        const node = t.nodes.find((n) => n.id === l[nodeKey]);
                        const free = (node?.interfaces ?? []).filter((x) => !usedIntfs.has(x.name) || x.name === l[intfKey]);
                        return [
                          <td key={`n${end}`}>
                            <select value={l[nodeKey]} onChange={(e) => update((c) => {
                              const ll = c.links[i];
                              ll[nodeKey] = e.target.value;
                              const nn = c.nodes.find((x) => x.id === e.target.value);
                              const used = new Set(c.links.flatMap((x) => [x.intf_a, x.intf_b]));
                              ll[intfKey] = nn?.type === "switch" ? "" : (nn?.interfaces.find((x) => !used.has(x.name))?.name ?? "");
                              if (!ll.id && ll.node_a && ll.node_b) {
                                let base = `${ll.node_a}-${ll.node_b}`.slice(0, 17), cand = base, k = 2;
                                while (c.links.some((x, xi) => xi !== i && x.id === cand)) cand = `${base}`.slice(0, 15) + `-${k++}`;
                                ll.id = cand;
                              }
                              return c;
                            })}>
                              <option value="">—</option>
                              {nodeIds.map((nid) => <option key={nid} value={nid}>{nid}</option>)}
                            </select>
                          </td>,
                          <td key={`i${end}`}>
                            {node?.type === "switch" ? <span className="muted">port (auto)</span> : (
                              <select value={l[intfKey]} onChange={(e) => setLink(i, (ll) => { ll[intfKey] = e.target.value; })}>
                                <option value="">—</option>
                                {free.map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}
                              </select>
                            )}
                          </td>,
                        ];
                      })}
                      {["bandwidth_mbps", "delay_ms", "loss_pct"].map((k) => (
                        <td key={k}><input type="number" min="0" step="any" size={4} className="num-input" value={l[k] ?? ""}
                                           onChange={(e) => setLink(i, (ll) => { ll[k] = e.target.value; })} /></td>
                      ))}
                      <td><button className="link-button danger" onClick={() => update((c) => { c.links.splice(i, 1); return c; })}>✕</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <button className="secondary small" disabled={t.nodes.length < 2}
                    onClick={() => update((c) => { c.links.push({ id: "", node_a: "", intf_a: "", node_b: "", intf_b: "", bandwidth_mbps: "", delay_ms: "", loss_pct: "" }); return c; })}>
              + link
            </button>
            <p className="muted small-note">Empty bandwidth/delay/loss = not shaped. Router-to-router links usually get their own small subnet (e.g. /30).</p>
          </fieldset>
        </div>

        <div className="editor-side">
          <CheckPanel check={check} checking={checking} />
          <button className="primary" disabled={saving || !check?.valid || checking || !t.name.trim()} onClick={save}>
            {saving ? "Saving…" : topologyId ? "Save changes" : "Save topology"}
          </button>
          {!t.name.trim() && <p className="muted small-note">Give the topology a name to save it.</p>}
          {saveError && (
            <div className="error-box">
              {saveError.message}
              {saveError.problems?.length > 0 && (
                <ul>{saveError.problems.map((p, i) => <li key={i}>{p.field ? `${p.field}: ` : ""}{p.message}</li>)}</ul>
              )}
            </div>
          )}
          {preview && (
            <div className="editor-preview">
              <TopologyView topology={preview} compact />
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
