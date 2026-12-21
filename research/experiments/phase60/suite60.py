"""Flip source, independent pressure and WGC ablations. No game access."""
import ctypes as ct
from datetime import datetime, UTC
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from time import sleep, process_time

import numpy as np
import openvino as ov

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase59"))
from pressure import old, ROOT, check, watchdog, distribution
from suite59 import analyze

BUILD=ROOT/"build/research60"
ORDER="ABGCDEHKFLIJ"
WINDOW=2400


def build():
    subprocess.run(["cmake","-S",HERE,"-B",BUILD,"-A","x64",f"-DOpenVINO_DIR={old.LIB.parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",BUILD,"--config","Release","--parallel","2"],check=True)
    with os.add_dll_directory(str(old.LIB)):
        dll=ct.CDLL(str(BUILD/"Release/external60.dll"))
    for name in ("compile56","init56","extraInit","fractionDevice","setup58","setup60",
                 "launch58","stop58","window60","isolated60"):
        getattr(dll,name).restype=ct.c_char_p
    dll.close60.restype=dll.cancel55.restype=None
    dll.clock56.restype=ct.c_double
    dll.window60.argtypes=[ct.c_void_p,ct.c_ulong,ct.c_int,ct.c_void_p,ct.c_void_p]
    check(dll.compile56(str(HERE.parent/"phase56/pipeline.hlsl")))
    old.BUILD=BUILD
    return dll


def setup(dll,report):
    old.setup(dll,report)
    op=ov.opset13
    data=op.parameter([1,4,360,640],np.float16)
    kernel=np.zeros((9,4,1,1),np.float16)
    for i in range(9):
        kernel[i,i%4]=.03125
    projection=op.convolution(data,op.constant(kernel),[1,1],[0,0],[0,0],[1,1])
    path=BUILD/"projection.xml"
    ov.serialize(ov.Model([projection],[data]),str(path))
    check(dll.setup60(bytes(path)))


def metrics(b):
    a,z=b["bounds"]
    source=np.array(b["source"])
    rows=source[(source[:,3]>=a)&(source[:,3]<z)]
    if len(rows)<3:
        raise ValueError("Missing source")
    start,submit,end,gpu=rows[:,1:5].T
    def dist(x):
        return distribution(x) if len(x) else None
    m=analyze(dict(mode="bypass" if b["mode"] in "ABG" else b["mode"],
                   bounds=b["bounds"],rows=b["rows"]),b["source"])
    # The older paint analyzer assumes 60 Hz. This source logs its actual due ticks.
    if "hz" in b:
        m["source_skips"]=sum(max(0,round(float(dt)*b["hz"]/1000)-1)
                              for dt in np.diff(rows[:,0]))
    m.update(fps=len(rows)*1000/(z-a),gpu=dist(gpu[gpu>=0]),cpu_submit=dist(submit-start),
             source_present=dist(end-submit),dxgi_valid=int(sum(rows[:,6]==0)),
             dxgi_distinct=len(set(rows[rows[:,6]==0,7])),cpu_ms=b["cpu_ms"])
    if b.get("compute"):
        req=np.array(b["compute"])
        req=req[(req[:,0]>=a)&(req[:,0]<z)]
        m.update(request=dist(req[:,1]-req[:,0]),requests=len(req))
    if b["rows"]:
        lo,hi=m["paint_ids"]
        r=np.array([v for v in b["rows"] if lo<=v[7]<=hi and v[16]<3]).T
        if len(r):
            if b["mode"]=="M":
                m.update(copy=None,replay_equal=b["replay_equal"])
            m.update(pack=dist(r[6][r[6]>0]),compose=dist(r[12][r[12]>0]),
                     swap_copy=dist(r[13][r[13]>0]),requests=int(sum(r[8]>0)),
                     to_ready=dist((r[14]-r[1])[r[14]>0]),
                     retire_wait=dist((r[14]-r[11])[r[11]>0]))
    if b.get("worker"):
        x,y,cost=np.array(b["worker"]).T
        mask=(x>=a)&(y<z)
        if not mask.any():
            raise ValueError("No concurrent worker frames")
        m.update(worker_fps=float(mask.sum()*1000/(z-a)),worker_gpu=dist(cost[mask]),
                 duty=float(cost[mask].sum()*100/(z-a)))
    return m


def block(dll,b,auth,*,capture=None):
    hz=b["hz"]
    mode=b["mode"]
    cmd=[BUILD/"Release/source60.exe",b.get("shader",HERE/"source.hlsl"),
         str(1920 if mode=="A" else 1280),str(b.get("source_rate",hz))]
    times=np.zeros(6)
    raw=np.zeros((256,18))
    data=np.zeros((16384,3))
    n=ct.c_int()
    if "launch_ms" in b:
        sleep(b["launch_ms"]/1000)
    auth()
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True) as child:
        line=child.stdout.readline().strip()
        if not line.isdigit():
            raise RuntimeError(f"Source unavailable, exit {child.wait(timeout=3)}")
        hwnd=int(line)
        loading=False
        try:
            if b["pressure"]:
                check(dll.launch58(1,100))
                loading=True
            cpu=process_time()
            if mode in "ABG":
                times[0]=dll.clock56()+250
                times[1]=times[0]+b.get("duration_ms",WINDOW)
                tick=1000/hz
                b["compute"]=[]
                for i in range(-int(250/tick),int((times[1]-times[0])*hz/1000)):
                    due=times[0]+tick*i
                    sleep(max(0,(due-dll.clock56())/1000))
                    auth()
                    if mode=="G" and dll.clock56()<due+tick:
                        r=old.Row()
                        check(dll.isolated60(i+16,r))
                        b["compute"].append(list(r)[4:7])
                sleep(max(0,(times[1]+100-dll.clock56())/1000))
            else:
                check((capture or dll.window60)(hwnd,child.pid,ord(mode),raw.ctypes.data,times.ctypes.data))
                b["interval_readback"]=times[4]
                if times[4]!=b.get("interval",4):
                    raise RuntimeError("Unexpected WGC interval")
                if mode=="M":
                    b["replay_equal"]=bool(times[5])
                    if not b["replay_equal"]:
                        raise RuntimeError("Missing replay check")
            b.update(cpu_ms=1000*(process_time()-cpu),bounds=times[:2].tolist(),
                     rows=raw[:int(times[2])].round(6).tolist())
        finally:
            if child.poll() is None:
                ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),16,0,0)
            if loading:
                check(dll.stop58(ct.c_void_p(data.ctypes.data),ct.byref(n)))
                b["worker"]=data[:n.value].round(5).tolist()
            try:
                out,_=child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
            b["source"]=[list(map(float,x.split())) for x in out.splitlines()]
        if child.returncode:
            raise RuntimeError(f"Renderer exit {child.returncode}")
    auth()
    b["metrics"]=metrics(b)
    m=b["metrics"]
    print(hz,b["pressure"],mode,round(m["fps"],1),m.get("useful"),flush=True)


def run(root,conditions,order,tag,rng=None):
    if (root/(tag+".json.gz")).exists():
        raise FileExistsError("Use a new results directory")
    report=dict(status="building",openvino=ov.__version__,cases=[],window_ms=WINDOW)
    dll=None
    def save():
        with gzip.open(root/(tag+".json.gz"),"wt") as stream:
            json.dump(report,stream,allow_nan=False)
        compact=[dict(hz=b["hz"],pressure=b["pressure"],mode=b["mode"],**b["metrics"])
                 for case in report["cases"] for b in case["blocks"] if "metrics" in b]
        (root/(tag+".json")).write_text(json.dumps(compact,indent=1,allow_nan=False))
    try:
        dll=build()
        report["status"]="running"
        for hz,busy in conditions:
            if report["cases"]:
                sleep(25)
            case=dict(blocks=[])
            report["cases"].append(case)
            with watchdog(dll,case,report.get("luids")) as auth:
                if "device" not in report:
                    setup(dll,report)
                for mode in order:
                    b=dict(mode=mode,hz=hz,pressure=busy)
                    if rng is not None:
                        b["launch_ms"]=rng.random()*1000/hz
                    case["blocks"].append(b)
                    block(dll,b,auth)
            case["complete"]=True
            save()
        report["status"]="completed"
    except (Exception,KeyboardInterrupt) as e:
        report.update(status="stopped",error=str(e) or type(e).__name__)
        print(report["error"],file=sys.stderr)
        raise
    finally:
        if dll:
            dll.close60()
        save()


def optimize(root):
    run(root,[(60,False),(60,True)],"JMMJJM","fence")


def main():
    from compare60 import summarize
    root=ROOT/f"results/phase60_{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    run(root,[(60,False),(60,True),(30,False),(45,False)],ORDER+ORDER[::-1],"matrix")
    summarize(root,"matrix")
    sleep(25)
    optimize(root)
    summarize(root,"fence")


if __name__=="__main__":
    main()
