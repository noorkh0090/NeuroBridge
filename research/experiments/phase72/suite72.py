"""Guarded comparisons. Selecting a profile attests to operator-prepared conditions."""
import argparse
from datetime import UTC, datetime
import json
from time import sleep

import samples
from compare import condition, describe, match
from samples import ROOT, LIGHTS, suite71, suite69, sample, sample69
from suite68 import replay
import report69
import monitor72
from report68 import timings,reduce_modes
from links import stats
import numpy as np

CASES=("serial","async_depth","lighting","expiry")
PROFILES={"isolated":"No intentional video, recording or Skydive",
          "background":"Two YouTube videos actively playing, no recording or Skydive"}


def save(file,data):
    file.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")


def variation(rows,k):
    frames=np.array([[rows[p*10000+k*100+i]["WholeFrame"] for i in range(20)] for p in range(6)])
    return {"variance_ms2":float(frames.var()),"round_variance_ms2":frames.var(axis=1).tolist()}


def worker_gaps(lines):
    tags={p*10000+k*100+i for k in (8,9,10) for p in range(7) for i in range(4 if p==6 else 20)}
    _,_,trace=report69.parse(lines,tags)
    gaps={}
    for k in (8,9,10):
        values=[row["result"]["record_ms"]+row["result"]["worker_fence_ms"]-row[2][3]
                for tag,row in trace.items() if tag<60000 and tag//100%100==k and "result" in row]
        gaps[sample69.MODES[k]]=dict(stats(values),minimum_ms=min(values),late=sum(x>0 for x in values))
    return gaps


def expiry_result(app,labels):
    rows=timings(app,labels)
    arms=reduce_modes(app,labels,rows)
    tags={p*10000+k*100+i for p in range(7) for k in (1,2) for i in range(4 if p==6 else 20)}
    device,compile_ms,trace=report69.parse((app/"encoder69.txt").read_text().splitlines(),tags,expiry_arm=2)
    for line in (app/"host66.txt").read_text().splitlines():
        if line.startswith("t "):
            t=line.split()
            tag=int(t[1])
            report69.verify_counts(tuple(map(int,t[3:])),0,0,int(trace[tag][2][2]) if tag in trace else 0)
    for k,name in enumerate(labels[1:],1):
        group=[v for t,v in trace.items() if t<60000 and t//100%100==k]
        complete=[v["result"] for v in group if "result" in v]
        requests=[r["request_ms"] for r in complete if not r.get("expired")]
        arms[name].update(submitted=len(requests),expired=len(complete)-len(requests),
                          capacity_drops=len(group)-len(complete),
                          request=stats(requests) if requests else None,
                          deadline_hits=dict(dof=int(sum(v[2][1] for v in group))),
                          changed_frames=sum(bool(v[2][2]) for v in group))
    return dict(results=arms,execution=device,compile_ms=compile_ms,
                original_minus_expiry=suite71.contrasts(rows,2,1))


def reduce(app,mode):
    if mode=="serial":
        labels=sample.MODES
        result=suite69.suite68.summarize(app,labels)
    elif mode=="async_depth":
        labels=sample69.controls(2)[0]
        result=report69.summarize(app,2)
        result["worker_after_dof"]=worker_gaps((app/"encoder69.txt").read_text().splitlines())
    elif mode=="expiry":
        labels=["native","original","expire"]
        result=expiry_result(app,labels)
    else:
        labels=LIGHTS
        result=suite71.summarize(app,labels)
    rows=timings(app,labels)
    arms=result["results"]
    ref=2 if mode=="async_depth" else 0
    for k,name in enumerate(labels):
        arm=arms[name]
        arm.update(variation(rows,k))
        arm["vs_"+labels[ref]]=suite71.contrasts(rows,k,ref)["WholeFrame"]["paired_p95_ms"]
        if mode=="lighting":
            arm["pixel_change"]=arm["quality"]["mse"]>arms["repeat"]["quality"]["mse"]
            arm["screened_removal"]=bool(arm["pixel_change"] and arm.get("frames_with_resource",120)==120)
        if name in ("hybrid","shadow","fused"):
            n=arm["WholeFrame"]["n"]-arm["capacity_drops"]
            arm["completed"]=n
            arm["no_graphics_change"]=n-arm["changed_frames"]
            arm["missed_admitted"]={key:n-v for key,v in arm["deadline_hits"].items()}
    return result


def run(profile,offline,cases=CASES):
    archive=suite69.archive()
    out=ROOT/datetime.now(UTC).strftime("results/phase72_%Y%m%dT%H%M%S.%fZ")
    out.mkdir()
    print(out.name,flush=True)
    record=dict(profile=profile,offline=offline,chains_reused=archive["chains"],completed=[],comparisons={},
                declared=None if offline else PROFILES[profile],stage="offline")
    try:
        if offline:
            from tempfile import TemporaryDirectory
            import gzip
            archived=ROOT/"results/phase71_20261225T175057.222974Z/qualification68"
            with TemporaryDirectory() as tmp:
                app=samples.Path(tmp)
                for name in ("host66.txt","gpu66.txt"):
                    (app/name).write_bytes(gzip.decompress((archived/(name+".gz")).read_bytes()))
                rows=timings(app,sample.MODES)
                record["historical_video_uncontrolled"]={name:variation(rows,k) for k,name in enumerate(sample.MODES)}
            record["depth_controls"]=sample69.controls(2)[0]
            record["lighting"]=LIGHTS
            trace=ROOT/"results/phase72_20261227T115219.413506Z/async_depth/encoder69.txt.gz"
            if trace.exists():
                with gzip.open(trace,"rt") as f:
                    record["isolated_worker_after_dof"]=worker_gaps(f.read().splitlines())
        else:
            record["stage"]="prepare"
            inputs={m:samples.obtain(m) for m in cases}
            apps={m:samples.fresh(app) for m,app in inputs.items()}
            record["builds"]={m:v["hash"] for m,v in json.loads(samples.CACHE.read_text()).items() if m in cases}
            if "expiry" in apps:
                record["builds"]["expiry"].update(samples.install_expiry_dll(apps["expiry"]))
            for mode in cases:
                record["stage"]=mode
                save(out/"session.json",record)
                print(mode,flush=True)
                sleep(90 if mode==cases[0] else 25)
                case=out/mode
                case.mkdir()
                replay(case,apps[mode],lambda p:reduce(p,mode),timeout=360,
                       marker="closed71.txt" if mode=="lighting" else "closed68.txt",monitor=monitor72.monitor)
                record["completed"].append(mode)
                record["comparisons"][mode]=describe(out,mode)
                record.setdefault("observations",{})[mode]=condition(profile,record["comparisons"][mode])
                save(out/"session.json",record)
            if profile=="background":
                record["background_minus_isolated"]=match(out,record)
        record["stage"]="complete"
    finally:
        save(out/"session.json",record)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",choices=PROFILES,help=str(PROFILES))
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("--expiry-only",action="store_true",help="Only the matched post-fence follow-up")
    args=parser.parse_args()
    if not args.profile and not args.offline:
        parser.error("Prepare and select a profile, or use --offline")
    run(args.profile,args.offline,("expiry",) if args.expiry_only else CASES)
