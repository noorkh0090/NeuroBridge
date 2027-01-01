"""Compare explicit matched replay directories. Never infer a display from a return."""
from pathlib import Path
import json
import sys

import reduce80d as d
from reduce80c import load
from crops import contact_sheet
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
        for k in ("sync","limit","count","level","shadow","warm","tail","display","fused","drain"):
            if sides[0].get(k,False)!=sides[1].get(k,False):
                raise ValueError(f"Changed condition {k}")
        result[key]=[d.case_result(group[key]) for group in (a,b)]
    return result


def compare(first,second,dest):
    arms=pairs(first,second)
    evidence={"blocks":[first.name,second.name],"arms":{}}
    for key,rows in arms.items():
        def change(r,base):
            return 100*(r["submitted_hz"]/base["submitted_hz"]-1)
        row=evidence["arms"][key]=dict(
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
