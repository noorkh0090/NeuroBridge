"""Compare explicit matched replay directories. Never infer a display from a return."""
from pathlib import Path
import json
import sys

import reduce80d as d
from reduce80c import load
from crops import contact_sheet
from fit80d import tiles
import numpy as np


def replay(folder):
    result={}
    keys=("width","sync","limit","warm","tail","level","shadow","count","display","mode","life","drain")
    for p in sorted(folder.glob("*/raw.json")):
        case=load(p.parent)
        settings=[case[k] for k in keys]
        if not result:
            first=settings
        if (not case["complete"] or case["life"] or case["arm"] in result or
                case["valar"]!=d.REV or settings!=first or case["mode"]!=2 or case["width"]!=1280):
            raise ValueError("Unmatched, incomplete or duplicate case")
        result[case["arm"]]=p.parent
    if "intact" not in result:
        raise ValueError("Missing intact anchor")
    return result


def pairs(first,second):
    a,b=map(replay,(first,second))
    if list(a)!=list(reversed(b)):
        raise ValueError("Different replay orders")
    result={}
    for key in a:
        sides=[load(group[key]) for group in (a,b)]
        for k in ("sync","limit","count","level","shadow","warm","tail","display","fused","rate","drain"):
            if sides[0].get(k,False)!=sides[1].get(k,False):
                raise ValueError(f"Changed condition {k}")
        result[key]=[d.case_result(group[key]) for group in (a,b)]
    return result


def eligible(x):
    """FP16 replay estimate only. The SSAO kernel uses unrounded float depth."""
    near,far=x[...,0].astype(float),x[...,1].astype(float)
    return ((far<.055)|(near>.145)) & (far-near<.003)


def diagnose(folder):
    # Retain every measured frame, including slow first rails and late requests.
    c=load(folder)
    h,t=d.read(folder/"ticks.txt")
    _,x=d.read(folder/"early.txt")
    if c["count"]%32:
        raise ValueError("Incomplete rail")
    region=slice(c["warm"],c["warm"]+c["count"])
    x,t=x[region],t[region]
    freq,g0,q0,g1,q1=h[:5]
    hz=c["qpc_hz"]
    ms=(t[:,15]-t[:,10])*1000./freq
    result=dict(rail_gpu_ms=ms.reshape(-1,32).mean(axis=1).tolist(),
                gpu_tail_ms=d.stats(ms),max_gpu_ms=float(ms.max()))
    if c["arm"]=="hybrid":
        active=x[:,7]>0
        drift=abs((q1-q0)*1000/hz-(g1-g0)*1000/freq)
        result["pre_shading_cpu_hits"]=int(np.sum(active & (x[:,10]<=x[:,12])))
        result["shading_record_to_submit_ms"]=d.stats((x[active,7]-x[active,12])*1000./hz)
        if drift<1:
            # End of shadow precedes opaque color on this same direct queue.
            # This later marker is an optimistic timing bound, not a CPU decision.
            remaining=(x[active,22]-g0)*1000./freq-(x[active,10]-q0)*1000./hz
            result["terminal_to_shadow_end_ms"]=d.stats(remaining)
            result["before_shadow_end"]=int(np.sum(remaining>drift))
        result["estimated_defocus_tile_counts"]=[
            int(eligible(a).sum()) if a is not None else None for a,_ in tiles(folder)]
    return result


def compare(first,second,dest):
    arms=pairs(first,second)
    order=[replay(p) for p in (first,second)]
    evidence={"blocks":[first.name,second.name],"arms":{}}
    for key,rows in arms.items():
        def change(r,base):
            return 100*(r["submitted_hz"]/base["submitted_hz"]-1)
        row=evidence["arms"][key]=dict(
            diagnostics=[diagnose(p[key]) for p in order],
            hz=[r["submitted_hz"] for r in rows],
            hz_pct_vs_host=[change(r,base) for r,base in zip(rows,arms["intact"])],
            gpu_delta_ms=[r["gpu_span_ms"]["mean"]-base["gpu_span_ms"]["mean"]
                          for r,base in zip(rows,arms["intact"])],
            median_hz_pct_vs_host=100*(np.median([r["submitted_hz"] for r in rows])/
                                        np.median([r["submitted_hz"] for r in arms["intact"]])-1),
            positive=sum(r["positive"] for r in rows),unknown=sum(r["unknown"] for r in rows))
        if key=="hybrid":
            row.update(hz_pct_vs_gpu=[change(r,base) for r,base in zip(rows,arms["gpu"])],
                       requests=sum(r["requests"] for r in rows),
                       in_time=sum(r["consumed"] for r in rows),
                       used_positive=sum(r["positive_consumed"] for r in rows))
    with dest.open("x") as f:
        f.write(json.dumps(evidence,indent=2,allow_nan=False)+"\n")


def crops(stock, comparison, dest):
    arms=replay(comparison)
    ref=stock/"1"
    paths=[ref,stock/"2",arms["intact"],arms["gpu"],arms["hybrid"]]
    settings=[load(p) for p in paths]
    if ([(c["mode"],c["width"]) for c in settings[:2]]!=[(0,1920),(2,1600)]
            or any(not d.prev.compatible(dict(c,tail=settings[0]["tail"]),settings[0]) for c in settings)
            or any(not t["consumer_id"] for p in paths[-2:]
                   for t in d.snapshots(p,load(p))["excluded_snapshots"])):
        raise ValueError("Need fully guided, matched photos")
    contact_sheet(paths,dest)


if __name__=="__main__":
    {"pairs":compare,"crops":crops}[sys.argv[1]](*map(Path,sys.argv[2:]))
