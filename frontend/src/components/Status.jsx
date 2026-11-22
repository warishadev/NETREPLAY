// Shared loading / error states so every page handles them the same way.
export function Loading() {
  return <p className="muted">Loading…</p>;
}

export function ErrorBox({ error }) {
  return <div className="error-box">Could not load data: {String(error?.message ?? error)}</div>;
}
