// Concept cards, linked from insights by their `concept` field (see backend
// app/services/insights.py). Short on purpose: one idea, what to look for in
// this run's charts, and one experiment to try.

export const CONCEPTS = {
  static_route: {
    title: "Static routes",
    idea:
      "Each router forwards packets using a table that someone typed in: 'to reach network X, send to next hop Y'. " +
      "Nothing updates it automatically. If a link fails, the table does not change unless a person (or a script) changes it.",
    look:
      "Before the failure, latency is steady: every packet follows the same path. In a run that does not recover, " +
      "the routes for one direction were never changed.",
    tryIt:
      "Open the editor and remove one of the backup routes in a scenario. The checker warns that the run will not " +
      "recover; run it and compare it with the original.",
  },
  failover_delay: {
    title: "Failover delay",
    idea:
      "The time between a failure and the moment backup routes are installed. With static routes this is how long " +
      "it takes someone or something to notice and react. During that time every packet to the far side is lost.",
    look:
      "The shaded area in the charts starts at 'link down' and ends at 'recovered'. Its width is roughly the " +
      "failover delay plus the time until the next ping goes out.",
    tryIt:
      "Make a copy of a scenario with a shorter failover delay (for example 0.5 s), run both, and compare them: " +
      "the recovery time shrinks by about the same amount.",
  },
  packet_loss: {
    title: "Packet loss",
    idea:
      "When a link is cut, the routers on it delete the routes that used it. Packets with no route are dropped, and " +
      "the router may answer 'Destination Net Unreachable'. Pings sent then never get a reply.",
    look:
      "Gaps in the latency line and 100% bars in the loss chart. A few lost pings outside the outage come from full " +
      "router buffers when iperf3 fills the link.",
    tryIt:
      "Count the lost pings and divide by 5 (one ping every 0.2 s): the result is close to the outage length in seconds.",
  },
  throughput_drop: {
    title: "Throughput and TCP",
    idea:
      "iperf3 uses TCP, which slows down when packets are lost and retries after a timeout that doubles each time " +
      "(exponential backoff). So TCP can resume later than ping, and on a slower backup path it settles at that path's speed.",
    look:
      "Throughput falls to about 0 at the failure. Compare when ping recovers with when throughput gets back to 80%: " +
      "the difference is TCP waiting for its next retry, or a backup path with less capacity.",
    tryIt:
      "Run the same scenario a few times and compare the runs: ping recovery is almost identical, but throughput " +
      "recovery jumps between values as TCP's retry timer lands differently.",
  },
};
