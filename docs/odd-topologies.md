# Odd topologies and failure edge cases (week 4, A)

What we found while running NETREPLAY on topologies other than the demo, and
what was fixed or documented. Each item says where it is handled.

## User-built example topologies (`data/topologies/`)

| Topology | Nodes | What is different from the demo | What it teaches |
|---|---|---|---|
| `parallel-links` | 6 | Two routers joined by two links (10 Mbps primary, 2 Mbps backup); hosts attach straight to routers, no switches | Recovery works, but throughput stays at about 2 Mbps: the backup path's capacity matters, not only that it exists |
| `router-ring` | 10 | Four routers in a ring; the failed link r2–r3 is not attached to the source router r1 | The router that must change (r1) is not next to the failure; r2 sees the failure and answers "unreachable" |
| `campus-11` | 11 | Close to the 12-node limit; a switch-to-switch link (s1–s2); 0.5 s failover | A shorter failover delay gives a shorter outage (compare with the demo's 2 s) |

Load them (and run them) through the API:

```bash
cd backend
python -m scripts.load_examples          # create topologies + scenarios
python -m scripts.load_examples --run    # also run each one and print the results
```

### Results on the VM

From `load_examples --run` on 2026-12-05, plus `test_paths.py` for the throughput of each path.

| Run | Topology | Outcome | Recovery | Throughput back to 80% | Pings lost | Primary → backup throughput |
|---|---|---|---|---|---|---|
| 12 | campus-11 (0.5 s failover) | recovered | 0.50 s | never | 2/150 | 17.1 → 9.1 Mbps |
| 13 | parallel-links | recovered | 2.56 s | never | 15/150 | 9.4 → 1.85 Mbps |
| 14 | router-ring | recovered | 2.12 s | 2.97 s | 10/150 | 9.3 → 9.1 Mbps |
| 15 | **Throughput may never return to 80% of normal** when the backup path has less capacity (runs 12 and 13). Not a bug, but nothing explained it. | Fixed: new insight rule ("throughput settled at 1.9 Mbps, 19% of normal: the backup path has less capacity") and a note on the Compare page. |
| 16 | **One-way scenario runs can stall for 25–40 s at the end** (intermittent). The stall starts when iperf3 is force-stopped at duration + 3 s while its TCP connection is stuck (data in flight that can never be acknowledged, because replies have no route back). The whole runner stops making progress, but the process is not in the stopped state (a watchdog checking every 0.5 s never saw it stopped), so it is not job control. | Contained, cause not fully known: results are always correct (events and measurements are saved while running; a late shutdown after the traffic finished counts as completed; the backend rebuilds results if the runner never writes them). Only the run's duration grows (up to ~70 s). The UI says "taking longer than usual". The demo shows this scenario from a recorded run. |

"Never" is correct for runs 12 and 13: their backup paths carry less than 80% of
the primary path's throughput, so the 80% threshold cannot be reached (finding 15).

## Findings

| # | Finding | Status / where |
|---|---|---|
| 1 | **A backup path is not always longer.** With parallel links or an equal-length detour (ring), TTL is the same on both paths. `test_paths.py` assumed it always drops. | Fixed: TTL is now printed for information only (`simulation/test_paths.py`). |
| 2 | **Linux removes routes when a link goes down.** A cut link deletes the connected network and every static route whose next hop was on it; the router then answers "Destination Net Unreachable". | Documented in insights and in the validation simulator (`app/services/validation.py`). |
| 3 | **Restoring a link does not restore its static routes.** After `restore_link_at_s` the interface comes back, but the deleted static route does not: traffic stays on the backup routes. | Documented. A scenario that wants traffic back on the primary needs a later `route_change`. |
| 4 | **Failing a host's only link cannot be recovered** by any router backup route. | Validation warns: "h1 has no default gateway (or its gateway's link is down) … expected not to recover". |
| 5 | **Backup routes must exist in both directions.** One-way backups deliver requests but lose every reply. | Validation warns before the run; insight names the missing return route (`demo_scenario_one_way_backup.json`). |
| 6 | **A loop made only of switches** floods packets forever (Mininet's OVS bridges have no spanning tree). | Refused by validation (422). One switch-to-switch link is fine (`campus-11`). |
| 7 | **A gateway or next hop that no node owns** silently drops traffic. | Refused by validation (422). |
| 8 | **iperf3 can hang forever** when its connection cannot close (no return path), ignoring `-t`. | Fixed: traffic tools run under `timeout -s KILL duration+3`; non-blocking waits (`simulation/runner.py`). |
| 9 | **Runs froze when started from uvicorn's terminal.** | Fixed: the runner is started with no stdin and in its own session (`backend/app/services/run_manager.py`). |
| 10 | **`ping -w` exits at the first ICMP error** (the failure itself). | Fixed: `ping -c` (`simulation/runner.py`). |
| 11 | **Mininet's default 1000-packet queue** adds ~300 ms of queueing delay under iperf3 (bufferbloat), hiding the path change. | Fixed: queue ≈ 20 ms at the link rate (`simulation/builder.py`). |
| 12 | **`sch_htb quantum is big` warnings** on 100 Mbps links. | Harmless, documented. |
| 13 | **A failover delay of 0 s still loses a few pings**: installing routes takes milliseconds and ARP must resolve the new next hop. | Expected; visible in a 0 s run. |
| 14 | **Lossy backup links** (`loss_pct` > 0) can delay "recovered": recovery needs 2 s with no lost ping. | Documented; by design (the definition is fixed in the plan). |
