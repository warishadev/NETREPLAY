import { useEffect, useState } from "react";
import { getRunStatus } from "../api/client.js";

const POLL_MS = 1000;

// Shown while a run is pending/running: polls /runs/{id}/status every second
// and calls onDone(status) once the run has finished (any final status).
export default function RunProgress({ runId, duration, onDone }) {
  const [status, setStatus] = useState(null);
  const [started, setStarted] = useState(() => Date.now());
  const [now, setNow] = useState(Date.now());
  const [error, setError] = useState(null);

  useEffect(() => {
    let alive = true;
    let timer;
    async function poll() {
      try {
        const s = await getRunStatus(runId);
        if (!alive) return;
        setStatus(s);
        setError(null);
        if (s.status === "running" && s.started_at) {
          // Server times are UTC. Use them only if plausible: a wrong clock on
          // either side would otherwise show nonsense; then count from page load.
          const t = Date.parse(s.started_at.endsWith("Z") ? s.started_at : `${s.started_at}Z`);
          const age = (Date.now() - t) / 1000;
          if (age >= 0 && age < (duration ?? 30) + 120) setStarted(t);
        }
        if (!["pending", "running"].includes(s.status)) {
          onDone(s);
          return;
        }
      } catch (e) {
        if (alive) setError(e);
      }
      timer = setTimeout(poll, POLL_MS);
    }
    poll();
    const clock = setInterval(() => setNow(Date.now()), 250);
    return () => {
      alive = false;
      clearTimeout(timer);
      clearInterval(clock);
    };
  }, [runId, onDone, duration]);

  const elapsed = Math.max(0, (now - started) / 1000);
  // setup (~4 s) + duration + teardown (~3 s); never show 100% before it is done
  const expected = (duration ?? 30) + 7;
  const pct = Math.min(95, (elapsed / expected) * 100);
  const phase = status?.status === "running" ? "Running in Mininet" : "Starting";

  return (
    <div className="run-progress" aria-live="polite">
      <p><b>{phase}…</b> {elapsed.toFixed(0)} s of about {expected.toFixed(0)} s</p>
      <div className="bar"><div style={{ width: `${pct}%` }} /></div>
      <p className="muted">
        The network is built, traffic runs for {duration ?? "?"} s with the scenario's failure,
        then results are measured and explained. This page updates by itself.
      </p>
      {elapsed > expected + 5 && (
        <p className="note-box">
          Taking longer than usual. The measurements are usually already complete; the network is being
          shut down. A scenario where replies have no way back (like the one-way backup) can take up to
          about 70 s. The page will update by itself.
        </p>
      )}
      {error && <p className="error-box">Lost contact with the API: {error.message}. Retrying…</p>}
    </div>
  );
}
