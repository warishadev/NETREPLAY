import { useCallback, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { exportUrl, getRun } from "../api/client.js";
import { CONCEPTS } from "../lib/concepts.js";
import ConceptCard from "../components/ConceptCard.jsx";
import { useAsync } from "../lib/useAsync.js";
import { insightBody, networkStateAt, useReplay } from "../lib/replay.js";
import { ErrorBox, Loading } from "../components/Status.jsx";
import TopologyView from "../components/TopologyView.jsx";
import RunCharts from "../components/RunCharts.jsx";
import EventTimeline from "../components/EventTimeline.jsx";
import ReplayControls from "../components/ReplayControls.jsx";
import RunProgress from "../components/RunProgress.jsx";

const OUTCOME_TEXT = {
  recovered: "Recovered",
  not_recovered: "Did not recover",
  incomplete: "Incomplete",
};

const ACTIVE = ["pending", "running"];

export function OutcomeBadge({ outcome }) {
  if (!outcome) return <span className="muted">—</span>;
  return <span className={`outcome outcome-${outcome}`}>{OUTCOME_TEXT[outcome] ?? outcome}</span>;
}

function fmt(value, unit, digits = 2) {
  return value == null ? "—" : `${Number(value).toFixed(digits)} ${unit}`.trim();
}

export default function RunDetailPage() {
  const { id } = useParams();
  const [reloadKey, setReloadKey] = useState(0);
  const { data: run, error, loading } = useAsync(() => getRun(id), [id, reloadKey]);
  const onDone = useCallback(() => setReloadKey((k) => k + 1), []);

  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  if (ACTIVE.includes(run.status)) {
    return (
      <section>
        <h1>Run #{run.run_id}</h1>
        <p className="lead">{run.scenario_name}</p>
        <RunProgress runId={run.run_id} duration={run.duration_s} onDone={onDone} />
      </section>
    );
  }
  return <FinishedRun run={run} />;
}

function FinishedRun({ run }) {
  const replay = useReplay(run.duration_s);
  const [concept, setConcept] = useState(null);
  const s = run.summary ?? {};
  const hasData = run.metrics?.length > 0;
  const state = networkStateAt(run, replay.t);
  const insights = run.insights ?? [];
  const visibleInsights = replay.t == null ? insights : insights.filter((i) => i.t <= replay.t);
  const current = replay.t == null ? null : visibleInsights[visibleInsights.length - 1];

  return (
    <section>
      <h1>Run #{run.run_id} <OutcomeBadge outcome={run.outcome} /></h1>
      <p className="lead">{run.scenario_name}, a {run.duration_s} s run{run.status !== "completed" ? ` (${run.status})` : ""}</p>
      <div className="run-actions">
        <Link to={`/compare?a=${run.run_id}`}>Compare with another run</Link>
        {exportUrl("runJson", run.run_id) && (
          <>
            <a href={exportUrl("runJson", run.run_id)} download>Download JSON</a>
            <a href={exportUrl("runMetricsCsv", run.run_id)} download>Metrics CSV</a>
            <a href={exportUrl("runEventsCsv", run.run_id)} download>Events CSV</a>
          </>
        )}
      </div>
      {run.error && run.status === "completed" && <div className="note-box">Note: {run.error}</div>}
      {run.status !== "completed" && (
        <div className="error-box" role="alert">
          <b>This run did not finish normally ({run.status}).</b>
          {run.error && <p>{run.error}</p>}
          <p>Run it again from its topology page. If it keeps failing, run <code>sudo mn -c</code>, restart the
            backend, and see the troubleshooting table in docs/vm-setup.md.</p>
        </div>
      )}

      {hasData && (
        <div className="tiles">
          <div className="tile"><span>Recovery time</span><b>{fmt(s.recovery_time_s, "s", 1)}</b></div>
          <div className="tile"><span>Throughput back to 80%</span><b>{fmt(s.throughput_recovery_time_s, "s", 1)}</b></div>
          <div className="tile"><span>Pings lost</span><b>{s.pings_lost ?? "—"} / {s.pings_sent ?? "—"}</b></div>
          <div className="tile"><span>Baseline throughput</span><b>{fmt(s.baseline_throughput_mbps, "Mbps", 1)}</b></div>
          <div className="tile"><span>Avg / max latency</span><b>{fmt(s.avg_latency_ms, "", 1)} / {fmt(s.max_latency_ms, "ms", 1)}</b></div>
        </div>
      )}

      {hasData && (
        <>
          <h2>Replay</h2>
          <ReplayControls replay={replay} duration={run.duration_s} />
          {current && (
            <div className={`insight insight-${current.kind} replay-now`} aria-live="polite">
              <span className="t">t = {current.t.toFixed(1)} s</span>
              <p>{insightBody(current.text)}</p>
            </div>
          )}
        </>
      )}

      <div className="two-col replay-grid">
        <div>
          {run.topology_snapshot && (
            <>
              <h2>Network {replay.t != null && <small className="muted">at t = {replay.t.toFixed(1)} s</small>}</h2>
              <TopologyView topology={run.topology_snapshot} downLinks={state.downLinks}
                            highlightLinks={state.routeLinks} compact />
              <p className="muted legend-note">
                <span className="swatch swatch-down" /> failed link
                <span className="swatch swatch-route" /> link used by an installed backup route
              </p>
            </>
          )}
        </div>
        <div>
          <h2>What this run shows</h2>
          {visibleInsights.length === 0 ? (
            <p className="muted">{insights.length ? "Press Replay to step through the run." : "No explanation for this run."}</p>
          ) : (
            <ol className="insights">
              {visibleInsights.map((ins, i) => (
                <li key={i} className={`insight insight-${ins.kind}${ins === current ? " is-current" : ""}`}>
                  <span className="t">t = {ins.t.toFixed(1)} s</span>
                  <p>{insightBody(ins.text)}</p>
                  {ins.concept && CONCEPTS[ins.concept] && (
                    <button className={`concept-chip${concept === ins.concept ? " is-open" : ""}`}
                            onClick={() => setConcept(concept === ins.concept ? null : ins.concept)}
                            aria-expanded={concept === ins.concept}>
                      Concept: {CONCEPTS[ins.concept].title}
                    </button>
                  )}
                </li>
              ))}
            </ol>
          )}
          {concept && <ConceptCard concept={concept} onClose={() => setConcept(null)} />}
        </div>
      </div>

      {hasData && (
        <>
          <h2>Metrics</h2>
          <RunCharts run={run} replayT={replay.t} />
          <h2>Events</h2>
          <EventTimeline events={run.events} duration={run.duration_s} replayT={replay.t} />
        </>
      )}
    </section>
  );
}
