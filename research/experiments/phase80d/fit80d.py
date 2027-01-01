"""One deterministic, small ridge fit. Use only a disjoint VALAR calibration rail."""
import json
from pathlib import Path
import sys

import numpy as np
import bench80d
from reduce80c import load, rgb


def tiles(folder):
    data=(folder/"tiles.bin").read_bytes()
    flags=np.frombuffer(data,"<u4",2)
    arrays=[]
    pos=8
    for i in range(4):
        pair=[]
        for flag,k in zip(flags,(4,1)):
            a=None
            if flag & (1<<i):
                a=np.frombuffer(data,"<f2",k*90*160,pos).reshape(k,90,160).transpose(1,2,0)
                if not np.isfinite(a).all():
                    raise ValueError("Nonfinite guidance")
                pos+=a.nbytes
            pair.append(a)
        arrays.append(pair)
    if pos!=len(data) or any(flags>15):
        raise ValueError("Unexpected tensor sample layout")
    return arrays


# Hinge features for the lens' 0.10 focus center, 0.24 radius and within-tile discontinuities.
STEM=np.array([[0,0,0,0],[1,0,0,0],[0,1,0,0],[-1,1,0,0],[0,0,1,0],[0,0,0,1],
               [-1,0,0,0],[1,0,0,0],[0,1,0,0],[-1,1,0,0],[0,0,1,0],[0,0,0,1]],np.float16)
BIAS=np.array([1,0,0,0,0,0,.10,-.10,-.34,-.06,-.04,-.04],np.float16)


def features(x):
    if x.shape!=(90,160,4) or not np.isfinite(x).all() or np.min(x)<0 or np.max(x)>1 or (x[:,:,0]>x[:,:,1]).any():
        raise ValueError("Invalid linear depth record")
    return np.maximum(0,x.astype(np.float32)@STEM.astype(np.float32).T+BIAS).astype(np.float16)


def predict(x,head):
    return (features(x).astype(np.float32)@np.asarray(head,np.float32)).astype(np.float16)


def check_tile(x,y,model):
    expected=predict(x,model["head"])
    error=np.abs(expected.astype(float)-y[...,0])
    # FP16 accumulation may round differently on the target.
    if not np.isfinite(error).all() or np.max(error)>.002:
        raise ValueError("Depth prediction mismatch")
    return float(np.max(error))


def fit(path):
    teacher,student=path/"0",path/"1"
    t,s=load(teacher),load(student)
    if not (t["complete"] and s["complete"] and t["stage"]==s["stage"]=="fit"
            and t["width"]==1920 and s["width"]==1280 and s["valar"]==t["valar"]==bench80d.REV):
        raise ValueError("Use the fit stage, never validation snapshots")
    xtx=np.zeros((len(BIAS),len(BIAS)))
    xty=np.zeros(len(BIAS))
    def sums(x):
        return x.reshape(90,12,160,12).sum((1,3))[4:].ravel()
    for i,(x,_) in enumerate(tiles(student)):
        f=features(x)[4:].reshape(-1,len(BIAS)).astype(float)
        # Linearize the response vs filter gain at the actual stock 0.4 sample.
        # All three endpoints are captured by the calibration shader, excluding HUD rows.
        a,b,c=rgb(student,i).astype(np.float32).transpose(2,0,1)/1023
        y=rgb(teacher,i).astype(np.float32)@np.array([.212671,.715160,.072169],np.float32)/1023
        d=b-a
        xx=sums(d*d)
        xtx+=(f.T*xx)@f
        xty+=f.T@(sums(d*(y-c))+.4*xx)
    if xtx[0,0]<=0:
        raise ValueError("No contrast in supervision")
    head=np.linalg.solve(xtx+np.eye(len(BIAS))*.2,xty).astype(np.float16)
    model=dict(rail=[-570,-415],valar=bench80d.REV,
               features=["min_z","max_z","quad_dx","quad_dy"],shape=[1,4,90,160],
               stem=STEM.tolist(),bias=BIAS.tolist(),head=head.tolist(),
               fixed=float(np.float16(np.clip(xty[0]/xtx[0,0],0,1))))
    print(json.dumps(model,allow_nan=False,indent=2))


if __name__=="__main__":
    fit(Path(sys.argv[1]))
