# NETREPLAY JSON contracts — schema v1 (DRAFT for review)

Status: **v1 — decisions settled** (see the end of this file). Becomes FROZEN once A and C confirm on day 5.
After the freeze, changes go through B and are announced to all three.

| Contract | JSON Schema | Pydantic model | Sample |
|---|---|---|---|
| Topology | `schemas/topology.schema.json` | `backend/app/schemas/topology.py` | `data/samples/demo_topology.json` |
| Scenario | `schemas/scenario.schema.json` | `backend/app/schemas/scenario.py` | `data/samples/demo_scenario_link_failure.json`, `demo_scenario_route_change.json` |
| Results | `schemas/results.schema.json` | `backend/app/schemas/results.py` | `data/samples/demo_results.json` |

The JSON Schema files are **generated** from the Pydantic models
(`cd backend && python -m scripts.export_schemas`). Edit the models, never the
generated files. The JSON Schema covers shapes, types, name patterns and
ranges; cross-field rules (e.g. "link points at an existing node") are only in
the Pydantic models and run in the backend.

## Conventions (all contracts)

- `schema_version: "1.0"` in every file.
- Unknown fields are rejected (`extra = forbid`) — typos fail loudly.
- Time `t` is always **seconds from run start (t0)**, a float.
- Units are in field names: `_ms`, `_s`, `_mbps`, `_pct`.
- Node ids: `[a-z0-9_-]{1,8}`. Max **12 nodes** per topology.
- Interface names: `<node>-eth<N>` (max 15 chars), and the prefix must be the node's own id.
- Link ids: `[a-z0-9_-]{1,17}`, e.g. `r1-r2`.

## Topology

```json
{ "id": "r1", "type": "router",
  "interfaces": [{ "name": "r1-eth1", "ip": "10.0.12.1/30" }],
  "routes": [{ "destination": "10.0.2.0/24", "next_hop": "10.0.12.2" }] }
```

- Node `type`: `host` (exactly 1 interface, optional `default_gateway`), `switch` (no interfaces), `router` (1–8 interfaces, static `routes`).
- Link: `node_a`, `intf_a`, `node_b`, `intf_b`, optional `bandwidth_mbps` (0–1000], `delay_ms` [0–1000], `loss_pct` [0–100] → applied with TCLink.
- **Switch ends leave the interface out**; Mininet names switch ports itself.
- Checked now: unique ids/IPs, link ends exist, every host/router interface is on exactly one link, router–router links share a subnet, gateways and next hops are on a directly connected subnet.
- Checked in week 4 (stubs in `app/services/validation.py`): connected graph, no switch-only cycles, end-to-end forward and return paths.

**For A:** interface names and IPs in the JSON are authoritative — pass them as
`intfName1/intfName2` and set IPs explicitly rather than relying on Mininet's
link order. Routers need `net.ipv4.ip_forward=1`.

## Scenario

Discriminated by `type`. Shared fields: `name`, `duration_s` (10–120, default 30),
`traffic.ping {src, dst, interval_s=0.2}`, `traffic.iperf {client, server, interval_s=1.0}`.
Ping and iperf must use **separate host pairs**.

| `type` | Fields |
|---|---|
| `link_failure` (MVP) | `target_link`, `failure_at_s` (≥8, default 10), `failover_delay_s` (default 2), `backup_routes[] {router, destination, next_hop}`, optional `restore_link_at_s` |
| `route_change` | `change_at_s` (≥8, default 10), `route_changes[] {router, destination, next_hop}` |
| `congestion` | *stretch — to be added as v1.1 (new type, non-breaking)* |

A route switch must happen before the run ends. When a scenario is saved
under a topology, the backend checks that the target link exists, routers in
the route lists are routers with a directly connected next hop, and traffic
endpoints are hosts.

## Results

```text
status   pending | running | completed | failed | cancelled | timeout
outcome  recovered | not_recovered | incomplete | null (not processed yet)
events   [{t, type, details}]
metrics  [{t, kind, latency_ms, throughput_mbps, packet_loss_pct}]
summary  {baseline_throughput_mbps, avg/max_latency_ms, avg_throughput_mbps,
          packet_loss_pct, pings_sent, pings_lost, route_switch_delay_s,
          recovery_time_s, throughput_recovery_time_s}
insights [{t, kind, text, concept}]
raw      {ping, iperf}   (raw tool output text)
```

**Event types:** `run_start`, `link_down` / `link_up` (`details.link`),
`route_switch` (`details.router`, `.destination`, `.next_hop`, one event per
router), `recovery_detected`, `congestion_start` / `congestion_end` (reserved for the stretch goal), `run_end`.

**Metric rows** (same as the `metrics` table):
- `kind: "ping"` — one per probe (every 0.2 s). `latency_ms` = RTT or `null` if lost; `packet_loss_pct` is 0 or 100.
- `kind: "interval"` — one per 1 s interval **ending at `t`**: iperf3 `throughput_mbps`, loss % of that second's pings, mean RTT of received pings.
- **For C:** the three charts use the `interval` rows; the `ping` rows give a fine-grained latency line if wanted.

**Recovery definitions** (from the plan):
- `recovery_time_s = recovery_detected − link_down`; recovery = first successful ping after the failure, followed by 2 s without loss, timestamped at that first ping.
- Baseline throughput = mean of the intervals after the 2 s warm-up up to `link_down`.
- `throughput_recovery_time_s` = start of the first two consecutive intervals at ≥80% of baseline, minus `link_down`.

**Insights:** `kind` ∈ `baseline, failure, route_switch, recovery, failed_recovery, incomplete, takeaway`;
`concept` ∈ `static_route, failover_delay, packet_loss, throughput_drop` or null (links to a concept card).
The model enforces that explanations agree with measurements:
- `recovered` needs a `recovery_detected` event and `recovery_time_s`, and no failed/incomplete insights.
- `not_recovered` must have no recovery event, no `recovery` insight, `recovery_time_s = null`.
- `incomplete` may only carry `incomplete` insights (neutral message).

**Who fills what:** A's runner → `events`, `metrics` (ping rows at least), `raw`, `status`.
B's processor → interval rows, `summary`, `outcome`, `insights`. C reads everything.

## In the database

- `runs.summary` = `{"outcome", "stats": <summary>, "insights": [...]}`.
- `runs.raw_ping`, `runs.raw_iperf` — new text columns (v1).
- `metrics.kind` — new column (v1). DB columns `latency`/`throughput`/`packet_loss` are in ms / Mbit/s / %.

## Review decisions (v1)

1. **Minimum time before the failure: 8 s** (was 5). The plan's baseline ignores a 2 s
   warm-up and averages up to `link_down` ("about 8 s" with the failure at 10 s). With 5 s,
   the baseline would be only 3 one-second iperf intervals, so one noisy second shifts the
   80% recovery threshold a lot. 8 s keeps at least 6 intervals. Default stays 10 s.
2. **Route switch timing: each router gets its own `route_switch` event, stamped with the
   real time its route was installed** (r1 first, then r2; a few ms apart is expected).
   Don't round them to the same value; the processor uses the first one for
   `route_switch_delay_s` and the replay shows both. No schema change.
3. **Metrics stay one list in the file and the DB.** The API will offer
   `GET /runs/{id}/metrics?kind=interval|ping`, so C can ask for just the chart rows.
   Until the API exists, C filters the sample: `metrics.filter(m => m.kind === "interval")`.
   No schema change.
4. **Congestion:** event types `congestion_start` / `congestion_end` are reserved in results v1
   now, so the results format never has to change. The `congestion` scenario type will be added
   as v1.1 only if the stretch goal starts; adding a new type doesn't break existing files.
