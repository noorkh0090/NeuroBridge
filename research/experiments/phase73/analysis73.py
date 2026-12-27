"""Analyze complete blocks, retaining cohort boundaries and observer coverage."""
import gzip
import json
from pathlib import Path
import sys
import numpy as np


def stats(xs):
    a=np.asarray(list(xs),float)
    if not len(a):
        return None
    if not np.isfinite(a).all():
        raise ValueError("Invalid timing")
    return dict(n=len(a),mean=float(a.mean()),**{f"p{k}":float(np.percentile(a,k,method="inverted_cdf"))
                                                for k in (50,95,99)})


def join(spans,events,hz):
    # One process can report an old preview swap chain. Require a unique bracket
    # and a runtime duration consistent with that particular host call.
    result={}
    for key,(start,end) in spans.items():
        hits=[e for e in events if start<=e[1]*1000/hz<=end and e[6] is not None and
              0<=e[6]<=end-start+.01 and abs(e[1]*1000/hz+e[6]-end)<=.1]
        if len(hits)==1:
            result[key]=hits[0]
    if len({x[0] for x in result.values()})>1 or len({x[1] for x in result.values()})!=len(result):
        raise ValueError("Ambiguous PresentMon identity")
    return result


def coverage(events):
    return dict(matched=len(events),modes=sorted(set(e[2] for e in events.values())),
                render_present=stats(e[4] for e in events.values() if e[4] is not None and e[4]>=0),
                until_display=stats(e[5] for e in events.values() if e[5] is not None and e[5]>=0))


def analyze(b,hz):
    if not b.get("complete"):
        return None
    a,z=b["bounds"]
    rows=b["source"]
    if not hz or not a<z or any(not t[0]<=t[1]<=t[2]<=t[3] or t[5]!=i
                               for i,t in enumerate(rows,1)) or any(x[3]>y[1] for x,y in zip(rows,rows[1:])):
        raise ValueError("Source identity or time mismatch")
    src={i:s for i,s in enumerate(rows,1) if a<=s[3]<z}
    if len(src)<3:
        raise ValueError("Insufficient frames")
    observed=b.get("events",[])
    pm=join({i:s[2:4] for i,s in src.items()},observed[0],hz) if observed else {}
    sec=(z-a)/1000
    v=list(src.values())
    out=dict(source=len(v),source_fps=len(v)/sec,source_period=stats(np.diff([s[3] for s in v])),
             opportunity=stats(s[1]-s[0] for s in v),draw_host=stats(s[2]-s[1] for s in v),
             gpu=stats(s[4] for s in v if s[4]>=0),present=stats(s[3]-s[2] for s in v),
             present_count_gap=stats(s[5]-s[7] for s in v if s[6]==0 and 0<s[7]<=s[5]),
             source_pm=coverage(pm) if observed else None)
    if "rows" not in b:
        return out
    capture=b["mode"]=="capture"
    success=5 if capture else 1
    work=[r for r in b["rows"] if r[8]==success]
    seen=[r[2] for r in work if r[2]]
    if (seen!=sorted(seen) or any(i!=int(i) or i<1 or i>len(rows) for i in seen)
            or any(not r[0]<=r[1]<=r[3] or (not capture and not r[3]<=r[6]<=r[7]) for r in work)):
        raise ValueError("Invalid marked frame")
    end=3 if capture else 7
    cohort=[r for r in work if r[2] in src]
    ids={r[2] for r in cohort}
    interval=[r for r in work if a<=r[end]<z]
    dequeued=[r for r in b["rows"] if a<=r[1]<z]
    delivered=len({r[2] for r in interval if r[2]})
    out.update(dequeued=len(dequeued),superseded=sum(r[8]==3 for r in dequeued),
               busy=sum(r[8]==2 for r in dequeued),marker_loss=b["lost"],
               unknown=sum(not r[2] for r in interval),operations=len(interval),unique=delivered,
               unique_per_s=delivered/sec,repeats=sum(bool(r[2]) for r in interval)-delivered,
               cohort_unique=len(ids),unused=len(src)-len(ids),
               period=stats(np.diff([r[end] for r in interval])),
               return_callback=stats(r[0]-src[r[2]][3] for r in cohort),
               entry_callback=stats(r[0]-src[r[2]][2] for r in cohort),
               callback_dequeue=stats(r[1]-r[0] for r in cohort),
               dequeue_fence=stats(r[3]-r[1] for r in cohort),
               later_returns=stats(sum(s[3]+0.0001<t[0] and i>t[2] for i,s in enumerate(rows,1)) for t in cohort),
               entry_to_end=stats(r[end]-src[r[2]][2] for r in cohort),
               start_to_end=stats(r[end]-src[r[2]][1] for r in cohort),
               prewait_to_end=stats(r[end]-src[r[2]][0] for r in cohort),
               render_to_callback=stats(r[0]-pm[r[2]][1]*1000/hz-pm[r[2]][4] for r in cohort
                                        if r[2] in pm and pm[r[2]][4] is not None and pm[r[2]][4]>=0))
    if not capture:
        out.update(compose=stats(r[6]-r[3] for r in cohort),preview_present=stats(r[7]-r[6] for r in cohort),
                   preview_pm=coverage(join({i:r[6:8] for i,r in enumerate(interval)},observed[1],hz))
                   if len(observed)>1 else None)
    return out


def summarize(data):
    summary=[]
    for p,case in enumerate(data["rounds"]):
        for b in case["blocks"]:
            row=dict(round=case.get("round",p),**{k:b[k] for k in ("mode","queue","observer")},metrics=analyze(b,data["qpc_hz"]))
            if row["metrics"]:
                a,z=b["bounds"]
                samples=[s["values"] for s in case.get("samples",[]) if a<=s["monotonic_ns"]/1e6<z]
                row["resources"]={k:stats(s[k] for s in samples if s.get(k) is not None)
                                  for k in ("system_cpu_utilization_percent","process_working_set_bytes",
                                            "renderer_working_set_bytes","available_ram_bytes","package_power_watts")}
                for k in ("gpu_3d","gpu_videodecode","renderer_gpu"):
                    row["resources"][k]=stats(s["busiest_instance_percent"][k] for s in samples
                                              if s["busiest_instance_percent"].get(k) is not None)
            summary.append(row)
    result=dict(complete=data["complete"],error=data.get("error"),blocks=summary)
    if data["complete"] and data["stage"]=="confirm":
        result["paired"]=paired(summary)
    return result


def paired(summary):
    """Return ordered round deltas and pair means only for the full matrix."""
    table={(b["round"],b["mode"],b["observer"],b["queue"]):b["metrics"] for b in summary}
    if len(table)!=len(summary) or len(summary)!=90 or not all(table.values()):
        raise ValueError("Incomplete or duplicate rounds")
    out={}
    for mode in ("native720","play","native1080","capture","sharp"):
        tests=[("observer",(False,0),(True,0))] if mode in ("native720","play") else []
        if mode!="play":
            tests.extend((f"{a}_to_{b}",(True,a),(True,b)) for a,b in ((0,3),(3,1),(0,1)))
        for name,a,b in tests:
            reference=[table[i,mode,*a] for i in range(6)]
            arm=[table[i,mode,*b] for i in range(6)]
            group=out[mode+"_"+name]={}
            for field in ("source_fps","gpu","present","source_period","return_callback",
                          "unique_per_s","entry_to_end","prewait_to_end","period"):
                if any(m.get(field) is None for m in reference+arm):
                    continue
                for key in (("mean","p95") if isinstance(reference[0][field],dict) else ("",)):
                    def values(seq):
                        return np.array([m[field][key] if key else m[field] for m in seq])
                    base,other=values(reference),values(arm)
                    delta=other-base
                    group[field+("_"+key if key else "")]=dict(round_delta=delta.tolist(),
                        pair_means=delta.reshape(3,2).mean(axis=1).tolist(),
                        control_range=float(np.ptp(base)),candidate_range=float(np.ptp(other)))
    return out


def write(root):
    with gzip.open(root/"raw.json.gz","rt") as stream:
        report=summarize(json.load(stream))
    (root/"comparison.json").write_text(json.dumps(report,indent=1,allow_nan=False)+"\n")


if __name__=="__main__":
    write(Path(sys.argv[1]))
