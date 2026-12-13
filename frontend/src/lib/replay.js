// Client-side replay of a finished run: the replay time `t` moves forward and
// everything (charts, topology, events, insights) shows the run as it was at t.

import { useEffect, useRef, useState } from "react";

const TICK_MS = 100;

export function useReplay(duration) {
  const [t, setT] = useState(null); // null = replay off, show the whole run
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(2);
  const timer = useRef(null);

  useEffect(() => {
    if (!playing) return undefined;
    timer.current = setInterval(() => {
      setT((cur) => {
        const next = (cur ?? 0) + (TICK_MS / 1000) * speed;
        if (next >= duration) {
          setPlaying(false);
          return duration;
        }
        return next;
      });
    }, TICK_MS);
    return () => clearInterval(timer.current);
  }, [playing, speed, duration]);

  return {
    t,
    playing,
    speed,
    setSpeed,
    play: () => {
      if (t == null || t >= duration) setT(0);
      setPlaying(true);
    },
    pause: () => setPlaying(false),
    reset: () => {
      setPlaying(false);
      setT(null);
    },
    seek: (v) => setT(Math.min(Math.max(v, 0), duration)),
  };
}

// Links a route uses: the link from the router to the node that owns next_hop.
export function linksForRoutes(topology, routes) {
  const owner = {};
  for (const n of topology.nodes) {
    for (const i of n.interfaces ?? []) owner[i.ip.split("/")[0]] = n.id;
  }
  const ids = new Set();
  for (const r of routes) {
    const peer = owner[r.next_hop];
    const link = topology.links.find(
      (l) => (l.node_a === r.router && l.node_b === peer) || (l.node_b === r.router && l.node_a === peer)
    );
    if (link) ids.add(link.id);
  }
  return [...ids];
}

// The state of the network at time t (t = null means "end of the run").
export function networkStateAt(run, t) {
  const until = t ?? Infinity;
  const down = new Set();
  const switched = [];
  for (const e of run.events) {
    if (e.t > until) break;
    if (e.type === "link_down") down.add(e.details.link);
    if (e.type === "link_up") down.delete(e.details.link);
    if (e.type === "route_switch") switched.push(e.details);
  }
  const topo = run.topology_snapshot;
  return {
    downLinks: [...down],
    routeLinks: topo ? linksForRoutes(topo, switched) : [],
  };
}

// Insight texts start with "t = 12.0 s: ..."; the UI shows the time separately.
export function insightBody(text) {
  const body = text.replace(/^t = [\d.]+ s: /, "");
  return body.charAt(0).toUpperCase() + body.slice(1);
}
