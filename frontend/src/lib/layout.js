// Deterministic force-directed layout for small topologies (<= 12 nodes).
// Same input always gives the same picture, so screenshots and the demo
// stay stable. Returns { [nodeId]: { x, y } } inside a width x height box.

export function layoutTopology(topology, width = 800, height = 460, pad = 60) {
  const nodes = topology.nodes.map((n) => n.id);
  const type = Object.fromEntries(topology.nodes.map((nd) => [nd.id, nd.type]));
  // Core links (router/switch to router) are drawn longer than access links to
  // hosts, so the interesting part of the network gets the most room.
  const edges = topology.links.map((l) => {
    const core = type[l.node_a] !== "host" && type[l.node_b] !== "host"
      && (type[l.node_a] === "router" || type[l.node_b] === "router");
    return [l.node_a, l.node_b, core ? 1.6 : 0.7];
  });
  const n = nodes.length;
  const pos = {};

  // Start on a circle, in file order.
  nodes.forEach((id, i) => {
    const a = (2 * Math.PI * i) / n;
    pos[id] = { x: Math.cos(a) * 200, y: Math.sin(a) * 200 };
  });

  const k = Math.sqrt((width * height) / n) * 0.6; // ideal edge length
  let temp = 120;
  for (let iter = 0; iter < 400; iter++) {
    const disp = Object.fromEntries(nodes.map((id) => [id, { x: 0, y: 0 }]));

    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = pos[nodes[i]], b = pos[nodes[j]];
        let dx = a.x - b.x, dy = a.y - b.y;
        const d = Math.max(Math.hypot(dx, dy), 0.01);
        const f = (k * k) / d; // repulsion
        dx = (dx / d) * f; dy = (dy / d) * f;
        disp[nodes[i]].x += dx; disp[nodes[i]].y += dy;
        disp[nodes[j]].x -= dx; disp[nodes[j]].y -= dy;
      }
    }
    for (const [u, v, len] of edges) {
      const a = pos[u], b = pos[v];
      let dx = a.x - b.x, dy = a.y - b.y;
      const d = Math.max(Math.hypot(dx, dy), 0.01);
      const f = (d * d) / (k * len); // attraction
      dx = (dx / d) * f; dy = (dy / d) * f;
      disp[u].x -= dx; disp[u].y -= dy;
      disp[v].x += dx; disp[v].y += dy;
    }
    for (const id of nodes) {
      const d = Math.max(Math.hypot(disp[id].x, disp[id].y), 0.01);
      pos[id].x += (disp[id].x / d) * Math.min(d, temp);
      pos[id].y += (disp[id].y / d) * Math.min(d, temp);
    }
    temp = Math.max(temp * 0.985, 1);
  }

  // Scale into the box.
  const xs = nodes.map((id) => pos[id].x), ys = nodes.map((id) => pos[id].y);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const sx = (width - 2 * pad) / Math.max(maxX - minX, 1);
  const sy = (height - 2 * pad) / Math.max(maxY - minY, 1);
  // Scale each axis on its own (limited to 2.5x apart) so long, thin
  // networks still use the full height and small loops stay readable.
  const scaleX = Math.min(sx, sy * 2.5), scaleY = Math.min(sy, sx * 2.5);
  const offX = (width - (maxX - minX) * scaleX) / 2, offY = (height - (maxY - minY) * scaleY) / 2;
  const out = {};
  for (const id of nodes) {
    out[id] = { x: offX + (pos[id].x - minX) * scaleX, y: offY + (pos[id].y - minY) * scaleY };
  }
  return out;
}
