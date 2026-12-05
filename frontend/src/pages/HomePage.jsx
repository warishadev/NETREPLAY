import { Link } from "react-router-dom";

export default function HomePage() {
  return (
    <section>
      <h1>NETREPLAY</h1>
      <p className="lead">
        Build a small network, break a link, and watch how traffic recovers. Every run is
        measured and saved so you can replay it and compare it with others.
      </p>
      <ol className="howto">
        <li>Open <Link to="/topologies">Topologies</Link>, pick a network and a scenario, press <b>Run</b>.</li>
        <li>Watch the run page: charts, events and plain-language explanations appear when it finishes.</li>
        <li>Press <b>Replay</b> to step through what happened, or <b>Compare</b> it with another run.</li>
      </ol>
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
          <p>Put two runs side by side: what changed and what it did to recovery.</p>
        </Link>
        <Link className="card" to="/topologies/new">
          <h3>Build your own</h3>
          <p>Design a network and a failure in the editor, then run it.</p>
        </Link>
      </div>
    </section>
  );
}
