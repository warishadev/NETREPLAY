import { useState } from "react";
import { Link } from "react-router-dom";
import { getRunIntervals, listRuns } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { Empty, ErrorBox, Loading } from "../components/Status.jsx";
import { OutcomeBadge } from "./RunDetailPage.jsx";

const FILTERS = [
  ["all", "All", () => true],
  ["recovered", "Recovered", (r) => r.outcome === "recovered"],
  ["other", "Did not recover", (r) => r.outcome !== "recovered"],
];

// Throughput over the run, drawn small: the dip shows the failure and the recovery.
function Sparkline({ runId, failed }) {
  const { data } = useAsync(() => getRunIntervals(runId), [runId]);
  const pts = (data ?? []).filter((m) => m.throughput_mbps != null);
  if (pts.length < 2) return <div className="spark spark-empty" aria-hidden="true" />;
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const max = Math.max(...pts.map((m) => m.throughput_mbps), 0.001);
  const x = (t) => ((t - t0) / Math.max(t1 - t0, 0.001)) * 300;
  const y = (v) => 50 - (v / max) * 42;
  const d = pts.map((m, i) => `${i ? "L" : "M"}${x(m.t).toFixed(1)} ${y(m.throughput_mbps).toFixed(1)}`).join(" ");
  return (
    <svg className="spark" viewBox="0 0 300 56" preserveAspectRatio="none" role="img"
         aria-label={failed ? "Throughput drops and does not come back" : "Throughput over the run, with the dip at the failure"}>
      <path d="M0 50 H300" className="spark-base" />
      <path d={d} className={failed ? "spark-line is-bad" : "spark-line"} />
    </svg>
  );
}

export default function RunsPage() {
  const [refresh, setRefresh] = useState(0);
  const [filter, setFilter] = useState("all");
  const { data, error, loading } = useAsync(listRuns, [refresh]);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  const counts = Object.fromEntries(FILTERS.map(([id, , f]) => [id, data.filter(f).length]));
  const shown = data.filter(FILTERS.find(([id]) => id === filter)[2]);

  return (
    <section>
      <div className="section-head runs-head">
        <h1>Runs</h1>
        <div className="filter-row">
          {FILTERS.map(([id, label]) => (
            <button key={id} className={`chip${filter === id ? " is-on" : ""}`} aria-pressed={filter === id}
                    onClick={() => setFilter(id)}>
              {label} {counts[id]}
            </button>
          ))}
          <button className="secondary" onClick={() => setRefresh((r) => r + 1)}>Refresh</button>
        </div>
      </div>
      {data.length === 0 ? (
        <Empty title="No runs yet" to="/topologies" action="Choose a topology to run">
          Runs appear here once you start one from a topology page.
        </Empty>
      ) : shown.length === 0 ? (
        <p className="muted">No runs match this filter.</p>
      ) : (
        <div className="grid-3">
          {shown.map((r) => {
            const rec = r.summary?.recovery_time_s;
            const finished = r.status === "completed";
            return (
              <Link key={r.run_id} className="tile-card run-tile" to={`/runs/${r.run_id}`}
                    aria-label={`Run ${r.run_id}, ${r.scenario_name}, ${r.outcome ?? r.status}`}>
                <span className="run-card-top">
                  <span className="muted">Run #{r.run_id}</span>
                  {r.outcome ? <OutcomeBadge outcome={r.outcome} />
                    : <span className="outcome outcome-incomplete" title={r.error ?? undefined}>{r.status}</span>}
                </span>
                <span className="run-tile-name">{r.scenario_name}</span>
                {finished ? <Sparkline runId={r.run_id} failed={r.outcome === "not_recovered"} />
                  : <div className="spark spark-empty" aria-hidden="true" />}
                <span className="run-tile-nums">
                  <span>
                    <b className={finished && rec == null ? "is-bad" : undefined}>
                      {rec != null ? `${rec.toFixed(2)} s` : finished ? "None" : "—"}
                    </b>
                    <span className="muted">recovery time</span>
                  </span>
                  <span>
                    <b>{r.summary ? r.summary.pings_lost : "—"}</b>
                    <span className="muted">{r.summary ? `pings lost of ${r.summary.pings_sent}` : "pings lost"}</span>
                  </span>
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </section>
  );
}
