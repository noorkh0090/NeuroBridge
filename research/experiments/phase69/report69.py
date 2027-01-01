"""Reject incomplete, stale or inconsistent decisions before making comparisons."""
import numpy as np
from links import stats
from report68 import timings, reduce_modes
from sample69 import MODES, controls

FIELDS = "record_ms producer_gpu_ms copy_scope_gpu_ms worker_fence_ms submit_ms request_ms ready_ms flush_ms uncertain far".split()


def parse(lines, expected, expiry_arm=None):
    device, compile_ms = lines[0].split()
    if device.split(".")[0] != "NPU" or not np.isfinite(float(compile_ms)) or float(compile_ms)<0:
        raise ValueError("Wrong backend")
    rows = {}
    owners = {}
    last_sequence=0
    for line in lines[1:]:
        kind, frame, seq, *payload = line.split()
        frame, seq = int(frame), int(seq)
        if frame not in expected or seq<=0 or owners.setdefault(seq,frame)!=frame:
            raise ValueError("Unexpected owner")
        row = rows.setdefault(frame, {"seq":seq})
        if row["seq"]!=seq:
            raise ValueError("Stale frame")
        if kind=="d":
            head,admitted,ready,choice,elapsed=map(float,payload)
            if (head not in (1,2) or head in row or admitted not in (0,1)
                    or (head==1 and seq<=last_sequence) or (head==2 and (1 not in row or seq!=last_sequence))
                    or ready not in (0,1) or ready>admitted or choice not in (0,head*ready)
                    or not np.isfinite(elapsed) or elapsed<0):
                raise ValueError("Bad deadline")
            last_sequence=seq
            row[head]=(admitted,ready,choice,elapsed)
        elif kind=="x" and "result" not in row and len(payload)==2:
            elapsed=list(map(float,payload))
            if (frame>=60000 or frame//100%100!=expiry_arm or 2 not in row or not row[2][0]
                    or row[2][1] or not np.isfinite(elapsed).all() or min(elapsed)<0):
                raise ValueError("Invalid expiry")
            row["result"]=dict(expired=True,record_ms=elapsed[0],worker_fence_ms=elapsed[1])
        elif kind=="r" and "result" not in row and len(payload)==len(FIELDS):
            values=list(map(float,payload))
            if (2 not in row or not np.isfinite(values).all() or min(values)<0 or max(values[-2:])>32400
                    or any(not x.is_integer() for x in values[-2:])):
                raise ValueError("Bad result")
            row["result"]=dict(zip(FIELDS,values))
        else:
            raise ValueError("Duplicate or malformed completion")
    if set(rows)!=expected:
        raise ValueError("Incomplete capture")
    for tag,row in rows.items():
        if 1 not in row or 2 not in row:
            raise ValueError("Missing deadline")
        ao,far=row[1],row[2]
        if ao[0]!=far[0] or ao[0]!=("result" in row) or ao[1]>far[1] or ao[3]>far[3]:
            raise ValueError("Unsafe ownership")
        if not ao[0]:
            if tag>=60000:
                raise ValueError("Missing map diagnostic")
            continue
        r=row["result"]
        if r.get("expired"):
            continue
        if (tag//100%100==8)!=(r["request_ms"]==0):
            raise ValueError("Missing inference or wrong mode")
        for decision,key,limit,head in [(ao,"uncertain",8100,1),(far,"far",16200,2)]:
            if decision[1] and (decision[2]!=head*(r[key]<limit) or r["ready_ms"]>decision[3]+.001):
                raise ValueError("Invalid or late decision")
    return device,float(compile_ms),rows


def compare(results):
    eligible=[name for name in results if name not in ("shadow","hybrid") and results[name]["quality"]["eligible"]]
    if not eligible:
        raise ValueError("No passing GPU reference")
    winners={key:min(eligible,key=lambda n:results[n]["WholeFrame"][key]) for key in ("mean","p95")}
    base=results[winners["p95"]]
    for name,row in results.items():
        row["p95_saving_ms"]=base["WholeFrame"]["p95"]-row["WholeFrame"]["p95"]
        row["round_savings_ms"]=[a["p95"]-b["p95"] for a,b in zip(base["rounds"],row["rounds"])]
    h=results["hybrid"]
    passed=(h["quality"]["eligible"] and h["p95_saving_ms"]>=1 and h["changed_frames"]>0
            and h["screened_actions"] and min(h["round_savings_ms"])>=1)
    return dict(best_gpu=winners,hybrid_screen_pass=passed,results=results)


def verify_counts(counts,blur,fast,action):
    expected=(4*blur if not action&1 else 0,3 if fast or action&2 else 5)
    if counts!=expected:
        raise ValueError("Draw or dispatch count disagrees with decision")


def summarize(app,best):
    labels,settings=controls(best)
    rows=timings(app,labels)
    results=reduce_modes(app,labels,rows)
    counts={int(t[1]):tuple(map(int,t[3:])) for line in (app/"host66.txt").read_text().splitlines()
            if (t:=line.split())[0]=="t"}
    for name,(quality,blur,fast,tile) in zip(labels,settings):
        r=results[name]
        r["initial_control"]=dict(assao=quality,blur=blur,fast_far=fast,tile=tile)
        if fast:
            r["far_dispatches_omitted"]=2*r["WholeFrame"]["n"]
    expected={p*10000+k*100+i for k in (8,9,10) for p in range(7) for i in range(4 if p==6 else 20)}
    device,compile_ms,trace=parse((app/"encoder69.txt").read_text().splitlines(),expected)
    for tag,count in counts.items():
        k=tag//100%100
        _,blur,fast,_=settings[k]
        action=int(trace[tag][1][2]+trace[tag][2][2]) if k in (8,10) else 0
        verify_counts(count,blur,fast,action)
        if tag<60000:
            r=results[labels[k]]
            for key,value in zip(("ao_blur_draws","far_dispatches"),count):
                r[key]=r.get(key,0)+value
    for k in (8,9,10):
        name=MODES[k]
        r=results[name]
        measured=[v for t,v in trace.items() if t<60000 and t//100%100==k]
        diagnostics=[v for t,v in trace.items() if t>=60000 and t//100%100==k]
        complete=[v["result"] for v in measured if "result" in v]
        if not complete:
            raise ValueError("No useful experiment")
        r["costs"]={field:stats([s[field] for s in complete]) for field in FIELDS[:-2]
                    if k!=8 or field not in ("submit_ms","request_ms")}
        r["deadline_ms"]={key:stats([v[i][3] for v in measured if v[i][0]])
                          for i,key in [(1,"ao"),(2,"dof")]}
        r["capacity_drops"]=len(measured)-len(complete)
        r["late_both"]=sum(v[2][1]==0 and v[2][0]==1 for v in measured)
        r["fallback_fraction"]={key:1-sum(v[i][1] for v in measured)/len(measured)
                                for i,key in [(1,"ao"),(2,"dof")]}
        r["deadline_hits"]={key:int(sum(v[i][1] for v in measured)) for i,key in [(1,"ao"),(2,"dof")]}
        def action(v):
            return 0 if k==9 else int(v[1][2]*(best not in (2,3))+v[2][2])
        r["changed_frames"]=sum(action(v)!=0 for v in measured)
        r["far_dispatches_omitted"]=2*sum(bool(action(v)&2) for v in measured)
        r["ao_blur_frames_omitted"]=sum(bool(action(v)&1) for v in measured)
        r["screened_actions"]=set(map(action,measured))<=set(map(action,diagnostics))
        if len({(v["result"]["uncertain"],v["result"]["far"]) for v in diagnostics})<2:
            raise ValueError("No changing diagnostic masks")
        if not r["screened_actions"]:
            r["quality"]["eligible"]=False
    out=compare(results)
    out.update(execution=device,compile_ms=compile_ms,parent_control=MODES[best],
               energy_j=None,calibrated_overlap_ms=None,
               shadow_minus_parent_ms=results["shadow"]["WholeFrame"]["mean"]-
                                      results[MODES[best]]["WholeFrame"]["mean"])
    return out
