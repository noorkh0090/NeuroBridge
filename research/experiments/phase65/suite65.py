"""Phase 65. Guarded offscreen D3D12 raster experiment on the owned scene."""
import argparse
import ctypes as ct
from datetime import datetime, UTC
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import sleep

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT / "build/research65"
sys.path.insert(0, str(HERE.parent / "phase55"))
from suite55 import check, watchdog

W, H, T = 1920, 1080, 10
SIZE = W*H*4
X, Y = W//8, H//8
LEVELS = {"full": 0, "1x2": 1, "2x1": 4, "2x2": 5, "2x4": 6, "4x2": 9, "4x4": 10}
PALETTE = np.zeros((256, 3), np.uint8)
PALETTE[list(LEVELS.values())] = [[31,20,15], [220,160,12], [110,210,48],
                                 [225,80,154], [70,160,230], [20,90,210], [36,64,235]]


def build(intel):
    subprocess.run(["cmake", "-S", HERE, "-B", BUILD, "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", BUILD, "--config", "Release"], check=True)
    dxc = sorted(Path("C:/Program Files (x86)/Windows Kits/10/bin").glob("*/x64/dxc.exe"))[-1]
    blob = BUILD / "valar.dxil"
    subprocess.run([dxc, "-T", "cs_6_0", "-E", "main", "-O3", "-Qstrip_rootsignature",
                    "-Fo", blob, intel / "ValarLPCS.hlsl"], check=True)
    dll = ct.CDLL(str(BUILD / "Release/raster65.dll"))
    for name in ("compile65", "init65", "draw65", "maps65", "caps65"):
        getattr(dll, name).restype = ct.c_char_p
    dll.cancel55.restype = dll.close65.restype = None
    check(dll.compile65(str(HERE/"scene.hlsl"), str(HERE/"contrast.hlsl"), str(blob)))
    return dll


def oracle(a, b):
    diff = cv2.absdiff(a, b).reshape(Y, 8, X, 8, 4)
    return (diff.max(axis=(1, 3, 4)) <= 4).astype(np.uint8)*5


def blocks(a):
    return a.reshape(Y, 8, X, 8).mean(axis=(1, 3), dtype=np.float32)


def quality(a, b, previous):
    # Non-overlapping 8x8 luma SSIM, population moments.
    x, y = [cv2.cvtColor(z, cv2.COLOR_RGBA2GRAY).astype(np.float32) for z in (a, b)]
    u, v = blocks(x), blocks(y)
    ssim = ((2*u*v+6.5025)*(2*(blocks(x*y)-u*v)+58.5225) /
            ((u*u+v*v+6.5025)*(blocks(x*x)+blocks(y*y)-u*u-v*v+58.5225)))
    err = y-x
    edge = cv2.magnitude(cv2.Sobel(x, -1, 1, 0), cv2.Sobel(x, -1, 0, 1)) > 80
    absolute = np.abs(err)
    metrics = dict(mse=float(np.mean(err**2)), ssim=float(ssim.mean()),
                   hud_changed=int(np.any(a[:52,:160]!=b[:52,:160],axis=2).sum()),
                   edge_mae=float(absolute[edge].mean()) if edge.any() else None,
                   floor_mae=float(absolute[850:].mean()), max_rgb=int(cv2.absdiff(a,b).max()))
    if previous is not None:
        old, delta, covered = previous
        metrics["temporal_mae"] = float(np.abs(err-delta).mean())
        stable = np.abs(x-old)<1
        if stable.any():
            metrics["stable_flicker"] = float(np.abs(err-delta)[stable].mean())
    # Orange moving box silhouette against the blue or tan background.
    box = (a[:,:,0].astype(np.int16)-a[:,:,1]>44) & (a[:,:,1]>a[:,:,2])
    if previous is not None and (covered & ~box).any():
        metrics["reveal_proxy_mae"] = float(absolute[covered & ~box].mean())
    return metrics, (x, err, box)


def distribution(data):
    x = np.array(data)
    return dict(mean=float(x.mean()), sd=float(x.std()),
                **{f"p{k}": float(np.percentile(x,k,method="inverted_cdf")) for k in (50,95,99)})


def reduce_quality(samples):
    m = {k: float(np.mean([r[k] for r in samples if r.get(k) is not None]))
         for k in set().union(*samples) if any(r.get(k) is not None for r in samples)}
    m["psnr"] = float(10*np.log10(255**2/m["mse"])) if m["mse"] else None
    m["max_rgb"] = max(r["max_rgb"] for r in samples)
    m["eligible"] = (m["mse"]<=6.5025 and m["ssim"]>=.99 and m["hud_changed"]==0
                     and m.get("edge_mae",float("inf"))<=2 and m["temporal_mae"]<=1)
    return m


def pictures(path, name, a, b, mask):
    def save(suffix, img):
        if not cv2.imwrite(str(path/f"{name}{suffix}.png"),img):
            raise IOError("PNG export failed")
    save("",cv2.cvtColor(b,cv2.COLOR_RGBA2BGR))
    if name!="native":
        save("_error",cv2.applyColorMap(cv2.convertScaleAbs(cv2.absdiff(a,b).max(2),alpha=10),
                                        cv2.COLORMAP_INFERNO))
        save("_rates",PALETTE[mask])


def compare(case):
    summary = {}
    order = list(case["diagnostics"])
    expected = [(i, k) for i in range(6) for k in (order if i%2==0 else order[::-1])]
    if [(b["run"], b["mode"]) for b in case["blocks"]] != expected or any(
            len(b["rows"])!=T-2 for b in case["blocks"]):
        raise ValueError("Incomplete or unmatched alternating comparison")
    for name, diag in case["diagnostics"].items():
        runs = [b["rows"] for b in case["blocks"] if b["mode"]==name]
        flat = np.concatenate(runs)
        m = {k:distribution(col) for k,col in zip(
            ["gpu_ms","map_span_ms","draw_ms","cpu_submit_ms","serial_ms"], flat.T)}
        m.update(gpu_p95_runs=[distribution(np.array(r)[:,0])["p95"] for r in runs],
                 fps=1000/m["serial_ms"]["mean"], frames=len(flat),
                 invocations=float(np.mean(diag["ps"])), quality=diag.get("quality"))
        summary[name]=m
    ref=summary["native"]
    for name,m in summary.items():
        m["ps_reduction_pct"]=100*(1-m["invocations"]/ref["invocations"])
        m["mean_saved_ms"]=ref["gpu_ms"]["mean"]-m["gpu_ms"]["mean"]
        m["p95_saved_ms"]=ref["gpu_ms"]["p95"]-m["gpu_ms"]["p95"]
        m["paired_p95_saved_ms"]=[a-b for a,b in zip(ref["gpu_p95_runs"],m["gpu_p95_runs"])]
    best=min((k for k,m in summary.items() if k not in ("delete","oracle","stale")
             and m["quality"]["eligible"]),key=lambda k:summary[k]["gpu_ms"]["p95"])
    gap=summary[best]["gpu_ms"]["p95"]-summary["oracle"]["gpu_ms"]["p95"]
    return dict(modes=summary,best_eligible=best,oracle_gap_p95_ms=gap,
                mean_image_tax_ms=-summary["full"]["mean_saved_ms"],
                screen=summary["delete"]["p95_saved_ms"]>=1 and gap>=1 and
                       summary["oracle"]["quality"]["eligible"])


def experiment(dll, case, scene, lights, root, authorize, extra):
    rates = dict(list(LEVELS.items())[:7 if extra else 4])
    modes = {"native":0,"delete":1,**dict.fromkeys(rates,2),"valar":3,"contrast":4,
             "oracle":5,"stale":6}
    data = np.zeros(SIZE+X*Y,np.uint8)
    timing = (ct.c_double*6)()
    rate_image = data[SIZE:].reshape(Y,X)
    path = root / case["scene"]
    path.mkdir()
    case.update(diagnostics={},blocks=[])

    def upload(x):
        assert x.dtype==np.uint8 and x.flags.c_contiguous and x.shape in ((Y,X),(T,Y,X))
        authorize()
        check(dll.maps65(ct.c_void_p(x.ctypes.data),x.size//(Y*X)))

    def prepare(name):
        if name in rates:
            upload(np.full((Y,X),rates[name],np.uint8))
        if name in ("valar","contrast"):
            draw("native",0,False)

    def draw(name,t,diagnostic):
        authorize()
        check(dll.draw65(modes[name],scene,t,lights,timing,
                         ct.c_void_p(data.ctypes.data) if diagnostic else None))
        if not 0 < timing[0] < 5000 or not 0<=timing[1]+timing[2]<=timing[0]+1e-6:
            raise ValueError("Invalid timestamps")

    native=[]
    maps=np.zeros((T,Y,X),np.uint8)
    for name in modes:
        prepare(name)
        if name=="oracle":
            upload(maps)
        diag=case["diagnostics"][name]=dict(ps=[],tiles={})
        previous=None
        samples=[]
        counts=np.zeros(256,np.int64)
        for tick in range(T):
            draw(name,tick,True)
            frame=data[:SIZE].reshape(H,W,4)
            if name=="native":
                native.append(frame.copy())
            a=native[tick]
            if name=="2x2":
                maps[tick]=oracle(a,frame)
            if tick<2:
                continue
            diag["ps"].append(int(timing[5]))
            if (timing[5]==0)!=(name=="delete"):
                raise ValueError("Invalid pipeline statistics")
            if name=="delete":
                continue
            if modes[name]>=2:
                counts+=np.bincount(rate_image.ravel(),minlength=256)
                if name in rates and not np.all(rate_image==rates[name]):
                    raise ValueError("Rate map upload mismatch")
                if name in ("oracle","stale") and not np.array_equal(rate_image,maps[tick-(name=="stale")]):
                    raise ValueError("Oracle index mismatch")
            if name=="full" and not np.array_equal(a,frame):
                raise ValueError("1x1 differs from native")
            if not np.array_equal(a[:52,:160],frame[:52,:160]):
                raise ValueError("HUD corruption")
            q,previous=quality(a,frame,previous)
            samples.append(q)
            if tick==6 and name in ("native","2x2","valar","contrast","oracle","stale"):
                pictures(path,name,a,frame,rate_image)
        if name!="delete":
            diag["quality"]=reduce_quality(samples)
            diag["tiles"]={k:int(counts[v]) for k,v in rates.items()}
            if sum(diag["tiles"].values())!=counts.sum():
                raise ValueError("Unsupported rate")
    for repeat in range(6):
        for name in (list(modes) if repeat%2==0 else list(reversed(modes))):
            prepare(name)
            block=dict(mode=name,run=repeat,rows=[])
            case["blocks"].append(block)
            for tick in range(T):
                draw(name,tick,False)
                if tick>=2:
                    block["rows"].append(list(timing)[:5])
    return compare(case)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--intel",type=Path,default=Path("D:/Intel Projects/VALAR-API-main/VALAR-API-main/VALAR/src"))
    p.add_argument("--lights",type=int,choices=range(7),default=3)
    p.add_argument("--build-only",action="store_true")
    args=p.parse_args()
    dll=build(args.intel.resolve())
    if args.build_only:
        return 0
    now=datetime.now(UTC)
    root=ROOT/f"results/phase65_{now:%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    report=dict(utc=now.isoformat(),status="preflight",cases=[],lights=args.lights,
                valar_sha256={f:hashlib.sha256((args.intel/f).read_bytes()).hexdigest()
                              for f in ("ValarLPCS.hlsl","VRSCommon.hlsli")},
                columns=["gpu_ms","map_span_ms","draw_ms","cpu_submit_ms","serial_ms"])
    summary={}
    def save():
        (root/"trace.json").write_text(json.dumps(report,allow_nan=False)+"\n")
        (root/"comparison.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    try:
        for scene,name in enumerate(("court","quay")):
            if scene:
                print("Cooling down 25s",flush=True)
                sleep(25)
            case=dict(scene=name)
            report["cases"].append(case)
            report["status"]="preflight"
            with watchdog(dll,case) as authorize:
                report["status"]="initialize"
                if not scene:
                    reason=dll.init65()
                    report["adapter"]=json.loads(dll.caps65() or b"null")
                    check(reason)
                    print(report["adapter"],flush=True)
                report["status"]="raster"
                result=experiment(dll,case,scene,args.lights,root,authorize,
                                  report["adapter"]["additional"])
            case["complete"]=True
            summary[name]=result
            print(name,"complete",flush=True)
            save()
        report["status"]="completed"
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        report.update(stage=report["status"],status="stopped",error=str(exc) or type(exc).__name__)
        print(report["error"],file=sys.stderr)
        return 1
    finally:
        dll.close65()
        save()


if __name__=="__main__":
    sys.exit(main())
