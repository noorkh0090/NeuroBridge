"""Reproduce Phase 49 observations without running a device or synthesizing timestamps."""
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean, pstdev
import json

root = Path('results/comparison_20261220T111349.386741Z')


def read(mode, pattern):
    return json.loads(next((root / mode).glob('*/' + pattern)).read_text())



a=read('detail','metrics.json')
p=read('detail','presentation.json')
d=read('detail','window_capture*')
s=read('spatial','window_capture*')

rows = [dict(zip(a["frame_trace_fields"], row)) for row in a["frame_trace_ns"]]
returns = p["submissions"]
if not (len(rows) == len(returns) == d["live_mailbox"]["published"]):
    raise ValueError("Incomplete submission history")
start = d["measurement_start_qpc_seconds"]
end = start + d["measurement_elapsed_s"]
ages = []
inside = []
for row, ret in zip(rows, returns):
    if row["marker"] != ret["marker"] or abs(row["dequeue"] - ret["dequeue_qpc_s"]*1e9) > 1:
        raise ValueError("Frame join failed")
    age = ret["return_qpc_s"]*1000 - row["dequeue"]/1e6
    ages.append(age)
    if start <= ret["return_qpc_s"] < end:
        inside.append(age)

gaps = Counter(y["marker"]-x["marker"] for x,y in zip(rows, rows[1:]))
intervals = [(y["return_qpc_s"]-x["return_qpc_s"])*1000 for x,y in zip(returns, returns[1:])]
budget = 1000/30
after_gate = [(y["dequeue"]-x["admitted"])/1e6-budget for x,y in zip(rows, rows[1:])]


def stage(b, e):
    return [(r[e]-r[b])/1e6 for r in rows]


def utilization(record, key):
    values = [s["values"][key] for s in record["python_resource_usage"]["samples"]]
    return fmean(x for x in values if x is not None)


now = datetime.now(UTC)
report = dict(utc=now.isoformat(), source=root.name,
    limitations="No rejected timestamps or Spatial frame trace. Spatial age is the native aggregate. IDs count dequeues.",
    spatial=dict(capture_fps=s["captured_frames"]/s["measurement_elapsed_s"],
                 useful_fps=s["spatial_submitted"]/s["measurement_elapsed_s"],
                 skipped=s["spatial_skipped"], age_ms=s["latency_ms"]["dequeue_to_present_return"],
                 cpu_percent=utilization(read("spatial","metrics.json"),"system_cpu_utilization_percent")),
    detail=dict(capture_fps=d["captured_frames"]/d["measurement_elapsed_s"],
                useful_fps=len(inside)/d["measurement_elapsed_s"], in_window=len(inside),
                all_returns=len(ages), within_budget=sum(v<=budget for v in inside),
                replaced=d["live_mailbox"]["replaced"], rejected=d["live_mailbox"]["rejected_before_readback"],
                mean_inference_ms=fmean(stage("submit","callback")), mean_post_ms=fmean(stage("post_start","ready")),
                mean_age_ms=fmean(ages), mean_interval_ms=fmean(intervals), jitter_ms=pstdev(intervals),
                mean_dequeue_to_admission_ms=fmean(stage("dequeue","admitted")),
                mean_admission_to_ready_ms=fmean(stage("admitted","ready")),
                ready_before_next_strict_gate=sum(v<budget for v in stage("admitted","ready")[:-1]),
                ready_within_dequeue_period=sum(v<budget for v in stage("dequeue","ready")[:-1]),
                returned_before_strict_gate=sum(ret["return_qpc_s"]*1000-r["admitted"]/1e6<budget
                                                for r,ret in zip(rows[:-1],returns[:-1])),
                mean_next_dequeue_after_strict_gate_ms=fmean(after_gate),
                id_gaps=dict(gaps), cpu_percent=utilization(a,"system_cpu_utilization_percent"),
                npu_percent=utilization(a,"npu_process_busiest_engine_percent")))
path = root.parent / "native_runtime" / f"pacing_audit_{now:%Y%m%dT%H%M%S.%fZ}.json"
with path.open("x", encoding="utf8") as out:
    json.dump(report, out, indent=2)
    out.write("\n")
print(path)
