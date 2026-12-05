import { useRef, useState } from "react";
import { linear, nearest, niceTicks, segments, timeTicks } from "../../lib/scale.js";
import { CHART_W } from "./TimeSeriesChart.jsx";

const H = 190;
const M = { l: 52, r: 70, t: 16, b: 26 };

// Two (or more) runs of one measure on one shared axis. Identity is never
// colour-alone: legend + a direct label at each line's end + dashed 2nd line.
export default function OverlayChart({ title, unit, series, duration, format = (v) => v.toFixed(1), yMaxHint = 0 }) {
  const ref = useRef(null);
  const [hoverT, setHoverT] = useState(null);
  const all = series.flatMap((s) => s.points.map((p) => p.v)).filter((v) => v != null);
  const { max: yMax, ticks } = niceTicks(Math.max(yMaxHint, ...all, 0));
  const x = linear([0, duration], [M.l, CHART_W - M.r]);
  const y = linear([0, yMax], [H - M.b, M.t]);

  function move(e) {
    const b = ref.current.getBoundingClientRect();
    const px = ((e.clientX - b.left) / b.width) * CHART_W;
    const t = ((px - M.l) / (CHART_W - M.l - M.r)) * duration;
    setHoverT(t < 0 || t > duration ? null : t);
  }

  const lasts = series.map((s) => [...s.points].reverse().find((p) => p.v != null)).map((p) => (p ? y(p.v) : null));
  // keep the two end labels apart
  if (lasts.length === 2 && lasts[0] != null && lasts[1] != null && Math.abs(lasts[0] - lasts[1]) < 14) {
    const mid = (lasts[0] + lasts[1]) / 2;
    const up = lasts[0] <= lasts[1] ? 0 : 1;
    lasts[up] = mid - 7;
    lasts[1 - up] = mid + 7;
  }

  return (
    <figure className="chart">
      <figcaption>
        {title} <span>({unit})</span>
        <span className="legend-inline">
          {series.map((s) => (
            <span key={s.label}>
              <svg width="22" height="8" aria-hidden="true">
                <line x1="1" x2="21" y1="4" y2="4" stroke={s.color} strokeWidth="2.5"
                      strokeDasharray={s.dashed ? "5 3" : undefined} />
              </svg>
              {s.label}
            </span>
          ))}
        </span>
      </figcaption>
      <svg ref={ref} viewBox={`0 0 ${CHART_W} ${H}`} role="img" aria-label={`${title}: ${series.map((s) => s.label).join(" vs ")}`}
           onMouseMove={move} onMouseLeave={() => setHoverT(null)}>
        {ticks.map((v) => (
          <g key={v}>
            <line className="chart-grid" x1={M.l} x2={CHART_W - M.r} y1={y(v)} y2={y(v)} />
            <text className="chart-tick" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
          </g>
        ))}
        {timeTicks(duration).map((t) => (
          <text key={t} className="chart-tick" x={x(t)} y={H - 8} textAnchor="middle">{t}s</text>
        ))}
        <line className="chart-axis" x1={M.l} x2={CHART_W - M.r} y1={H - M.b} y2={H - M.b} />
        {series.map((s) =>
          segments(s.points).map((seg, i) => (
            <polyline key={`${s.label}-${i}`} fill="none" stroke={s.color} strokeWidth="2"
                      strokeDasharray={s.dashed ? "6 4" : undefined} strokeLinejoin="round"
                      points={seg.map((p) => `${x(p.t)},${y(p.v)}`).join(" ")} />
          )))}
        {series.map((s, i) => lasts[i] != null && (
          <text key={s.label} className="chart-endlabel" x={CHART_W - M.r + 6} y={lasts[i] + 4}>{s.short ?? s.label}</text>
        ))}
        {hoverT != null && (
          <g className="chart-hover">
            <line x1={x(hoverT)} x2={x(hoverT)} y1={M.t} y2={H - M.b} />
            {series.map((s) => {
              const p = nearest(s.points, hoverT);
              return p && p.v != null ? (
                <circle key={s.label} cx={x(p.t)} cy={y(p.v)} r={4.5} style={{ fill: s.color, stroke: "#fff", strokeWidth: 2 }} />
              ) : null;
            })}
            <HoverBox x={x(hoverT)} lines={[`t ${hoverT.toFixed(1)} s`, ...series.map((s) => {
              const p = nearest(s.points, hoverT);
              return `${s.short ?? s.label}: ${p && p.v != null ? `${format(p.v)} ${unit}` : "no data"}`;
            })]} />
          </g>
        )}
        <rect x={M.l} y={0} width={CHART_W - M.l - M.r} height={H} fill="transparent" />
      </svg>
    </figure>
  );
}

function HoverBox({ x, lines }) {
  const w = Math.max(...lines.map((l) => l.length)) * 6.6 + 16;
  const h = lines.length * 16 + 8;
  const left = x + 10 + w > CHART_W ? x - 10 - w : x + 10;
  return (
    <g className="chart-tooltip" transform={`translate(${left}, ${M.t + 2})`}>
      <rect width={w} height={h} rx={4} />
      {lines.map((l, i) => <text key={i} x={8} y={16 + i * 16}>{l}</text>)}
    </g>
  );
}
