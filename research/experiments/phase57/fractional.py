"""Fit only a small residual head. No external weights or training framework."""
from pathlib import Path

import cv2
import numpy as np
import openvino as ov
from openvino import opset13 as op

FIXTURES = Path(__file__).resolve().parents[3]/"artifacts/espcn_x2/quality"
TRAIN = ("astronaut", "brick", "neon_corridor")
TEST = ("canyon", "chelsea")


def photo(name):
    rgb = cv2.imread(str(FIXTURES/f"{name}_reference.png"))
    return cv2.cvtColor(rgb[4:220,8:392], cv2.COLOR_BGR2RGBA)


def luma(image):
    return cv2.transform(image[:,:,:3].astype(np.float32), np.array([[.299,.587,.114]],np.float32))/255


def features(y):
    pad = np.pad(y,1,mode="edge")
    x = y-.5*(pad[1:-1,:-2]+pad[1:-1,2:])
    v = y-.5*(pad[:-2,1:-1]+pad[2:,1:-1])
    data = np.stack([x,-x,v,-v],axis=-1)
    return np.maximum(np.concatenate([data[i//2::2,i%2::2] for i in range(4)],axis=2)-.008,0)


def fit():
    xs, ys = [], []
    for name in TRAIN:
        image = photo(name)
        low = cv2.resize(image,(256,144),interpolation=cv2.INTER_AREA)
        base = cv2.resize(low,(384,216),interpolation=cv2.INTER_LINEAR)
        residual = luma(image)-luma(base)
        target = residual.reshape(72,3,128,3).transpose(0,2,1,3)
        xs.append(features(luma(low))[1:-1,1:-1].reshape(-1,16))
        ys.append(target[1:-1,1:-1].reshape(-1,9))
    x,y = np.concatenate(xs).astype(float),np.concatenate(ys).astype(float)
    return np.linalg.solve(x.T@x+.1*np.eye(16), x.T@y).T.astype(np.float16)


def kernels():
    weights = np.zeros((16,4,3,3),np.float16)
    for c in range(4):
        y,x = divmod(c,2)
        for axis in range(2):
            j = c*4+axis*2
            weights[j,c,1,1] = 1
            for sign in (-1,1):
                i,k = y+axis*sign,x+(1-axis)*sign
                weights[j,(i%2)*2+k%2,1+i//2,1+k//2] = -.5
            weights[j+1] = -weights[j]
    return weights


def network(head):
    data = op.parameter([1,4,360,640],np.float16)
    conv = op.convolution(data,op.constant(kernels()),[1,1],[1,1],[1,1],[1,1])
    activation = op.relu(op.subtract(conv,op.constant(np.float16(.008))))
    result = op.convolution(activation,op.constant(head[:,:,None,None]),[1,1],[0,0],[0,0],[1,1])
    return ov.Model([result],[data],"polyphase_3_over_2")


def reference(source, head):
    # Independent, full-resolution NumPy reference without the packed GPU layout.
    r = np.einsum('hwf,kf->hwk',features(luma(source)),head.astype(np.float32))
    r[[0,-1]] = 0
    r[:,[0,-1]] = 0
    h,w = r.shape[:2]
    r = r.reshape(h,w,3,3).transpose(0,2,1,3).reshape(h*3,w*3)
    base = cv2.resize(source[:,:,:3].astype(np.float32),(w*3,h*3),interpolation=cv2.INTER_LINEAR)
    return np.rint(np.clip(base+np.clip(r,-.125,.125)[:,:,None]*255,0,255)).astype(np.uint8)
