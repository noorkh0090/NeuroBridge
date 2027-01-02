"""Offline, causal pre-DoF replay. Only oracle() and the scoring helpers see native data."""
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter_ns
import json
import sys
import cv2
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/"phase81a"))
import replay81 as data
from temporal81 import Replay,byte,gray,reset

FULL=(1920,1080)
GRID=(320,180)
SOURCE=ROOT/"build/phase81a_20270102T130115.416141Z"


def hdr(plane):
    # Fixed exposure and a common bounded analysis curve, independent of post FX.
    x=data.decode_hdr(plane)*2
    if not np.isfinite(x).all():
        raise ValueError("Invalid HDR input")
    return np.sqrt(x/(1+x))*255


def resize(x,size=FULL,mode=cv2.INTER_CUBIC):
    return cv2.resize(x,size,interpolation=mode)


def band(y):
    return y-cv2.GaussianBlur(y,(5,5),1.1)


def apply(base,delta):
    return byte(base+np.clip(delta,-24,24)[:,:,None])


def oracle(base,bases,truth,grid):
    """Greedy signed, local least squares on attainable basis vectors, no RGB target copy."""
    y=gray(base).astype(np.float32)
    goal=gray(truth).astype(np.float32)-y
    correction=np.zeros_like(y)
    for basis in bases:
        def down(x):
            return resize(x,grid,cv2.INTER_AREA)
        coef=down((goal-correction)*basis)/(down(basis*basis)+1.)
        correction+=basis*resize(np.clip(coef,-1,1),FULL,cv2.INTER_NEAREST)
        yield apply(base,correction)


def same_history(old,key,frame,cut):
    return old is not None and not cut and old[0]==key and 1<=frame-old[1]<=2


class Features:
    """Keep at most two source-frame signed bands. Never cache a final output."""
    def __init__(self):
        self.slots=[]

    def step(self,i,clip,state,replay,generation=1,coefficients=None):
        key=generation,clip.plane["pre"].shape[1:]
        if not self.slots or reset(self.slots[0][1],i,self.slots[0][0],key,clip.cut[i]):
            self.slots.clear()
        motion=clip.mv(i)
        if not np.isfinite(motion).all():
            self.slots.clear()
            raise ValueError("Invalid velocity")
        y=gray(state["current"]).astype(np.float32)
        start=perf_counter_ns()
        # 4 subcells per 6x6 output tile. Pack one prior luma band, not an RGB image.
        detail=resize(band(y),(640,360),cv2.INTER_AREA) if coefficients is None else coefficients
        features=detail.astype(np.float16)
        encoded=perf_counter_ns()
        prev=[np.zeros_like(y),np.zeros_like(y)]
        masks=[np.zeros_like(y,dtype=bool),np.zeros_like(y,dtype=bool)]
        if state["flow"] is not None and self.slots:
            qx,qy=state["flow"]
            mx,my,_=cv2.split(data.warp(motion,replay.x+clip.jitter[i,0],
                                         replay.y+clip.jitter[i,1],cv2.INTER_NEAREST))
            # Compare packed motion with independent matrix ray transfer.
            consistent=(np.abs(mx-((qx+.5-replay.phase[0])/1.5-.5-replay.x))<2)
            consistent &= (np.abs(my-((qy+.5-replay.phase[1])/1.5-.5-replay.y))<2)
            for age,(old,entry) in enumerate(zip(self.slots,state["warped"])):
                if not same_history(old,key,i,clip.cut[i]):
                    continue
                if age:
                    m=(np.linalg.inv(clip.vp[i])@clip.vp[old[1]]).astype(np.float32)
                    x,y0,_=data.project(replay.x,replay.y,state["depth"],m,1280,720)
                    qx=(x+.5)*1.5+replay.phase[0]-.5
                    qy=(y0+.5)*1.5+replay.phase[1]-.5
                    consistent &= data.warp(self.slots[0][3],state["flow"][0],state["flow"][1],
                                            cv2.INTER_NEAREST)>0
                valid=consistent & entry[1] & (np.abs(gray(entry[0]).astype(np.float32)-y)<24)
                masks[age]=valid
                warped=data.warp(old[2].astype(np.float32),(qx+.5)/3-.5,(qy+.5)/3-.5)
                prev[age]=warped*valid if coefficients is None else warped
        end=perf_counter_ns()
        self.slots=[(key,i,features,masks[0].astype(np.uint8))]+self.slots[:1]
        return prev,dict(encode_ms=(encoded-start)/1e6,align_two_ms=(end-encoded)/1e6,
                         valid1=float(masks[0].mean()),valid2=float(masks[1].mean())),masks


def score_frames(root,out):
    clips=data.dataset(root)
    manifest=json.loads((data.output(root)/"manifest.json").read_bytes())
    if any(c.sha!=manifest["controls"][k]["sha256"] for k,c in clips.items()):
        raise ValueError("Unknown inputs")
    c=clips["low"]
    replay=Replay(c,lambda i:hdr(c.plane["pre"][i]))
    lane=Features()
    rows=[]
    prev={}
    times=[]
    for i in range(64):
        if c.cut[i]:
            prev.clear()
        t=perf_counter_ns()
        state=replay.next(i)
        elapsed=(perf_counter_ns()-t)/1e6
        features,ts,_=lane.step(i,c,state,replay)
        times.append(dict(ts,causal_ms=elapsed))
        current=state["current"]
        low=byte(resize(hdr(c.plane["taa"][i])))
        base=state["temporal"]
        y=gray(base).astype(np.float32)
        edge=band(y)
        coarse=y-cv2.GaussianBlur(y,(11,11),2.4)
        vertical=y-cv2.GaussianBlur(y,(1,5),1.1)
        horizontal=y-cv2.GaussianBlur(y,(5,1),1.1)
        # Deployment candidates are frozen before any use of the reference.
        candidates=dict(low=low,spatial=current,causal=base,local=apply(base,.4*edge),
                        prior1=apply(base,.4*features[0]),prior2=apply(base,.4*features[1]))
        ref=byte(hdr(clips["native"].plane["taa"][i]))
        candidates["high"]=byte(resize(hdr(clips["high"].plane["taa"][i])))
        for name,anchor in (("raw",base),("host",low)):
            passes=oracle(anchor,[edge,coarse,vertical,horizontal,*features],ref,GRID)
            for stage,img in zip(("band","multi","y","direction","prior","two"),passes):
                if stage not in ("y","prior"):
                    candidates[name+"_"+stage]=img
            candidates[name+"_fine"]=list(oracle(anchor,[edge,coarse,vertical,horizontal,*features],
                                                  ref,(640,360)))[-1]
        masks=data.regions(ref,state)
        row={}
        for k,img in candidates.items():
            row[k],prev[k]=data.metrics(ref,img,state,masks,prev.get(k))
        rows.append(row)
        if i in (30,44,53):
            strip=np.hstack([v[420:580,650:890] for v in (ref,candidates["high"],low,current,
                              base,candidates["prior1"],candidates["raw_fine"])])
            if not cv2.imwrite(str(root/f"{out.name}_hdr{i}.png"),strip[:,:,::-1]):
                raise OSError("Crop write failed")
        if i%8==7:
            data.save(root/(out.name+"_"+str(i)+".json"),dict(rows=rows[-8:],time=times[-8:]))
            print(i,{k:round(v["recovery_pct"],2) for k,v in data.summarize(rows[-8:]).items()},flush=True)
    data.save(out/"hdr.json",dict(domain="sqrt(2*linear/(1+2*linear)), pre-DoF",dataset=root.name,
        test=data.summarize(rows[24:]),tracks={k:data.summarize(rows[i*8:i*8+8]) for i,k in enumerate(data.TRACKS)},
        offline_test={k:data.quantiles([x[k] for x in times[24:]]) for k in times[0]}))


if __name__=="__main__":
    out=ROOT/"results"/datetime.now(timezone.utc).strftime("phase81b_hdr_%Y%m%dT%H%M%S.%fZ")
    out.mkdir()
    print(out.name,flush=True)
    score_frames(Path(sys.argv[1]) if len(sys.argv)>1 else SOURCE,out)
