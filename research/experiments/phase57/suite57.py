"""One guarded Phase 57 campaign. No external window or game access."""
import ctypes as ct
from datetime import datetime, UTC
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep

import cv2
import numpy as np
import openvino as ov
import fractional as fit

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase56"))
from common56 import ROOT, MODEL, LIB, Row, check, watchdog, distribution
from suite56 import SEQUENCE, scores

BUILD = ROOT/"build/research57"
MODES = ("native","linear","cubic","sharp","espcn","block","fraction","direct")
SHADOWS = ("reference","raw","wide","cheap")
Vec = ct.c_double*8
FX = str(HERE/"effects.hlsl")
FRAME = (1080,1920,4)


def build():
    pin = json.loads(MODEL.with_name("provenance.json").read_text())["sha256"]
    if hashlib.sha256(MODEL.read_bytes()).hexdigest()!=pin:
        raise RuntimeError("ESPCN hash mismatch")
    subprocess.run(["cmake","-S",HERE,"-B",BUILD,"-A","x64",f"-DOpenVINO_DIR={LIB.parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",BUILD,"--config","Release"],check=True)
    with os.add_dll_directory(str(LIB)):
        dll = ct.CDLL(str(BUILD/"Release/workloads57.dll"))
    for name in ("compile56","init56","produce56","compose56","device56","shadowInit",
                 "shadowFrame","render57","audit57","extraInit","fractionDevice"):
        getattr(dll,name).restype = ct.c_char_p
    for name in ("cancel55","endShadow","end57"):
        getattr(dll,name).restype = None
    dll.memory56.restype = ct.c_size_t
    ptr = ct.c_void_p
    dll.render57.argtypes = [ct.c_int]*3+[ptr]*3
    dll.shadowFrame.argtypes = [ct.c_int,ct.c_int,ptr,ptr]
    dll.audit57.argtypes = [ptr]*3
    check(dll.compile56(str(HERE.parent/"phase56/pipeline.hlsl")))
    return dll,pin


def quality(ref, image, previous):
    values,delta = scores(ref,image,previous)
    gx = cv2.Sobel(delta,cv2.CV_32F,1,0)
    gy = cv2.Sobel(delta,cv2.CV_32F,0,1)
    values["gradient_mae"] = float(cv2.magnitude(gx,gy).mean())
    return values,delta


def save_images(root, tag, images, box):
    x,y,w,h = box
    for name, image in images.items():
        rgb = cv2.cvtColor(image,cv2.COLOR_RGBA2BGR)
        crop = cv2.resize(rgb[y:y+h,x:x+w],(4*w,4*h),interpolation=cv2.INTER_NEAREST)
        for suffix, pixels in (("",rgb),("_4x",crop)):
            if not cv2.imwrite(str(root/f"{tag}_{name}{suffix}.png"),pixels,[cv2.IMWRITE_PNG_COMPRESSION,4]):
                raise OSError("Could not save comparison")


def frame(dll, shadow, mode, index, row, image=None, source=None):
    dest = image.ctypes.data if image is not None else None
    if shadow:
        check(dll.shadowFrame(mode,index,row,dest))
    else:
        scene,pos = SEQUENCE[index%len(SEQUENCE)]
        check(dll.render57(mode,scene,pos,source.ctypes.data if source is not None else None,dest,row))


def summarize(data, shadow, elapsed):
    a = np.array(data).T
    gpu = a[0]+a[1] if shadow else a[:4].sum(axis=0)
    wall = a[2 if shadow else 7]
    parts = dict(gpu=gpu,wall=wall,render=a[0],fence=a[3 if shadow else 4])
    if shadow:
        parts["filter"] = a[1]
    else:
        parts.update(extract=a[1],reconstruct=a[2],scale=a[3])
        if a[5].any():
            parts.update(npu=a[5],submit_to_wait_return=a[6])
    if min(gpu)<=0 or min(wall)<=0 or not np.isfinite(a).all():
        raise RuntimeError("Invalid timestamps")
    misses = int((wall>1000/60).sum())
    neural = "npu" in parts
    return dict(ms={k:distribution(v) for k,v in parts.items()},frames=len(wall),
                wall_budget_misses=misses, completions_s=len(wall)/elapsed,
                neural_on_time=len(wall)-misses if neural else None,
                neural_on_time_s=(len(wall)-misses)/elapsed if neural else None)


def timing(dll, case, authorize, shadow=False):
    modes = SHADOWS if shadow else MODES
    for reverse in (False,True):
        for mode in (reversed(modes) if reverse else modes):
            idx = modes.index(mode)
            for i in range(3):
                authorize()
                frame(dll,shadow,idx,i,Vec())
            rows = [Vec() for _ in range(24)]
            start = perf_counter()
            for i,row in enumerate(rows):
                authorize()
                frame(dll,shadow,idx,i,row)
            elapsed = perf_counter()-start
            stats = summarize([list(r) for r in rows],shadow,elapsed)
            case["timing"].append(dict(mode=mode,reverse=reverse,working_set=dll.memory56(),**stats))
            print(mode,round(stats["ms"]["gpu"][0],3),flush=True)


def audit(dll, index, ref):
    row = Row()
    scene,pos = SEQUENCE[index]
    check(dll.produce56(6,index,scene,pos,0,ct.c_double(1e30),row))
    check(dll.compose56(6,index,0,ct.c_double(0),row))
    source = np.empty((720,1280,4),np.uint8)
    y = np.empty((360,640),np.float32)
    prediction = np.empty((720,1280),np.float32)
    check(dll.audit57(source.ctypes.data,y.ctypes.data,prediction.ctypes.data))
    reference_y = fit.luma(cv2.resize(source,(640,360),interpolation=cv2.INTER_AREA))*219/255+16/255
    error = float(np.max(abs(y-reference_y)))
    if not np.isfinite(prediction).all() or error>1e-5:
        raise ValueError(f"Luma contract {error}")
    delta = (prediction-cv2.resize(y,(1280,720)))*(65025/219)
    results = {}
    for gain in (0,.25,1):
        change = np.rint(delta*gain)
        if gain==.25:
            change = np.clip(change,-6,6)
        rgb = np.clip(source[:,:,:3].astype(np.float32)+change[:,:,None],0,255).astype(np.uint8)
        out = cv2.cvtColor(cv2.resize(rgb,(1920,1080)),cv2.COLOR_RGB2RGBA)
        results[str(gain)] = scores(ref,out,None)[0]
    return dict(max_input_error=error, clipped_fraction=float((abs(delta*.25)>6.5).mean()),
                mean_abs_delta=float(abs(delta).mean()),gain=results,frame=index)


def images(dll,case,authorize,root,shadow=False):
    names = SHADOWS if shadow else MODES
    history = {}
    imgs = {k:np.empty(FRAME,np.uint8) for k in names}
    # Held-out photographs translated on the native grid. Never part of the fit.
    sequences = ["shadow"] if shadow else ["scene",*fit.TEST]
    for seq in sequences:
        history.clear()
        if seq in fit.TEST:
            tile = fit.photo(seq)
            tiled = np.tile(tile,(6,6,1))
        for i in range(12 if seq=="scene" else 4):
            source = None
            if seq in fit.TEST:
                imgs["native"][:] = tiled[2*i:1080+2*i,5*i:1920+5*i]
                source = cv2.resize(imgs["native"],(1280,720),interpolation=cv2.INTER_AREA)
            ref = imgs[names[0]]
            for idx,name in enumerate(names):
                authorize()
                if idx or source is None:
                    frame(dll,shadow,idx,i,Vec(),imgs[name],source)
                if not idx:
                    if ref[:,:,:3].max()==0:
                        raise ValueError("Empty reference")
                    continue
                q, history[name] = quality(ref,imgs[name],history.get(name))
                entry = dict(sequence=seq,frame=i,mode=name,**q)
                case["quality"].append(entry)
                if name=="block":
                    entry["changed_pixels"] = int(np.any(imgs[name]!=imgs["espcn"],axis=2).sum())
                if name=="direct" and source is not None and i==0:
                    expected = fit.reference(source,case["_weights"])
                    diff = cv2.absdiff(imgs[name][:,:,:3],expected)
                    entry.update(cpu_max=int(diff.max()),cpu_mae=float(diff.mean()))
                    if diff.max()>3 or diff.mean()>.6:
                        raise ValueError(f"Reference mismatch {entry}")
                if name=="direct":
                    difference = cv2.absdiff(imgs[name],imgs["fraction"])
                    entry.update(npu_max=int(difference.max()),npu_mae=float(difference[:,:,:3].mean()))
                    if entry["npu_max"]>2 or entry["npu_mae"]>.1:
                        raise ValueError(f"Direct and NPU mismatch {entry}")
            if seq=="scene":
                case.setdefault("audit",[]).append(audit(dll,i,ref))
            if seq=="scene" and i==8:
                save_images(root,"reveal",imgs,(36,30,152,100))
            if seq=="shadow" and i==2:
                save_images(root,"light",imgs,(524,198,152,100))
            if seq=="canyon" and i==1:
                # Save one whole native photo tile rather than repeating it 25 times.
                save_images(root,"canyon",{k:v[216:432,384:768] for k,v in imgs.items()},(102,54,152,100))
            if seq=="scene" and i==3:
                for name,img in imgs.items():
                    region = cv2.cvtColor(img[600:700,605:757],cv2.COLOR_RGBA2BGR)
                    if not cv2.imwrite(str(root/f"foliage_{name}_4x.png"),
                                       cv2.resize(region,(608,400),interpolation=cv2.INTER_NEAREST)):
                        raise OSError("Crop save failed")

def main():
    now = datetime.now(UTC)
    root = ROOT/f"results/phase57_{now:%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    report = dict(utc=now.isoformat(),python=sys.version.split()[0],openvino=ov.__version__,
                  stats=["mean","p50","p95","p99"],cases=[],joules_per_frame=None,
                  status="building",warmup=3,sequence=SEQUENCE)
    dll = None

    def save():
        (root/"report.json").write_text(json.dumps(report,indent=1,allow_nan=False)+"\n")

    try:
        dll, report["espcn_sha256"] = build()
        cv2.setNumThreads(1)
        for stage in ("shadow","quality","replay"):
            if report["cases"]:
                sleep(25)
            case = dict(stage=stage,quality=[],timing=[])
            report["cases"].append(case)
            print(stage,flush=True)
            report["status"] = "gate"
            with watchdog(dll,case) as authorize:
                report["status"] = stage
                if stage=="shadow":
                    check(dll.shadowInit(FX))
                    timing(dll,case,authorize,True)
                    images(dll,case,authorize,root,True)
                    dll.endShadow()
                elif stage=="quality":
                    start = perf_counter()
                    weights = fit.fit()
                    report["fit_ms"] = (perf_counter()-start)*1000
                    report["head"] = weights.tolist()
                    path = BUILD/"fraction.xml"
                    ov.serialize(fit.network(weights),str(path))
                    constants = ",".join(f"{float(x):.10f}" for x in weights.flat).encode()
                    ms = ct.c_double()
                    authorize()
                    check(dll.init56(bytes(MODEL),ct.byref(ms)))
                    report.update(espcn_compile_ms=ms.value,espcn_device=dll.device56().decode())
                    authorize()
                    check(dll.extraInit(FX,str(HERE/"fractional.hlsl"),constants,bytes(path),ct.byref(ms)))
                    report.update(fraction_compile_ms=ms.value,fraction_device=dll.fractionDevice().decode())
                    case["_weights"] = weights
                    try:
                        images(dll,case,authorize,root)
                    finally:
                        del case["_weights"]
                else:
                    timing(dll,case,authorize)
            case["complete"] = True
            save()
        report["status"]="completed"
        return 0
    except (KeyboardInterrupt,Exception) as e:
        report.update(stage=report["status"],status="stopped",error=str(e) or type(e).__name__)
        print(report["error"],file=sys.stderr)
        return 1
    finally:
        if dll:
            dll.end57()
        save()


if __name__=="__main__":
    sys.exit(main())
