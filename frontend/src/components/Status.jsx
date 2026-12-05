import { Link } from "react-router-dom";

// Shared loading / error / empty states so every page handles them the same way.
export function Loading() {
  return <p className="muted" aria-live="polite">Loading…</p>;
}

export function ErrorBox({ error }) {
  const msg = String(error?.message ?? error);
  if (msg.startsWith("Cannot reach the API")) {
    return (
      <div className="error-box" role="alert">
        <b>The backend is not running (or not reachable).</b>
        <p>Start it in a terminal, then reload this page:</p>
        <pre>cd ~/NETREPLAY && source venv/bin/activate && cd backend{"\n"}uvicorn app.main:app --reload</pre>
      </div>
    );
  }
  return (
    <div className="error-box" role="alert">
      {msg}
      {error?.problems?.length > 0 && (
        <ul>{error.problems.map((p, i) => <li key={i}>{p.field ? `${p.field}: ` : ""}{p.message}</li>)}</ul>
      )}
    </div>
  );
}

// "Nothing here yet" with a next step.
export function Empty({ title, children, to, action }) {
  return (
    <div className="empty">
      <p><b>{title}</b></p>
      {children && <p className="muted">{children}</p>}
      {to && <Link className="button-link" to={to}>{action}</Link>}
    </div>
  );
}
