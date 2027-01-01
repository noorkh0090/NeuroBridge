"""Phase 55 Add chains, Q1, FP16 wire bytes. Packed sizes are transport controls."""
from pathlib import Path
import ctypes as ct
import json
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase55"))
from suite55 import build, watchdog, check, batch, ov

LABELS="queue fill produce npu consume wait_g wait_n wait_return GN NG chain response verify".split()


def stats(x):
    return dict(mean=float(np.mean(x)),n=len(x),**{
        f"p{i}":float(np.percentile(x,i,method="inverted_cdf")) for i in (50,95,99)})


def measure(root):
    dll=build()
    case=dict(openvino=ov.__version__,python=sys.version.split()[0],rows=[],complete=False,
              labels=LABELS)
    try:
        with watchdog(dll,case) as safe:
            safe()
            check(dll.init55())
            for w,h in [(240,135),(480,270),(960,540),(1920,1080)]:
                for label,cols in [("packed_byte_equivalent",w//2),("fp16",w),("four_planes_equivalent",4*w)]:
                    safe()
                    times=(ct.c_double*2)()
                    check(dll.prepare55(h,cols,times))
                    row=dict(size=[w,h],layout=label,bytes_per_edge=2*h*cols,
                             compiled_ms=list(times),devices=dll.devices55().decode(),runs=[])
                    case["rows"].append(row)
                    for i,shared in enumerate((0,1,1,0,0,1)):
                        safe()
                        check(dll.bind55(b"GNG",shared,1))
                        batch(dll,3,0)
                        a,elapsed,_=batch(dll,10,10*i+3)
                        if not np.isfinite(a).all() or np.any(a[:,10]<=0):
                            raise ValueError("Invalid timings")
                        row["runs"].append(dict(shared=bool(shared),verified=10,negative=3,
                                                 elapsed_ms=elapsed,ms=a.tolist()))
                    for shared,key in enumerate(("staged","shared")):
                        all_ms=np.vstack([r["ms"] for r in row["runs"] if r["shared"]==shared])
                        row[key]={k:stats(v) for k,v in zip(LABELS,all_ms.T)}
                    print(label,w,row["staged"]["chain"]["mean"],row["shared"]["chain"]["mean"],flush=True)
        case["complete"]=True
    except (Exception,KeyboardInterrupt) as exc:
        case["stop"]=str(exc) or type(exc).__name__
        raise
    finally:
        dll.close55()
        (root/"links.json").write_text(json.dumps(case,allow_nan=False)+"\n")
