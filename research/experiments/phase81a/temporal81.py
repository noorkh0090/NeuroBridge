"""CPU replay only. Reconstruction never receives a native guide."""
import cv2
import numpy as np
from replay81 import project, sdr, visible, warp


def gray(a):
    return cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)


def reset(previous, frame, prev_key, key, cut, valid=True):
    return cut or not valid or prev_key!=key or previous is None or frame!=previous+1


def byte(a):
    return a.round().clip(0,255).astype(np.uint8)


def luma_sharpen(a):
    # Restore local acutance after warped accumulation, bounded by the current neighborhood.
    return cv2.addWeighted(a,1.30,cv2.GaussianBlur(a,(3,3),.8),-.30,0)


class Replay:
    def __init__(self,c,source=None):
        self.c=c
        self.source=source
        self.frames=[]
        self.key=self.last=None
        y,x=np.mgrid[:1080,:1920].astype(np.float32)
        # Align to the mean eight-sample viewport phase of the native reference.
        self.phase=c.jitter[:8].mean(0)
        self.x=(x+.5-self.phase[0])/1.5-.5
        self.y=(y+.5-self.phase[1])/1.5-.5

    def next(self,i,generation=1):
        c=self.c
        z=c.depth(i)
        mv=c.mv(i)
        valid=np.isfinite(mv).all() and np.isfinite(z).all() and z.min()>0
        key=(z.shape,generation)
        if reset(self.last,i,self.key,key,c.cut[i],valid):
            self.frames.clear()
        self.key=key
        self.last=i if valid else None
        image=sdr(c.plane["sdr"][i]) if self.source is None else self.source(i)
        if not np.isfinite(image).all():
            raise ValueError("Invalid scene color")
        rawx=self.x+c.jitter[i,0]
        rawy=self.y+c.jitter[i,1]
        depth=warp(z,rawx,rawy,cv2.INTER_NEAREST)
        source=warp(image,rawx,rawy,cv2.INTER_CUBIC)
        lower=warp(cv2.erode(image,None),rawx,rawy,cv2.INTER_NEAREST)
        upper=warp(cv2.dilate(image,None),rawx,rawy,cv2.INTER_NEAREST)
        source=cv2.min(cv2.max(source,lower),upper)
        total=source.copy()
        mass=np.ones_like(depth)
        active=np.ones(depth.shape,bool)
        confidence=np.zeros_like(depth)
        disocc=np.zeros_like(active)
        speed=np.zeros_like(depth)
        warped=[]
        flow=None
        for j,prior,prior_z in self.frames:
            # Direct static-scene ray transfer avoids compounding quantized velocity errors.
            matrix=(np.linalg.inv(c.vp[i])@c.vp[j]).astype(np.float32)
            x,y,d=project(self.x,self.y,depth,matrix,1280,720)
            px=x+c.jitter[j,0]
            py=y+c.jitter[j,1]
            ok,occ=visible(px,py,d,prior_z)
            if not warped:
                speed=cv2.magnitude(x-self.x,y-self.y)
                flow=((x+.5)*1.5+self.phase[0]-.5,(y+.5)*1.5+self.phase[1]-.5)
                disocc=occ
            active=active & ok
            sample=warp(prior,px,py,cv2.INTER_CUBIC)
            # Reject color changes outside local bounds. Weight taps closer to a sample center.
            clipped=cv2.min(cv2.max(sample,lower),upper)
            dev=cv2.absdiff(gray(sample),gray(clipped))
            weight=active*np.exp(-dev/9)*np.exp(-2*((px-px.round())**2+(py-py.round())**2))
            if not warped:
                confidence=weight
            total+=cv2.multiply(clipped,cv2.merge([weight]*3))
            mass+=weight
            warped.append((byte(sample),active))
        result=cv2.divide(total,cv2.merge([mass]*3))
        result=cv2.min(cv2.max(luma_sharpen(result),lower),upper)
        if valid:
            self.frames=[(i,image,z)]+self.frames[:3]
        return dict(current=byte(source),temporal=byte(result),warped=warped,flow=flow,
                    depth=depth,disocc=disocc,confidence=confidence,speed=speed)


def segment(cur,candidate,truth,grid=None):
    # Reference-only least squares. Project the target onto one RGB segment per pixel or cell.
    delta=cv2.subtract(candidate,cur,dtype=cv2.CV_32F)
    desired=cv2.subtract(truth,cur,dtype=cv2.CV_32F)
    def dot(a,b):
        r,g,b=cv2.split(a*b)
        return r+g+b
    num,den=dot(delta,desired),dot(delta,delta)
    if grid:
        num=cv2.resize(num,grid,interpolation=cv2.INTER_AREA)
        den=cv2.resize(den,grid,interpolation=cv2.INTER_AREA)
    alpha=np.clip(num/np.maximum(den,1e-7),0,1)
    if grid:
        alpha=cv2.resize(alpha,(cur.shape[1],cur.shape[0]),interpolation=cv2.INTER_NEAREST)
    return byte(cur+cv2.multiply(delta,cv2.merge([alpha]*3)))


def segments(anchor,best,warped,truth,prefix):
    """Per-pixel selection for increasing history lengths. Never extend beyond a visibility failure."""
    def loss(img):
        e=cv2.absdiff(img,truth)
        a,b,c=cv2.split(e.astype(np.float32))
        return a*a+b*b+c*c
    error=loss(best)
    yield prefix+"0",best.copy()
    for k in range(1,5):
        if k<=len(warped):
            sample,valid=warped[k-1]
            alt=segment(anchor,sample,truth)
            cost=loss(alt)
            replace=valid & (cost<error)
            cv2.copyTo(alt,replace.astype(np.uint8),best)
            error[replace]=cost[replace]
        if k!=3:
            yield prefix+str(k),best.copy()


def oracle(state,low,truth):
    # No additional history at k=0 beyond the fixed host comparator's own TAA.
    best=segment(low,state["current"],truth)
    yield from segments(low,best,state["warped"],truth,"oracle")
    for w in (160,320,640):
        yield f"gate{w}",segment(low,state["temporal"],truth,(w,w*9//16))
    yield "pixel_gate",segment(low,state["temporal"],truth)
