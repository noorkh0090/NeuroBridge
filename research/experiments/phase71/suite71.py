"""Controlled marginal costs in a private Intel VRS-DoF build, never production toggles."""
from datetime import datetime, UTC
from pathlib import Path
import sys
from time import sleep
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase68"))
from suite68 import ROOT, replay
from report68 import timings, reduce_modes
from links import stats
import lighting


def contrasts(rows,mode,reference=0):
    result={}
    for scope in ("Forward","WholeFrame"):
        def matrix(k):
            return np.array([[rows[p*10000+k*100+i][scope] for i in range(20)] for p in range(6)])
        base,arm=matrix(reference),matrix(mode)
        def delta(axis):
            def tail(a):
                return np.percentile(a,95,axis=axis,method="inverted_cdf")
            return tail(base)-tail(arm)
        result[scope]=dict(paired_mean_ms=(base-arm).mean(axis=1).tolist(),
                           paired_p95_ms=delta(1).tolist(),pooled_p95_ms=float(delta(None)),
                           matched_frame_delta_ms=stats((base-arm).ravel()))
    return result


def summarize(app,names=None):
    names=names or lighting.MODES
    rows=timings(app,names)
    results=reduce_modes(app,names,rows)
    lights={int(t[1]):tuple(map(int,t[3:])) for line in (app/"host66.txt").read_text().splitlines()
            if (t:=line.split())[0]=="t"}
    if any(len(v)!=5 or min(v)<0 or v[2]>v[1] or v[1]>32 or v[0]>16 or max(v[3:])>1
           for v in lights.values()):
        raise ValueError("Missing lighting upload")
    counts=[lights[p*10000+i] for p in range(6) for i in range(20)]
    required={"no_directional":[0],"no_punctual":[1],"no_cube_shadow":[2],"no_ibl":[3,4],
              "no_local":[3],"no_distant":[4]}
    for k,name in enumerate(names):
        for p in range(7):
            for i in range(4 if p==6 else 20):
                base=10000*p+i
                if lights[base]!=lights[base+k*100]:
                    raise ValueError("Unmatched light counts")
        if name in required:
            active=sum(any(v[j] for j in required[name]) for v in counts)
            results[name]["frames_with_resource"]=active
            if not active:
                continue
        results[name]["native_minus_arm"]=contrasts(rows,k)
    if results["flat"]["quality"]["mse"]==0:
        raise ValueError("Opaque material switch had no effect")
    return dict(results=results,lighting_counts=dict(zip(
        ("directional","punctual","cube_shadowed","local_ibl","distant_ibl"),
        [stats(x) for x in zip(*counts)])),albedo_minus_flat=contrasts(rows,7,6),
        diagnostics_only=True,offload_qualified=False)


if __name__=="__main__":
    app=lighting.prepare.build(instrumenter=lighting.instrument,jobs=1)
    root=ROOT/datetime.now(UTC).strftime("results/phase71_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root,flush=True)
    sleep(90)
    replay(root,app,summarize,marker="closed71.txt")
