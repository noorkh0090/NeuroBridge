"""Offline, strict timeline audit. No hardware, no synthetic fill for missing events."""
from pathlib import Path
from hashlib import sha256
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
    meta,x=read(folder/"early.txt")
    arm,tier,tile,rates=meta[:4]
    rate=c.get("rate",0)
    if (rate!={"fullrate":1,"coarse":5,"half":4,"mixed":6}.get(c["arm"],0) or meta[4:] not in ([],[rate])
            or (rate and (tier!=2 or tile!=8 or len(meta)!=5
            or not c.get("fused") or rate not in (1,4,5,6)))):
        raise ValueError("Unverified shading rate")
    clock,t=read(folder/"ticks.txt")
    ghz,g0,q0,g1,q1=clock[:5]
    hz=c["qpc_hz"]
    n=c["count"]
    total=n+c["warm"]+c["tail"]
    fused=c.get("fused",False)
    if (x.shape not in ((total,27),(total,28)) or t.shape!=(total,16) or not 0<=arm<len(ARMS) or ARMS[arm]!=c["arm"]
            or not np.array_equal(x[:,0],np.arange(1,total+1))
            or np.any(np.diff(x[:,1])<0) or np.any((x[:,2]<0)|(x[:,2]>2))
            or np.any((x[:,16]!=0)&(x[:,16]!=x[:,0]))
            or np.any((x[:,17]!=0)&(x[:,17]!=x[:,16]))
            or np.any((x[:,16]>0)&(x[:,2]==0))
            or np.any((x[:,17]>0)&(arm not in (5,6)))):
        raise ValueError("Invalid frame, generation, slot or result identity")
    ordered(np.column_stack([t[:,10],x[:,18],t[:,11],x[:,19:23],t[:,12],
                             x[:,23],t[:,13],x[:,24:27],t[:,14:]]))
    ordered(np.column_stack([t[:,2],x[:,11:14],t[:,3],x[:,14],t[:,4],x[:,15],t[:,5]]))
    if 1<=arm<=5:
        ordered(np.column_stack([t[:,2],x[:,3:5],x[:,12 if fused else 11]]))
    active=x[:,2]>0
    for k in (1,2):
        frames=x[x[:,2]==k]
        if len(frames)>1:
            last=frames[:-1]
            if x.shape[1]==28 and np.any(last[:,0]>frames[1:,27]):
                raise ValueError("Live graphics owner on slot reuse")
            if np.any(last[:,10]>frames[1:,3]):
                raise ValueError("Unretired slot")
    if 3<=arm<=5:
        if np.any(x[active][:,[5,6,10]]<=0):
            raise ValueError("Missing fence or terminal")
        ordered(x[active][:,[4,5,12 if fused else 11]])
        ordered(x[active][:,[4,6,10]])
        ordered(x[x[:,16]>0][:,[10,15]])
    issued=x[:,7]>0
    if arm in (4,5):
        ordered(x[issued][:,[6,7,8,10]])
        ordered(x[issued][:,[7,9,10]])
        if (np.any((x[:,16]>0)&~issued) or np.any(issued&~active)
                or np.any(issued&(x[:,9]<=0))
                or (arm==5 and not np.array_equal(x[:,16],x[:,17]))):
            raise ValueError("Missing or shadow result")
    elif np.any(issued):
        raise ValueError("Unexpected inference")
    # The two clocks have independent epochs. Reject cross-domain
    # comparisons on drift. Compare only same-clock quantities otherwise.
    drift=(q1-q0)*1000/hz-(g1-g0)*1000/ghz
    window=slice(c["warm"],c["warm"]+n)
    a=x[window]
    b=t[window]
    gpu=a[:,18:27]
    slot=a[:,2]>0
    wake=a[:,6]>0
    requests=a[:,7]>0
    def delta(end,begin,mask=slice(None)):
        return stats((end-begin)[mask]*1000./ghz)
    def cpu(i,j,mask=slice(None)):
        return stats((a[:,i]-a[:,j])[mask]*1000./hz)
    passes=dict(depth=delta(b[:,11],gpu[:,0]),pack_region=delta(gpu[:,1],b[:,11],slot),
                split_gap=delta(gpu[:,2],gpu[:,1]),ssao=delta(gpu[:,3],gpu[:,2]),
                shadow=delta(gpu[:,4],gpu[:,3]),color_velocity=delta(b[:,12],gpu[:,4]),
                temporal=delta(gpu[:,5],b[:,12]),particles_dof=delta(b[:,13],gpu[:,5]),
                post=delta(gpu[:,7],gpu[:,6]),ui_gap=delta(gpu[:,8],gpu[:,7]))
    if fused:
        del passes["ssao"],passes["pack_region"]
        passes["ssao_with_features"]=delta(gpu[:,1],b[:,11])
    host=dict(flush=cpu(4,3,a[:,3]>0),publish=cpu(5,4,wake),flush_to_worker=cpu(6,4,wake),
              worker_to_ao=cpu(11,6,wake),worker_to_shading=cpu(12,6,wake),
              worker_to_dof=cpu(13,6,wake),worker_to_post=cpu(14,6,wake),
              worker_to_scaler=cpu(15,6,wake))
    shown=positive_ids(c,t)
    selected=set(a[:,17])-{0}
    result=dict(rate=rate,fused=fused,retirement_trace=x.shape[1]==28,vrs_tier=tier,tile_size=tile,additional_rates=bool(rates),
                gpu_pass_ms=passes,host_ms=host,packed=int(slot.sum()),
                woke=int(wake.sum()),hits=int(np.count_nonzero(a[:,16])),
                consumed=len(selected),positive_consumed=len(selected & shown),
                generation_changes=int(np.count_nonzero(np.diff(x[:,1]))))
    values=[s["values"] for s in c.get("samples",[]) if
            b[0,0]/hz<=s["monotonic_ns"]/1e9<b[-1,6]/hz]
    result["sampled_pdh_watts"]=stats(v["package_power_watts"] for v in values
                                      if v.get("package_power_watts") is not None)
    result["sampled_engines_pct"]={
        key:stats(v["busiest_instance_percent"][key] for v in values
                  if v["busiest_instance_percent"].get(key) is not None)
        for key in ("renderer_gpu","renderer_npu")}
    if arm in (4,5):
        name,device,ms=(folder/"device.txt").read_text().splitlines()
        if device.split(".")[0]!="NPU" or not name:
            raise ValueError("Unexpected execution device")
        result.update(device=name,execution=device,compile_ms=float(ms),
                      requests=int(requests.sum()),unused=int(requests.sum())-len(selected),
                      skipped_before_submit=int((slot&~requests).sum()),
                      deadline_misses=int((requests&(a[:,16]==0)).sum()),
                      fallback=n-len(selected) if arm==5 else None)
        host.update(start_async=cpu(8,7,requests),request_to_callback=cpu(9,7,requests),
                    callback_to_terminal=cpu(10,9,requests),wake_to_submit=cpu(7,6,requests),
                    request_to_terminal=cpu(10,7,requests),slack=cpu(15,10,requests))
    if abs(drift)<1:
        pack_end=(gpu[:,1]-g0)*1000./ghz
        host["pack_end_to_wake"]=stats(((a[:,6]-q0)*1000./hz-pack_end)[wake])
        host["pack_end_to_scaler"]=stats(((a[:,15]-q0)*1000./hz-pack_end)[slot])
        if np.any(requests):
            # Conservative request envelope after start_async returned and before
            # callback. Clock calibration does not resolve device-internal scheduling.
            start=(a[:,8]-q0)*1000./hz
            end=(a[:,9]-q0)*1000./hz
            gpu_start=(gpu[:,2]-g0)*1000./ghz
            gpu_end=(b[:,13]-g0)*1000./ghz
            both=np.maximum(0,np.minimum(end,gpu_end)-np.maximum(start,gpu_start))
            result["request_scene_intersection_ms"]=stats(both[requests])
            # Check actual GPU progress inside the request, with a drift margin.
            marks=(gpu[:,3:6]-g0)*1000./ghz
            crossed=(marks>start[:,None]+abs(drift))&(marks<end[:,None]-abs(drift))
            result["gpu_boundary_inside_request"]=int(np.sum(crossed.any(axis=1)&requests))
            result["shading_recorded_before_terminal"]=int(np.sum(requests&(a[:,12]<a[:,10])))
            result["dof_recorded_before_terminal"]=int(np.sum(requests&(a[:,13]<a[:,10])))
            result["post_recorded_before_terminal"]=int(np.sum(requests&(a[:,14]<a[:,10])))
            result["enclosed_requests"]=int(np.sum(requests&(start>=gpu_start)&(end<=gpu_end)&(end>start)))
            host["pack_end_to_submit"]=stats(((a[:,7]-q0)*1000./hz-pack_end)[requests])
    return result


def snapshots(folder,c):
    from fit80d import tiles,check_tile
    model_file=Path(__file__).with_name("gain.json")
    model=json.loads(model_file.read_text())
    _,t=read(folder/"early.txt")
    records=[]
    for (x,y),offset in zip(tiles(folder),(0,1,2,20)):
        row=t[c["count"]+c["warm"]+offset]
        if (bool(row[17])!=(y is not None)
                or bool(row[2] and c["arm"]!="gpu")!=(x is not None)):
            raise ValueError("Diagnostic tensor ownership mismatch")
        records.append(dict(frame=int(row[0]),consumer_id=int(row[17]),
                         input_sha256=sha256(x.tobytes()).hexdigest() if x is not None else None,
                         map_sha256=sha256(y.tobytes()).hexdigest() if y is not None else None,
                         max_abs_vs_numpy=check_tile(x,y,model) if x is not None and y is not None else None))
    return dict(model_sha256=sha256(model_file.read_bytes().replace(b"\\r\\n",b"\\n")).hexdigest(),
                excluded_snapshots=records)


def case_result(folder):
    c=prev.load(folder)
    if c.get("valar")!=REV:
        raise ValueError("Unexpected source")
    row=dict(prev.summary(folder),arm=c["arm"])
    if not c["complete"]:
        failure=c.get("failure") or {}
        row.update(failed_acpi_zone_c=failure.get("thermal_zone_max_celsius"),
                   cpu_core_avg_c=failure.get("core_average_c"),cpu_package_c=failure.get("cpu_package_c"),
                   raw_present_events=len(c.get("events",[])))
    elif c["arm"]!="original":
        row.update(timeline(folder,c))
        if (folder/"tiles.bin").is_file():
            row.update(snapshots(folder,c))
    return row


def rate_quality(reference,folder):
    # Use the Phase 65 full-rate luma and temporal screens, with VALAR's own HUD.
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"phase65"))
    from suite65 import quality
    history=None
    rows=[]
    for i in range(4):
        a,b=(prev.rgb(p,i) for p in (reference,folder))
        metrics,history=quality(prev.as8(a),prev.as8(b),history if i in (1,2) else None)
        hud=np.all(a[10:34,12:240]==1023,axis=2)
        lost=int(np.sum(hud & ~np.all(b[10:34,12:240]==1023,axis=2)))
        rows.append(dict(ssim=metrics["ssim"],edge_mae=metrics["edge_mae"],
                         temporal_mae=metrics.get("temporal_mae"),white_title=int(hud.sum()),
                         lost_title=lost,psnr_db=float(10*np.log10(255**2/metrics["mse"]))
                         if metrics["mse"] else None))
    return rows


def rate_screen(metrics):
    # A short sample screen, never a general quality guarantee.
    return len(metrics)==4 and all(
        m["white_title"]>0 and m["lost_title"]==0 and m["ssim"]>=.99 and
        (m["psnr_db"] is None or m["psnr_db"]>=40) and
        m["edge_mae"] is not None and m["edge_mae"]<=2 and
        (i not in (1,2) or (m["temporal_mae"] is not None and m["temporal_mae"]<=1))
        for i,m in enumerate(metrics))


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
    gpu=next((p for p,r in zip(paths,rows) if r["arm"]=="gpu" and r["complete"]),None)
    for path,row in zip(paths,rows):
        if not row["complete"]:
            continue
        if native and path!=native and row["stage"]!="fit":
            a,b=prev.load(path),prev.load(native)
            # Only the suffix after all four captures differs between 80C and D.
            if not prev.compatible(dict(a,tail=b["tail"]),b):
                raise ValueError("Unmatched reference")
            row["native_reference"]=native.parent.name+"/"+native.name
            row["quality"]=prev.assess(native,path)
        if control and control!=path and row["width"]==1280:
            row["changed_vs_host720"]=[m["changed_rgb10_pixels"] for m in prev.assess(control,path)]
            if row.get("rate"):
                row["rate_quality"]=rate_quality(control,path)
        if gpu and row["arm"]=="hybrid":
            comparison=prev.assess(gpu,path)
            used=[s["consumer_id"]>0 for s in row["excluded_snapshots"]]
            row["learned_gpu_reference"]=[r if active else None for r,active in zip(comparison,used)]
    if rows[0]["stage"] in ("rates","rates-ba"):
        baseline=next((r for r in rows if r["arm"]=="fullrate" and r["complete"]),None)
        for row in rows:
            if not row.get("rate"):
                continue
            row["exact_control"]=bool(baseline and baseline.get("changed_vs_host720")==[0]*4)
            row["passes_sample_screen"]=row["exact_control"] and rate_screen(row.get("rate_quality",[]))
            if baseline and baseline["ps_invocations"] and row["ps_invocations"]:
                row["ps_reduction_pct_vs_fullrate"]=100*(1-row["ps_invocations"]["mean"]/
                                                         baseline["ps_invocations"]["mean"])
    out=ROOT/"results"/folder.name
    out.mkdir()
    (out/"summary.json").write_text(json.dumps(dict(valar=REV,output=[1920,1080],cases=rows),
                                              allow_nan=False,indent=2)+"\n")


if __name__=="__main__":
    publish(*map(Path,sys.argv[1:]))
