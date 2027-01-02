"""Apply real device coefficients to held-out replay. Deadlines use separate historical clocks."""
from pathlib import Path
import json
import sys
from time import perf_counter_ns
import numpy as np
from hdr import ROOT, SOURCE, Replay, Features, apply, byte, data, hdr, resize
from learn import correct, design
from proof import predictions


def schedule(root,folder,clip,arm=1):
    with (root/"low/ticks.txt").open() as f:
        hz,g0,q0,g1,q1,*_ = map(int,f.readline().split())
        t = np.loadtxt(f,dtype=np.int64)[32:96]
    freq = clip.case["qpc_hz"]
    if abs((g1-g0)/hz-(q1-q0)/freq)>.001:
        raise ValueError("GPU calibration drift")
    ready = (t[:,12]-g0)*1000./hz
    deadline = (t[:,2]-q0)*1000./freq
    times = np.loadtxt(folder/"timing.txt",skiprows=3)
    cost = times[(times[:,1]==arm)&(times[:,0]>=4),8]
    if len(cost)!=64 or np.any(cost<=0):
        raise ValueError("Incomplete service trace")
    return ready,deadline,cost


def select(i,cuts,ready,deadline,cost):
    for age in (1,2):
        j = i-age
        if j>=0 and not any(cuts[j+1:i+1]) and ready[j]+cost[j]<=deadline[i]:
            return age
    return 0


def budgets(folder,root,clip):
    # Compare independently timed service durations against the *same* historical trace.
    result = {}
    for arm,name in enumerate(("gpu","npu","concurrent")):
        ready,deadline,cost = schedule(root,folder,clip,arm)
        counts = [select(i,clip.cut,ready,deadline,cost) for i in range(24,64)]
        result[name] = np.bincount(counts,minlength=3).tolist()
    for age in range(3):
        windows = [deadline[i]-ready[i-age] for i in range(24,64)
                   if not any(clip.cut[i-age+1:i+1])]
        result[f"age_{age}_ms"] = data.quantiles(windows)
    data.save(ROOT/"results"/folder.name/"modeled.json",result)


def evaluate(folder,root):
    target = ROOT/"results"/folder.name
    hardware = json.loads((target/"hardware.json").read_bytes())
    if hardware["fit"]["dataset"]!=root.name:
        raise ValueError("Wrong dataset")
    clips = data.dataset(root)
    manifest = json.loads((data.output(root)/"manifest.json").read_bytes())
    if any(c.sha!=manifest["controls"][k]["sha256"] for k,c in clips.items()):
        raise ValueError("Unexpected plane data")
    clip = clips["low"]
    budgets(folder,root,clip)
    replay = Replay(clip,lambda i:hdr(clip.plane["pre"][i]))
    ready,deadline,cost = schedule(root,folder,clip)
    npu,gpu = [predictions(folder,key) for key in ("npu","gpu")]
    encoded = np.memmap(folder/"input.fp16",dtype=np.float16,mode="r",shape=(64,8,360,640))
    lane = Features()
    rows,details,prev = [],[],{}
    for i in range(24,64):
        if clip.cut[i]:
            prev.clear()
        state = replay.next(i)
        x,bases = design(state)
        if not np.array_equal(x,encoded[i]):
            raise ValueError("Model input mismatch")
        current = npu[i].astype(np.float32)-1
        prior,timing,masks = lane.step(i,clip,state,replay,coefficients=current.transpose(1,2,0))
        age = select(i,clip.cut,ready,deadline,cost)
        base = state["temporal"]
        start = perf_counter_ns()
        fallback = apply(base,.4*bases[2])
        aligned = fallback
        coverage = 0.
        if age:
            valid = masks[age-1]
            coverage = float(valid.mean())
            coef = prior[age-1].clip(-1,1)
            delta = sum(coef[:,:,j]*b for j,b in enumerate(bases))
            confidence = state["confidence"]*valid
            aligned = apply(base,confidence*delta+(1-confidence)*.4*bases[2])
        timing.update(age=age,coverage=coverage,blend_ms=(perf_counter_ns()-start)/1e6,
                      next_budget_ms=deadline[i]-ready[i-1],cost_ms=cost[i])
        details.append(timing)
        low = byte(resize(hdr(clip.plane["taa"][i])))
        candidates = dict(low=low,causal=base,fixed=fallback,history=aligned,
                          npu=correct(base,bases,current),gpu=correct(base,bases,gpu[i].astype(np.float32)-1),
                          host_assisted=correct(low,bases,current))
        ref = byte(hdr(clips["native"].plane["taa"][i]))
        candidates["high"] = byte(resize(hdr(clips["high"].plane["taa"][i])))
        regions = data.regions(ref,state)
        row = {}
        for name,img in candidates.items():
            row[name],prev[name] = data.metrics(ref,img,state,regions,prev.get(name))
        rows.append(row)
        if i%8==7:
            print(i,flush=True)
    data.save(folder/"eval_raw.json",dict(details=details,rows=rows))
    data.save(target/"quality.json",dict(test=data.summarize(rows),
        tracks={name:data.summarize(rows[k*8:k*8+8]) for k,name in enumerate(data.TRACKS[3:])},
        modeled_age_counts=np.bincount([r["age"] for r in details],minlength=3).tolist(),
        offline={k:data.quantiles([r[k] for r in details]) for k in details[0]}))


if __name__=="__main__":
    evaluate(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else SOURCE)
