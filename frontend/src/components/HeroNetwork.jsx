import { useEffect, useRef, useState } from "react";

// The demo network, drawn by hand for the Home page, replaying the link-failure
// experiment as a loop: traffic over r1–r2, the link is cut and packets are
// dropped at r1, then backup routes via r3 are installed and traffic resumes.
// `recovery` (seconds) is the measured recovery time shown in the caption.

const N = {
  h1: [48, 86], h3: [48, 214], s1: [146, 150], r1: [262, 150],
  r3: [380, 46], r2: [498, 150], s2: [614, 150], h2: [712, 86], h4: [712, 214],
};
const LINKS = [
  ["h1", "s1"], ["h3", "s1"], ["s1", "r1"], ["r1", "r2"], ["r1", "r3"], ["r3", "r2"],
  ["r2", "s2"], ["s2", "h2"], ["s2", "h4"],
];
const KIND = { h: "host", s: "switch", r: "router" };
const PRIMARY = ["h1", "s1", "r1", "r2", "s2", "h2"];
const BACKUP = ["h1", "s1", "r1", "r3", "r2", "s2", "h2"];

// Loop timeline (seconds). The outage is scaled to the measured recovery time.
const T_FAIL = 3.2;
const LOOP = 11.5;
const SPEED = 260; // px per second
const EVERY = 0.32; // a packet every 0.32 s

function pathPoints(path) {
  const pts = path.map((id) => N[id]);
  const lens = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]));
  return { pts, lens, total: lens.reduce((a, b) => a + b, 0) };
}
const P = pathPoints(PRIMARY);
const B = pathPoints(BACKUP);
const TO_R1 = P.lens[0] + P.lens[1]; // distance h1 → r1 (same on both paths)

function pointAt({ pts, lens }, d) {
  for (let i = 0; i < lens.length; i++) {
    if (d <= lens[i]) {
      const k = d / lens[i];
      return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k];
    }
    d -= lens[i];
  }
  return pts[pts.length - 1];
}

function frame(t, outage) {
  const tSwitch = T_FAIL + outage;
  const packets = [];
  const drops = [];
  for (let e = -2; e < t; e += EVERY) {
    const age = t - e;
    if (age < 0) continue;
    const d = age * SPEED;
    const viaBackup = e >= tSwitch - TO_R1 / SPEED; // reaches r1 after the switch
    const path = viaBackup ? B : P;
    if (d > path.total) continue;
    const atR1 = e + TO_R1 / SPEED; // when it arrives at r1
    const lost = !viaBackup && atR1 >= T_FAIL && atR1 < tSwitch;
    const inFlightOnLink = !viaBackup && atR1 < T_FAIL && d > TO_R1 && e + (TO_R1 + P.lens[2]) / SPEED > T_FAIL;
    if (lost || inFlightOnLink) {
      const dropT = lost ? atR1 : T_FAIL;
      if (t - dropT < 0.35 && t >= dropT) drops.push({ key: e, at: lost ? N.r1 : pointAt(P, (dropT - e) * SPEED), age: t - dropT });
      if (t >= dropT) continue;
    }
    packets.push({ key: e, at: pointAt(path, d) });
  }
  return { packets, drops };
}

export default function HeroNetwork({ recovery = 2.17 }) {
  const outage = Math.min(Math.max(recovery, 0.5), 4);
  const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const [t, setT] = useState(reduced ? T_FAIL + outage + 2 : 0);
  const raf = useRef(0);

  useEffect(() => {
    if (reduced) return undefined;
    let start = performance.now();
    const tick = (now) => {
      let s = (now - start) / 1000;
      if (s > LOOP) {
        start = now;
        s = 0;
      }
      setT(s);
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [reduced]);

  const failed = t >= T_FAIL;
  const switched = t >= T_FAIL + outage;
  const { packets, drops } = reduced ? { packets: [], drops: [] } : frame(t, outage);
  const mid = [(N.r1[0] + N.r2[0]) / 2, (N.r1[1] + N.r2[1]) / 2];

  let status;
  if (!failed) status = <>Traffic flows h1 → r1 → r2 → h2</>;
  else if (!switched) status = <span className="s-down">Link r1–r2 cut: packets dropped at r1, outage {(t - T_FAIL).toFixed(1)} s</span>;
  else status = <span className="s-up">Backup route via r3 installed: recovered in {recovery.toFixed(2)} s</span>;

  return (
    <figure className="hero-figure">
      <svg viewBox="0 0 760 260" role="img"
           aria-label={`The demo network. When link r1–r2 fails, traffic stops until backup routes via r3 are installed; measured recovery ${recovery.toFixed(2)} seconds.`}>
        {LINKS.map(([a, b]) => {
          const id = `${a}-${b}`;
          const cls = id === "r1-r2" && failed ? "net-link is-down"
            : (id === "r1-r3" || id === "r3-r2") && switched ? "net-link is-backup" : "net-link";
          return <line key={id} className={cls} x1={N[a][0]} y1={N[a][1]} x2={N[b][0]} y2={N[b][1]} />;
        })}
        {failed && (
          <g transform={`translate(${mid[0]} ${mid[1]})`}>
            <line className="net-cut" x1={-8} y1={-8} x2={8} y2={8} />
            <line className="net-cut" x1={-8} y1={8} x2={8} y2={-8} />
          </g>
        )}
        {packets.map((p) => <circle key={p.key} className="net-packet" cx={p.at[0]} cy={p.at[1]} r={4} />)}
        {drops.map((p) => (
          <circle key={`d${p.key}`} className="net-drop" cx={p.at[0]} cy={p.at[1]} r={4 + p.age * 22} opacity={1 - p.age / 0.35} />
        ))}
        {Object.entries(N).map(([id, [x, y]]) => {
          const kind = KIND[id[0]];
          return (
            <g key={id}>
              {kind === "router" ? <circle cx={x} cy={y} r={23} fill="var(--router)" stroke="var(--bg)" strokeWidth={3} />
                : kind === "switch" ? <rect x={x - 22} y={y - 15} width={44} height={30} rx={4} fill="var(--switch)" stroke="var(--bg)" strokeWidth={3} />
                : <rect x={x - 19} y={y - 19} width={38} height={38} rx={8} fill="var(--host)" stroke="var(--bg)" strokeWidth={3} />}
              <text className="net-node-label" x={x} y={y + 4.5} textAnchor="middle">{id}</text>
            </g>
          );
        })}
      </svg>
      <figcaption className="hero-status" aria-live="off">{status}</figcaption>
    </figure>
  );
}
