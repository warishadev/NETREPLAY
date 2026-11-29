import { useMemo, useState } from "react";
import { layoutTopology } from "../lib/layout.js";

const W = 800;
const H = 460;

function linkLabel(l) {
  const parts = [];
  if (l.bandwidth_mbps != null) parts.push(`${l.bandwidth_mbps} Mbps`);
  if (l.delay_ms != null) parts.push(`${l.delay_ms} ms`);
  if (l.loss_pct) parts.push(`${l.loss_pct}% loss`);
  return parts.join(" · ");
}

function NodeShape({ node, x, y, selected, onSelect }) {
  const cls = `topo-node topo-${node.type}${selected ? " is-selected" : ""}`;
  const shape =
    node.type === "switch" ? (
      <rect x={x - 22} y={y - 16} width={44} height={32} rx={4} />
    ) : node.type === "router" ? (
      <circle cx={x} cy={y} r={24} />
    ) : (
      <rect x={x - 19} y={y - 19} width={38} height={38} rx={8} />
    );
  return (
    <g className={cls} onClick={() => onSelect(node.id)} role="button" tabIndex={0}
       onKeyDown={(e) => e.key === "Enter" && onSelect(node.id)}>
      {shape}
      <text x={x} y={y + 4} textAnchor="middle" className="topo-node-label">{node.id}</text>
    </g>
  );
}

// Read-only topology drawing. `highlightLinks` (ids) are drawn emphasised,
// `downLinks` (ids) are drawn as failed; both are used later by replay.
// `compact`: drawing only (no side panel), for narrow places like the run page.
export default function TopologyView({ topology, highlightLinks = [], downLinks = [], compact = false }) {
  const pos = useMemo(() => layoutTopology(topology, W, H), [topology]);
  const [selected, setSelected] = useState(null);
  const selectedNode = topology.nodes.find((n) => n.id === selected);

  return (
    <div className={`topo-wrap${compact ? " is-compact" : ""}`}>
      <svg viewBox={`0 0 ${W} ${H}`} className="topo-svg" aria-label={`Topology ${topology.name}`}>
        {topology.links.map((l) => {
          const a = pos[l.node_a], b = pos[l.node_b];
          const cls = ["topo-link",
            highlightLinks.includes(l.id) && "is-highlight",
            downLinks.includes(l.id) && "is-down"].filter(Boolean).join(" ");
          const label = linkLabel(l);
          return (
            <g key={l.id} className={cls}>
              <line x1={a.x} y1={a.y} x2={b.x} y2={b.y}>
                <title>{`${l.id}${label ? ` (${label})` : ""}`}</title>
              </line>
              {label && (
                <text x={(a.x + b.x) / 2} y={(a.y + b.y) / 2 - 6} textAnchor="middle" className="topo-link-label">
                  {label}
                </text>
              )}
            </g>
          );
        })}
        {topology.nodes.map((n) => (
          <NodeShape key={n.id} node={n} x={pos[n.id].x} y={pos[n.id].y}
                     selected={n.id === selected} onSelect={setSelected} />
        ))}
      </svg>

      {!compact && <div className="topo-side">
        <div className="legend">
          <span><i className="lg lg-host" /> Host</span>
          <span><i className="lg lg-switch" /> Switch</span>
          <span><i className="lg lg-router" /> Router</span>
        </div>
        {selectedNode ? (
          <div className="node-detail">
            <h3>{selectedNode.id} <small>{selectedNode.type}</small></h3>
            {selectedNode.interfaces?.length > 0 && (
              <table>
                <thead><tr><th>Interface</th><th>IP</th></tr></thead>
                <tbody>
                  {selectedNode.interfaces.map((i) => (
                    <tr key={i.name}><td>{i.name}</td><td>{i.ip}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
            {selectedNode.default_gateway && <p>Gateway: {selectedNode.default_gateway}</p>}
            {selectedNode.routes?.length > 0 && (
              <>
                <h4>Static routes</h4>
                <table>
                  <thead><tr><th>Destination</th><th>Next hop</th></tr></thead>
                  <tbody>
                    {selectedNode.routes.map((r) => (
                      <tr key={r.destination}><td>{r.destination}</td><td>{r.next_hop}</td></tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
            {selectedNode.type === "switch" && <p>Layer-2 switch, no IP configuration.</p>}
          </div>
        ) : (
          <p className="muted">Click a node to see its interfaces and routes.</p>
        )}
      </div>}
    </div>
  );
}
