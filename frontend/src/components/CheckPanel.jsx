// Shows the backend's verdict on what is being edited: problems (block saving),
// warnings (allowed, but explained) and, for scenarios, the packet paths.
export default function CheckPanel({ check, checking }) {
  if (!check) return <div className="check-panel muted">{checking ? "Checking…" : "Not checked yet."}</div>;
  const ok = check.valid;
  return (
    <div className={`check-panel ${ok ? "is-ok" : "is-bad"}`} aria-live="polite">
      <p className="check-title">{ok ? "✓ " : "✗ "}{check.message}{checking && <span className="muted"> (checking…)</span>}</p>
      {check.problems?.length > 0 && (
        <ul>
          {check.problems.map((p, i) => (
            <li key={i}>{p.field ? <code>{prettyField(p.field)}</code> : null} {p.message}</li>
          ))}
        </ul>
      )}
      {check.warnings?.length > 0 && (
        <>
          <p className="check-sub">Warnings (you can still run it):</p>
          <ul className="warnings">{check.warnings.map((w, i) => <li key={i}>⚠ {w}</li>)}</ul>
        </>
      )}
      {check.paths && Object.keys(check.paths).length > 0 && (
        <>
          <p className="check-sub">Where packets will go:</p>
          <table className="paths">
            <tbody>
              {Object.entries(check.paths).map(([k, v]) => (
                <tr key={k} className={v.includes("✗") ? "is-broken" : undefined}>
                  <td>{k}</td><td><code>{v}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

// "nodes.2.interfaces.0.ip" -> "node 3 › interface 1 › ip"
function prettyField(f) {
  return f
    .split(".")
    .map((part, i, all) => {
      if (/^\d+$/.test(part)) return null;
      if (["host", "switch", "router", "link_failure", "route_change"].includes(part)) return null; // union tags
      const next = all[i + 1];
      const n = /^\d+$/.test(next ?? "") ? ` ${Number(next) + 1}` : "";
      const name = { nodes: "node", links: "link", interfaces: "interface", routes: "route",
                     backup_routes: "backup route", route_changes: "route change" }[part] ?? part;
      return name + n;
    })
    .filter(Boolean)
    .join(" › ");
}
