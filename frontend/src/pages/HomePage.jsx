import { Link } from "react-router-dom";
import { isMock, listRuns, listTopologies } from "../api/client.js";
import { useAsync } from "../lib/useAsync.js";
import HeroNetwork from "../components/HeroNetwork.jsx";
import { OutcomeBadge } from "./RunDetailPage.jsx";
import { usePublicMode } from "../lib/usePublicMode.js";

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
      <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={kind === "switch" ? "var(--muted)" : "var(--red)"}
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
  const pub = usePublicMode();

  const all = runs.data ?? [];
  const done = all.filter((r) => r.status === "completed");
  const latestBy = (name) => done.filter((r) => r.scenario_name === name).sort((x, y) => y.run_id - x.run_id)[0];
  const demoFailure = latestBy(EXPERIMENTS[0].name);
  const plannedSwitch = latestBy(EXPERIMENTS[1].name);
  const recovery = demoFailure?.summary?.recovery_time_s ?? 2.17;
  const topoList = topos.data ?? [];
  const demoTopo = topoList.find((t) => t.name === "demo-9node");
  const latest = [...done].sort((x, y) => y.run_id - x.run_id).slice(0, 4);
  const maxRec = Math.max(1, ...latest.map((r) => r.summary?.recovery_time_s ?? 0));
  const recovered = done.filter((r) => r.outcome === "recovered").length;
  const sec = (r) => (r?.summary?.recovery_time_s != null ? `${r.summary.recovery_time_s.toFixed(2)} s` : "—");

  const stats = [
    { value: done.length, label: isMock ? "finished runs (sample data)" : "finished runs" },
    { value: `${recovered} of ${done.length}`, label: "recovered", tone: "ok" },
    { value: sec(demoFailure), label: "latest link-failure recovery" },
    { value: sec(plannedSwitch), label: "planned switch, no failure" },
  ];

  return (
    <section className="home">
      <div className="card-grid">
        <div className="tile-card hero-card span-7">
          <h1>Break a link. Watch the network recover.</h1>
          <p>
            Run a real link failure in Mininet, measure how long traffic takes to come back, and replay it
            second by second. Compare runs, or build your own network.
          </p>
          <div className="hero-actions">
            <Link className="button-link" to={demoTopo ? `/topologies/${demoTopo.id}` : "/topologies"}>
              Run the demo experiment
            </Link>
            <Link className="button-quiet" to="/runs">Browse saved runs</Link>
          </div>
        </div>
        <div className="tile-card span-5 hero-net"><HeroNetwork recovery={recovery} /></div>

        {stats.map((x) => (
          <div key={x.label} className="tile-card stat-card span-3">
            <b className={x.tone === "ok" ? "is-ok" : undefined}>{x.value}</b>
            <span>{x.label}</span>
          </div>
        ))}

        <div className="span-7 home-col">
          <div className="section-head"><h2>Latest runs</h2><Link to="/runs">All runs</Link></div>
          {runs.loading ? (
            <p className="muted">Loading…</p>
          ) : latest.length === 0 ? (
            <p className="muted">No finished runs yet. <Link to="/topologies">Run a scenario</Link> to see results here.</p>
          ) : (
            <div className="grid-2">
              {latest.map((r) => {
                const rec = r.summary?.recovery_time_s;
                return (
                  <Link key={r.run_id} className="tile-card run-card" to={`/runs/${r.run_id}`}
                        aria-label={`Run ${r.run_id}, ${r.scenario_name}, ${r.outcome ?? r.status}`}>
                    <span className="run-card-top"><span className="muted">#{r.run_id}</span><OutcomeBadge outcome={r.outcome} /></span>
                    <span className="run-card-name">{r.scenario_name}</span>
                    <span className="run-card-value">
                      <b className={rec == null ? "is-bad" : undefined}>{rec == null ? "No recovery" : `${rec.toFixed(2)} s`}</b>
                      {r.summary && <span className="muted">{r.summary.pings_lost} of {r.summary.pings_sent} pings lost</span>}
                    </span>
                    <span className={`rbar${rec == null ? " is-fail" : ""}`} title="recovery time, to scale">
                      <i style={{ width: rec == null ? "100%" : `${Math.max(3, (rec / maxRec) * 100)}%` }} />
                    </span>
                  </Link>
                );
              })}
            </div>
          )}
        </div>

        <div className="span-5 home-col">
          <h2>Experiments to try</h2>
          {EXPERIMENTS.map((x) => {
            const r = latestBy(x.name);
            const body = (
              <>
                <span className="exp-head"><Glyph kind={x.glyph} /><b>{x.title}</b></span>
                <span className="exp-text">{x.text}</span>
                {r ? (
                  <span className={`exp-result ${r.outcome === "recovered" ? "is-ok" : "is-bad"}`}>
                    Last result: {r.outcome === "recovered"
                      ? `recovered in ${r.summary?.recovery_time_s?.toFixed(2)} s`
                      : "did not recover"}, {r.summary?.pings_lost} pings lost
                  </span>
                ) : (
                  <span className="exp-result muted">Not run yet</span>
                )}
              </>
            );
            return r
              ? <Link key={x.name} className="tile-card exp-card" to={`/runs/${r.run_id}`}>{body}</Link>
              : <div key={x.name} className="tile-card exp-card">{body}</div>;
          })}
        </div>

        <div className="span-12 home-col">
          <div className="section-head">
            <h2>Topologies</h2>
            {!isMock && <Link to="/topologies/new">+ New topology</Link>}
          </div>
          <div className="grid-4">
            {topoList.slice(0, 4).map((t) => {
              const j = t.topology_json;
              return (
                <Link key={t.id} className="tile-card topo-card" to={`/topologies/${t.id}`}>
                  <span className="run-card-top">
                    <b>{t.name}</b>
                    {pub && <span className={`owner-tag ${t.read_only ? "is-demo" : "is-mine"}`}>{t.read_only ? "demo" : "yours"}</span>}
                  </span>
                  {t.description && <span className="exp-text">{t.description}</span>}
                  <span>{j.nodes.length} nodes, {j.links.length} links</span>
                </Link>
              );
            })}
          </div>
          {topoList.length > 4 && <Link to="/topologies">All {topoList.length} topologies</Link>}
        </div>
      </div>
    </section>
  );
}
