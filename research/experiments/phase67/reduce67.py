"""Validate tagged intervals and independent readbacks. Exclude all diagnostic work."""
from collections import defaultdict
from pathlib import Path
import gzip
import json
import sys

import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"phase65"))
from suite65 import quality, distribution
import bistro
import sponza
import advanced


def lut(bits):
    i = np.arange(1<<(bits+5))
    x = (i << (10-bits)).astype(np.uint16).view(np.float16).astype(np.float32)
    x = np.minimum(np.nan_to_num(x),1)
    return np.rint(255*np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)).astype(np.uint8)


RED, BLUE = lut(6), lut(5)


def read(app,k,t):
    p = np.fromfile(app/f"q{k}_{t}.raw","<u4")
    if tuple(p[:4])!=(26,7680,1920,1080):
        raise ValueError("Unexpected color surface")
    w = p[4:].reshape(1080,1920)
    return cv2.merge((BLUE[w>>22],RED[(w>>11)&2047],RED[w&2047]))


def select(ref, alternatives):
    rates = np.zeros((135,256),np.uint8)
    for code,img in alternatives:
        error = cv2.absdiff(ref,img).reshape(135,8,240,8,3).max(axis=(1,3,4))
        rates[:,:240][error<=4] = code
    return rates


def oracle(app):
    with (app/"oracle.bin").open("wb") as f:
        for t in range(32):
            ref = read(app,0,t)
            f.write(select(ref,((code,read(app,k,t)) for k,code in [(2,1),(3,4),(4,5)])))


def check_map(app,k,t):
    data = (app/f"q{k}_{t}.map").read_bytes()
    if tuple(np.frombuffer(data,"<u4",4))!=(62,256,240,135):
        raise ValueError("Unexpected map layout")
    rates = np.ndarray((135,240),np.uint8,data,16,(256,1))
    if k>=10:
        expect = np.fromfile(app/"oracle.bin","u1").reshape(32,135,256)[t-(k==11),:,:240]
        if not np.array_equal(rates,expect):
            raise ValueError("Oracle mismatch")
    values,counts = np.unique(rates,return_counts=True)
    if not set(values)<={0,1,4,5,6,9,10} or (k<5 and values.tolist()!=[[0],[0],[1],[4],[5]][k]):
        raise ValueError("Incorrect shading rate")
    return dict(zip(map(str,values),map(int,counts)))


def analyze(root,app):
    guard=json.loads((root/"guard.json").read_text())
    if not guard.get("complete") or guard.get("exit")!=0:
        raise ValueError("Unqualified process exit")
    b = root.name in ("bistro","advanced")
    names = bistro.MODES if b else sponza.MODES+["oracle","previous"]
    if root.name=="advanced":
        names = advanced.MODES
    ids = [0,7,9,10,11] if root.name=="oracle" else list(range(len(names) if b else 10))
    if root.name=="light":
        ids=[0,4,7,9]
    rows = defaultdict(dict)
    def lines(name):
        return gzip.decompress((root/(name+".txt.gz")).read_bytes()).decode().splitlines()
    host = lines("host66" if b else "host67")
    if host[-1]!="done":
        raise ValueError("Incomplete")
    if b:
        if "Arc" not in host[0] or "DirectX12" not in host[0]:
            raise ValueError(host[0])
        order = [tuple(map(int,s.split())) for s in host[1:-1] if not s.startswith("t ")]
        if order!=[(p,k,1920,1080) for p in range(7) for k in ids[::(-1)**p]]:
            raise ValueError("Invalid order or dimensions")
        for s in host:
            if s.startswith("t "):
                _,key,ms=s.split()
                rows[int(key)]["host"]=float(ms)
    else:
        if len(host)!=224*len(ids)+1:
            raise ValueError("Invalid replay")
        for i,line in enumerate(host[:-1]):
            key,k,ms,ps,wait=line.split()
            p,j=divmod(i//32,len(ids))
            if i!=int(key) or ids[::(-1)**p][j]!=int(k):
                raise ValueError("Wrong order")
            rows[i].update(host=float(ms),finish_host=float(wait),ps=int(ps))
    for line in lines("gpu66" if b else "trace67"):
        key,rest=line.split(" ",1)
        label,value=rest.rsplit(" ",1)
        row=rows[int(key)]
        if label=="WholeFrame" and label in row:
            raise ValueError("Duplicate interval")
        row[label]=float(value)
    out={}
    sheet=[]
    for k in ids:
        group=[]
        for p in range(6):
            block=p*len(ids)+ids[::(-1)**p].index(k)
            group.extend([rows[p*10000+k*100+i] for i in range(20)] if b else
                         [rows[block*32+i] for i in range(8,32)])
        x=np.array([r["WholeFrame"] for r in group])
        if not np.all(np.isfinite(x)&(x>0)):
            raise ValueError("Invalid timestamp")
        keys=set.intersection(*(set(r) for r in group))-{"ps",""}
        required={"host","Forward"} if b else {"host","Color67","Scene Render","finish_host"}
        if (b and k in (9,10)) or (not b and 0<k<10):
            required.add("Map67")
        if not required<=keys:
            raise ValueError(f"Missing pass for {names[k]}: {required-keys}")
        means={key:float(np.mean([r[key] for r in group])) for key in sorted(keys)}
        stats=dict(n=len(x),gpu_ms=distribution(x),mean_ms=means,
                   runs=[distribution(part) for part in x.reshape(6,-1)])
        out[names[k]]=stats
        if root.name=="advanced" and k!=6:
            draws={int(s.split()[0]):list(map(int,s.split()[1:])) for s in lines("draw67")}
            counts=np.array([draws[60000+100*k+t] for t in range(4)])
            if counts.shape!=(4,3) or counts.min()<=0:
                raise ValueError("Invalid forward counts")
            stats["primitives_vs_ps"]=counts.tolist()
        if not b:
            ps=[rows[(6*len(ids)+ids.index(k))*32+i]["ps"] for i in range(8,32)]
            if min(ps)<=0:
                raise ValueError("Invalid invocation query")
            stats["ps"]=distribution(ps)
        scores=[]
        maps=[]
        for j,t in enumerate(range(4) if b else [16,17,28,29]):
            a,z=[cv2.imread(str(app/f"q{m}_{t}.png")) if b else read(app,m,t) for m in (0,k)]
            if a.shape!=z.shape or a.shape!=(1080,1920,3) or a.std()<1:
                raise ValueError("Invalid image")
            if k and not b:
                maps.append(check_map(app,k,t))
            if j%2==0:
                prev=None
            metric,prev=quality(*(cv2.cvtColor(v,cv2.COLOR_BGR2RGBA) for v in (a,z)),prev)
            scores.append(metric)
            if j==1:
                tile=np.hstack((z[355:515,740:960],z[735:895,200:420],
                                cv2.convertScaleAbs(cv2.absdiff(a,z)[355:515,740:960],alpha=8)))
                cv2.putText(tile,names[k],(6,20),0,.55,(255,255,255),1,cv2.LINE_AA)
                sheet.append(tile)
        if maps:
            stats["map_histograms"]=maps
        q={key:float(np.mean([r[key] for r in scores if key in r])) for key in
           ["mse","ssim","edge_mae","temporal_mae","stable_flicker"]}
        q["psnr"]=float(10*np.log10(65025/q["mse"])) if q["mse"] else None
        q["max_rgb"]=max(r["max_rgb"] for r in scores)
        stats["quality"]=q
        stats["delta_p95_ms"]=out["native"]["gpu_ms"]["p95"]-stats["gpu_ms"]["p95"]
        print(names[k],*[round(y,4) for y in (x.mean(),stats["gpu_ms"]["p95"],q["ssim"],q["edge_mae"],q["temporal_mae"],q["psnr"] or 0)])
    if not cv2.imwrite(str(root/"crops.png"),np.vstack(sheet)):
        raise IOError("PNG failed")
    (root/"summary.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
