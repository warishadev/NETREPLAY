import { Link } from "react-router-dom";

export default function HomePage() {
  return (
    <section>
      <h1>NETREPLAY</h1>
      <p className="lead">
        Build a small network, break a link, and watch how traffic recovers. Every run is
        measured and saved so you can replay it and compare it with others.
      </p>
      <div className="cards">
        <Link className="card" to="/topologies">
          <h3>Topologies</h3>
          <p>See the networks you can run experiments on.</p>
        </Link>
        <Link className="card" to="/runs">
          <h3>Runs</h3>
          <p>Saved experiments: events, metrics and what they mean.</p>
        </Link>
        <Link className="card" to="/compare">
          <h3>Compare</h3>
          <p>Put two runs side by side (week 4).</p>
        </Link>
      </div>
    </section>
  );
}
