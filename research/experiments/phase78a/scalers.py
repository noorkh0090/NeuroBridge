"""Guarded isolated GPU comparison using read-only AMD FSR1 source. No capture."""
import argparse
import ctypes as ct
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import cv2
import numpy as np
import openvino as ov

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path[:0]=[str(HERE.parent/f"phase{i}") for i in (61,66)]
import model
from model import base
import native_tools

AMD = {
    "ffx_a.h":"f60e2722fcd13989523b9164d776ab382b3692791767f3bf8bb19967f763f3fb",
    "ffx_fsr1.h":"93c3922362ea7fc99cbcc698ca30c98de4f8c246d1fbb0b09e015ddef38ce3a5",
}
FILTERS=("sharp","easu")
SCENES=("grove","canyon","chelsea")


def prepare(headers,work):
    """Compile only the audited R29 pair. No upstream build scripts."""
    for name,digest in AMD.items():
        data=(headers/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError(f"Unreviewed {name}. Provide R29 ffx-fsr using --headers.")
        (work/name).write_bytes(data)
    source=work/"easu.hlsl"
    source.write_bytes((HERE/source.name).read_bytes())
    return source


def build():
    lib=Path(ov.__file__).parent
    folder=native_tools.configure(HERE,ROOT/"build/scaler78",lib/"cmake")
    subprocess.run(["cmake","--build",folder,"--config","Release","--parallel","1",
                    "--target","scaler78"],check=True)
    with os.add_dll_directory(str(lib/"libs")):
        dll=ct.CDLL(str(folder/"Release/scaler78.dll"))
    dll.setup78.argtypes=[ct.c_wchar_p,ct.c_wchar_p]
    dll.source78.argtypes=[ct.c_uint,ct.c_void_p]
    dll.draw78.argtypes=[ct.c_uint,ct.c_void_p,ct.c_void_p]
    dll.setup78.restype=dll.source78.restype=dll.draw78.restype=ct.c_char_p
    dll.cancel55.restype=dll.release78.restype=None
    return dll


def sample(dll,width,check,result,out):
    pixels=np.empty((1080,1920,4),np.uint8)
    clock=(ct.c_double*2)()
    def upload(image):
        check()
        if image.shape!=(width*9//16,width,4) or image.dtype!=np.uint8 or not image.flags.c_contiguous:
            raise ValueError("Expected packed RGBA8")
        base.check(dll.source78(width,image.ctypes.data))

    def draw(k,copy=False):
        check()
        base.check(dll.draw78(k,pixels.ctypes.data if copy else None,clock))
        if not np.isfinite(clock[0]) or clock[0]<=0:
            raise ValueError("Invalid GPU timing")
        return clock[0]

    # Color order, edges, dispatch coverage, then exact replays on changing images.
    solid=np.full((width*9//16,width,4),(19,125,204,255),np.uint8)
    upload(solid)
    for k in (0,1):
        draw(k,True)
        if np.max(cv2.absdiff(pixels,solid[0,0].astype(np.float64).reshape(4,1)))>1:
            raise ValueError("Nonuniform, uncovered or incorrectly mapped output")
    result["flat_color_checked"]=True
    for name in SCENES:
        prev={}
        for j in range(4):
            low,ref=model.heldout(name,j)
            if width==1600:
                low=cv2.resize(ref,(1600,900),interpolation=cv2.INTER_AREA)
            upload(low)
            if j==0:
                for _ in range(3):
                    for k in (0,1):
                        draw(k)
            for step in range(4):
                pair=[None,None]
                first=(step+j)%2
                for k in (first,1-first):
                    pair[k]=draw(k)
                result["pairs"].append(dict(scene=name,frame=j,first=first,ms=pair))
            for k,mode in enumerate(FILTERS):
                draw(k,True)
                digest=hashlib.sha256(pixels).hexdigest()
                draw(k,True)
                if hashlib.sha256(pixels).hexdigest()!=digest or pixels[:,:,3].min()!=255:
                    raise ValueError("Inconsistent GPU replay or alpha")
                values,delta=base.old.prev.quality(ref,pixels,prev.get(k))
                prev[k]=delta
                if name=="grove":
                    values.update(hud=float(abs(delta[:78,:268]).mean()),
                                  foliage=float(abs(delta[80:450]).mean()),
                                  wires=float(abs(delta[450:648]).mean()))
                    if j==1:
                        crop=cv2.cvtColor(pixels[:216,:384],cv2.COLOR_RGBA2BGR)
                        if not cv2.imwrite(str(out/f"{width}_{mode}.png"),crop):
                            raise OSError("Could not write comparison crop")
                result["quality"].append(dict(scene=name,frame=j,mode=mode,sha256=digest,**values))
    result["gpu_ms"]={m:base.distribution([p["ms"][k] for p in result["pairs"]])
                      for k,m in enumerate(FILTERS)}


def run(headers,build_only):
    cv2.setNumThreads(1)
    dll=build()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as temp:
        shader=prepare(headers,Path(temp))
        if build_only:
            return
        root=ROOT/datetime.now(UTC).strftime("results/phase78a_scaler_%Y%m%dT%H%M%S.%fZ")
        root.mkdir()
        print(root.name,flush=True)
        data=dict(complete=False,headers=AMD,openvino=ov.__version__,target=[1920,1080],
                  gpu_ms_order=["mean","p50","p95","p99"],filters=FILTERS,cases=[])
        try:
            for width in (1280,1600):
                time.sleep(25)
                case=dict(width=width,quality=[],pairs=[])
                data["cases"].append(case)
                with base.watchdog(dll,case) as check:
                    check()
                    if width==1280:
                        base.check(dll.setup78(str(HERE.parent/"phase63/sharp.hlsl"),str(shader)))
                    sample(dll,width,check,case,root)
                print(width,case["gpu_ms"],flush=True)
            data["complete"]=True
        except BaseException as e:
            data["error"]=type(e).__name__+": "+str(e).replace(str(ROOT),"<repo>")
            raise
        finally:
            dll.release78()
            (root/"scalers.json").write_text(json.dumps(data,indent=1,allow_nan=False)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headers",required=True,type=Path,help="R29 ffx-fsr directory")
    parser.add_argument("--build-only",action="store_true")
    args=parser.parse_args()
    run(args.headers,args.build_only)
