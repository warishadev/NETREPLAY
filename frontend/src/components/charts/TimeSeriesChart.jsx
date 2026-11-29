import { useRef } from "react";
import { linear, nearest, niceTicks, segments, timeTicks } from "../../lib/scale.js";

export const CHART_W = 760;
const BASE_H = 160;
const LABEL_ROW = 14;

const EVENT_LABEL = {
  link_down: "link down",
  route_switch: "route switch",
  recovery_detected: "recovered",
  link_up: "link up",
};

// One measure over time. `points` = [{t, v}] (v null = no value -> gap).
// kind "line" draws a 2px line with gaps; kind "bar" draws one bar per point
// for the second ending at t. `hoverT` / `onHover` are shared by all charts on
// the run page so the crosshair moves together.
export default function TimeSeriesChart({
  title, unit, points, kind = "line", duration, markers = [], band = null,
  hoverT, onHover, format = (v) => v.toFixed(1), yMaxHint = 0, nullLabel = "no reply",
  showMarkerLabels = false, cursorT = null,
}) {
  const svgRef = useRef(null);
  // Event labels sit on their own rows above the plot so close events never overlap.
  const labelled = showMarkerLabels ? markers.filter((m) => m.label !== false) : [];
  const M = { l: 52, r: 16, t: 14 + labelled.length * LABEL_ROW, b: 26 };
  const H = BASE_H + labelled.length * LABEL_ROW;
  const values = points.map((p) => p.v).filter((v) => v != null);
  const { max: yMax, ticks: yTicks } = niceTicks(Math.max(yMaxHint, ...values, 0));
  const x = linear([0, duration], [M.l, CHART_W - M.r]);
  const y = linear([0, yMax], [H - M.b, M.t]);
  const xTicks = timeTicks(duration);

  const hovered = hoverT == null ? null : nearest(points, kind === "bar" ? Math.ceil(hoverT) : hoverT);

  function handleMove(e) {
    const box = svgRef.current.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * CHART_W;
    const t = ((px - M.l) / (CHART_W - M.l - M.r)) * duration;
    onHover?.(t < 0 || t > duration ? null : t);
  }

  const barW = Math.max(2, x(1) - x(0) - 2); // 2px surface gap between bars

  return (
    <figure className="chart">
      <figcaption>{title} <span>({unit})</span></figcaption>
      <svg ref={svgRef} viewBox={`0 0 ${CHART_W} ${H}`} role="img"
           aria-label={`${title} over time`} onMouseMove={handleMove} onMouseLeave={() => onHover?.(null)}>
        {band && (
          <rect className="chart-band" x={x(band[0])} y={M.t} width={Math.max(0, x(band[1]) - x(band[0]))}
                height={H - M.t - M.b} />
        )}
        {yTicks.map((v) => (
          <g key={v}>
            <line className="chart-grid" x1={M.l} x2={CHART_W - M.r} y1={y(v)} y2={y(v)} />
            <text className="chart-tick" x={M.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} className="chart-tick" x={x(t)} y={H - 8} textAnchor="middle">{t}s</text>
        ))}

        {kind === "line" &&
          segments(points).map((seg, i) =>
            seg.length === 1 ? (
              <circle key={i} className="chart-dot" cx={x(seg[0].t)} cy={y(seg[0].v)} r={2} />
            ) : (
              <polyline key={i} className="chart-line"
                        points={seg.map((p) => `${x(p.t)},${y(p.v)}`).join(" ")} />
            ))}
        {kind === "bar" &&
          points.filter((p) => p.v != null && p.v > 0).map((p) => {
            const top = y(p.v), h = H - M.b - top, r = Math.min(4, h / 2, barW / 2);
            const x0 = x(p.t - 1) + 1;
            // rounded data end at the top, square at the baseline
            const d = `M${x0},${H - M.b} V${top + r} Q${x0},${top} ${x0 + r},${top} ` +
                      `H${x0 + barW - r} Q${x0 + barW},${top} ${x0 + barW},${top + r} V${H - M.b} Z`;
            return <path key={p.t} className="chart-bar" d={d} />;
          })}

        <line className="chart-axis" x1={M.l} x2={CHART_W - M.r} y1={H - M.b} y2={H - M.b} />

        {markers.map((m, i) => {
          const row = labelled.indexOf(m);
          const labelY = 12 + row * LABEL_ROW;
          return (
            <g key={i} className="chart-marker">
              <line x1={x(m.t)} x2={x(m.t)} y1={row >= 0 ? labelY + 3 : M.t} y2={H - M.b} />
              {row >= 0 && (
                <text x={x(m.t) + 4} y={labelY}>
                  {EVENT_LABEL[m.type] ?? m.type} · {m.t.toFixed(1)} s
                </text>
              )}
            </g>
          );
        })}

        {cursorT != null && (
          <line className="chart-cursor" x1={x(cursorT)} x2={x(cursorT)} y1={M.t} y2={H - M.b} />
        )}

        {hoverT != null && hovered && (
          <g className="chart-hover">
            <line x1={x(hoverT)} x2={x(hoverT)} y1={M.t} y2={H - M.b} />
            {hovered.v != null && kind === "line" && (
              <circle cx={x(hovered.t)} cy={y(hovered.v)} r={4.5} />
            )}
            <Tooltip x={x(hoverT)} top={M.t + 4} text={`t ${hovered.t.toFixed(1)} s · ${
              hovered.v == null ? nullLabel : `${format(hovered.v)} ${unit}`}`} />
          </g>
        )}
        {/* larger-than-mark hit area */}
        <rect x={M.l} y={0} width={CHART_W - M.l - M.r} height={H} fill="transparent" />
      </svg>
    </figure>
  );
}

function Tooltip({ x, top, text }) {
  const w = text.length * 6.6 + 16;
  const left = x + 10 + w > CHART_W ? x - 10 - w : x + 10;
  return (
    <g className="chart-tooltip" transform={`translate(${left}, ${top})`}>
      <rect width={w} height={22} rx={4} />
      <text x={8} y={15}>{text}</text>
    </g>
  );
}
