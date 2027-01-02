"""Offline reduction of single-process VALAR captures, including incomplete evidence."""
from pathlib import Path
import json
import sys

from upstream80c import ROOT, HERE, REV
sys.path.insert(0,str(HERE.parent/"phase80b"))
from analysis80b import event_metrics, pacing, stats, quality, np, cv2


def load(folder):
    return json.loads((folder/"raw.json").read_text())


def summary(folder):
    c=load(folder)
    row={k:c[k] for k in ("stage","index","mode","width","level","sync","limit","count","life","complete")}
    row.update(shadow=c.get("shadow",2048),drain=c.get("drain",0),
               variant="mapped_hero" if "shadow" in c else "initial_texture_diagnostic")
    if not c["complete"]:
        return dict(row,error=c["error"].replace(str(ROOT),"<repo>"),exit_code=c.get("exit_code"))
    with (folder/"ticks.txt").open() as f:
        clock=[int(x) for x in f.readline().split()]
        a=np.loadtxt(f,dtype=np.int64)
    ghz,g0,q0,g1,q1,mem,cost,flags,resizes,lost,restored=clock
    n=c["count"]
    if (min(ghz,c["qpc_hz"])<=0 or a.shape!=(n+c["warm"]+c["tail"],16)
            or not valid_ids(a[:,8],c["life"],c["warm"])
            or np.any(np.diff(a[:,:7].ravel())<0) or np.any(np.diff(a[:,10:].ravel())<0)
            or np.any(a[:,15]<=a[:,14]) or np.any(a[:,7]<0) or np.any(a[:,7]>3)):
        raise ValueError("Broken host, GPU, fence or swap-chain sequence")
    t=slice(c["warm"],c["warm"]+n)
    hz=c["qpc_hz"]
    cpu=a[t,:7].astype(float)*1000/hz
    gpu=(a[:,10:]-g0)*1000./ghz+q0*1000/hz
    g=gpu[t]
    drift=(q1-q0)*1000/hz-(g1-g0)*1000/ghz
    compact=a[:,[0,1,2,3,5,6,7,8]]
    event=event_metrics(dict(c,frames=n),compact,gpu[:,-1] if abs(drift)<1 else None)
    start,end=cpu[0,0],cpu[-1,-1]
    thermals=[s["values"]["thermal_zone_max_celsius"] for s in c["samples"] if s["values"].get("thermal_zone_max_celsius") is not None]
    samples=[s["values"] for s in c["samples"] if start<=s["monotonic_ns"]/1e6<end]
    return dict(row,**event,warm=c["warm"],tail=c["tail"],window_ms=end-start,submitted_hz=n*1000/(end-start),
                interval_return=pacing(cpu[:,6]),previous_inflight=stats(a[t,7]),
                admission_ms=stats(cpu[:,1]-cpu[:,0]),engine_setup_ms=stats(cpu[:,2]-cpu[:,1]),
                scene_host_including_wait_ms=stats(cpu[:,3]-cpu[:,2]),
                compose_record_ms=stats(cpu[:,5]-cpu[:,4]),present_ms=stats(cpu[:,6]-cpu[:,5]),
                gpu_span_ms=stats(g[:,5]-g[:,0]),scene_ms=stats(g[:,3]-g[:,0]),
                depth_to_color_ms=stats(g[:,2]-g[:,1]),color_to_resolve_ms=stats(g[:,4]-g[:,2]),
                post_ui_gap_ms=stats(g[:,4]-g[:,3]),composite_ms=stats(g[:,5]-g[:,4]),
                ps_invocations=stats(a[t,9]) if np.all(a[t,9]>0) else None,
                drift_ms=drift,flags=flags,working_set_mib=mem/1048576,process_cpu_ms=cost/10000/n,
                resizes=resizes,focus_lost=lost,focus_restored=restored,
                thermal_coverage=c["coverage"],session_acpi_max_c=max(thermals,default=None),
                sampled_decode_pct=stats(s["busiest_instance_percent"]["gpu_videodecode"] for s in samples
                                         if s["busiest_instance_percent"].get("gpu_videodecode") is not None),
                sampled_cpu_core_avg_c=stats(s["core_average_c"] for s in samples
                                              if s.get("core_average_c") is not None),
                sampled_system_cpu_pct=stats(s["system_cpu_utilization_percent"] for s in samples
                                             if s.get("system_cpu_utilization_percent") is not None),
                gpu_3d_pct=stats(s["busiest_instance_percent"]["gpu_3d"] for s in samples
                                 if s["busiest_instance_percent"].get("gpu_3d") is not None))


def valid_ids(ids,lifecycle,warm):
    # ResizeBuffers may reset the presentation counter during excluded warm-up.
    start=warm if lifecycle else 0
    return ids[start]>0 and (lifecycle or ids[0]==1) and np.all(np.diff(ids[start:])==1)


def rgb(folder,i):
    raw=np.memmap(folder/"frames.bin",mode="r",dtype="<u4",shape=(4,1080,1920))[i]
    # The stock float3 PS leaves alpha unspecified. DXGI ignores it.
    channels=[((raw>>shift)&1023).astype(np.uint16) for shift in (0,10,20)]
    return np.stack(channels,axis=2)


def as8(x):
    return ((x*255.0/1023).round()).astype(np.uint8)


def assess(ref,other):
    prev=None
    rows=[]
    for i in range(4):
        a,b=rgb(ref,i),rgb(other,i)
        if np.ptp(a)<20 or np.ptp(b)<20:
            raise ValueError("Blank frame")
        x,y=as8(a),as8(b)
        metrics,prev=quality(x,y,prev if i in (1,2) else None)
        metrics["changed_rgb10_pixels"]=int(np.count_nonzero(np.any(a!=b,axis=2)))
        ink=np.all(a[10:34,12:240]==1023,axis=2)
        metrics["white_title_pixels"]=int(ink.sum())
        metrics["lost_white_title_pixels"]=int(np.sum(ink & ~np.all(b[10:34,12:240]==1023,axis=2)))
        metrics["mae8"]=cv2.norm(x,y,cv2.NORM_L1)/x.size
        metrics["psnr_db"]=cv2.PSNR(x,y) if np.any(x!=y) else None
        rows.append(metrics)
    return rows


def compatible(c,r):
    return (c["complete"] and r["complete"] and r["mode"]==0 and not c["life"] and not r["life"]
            and all(c.get(k)==r.get(k) for k in ("limit","sync","count","level","shadow","display","warm","tail")))


def report(root,reference=None):
    folders=[p.parent for p in sorted(root.glob("*/raw.json"))]
    if not folders:
        raise ValueError("No evidence")
    cases=[summary(p) for p in folders]
    refs={c["level"]:p for p,c in zip(folders,cases) if c["mode"]==0 and c["complete"]}
    if reference:
        c=load(reference)
        if not c["complete"] or c["mode"]!=0:
            raise ValueError("Missing native reference")
        refs[c["level"]]=reference
    for p,c in zip(folders,cases):
        ref=refs.get(c["level"])
        if not ref or not c["complete"] or c["mode"]==0 or c["life"]:
            continue
        r=load(ref)
        if not compatible(load(p),r):
            continue
        c["reference"]=ref.parent.name+"/"+ref.name
        c["quality"]=assess(ref,p)
    dest=ROOT/"results"/root.name
    dest.mkdir()
    (dest/"summary.json").write_text(json.dumps(dict(valar=REV,output=[1920,1080],cases=cases),
                                                   allow_nan=False,indent=2)+"\n")


if __name__=="__main__":
    report(*map(Path,sys.argv[1:]))
