"""Offline quality ablation, never fed into presentation."""
import json

import cv2
import numpy as np

from pressure import old, ROOT


def source(index,scale):
    # Independently rasterized view of a moving grove and score counter.
    h,w=216*scale,384*scale
    rng=np.random.default_rng(59001)
    img=np.full((h,w,3),(196,153,98),np.uint8)
    def point(x,y):
        return round(x*scale),round(y*scale)
    for x,y in rng.uniform([0,15],[420,216],(550,2)):
        u=x-index*1.6
        cv2.line(img,point(u,y),point(u+4*np.sin(index*.25+y),y-9),
                 (34,78,27),scale,cv2.LINE_8)
    cv2.putText(img,f"HP {99-index:02d}",point(5,22),cv2.FONT_HERSHEY_SIMPLEX,
                .65*scale,(255,255,255),scale,cv2.LINE_8)
    for j in range(8):
        cv2.line(img,point(30*j+index,150),point(30*j+index+73,216),(15,22,26),scale)
    return cv2.cvtColor(img,cv2.COLOR_BGR2RGBA)


def limit(sharp,hybrid):
    # Keep Sharp near strong edges and clamp isolated changes to its neighborhood.
    y=cv2.cvtColor(sharp,cv2.COLOR_RGBA2GRAY)
    keep=(cv2.dilate(y,None)-cv2.erode(y,None))>36
    out=np.clip(hybrid,cv2.erode(sharp,None),cv2.dilate(sharp,None))
    out[keep]=sharp[keep]
    return out


def compare(root):
    cv2.setNumThreads(1)
    weights=old.game_fit().astype(np.float32)
    previous={}
    rows=[]
    for i in range(8):
        ref=source(i,3)
        low=source(i,2)
        sharp=old.sharp(low)
        f=old.fit.features(old.fit.luma(low))
        correction=np.einsum("hwc,kc->hwk",f,weights)
        correction[[0,-1]]=0
        correction[:,[0,-1]]=0
        r=correction.reshape(216,384,3,3).transpose(0,2,1,3).reshape(648,1152)
        hybrid=sharp.copy()
        hybrid[:,:,:3]=np.clip(np.rint(sharp[:,:,:3]+255*np.clip(r,-.04,.04)[:,:,None]),0,255)
        modes=dict(sharp=sharp,hybrid=hybrid,limited=limit(sharp,hybrid))
        y=cv2.cvtColor(ref,cv2.COLOR_RGBA2GRAY).astype(np.float32)
        for name,image in modes.items():
            metrics,delta=old.prev.quality(ref,image,previous.get(name))
            previous[name]=delta
            rows.append(dict(frame=i,mode=name,**metrics,hud=float(abs(delta[:78,:268]).mean()),
                wires=float(abs(delta[450:]).mean()),foliage=float(abs(delta[80:450]).mean()),
                outside=float(np.mean((delta+y>cv2.dilate(y,None)+3)|(delta+y<cv2.erode(y,None)-3)))))
        if i==3:
            for name,image in dict(native=ref,**modes).items():
                if not cv2.imwrite(str(root/(name+".png")),cv2.cvtColor(image,cv2.COLOR_RGBA2BGR)):
                    raise OSError("Image write failed")
    (root/"quality.json").write_text(json.dumps(rows,indent=1,allow_nan=False))
