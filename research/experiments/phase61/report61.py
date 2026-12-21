"""Reduce raw Phase 61 logs. Always join by marker ID before computing percentiles."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np
import cv2

from fence import compare60, base


def summarize(blocks,samples):
    for b in blocks:
        a,z=b["bounds"]
        rows=[s["values"] for s in samples if a<=s["monotonic_ns"]/1e6<z]
        for key,name in (("package_power_watts","power"),("gpu_process_busiest_engine_percent","engine")):
            b[name]=[s[key] for s in rows if s.get(key) is not None]
    result=compare60.aggregate(blocks)
    durations={}
    def extend(key,values):
        if len(values):
            durations.setdefault(key,[]).extend(values)
    incoming=outgoing=0
    mode=result["mode"]
    ibytes,obytes={"J":(1843200,4147200),"M":(1843200,4147200),"O":(115200,115200)}.get(mode,(0,0))
    for run,b in zip(result["runs"],blocks):
        a,z=b["bounds"]
        src={i:s for i,s in enumerate(b["source"],1) if a<=s[3]<z}
        rows=[r for r in b["rows"] if r[7] in src]
        output=[r for r in rows if r[16]==1]
        extend("source_period",np.diff([s[3] for s in src.values()]))
        extend("output_period",np.diff([r[15] for r in output]))
        extend("event_to_ready",[r[14]-r[0] for r in output])
        extend("access_to_flush",[r[3]-r[2] for r in output])
        extend("flush_to_signal_observed",[r[4]-r[3] for r in output if r[4]])
        extend("callback_to_retirement",[r[11]-r[10] for r in output if r[10]])
        extend("request_submit_host",[r[9]-r[8] for r in output if r[8]])
        extend("source_to_surface",[r[2]-src[r[7]][2] for r in output])
        extend("source_to_callback_delivered",[r[0]-src[r[7]][2] for r in output])
        extend("issue_to_pack_complete",[r[8]-r[2] for r in output if r[8]])
        for r in rows:
            if r[8]:
                if not r[8]<=r[10]<=r[11]<=r[14]:
                    raise ValueError("Unconfirmed or late neural result")
                incoming+=ibytes
                outgoing+=obytes
        n=len(set(r[7] for r in output)) if mode!="B" else len(src)
        run.update(useful=n,source_frames=len(src),mean_ms=None if not output else
                   float(np.mean([r[15]-src[r[7]][2] for r in output])),
                   missed_source_ticks=base.metrics(b)["source_skips"],
                   package_j_per_useful=None if not n or not b["power"] else
                   float(np.mean(b["power"])*(z-a)/1000/n))
    result["ms"].update({k:base.distribution(v) for k,v in durations.items()})
    result["shared_logical_bytes"]=dict(input=incoming,output=outgoing)
    return result


def quality(rows):
    summary={}
    for name in sorted(set(r["name"] for r in rows)):
        scene=summary[name]={}
        for mode in sorted(set(r["mode"] for r in rows)):
            images=[r for r in rows if (r["name"],r["mode"])==(name,mode)]
            scene[mode]={}
            for k in images[0].keys()-{"index","name","mode"}:
                v=[r[k] for r in images if r[k] is not None]
                if v:
                    scene[mode][k]=float(max(v) if k=="max_rgb" else np.mean(v))
    return summary


def check_crops(root,data):
    import model
    weights=[np.array(w,np.float16) for w in data["weights"]]
    checks={}
    for name in ("grove","canyon","chelsea"):
        def predict(index):
            return model.reference(model.heldout(name,index)[0],weights)
        ref,wrong=predict(1),predict(2)
        for mode in ("N","O"):
            key=name+"_"+mode
            crop=cv2.cvtColor(cv2.imread(str(root/(key+".png"))),cv2.COLOR_BGR2RGB)
            h,w=crop.shape[:2]
            error=cv2.absdiff(crop,ref[:h,:w,:3])
            stale=cv2.absdiff(crop,wrong[:h,:w,:3])
            checks[key]=dict(max_rgb=int(error.max()),mae=float(error.mean()),
                             wrong_frame_mae=float(stale.mean()))
            if error.max()>3 or error.mean()>.1 or stale.mean()<=.1:
                raise ValueError("Reference or negative control failed for "+key)
    return checks


def reduce_log(root,tag):
    with gzip.open(root/(tag+".json.gz")) as f:
        data=json.load(f)
    summary=[]
    for case in data["cases"]:
        if case.get("images"):
            (root/"quality.json").write_text(json.dumps(quality(case["images"]),indent=1,sort_keys=True))
            if case.get("complete"):
                (root/"reference_checks.json").write_text(json.dumps(check_crops(root,data),indent=1))
        groups={}
        for b in case["blocks"]:
            if "metrics" in b:
                key=(b["mode"],b.get("pool",4),b.get("interval",4),b.get("tight",0))
                groups.setdefault(key,[]).append(b)
        for key,blocks in groups.items():
            item=summarize(blocks,case.get("samples",[]))
            item.update(stage=case.get("stage",tag),settings=key,complete=bool(case.get("complete")),
                        campaign=data["status"],coverage=case.get("coverage"))
            summary.append(item)
    (root/(tag+"_summary.json")).write_text(json.dumps(summary,indent=1,allow_nan=False))


if __name__=="__main__":
    for path in sys.argv[1:]:
        for tag in ("fence","guidance","queue"):
            if (Path(path)/(tag+".json.gz")).is_file():
                reduce_log(Path(path),tag)
