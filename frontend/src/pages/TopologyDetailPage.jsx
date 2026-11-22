import { useParams } from "react-router-dom";
import { getTopology } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { ErrorBox, Loading } from "../components/Status.jsx";
import TopologyView from "../components/TopologyView.jsx";

export default function TopologyDetailPage() {
  const { id } = useParams();
  const { data, error, loading } = useAsync(() => getTopology(id), [id]);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  const topo = data.topology_json;
  return (
    <section>
      <h1>{topo.name}</h1>
      {topo.description && <p className="lead">{topo.description}</p>}
      <TopologyView topology={topo} />
    </section>
  );
}
