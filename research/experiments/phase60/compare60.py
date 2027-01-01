"""Recompute Phase 60 comparisons from raw joined IDs, never from rounded quantiles."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np

from suite60 import distribution, metrics


def aggregate(blocks):
    first=blocks[0]
    durations={}
    counters={}
    per_run=[]
    def put(k,v):
        durations.setdefault(k,[]).append(v)
    for b in blocks:
        m=metrics(b)
        a,z=b["bounds"]
        source=b["source"]
        per_run.append(dict(source_fps=m["fps"],source_gpu=m["gpu"],cpu_ms=m["cpu_ms"],
                            worker_fps=m.get("worker_fps"),duty=m.get("duty"),
                            power_samples=b.get("power",[]),busiest_gpu=b.get("engine",[])))
        if m.get("replay_equal") is False:
            raise ValueError("Replay mismatch")
        for k in ("paints","captured","duplicates","expired","superseded","busy","useful","submissions","requests"):
            if k in m:
                counters[k]=counters.get(k,0)+m[k]
        for row in source:
            if a<=row[3]<z:
                if row[4]>=0:
                    put("source_gpu",row[4])
                put("source_present",row[3]-row[2])
                put("source_encode",row[2]-row[1])
                if row[6]==0 and row[7]>0 and row[9]>0:
                    counters["dxgi_nonzero_samples"]=counters.get("dxgi_nonzero_samples",0)+1
        for r in b.get("compute",[]):
            if a<=r[0]<z:
                put("request",r[1]-r[0])
        for r in b["rows"]:
            frame=int(r[7])
            if frame<1 or frame>len(source):
                raise ValueError("ID outside source log")
            s=source[frame-1]
            if not a<=s[3]<z:
                continue
            if r[0]<s[2]:
                raise ValueError("Arrival predates source Present call")
            put("source_submit_to_event",r[0]-s[2])
            put("event_to_consumer",r[1]-r[0])
            if r[0]<s[3]:
                counters["event_before_return"]=counters.get("event_before_return",0)+1
            if r[16] in (3,4):
                continue
            if r[4]:
                put("copy_and_wait",r[4]-r[2])
            if r[6]:
                put("pack_gpu",r[6])
            if r[8]:
                put("request",r[10]-r[8])
                put("dequeue_to_request",r[8]-r[1])
                put("retire_to_ready",r[14]-r[11])
            if r[12]:
                put("compose_gpu",r[12])
            if r[13]:
                put("swap_copy_gpu",r[13])
            if r[14]:
                put("dequeue_to_ready",r[14]-r[1])
            if r[16]==1:
                put("present",r[15]-r[14])
                put("dequeue_to_present",r[15]-r[1])
                put("source_submit_to_present",r[15]-s[2])
    return dict(hz=first["hz"],pressure=first["pressure"],mode=first["mode"],runs=per_run,
                counts=counters,ms={k:distribution(v) for k,v in durations.items()})


def summarize(root,tag):
    with gzip.open(root/(tag+".json.gz")) as f:
        report=json.load(f)
    if report["status"]!="completed":
        raise ValueError("Incomplete experiment")
    out=[]
    for c in report["cases"]:
        groups={}
        for b in c["blocks"]:
            a,z=b["bounds"]
            samples=[s["values"] for s in c["samples"] if a<=s["monotonic_ns"]/1e6<z]
            for name,k in (("power","package_power_watts"),("engine","gpu_process_busiest_engine_percent")):
                b[name]=[s[k] for s in samples if s[k] is not None]
            groups.setdefault(b["mode"],[]).append(b)
        out.extend(aggregate(v) for v in groups.values())
    (root/(tag+"_comparison.json")).write_text(json.dumps(out,indent=1,allow_nan=False))


if __name__=="__main__":
    for tag in ("matrix","fence"):
        root=Path(sys.argv[1])
        with gzip.open(root/(tag+".json.gz")) as f:
            state=json.load(f)["status"]
        if state=="completed":
            summarize(root,tag)
        else:
            print(f"{tag}: {state}, excluded from comparison")
