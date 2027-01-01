"""Reduce the six matched runs and independent quality frames."""
from pathlib import Path
from collections import defaultdict
import json
import gzip
import cv2
import numpy as np

MODES = ["native","half","2x2","quarter_axis","4x4","balanced","conservative","aggressive"]


def summarize(root, images=None):
    rows = defaultdict(dict)
    host = (root/"host66.txt").read_text().splitlines()
    if host[-1]!="done" or "Arc" not in host[0] or "DirectX12" not in host[0]:
        raise ValueError("Wrong adapter or incomplete run")
    expected = [(p,k,1920,1080) for p in range(7) for k in
                (range(8) if p%2==0 else reversed(range(8)))]
    if [tuple(map(int,line.split())) for line in host[1:-1] if not line.startswith("t ")] != expected:
        raise ValueError("Invalid order or size")
    for line in host:
        if line.startswith("t "):
            _,key,value=line.split()
            rows[int(key)]["host"]=float(value)
    trace=root/"gpu66.txt.gz"
    text=gzip.decompress(trace.read_bytes()).decode() if trace.exists() else (root/"gpu66.txt").read_text()
    for line in text.splitlines():
        key,label,value=line.split()
        if label in ("WholeFrame","Forward","ZPrePass","Transparencies","ASSAO","TonemapAndPostFX","DepthOfField","CMAA2"):
            if label in rows[int(key)]:
                raise ValueError("Duplicate GPU scope")
            rows[int(key)][label]=float(value)
    results={}
    sheets=[]
    for k,name in enumerate(MODES):
        group=[rows[p*10000+k*100+i] for p in range(6) for i in range(12)]
        x=np.array([a["WholeFrame"] for a in group])
        if not np.all(np.isfinite(x) & (x>0)) or not all(
                {"Forward","ZPrePass","host","TonemapAndPostFX"} <= row.keys() for row in group):
            raise ValueError("Invalid timing")
        means={key:float(np.mean([a[key] for a in group])) for key in group[0]}
        stats=dict(mean_ms=means,p50_p95_p99_ms=np.percentile(x,[50,95,99],method="inverted_cdf").tolist(),
                   run_means=x.reshape(6,12).mean(1).tolist(),host_loop_hz=1000/means["host"])
        results[name]=stats
        if images:
            scores=[]
            prev=None
            for i in range(3):
                a,b=[cv2.imread(str(images/f"q{m}_{i}.png")) for m in (0,k)]
                if a.shape!=b.shape or a.shape!=(1080,1920,3):
                    raise ValueError("Wrong capture size")
                from suite65 import quality
                metric,prev=quality(*(cv2.cvtColor(z,cv2.COLOR_BGR2RGBA) for z in (a,b)),prev)
                scores.append(metric)
                if i==1:
                    tile=np.hstack((b[355:515,740:960],b[735:895,200:420],
                                    cv2.convertScaleAbs(cv2.absdiff(a,b)[355:515,740:960],alpha=8)))
                    cv2.putText(tile,name,(6,20),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),1,cv2.LINE_AA)
                    sheets.append(tile)
            q={key:float(np.mean([z[key] for z in scores if key in z])) for key in
               ("mse","ssim","edge_mae","temporal_mae")}
            q["psnr"]=float(10*np.log10(65025/q["mse"])) if q["mse"] else None
            stats["quality"]=q
    if images and not cv2.imwrite(str(root/"crops.png"),np.vstack(sheets)):
        raise IOError("PNG failed")
    return results


if __name__=="__main__":
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"phase65"))
    print(json.dumps(summarize(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None),indent=2))
