# frontend/ — React app (Member C)

Vite + React + React Router. Until the API exists (week 3), every page reads
the shared sample files in `../data/samples/` through `src/api/client.js`.

```bash
cd ~/NETREPLAY/frontend
npm install        # first time only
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
- `src/components/ScenarioPanel.jsx` — scenario selector with a step-by-step description;
  the Run button is enabled once the API is connected (week 3).
