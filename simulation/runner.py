"""Run one NETREPLAY scenario in Mininet and write results.json (schema v1).

    sudo python3 simulation/runner.py --topology T.json --scenario S.json --workdir DIR

Writes into DIR (created if missing):
    results.json   events, ping + interval metric rows, raw output, status
    ping.txt       raw ping output        iperf.txt   raw iperf3 client output
    meta.json      timing details for debugging

Timeline (link_failure):
    t0 ......... ping (every 0.2 s) and iperf3 (1 s intervals) start
    failure_at . target link cut                      -> event link_down
    + delay .... backup route installed per router    -> event route_switch (each)
    restore_at . (optional) link brought back up      -> event link_up
    duration ... traffic stops                        -> event run_end
route_change does the same without the cut: routes switch at change_at_s.

The runner only measures. Interval loss/latency, recovery detection, the
summary, outcome and insights are added by the backend's metrics processor.

Exit codes: 0 completed, 1 failed, 3 timeout, 4 cancelled (SIGTERM).
A results.json is written in every case, with whatever was measured.
"""

import argparse
import faulthandler
import json
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

from results_io import build_results

PING_INTERVAL_S = 0.2
HARD_STOP_S = 3  # traffic tools are killed at duration + this, no matter what
TIMEOUT_MARGIN_S = 40  # setup + teardown time on top of the scenario duration


# A separate process that resumes the runner if the OS stops (pauses) it.
# Runs of the one-way scenario were seen paused for up to a minute while
# waiting for traffic (state "T"); this resumes them within 0.5 s and logs it.
WATCHDOG = r"""
import os, signal, sys, time
pid = int(sys.argv[1])
while True:
    try:
        state = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, ProcessLookupError, IndexError):
        break
    if state in ("T", "t"):
        print(f"[{time.strftime('%H:%M:%S')}] watchdog: runner was stopped (state {state}); resuming it", flush=True)
        try:
            os.kill(pid, signal.SIGCONT)
        except ProcessLookupError:
            break
    time.sleep(0.5)
"""


class Cancelled(Exception):
    pass


class RunTimeout(Exception):
    pass


def _on_sigterm(signum, frame):
    raise Cancelled()


def _on_alarm(signum, frame):
    raise RunTimeout()


class Runner:
    def __init__(self, topology, scenario, workdir, network_cls=None):
        if network_cls is None:
            from builder import Network as network_cls  # needs Mininet
        self.topo = topology
        self.scen = scenario
        self.workdir = Path(workdir).resolve()
        # Remember every folder we create, so all of them can be handed back to
        # the sudo user (not only the last one); see _give_back_to_sudo_user.
        self.created_dirs = [p for p in [self.workdir, *self.workdir.parents] if not p.exists()]
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.network_cls = network_cls
        self.events = []
        self.t0_mono = None
        self.t0_wall = None
        self.ping_offset = 0.0
        self.iperf_offset = 0.0
        self.procs = []
        self.files = []

    # ---- time ----
    def now(self):
        return round(time.monotonic() - self.t0_mono, 3)

    def sleep_until(self, t):
        delay = t - (time.monotonic() - self.t0_mono)
        if delay > 0:
            time.sleep(delay)

    def event(self, etype, **details):
        e = {"t": self.now(), "type": etype, "details": details}
        self.events.append(e)
        # Written at once, so the backend can rebuild the results if the
        # runner later fails to shut down (see results_io.rebuild_from_workdir).
        with open(self.workdir / "events.jsonl", "a") as f:
            f.write(json.dumps(e) + "\n")
        self.log(f"event {etype} {details if details else ''}")

    def log(self, msg):
        """Progress line with wall time and t, flushed at once (goes to backend.log)."""
        t = f"t={self.now():7.3f}" if self.t0_mono is not None else "t=  setup"
        print(f"[{time.strftime('%H:%M:%S')}] {t}  {msg}", flush=True)

    # ---- schedule ----
    def actions(self):
        """(time, callable) pairs, in order. Each callable logs its own event."""
        s = self.scen
        acts = []
        if s["type"] == "link_failure":
            link = s["target_link"]
            acts.append((s["failure_at_s"], lambda: self._link(link, up=False)))
            switch_at = s["failure_at_s"] + s.get("failover_delay_s", 2.0)
            for r in s["backup_routes"]:
                acts.append((switch_at, lambda r=r: self._route(r)))
            if s.get("restore_link_at_s") is not None:
                acts.append((s["restore_link_at_s"], lambda: self._link(link, up=True)))
        elif s["type"] == "route_change":
            for r in s["route_changes"]:
                acts.append((s["change_at_s"], lambda r=r: self._route(r)))
        else:
            raise ValueError(f"unsupported scenario type {s['type']!r}")
        return sorted(acts, key=lambda a: a[0])

    def _link(self, link_id, up):
        self.net.set_link(link_id, up=up)
        self.event("link_up" if up else "link_down", link=link_id)

    def _route(self, r):
        err = self.net.set_route(r["router"], r["destination"], r["next_hop"]).strip()
        if err:
            raise RuntimeError(f"route on {r['router']} failed: {err}")
        self.event("route_switch", router=r["router"], destination=r["destination"],
                   next_hop=r["next_hop"])

    # ---- traffic ----
    def _start_traffic(self):
        tr = self.scen["traffic"]
        dur = self.scen["duration_s"]
        ping_src, ping_dst = tr["ping"]["src"], tr["ping"]["dst"]
        cli, srv = tr["iperf"]["client"], tr["iperf"]["server"]
        interval = tr["ping"].get("interval_s", PING_INTERVAL_S)

        pidfile = self.workdir / "iperf_server.pid"
        self.net.node(srv).cmd(f"iperf3 -s -D -1 -I {pidfile}; sleep 0.5")

        ping_out = open(self.workdir / "ping.txt", "w")
        iperf_out = open(self.workdir / "iperf.txt", "w")
        self.files += [ping_out, iperf_out]

        self.t0_mono = time.monotonic()
        self.t0_wall = time.time()
        self.event("run_start")
        self.ping_offset = self.now()
        # -c (count), not -w (deadline): with -w, ping exits at the first
        # ICMP error, i.e. as soon as the router reports the failure.
        count = int(round(dur / interval))
        # `timeout -s KILL` makes Linux kill the tool at duration + HARD_STOP_S
        # whatever happens. iperf3 can hang forever when its connection cannot
        # close (e.g. no return path), so the runner must never rely on it exiting.
        hard = ["timeout", "-s", "KILL", str(int(dur + HARD_STOP_S))]
        self.procs.append(self.net.node(ping_src).popen(
            hard + ["ping", "-D", "-O", "-i", str(interval), "-W", "1", "-c", str(count),
                    self.net.host_ip(ping_dst)],
            stdin=subprocess.DEVNULL, stdout=ping_out, stderr=subprocess.STDOUT))
        self.iperf_offset = self.now()
        self.procs.append(self.net.node(cli).popen(
            hard + ["iperf3", "-c", self.net.host_ip(srv), "-t", str(int(dur)), "-i", "1",
                    "-f", "m", "--forceflush"],
            stdin=subprocess.DEVNULL, stdout=iperf_out, stderr=subprocess.STDOUT))
        (self.workdir / "start.json").write_text(json.dumps({
            "t0_wall": self.t0_wall, "ping_offset_s": self.ping_offset, "iperf_offset_s": self.iperf_offset}))
        self.log(f"traffic started: ping {ping_src}->{ping_dst}, iperf3 {cli}->{srv}")

    def _traffic_done(self):
        """ping finished its whole schedule (its summary line is in ping.txt)."""
        f = self.workdir / "ping.txt"
        return self.t0_mono is not None and f.exists() and "packets transmitted" in f.read_text()

    @staticmethod
    def _wait_until(procs, deadline_mono):
        """Poll (never block) until all processes exit or the deadline passes."""
        while any(p.poll() is None for p in procs) and time.monotonic() < deadline_mono:
            time.sleep(0.2)

    def _stop_traffic(self):
        alive = [p for p in self.procs if p.poll() is None]
        for p in alive:
            p.terminate()
        self._wait_until(alive, time.monotonic() + 2)
        for p in alive:
            if p.poll() is None:
                p.kill()
        self._wait_until(alive, time.monotonic() + 2)
        if any(p.poll() is None for p in alive):
            self.log("warning: a traffic process did not exit after SIGKILL")
        for f in self.files:
            f.close()
        pidfile = self.workdir / "iperf_server.pid"
        if pidfile.exists():
            try:
                os.kill(int(pidfile.read_text().strip()), signal.SIGKILL)
            except (ValueError, ProcessLookupError, PermissionError):
                pass
            pidfile.unlink(missing_ok=True)
        self.log("traffic stopped")

    # ---- main ----
    def run(self):
        status, error = "completed", None
        (self.workdir / "events.jsonl").unlink(missing_ok=True)
        watchdog = subprocess.Popen([sys.executable, "-c", WATCHDOG, str(os.getpid())],
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        # If the runner is still busy 15 s after the run should have ended,
        # write every thread's Python stack to the log (diagnosis of hangs).
        faulthandler.dump_traceback_later(self.scen["duration_s"] + HARD_STOP_S + 20, repeat=True,
                                          file=sys.stderr)
        self.net = self.network_cls(self.topo)
        try:
            self.log("starting network")
            self.net.start()
            self._start_traffic()
            for at, act in self.actions():
                self.sleep_until(at)
                act()
            duration = self.scen["duration_s"]
            # ping -c and iperf3 -t normally stop by themselves around `duration`;
            # anything still running at duration + HARD_STOP_S is stopped below.
            self.log("waiting for traffic to finish")
            self._wait_until(self.procs, self.t0_mono + duration + HARD_STOP_S)
            if any(p.poll() is None for p in self.procs):
                self.log("traffic still running at the deadline; stopping it")
            self.event("run_end")
        except RunTimeout:
            status, error = "timeout", "run exceeded its time limit"
        except Cancelled:
            status, error = "cancelled", "run was cancelled"
        except Exception as exc:  # noqa: BLE001 - record any failure in results
            status, error = "failed", f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
        finally:
            if self.t0_mono is not None:
                self._stop_traffic()
            try:
                self.log("stopping network")
                self.net.stop()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        faulthandler.cancel_dump_traceback_later()
        watchdog.kill()
        if status in ("timeout", "cancelled") and self._traffic_done():
            # The measurements are complete; only the shutdown was late.
            note = f"{error}; the traffic had already finished, so the measurements are complete"
            status, error = "completed", note
            if not any(e["type"] == "run_end" for e in self.events):
                self.events.append({"t": float(self.scen["duration_s"]), "type": "run_end",
                                    "details": {"note": "added after a late shutdown"}})
        self.log(f"finished: {status}")
        return self.write_results(status, error)

    def write_results(self, status, error):
        raw_ping = (self.workdir / "ping.txt").read_text() if (self.workdir / "ping.txt").exists() else ""
        raw_iperf = (self.workdir / "iperf.txt").read_text() if (self.workdir / "iperf.txt").exists() else ""
        results, counts, iperf_err = build_results(self.scen, status, self.events, self.t0_wall,
                                                   self.iperf_offset, raw_ping, raw_iperf)
        if error is None and iperf_err:
            error = iperf_err  # traffic problem, run itself completed
        meta = {"status": status, "error": error, "t0_wall": self.t0_wall,
                "ping_offset_s": self.ping_offset, "iperf_offset_s": self.iperf_offset, **counts}
        (self.workdir / "results.json").write_text(json.dumps(results, indent=1))
        (self.workdir / "meta.json").write_text(json.dumps(meta, indent=1))
        _give_back_to_sudo_user(self.workdir, self.created_dirs)
        return results, meta


def _give_back_to_sudo_user(workdir, created_dirs=()):
    """Files are created as root; hand them (and any parent folders this run
    created, e.g. data/runs/) to the user who ran sudo."""
    uid, gid = os.environ.get("SUDO_UID"), os.environ.get("SUDO_GID")
    if uid is None or os.geteuid() != 0:
        return
    for p in [*created_dirs, workdir, *workdir.iterdir()]:
        try:
            os.chown(p, int(uid), int(gid))
        except OSError:
            pass


EXIT_CODES = {"completed": 0, "failed": 1, "timeout": 3, "cancelled": 4}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--topology", required=True)
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args(argv)

    topo = json.loads(Path(args.topology).read_text())
    scen = json.loads(Path(args.scenario).read_text())

    signal.signal(signal.SIGTERM, _on_sigterm)
    signal.signal(signal.SIGALRM, _on_alarm)
    signal.alarm(int(scen["duration_s"] + TIMEOUT_MARGIN_S))

    from mininet.log import setLogLevel
    setLogLevel("warning")

    results, meta = Runner(topo, scen, args.workdir).run()
    signal.alarm(0)
    print(json.dumps({k: meta[k] for k in ("status", "error", "ping_rows", "interval_rows")}))
    print(f"events: {[(e['t'], e['type']) for e in results['events']]}")
    return EXIT_CODES[results["status"]]


if __name__ == "__main__":
    sys.exit(main())
