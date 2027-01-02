"""Validate and replay aligned streams without invoking the renderer."""
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from capture81 import ARMS, COUNT, TRACKS, ROOT, host, planes, size

cv2.setNumThreads(3)


def quantiles(x):
    x=np.asarray(x)
    return dict(n=x.size, mean=float(x.mean()), **dict(zip(("p50","p95","p99"),np.percentile(x,[50,95,99]).tolist())))


def save(path, data):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("x") as f:
        json.dump(data,f,allow_nan=False,indent=2)


def output(root):
    if not root.name.startswith("phase81a_") or not root.is_dir():
        raise ValueError("Expected an existing phase81a_<timestamp> folder")
    return ROOT/"results"/root.name


def unpack_motion(v):
    # Inverse of PixelPacking_Velocity.hlsli, including sign bits and half scales.
    def part(x, bits, shift, scale):
        m=(1<<bits)-1
        h=((x&m)<<shift)|(((x>>bits)&1)<<15)
        return h.astype(np.uint16).view(np.float16).astype(np.float32)*scale
    return np.stack([part(v,9,4,32768.),part(v>>10,9,4,32768.),part(v>>20,11,2,128.)],axis=-1)


def decode_hdr(p):
    return np.stack([(((p>>s)&mask)<<l).astype(np.uint16).view(np.float16).astype(np.float32)
                     for s,mask,l in [(0,2047,4),(11,2047,4),(22,1023,5)]],axis=2)


def sdr(p):
    linear=decode_hdr(p).clip(0,1)
    return np.where(linear<=0.0031308,12.92*linear,1.055*linear**(1/2.4)-0.055)*255


def display(x):
    return np.stack([(((x>>i)&1023)*255+511)//1023 for i in (0,10,20)],axis=-1).astype(np.uint8)


class Clip:
    def __init__(self,root,arm):
        folder=root/arm
        case=json.loads((folder/"raw.json").read_text())
        if (not case["complete"] or case["arm"]!=arm or case["exit_code"] or
            (case["width"],case["mode"])!=ARMS[arm] or
            tuple(case[k] for k in ("warm","count","tail","level","shadow","sync","limit"))!=(32,64,64,2,4096,0,0)):
            raise ValueError("Invalid arm metadata")
        self.meta=np.loadtxt(folder/"metadata.txt")
        validate_meta(self.meta,size(arm))
        self.vp=self.meta[:,38:54].reshape(-1,4,4)
        self.jitter=self.meta[:,3:5].astype(np.float32)
        self.cut=self.meta[:,2].astype(bool)
        path=folder/"planes.bin"
        if path.stat().st_size!=COUNT*size(arm):
            raise ValueError("Partial readback")
        with path.open("rb") as f:
            self.sha=hashlib.file_digest(f,"sha256").hexdigest()
        if self.sha!=case["sha256"]:
            raise ValueError("Payload changed")
        data=np.memmap(path,mode="r",dtype=np.uint8)
        offset=0
        self.plane={}
        for name,w,h,b in planes(arm):
            pitch=(w*b+255)//256*256
            self.plane[name]=np.ndarray((COUNT,h,w),dtype="<u"+str(b),buffer=data,
                                        offset=offset,strides=(size(arm),pitch,b))
            offset+=pitch*h
        self.case=case

    def depth(self,i):
        return self.plane["z"][i].astype(np.float32)/65535

    def mv(self,i):
        return unpack_motion(self.plane["mv"][i])

    def rgb(self,i):
        return display(self.plane["display"][i])


def validate_meta(rows, stride):
    ids=np.arange(COUNT)
    if (rows.shape!=(COUNT,71) or not np.isfinite(rows).all() or not np.array_equal(rows[:,0],ids)
            or not np.array_equal(rows[:,1],ids+96) or not np.array_equal(rows[:,2],(ids%8==0)|(ids==60))
            or not (rows[:,-1]==stride).all() or not (rows[:,5]==2).all()
            or not ((rows[:,3:5]>=0)&(rows[:,3:5]<1)).all()):
        raise ValueError("Broken identity, cut, jitter, exposure or stride")
    if len(np.unique(rows[:8,3:5],axis=0))!=8 or not np.array_equal(rows[8:,3:5],rows[:-8,3:5]):
        raise ValueError("Jitter cycle")
    view,proj,vp=(rows[:,n:n+16].reshape(-1,4,4) for n in (6,22,38))
    if not np.allclose(view@proj,vp,atol=1e-4):
        raise ValueError("Camera convention")


def dataset(root):
    clips={k:Clip(root,k) for k in ARMS}
    low=clips["low"]
    for k,c in clips.items():
        if not np.array_equal(c.meta[:,:-1],low.meta[:,:-1]) or c.case["display"]!=low.case["display"]:
            raise ValueError(f"Unmatched camera or display {k}")
        if k in ("easu","single"):
            for name in ("pre","z","mv"):
                if any(not np.array_equal(x,y) for x,y in zip(c.plane[name],low.plane[name])):
                    raise ValueError(f"Unmatched {name} for {k}")
    return clips


def project(x,y,z,m,w,h):
    # Row-vector matrices as recorded by MiniEngine. Reverse-Z, near 1, far 10000.
    a=(2*(x+0.5)/w-1)*z
    b=(1-2*(y+0.5)/h)*z
    c=(1-z)/9999
    def dot(k):
        return a*m[0,k]+b*m[1,k]+c*m[2,k]+z*m[3,k]
    d=dot(3)
    return (dot(0)/d+1)*w/2-0.5, (1-dot(1)/d)*h/2-0.5, d


def warp(a,x,y,method=cv2.INTER_LINEAR):
    return cv2.remap(a,x.astype(np.float32,copy=False),y.astype(np.float32,copy=False),
                     method,borderMode=cv2.BORDER_REPLICATE)


def visible(x,y,z,prior):
    h,w=prior.shape
    in_view=(x>=0)&(y>=0)&(x<w-1)&(y<h-1)&np.isfinite(z)&(z>0)&(z<=1.0001)
    ok=np.abs(warp(prior,x,y,cv2.INTER_NEAREST)-z)<=np.maximum(0.0003,0.018*z)
    return in_view&ok, in_view&~ok


def alignment(c):
    # Independent ray transfer derived from consecutive camera matrices, not the captured motion constants.
    y,x=np.mgrid[4:720:9,5:1280:9].astype(np.float32)
    rows=[]
    for i in range(1,COUNT):
        if c.cut[i]:
            continue
        z=c.depth(i)[4::9,5::9]
        mv=c.mv(i)[4::9,5::9]
        if not np.isfinite(mv).all() or z.min()<=0:
            raise ValueError("Invalid motion/depth")
        m=np.linalg.inv(c.vp[i])@c.vp[i-1]
        u,v,d=project(x,y,z,m,1280,720)
        pred=np.stack((u-x,v-y,d-z),axis=2)
        valid=(np.abs(pred[:,:,:2])<250).all(axis=2)
        err=np.abs(pred-mv)[valid]
        if valid.mean()<.7 or np.percentile(err[:,:2],99)>1.6 or np.percentile(err[:,2],99)>.00025:
            raise ValueError(f"Bad vectors {i} {np.percentile(err,99,axis=0)}")
        dx,dy=c.jitter[i-1]-c.jitter[i]
        prior=c.depth(i-1)
        def loss(px,py):
            inside=(px>=0)&(py>=0)&(px<1279)&(py<719)&valid
            return float(np.mean(np.minimum(np.abs(warp(prior,px,py)-d)[inside],.01)))
        rows.append([i,float(np.median(err[:,:2])),float(np.percentile(err[:,:2],99)),
                     float(np.percentile(err[:,2],99)),loss(u+dx,v+dy),loss(u,v),loss(u-dx,v-dy),
                     loss(x-mv[:,:,0]+dx,y-mv[:,:,1]+dy),float(valid.mean())])
    metrics={k:quantiles(x) for k,x in zip(("xy_median_px","xy_p99_px","z_p99","depth_aligned",
            "depth_no_jitter","depth_flipped_jitter","depth_reversed_motion","in_pack_range"),np.array(rows).T[1:])}
    if any(metrics["depth_aligned"]["mean"]>=metrics[k]["mean"] for k in
           ("depth_no_jitter","depth_flipped_jitter","depth_reversed_motion")):
        raise ValueError("Depth negative controls failed")
    return metrics


def evidence(root, key, clip):
    from reduce80c import summary
    s=summary(root/key)
    with (root/key/"ticks.txt").open() as f:
        hz,g0,q0,*_=map(int,f.readline().split())
        ticks=np.loadtxt(f,dtype=np.int64)[32:96]
    gpu=(ticks[:,10:]-g0)*1000./hz
    qpc=(ticks[:,:7]-q0)*1000./clip.case["qpc_hz"]
    return dict(sha256=clip.sha, size_bytes=COUNT*size(key), planes=planes(key),
                **{k:s[k] for k in ("submitted","unknown","positive","thermal_coverage","session_acpi_max_c",
                                     "sampled_cpu_core_avg_c","drift_ms","gpu_span_ms","composite_ms","working_set_mib")},
                velocity_to_scene_end_ms=quantiles(gpu[:,3]-gpu[:,2]),
                velocity_to_composite_ms=quantiles(gpu[:,4]-gpu[:,2]),
                velocity_to_cpu_before_post_ms=quantiles(qpc[:,3]-gpu[:,2]) if abs(s["drift_ms"])<1 else None,
                velocity_to_cpu_before_composite_ms=quantiles(qpc[:,4]-gpu[:,2]) if abs(s["drift_ms"])<1 else None)


def validate(root,clips):
    report=dict(dataset=root.name, upstream=host.REV, trajectories=TRACKS,
                matched_pre_depth_velocity_720=COUNT, cuts=np.where(clips["low"].cut)[0].tolist(),
                replay_hz=60, jitter=clips["low"].jitter[:8].tolist(), motion=alignment(clips["low"]),
                controls={k:evidence(root,k,c) for k,c in clips.items()})
    print(report["motion"],flush=True)
    for k,x in report["controls"].items():
        print(k,x["thermal_coverage"],x["session_acpi_max_c"],x["velocity_to_composite_ms"]["p50"],flush=True)
    return report


def verify(root):
    clips=dataset(root)
    report=validate(root,clips)
    save(output(root)/"manifest.json",report)
    save_camera(root,clips["low"].meta)


def save_camera(root,rows):
    # All five arms have identical metadata except for the final byte stride.
    with (output(root)/"camera.csv").open("x") as f:
        columns=["sample","frame","cut","jx","jy","exposure"]
        columns.extend(f"{name}{i}" for name in ("view","proj","vp","reproject") for i in range(16))
        np.savetxt(f,rows[:,:-1],delimiter=",",fmt="%.10g",comments="",header=",".join(columns))


def regions(ref,state):
    from temporal81 import gray
    y=gray(ref)
    contrast=cv2.absdiff(y,cv2.blur(y,(5,5)))
    edges=cv2.Canny(y,50,110)>0
    thin=(cv2.morphologyEx(y,cv2.MORPH_TOPHAT,np.ones((3,3),np.uint8))>18)
    masks=dict(edges=edges,thin_bright=thin,texture=contrast>13,highlight=(y>218),
               shadow=(y<45),static=state["speed"]<.1,moving=state["speed"]>1,
               disocclusion=state["disocc"])
    if state["flow"] is None:
        masks.pop("static")
    return {k:v[48:].astype(np.uint8) for k,v in masks.items() if v[48:].any()}


def metrics(ref,img,state,masks,last):
    from reduce80c import quality
    from temporal81 import gray
    a,b=ref[48:],img[48:]
    q,err=quality(a,b,None if last is None else last[48:])
    q["rgb_mae"]=cv2.norm(a,b,cv2.NORM_L1)/a.size
    q["psnr_db"]=cv2.PSNR(a,b) if q["max_rgb"] else None
    q["y_mae"]=cv2.norm(err,cv2.NORM_L1)/err.size
    abs_error=cv2.convertScaleAbs(err)
    for k,m in masks.items():
        q[k+"_mae"]=cv2.mean(abs_error,mask=m)[0]
    q["detail_energy_ratio"]=cv2.norm(cv2.Laplacian(gray(b),cv2.CV_16S))/max(1,cv2.norm(cv2.Laplacian(gray(a),cv2.CV_16S)))
    if last is not None:
        warped=warp(last,*state["flow"])[48:]
        valid=state["warped"][0][1][48:].astype(np.uint8)
        if valid.any():
            q["mc_flicker_mae"]=cv2.mean(cv2.absdiff(err,warped),mask=valid)[0]
        if "disocclusion" in masks:
            ghost=(abs_error>20).astype(np.uint8)
            q["reveal_error_gt20_fraction"]=cv2.mean(ghost,mask=masks["disocclusion"])[0]
    prev=np.zeros((1080,1920),np.int16)
    prev[48:]=err
    return q,prev


def summarize(rows):
    out={}
    for name in rows[0]:
        data=[f[name] for f in rows]
        out[name]={k:round(float(np.mean(vs)),7) for k in sorted(set().union(*data))
                   if (vs:=[r[k] for r in data if r.get(k) is not None])}
    base=out["low"]["ssim"]
    gap=out["high"]["ssim"]-base
    for row in out.values():
        row["recovery_pct"]=round(100*(row["ssim"]-base)/gap,4) if gap else None
    return out


def write_diagnostics(folder,i,state,images,mv):
    from temporal81 import gray
    if i not in (30,37,38,44,53):
        return
    # Fixed coordinates, adjacent samples for the lateral movement.
    x,y={30:(480,520),37:(860,460),38:(860,460),44:(1200,410),53:(620,530)}[i]
    crop=np.hstack([images[k][y:y+144,x:x+192] for k in ("native","high","low","easu","temporal","oracle4")])
    if not cv2.imwrite(str(folder/f"crop{i}.png"),crop[:,:,::-1]):
        raise OSError("crop write")
    if i!=44:
        return
    mag,angle=cv2.cartToPolar(mv[:,:,0],mv[:,:,1],angleInDegrees=True)
    hue=cv2.merge([angle/2,np.full_like(mag,255),np.minimum(255,mag*2)]).astype(np.uint8)
    def small(a):
        if a.ndim==2:
            a=cv2.cvtColor(np.clip(a,0,255).astype(np.uint8),cv2.COLOR_GRAY2RGB)
        return cv2.resize(a,(384,216),interpolation=cv2.INTER_AREA)
    old=state["warped"][0][0]
    views=[cv2.cvtColor(hue,cv2.COLOR_HSV2RGB),state["depth"]*900,old,
           cv2.absdiff(gray(old),gray(state["current"])).astype(float)*4,
           state["confidence"]*255,state["disocc"]*255,
           cv2.absdiff(gray(images["native"]),gray(images["temporal"])).astype(float)*4,images["native"]]
    chart=np.vstack([np.hstack(list(map(small,views[j:j+4]))) for j in (0,4)])
    if not cv2.imwrite(str(folder/"diagnostics.png"),chart[:,:,::-1]):
        raise OSError("chart write")


def evaluate(root):
    from temporal81 import Replay,oracle
    clips=dataset(root)
    folder=output(root)
    if (folder/"quality.json").exists():
        raise FileExistsError("Preserve previous evaluation")
    report=validate(root,clips)
    recorded=json.loads((folder/"manifest.json").read_text())
    if any(x["sha256"]!=recorded["controls"][k]["sha256"] for k,x in report["controls"].items()):
        raise ValueError("Different dataset")
    replay=Replay(clips["single"])
    rows=[]
    previous={}
    title=[]
    region_counts=[]
    for i in range(COUNT):
        images={k:clips[k].rgb(i) for k in ("native","low","high","easu")}
        truth=images["native"]
        ink=(truth[10:34,12:240]==255).all(axis=2)
        title.append([int(ink.sum()),sum(int(np.any(img[10:34,12:240][ink]!=255,axis=1).sum()) for img in images.values())])
        if clips["low"].cut[i]:
            previous.clear()
        state=replay.next(i)
        images.update(current=state["current"],temporal=state["temporal"])
        # Exclude HUD before grid fitting too.
        clean=images["low"].copy()
        clean[:48]=state["current"][:48]
        target=truth.copy()
        target[:48]=clean[:48]
        images.update(oracle(state,clean,target))
        masks=regions(truth,state)
        region_counts.append({k:int(v.sum()) for k,v in masks.items()})
        row={}
        for k,img in images.items():
            row[k],previous[k]=metrics(truth,img,state,masks,previous.get(k))
        rows.append(row)
        write_diagnostics(folder,i,state,images,clips["low"].mv(i))
        if i%8==7:
            scores=summarize(rows[-8:])
            print(i,TRACKS[i//8],{k:round(v["ssim"],5) for k,v in scores.items()},flush=True)
            save(root/(TRACKS[i//8]+".json"),rows[-8:])
    report=dict(dataset=root.name, hud_min_white_pixels=min(x[0] for x in title),
                lost_white_pixels=sum(x[1] for x in title),region_pixels={k:sum(x.get(k,0) for x in region_counts)
                for k in sorted(set().union(*region_counts))},
                test=summarize(rows[24:]),all_frames=summarize(rows),
                tracks={name:summarize(rows[i*8:i*8+8]) for i,name in enumerate(TRACKS)})
    save(folder/"quality.json",report)
