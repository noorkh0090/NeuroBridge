"""Reduce qualified trials separately from archived controls."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np
from links import stats,HERE

sys.path.insert(0,str(HERE.parent/"phase65"))
from suite65 import quality
ROOT=HERE.parents[2]
ROUNDTRIP="extract pack copy_in_scope fence_in GN_host submit request NG_record copy_out_scope reconstruct fence_out span".split()


def historic():
    data=json.loads((ROOT/"results/phase55_20261220T165517.491191Z/report.json").read_text())
    raster=json.loads((ROOT/"results/phase67_20261222T180528.556555Z/advanced/summary.json").read_text())
    archived={"source":"Phase 55 Q1 Add and Phase 67 advanced. Separate experiments."}
    for case in data["cases"]:
        if not case["complete"]:
            raise ValueError("Incomplete archive")
        if case["test"]=="render":
            archived["renderer_ms"]=[float(np.mean([r["gpu_ms"][0] for r in case["blocks"]
                                                   if r["concurrent"]==flag])) for flag in [False,True]]
            continue
        row=archived[case["name"]]={"bytes":case["bytes"]}
        for shared,label in enumerate(("staged","shared")):
            blocks=[r for r in case["blocks"] if r["path"]=="GNG" and r["depth"]==1 and r["shared"]==shared]
            row[label]={k:float(np.mean([r["ms"][k][0] for r in blocks])) for k in
                        ("gpu_produce","GN_handoff","npu","NG_handoff","gpu_consume","chain")}
    archived["removal_ms"]={mode:{metric:raster["native"]["gpu_ms"][metric]-raster[mode]["gpu_ms"][metric]
                                  for metric in ("mean","p95")} for mode in ("noAO","noDoF","noAO_noZ")}
    for mode,row in archived["removal_ms"].items():
        row["paired_p95"]=[a["p95"]-b["p95"] for a,b in zip(raster["native"]["runs"],raster[mode]["runs"])]
        row["p95_headroom_for_1ms_gain"]=row["p95"]-1
    return archived


def fidelity(app,k):
    scores=[]
    for i in range(4):
        a,b=[cv2.imread(str(app/f"q{m}_{i}.png")) for m in (0,k)]
        if a is None or b is None or a.shape!=(1080,1920,3) or b.shape!=a.shape or a.std()<1:
            raise ValueError("Invalid quality sample")
        if i%2==0:
            previous=None
        score,previous=quality(*(cv2.cvtColor(z,cv2.COLOR_BGR2RGBA) for z in (a,b)),previous)
        scores.append(score)
    q={key:float(np.mean([s[key] for s in scores if key in s]))
       for key in ("mse","ssim","edge_mae","temporal_mae")}
    q["psnr"]=float(10*np.log10(65025/q["mse"])) if q["mse"] else None
    q["eligible"]=q["mse"]<=6.5025 and q["ssim"]>=.99 and q["edge_mae"]<=2 and q["temporal_mae"]<=1
    return q


def timings(app,modes):
    host=(app/"host66.txt").read_text().splitlines()
    if "Arc" not in host[0] or "DirectX12" not in host[0] or host[-1]!="done":
        raise ValueError("Wrong adapter or incomplete replay")
    order=[tuple(map(int,r.split())) for r in host[1:-1] if not r.startswith("t ")]
    if order!=[(p,k,1920,1080) for p in range(7) for k in list(range(len(modes)))[::(-1)**p]]:
        raise ValueError("Wrong order or size")
    tagged=[r.split() for r in host if r.startswith("t ")]
    if [int(r[1]) for r in tagged]!=[p*10000+k*100+i for p,k,_,_ in order for i in range(4 if p==6 else 20)]:
        raise ValueError("Unexpected frame order")
    rows={int(r[1]):{"host":float(r[2])} for r in tagged}
    for r in (app/"gpu66.txt").read_text().splitlines():
        tag,label,ms=r.split()
        if label in ("WholeFrame","ZPrePass","ASSAO","Forward","DepthOfField","CMAA2",
                     "DoF_FarBlur","GenerateAndBlur","PrepareDepthsAndNormals"):
            if label in rows[int(tag)]:
                raise ValueError("Duplicate timestamp")
            rows[int(tag)][label]=float(ms)
    return rows


def reduce_modes(app,modes,rows,seen=None):
    results={}
    for k,name in enumerate(modes):
        ids=[p*10000+k*100+i for p in range(6) for i in range(20)]
        if seen is not None and k>=7 and not set(ids+[60000+k*100+i for i in range(4)])<=seen:
            raise ValueError("Incomplete probe")
        group=[rows[i] for i in ids]
        keys=set.intersection(*(set(r) for r in group))
        if not {"WholeFrame","Forward","host"}<=keys or any(
                not np.isfinite(v) or v<0 for r in group for v in r.values()):
            raise ValueError("Invalid timing")
        result={key:stats([r[key] for r in group]) for key in sorted(keys)}
        result["rounds"]=[stats([r["WholeFrame"] for r in group[i:i+20]]) for i in range(0,120,20)]
        result["quality"]=fidelity(app,k)
        results[name]=result
    return results


def summarize(app,modes):
    rows=timings(app,modes)
    lines=(app/"probe68.txt").read_text().splitlines()
    device,compile_ms=lines[0].split()
    if device.split(".")[0]!="NPU":
        raise ValueError("Unexpected backend")
    seen=set()
    for line in lines[1:]:
        tag,k,*values=line.split()
        tag,k=int(tag),int(k)
        if tag<0:
            continue
        labels={7:["request","drain"],8:["extract","pack","fence_in","span"]}.get(k,ROUNDTRIP)
        if tag in seen or tag//100%100!=k or len(values)!=len(labels):
            raise ValueError("Invalid ownership trace")
        seen.add(tag)
        rows[tag].update(zip(labels,map(float,values)))
    results=reduce_modes(app,modes,rows,seen)
    best=min((m for m in modes[:5] if results[m]["quality"]["eligible"]),
             key=lambda m:results[m]["WholeFrame"]["mean"])
    base=results[best]["WholeFrame"]
    for name,r in results.items():
        r["vs_best_ms"]={s:base[s]-r["WholeFrame"][s] for s in ("mean","p95")}
        r["vs_best_percent"]=100*r["vs_best_ms"]["mean"]/base["mean"]
    budgets={}
    for m,baseline in [("noAO_shared",best),("noDoF_shared","native")]:
        # Keep the other effect identical. This assumes serial replacement.
        r=results[m]
        gap=results[baseline]["WholeFrame"]["mean"]-r["WholeFrame"]["mean"]
        budgets[m]=dict(control=baseline,mean_remaining_ms=gap+r["request"]["mean"],
                        mean_remaining_for_1ms_gain=gap+r["request"]["mean"]-1,
                        percent_vs_control=100*gap/results[baseline]["WholeFrame"]["mean"])
    return dict(execution=device,compile_ms=float(compile_ms),best_ao=best,results=results,
                functional_neural_replacement=False,
                serial_budget=budgets)
