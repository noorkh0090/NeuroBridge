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
