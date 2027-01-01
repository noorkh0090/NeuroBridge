"""Fit the four-phase selector on procedural art, with disjoint evaluation scenes."""
import cv2
import numpy as np
import openvino as ov

from fence import base
from quality59 import source


def features(image):
    y=base.old.fit.luma(image)
    dx=abs(y[::2,::2]-y[::2,1::2])
    dy=abs(y[::2,::2]-y[1::2,::2])
    def cells(v):
        return v.reshape(v.shape[0]//4,4,v.shape[1]//4,4)
    a,b=cells(dx),cells(dy)
    return np.stack([a.mean((1,3)),b.mean((1,3)),np.maximum(a,b).max((1,3)),
                     np.ones_like(a[:,0,:,0])],axis=-1).astype(np.float16)


def resize(image,blend):
    # blend is the independent horizontal / vertical steepening coefficient.
    h,w=image.shape[:2]
    y,x=np.mgrid[:h*3//2,:w*3//2].astype(np.float32)
    def coord(t,g):
        p=(t+.5)*(2/3)-.5
        f=p-np.floor(p)
        return p+g*(f*f*(3-2*f)-f)
    return cv2.remap(image,coord(x,blend[0]),coord(y,blend[1]),cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)


def training_pair(seed):
    rng=np.random.default_rng(seed)
    shapes=rng.uniform([0,0,2,1,-.75,0],[251,139,72,33,.75,255],(110,6))
    def paint(scale):
        img=np.full((144*scale//2,256*scale//2,3),70,np.uint8)
        for x,y,w,h,s,c in shapes:
            poly=np.array([(x,y),(x+w,y),(x+w+s*h,y+h),(x+s*h,y+h)])
            cv2.fillConvexPoly(img,np.rint(scale*poly/2).astype(np.int32),(c,c,c))
        return img
    return paint(2),paint(3)


def fit():
    # Fixed directional contrasts and hinge features, trained ridge readout.
    a=np.array([[0,0,0,1],[1,0,0,0],[0,1,0,0],[0,0,1,0],
                [1,-1,0,0],[-1,1,0,0],[1,1,0,-.1],[0,0,1,-.35]],np.float16)
    xs,ys=[],[]
    for seed in range(610,630):
        low,ref=training_pair(seed)
        f=features(low).reshape(-1,4)
        xs.append(np.maximum(f@a.T,0))
        errors=[]
        for mix in ((0,0),(1,0),(0,1),(1,1)):
            err=resize(low,mix)[:,:,0].astype(np.float32)-ref[:,:,0]
            errors.append((err**2).reshape(18,12,32,12).mean((1,3)).ravel())
        scores=np.stack(errors,axis=1)
        y=np.exp((scores.min(1,keepdims=True)-scores)/24)
        ys.append(y/y.sum(1,keepdims=True))
    x=np.concatenate(xs).astype(float)
    y=np.concatenate(ys)
    b=np.linalg.solve(x.T@x+.02*np.eye(8),x.T@y)
    return a,b.T.astype(np.float16)


def network(weights):
    op=ov.opset13
    x=op.parameter([1,4,90,160],np.float16)
    v=x
    for w in weights:
        v=op.relu(op.convolution(v,op.constant(w[:,:,None,None]),[1,1],[0,0],[0,0],[1,1]))
    return ov.Model([v],[x],"directional_guidance")


def reference(low,weights):
    a,b=weights
    w=np.maximum(np.maximum(features(low)@a.T,0)@b.T,0).astype(np.float32)
    w/=np.maximum(w.sum(2,keepdims=True),.001)
    phases=np.stack((w[:,:,1]+w[:,:,3],w[:,:,2]+w[:,:,3]))
    return resize(low,phases.repeat(12,1).repeat(12,2))


def heldout(name,index):
    if name=="grove":
        return tuple(np.tile(source(index,s),(2,2,1))[:360*s,:640*s].copy() for s in (2,3))
    ref=base.old.fit.photo(name)
    ref=np.roll(np.tile(ref,(5,5,1)),(index*2,index*5),axis=(0,1))
    return cv2.resize(ref,(1280,720),interpolation=cv2.INTER_AREA),ref
