import { isMock } from "../api/client.js";

// Scenario selector + a plain-language description of what will happen.
export function describeScenario(s) {
  const routes = (list) =>
    list.map((r) => `${r.router}: ${r.destination} via ${r.next_hop}`).join("; ");
  if (s.type === "link_failure") {
    const sw = s.failure_at_s + (s.failover_delay_s ?? 2);
    return [
      `Ping ${s.traffic.ping.src} → ${s.traffic.ping.dst} every ${s.traffic.ping.interval_s ?? 0.2} s and iperf3 ${s.traffic.iperf.client} → ${s.traffic.iperf.server} for ${s.duration_s} s.`,
      `At ${s.failure_at_s} s, link ${s.target_link} is cut.`,
      `At ${sw} s (after a ${s.failover_delay_s ?? 2} s failover delay), backup routes are installed: ${routes(s.backup_routes)}.`,
      s.restore_link_at_s != null ? `At ${s.restore_link_at_s} s, the link comes back up.` : null,
    ].filter(Boolean);
  }
  if (s.type === "route_change") {
    return [
      `Ping ${s.traffic.ping.src} → ${s.traffic.ping.dst} and iperf3 ${s.traffic.iperf.client} → ${s.traffic.iperf.server} for ${s.duration_s} s.`,
      `At ${s.change_at_s} s, routes change with no failure: ${routes(s.route_changes)}.`,
    ];
  }
  return [`Scenario type ${s.type}.`];
}

export default function ScenarioPanel({ scenarios, selectedId, onSelect, onRun, running }) {
  const selected = scenarios.find((s) => s.id === selectedId);
  return (
    <div className="scenario-panel">
      <label>
        Scenario{" "}
        <select value={selectedId ?? ""} onChange={(e) => onSelect(Number(e.target.value) || null)}>
          <option value="">Choose a scenario…</option>
          {scenarios.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} ({s.scenario_json.type.replace("_", " ")}){!isMock && !s.read_only && scenarios.some((x) => x.read_only) ? ", yours" : ""}
            </option>
          ))}
        </select>
      </label>
      {selected && (
        <>
          <ol className="scenario-steps">
            {describeScenario(selected.scenario_json).map((line, i) => <li key={i}>{line}</li>)}
          </ol>
          <button className="primary" disabled={isMock || running} onClick={() => onRun?.(selected)}
                  title={isMock ? "Needs the backend on the project VM" : undefined}>
            {running ? "Starting…" : "Run this scenario"}
          </button>
          {isMock && <span className="muted"> Running experiments needs the backend, which runs Mininet on the project VM.</span>}
          {!isMock && <span className="muted"> Takes about {Math.round(selected.scenario_json.duration_s + 7)} s in Mininet.</span>}
        </>
      )}
    </div>
  );
}
