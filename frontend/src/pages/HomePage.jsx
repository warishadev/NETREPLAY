import { Link } from "react-router-dom";
import { isMock, listRuns, listTopologies } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import HeroNetwork from "../components/HeroNetwork.jsx";
import { OutcomeBadge } from "./RunDetailPage.jsx";

const EXPERIMENTS = [
  {
    name: "r1-r2 link failure",
    title: "Cut the main link",
    text: "Traffic stops until backup routes through r3 are installed after 2 s. Watch TCP come back later than ping.",
    glyph: "fail",
  },
  {
    name: "planned switch to r3 path",
    title: "Move traffic on purpose",
    text: "The same detour without a failure. Almost nothing is lost: the cost is in the failure, not the path.",
    glyph: "switch",
  },
  {
    name: "one-way backup (mistake)",
    title: "Forget the way back",
    text: "Backup route on r1 only. Requests arrive, replies vanish: static routes work in one direction.",
    glyph: "oneway",
  },
];

function Glyph({ kind }) {
  // small diagrams of each experiment: two endpoints and the path state
  const a = [4, 15], b = [26, 15];
  return (
    <svg className="exp-glyph" viewBox="0 0 30 30" aria-hidden="true">
      <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={kind === "switch" ? "#4d6684" : "var(--red)"}
            strokeWidth="2" strokeDasharray={kind === "switch" ? undefined : "3 3"} />
      <path d={`M${a[0]} ${a[1]} Q15 0 ${b[0]} ${b[1]}`} fill="none" stroke="var(--blue)" strokeWidth="2"
            strokeDasharray={kind === "oneway" ? "2 0" : undefined} />
      {kind === "oneway" && <path d="M18 19 l4 4 m0 -4 l-4 4" stroke="var(--red)" strokeWidth="2" />}
      <circle cx={a[0]} cy={a[1]} r="3.5" fill="var(--host)" />
      <circle cx={b[0]} cy={b[1]} r="3.5" fill="var(--host)" />
    </svg>
  );
}

export default function HomePage() {
  const runs = useAsync(listRuns, []);
  const topos = useAsync(listTopologies, []);

  const all = runs.data ?? [];
  const done = all.filter((r) => r.status === "completed");
  const latestBy = (name) => done.filter((r) => r.scenario_name === name).sort((x, y) => y.run_id - x.run_id)[0];
  const demoFailure = latestBy(EXPERIMENTS[0].name);
  const recovery = demoFailure?.summary?.recovery_time_s ?? 2.17;
  const demoTopo = (topos.data ?? []).find((t) => t.name === "demo-9node");
  const latest = [...done].sort((x, y) => y.run_id - x.run_id).slice(0, 6);
  const maxRec = Math.max(1, ...latest.map((r) => r.summary?.recovery_time_s ?? 0));
  const recovered = done.filter((r) => r.outcome === "recovered").length;

  return (
    <section>
      <div className="hero">
        <div>
          <h1>Watch a network lose a link and find its way back.</h1>
          <p>
            NETREPLAY runs link failures in a real emulated network, measures how long traffic takes to
            recover, and explains every step in plain language. Replay any run, compare two, or build your own.
          </p>
          <div className="hero-actions">
            <Link className="button-link" to={demoTopo ? `/topologies/${demoTopo.id}` : "/topologies"}>
              Run the demo experiment
            </Link>
            <Link className="button-quiet" to="/runs">Browse saved runs</Link>
          </div>
        </div>
        <HeroNetwork recovery={recovery} />
      </div>

      <div className="home-split">
        <div>
          <h2>Latest runs</h2>
          {runs.loading ? (
            <p className="muted">Loading…</p>
          ) : latest.length === 0 ? (
            <p className="muted">No finished runs yet. <Link to="/topologies">Run a scenario</Link> to see results here.</p>
          ) : (
            <>
              <ul className="run-rows">
                {latest.map((r) => {
                  const rec = r.summary?.recovery_time_s;
                  return (
                    <li key={r.run_id}>
                      <Link to={`/runs/${r.run_id}`} aria-label={`Run ${r.run_id}, ${r.scenario_name}, ${r.outcome ?? r.status}`}>
                        <span className="rid">#{r.run_id}</span>
                        <span className="rname">{r.scenario_name} <OutcomeBadge outcome={r.outcome} /></span>
                        <span className={`rbar${rec == null ? " is-fail" : ""}`} title="recovery time, to scale">
                          <i style={{ width: rec == null ? "100%" : `${(rec / maxRec) * 100}%` }} />
                        </span>
                        <span className="rval">{rec == null ? "none" : `${rec.toFixed(2)} s`}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
              <p className="home-facts">
                <b>{done.length}</b> finished runs, <b>{recovered}</b> recovered
                {demoFailure && <>; the demo link failure recovers in <b>{recovery.toFixed(2)} s</b></>}.
                {isMock && " (sample data)"}
              </p>
            </>
          )}
        </div>

        <div>
          <h2>Experiments to try</h2>
          <ul className="experiments">
            {EXPERIMENTS.map((x) => {
              const r = latestBy(x.name);
              return (
                <li key={x.name}>
                  <Glyph kind={x.glyph} />
                  <div>
                    <h3>{x.title}</h3>
                    <p>{x.text}</p>
                    {r ? (
                      <Link className="result" to={`/runs/${r.run_id}`}>
                        Last result: {r.outcome === "recovered"
                          ? `recovered in ${r.summary?.recovery_time_s?.toFixed(2)} s`
                          : "did not recover"}, {r.summary?.pings_lost} pings lost
                      </Link>
                    ) : (
                      <span className="result muted">Not run yet</span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </section>
  );
}
