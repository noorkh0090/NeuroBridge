"""Offline opportunity screen using only the already qualified, matched archives."""
from datetime import datetime, UTC
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase69"))
import suite69
from links import stats
from native_tools import discover

RESULTS=suite69.ROOT/"results"


def profile(path,labels,arms,bistro):
    guard=json.loads((path/"guard.json").read_text())
    if not guard["complete"] or guard["exit"]!=0:
        raise ValueError("Incomplete experiment")
    summary=json.loads((path/"summary.json").read_text())
    names=list(summary)
    rows={}
    with gzip.open(path/("gpu66.txt.gz" if bistro else "trace67.txt.gz"),"rt") as trace:
        for line in trace:
            tag,rest=line.split(" ",1)
            label,value=rest.rsplit(" ",1)
            if label not in labels:
                continue
            key=(int(tag),label)
            if key in rows or not np.isfinite(float(value)) or float(value)<0:
                raise ValueError("Invalid GPU event")
            rows[key]=float(value)
    out={}
    for arm in arms:
        groups=[]
        for p in range(6):
            k=names.index(arm)
            block=p*len(names)+names[::(-1)**p].index(arm)
            ids=([p*10000+k*100+i for i in range(20)] if bistro else
                 [block*32+i for i in range(8,32)])
            groups.append(ids)
        idx=sum(groups,[])
        scopes={key:stats([rows[t,key] for t in idx]) for key in labels if all((t,key) in rows for t in idx)}
        rounds=[stats([rows[t,"WholeFrame"] for t in group])["p95"] for group in groups]
        prior=summary[arm]
        if not np.allclose(rounds,[x["p95"] for x in prior["runs"]],rtol=0,atol=1e-6):
            raise ValueError("Wrong frame ordering")
        q=prior["quality"]
        eligible=q["mse"]<=6.5025 and q["ssim"]>=.99 and q["edge_mae"]<=2 and q["temporal_mae"]<=1
        out[arm]=dict(scopes_ms=scopes,quality=q,quality_pass=eligible,
                      paired_native_minus_arm_p95_ms=[a["p95"]-b for a,b in zip(summary["native"]["runs"],rounds)],
                      pooled_native_minus_arm_p95_ms=summary["native"]["gpu_ms"]["p95"]-scopes["WholeFrame"]["p95"])
    return dict(source=path.relative_to(RESULTS).as_posix(),arms=out)


def screen():
    bistro=profile(RESULTS/"phase67_20261222T180528.556555Z/advanced",
        ["WholeFrame","Forward","ZPrePass","ASSAO","DepthOfField","TonemapAndPostFX","PP_Tonemap",
         "CMAA2","DoF_FarBlur","GenerateAndBlur"],
        ["native","balanced","noOpaque","noAO","noDoF","noAO_noZ","noAO_selective"],True)
    sponza=profile(RESULTS/"phase67_20261222T175855.883248Z/sponza",
        ["WholeFrame","Scene Render","Color67","Post Effects","Generate SSAO","Sun Shadow Map"],
        ["native","fixed22","lp_balanced"],False)
    historical=suite69.archive()
    links=json.loads((RESULTS/historical["source"]/"links.json").read_text())
    transport={}
    for case in links["rows"]:
        if case["layout"]!="fp16":
            continue
        transport[str(case["bytes_per_edge"])]={name:stats([sample[links["labels"].index("chain")]
            for block in case["runs"] if block["shared"]==flag for sample in block["ms"]])
            for name,flag in [("staged",False),("shared",True)]}
    return dict(method="archived GPU timestamp reduction only",tools=discover()[0],
                bistro=bistro,sponza=sponza,links_source=historical["source"],verified=historical["chains"],
                fp16_add_roundtrip_ms_by_bytes_per_edge=transport,
                isolated_lighting_ms=None,isolated_material_ms=None,isolated_shadow_ms=None,
                new_hybrid_qualification=None)


if __name__=="__main__":
    data=screen()
    root=RESULTS/datetime.now(UTC).strftime("phase70_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    suite69.save(root/"screen.json",data)
    print(root.name,data["tools"])
