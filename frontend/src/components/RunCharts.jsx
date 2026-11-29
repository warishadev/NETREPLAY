import { useMemo, useState } from "react";
import TimeSeriesChart from "./charts/TimeSeriesChart.jsx";

const MARKER_TYPES = ["link_down", "route_switch", "recovery_detected", "link_up"];

// The three run charts (latency, throughput, loss) on one shared time axis,
// plus a table view of the 1 s intervals for screen readers and checking values.
export default function RunCharts({ run }) {
  const [hoverT, setHoverT] = useState(null);
  const [showTable, setShowTable] = useState(false);

  const { latency, throughput, loss, intervals, markers, band } = useMemo(() => {
    const pings = run.metrics.filter((m) => m.kind === "ping");
    const ivs = run.metrics.filter((m) => m.kind === "interval");
    // one label per event type at the same moment (r1 and r2 switch together)
    const seen = new Set();
    const mk = run.events.filter((e) => MARKER_TYPES.includes(e.type)).map((e) => {
      const first = !seen.has(e.type);
      seen.add(e.type);
      return { t: e.t, type: e.type, label: first ? undefined : false };
    });
    const down = run.events.find((e) => e.type === "link_down");
    const rec = run.events.find((e) => e.type === "recovery_detected");
    return {
      latency: pings.map((m) => ({ t: m.t, v: m.latency_ms })),
      throughput: ivs.map((m) => ({ t: m.t, v: m.throughput_mbps })),
      loss: ivs.map((m) => ({ t: m.t, v: m.packet_loss_pct })),
      intervals: ivs,
      markers: mk,
      band: down ? [down.t, rec ? rec.t : run.duration_s] : null,
    };
  }, [run]);

  const common = { duration: run.duration_s, markers, band, hoverT, onHover: setHoverT };

  return (
    <div className="run-charts">
      <p className="chart-note">
        Shaded: from the failure until recovery was confirmed. Gaps in latency are pings with no reply.
      </p>
      <TimeSeriesChart title="Latency (round-trip time)" unit="ms" points={latency} showMarkerLabels {...common} />
      <TimeSeriesChart title="Throughput" unit="Mbps" points={throughput} {...common} />
      <TimeSeriesChart title="Packet loss per second" unit="%" points={loss} kind="bar"
                       yMaxHint={100} format={(v) => v.toFixed(0)} nullLabel="no pings" {...common} />
      <button className="link-button" onClick={() => setShowTable((s) => !s)}>
        {showTable ? "Hide" : "Show"} the numbers as a table
      </button>
      {showTable && (
        <table className="list chart-table">
          <thead>
            <tr><th>Second ending (s)</th><th>Latency (ms)</th><th>Throughput (Mbps)</th><th>Loss (%)</th></tr>
          </thead>
          <tbody>
            {intervals.map((m) => (
              <tr key={m.t}>
                <td className="num">{m.t.toFixed(1)}</td>
                <td className="num">{m.latency_ms ?? "—"}</td>
                <td className="num">{m.throughput_mbps ?? "—"}</td>
                <td className="num">{m.packet_loss_pct ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
