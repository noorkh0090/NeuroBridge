"""Offline, strict timeline audit. No hardware, no synthetic fill for missing events."""
from pathlib import Path
import json
import sys

from bench80d import ARMS, ROOT, REV
import reduce80c as prev
from analysis80b import classify, join, stats, np


def read(path):
    with path.open() as f:
        meta=list(map(int,f.readline().split()))
        data=np.loadtxt(f,dtype=np.int64)
    return meta,data


def ordered(rows):
    if np.any(np.diff(rows,axis=1)<0):
        raise ValueError("Reversed sequence")


def positive_ids(case,t):
    freq=case["qpc_hz"]
    events=join({i:r[5:7]*1000./freq for i,r in enumerate(t)},case["events"],freq)
    return {i+1 for i,e in events.items() if classify(e)=="positive"}


def timeline(folder,c):
    (arm,tier,tile,rates),x=read(folder/"early.txt")
    clock,t=read(folder/"ticks.txt")
    ghz,g0,q0,g1,q1=clock[:5]
    hz=c["qpc_hz"]
    n=c["count"]
    total=n+c["warm"]+c["tail"]
    if (x.shape!=(total,27) or t.shape!=(total,16) or not 0<=arm<len(ARMS) or ARMS[arm]!=c["arm"]
            or not np.array_equal(x[:,0],np.arange(1,total+1))
            or np.any(np.diff(x[:,1])<0) or np.any((x[:,2]<0)|(x[:,2]>2))
            or np.any((x[:,16]!=0)&(x[:,16]!=x[:,0]))
            or np.any((x[:,17]!=0)&(x[:,17]!=x[:,16]))):
        raise ValueError("Invalid frame, generation, slot or result identity")
    ordered(np.column_stack([t[:,10],x[:,18],t[:,11],x[:,19:23],t[:,12],
                             x[:,23],t[:,13],x[:,24:],t[:,14:]]))
    ordered(np.column_stack([t[:,2],x[:,11:14],t[:,3],x[:,14],t[:,4],x[:,15],t[:,5]]))
    if arm>=1:
        ordered(np.column_stack([t[:,2],x[:,3:5],x[:,11]]))
    active=x[:,2]>0
    for k in (1,2):
        frames=x[x[:,2]==k]
        if len(frames)>1:
            last=frames[:-1]
            used=frames[1:,0]-1
            if (np.any(t[used,7]+last[:,0]>used+1)
                    or np.any(last[:,10]>frames[1:,3])):
                raise ValueError("Unretired slot")
    if arm>=3:
        ordered(x[active][:,[4,5,11]])
        ordered(x[active][:,[4,6,10]])
        ordered(x[x[:,16]>0][:,[10,15]])
    # The two clocks have independent epochs. Reject cross-domain
    # comparisons on drift. Compare only same-clock quantities otherwise.
    drift=(q1-q0)*1000/hz-(g1-g0)*1000/ghz
    window=slice(c["warm"],c["warm"]+n)
    a=x[window]
    b=t[window]
    gpu=a[:,18:]
    slot=a[:,2]>0
    wake=a[:,6]>0
    def delta(end,begin,mask=slice(None)):
        return stats((end-begin)[mask]*1000./ghz)
    def cpu(i,j,mask=slice(None)):
        return stats((a[:,i]-a[:,j])[mask]*1000./hz)
    passes=dict(depth=delta(b[:,11],gpu[:,0]),pack_region=delta(gpu[:,1],b[:,11],slot),
                split_gap=delta(gpu[:,2],gpu[:,1]),ssao=delta(gpu[:,3],gpu[:,2]),
                shadow=delta(gpu[:,4],gpu[:,3]),color_velocity=delta(b[:,12],gpu[:,4]),
                temporal=delta(gpu[:,5],b[:,12]),particles_dof=delta(b[:,13],gpu[:,5]),
                post=delta(gpu[:,7],gpu[:,6]),ui_gap=delta(gpu[:,8],gpu[:,7]))
    host=dict(flush=cpu(4,3,a[:,3]>0),publish=cpu(5,4,wake),flush_to_worker=cpu(6,4,wake),
              worker_to_ao=cpu(11,6,wake),worker_to_shading=cpu(12,6,wake),
              worker_to_dof=cpu(13,6,wake),worker_to_post=cpu(14,6,wake),
              worker_to_scaler=cpu(15,6,wake))
    shown=positive_ids(c,t)
    selected=set(a[:,17])-{0}
    result=dict(vrs_tier=tier,tile_size=tile,additional_rates=bool(rates),
                gpu_pass_ms=passes,host_ms=host,packed=int(slot.sum()),
                woke=int(wake.sum()),hits=int(np.count_nonzero(a[:,16])),
                consumed=len(selected),positive_consumed=len(selected & shown),
                generation_changes=int(np.count_nonzero(np.diff(x[:,1]))))
    if abs(drift)<1:
        pack_end=(gpu[:,1]-g0)*1000./ghz
        host["pack_end_to_wake"]=stats(((a[:,6]-q0)*1000./hz-pack_end)[wake])
        host["pack_end_to_scaler"]=stats(((a[:,15]-q0)*1000./hz-pack_end)[slot])
    return result


def case_result(folder):
    c=prev.load(folder)
    if c.get("valar")!=REV:
        raise ValueError("Unexpected source")
    row=dict(prev.summary(folder),arm=c["arm"])
    if c["complete"] and c["arm"]!="original":
        row.update(timeline(folder,c))
    return row


def publish(folder, reference=None):
    paths=[p.parent for p in sorted(folder.glob("*/raw.json"))]
    if not paths:
        raise ValueError("Missing raw cases")
    rows=[case_result(p) for p in paths]
    native=next((p for p,r in zip(paths,rows) if r["mode"]==0 and r["complete"]),None)
    if reference:
        native=reference
    control=next((p for p,r in zip(paths,rows) if r["width"]==1280 and r["arm"] in
                  ("original","intact") and r["complete"]),None)
    for path,row in zip(paths,rows):
        if not row["complete"]:
            continue
        if native and path!=native:
            a,b=prev.load(path),prev.load(native)
            # Only the suffix after all four captures differs between 80C and D.
            if not prev.compatible(dict(a,tail=b["tail"]),b):
                raise ValueError("Unmatched reference")
            row["native_reference"]=native.parent.name+"/"+native.name
            row["quality"]=prev.assess(native,path)
        if control and control!=path and row["width"]==1280:
            row["changed_vs_host720"]=[m["changed_rgb10_pixels"] for m in prev.assess(control,path)]
    out=ROOT/"results"/folder.name
    out.mkdir()
    (out/"summary.json").write_text(json.dumps(dict(valar=REV,output=[1920,1080],cases=rows),
                                              allow_nan=False,indent=2)+"\n")


if __name__=="__main__":
    publish(*map(Path,sys.argv[1:]))
