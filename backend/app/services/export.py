"""CSV export helpers. JSON export is the run's full API shape.

CSV cells that start with = + - @ (or tab/CR) are prefixed with a quote so a
spreadsheet never runs them as formulas: scenario names are free text.
"""

import csv
import io

_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(v):
    if v is None:
        return ""
    if isinstance(v, str) and v.startswith(_FORMULA):
        try:  # negative numbers stay numbers
            float(v)
            return v
        except ValueError:
            return "'" + v
    return v


def to_csv(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow([safe_cell(x) for x in r])
    return buf.getvalue()


def metrics_csv(metrics):
    return to_csv(["t_s", "kind", "latency_ms", "throughput_mbps", "packet_loss_pct"],
                  [[m["t"], m["kind"], m["latency_ms"], m["throughput_mbps"], m["packet_loss_pct"]]
                   for m in metrics])


def events_csv(events):
    def details(d):
        return "; ".join(f"{k}={v}" for k, v in (d or {}).items())
    return to_csv(["t_s", "type", "details"], [[e["t"], e["type"], details(e["details"])] for e in events])


def compare_csv(result):
    a, b = result["runs"]
    header = ["metric", "unit", f"run {a['run_id']}", f"run {b['run_id']}", "difference (b - a)", "better"]
    rows = [[m["label"], m["unit"], m["a"], m["b"], m["delta"],
             {"a": f"run {a['run_id']}", "b": f"run {b['run_id']}"}.get(m["better"], "")]
            for m in result["metrics"]]
    rows.append([])
    rows.append(["scenario", "", a["scenario_name"], b["scenario_name"], "", ""])
    rows.append(["topology", "", a["topology_name"], b["topology_name"], "", ""])
    rows.append(["outcome", "", a["outcome"], b["outcome"], "", ""])
    for d in result["differences"]["topology"] + result["differences"]["scenario"]:
        rows.append([d["item"], "", d["a"], d["b"], "", ""])
    return to_csv(header, rows)
