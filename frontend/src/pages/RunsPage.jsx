import { useState } from "react";
import { Link } from "react-router-dom";
import { listRuns } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { Empty, ErrorBox, Loading } from "../components/Status.jsx";
import { OutcomeBadge } from "./RunDetailPage.jsx";

export default function RunsPage() {
  const [refresh, setRefresh] = useState(0);
  const { data, error, loading } = useAsync(listRuns, [refresh]);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  return (
    <section>
      <h1>Runs <button className="secondary small" onClick={() => setRefresh((r) => r + 1)}>Refresh</button></h1>
      {data.length === 0 ? (
        <Empty title="No runs yet" to="/topologies" action="Choose a topology to run">
          Runs appear here once you start one from a topology page.
        </Empty>
      ) : (
        <table className="list">
          <thead>
            <tr><th>Run</th><th>Scenario</th><th>Status</th><th>Outcome</th><th>Recovery time</th><th>Pings lost</th></tr>
          </thead>
          <tbody>
            {data.map((r) => (
              <tr key={r.run_id}>
                <td><Link to={`/runs/${r.run_id}`}>#{r.run_id}</Link></td>
                <td>{r.scenario_name}</td>
                <td title={r.error ?? undefined}>{r.status}{r.error ? " ⚠" : ""}</td>
                <td><OutcomeBadge outcome={r.outcome} /></td>
                <td className="num">{r.summary?.recovery_time_s != null ? `${r.summary.recovery_time_s.toFixed(2)} s` : "—"}</td>
                <td className="num">{r.summary ? `${r.summary.pings_lost} / ${r.summary.pings_sent}` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
