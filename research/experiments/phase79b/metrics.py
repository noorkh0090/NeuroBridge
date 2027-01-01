"""Build compact, path-free evidence from guarded fixture traces."""
import gzip
import json
from pathlib import Path
from statistics import mean

from analysis73 import join, stats
from contribution79 import summarize


def avg(values):
    numbers=[v for v in values if v is not None]
    return mean(numbers) if numbers else None


def summarize_trial(b,group):
    start=b["start_ms"]
    seconds=b["requested_s"]
    end=start+1000*seconds
    rows=[(r,g) for r,g in zip(b["attempts"],b["stages79b"],strict=True) if start<=r[6]<end]
    source=[s for s in b["source"] if start<=s[2]<end]
    if not (rows and source and b["complete"] and b["child_exited"] and b["preview_released"]):
        raise ValueError("Missing delivery or cleanup")
    if any(y[5]<=x[5] or y[2]<=x[2] for x,y in zip(source,source[1:])):
        raise ValueError("Unexpected source order")
    submitted={r[0]:r for r,_ in rows if r[8]}
    joined=join({i:r[6:8] for i,r in submitted.items()},b["preview_events"],b["qpc_hz"])
    displayed=[i for i,x in joined.items() if x[5] and x[5]>0]
    learned=[submitted[i][9] for i in displayed]
    catch=[e[1]*1000/b["qpc_hz"]-start for e in joined.values()]
    source_times=[r[2] for r in source]
    sampled=[s["values"] for s in group["samples"] if start<=s["monotonic_ns"]/1e6<end]
    report=summarize(b)
    # No rate estimate from a clipped trace with no verified display events.
    if not displayed and len(joined)<len(submitted):
        report["positive_per_s"]=None
    neural=b["mode"]=="D"
    skew=max(abs(v) for _,g in rows for v in [g[8],g[-1]])
    if neural and b.get("execution_device")!="NPU":
        raise ValueError("Unverified NPU")
    if report["neural_submitted"] and b["replay"]!="neural":
        raise ValueError("Missing learned replay")
    calls=[r for r,_ in rows if r[3]]
    if any(r[4] and r[4]<r[3] for r in calls):
        raise ValueError("Callback before submission")
    misses=[r for r in calls if not r[9]]
    def durations(i,j):
        return stats(g[j]-g[i] for _,g in rows if g[i]>0 and g[j]>=g[i])
    codes=("submitted","busy","small_budget","pack_too_late","waiting_pack","waiting_copy")
    reasons=({name:sum(g[10]==index for _,g in rows) for index,name in enumerate(codes)}
             if neural and all(len(g)==12 for _,g in rows) else None)
    report.update(
        variant="split" if b.get("split") else b["mode"], preference=b["preference"],
        size=b["size"],target=b["output"],source_millihz=b["rate"],seconds=seconds,
        execution_device=b.get("execution_device"),
        replay=b.get("replay","gpu" if b.get("exact_replay") else None),
        source_submissions=len(source),source_per_s=len(source)/seconds,
        source_gpu_ms=stats(s[4] for s in source if s[4]>0),
        source_interval_ms=stats(y-x for x,y in zip(source_times,source_times[1:])),
        fresh_lease_submissions_per_s=len(submitted)/seconds,
        joined_span_ms=(max(catch)-min(catch)) if catch else None,
        display_join_fraction=len(joined)/len(submitted) if submitted else None,
        fallback_fraction=report["sharp_fallback"]/len(submitted) if neural and submitted else None,
        path_changes=sum(a!=b for a,b in zip(learned,learned[1:])) if len(learned)>1 else None,
        expired=sum(r[4]>r[5] for r in misses), unconfirmed=sum(not r[4] for r in misses),
        late_retirement=sum(0<r[4]<=r[5] for r in misses),
        discarded_after_decision=sum(bool(r[9] and not r[8]) for r,_ in rows),
        admission=reasons,packed=sum(g[1]>0 for _,g in rows),
        copy_fence_incomplete=sum(g[9]==0 for _,g in rows) if reasons else None,
        clock_offset_change_ms=skew,
        copy_gpu_ms=stats(g[0] for _,g in rows if g[0]>=0),
        capture_to_enqueue_ms=stats(r[2]-r[1] for r,_ in rows),
        queue_to_pack_ms=stats(g[1]-g[5] for _,g in rows if g[1]>0 and g[5]>0) if skew<1 else None,
        # Include upstream copy readiness here, unlike queue_to_pack_ms.
        dependency_to_pack_ms=stats(g[1]-r[2] for r,g in rows if g[1]>0) if skew<1 else None,
        dependency_to_compose_ms=stats(g[3]-r[2] for r,g in rows if g[3]>0) if skew<1 else None,
        gpu_pack_ms=durations(1,2),gpu_compose_ms=durations(3,4),
        remaining_at_pack_ms=stats(r[5]-g[2] for r,g in rows if g[2]>0) if skew<1 else None,
        budget_ms=stats(r[5]-r[2] for r,_ in rows if r[5]),
        callback_to_decision_ms=stats(g[7]-r[1] for r,g in rows if g[7]>0),
        inference_api_ms=stats(g[6]-r[3] for r,g in rows if g[6]>0),
        present_call_ms=stats(r[7]-r[6] for r,_ in rows),
        samples=len(sampled),thermal_coverage=group.get("coverage"),
        renderer_gpu_percent=avg(v["busiest_instance_percent"]["renderer_gpu"] for v in sampled),
        resources={k:avg(s.get(k) for s in b["samples"]) for k in b["samples"][0]} if b["samples"] else {})
    return report


def compact(path,data):
    def rounded(v):
        if isinstance(v,dict):
            return {k:rounded(x) for k,x in v.items()}
        if isinstance(v,list):
            return [rounded(x) for x in v]
        return round(v,5) if isinstance(v,float) else v
    summary=dict(stage=data["stage"],complete=data["complete"],qpc_hz=data["qpc_hz"],
                 hardware=data["rounds"][0].get("display") if data["rounds"] else None,
                 cases=[summarize_trial(b,g) for g in data["rounds"] if g["complete"] for b in g["blocks"]])
    (Path(path)/"summary.json").write_text(json.dumps(rounded(summary),indent=2,allow_nan=False)+"\n")


def recover(path):
    with gzip.open(path/"raw.json.gz","rt") as f:
        compact(path,json.load(f))
