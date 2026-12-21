"""Run Phase 61 only on the owned flip-model window."""
import ctypes as ct
import gzip
import json
import os
import random
import subprocess
from time import sleep

import cv2
import numpy as np
import openvino as ov

import fence
from fence import HERE,base
from report61 import reduce_log
import model

BUILD=base.ROOT/"build/research61"
MODES="BFJNOP"
LABELS=dict(zip(MODES,("bypass","Sharp","dense","GPU selector","NPU selector","steep")))
check=base.check


def build(src=HERE):
    subprocess.run(["cmake","-S",src,"-B",BUILD,"-A","x64",
                    f"-DOpenVINO_DIR={base.old.LIB.parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",BUILD,"--config","Release","--target","guide61"],check=True)
    with os.add_dll_directory(str(base.old.LIB)):
        dll=ct.CDLL(str(BUILD/"Release/guide61.dll"))
    for name in ("compile56","init56","extraInit","fractionDevice","setup58","setup60",
                 "launch58","stop58","init61","window61","image61"):
        getattr(dll,name).restype=ct.c_char_p
    dll.window61.argtypes=[ct.c_void_p,ct.c_ulong,ct.c_int,ct.c_void_p,ct.c_void_p]
    dll.image61.argtypes=[ct.c_int,ct.c_void_p,ct.c_void_p]
    dll.close61.restype=dll.cancel55.restype=None
    dll.clock56.restype=ct.c_double
    check(dll.compile56(str(HERE.parent/"phase56/pipeline.hlsl")))
    base.BUILD=base.old.BUILD=BUILD
    return dll


def setup(dll,report):
    base.setup(dll,report)
    weights=model.fit()
    report["weights"]=[w.tolist() for w in weights]
    constants=",".join(f"{float(v):.12f}" for w in weights for v in w.flat).encode()
    path=BUILD/"guide.xml"
    ov.serialize(model.network(weights),str(path))
    info=(ct.c_double*5)()
    check(dll.init61(str(HERE/"guide.hlsl"),constants,bytes(path),info))
    report["compact_in_out_dense_in_out_compile_ms"]=list(info)
    if list(info[:4])!=[115200,115200,1843200,4147200]:
        raise ValueError("Unexpected logical tensor sizes")


def quality(dll,case,auth,root):
    case["images"]=[]
    for name in ("grove","canyon","chelsea"):
        prev={}
        for j in range(4):
            low,ref=model.heldout(name,j)
            gpu=None
            for mode in MODES[1:]:
                auth()
                pixels=np.empty_like(ref)
                check(dll.image61(ord(mode),low.ctypes.data,pixels.ctypes.data))
                metrics,delta=base.old.prev.quality(ref,pixels,prev.get(mode))
                prev[mode]=delta
                if mode=="N":
                    gpu=pixels
                if mode=="O":
                    error=cv2.absdiff(pixels,gpu)[:,:,:3]
                    metrics.update(max_rgb=int(error.max()),mean_rgb=float(error.mean()))
                    if metrics["max_rgb"]>3 or metrics["mean_rgb"]>.1:
                        raise ValueError(f"Selector mismatch {metrics}")
                if name=="grove":
                    metrics.update(hud=float(abs(delta[:78,:268]).mean()),
                                   foliage=float(abs(delta[80:450]).mean()),
                                   wires=float(abs(delta[450:648]).mean()))
                case["images"].append(dict(name=name,index=j,mode=mode,**metrics))
                if j==1:
                    if name=="grove":
                        patch=pixels[:648,:480]
                    else:
                        patch=pixels[:216,:384]
                    if not cv2.imwrite(str(root/f"{name}_{mode}.png"),cv2.cvtColor(patch,cv2.COLOR_RGBA2BGR)):
                        raise OSError("Could not save crop")
            if j==1:
                h,w=patch.shape[:2]
                if not cv2.imwrite(str(root/f"{name}_reference.png"),cv2.cvtColor(ref[:h,:w],cv2.COLOR_RGBA2BGR)):
                    raise OSError("Could not save reference")


def plans():
    # Change one capture variable per screen using Sharp. Keep all other comparisons at control settings.
    yield "validation",60,False,[],2400
    screen=[(4,4,0),(2,4,0),(4,1,0),(4,4,1)]
    yield "capture",60,False,[("F",*s) for s in screen+screen[::-1]],2400
    for hz in (60,45,30):
        for load in (False,True):
            yield "matrix",hz,load,[(m,4,4,0) for m in MODES+MODES[::-1]],2400
    yield "confirm",60,True,[(m,4,4,0) for m in "FJNOONJF"],3500


def confirmation():
    # Rotate the three settings so each occupies every position once.
    a,b,c=("F",4,4,0),("F",2,4,0),("F",4,4,1)
    yield "queue",60,False,[a,b,c,b,c,a,c,a,b],3500


def run(root,queue=False):
    tag="queue" if queue else "guidance"
    output=root/(tag+".json.gz")
    if output.exists():
        raise FileExistsError("Use a fresh results directory")
    cv2.setNumThreads(1)
    rng=random.Random(612 if queue else 611)
    dll=build()
    report=dict(openvino=ov.__version__,modes=LABELS,cases=[],status="running")
    def save():
        with gzip.open(output,"wt") as stream:
            json.dump(report,stream,allow_nan=False)
    try:
        for stage,hz,load,order,duration in (confirmation() if queue else plans()):
            if report["cases"]:
                sleep(25)
            case=dict(stage=stage,hz=hz,pressure=load,blocks=[])
            report["cases"].append(case)
            print(stage,hz,load,flush=True)
            with base.watchdog(dll,case,report.get("luids")) as auth:
                if queue:
                    base.setup(dll,report)
                elif stage=="validation":
                    setup(dll,report)
                    quality(dll,case,auth,root)
                for mode,pool,interval,tight in order:
                    b=dict(mode=mode,hz=hz,pressure=load,pool=pool,interval=interval,
                           tight=tight,duration_ms=duration,launch_ms=rng.random()*1000/hz)
                    case["blocks"].append(b)
                    def capture(hwnd,pid,code,rows,times):
                        data=(ct.c_double*6).from_address(times)
                        data[:4]=pool,interval,tight,duration
                        return dll.window61(hwnd,pid,code,rows,times)
                    base.block(dll,b,auth,capture=capture)
                    with gzip.open(root/"checkpoint.json.gz","wt",compresslevel=1) as stream:
                        json.dump(case,stream,allow_nan=False)
            case["complete"]=True
            save()
            (root/"checkpoint.json.gz").unlink(missing_ok=True)
        report["status"]="completed"
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="stopped",error=str(exc) or type(exc).__name__)
        raise
    finally:
        dll.close61()
        save()
        reduce_log(root,tag)


def main():
    folder=fence.directory()
    fence.run(folder)
    reduce_log(folder,"fence")
    sleep(25)
    run(folder)
    sleep(25)
    run(folder,queue=True)


if __name__=="__main__":
    main()
