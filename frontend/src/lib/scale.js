// Small helpers for hand-built SVG charts.

export function linear([d0, d1], [r0, r1]) {
  const k = d1 === d0 ? 0 : (r1 - r0) / (d1 - d0);
  return (v) => r0 + (v - d0) * k;
}

// "Nice" upper bound and ticks for a 0-based axis.
export function niceTicks(max, count = 4) {
  if (!(max > 0)) return { max: 1, ticks: [0, 0.5, 1] };
  const raw = max / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const top = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = 0; v <= top + step / 2; v += step) ticks.push(+v.toFixed(6));
  return { max: top, ticks };
}

export function timeTicks(duration) {
  const step = duration <= 15 ? 2 : duration <= 40 ? 5 : 10;
  const ticks = [];
  for (let t = 0; t <= duration + 1e-9; t += step) ticks.push(t);
  return ticks;
}

// Split points into runs of non-null values, so lost samples become gaps.
export function segments(points) {
  const out = [];
  let cur = [];
  for (const p of points) {
    if (p.v == null) {
      if (cur.length) out.push(cur);
      cur = [];
    } else cur.push(p);
  }
  if (cur.length) out.push(cur);
  return out;
}

export function nearest(points, t) {
  let best = null;
  for (const p of points) if (!best || Math.abs(p.t - t) < Math.abs(best.t - t)) best = p;
  return best;
}
