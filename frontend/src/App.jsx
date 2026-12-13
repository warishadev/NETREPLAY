import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes } from "react-router-dom";
import { getHealth, isMock } from "./api/client.js";
import HomePage from "./pages/HomePage.jsx";
import TopologiesPage from "./pages/TopologiesPage.jsx";
import TopologyDetailPage from "./pages/TopologyDetailPage.jsx";
import TopologyEditorPage from "./pages/TopologyEditorPage.jsx";
import ScenarioEditorPage from "./pages/ScenarioEditorPage.jsx";
import RunsPage from "./pages/RunsPage.jsx";
import RunDetailPage from "./pages/RunDetailPage.jsx";
import ComparePage from "./pages/ComparePage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";

const NAV = [
  ["/", "Home"],
  ["/topologies", "Topologies"],
  ["/runs", "Runs"],
  ["/compare", "Compare"],
];

export default function App() {
  return (
    <div className="app">
      <header className="app-header">
        <Link className="brand" to="/" aria-label="NETREPLAY home">
          <Mark />
          NETREPLAY
        </Link>
        <nav aria-label="Main">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}>{label}</NavLink>
          ))}
        </nav>
        <Connection />
      </header>
      <main className="app-main">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/topologies" element={<TopologiesPage />} />
          <Route path="/topologies/new" element={<TopologyEditorPage />} />
          <Route path="/topologies/:id" element={<TopologyDetailPage />} />
          <Route path="/topologies/:id/edit" element={<TopologyEditorPage />} />
          <Route path="/topologies/:id/scenarios/new" element={<ScenarioEditorPage />} />
          <Route path="/topologies/:id/scenarios/:scenarioId/edit" element={<ScenarioEditorPage />} />
          <Route path="/runs" element={<RunsPage />} />
          <Route path="/runs/:id" element={<RunDetailPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>
    </div>
  );
}

// Two routers with a broken direct link and the detour that saves them.
function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
      <line x1="5" y1="17" x2="21" y2="17" stroke="var(--red)" strokeWidth="2" strokeDasharray="3 2.5" />
      <path d="M5 17 L13 6 L21 17" fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinejoin="round" />
      <circle cx="5" cy="17" r="3.6" fill="var(--router)" />
      <circle cx="21" cy="17" r="3.6" fill="var(--router)" />
      <circle cx="13" cy="6" r="3" fill="var(--router)" />
    </svg>
  );
}

// Live backend status, checked every 10 s.
function Connection() {
  const [state, setState] = useState(isMock ? "sample" : "checking");
  const [runner, setRunner] = useState(null);
  useEffect(() => {
    if (isMock) return undefined;
    let alive = true;
    const check = () =>
      getHealth()
        .then((h) => { if (alive) { setState("up"); setRunner(h?.runner); } })
        .catch(() => alive && setState("down"));
    check();
    const t = setInterval(check, 10000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  const text = {
    sample: "Sample data (no backend)",
    checking: "Connecting…",
    up: runner === "fake" ? "Backend connected, simulated network" : "Backend connected, Mininet",
    down: "Backend offline",
  }[state];
  return <span className={`conn is-${state}`} role="status"><i aria-hidden="true" />{text}</span>;
}
