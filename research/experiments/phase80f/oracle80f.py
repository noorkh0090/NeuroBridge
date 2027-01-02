"""Offline RGB8 filter ceiling on held-out VALAR snapshots. Never used for rendering."""
from itertools import combinations
from pathlib import Path
import json
import sys

import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"phase80e"))
from reduce80e import host, d


def weights(gram):
    """Minimize squared RGB error on the four-weight simplex, including boundary faces."""
    if gram.ndim!=3 or gram.shape[1:]!=(4,4) or not np.isfinite(gram).all():
        raise ValueError("Invalid filter errors")
    out=np.zeros((len(gram),4))
    best=np.full(len(gram),np.inf)
    eye=np.eye(4)
    for n in range(1,5):
        for face in combinations(range(4),n):
            anchor=eye[face[0]]
            w=np.broadcast_to(anchor,out.shape)
            if n>1:
                basis=eye[list(face[1:])]-anchor
                left=basis@gram
                step=np.linalg.pinv(left@basis.T,hermitian=True)@(left@anchor[:,None])
                w=anchor-step[:,:,0]@basis
            loss=np.einsum("ni,nij,nj->n",w,gram,w)
            take=(w.min(axis=1)>=-1e-8)&(loss<best)
            best[take]=loss[take]
            out[take]=w[take]
    return out


def oracle(ref,host720,fourth):
    if ref.shape!=host720.shape or ref.shape!=fourth.shape or ref.shape!=(1080,1920,3):
        raise ValueError("Expected matching 1080p RGB")
    a=host720.astype(np.float32)
    def sharpen(k):
        return np.clip(cv2.filter2D(a,-1,k),0,255)
    k=np.array([[-.5,2,-.5]],np.float32)
    # Mix the host, horizontal/vertical detail and a fourth response.
    bank=np.stack([a,sharpen(k),sharpen(k.T),fourth],axis=-1)
    out=a.copy()
    for y in range(48,1080,12):  # keep title and first four tile rows unchanged
        sl=slice(y,y+12)
        delta=(bank[sl]-ref[sl,...,None]).reshape(12,160,12,3,4)
        delta=delta.swapaxes(0,1).reshape(160,-1,4).astype(float)
        w=weights(delta.transpose(0,2,1)@delta)
        mixed=np.einsum("hjwck,jk->hjwc",bank[sl].reshape(12,160,12,3,4),w)
        out[sl]=mixed.reshape(12,1920,3)
    return out.round().clip(0,255).astype(np.uint8)


def score(ref,image,previous):
    metrics,delta=host.quality(ref,image,previous)
    y=cv2.cvtColor(ref,cv2.COLOR_RGB2GRAY)
    err=np.abs(delta)
    edges=cv2.Canny(y,45,100)>0
    texture=np.abs(cv2.Laplacian(y,cv2.CV_32F))>20
    metrics.update(psnr_db=cv2.PSNR(ref,image) if np.any(ref!=image) else None,
                   edge_mae=float(err[edges].mean()),texture_mae=float(err[texture].mean()),
                   detail_mae=float(err[492:644,546:798].mean()),
                   leaf_mae=float(err[20:172,530:782].mean()))
    return metrics,delta


def run(native,ultra,low,easu,gain,dest):
    inputs=[native,ultra,low,easu,gain]
    base=host.load(native)
    for p,w,m in zip(inputs,[1920,1600,1280,1280,1280],[0,2,2,3,2]):
        c=host.load(p)
        if (not c["complete"] or c["life"] or c["width"]!=w or c["mode"]!=m
                or c.get("valar",d.REV)!=d.REV or c.get("rate") or c["stage"]=="fit"
                or (c["warm"]+c["count"])%32 or any(c[k]!=base[k] for k in
                    ("level","shadow","sync","limit","display"))):
            raise ValueError("Incompatible camera replay")
    if host.load(gain)["arm"]!="hybrid" or not all(
            row["consumer_id"]==row["frame"] for row in d.snapshots(gain,host.load(gain))["excluded_snapshots"]):
        raise ValueError("Missing learned contribution")
    names=["native","900","720","easu","gain","tile","tile_easu"]
    scores={k:[] for k in names}
    history={}
    panels=[]
    for i in range(4):
        images=[host.as8(host.rgb(p,i)) for p in inputs]
        ref,_,a,b,_=images
        images.extend([oracle(ref,a,cv2.GaussianBlur(a,(3,3),0)),oracle(ref,a,b)])
        for name,img in zip(names,images):
            metrics,history[name]=score(ref,img,history.get(name) if i in (1,2) else None)
            scores[name].append(metrics)
        if i in (0,3):
            y,x=(492,546) if i==0 else (20,530)
            panels.append(np.hstack([a[y:y+152,x:x+252] for a in images]))
    dest.mkdir()
    report=dict(reference_dependent=["tile","tile_easu"],poses=[0,1,2,20],
                sources=[p.parent.name+"/"+p.name for p in inputs],scores=scores)
    (dest/"oracle.json").write_text(json.dumps(report,allow_nan=False,indent=2)+"\n")
    if not cv2.imwrite(str(dest/"filters.png"),np.vstack(panels)[:,:,::-1]):
        raise OSError("Failed to write comparison")


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
