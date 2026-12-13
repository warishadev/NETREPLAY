import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { exportUrl, getCompare, isMock, listRuns } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { Empty, ErrorBox, Loading } from "../components/Status.jsx";
import OverlayChart from "../components/charts/OverlayChart.jsx";
import { OutcomeBadge } from "./RunDetailPage.jsx";

const FINISHED = ["completed", "failed", "timeout", "cancelled"];
// Categorical slots 1 and 2 (validated pair: CVD ΔE 26.6). Orange is below 3:1
// on white, so lines also carry a dash pattern, end labels and a table view.
const COLOR_A = "#257de0";
const COLOR_B = "#f47230";

function fmtVal(v, unit) {
  if (v == null) return "—";
  const n = Number.isInteger(v) ? v : v.toFixed(2);
  return unit ? `${n} ${unit}` : `${n}`;
}

export default function ComparePage() {
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? "";
  const b = params.get("b") ?? "";
  const runs = useAsync(listRuns, []);

  const choose = (key, value) => {
    const next = { a, b, [key]: value };
    setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)));
  };

  if (isMock) {
    return (
      <section>
        <h1>Compare runs</h1>
        <p className="muted">Comparing runs needs the backend, which runs on the project VM. This version shows sample data only.</p>
      </section>
    );
  }
  if (runs.loading) return <Loading />;
  if (runs.error) return <ErrorBox error={runs.error} />;
  const finished = runs.data.filter((r) => FINISHED.includes(r.status));
  if (finished.length < 2) {
    return (
      <section>
        <h1>Compare runs</h1>
        <Empty title="You need two finished runs to compare" to="/topologies" action="Run a scenario">
          {finished.length === 1 ? "There is one so far." : "There are none yet."} Tip: run the same
          scenario twice, or the same failure with a different failover delay.
        </Empty>
      </section>
    );
  }

  return (
    <section>
      <h1>Compare runs</h1>
      <div className="compare-pick">
        <RunSelect label="Run A" value={a} runs={finished} other={b} onChange={(v) => choose("a", v)} color={COLOR_A} />
        <RunSelect label="Run B" value={b} runs={finished} other={a} onChange={(v) => choose("b", v)} color={COLOR_B} dashed />
      </div>
      {a && b ? <Comparison a={a} b={b} /> : <p className="muted">Choose two finished runs.</p>}
    </section>
  );
}

function RunSelect({ label, value, runs, other, onChange, color, dashed }) {
  return (
    <label className="compare-select">
      <span>
        <svg width="22" height="8" aria-hidden="true">
          <line x1="1" x2="21" y1="4" y2="4" stroke={color} strokeWidth="2.5" strokeDasharray={dashed ? "5 3" : undefined} />
        </svg>
        {label}
      </span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose…</option>
        {runs.map((r) => (
          <option key={r.run_id} value={r.run_id} disabled={String(r.run_id) === String(other)}>
            #{r.run_id}  {r.scenario_name} ({(r.outcome ?? r.status).replace("_", " ")})
          </option>
        ))}
      </select>
    </label>
  );
}

function Comparison({ a, b }) {
  const { data: c, error, loading } = useAsync(() => getCompare(a, b), [a, b]);
  const series = useMemo(() => {
    if (!c) return null;
    const [ra, rb] = c.runs;
    const pick = (rows, key) => rows.map((m) => ({ t: m.t, v: m[key] }));
    const mk = (key) => [
      { label: `Run ${ra.run_id}`, short: `#${ra.run_id}`, color: COLOR_A, points: pick(c.intervals.a, key) },
      { label: `Run ${rb.run_id}`, short: `#${rb.run_id}`, color: COLOR_B, dashed: true, points: pick(c.intervals.b, key) },
    ];
    return {
      throughput: mk("throughput_mbps"), latency: mk("latency_ms"), loss: mk("packet_loss_pct"),
      duration: Math.max(ra.duration_s ?? 30, rb.duration_s ?? 30),
    };
  }, [c]);

  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  const [ra, rb] = c.runs;

  return (
    <>
      <div className="compare-heads">
        {[ra, rb].map((r, i) => (
          <div key={r.run_id} className="compare-head" style={{ borderTopColor: i ? COLOR_B : COLOR_A }}>
            <h3><Link to={`/runs/${r.run_id}`}>Run #{r.run_id}</Link> <OutcomeBadge outcome={r.outcome} /></h3>
            <p>{r.scenario_name}</p>
            <p className="muted">topology {r.topology_name}</p>
          </div>
        ))}
      </div>

      <p className="flags">
        <span className={`flag ${c.same_topology ? "flag-same" : "flag-diff"}`}>{c.same_topology ? "Same topology" : "Different topology"}</span>
        <span className={`flag ${c.same_scenario ? "flag-same" : "flag-diff"}`}>{c.same_scenario ? "Same scenario settings" : "Different scenario settings"}</span>
        {exportUrl("compareCsv", a, b) && <a href={exportUrl("compareCsv", a, b)} download>Download CSV</a>}
      </p>

      <ul className="compare-notes">
        {c.notes.map((n, i) => <li key={i}>{n.charAt(0).toUpperCase() + n.slice(1)}</li>)}
      </ul>

      <h2>Results side by side</h2>
      <table className="list compare-table">
        <thead><tr><th>Measure</th><th>Run #{ra.run_id}</th><th>Run #{rb.run_id}</th><th>Difference (B − A)</th></tr></thead>
        <tbody>
          {c.metrics.map((m) => (
            <tr key={m.key}>
              <td>{m.label}</td>
              <td className={`num${m.better === "a" ? " is-better" : ""}`}>{fmtVal(m.a, m.unit)}{m.better === "a" && " ✓"}</td>
              <td className={`num${m.better === "b" ? " is-better" : ""}`}>{fmtVal(m.b, m.unit)}{m.better === "b" && " ✓"}</td>
              <td className="num">{m.delta == null ? "—" : `${m.delta > 0 ? "+" : ""}${fmtVal(m.delta, m.unit)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small-note">✓ = better result. Differences under 5% count as about the same.</p>

      <h2>Over time</h2>
      <OverlayChart title="Throughput" unit="Mbps" series={series.throughput} duration={series.duration} />
      <OverlayChart title="Latency (mean per second)" unit="ms" series={series.latency} duration={series.duration} />
      <OverlayChart title="Packet loss per second" unit="%" series={series.loss} duration={series.duration}
                    yMaxHint={100} format={(v) => v.toFixed(0)} />

      {(c.differences.scenario.length > 0 || c.differences.topology.length > 0) && <h2>What is different</h2>}
      <DiffTable title="Scenario" rows={c.differences.scenario} ra={ra} rb={rb} />
      <DiffTable title="Topology" rows={c.differences.topology} ra={ra} rb={rb} limit={15} />
    </>
  );
}

function DiffTable({ title, rows, ra, rb, limit = 50 }) {
  if (!rows.length) return null;
  const shown = rows.slice(0, limit);
  const show = (v) => (v == null || v === "" ? "—" : String(v));
  return (
    <>
      <h3>{title} ({rows.length})</h3>
      <table className="list">
        <thead><tr><th>Setting</th><th>Run #{ra.run_id}</th><th>Run #{rb.run_id}</th></tr></thead>
        <tbody>
          {shown.map((d) => (
            <tr key={d.item}><td><code>{d.item}</code></td><td>{show(d.a)}</td><td>{show(d.b)}</td></tr>
          ))}
        </tbody>
      </table>
      {rows.length > limit && <p className="muted small-note">…and {rows.length - limit} more (all in the CSV download).</p>}
    </>
  );
}
