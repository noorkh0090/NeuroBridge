"""Bounded teacher fitting. All embedded weights are FP16."""
from pathlib import Path
import sys
import numpy as np
import openvino as ov

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase61"))
import model

TRAIN=range(6200,6216)
VALID=range(6300,6304)


def samples(seed):
    low,ref=model.training_pair(seed)
    x=model.features(low).astype(np.float32)
    errors=[]
    for pair in ((0,0),(1,0),(0,1),(1,1)):
        d=model.resize(low,pair)[:,:,0].astype(float)-ref[:,:,0]
        errors.append((d*d).reshape(18,12,32,12).mean((1,3)).ravel())
    e=np.stack(errors,axis=1)
    y=np.exp((e.min(1,keepdims=True)-e)/24)
    return x,y/y.sum(1,keepdims=True)


def spatial():
    # Identity, local context and positive center-surround contrast per channel.
    w=np.zeros((24,8,3,3),np.float16)
    for i in range(8):
        w[i,i,1,1]=1
        w[i+8,i]=1/9
        w[i+16,i]=w[i,i]-w[i+8,i]
    return w


def forward(x,layers):
    for w in layers:
        if w.shape[-1]==1:
            x=x@w[:,:,0,0].T
        else:
            tiles=np.lib.stride_tricks.sliding_window_view(
                np.pad(x,((1,1),(1,1),(0,0))),(3,3),axis=(0,1))
            x=tiles.reshape(*x.shape[:2],-1)@w.reshape(len(w),-1).T
        x=np.maximum(x,0).astype(np.float16).astype(np.float32)
    return x


def fit():
    a,b=model.fit()
    stem=a[:,:,None,None]
    bank={"A":[stem,b[:,:,None,None]]}
    data=[samples(s) for s in TRAIN]
    y=np.concatenate([v for _,v in data])
    for name in "BCDE":
        layers=[stem,spatial()] if name!="E" else [stem]
        x=np.concatenate([forward(f,layers).reshape(-1,len(layers[-1])) for f,_ in data]).astype(float)
        def solve(target):
            return np.linalg.solve(x.T@x+.05*np.eye(x.shape[1]),x.T@target).T
        if name=="C":
            # Shared heads for directional detail, smooth filtering, edge protection and teacher certainty.
            heads=np.column_stack([y[:,1]+y[:,3],y[:,2]+y[:,3],y[:,0],y[:,3],y.max(1),x[:,3]])
            h=solve(heads).astype(np.float16)
            z=np.maximum(x@h.T,0)
            out=np.linalg.solve(z.T@z+.05*np.eye(6),z.T@y).T
            layers.append(h[:,:,None,None])
        elif name=="D":
            # Fit corrections relative to the compact readout, fold its skip into the trained head.
            prior=np.pad(b,((0,0),(0,x.shape[1]-8)))
            out=prior+solve(y-x@prior.T)
        elif name=="E":
            # Distill two axis decisions, then mix three basis filters without diagonal steepening.
            axis=solve(np.stack((y[:,1]+y[:,3],y[:,2]+y[:,3]),1))
            out=np.zeros((4,8))
            out[0,0]=.25
            out[1:3]=axis
        else:
            out=solve(y)
        bank[name]=layers+[out.astype(np.float16)[:,:,None,None]]
    return bank


def graph(layers):
    op=ov.opset13
    x=op.parameter([1,4,90,160],np.float16)
    z=x
    for w in layers:
        pad=[w.shape[-1]//2]*2
        z=op.relu(op.convolution(z,op.constant(w),[1,1],pad,pad,[1,1]))
    return ov.Model([z],[x])


def stats(layers):
    count=sum(w.size for w in layers)
    mac=count*160*90
    inner=sum(len(w) for w in layers[:-1])*160*90*2
    validation=[]
    for seed in VALID:
        x,y=samples(seed)
        v=forward(x,layers).reshape(-1,4)
        v/=np.maximum(v.sum(1,keepdims=True),.001)
        validation.append(float(abs(v-y).mean()))
    return dict(parameters=count,mac=mac,intermediate_bytes=inner,input_bytes=115200,
                output_bytes=115200,mac_per_io_byte=mac/230400,validation_mae=validation,
                weights=[w.tolist() for w in layers])
