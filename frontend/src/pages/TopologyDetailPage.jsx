import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { deleteScenario, deleteTopology, getTopology, isMock, listScenarios, startRun } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { usePublicMode } from "../lib/usePublicMode.js";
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
  const [confirm, setConfirm] = useState(null); // "topology" | "scenario" | null
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);
  const navigate = useNavigate();
  const pub = usePublicMode();

  async function handleDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      if (confirm === "topology") {
        await deleteTopology(id);
        navigate("/topologies");
        return;
      }
      await deleteScenario(selectedId);
      setSelectedId(null);
      setConfirm(null);
      scens.reload?.();
    } catch (e) {
      setDeleteError(e.message);
    }
    setDeleting(false);
  }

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
  const demo = topo.data.read_only;
  const selectedRow = scens.data.find((s) => s.id === selectedId);
  const selected = selectedRow?.scenario_json;
  const target = selected?.type === "link_failure" ? [selected.target_link] : [];

  return (
    <section>
      <h1>{t.name}</h1>
      {t.description && <p className="lead">{t.description}</p>}
      {!isMock && (
        <div className="run-actions">
          {!demo && <Link to={`/topologies/${id}/edit`}>Edit topology</Link>}
          <Link to={`/topologies/new?from=${id}`}>Duplicate</Link>
          <Link to={`/topologies/${id}/scenarios/new`}>+ New scenario</Link>
          {selectedRow && !selectedRow.read_only && <Link to={`/topologies/${id}/scenarios/${selectedId}/edit`}>Edit this scenario</Link>}
          {selectedId && <Link to={`/topologies/${id}/scenarios/new?from=${selectedId}`}>Duplicate this scenario</Link>}
          {selectedRow && !selectedRow.read_only && (
            <button className="link-danger" onClick={() => setConfirm("scenario")}>Delete this scenario</button>
          )}
          {!demo && <button className="link-danger" onClick={() => setConfirm("topology")}>Delete topology</button>}
        </div>
      )}
      {!isMock && demo && (
        <p className="muted demo-note">
          This is a demo topology: run it, add your own scenarios, or use Duplicate to make a copy you can edit.
          {scens.data.some((s) => !s.read_only) && " Scenarios marked \u201cyours\u201d are only visible in this browser."}
        </p>
      )}
      {pub && !demo && (
        <p className="muted demo-note">Only this browser can see this topology, its scenarios and their runs.</p>
      )}
      {confirm && (
        <div className="confirm-box">
          {confirm === "topology"
            ? <>Delete <b>{t.name}</b> with all its scenarios and runs? This can't be undone.</>
            : <>Delete the scenario <b>{selectedRow?.name}</b> and its runs? This can't be undone.</>}
          <div className="confirm-actions">
            <button className="danger-button" disabled={deleting} onClick={handleDelete}>{deleting ? "Deleting…" : "Yes, delete"}</button>
            <button className="secondary" disabled={deleting} onClick={() => { setConfirm(null); setDeleteError(null); }}>Cancel</button>
          </div>
          {deleteError && <div className="error-box">{deleteError}</div>}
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
