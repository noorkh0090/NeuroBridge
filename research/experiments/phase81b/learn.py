"""Bounded VALAR-only training proof. Inputs are causal, labels never enter inference."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sys
from time import perf_counter_ns

import cv2
import numpy as np

from hdr import SOURCE, ROOT, FULL, Replay, apply, band, byte, data, gray, hdr, resize

GRID = (640,360)


def design(state):
    """One input vector per 3x3 output footprint. Preserve axis-specific detail."""
    y = gray(state["temporal"]).astype(np.float32)
    cur = gray(state["current"]).astype(np.float32)
    x = y-cv2.GaussianBlur(y,(5,1),1.1)
    z = y-cv2.GaussianBlur(y,(1,5),1.1)
    h = band(y)
    def avg(a):
        return resize(a,GRID,cv2.INTER_AREA)
    inp = np.stack([avg(y)/255,avg(abs(x))/32,avg(abs(z))/32,avg(abs(cur-y))/32,
                    avg(abs(h))/32,avg(state["confidence"]),avg(state["speed"])/16,
                    avg(state["disocc"].astype(np.float32))])
    # Existing GPU producer adds one. Use its actual FP16 result for the CPU reference.
    encoded = (np.clip(inp,0,2)-1).astype(np.float16)
    return encoded, (x,z,h)


def label(base,bases,ref):
    # Signed coefficients for a bounded directional residual. Local regression target.
    d = gray(ref).astype(np.float32)-gray(base)
    targets = []
    for basis in bases:
        cross = resize(d*basis,GRID,cv2.INTER_AREA)
        energy = resize(basis*basis,GRID,cv2.INTER_AREA)
        coef = (cross/(energy+8)).clip(-1,1)
        d -= resize(coef,FULL,cv2.INTER_NEAREST)*basis
        targets.append(coef)
    return np.stack(targets)


def correct(base,bases,coef):
    delta = sum(resize(c.clip(-1,1),FULL,cv2.INTER_NEAREST)*b for c,b in zip(coef,bases))
    return apply(base,delta)


def fit(train, validation):
    """Two pointwise convolutions. Minimize per-cell squared error on supervised labels."""
    rng = np.random.default_rng(8102)
    x,y = train[:,:8],train[:,8:]
    a = rng.normal(0,.4,(8,16)).astype(np.float32)
    b = np.full(16,.05,np.float32)
    c = rng.normal(0,.1,(16,3)).astype(np.float32)
    d = np.zeros(3,np.float32)
    params = [a,b,c,d]
    m = [np.zeros_like(p) for p in params]
    v = [p.copy() for p in m]
    best = float("inf")
    step = 0
    losses = []
    for epoch in range(12):
        for index in np.array_split(rng.permutation(len(x)),64):
            step += 1
            z = np.maximum(x[index]@a+b,0)
            dy = (z@c+d-y[index])/len(index)
            dz = (dy@c.T)*(z>0)
            grad = [x[index].T@dz,dz.sum(0),z.T@dy,dy.sum(0)]
            for p,ma,va,g in zip(params,m,v,grad):
                ma[:] = .9*ma+.1*g
                va[:] = .999*va+.001*g*g
                p -= .005*(ma/(1-.9**step))/(np.sqrt(va/(1-.999**step))+1e-7)
        loss = float(np.mean((infer(validation[:,:8],params)-validation[:,8:])**2))
        losses.append(loss)
        if loss<best:
            best = loss
            frozen = [p.astype(np.float16).astype(np.float32) for p in params]
    return frozen,losses


def infer(x,params):
    a,b,c,d = params
    return np.maximum(x@a+b,0)@c+d


def export(params,folder):
    import openvino as ov
    from openvino import opset13 as op
    a,b,c,d = params
    inp = op.parameter([1,8,360,640],np.float16)
    def conv(x,w,bias):
        weight = op.constant(w.T[:,:,None,None].copy().astype(np.float16))
        value = op.convolution(x,weight,[1,1],[0,0],[0,0],[1,1])
        return op.add(value,op.constant(bias.astype(np.float16).reshape(1,-1,1,1)))
    output = conv(op.relu(conv(inp,a,b)),c,d)
    ov.serialize(ov.Model([output],[inp]),str(folder/"trained.xml"))


def make(root):
    folder = ROOT/"build"/datetime.now(timezone.utc).strftime("phase81b_fit_%Y%m%dT%H%M%S.%fZ")
    folder.mkdir()
    print(folder.name,flush=True)
    clips = data.dataset(root)
    manifest = json.loads((data.output(root)/"manifest.json").read_bytes())
    if any(c.sha!=manifest["controls"][k]["sha256"] for k,c in clips.items()):
        raise ValueError("Unknown inputs")
    c = clips["low"]
    rng = np.random.default_rng(8101)
    replay = Replay(c,lambda i:hdr(c.plane["pre"][i]))
    samples,prep = [],[]
    with (folder/"input.fp16").open("xb") as f:
        for i in range(64):
            state = replay.next(i)
            t = perf_counter_ns()
            encoded,bases = design(state)
            prep.append((perf_counter_ns()-t)/1e6)
            encoded.tofile(f)
            if i<24:
                ref = byte(hdr(clips["native"].plane["taa"][i]))
                labels = label(state["temporal"],bases,ref)
                fields = np.concatenate([(encoded+np.float16(1)).astype(np.float32),labels])
                samples.append(fields.reshape(11,-1).T[rng.choice(640*360,8192,replace=False)])
            if i==23:
                params,losses = fit(np.vstack(samples[:16]),np.vstack(samples[16:]))
                export(params,folder)
                np.savez(folder/"weights.npz",*params)
            if i%8==7:
                print(i,flush=True)
    data.save(folder/"train.json",dict(dataset=root.name,train_cells=16*8192,validation_cells=8*8192,
              validation_mse=losses,selected_epoch=int(np.argmin(losses))+1,
              cpu_features_ms=data.quantiles(prep[24:]),parameters=sum(p.size for p in params),
              sha256=hashlib.sha256((folder/"trained.bin").read_bytes()).hexdigest()))


if __name__=="__main__":
    make(Path(sys.argv[1]) if len(sys.argv)>1 else SOURCE)
