# frontend/ — React app (Member C)

Vite + React + React Router. Talks to B's API when `frontend/.env` sets
`VITE_API_URL`; without it, every page reads the sample files in `../data/samples/`.

```bash
cd ~/NETREPLAY/frontend
npm install        # first time only
cp .env.example .env   # use the real API (restart npm run dev after changing .env)
npm run dev        # http://localhost:5173
```

## Layout

| Path | Page |
|---|---|
| `/` | Home |
| `/topologies`, `/topologies/:id` | Topology list and topology view |
| `/runs`, `/runs/:id` | Run list and run detail (summary, topology, events, insights) |
| `/compare` | Placeholder (week 4) |

- `src/api/client.js` — the only place that fetches data. To use B's API, create
  `frontend/.env` with `VITE_API_URL=http://127.0.0.1:8000`; pages don't change.
- `src/components/TopologyView.jsx` — SVG topology drawing; `downLinks` and
  `highlightLinks` props are ready for replay.
- `src/lib/layout.js` — deterministic layout (same picture every time).

- `src/components/RunCharts.jsx` + `charts/TimeSeriesChart.jsx` — latency (every ping,
  gaps for lost pings), throughput and loss per second on one shared time axis; event
  markers, shaded outage, a crosshair that moves across all three, and a table view.
- `src/components/EventTimeline.jsx` — events on a strip plus a readable list.
- `src/components/ScenarioPanel.jsx` — scenario selector with a step-by-step description
  and a Run button (POST /scenarios/{id}/runs; 409 shows "another run in progress").
- `src/components/RunProgress.jsx` — polls /runs/{id}/status every second while a run is
  pending/running, then the run page loads the results.
- `src/lib/replay.js` + `components/ReplayControls.jsx` — client-side replay: play, pause,
  resume, reset, speed, scrubber. Charts, network drawing (failed link, links used by
  backup routes), events and insights all follow the replay time.
