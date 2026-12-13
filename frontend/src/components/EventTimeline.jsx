// Events as a horizontal strip on the run's time axis, then a readable list.

const LABEL = {
  run_start: "Run started",
  link_down: "Link down",
  link_up: "Link back up",
  route_switch: "Route switched",
  recovery_detected: "Recovered",
  run_end: "Run ended",
  congestion_start: "Congestion started",
  congestion_end: "Congestion ended",
};

export function describeEvent(e) {
  const d = e.details ?? {};
  switch (e.type) {
    case "link_down": return `Link ${d.link} was cut`;
    case "link_up": return `Link ${d.link} came back up`;
    case "route_switch": return `${d.router} now sends ${d.destination} via ${d.next_hop}`;
    case "recovery_detected": return "First ping through after the failure, then 2 s with no loss";
    case "run_start": return "Ping and iperf3 started (t = 0)";
    case "run_end": return "Traffic stopped";
    default: return "";
  }
}

export default function EventTimeline({ events, duration, replayT = null }) {
  const future = (e) => replayT != null && e.t > replayT;
  const pct = (t) => `${Math.min(100, Math.max(0, (t / duration) * 100))}%`;
  return (
    <div className="timeline">
      <div className="timeline-strip" aria-hidden="true">
        {replayT != null && <span className="timeline-now" style={{ left: pct(replayT) }} />}
        {events.map((e, i) => (
          <span key={i} className={`timeline-dot ev-${e.type}${future(e) ? " is-future" : ""}`} style={{ left: pct(e.t) }}
                title={`${LABEL[e.type] ?? e.type} at ${e.t.toFixed(2)} s`} />
        ))}
      </div>
      <ol className="timeline-list">
        {events.map((e, i) => (
          <li key={i} className={future(e) ? "is-future" : undefined}>
            <span className="num">{e.t.toFixed(2)} s</span>
            <b>{LABEL[e.type] ?? e.type}</b>
            <span>{describeEvent(e)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
