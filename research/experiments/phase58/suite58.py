"""Controlled, bounded external reconstruction and concurrent renderer study."""
import ctypes as ct
from datetime import datetime, UTC
import json
import os
from pathlib import Path
import subprocess
import sys
from time import sleep, process_time, perf_counter

import cv2
import numpy as np
import openvino as ov

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"phase57"))
import suite57 as prev
from analysis58 import summarize
from suite57 import ROOT, LIB, MODEL, FX, fit, SEQUENCE, check, watchdog, distribution

BUILD = ROOT/"build/research58"
MODES = ("native1080", "native720", "linear", "sharp", "direct", "shared1", "shared2", "hybrid")
TICK = 1000/60
Row = ct.c_double*8


def build():
    subprocess.run(["cmake","-S",HERE,"-B",BUILD,"-A","x64",f"-DOpenVINO_DIR={LIB.parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",BUILD,"--config","Release"],check=True)
    with os.add_dll_directory(str(LIB)):
        dll = ct.CDLL(str(BUILD/"Release/external58.dll"))
    for name in ("compile56","init56","extraInit","fractionDevice","setup58","launch58","stop58",
                 "start58","retire58","snap58","window58"):
        getattr(dll,name).restype = ct.c_char_p
    dll.close58.restype = dll.cancel55.restype = None
    dll.clock56.restype = ct.c_double
    dll.snap58.argtypes = [ct.c_int,ct.c_void_p]
    dll.window58.argtypes = [ct.c_void_p,ct.c_ulong,ct.c_int,ct.c_void_p,ct.c_void_p]
    check(dll.compile56(str(HERE.parent/"phase56/pipeline.hlsl")))
    return dll


def sharp(low):
    def phase(n):
        p=(np.arange(n,dtype=np.float32)+.5)*(2/3)-.5
        f=p-np.floor(p)
        return np.floor(p)+.5*(f+f*f*(3-2*f))
    x,y=np.meshgrid(phase(low.shape[1]*3//2),phase(low.shape[0]*3//2))
    return cv2.remap(low,x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)


def game_fit():
    # Same fixed feature extractor. Fit to point-sampled vector art at two pixel grids.
    rng=np.random.default_rng(58)
    X,Y=[],[]
    for _ in range(8):
        shapes=rng.uniform([0,0,1,1,-1,0],[378,212,95,42,1,1],(150,6))
        def raster(scale):
            y,x=np.mgrid[:int(216*scale),:int(384*scale)]
            u,v=(x+.5)/scale,(y+.5)/scale
            z=np.full(x.shape,.28,np.float32)
            for a,b,w,h,s,c in shapes:
                z[(v>=b)&(v<b+h)&(u>=a+s*(v-b))&(u<a+w+s*(v-b))]=c
            return z
        low=raster(2/3)
        residual=raster(1)-sharp(low)
        X.append(fit.features(low)[1:-1,1:-1].reshape(-1,16))
        Y.append(residual.reshape(72,3,128,3).transpose(0,2,1,3)[1:-1,1:-1].reshape(-1,9))
    x,y=np.concatenate(X).astype(float),np.concatenate(Y).astype(float)
    return np.linalg.solve(x.T@x+.1*np.eye(16),x.T@y).T.astype(np.float16)


def setup(dll,report):
    core=ov.Core()
    report["luids"]={}
    for device in ("GPU","NPU"):
        try:
            report["luids"][device]=core.get_property(device,"DEVICE_LUID")
        except RuntimeError:
            pass
    old,new=fit.fit(),game_fit()
    paths=[BUILD/"photo.xml",BUILD/"game.xml"]
    for path,weights in zip(paths,(old,new)):
        ov.serialize(fit.network(weights),str(path))
    report.update(photo=old.tolist(),game=new.tolist())
    ms=ct.c_double()
    check(dll.init56(bytes(MODEL),ct.byref(ms)))
    constants=",".join(f"{float(x):.10f}" for x in old.flat).encode()
    check(dll.extraInit(FX,str(prev.HERE/"fractional.hlsl"),constants,bytes(paths[0]),ct.byref(ms)))
    check(dll.setup58(str(HERE/"hybrid.hlsl"),FX,*map(bytes,paths)))
    report["device"]=dll.fractionDevice().decode()
    if report["device"].split(".")[0]!="NPU":
        raise RuntimeError("NPU required")


def replay(dll,mode,n,authorize,snapshot=False):
    queue=[]
    raw=[]
    images=[]
    def retire():
        i,slot,row=queue.pop(0)
        if mode>=5:
            check(dll.retire58(mode,i,slot,row))
        raw.append(list(row))
        if snapshot:
            pixels=np.empty((720,1280,4) if mode==1 else prev.FRAME,np.uint8)
            check(dll.snap58(mode,pixels.ctypes.data))
            images.append(pixels)
    for i in range(n):
        authorize()
        scene,pos=SEQUENCE[i%len(SEQUENCE)]
        slot=i%2 if mode==6 else 0
        row=Row()
        check(dll.start58(mode,i,scene,pos,slot,row))
        queue.append((i,slot,row))
        if mode!=6 or len(queue)==2:
            retire()
    while queue:
        retire()
    return np.asarray(raw),images


def quality(dll,case,authorize,root):
    refs=None
    for mode in (0,4,5,6,3,2,7):
        _,images=replay(dll,mode,len(SEQUENCE),authorize,snapshot=True)
        if mode==0:
            refs=images
        if mode==4:
            direct=images
        if mode==5:
            shared=images
            case["gpu_npu_max_error"]=max(int(cv2.absdiff(x,y).max()) for x,y in zip(direct,shared))
            if case["gpu_npu_max_error"]>1:
                raise ValueError("Direct versus shared mismatch")
        if mode==6 and any(not np.array_equal(x,y) for x,y in zip(images,shared)):
            raise ValueError("Q2 ownership mismatch")
        prev_delta=None
        for j,image in enumerate(images):
            if j in (3,8):
                tag=f"{j}_{MODES[mode]}"
                if not cv2.imwrite(str(root/(tag+".png")),cv2.cvtColor(image,cv2.COLOR_RGBA2BGR)):
                    raise OSError("PNG write")
            if mode:
                scores,prev_delta=prev.quality(refs[j],image,prev_delta)
                scores["hud_mae"]=float(abs(prev_delta[:72,:420]).mean())
                scores["rgb_mae"]=float(cv2.absdiff(refs[j][:,:,:3],image[:,:,:3]).mean())
                case.setdefault(MODES[mode],[]).append(scores)


def stats(raw):
    a,render,pack,wait,submit,done,compose,end=raw.T
    if np.any(end<a) or np.any(np.diff(end)<=0):
        raise ValueError("Invalid ordered completion")
    return dict(wall=distribution(end-a),gpu=distribution(render+pack+compose),
                period=distribution(np.diff(end)),source_gpu=distribution(render),
                npu=distribution(done-submit) if np.all(submit) else None,
                late=int(sum(end-a>TICK)),fps=len(a)*1000/(end[-1]-a[0]))


def sweep(dll,case,authorize,kind):
    for pressure in ([0,25,50,75,90,100] if kind==1 else [25,50,75,90,100]):
        rec=dict(target=pressure,blocks=[])
        case["levels"].append(rec)
        data=np.empty((16384,3),np.float64)
        n=ct.c_int()
        authorize()
        if pressure:
            check(dll.launch58(kind,pressure))
        try:
            sleep(.055)
            for direction in (1,-1):
                if pressure:
                    begin=dll.clock56()
                    sleep(.055)
                    rec.setdefault("alone",[]).append([begin,dll.clock56()])
                for mode in list(range(8))[::direction]:
                    replay(dll,mode,3,authorize)
                    cpu=process_time()
                    rows,_=replay(dll,mode,24,authorize)
                    cpu=(process_time()-cpu)*1000
                    rec["blocks"].append(dict(mode=MODES[mode],cpu_process_ms=cpu,
                        rows=rows.round(5).tolist(),**stats(rows)))
            if pressure in (0,100):
                # Independent 60 Hz deadline probe, Q1. No catch-up or neural reuse.
                rec["paced"]=[]
                for mode in (4,5,7,7,5,4):
                    replay(dll,mode,3,authorize)
                    start=dll.clock56()
                    rows=[]
                    for i in range(12):
                        target=start+i*TICK
                        wait=target-dll.clock56()
                        if wait>0:
                            sleep(wait/1000)
                        if dll.clock56()>=target+TICK:
                            continue
                        authorize()
                        row=Row()
                        check(dll.start58(mode,i,*SEQUENCE[i],0,row))
                        if mode>=5:
                            check(dll.retire58(mode,i,0,row))
                        rows.append([i,target,*list(row)])
                    rec["paced"].append(dict(mode=MODES[mode],rows=rows,
                        useful=sum(r[-1]<=r[1]+TICK for r in rows)))
            print(kind,pressure,flush=True)
        finally:
            if pressure:
                check(dll.stop58(ct.c_void_p(data.ctypes.data),ct.byref(n)))
                rec["renderer"]=data[:n.value].round(5).tolist()
                if not len(rec["renderer"]) or any(not any(
                        b["rows"][0][0]<r[1] and r[0]<b["rows"][-1][7]
                        for r in rec["renderer"]) for b in rec["blocks"]):
                    raise RuntimeError("Missing renderer coverage")


def marker(image):
    bits=image[84,19:595:18,0]>128
    word=sum(int(b)<<i for i,b in enumerate(bits))
    if word>>16!=(word&65535)^65535:
        raise ValueError("Invalid fixture marker")
    return word&65535


def external(dll,case,authorize):
    authorize()
    args=[BUILD/"Release/fixture58.exe","--fixture-source","--width","1280","--height","720",
          "--fps","60","--seconds","6"]
    with subprocess.Popen(args,stdout=subprocess.PIPE,text=True) as child:
        try:
            line=child.stdout.readline()
            if not line.startswith("Fixture HWND: "):
                raise RuntimeError("Fixture did not open: "+line)
            hwnd=int(line.split()[-1])
            raw=np.zeros((64,10),np.float64)
            pair=np.empty((2,*prev.FRAME),np.uint8)
            reason=dll.window58(hwnd,child.pid,len(raw),raw.ctypes.data,pair.ctypes.data)
            case["raw"]=raw[raw[:,9]>0].round(5).tolist()
            check(reason)
            first,last=map(marker,pair)
            if first>=last:
                raise ValueError("Frozen or reversed fixture")
            case.update(markers=[first,last],wall=distribution(raw[3:-1,9]-raw[3:-1,0]))
        finally:
            if child.poll() is None and 'hwnd' in locals():
                ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),16,0,0)
            try:
                child.wait(timeout=7)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
        if child.returncode:
            raise RuntimeError(f"Fixture exit {child.returncode}")


def main():
    root=ROOT/f"results/phase58_{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    report=dict(openvino=ov.__version__,sequence=SEQUENCE,stats=["mean","p50","p95","p99"],
                cases=[],energy_per_useful_frame=None,status="building")
    dll=None
    def save():
        (root/"report.json").write_text(json.dumps(report,allow_nan=False)+"\n")
    try:
        cv2.setNumThreads(1)
        dll=build()
        for name in ("quality","compute","memory","external"):
            if report["cases"]:
                sleep(25)
            print(name,flush=True)
            case=dict(name=name,levels=[])
            report["cases"].append(case)
            report["status"]=name
            save()
            with watchdog(dll,case,report.get("luids")) as authorize:
                if name=="quality":
                    setup(dll,report)
                    quality(dll,case,authorize,root)
                elif name=="external":
                    external(dll,case,authorize)
                else:
                    sweep(dll,case,authorize,1 if name=="compute" else 2)
            case["complete"]=True
            save()
        report["status"]="completed"
        (root/"comparison.json").write_text(json.dumps(summarize(report),indent=2,allow_nan=False)+"\n")
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        report.update(stage=report["status"],status="stopped",error=str(exc) or type(exc).__name__)
        print(report["error"],file=sys.stderr)
        return 1
    finally:
        save()
        if dll:
            dll.close58()


if __name__=="__main__":
    sys.exit(main())
