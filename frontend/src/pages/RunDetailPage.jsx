import { useParams } from "react-router-dom";
import { getRun } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { ErrorBox, Loading } from "../components/Status.jsx";
import TopologyView from "../components/TopologyView.jsx";
import RunCharts from "../components/RunCharts.jsx";
import EventTimeline from "../components/EventTimeline.jsx";

const OUTCOME_TEXT = {
  recovered: "Recovered",
  not_recovered: "Did not recover",
  incomplete: "Incomplete",
};

export function OutcomeBadge({ outcome }) {
  if (!outcome) return <span className="muted">—</span>;
  return <span className={`outcome outcome-${outcome}`}>{OUTCOME_TEXT[outcome] ?? outcome}</span>;
}

function fmt(value, unit, digits = 2) {
  return value == null ? "—" : `${Number(value).toFixed(digits)} ${unit}`;
}

export default function RunDetailPage() {
  const { id } = useParams();
  const { data: run, error, loading } = useAsync(() => getRun(id), [id]);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  const s = run.summary ?? {};
  const downLinks = run.events.filter((e) => e.type === "link_down").map((e) => e.details.link);

  return (
    <section>
      <h1>Run #{run.run_id} <OutcomeBadge outcome={run.outcome} /></h1>
      <p className="lead">{run.scenario_name} · status {run.status} · {run.duration_s} s</p>

      <div className="tiles">
        <div className="tile"><span>Recovery time</span><b>{fmt(s.recovery_time_s, "s", 1)}</b></div>
        <div className="tile"><span>Throughput back to 80%</span><b>{fmt(s.throughput_recovery_time_s, "s", 1)}</b></div>
        <div className="tile"><span>Pings lost</span><b>{s.pings_lost ?? "—"} / {s.pings_sent ?? "—"}</b></div>
        <div className="tile"><span>Baseline throughput</span><b>{fmt(s.baseline_throughput_mbps, "Mbps", 1)}</b></div>
        <div className="tile"><span>Avg / max latency</span><b>{fmt(s.avg_latency_ms, "", 1)} / {fmt(s.max_latency_ms, "ms", 1)}</b></div>
      </div>

      <h2>Metrics</h2>
      <RunCharts run={run} />

      {run.topology_snapshot && (
        <>
          <h2>Topology at run time</h2>
          <TopologyView topology={run.topology_snapshot} downLinks={downLinks} />
        </>
      )}

      <div className="two-col">
        <div>
          <h2>Events</h2>
          <EventTimeline events={run.events} duration={run.duration_s} />
        </div>
        <div>
          <h2>What this run shows</h2>
          <ol className="insights">
            {run.insights.map((ins, i) => (
              <li key={i} className={`insight insight-${ins.kind}`}>
                <span className="t">t = {ins.t.toFixed(1)} s</span>
                <p>{ins.text}</p>
                {ins.concept && <span className="concept">{ins.concept.replaceAll("_", " ")}</span>}
              </li>
            ))}
          </ol>
        </div>
      </div>

    </section>
  );
}
