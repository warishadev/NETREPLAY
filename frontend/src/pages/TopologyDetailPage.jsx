import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getTopology, isMock, listScenarios, startRun } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { Empty, ErrorBox, Loading } from "../components/Status.jsx";
import TopologyView from "../components/TopologyView.jsx";
import ScenarioPanel from "../components/ScenarioPanel.jsx";

export default function TopologyDetailPage() {
  const { id } = useParams();
  const topo = useAsync(() => getTopology(id), [id]);
  const scens = useAsync(() => listScenarios(id), [id]);
  const [selectedId, setSelectedId] = useState(null);
  const [starting, setStarting] = useState(false);
  const [runError, setRunError] = useState(null);
  const navigate = useNavigate();

  async function handleRun(scenario) {
    setStarting(true);
    setRunError(null);
    try {
      const { run_id } = await startRun(scenario.id);
      navigate(`/runs/${run_id}`);
    } catch (e) {
      setRunError(e.status === 409 ? "Another run is in progress. Wait for it to finish, then try again." : e.message);
      setStarting(false);
    }
  }

  if (topo.loading || scens.loading) return <Loading />;
  if (topo.error) return <ErrorBox error={topo.error} />;
  if (scens.error) return <ErrorBox error={scens.error} />;

  const t = topo.data.topology_json;
  const selected = scens.data.find((s) => s.id === selectedId)?.scenario_json;
  const target = selected?.type === "link_failure" ? [selected.target_link] : [];

  return (
    <section>
      <h1>{t.name}</h1>
      {t.description && <p className="lead">{t.description}</p>}
      {!isMock && (
        <div className="run-actions">
          <Link to={`/topologies/${id}/edit`}>Edit topology</Link>
          <Link to={`/topologies/new?from=${id}`}>Duplicate</Link>
          <Link to={`/topologies/${id}/scenarios/new`}>+ New scenario</Link>
          {selectedId && <Link to={`/topologies/${id}/scenarios/${selectedId}/edit`}>Edit this scenario</Link>}
          {selectedId && <Link to={`/topologies/${id}/scenarios/new?from=${selectedId}`}>Duplicate this scenario</Link>}
        </div>
      )}
      {scens.data.length === 0 ? (
        <Empty title="No scenarios for this topology yet" to={isMock ? null : `/topologies/${id}/scenarios/new`}
               action="+ New scenario">A scenario says which link fails, when, and which backup routes are installed.</Empty>
      ) : (
        <ScenarioPanel scenarios={scens.data} selectedId={selectedId} onSelect={setSelectedId}
                       onRun={handleRun} running={starting} />
      )}
      {runError && <div className="error-box">{runError}</div>}
      <TopologyView topology={t} highlightLinks={target} />
      {target.length > 0 && <p className="muted">Highlighted: the link this scenario cuts.</p>}
    </section>
  );
}
