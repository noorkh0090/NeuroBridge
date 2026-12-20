"""Summarize hardware traces, keeping load-engine occupancy distinct from PDH."""
import json
import sys
from pathlib import Path

import numpy as np


def renderer(rows, windows):
    # Only count complete GPU timestamp pairs within each measurement window.
    start,end,cost=np.asarray(rows).T
    spans=[]
    for a,b in windows:
        ids=np.flatnonzero((start>=a)&(end<=b))
        if len(ids)>=2:
            spans.append((end[ids[-1]]-start[ids[0]],cost[ids],np.diff(end[ids])))
    if not spans:
        return None
    elapsed=sum(s[0] for s in spans)
    time=np.concatenate([s[1] for s in spans])
    return dict(n=len(time),fps=len(time)*1000/elapsed,queue_pct=100*time.sum()/elapsed,
                gpu_ms=time.mean(),gpu_p95=np.percentile(time,95),
                interval_p95=np.percentile(np.concatenate([s[2] for s in spans]),95))


def average(rows):
    return {k:float(np.mean([x[k] for x in rows if x[k] is not None]))
            for k in rows[0] if any(x[k] is not None for x in rows)}


def paced_result(block,source):
    rows=np.asarray(block["rows"])
    if not len(rows):
        return dict(useful=0,renderer=None)
    # Skip setup, and use exactly 11 periods through the final release.
    origin=rows[0,1]-rows[0,0]*1000/60
    return dict(useful=block["useful"],mean_age_ms=float(np.mean(rows[:,-1]-rows[:,1])),
                renderer=renderer(source,[(origin,origin+11000/60)]) if source else None)


def summarize(report):
    out={}
    for c in report["cases"]:
        name=c["name"]
        if not c.get("complete"):
            continue
        if name=="quality":
            out[name]={m:average(c[m]) for m in ("linear","sharp","direct","shared1","shared2","hybrid")}
        elif name=="external":
            raw=np.array(c["raw"])[3:-1]
            wall=raw[:,9]-raw[:,0]
            out[name]=dict(wall=c["wall"],n=len(raw),useful=int(sum(wall<=1000/60)),
                capture_hz=(len(raw)-1)*1000/(raw[-1,0]-raw[0,0]),
                submit_hz=(len(raw)-1)*1000/(raw[-1,9]-raw[0,9]),
                interval_p95=np.percentile(np.diff(raw[:,9]),95),
                request_ms=np.mean(raw[:,5]-raw[:,4]),present_ms=np.mean(raw[:,9]-raw[:,8]),
                copy_submit_ms=np.mean(raw[:,1]-raw[:,0]),copy_wait_ms=np.mean(raw[:,3]-raw[:,1]),
                pack_ms=raw[:,2].mean(),
                compose_ms=raw[:,6].mean(),swap_copy_ms=raw[:,7].mean())
        else:
            out[name]=[]
            for level in c["levels"]:
                source=level.get("renderer")
                row=dict(target=level["target"],alone=renderer(source,level["alone"]) if source else None)
                for mode in dict.fromkeys(b["mode"] for b in level["blocks"]):
                    blocks=[b for b in level["blocks"] if b["mode"]==mode]
                    spans=[(b["rows"][0][0],b["rows"][-1][-1]) for b in blocks]
                    paced=[b for b in level.get("paced",[]) if b["mode"]==mode]
                    row[mode]=dict(ms=np.mean([b["wall"][0] for b in blocks]),
                        gpu=np.mean([b["gpu"][0] for b in blocks]),
                        fps=np.mean([b["fps"] for b in blocks]),
                        request=np.mean([b["npu"][0] for b in blocks]) if blocks[0]["npu"] else None,
                        renderer=renderer(source,spans) if source else None,
                        useful_60=sum(b["useful"] for b in paced) if paced else None,
                        paired_60=[paced_result(b,source) for b in paced])
                out[name].append(row)
    return out


if __name__=="__main__":
    path=Path(sys.argv[1])
    result=summarize(json.loads((path/"report.json").read_text()))
    (path/"comparison.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
