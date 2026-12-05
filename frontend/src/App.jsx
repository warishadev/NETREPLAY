import { NavLink, Route, Routes } from "react-router-dom";
import { isMock } from "./api/client.js";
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
        <div className="brand">NETREPLAY <span>Network Failure Replay</span></div>
        <nav>
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}>{label}</NavLink>
          ))}
        </nav>
        {isMock && <span className="badge" title="Using data/samples, not the API">sample data</span>}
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
