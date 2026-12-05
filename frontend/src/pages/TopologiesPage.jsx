import { Link } from "react-router-dom";
import { isMock, listTopologies } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import { Empty, ErrorBox, Loading } from "../components/Status.jsx";

export default function TopologiesPage() {
  const { data, error, loading } = useAsync(listTopologies, []);
  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} />;

  return (
    <section>
      <h1>Topologies {!isMock && <Link className="button-link" to="/topologies/new">+ New topology</Link>}</h1>
      {data.length === 0 ? (
        <Empty title="No topologies yet" to={isMock ? null : "/topologies/new"} action="Build one in the editor">
          Load the examples with <code>python -m scripts.load_examples</code> (in backend/), or build your own.
        </Empty>
      ) : (
        <table className="list">
          <thead><tr><th>Name</th><th>Nodes</th><th>Links</th><th>Description</th></tr></thead>
          <tbody>
            {data.map((t) => (
              <tr key={t.id}>
                <td><Link to={`/topologies/${t.id}`}>{t.name}</Link></td>
                <td>{t.topology_json.nodes.length}</td>
                <td>{t.topology_json.links.length}</td>
                <td>{t.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
