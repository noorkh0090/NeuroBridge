"""Phase 62, owned renderer only. No production mode changes."""
import ctypes as ct
from datetime import datetime, UTC
import gzip
import json
import random
from time import sleep,perf_counter

import cv2
import numpy as np
import openvino as ov

import models62 as nn
from models62 import HERE,model
import suite61 as prev
from suite61 import base,check
from report61 import summarize,quality

BUILD=base.ROOT/"build/research62"
MODES=("1080","720","sharp","steep","gpuA","A","B","C","D","E")
SHADERS={"heavy":HERE/"heavy.hlsl","medium":HERE/"medium.hlsl","light":base.HERE/"source.hlsl"}
SHADERS["distributed"]=HERE/"distributed.hlsl"


def select(dll,name,compiles):
    ms=(ct.c_double*2)()
    check(dll.model62(bytes(BUILD/(name+".xml")),2 if name=="Q" else 1,ms))
    compiles.append([name,*list(ms)[:2 if name=="Q" else 1]])


def verify(dll,bank,result,root,auth):
    core=ov.Core()
    low=model.heldout("grove",1)[0]
    features=model.features(low)
    data=np.ascontiguousarray(features.transpose(2,0,1)[None])
    result["models"]={}
    for name,layers in bank.items():
        auth()
        graph=nn.graph(layers)
        ov.serialize(graph,str(BUILD/(name+".xml")))
        if name=="A":
            for key in "QW":
                ov.serialize(graph,str(BUILD/(key+".xml")))
        entry=result["models"][name]=nn.stats(layers)
        expected=nn.forward(features,layers)
        for device in ("GPU","NPU"):
            auth()
            start=perf_counter()
            net=core.compile_model(graph,device,{"PERFORMANCE_HINT":"LATENCY"})
            devices=net.get_property("EXECUTION_DEVICES")
            timing=entry[device]=dict(compile_ms=1000*(perf_counter()-start),devices=devices)
            if not devices or any(d.split(".")[0]!=device for d in devices):
                raise RuntimeError("Device mismatch")
            req=net.create_infer_request()
            np.copyto(req.get_input_tensor().data,data)
            req.infer()
            elapsed=[]
            for _ in range(8):
                t=perf_counter()
                req.infer()
                elapsed.append((perf_counter()-t)*1000)
            timing["ms"]=elapsed
            actual=req.get_output_tensor().data[0].transpose(1,2,0)
            timing["max_error"]=float(abs(actual-expected).max())
            if not timing["max_error"]<.025:
                raise ValueError(f"{name} {device} FP16 scores outside tolerance")
    images=result["images"]=[]
    for name in ("sharp","steep","gpuA",*bank):
        if name in bank:
            select(dll,name,result["compiles"])
        for scene in ("grove","canyon","chelsea"):
            last=None
            for i in range(3):
                auth()
                src,ref=model.heldout(scene,i)
                out=np.empty_like(ref)
                code=dict(sharp="F",steep="P",gpuA="N").get(name,"O")
                check(dll.image61(ord(code),src.ctypes.data,out.ctypes.data))
                metrics,last=base.old.prev.quality(ref,out,last)
                if scene=="grove":
                    metrics.update(hud=float(abs(last[:78,:268]).mean()),
                                   foliage=float(abs(last[80:450]).mean()),
                                   wires=float(abs(last[450:648]).mean()))
                images.append(dict(mode=name,name=scene,index=i,**metrics))
                if i==1:
                    def write(tag,image):
                        patch=np.vstack([image[y:y+72,:192] for y in (0,282,510)])
                        crop=cv2.resize(patch,None,fx=3,fy=3,interpolation=cv2.INTER_NEAREST)
                        if not cv2.imwrite(str(root/f"{scene}_{tag}.png"),cv2.cvtColor(crop,cv2.COLOR_RGBA2BGR)):
                            raise OSError("Crop write failed")
                    write(name,out)
                    if name=="sharp":
                        write("reference",ref)
    result["quality"]=quality(images)


def stats(block,samples):
    summary=summarize([block],samples)
    a,z=block["bounds"]
    source=np.array([r for r in block["source"] if a<=r[3]<z])
    dt=np.diff(source[:,3])
    gpu=source[:,4]
    duty=float(gpu.sum()/(z-a)) if min(gpu)>=0 else None
    summary["source_rate"]=block["source_rate"] or "free"
    if not block["source_rate"]:
        summary["hz"]=None
        summary["runs"][0]["missed_source_ticks"]=None
    skipped=[r[4]-r[2] for r in block["rows"] if r[16]>=3 and
             a<=block["source"][int(r[7])-1][3]<z]
    if skipped:
        summary["ms"]["discarded_marker_and_wait"]=base.distribution(skipped)
    summary.update(source_gpu_ratio=duty,over_33ms=int(sum(dt>1000/30)),
                   low1_fps=float(1000/np.mean(np.sort(dt)[-int(np.ceil(.01*len(dt))):])) if len(dt)>=100 else None,
                   peak_process_bytes=max((s["values"]["process_working_set_bytes"] for s in samples
                                           if a<=s["monotonic_ns"]/1e6<z),default=None))
    return summary


def trial(dll,case,name,rng,auth,result):
    tier=case["tier"]
    code={"1080":"A","720":"B","sharp":"F","steep":"P","gpuA":"N","Q":"Q","W":"W"}.get(name,"O")
    if code in "OQW":
        select(dll,"A" if name=="tight" else name,result["compiles"])
    b=dict(mode="O" if code in "QW" else code,hz=60,pressure=False,shader=str(SHADERS[tier].relative_to(base.ROOT)),
           source_rate=0 if tier in ("heavy","distributed") else 60,duration_ms=1800,launch_ms=rng.random()*16.667,label=name)
    case["blocks"].append(b)
    def capture(hwnd,pid,unused,rows,times):
        info=(ct.c_double*6).from_address(times)
        info[:4]=4,4,int(name=="tight"),b["duration_ms"]
        error=dll.capture62(hwnd,pid,ord(code),rows,times)
        if not error and code=="W":
            b["replay_equal"]=bool(info[5])
            if not b["replay_equal"]:
                raise ValueError("Missing shared fence replay")
        return error
    base.block(dll,b,auth,capture=capture)
    if not b["source_rate"]:
        b["metrics"]["source_skips"]=None


def reduce_results(root,result):
    table=[dict(stage=c["stage"],label=b["label"],complete=bool(c.get("complete")),
                **stats(b,c.get("samples",[]))) for c in result["cases"] for b in c["blocks"] if "metrics" in b]
    (root/"comparison.json").write_text(json.dumps(table,indent=1,allow_nan=False))
    if "quality" in result:
        (root/"quality.json").write_text(json.dumps(result["quality"],indent=1))


def run(tiers=("verification","heavy","medium","light","scheduling","distributed")):
    root=base.ROOT/f"results/phase62_{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    cv2.setNumThreads(1)
    prev.BUILD=BUILD
    dll=prev.build(HERE)
    dll.model62.restype=dll.capture62.restype=ct.c_char_p
    dll.capture62.argtypes=dll.window61.argtypes
    dll.release62.restype=None
    result=dict(openvino=ov.__version__,cases=[],compiles=[],status="running")
    rng=random.Random(62)
    def save():
        with gzip.open(root/"raw.json.gz","wt") as f:
            json.dump(result,f,allow_nan=False)
    try:
        for tier in tiers:
            if result["cases"]:
                sleep(25)
            case=dict(stage=tier,tier="heavy" if tier=="scheduling" else tier,blocks=[])
            result["cases"].append(case)
            print(tier,flush=True)
            with base.watchdog(dll,case,result.get("luids")) as auth:
                if tier=="distributed":
                    from precision62 import probe
                    probe(result,auth)
                if "device" not in result:
                    prev.setup(dll,result)
                if tier=="verification":
                    verify(dll,nn.fit(),result,root,auth)
                else:
                    if "models" not in result:
                        for key,layers in nn.fit().items():
                            ov.serialize(nn.graph(layers),str(BUILD/(key+".xml")))
                    modes=("A","Q","tight","W") if tier=="scheduling" else MODES
                    for name in modes+modes[::-1]:
                        print(name,flush=True)
                        trial(dll,case,name,rng,auth,result)
            case["complete"]=True
            save()
        result["status"]="completed"
    except (KeyboardInterrupt,Exception) as exc:
        result.update(status="stopped",error=str(exc) or type(exc).__name__)
        raise
    finally:
        dll.release62()
        dll.close61()
        save()
        reduce_results(root,result)


if __name__=="__main__":
    run()
