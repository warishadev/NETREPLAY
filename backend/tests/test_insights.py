"""Insight rules: explanations must match the measured outcome."""

import json
from pathlib import Path

from app.schemas import RunResults
from app.services.insights import missing_directions
from app.services.processor import process

ROOT = Path(__file__).resolve().parents[2]
TOPO = json.loads((ROOT / "data/samples/demo_topology.json").read_text())


def scen(name):
    return json.loads((ROOT / f"data/samples/demo_scenario_{name}.json").read_text())


def raw_sample():
    r = json.loads((ROOT / "data/samples/demo_results.json").read_text())
    r["events"] = [e for e in r["events"] if e["type"] != "recovery_detected"]
    r.update(summary=None, outcome=None, insights=[])
    return r


def kinds(out):
    return [i["kind"] for i in out["insights"]]


def check(out):
    RunResults.model_validate(out)  # enforces outcome/insight agreement
    assert all(len(i["text"]) <= 300 for i in out["insights"])
    ts = [i["t"] for i in out["insights"]]
    assert ts == sorted(ts)


def test_recovered_link_failure():
    out = process(raw_sample(), scen("link_failure"), TOPO)
    check(out)
    assert kinds(out) == ["baseline", "failure", "failure", "route_switch", "recovery", "takeaway"]
    text = " ".join(i["text"] for i in out["insights"])
    assert "Destination Net Unreachable" in text          # what Linux really does
    assert "still routes" not in text
    assert "recovered 2.20 s after the failure" in text
    assert "new path is longer" in text                   # RTT 10 -> 40 ms in the sample


def test_tcp_backoff_explained_when_throughput_lags():
    r = raw_sample()
    for m in r["metrics"]:  # throughput stays low until 15 s -> recovers at 5 s
        if m["kind"] == "interval" and 12 < m["t"] <= 15:
            m["throughput_mbps"] = 0.5
    out = process(r, scen("link_failure"), TOPO)
    check(out)
    backoff = [i for i in out["insights"] if "exponential backoff" in i["text"]]
    assert len(backoff) == 1 and backoff[0]["kind"] == "recovery"


def test_not_recovered_names_missing_return_route():
    r = raw_sample()
    for m in r["metrics"]:
        if m["kind"] == "ping" and m["t"] > 10:
            m["latency_ms"], m["packet_loss_pct"] = None, 100.0
    r["events"] = [e for e in r["events"]
                   if not (e["type"] == "route_switch" and e["details"]["router"] == "r2")]
    out = process(r, scen("one_way_backup"), TOPO)
    check(out)
    assert out["outcome"] == "not_recovered"
    assert "recovery" not in kinds(out)
    failed = next(i for i in out["insights"] if i["kind"] == "failed_recovery")
    assert "no backup route back to 10.0.1.0/24" in failed["text"]
    assert "both directions" in failed["text"]


def test_missing_directions():
    assert missing_directions(scen("link_failure"), TOPO) == []
    assert missing_directions(scen("one_way_backup"), TOPO) == [("return", "h1", "10.0.1.0/24")]


def test_route_change_is_described_as_planned():
    r = raw_sample()
    r["events"] = [e for e in r["events"] if e["type"] != "link_down"]
    for e in r["events"]:
        if e["type"] == "route_switch":
            e["t"] = 10.0
    for m in r["metrics"]:  # no loss at all
        if m["kind"] == "ping" and m["latency_ms"] is None:
            m["latency_ms"], m["packet_loss_pct"] = 40.0, 0.0
    out = process(r, scen("route_change"), TOPO)
    check(out)
    assert out["outcome"] == "recovered"
    sw = next(i for i in out["insights"] if i["kind"] == "route_switch")
    assert "planned route change" in sw["text"]
    assert not any(i["kind"] == "failure" for i in out["insights"])


def test_incomplete_gets_only_the_neutral_message():
    r = raw_sample()
    r["status"] = "failed"
    out = process(r, scen("link_failure"), TOPO)
    check(out)
    assert kinds(out) == ["incomplete"]


def test_works_without_topology():
    out = process(raw_sample(), scen("link_failure"))
    check(out)
