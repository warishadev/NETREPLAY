"""Metrics processor tests (pure Python, no database)."""

import copy
import json
from pathlib import Path

import pytest

from app.schemas import RunResults
from app.services.processor import find_recovery, process

ROOT = Path(__file__).resolve().parents[2]
SCEN = json.loads((ROOT / "data/samples/demo_scenario_link_failure.json").read_text())


def runner_output():
    """The demo sample reduced to what the runner produces (no processing)."""
    r = json.loads((ROOT / "data/samples/demo_results.json").read_text())
    r["events"] = [e for e in r["events"] if e["type"] != "recovery_detected"]
    for m in r["metrics"]:
        if m["kind"] == "interval":
            m["latency_ms"] = m["packet_loss_pct"] = None
    r.update(summary=None, outcome=None, insights=[])
    return r


def test_reproduces_sample_numbers():
    out = process(runner_output(), SCEN)
    s = out["summary"]
    assert out["outcome"] == "recovered"
    assert s["recovery_time_s"] == pytest.approx(2.2)
    assert s["throughput_recovery_time_s"] == pytest.approx(3.0)
    assert s["route_switch_delay_s"] == pytest.approx(2.0)
    assert s["baseline_throughput_mbps"] == pytest.approx(9.5, abs=0.01)
    assert (s["pings_sent"], s["pings_lost"]) == (150, 10)
    rec = [e for e in out["events"] if e["type"] == "recovery_detected"]
    assert len(rec) == 1 and rec[0]["t"] == pytest.approx(12.2)
    # interval rows now carry loss and latency
    iv = {m["t"]: m for m in out["metrics"] if m["kind"] == "interval"}
    assert iv[11.0]["packet_loss_pct"] == 100.0 and iv[11.0]["latency_ms"] is None
    assert iv[5.0]["packet_loss_pct"] == 0.0 and iv[5.0]["latency_ms"] > 0
    RunResults.model_validate(out)


def test_not_recovered_when_pings_never_return():
    r = runner_output()
    for m in r["metrics"]:
        if m["kind"] == "ping" and m["t"] > 10.0:
            m["latency_ms"], m["packet_loss_pct"] = None, 100.0
    out = process(r, SCEN)
    assert out["outcome"] == "not_recovered"
    assert out["summary"]["recovery_time_s"] is None
    assert not any(e["type"] == "recovery_detected" for e in out["events"])
    RunResults.model_validate(out)


def test_flapping_ping_is_not_recovery():
    pings = [{"t": round(0.2 * i, 1), "latency_ms": 10.0} for i in range(1, 150)]
    for p in pings:
        if 10.0 < p["t"] <= 12.0 or p["t"] == 12.8:
            p["latency_ms"] = None  # 12.2 succeeds but 12.8 is lost again
    assert find_recovery(pings, 10.0, 30.0) == pytest.approx(13.0)


def test_recovery_needs_time_left_to_confirm():
    pings = [{"t": round(0.2 * i, 1), "latency_ms": None if i > 50 else 10.0} for i in range(1, 150)]
    pings[-3]["latency_ms"] = pings[-2]["latency_ms"] = pings[-1]["latency_ms"] = 10.0
    assert find_recovery(pings, 10.0, 30.0) is None


def test_failed_or_short_run_is_incomplete():
    r = runner_output()
    r["status"] = "failed"
    out = process(r, SCEN)
    assert out["outcome"] == "incomplete"
    RunResults.model_validate(out)

    r = runner_output()
    r["metrics"] = [m for m in r["metrics"] if m["t"] < 9]  # stopped early
    r["events"] = [e for e in r["events"] if e["t"] < 9]
    assert process(r, SCEN)["outcome"] == "incomplete"


def test_input_not_modified():
    r = runner_output()
    before = copy.deepcopy(r)
    process(r, SCEN)
    assert r == before
