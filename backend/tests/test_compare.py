"""Comparison logic, CSV safety and the new capacity insight (no database)."""

import copy
import csv
import io
import json
from pathlib import Path

import pytest

from app.schemas import RunResults
from app.services.compare import compare
from app.services.export import compare_csv, events_csv, metrics_csv, safe_cell
from app.services.processor import process

ROOT = Path(__file__).resolve().parents[2]
TOPO = json.loads((ROOT / "data/samples/demo_topology.json").read_text())
SCEN = json.loads((ROOT / "data/samples/demo_scenario_link_failure.json").read_text())


def run(run_id, summary_over=None, scen_over=None, topo=None, outcome="recovered"):
    r = json.loads((ROOT / "data/samples/demo_results.json").read_text())
    s = copy.deepcopy(SCEN)
    s.update(scen_over or {})
    r.update(run_id=run_id, scenario_id=1, scenario_name=s["name"], status="completed", outcome=outcome,
             topology_snapshot=topo or copy.deepcopy(TOPO), scenario_snapshot=s)
    r["summary"] = {**r["summary"], **(summary_over or {})}
    return r


def test_same_setup_is_flagged():
    c = compare(run(1), run(2, {"recovery_time_s": 2.25}))
    assert c["same_topology"] and c["same_scenario"] and c["same_scenario_id"]
    assert c["differences"] == {"topology": [], "scenario": []}
    rec = next(m for m in c["metrics"] if m["key"] == "recovery_time_s")
    assert rec["better"] is None  # 2.20 vs 2.25: within 5%
    assert "run-to-run variation" in c["notes"][0]
    assert "about the same time" in " ".join(c["notes"])
    assert len(c["intervals"]["a"]) == 30


def test_different_failover_delay():
    c = compare(run(1), run(2, {"recovery_time_s": 0.5}, {"failover_delay_s": 0.5}))
    assert c["same_topology"] and not c["same_scenario"]
    assert {"item": "failover_delay_s", "a": 2.0, "b": 0.5} in c["differences"]["scenario"]
    rec = next(m for m in c["metrics"] if m["key"] == "recovery_time_s")
    assert rec["better"] == "b" and rec["delta"] == pytest.approx(-1.7)
    text = " ".join(c["notes"])
    assert "run 2 recovered 1.70 s faster than run 1" in text
    assert "Failover delay: 2 s in run 1 vs 0.5 s in run 2" in text


def test_topology_differences_are_readable():
    t = copy.deepcopy(TOPO)
    next(l for l in t["links"] if l["id"] == "r1-r2")["bandwidth_mbps"] = 20
    next(n for n in t["nodes"] if n["id"] == "r1")["routes"][0]["next_hop"] = "10.0.13.2"
    t["name"] = "demo-edited"  # names are ignored
    c = compare(run(1), run(2, topo=t))
    assert not c["same_topology"]
    items = {d["item"]: (d["a"], d["b"]) for d in c["differences"]["topology"]}
    assert items["link r1-r2 · bandwidth_mbps"] == (10, 20)
    assert items["node r1 · route to 10.0.2.0/24"] == ("via 10.0.12.2", "via 10.0.13.2")
    assert len(items) == 2


def test_outcomes_and_capacity_notes():
    a = run(1)
    b = run(2, {"recovery_time_s": None, "throughput_recovery_time_s": None}, outcome="not_recovered")
    c = compare(a, b)
    rec = next(m for m in c["metrics"] if m["key"] == "recovery_time_s")
    assert rec["better"] == "a"  # recovered beats never recovered
    assert "run 1 recovered, run 2 did not recover" in " ".join(c["notes"])

    slow = run(3, {"throughput_recovery_time_s": None})
    assert "never got back to 80%" in " ".join(compare(a, slow)["notes"])


def test_csv_never_starts_a_formula():
    assert safe_cell("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert safe_cell("+1+1") == "'+1+1" and safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell("-3.5") == "-3.5" and safe_cell(-3.5) == -3.5
    c = compare(run(1), run(2, scen_over={"name": "=cmd|' /C calc'!A0"}))
    rows = list(csv.reader(io.StringIO(compare_csv(c))))
    scen_row = next(r for r in rows if r and r[0] == "scenario")
    assert scen_row[3].startswith("'=")


def test_run_csvs():
    r = run(1)
    m = list(csv.reader(io.StringIO(metrics_csv(r["metrics"]))))
    assert m[0] == ["t_s", "kind", "latency_ms", "throughput_mbps", "packet_loss_pct"] and len(m) == 181
    e = list(csv.reader(io.StringIO(events_csv(r["events"]))))
    assert e[2][1] == "link_down" and e[2][2] == "link=r1-r2"


def test_capacity_insight_when_backup_is_slower():
    r = json.loads((ROOT / "data/samples/demo_results.json").read_text())
    r["events"] = [e for e in r["events"] if e["type"] != "recovery_detected"]
    for m in r["metrics"]:  # backup path carries only ~1.8 Mbps
        if m["kind"] == "interval" and m["t"] > 12:
            m["throughput_mbps"] = 1.85
    out = process(r, SCEN, TOPO)
    RunResults.model_validate(out)
    assert out["summary"]["throughput_recovery_time_s"] is None
    cap = [i for i in out["insights"] if "less capacity" in i["text"]]
    assert len(cap) == 1 and "1.9 Mbps, 19% of the 9.5 Mbps" in cap[0]["text"]
