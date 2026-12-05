"""Runs the real Runner timeline against FakeNetwork (about 4 s, no root)."""

import json
from pathlib import Path

from fake_network import FakeNetwork
from runner import Runner

ROOT = Path(__file__).resolve().parents[2]


def scenario(**over):
    s = json.loads((ROOT / "data/samples/demo_scenario_link_failure.json").read_text())
    s.update(duration_s=4, failure_at_s=1.0, failover_delay_s=1.0, **over)
    return s


def test_link_failure_timeline(tmp_path):
    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())
    FakeNetwork.workdir = tmp_path
    results, meta = Runner(topo, scenario(), tmp_path, network_cls=FakeNetwork).run()

    assert results["status"] == "completed", meta
    types = [e["type"] for e in results["events"]]
    assert types == ["run_start", "link_down", "route_switch", "route_switch", "run_end"]
    ev = {e["type"]: e["t"] for e in results["events"]}
    assert 0.9 <= ev["link_down"] <= 1.2
    switches = [e for e in results["events"] if e["type"] == "route_switch"]
    assert [s["details"]["router"] for s in switches] == ["r1", "r2"]
    assert 1.9 <= switches[0]["t"] <= 2.2

    pings = [m for m in results["metrics"] if m["kind"] == "ping"]
    intervals = [m for m in results["metrics"] if m["kind"] == "interval"]
    assert len(pings) == 20 and len(intervals) == 4
    lost = [p["t"] for p in pings if p["latency_ms"] is None]
    assert lost and min(lost) >= 0.9 and max(lost) <= 2.2      # only during the outage
    assert all(p["packet_loss_pct"] == 100.0 for p in pings if p["latency_ms"] is None)
    after = [p for p in pings if p["t"] > 2.3]
    assert after and all(p["latency_ms"] == 40.6 for p in after)  # backup path RTT

    for name in ("results.json", "ping.txt", "iperf.txt", "meta.json"):
        assert (tmp_path / name).exists()


def test_failed_route_is_recorded(tmp_path):
    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())

    class BrokenRoutes(FakeNetwork):
        def set_route(self, *a):
            return "Error: Nexthop has invalid gateway."

    BrokenRoutes.workdir = tmp_path
    results, meta = Runner(topo, scenario(), tmp_path, network_cls=BrokenRoutes).run()
    assert results["status"] == "failed"
    assert "Nexthop" in meta["error"]
    assert (tmp_path / "results.json").exists()


def test_remembers_every_folder_it_creates(tmp_path):
    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())
    FakeNetwork.workdir = tmp_path / "runs" / "a" / "b"
    r = Runner(topo, scenario(), tmp_path / "runs" / "a" / "b", network_cls=FakeNetwork)
    assert [p.name for p in r.created_dirs] == ["b", "a", "runs"]


def test_hung_traffic_tool_is_stopped_at_the_deadline(tmp_path):
    """A tool that never exits (like iperf3 with no return path) must not hang the run."""
    import subprocess
    import sys
    import time as _time

    import fake_network

    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())

    class HangingIperf(FakeNetwork):
        def node(self, name):
            node = super().node(name)
            orig = node.popen

            def popen(args, stdout=None, stderr=None, stdin=None):
                if "iperf3" in args:  # ignores -t and never exits by itself
                    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"],
                                            stdin=stdin, stdout=stdout, stderr=stderr)
                return orig(args, stdout=stdout, stderr=stderr, stdin=stdin)
            node.popen = popen
            return node

    HangingIperf.workdir = tmp_path
    start = _time.monotonic()
    results, meta = Runner(topo, scenario(), tmp_path, network_cls=HangingIperf).run()
    took = _time.monotonic() - start
    assert results["status"] == "completed"
    assert results["events"][-1]["type"] == "run_end"
    assert took < 4 + 3 + 4  # duration + HARD_STOP_S + stop margin


def test_results_can_be_rebuilt_from_the_run_folder(tmp_path):
    """If the runner freezes at shutdown, the backend rebuilds the same results."""
    from results_io import rebuild_from_workdir

    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())
    FakeNetwork.workdir = tmp_path
    original, _ = Runner(topo, scenario(), tmp_path, network_cls=FakeNetwork).run()
    assert (tmp_path / "events.jsonl").exists() and (tmp_path / "start.json").exists()

    (tmp_path / "results.json").unlink()  # as if the runner froze before writing it
    rebuilt = rebuild_from_workdir(tmp_path, scenario())
    assert rebuilt["status"] == "completed"
    assert rebuilt["metrics"] == original["metrics"]
    assert [e["type"] for e in rebuilt["events"]] == [e["type"] for e in original["events"]]


def test_rebuild_adds_run_end_when_missing(tmp_path):
    from results_io import rebuild_from_workdir

    topo = json.loads((ROOT / "data/samples/demo_topology.json").read_text())
    FakeNetwork.workdir = tmp_path
    Runner(topo, scenario(), tmp_path, network_cls=FakeNetwork).run()
    lines = (tmp_path / "events.jsonl").read_text().splitlines()
    (tmp_path / "events.jsonl").write_text("\n".join(l for l in lines if "run_end" not in l) + "\n")
    rebuilt = rebuild_from_workdir(tmp_path, scenario())
    assert rebuilt["events"][-1]["type"] == "run_end"
    assert "did not shut down cleanly" in rebuilt["events"][-1]["details"]["note"]


def test_no_start_file_means_nothing_to_rebuild(tmp_path):
    from results_io import rebuild_from_workdir
    assert rebuild_from_workdir(tmp_path, scenario()) is None


def test_watchdog_resumes_a_stopped_runner(tmp_path):
    """Stop (pause) the runner mid-run, as the OS did on the VM: it must finish anyway."""
    import os
    import signal
    import subprocess
    import sys
    import time as _time

    scen = scenario()
    scen["duration_s"] = 5
    (tmp_path / "scen.json").write_text(json.dumps(scen))
    log = open(tmp_path / "log.txt", "w")
    proc = subprocess.Popen([sys.executable, str(ROOT / "simulation" / "fake_run.py"),
                             "--topology", str(ROOT / "data/samples/demo_topology.json"),
                             "--scenario", str(tmp_path / "scen.json"), "--workdir", str(tmp_path / "w")],
                            stdout=log, stderr=subprocess.STDOUT)
    _time.sleep(3)
    os.kill(proc.pid, signal.SIGSTOP)  # pause it, like the freeze seen on the VM
    rc = proc.wait(timeout=20)
    log.close()
    text = (tmp_path / "log.txt").read_text()
    assert "watchdog: runner was stopped" in text
    assert rc == 0, text
    assert json.loads((tmp_path / "w" / "results.json").read_text())["status"] == "completed"
