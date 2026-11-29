import { useState } from "react";
import { useParams } from "react-router-dom";
import { getTopology, listScenarios } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { ErrorBox, Loading } from "../components/Status.jsx";
import TopologyView from "../components/TopologyView.jsx";
import ScenarioPanel from "../components/ScenarioPanel.jsx";

export default function TopologyDetailPage() {
  const { id } = useParams();
  const topo = useAsync(() => getTopology(id), [id]);
  const scens = useAsync(() => listScenarios(id), [id]);
  const [selectedId, setSelectedId] = useState(null);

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
      <ScenarioPanel scenarios={scens.data} selectedId={selectedId} onSelect={setSelectedId} />
      <TopologyView topology={t} highlightLinks={target} />
      {target.length > 0 && <p className="muted">Highlighted: the link this scenario cuts.</p>}
    </section>
  );
}
