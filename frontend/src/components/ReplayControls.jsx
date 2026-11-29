// Play / pause / resume / reset, speed and a scrubber for the replay time.
export default function ReplayControls({ replay, duration }) {
  const { t, playing, speed } = replay;
  const label = playing ? "Pause" : t == null ? "Replay" : t >= duration ? "Replay again" : "Resume";
  return (
    <div className="replay" role="group" aria-label="Replay controls">
      <button className="primary" onClick={playing ? replay.pause : replay.play}>
        {playing ? "❚❚ " : "▶ "}{label}
      </button>
      <button className="secondary" onClick={replay.reset} disabled={t == null}>
        ↺ Reset
      </button>
      <label className="replay-speed">
        Speed{" "}
        <select value={speed} onChange={(e) => replay.setSpeed(Number(e.target.value))}>
          {[1, 2, 4, 8].map((v) => <option key={v} value={v}>{v}×</option>)}
        </select>
      </label>
      <input type="range" min={0} max={duration} step={0.1} value={t ?? duration}
             aria-label="Replay time" onChange={(e) => replay.seek(Number(e.target.value))} />
      <span className="replay-time num">
        {t == null ? "full run" : `t = ${t.toFixed(1)} s / ${duration} s`}
      </span>
    </div>
  );
}
