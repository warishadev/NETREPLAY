# Demo scenario variability (2026-12-05)

Each scenario run 3 times through the API on the VM. Values: mean ± standard deviation.

## Scenario 1: r1-r2 link failure

Runs: 16, 17, 18 · outcomes: recovered ×3

| Measure | Value |
|---|---|
| Recovery (s) | 2.15 ± 0.02 (min 2.127, max 2.168) |
| Throughput back (s) | 3.97 ± 1.00 (min 2.964, max 4.967) |
| Pings lost | 14.00 ± 1.73 (min 13, max 16) |
| Avg latency (ms) | 54.74 ± 0.60 (min 54.1, max 55.28) |
| Avg throughput (Mbps) | 8.45 ± 0.35 (min 8.04, max 8.67) |

## Scenario 2: planned switch to r3 path

Runs: 19, 20, 21 · outcomes: recovered ×3

| Measure | Value |
|---|---|
| Recovery (s) | 0.10 ± 0.00 (min 0.096, max 0.098) |
| Throughput back (s) | 0.33 ± 0.57 (min 0, max 0.987) |
| Pings lost | 3.33 ± 2.52 (min 1, max 6) |
| Avg latency (ms) | 55.08 ± 1.53 (min 53.46, max 56.51) |
| Avg throughput (Mbps) | 9.44 ± 0.04 (min 9.4, max 9.48) |

## Scenario 3: one-way backup (mistake)

Runs: 22, 23, 24 · outcomes: not_recovered ×1, None ×2

| Measure | Value |
|---|---|
| Recovery (s) | — |
| Throughput back (s) | — |
| Pings lost | 103 |
| Avg latency (ms) | 36.46 |
| Avg throughput (Mbps) | 3.33 |

