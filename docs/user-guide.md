# NETREPLAY user guide

NETREPLAY runs network failure experiments in an emulated network and explains what
happened. This guide is for students using the app at http://localhost:5173.

## The idea in one minute

- A **topology** is a small network: hosts (computers), switches and routers, joined by links.
- Routers forward packets using **static routes** ("to reach network X, send to next hop Y").
- A **scenario** says what happens during a 30-second experiment:
  - **Link failure:** a link is cut; after a *failover delay*, *backup routes* are installed.
  - **Route change:** routes are switched on purpose, with no failure.
- During a **run**, one host pings another every 0.2 s and a second pair sends TCP traffic
  (iperf3). NETREPLAY records latency, throughput and lost packets, then explains the result.

## Pages

| Page | What you do there |
|---|---|
| **Home** | Start here |
| **Topologies** | See networks; open one to run its scenarios, edit it, duplicate it, or add a scenario |
| **Runs** | Every saved run, with its outcome and recovery time |
| **Run page** | Results, charts, explanations, replay, downloads |
| **Compare** | Two runs side by side |

## Run an experiment

1. **Topologies** → open a topology (e.g. *demo-9node*).
2. Choose a scenario in the list. Its steps are described and the link it cuts is highlighted.
3. Press **Run this scenario**. A progress bar shows the run (~40 s). Only one run can go at a
   time; if someone else's is running, wait and try again.
4. The results appear by themselves.

## Read the results

- **Outcome:** *Recovered* (traffic flows again), *Did not recover* (no stable recovery before
  the end), or *Incomplete* (not enough measurements to say).
- **Recovery time:** from the failure to the first ping that got through *and* was followed by
  2 s without loss.
- **Throughput back to 80%:** when TCP traffic reached 80% of its normal rate again. Often later
  than ping (TCP waits longer and longer between retries), or *never* if the backup path is slower.
- **Charts** (hover to read values; all three share one time axis):
  - *Latency:* gaps are pings with no reply; a higher line afterwards means a longer path.
  - *Throughput:* drops to about 0 during the outage.
  - *Packet loss per second.*
  - The shaded area runs from the failure to the confirmed recovery.
- **What this run shows:** step-by-step explanations. Click **Concept: …** for a short card on
  the idea behind it, what to look for, and an experiment to try.

## Replay

**Replay** plays the run again (1×–8×). **Pause / Resume**, or drag the slider to any moment.
Everything follows the replay time: the failed link turns **red**, links used by installed
backup routes turn **blue**, charts draw up to the cursor, and explanations appear in order.

## Compare two runs

**Compare** → choose run A and run B. You get notes in plain language, a table of results
(✓ = better; under 5% difference counts as the same), overlay charts (A solid blue, B dashed
orange) and the configuration differences. Good experiments:
- the same scenario twice (how much do results vary?)
- the same failure with a shorter failover delay
- a scenario that recovers vs. one that does not

## Build your own topology

**Topologies → + New topology**, or **Duplicate** an existing one and change it.

- **Nodes:** add hosts, switches and routers (up to 12). Names: lowercase letters, digits,
  `_` or `-`, up to 8 characters.
- **Hosts:** one interface with an IP and prefix (e.g. `10.0.1.10/24`) and a **default gateway**
  (the IP of the router on the same network).
- **Routers:** one interface per network they connect to. Router-to-router links usually get a
  tiny network of their own (e.g. `10.0.12.1/30` and `10.0.12.2/30`). Add **static routes** for
  every network that is not directly connected.
- **Links:** pick both ends and their interfaces (switch ports are automatic). Optional
  bandwidth (Mbps), delay (ms) and loss (%).
- The panel on the right checks the network **while you type** and explains problems
  (unreachable next hop, network split into pieces, loop of switches…). **Save** works once it is ✓.

## Build your own scenario

On a topology page → **+ New scenario** (or select one → **Duplicate this scenario**).

- Choose the type, timings, and two **separate** host pairs for ping and iperf3.
- For a link failure: the link to cut, when, the failover delay, and the **backup routes**.
  Routes are one-way: install them **in both directions** (on the router at each end of the detour).
- The panel shows problems (must fix), **warnings** (allowed, e.g. "expected not to recover"), and
  **where packets will go** before and after the failure; a ✗ marks a broken path.

## Downloads

On a run page: **Download JSON** (everything), **Metrics CSV**, **Events CSV**. On the Compare
page: **Download CSV**. CSV files open in any spreadsheet.

## If something is wrong

| You see | Do |
|---|---|
| "The backend is not running" | Start it (the message shows the command), reload |
| "Another run is in progress" | Wait ~40 s, try again |
| "Taking longer than usual" | Normal for scenarios where replies have no way back; it finishes by itself |
| A run "did not finish normally" | Run it again; if it repeats, ask whoever runs the VM (docs/vm-setup.md) |
