"""Paired synthetic compatibility and timing. No image score comes from this executable."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from capture81 import ROOT,HERE,host
from replay81 import output,quantiles,save


def compile_probe():
    runtime=Path(host.base.launch.ov.__file__).parent
    build=host.base.native_tools.configure(HERE,ROOT/"build/probe81",runtime/"cmake")
    subprocess.run(["cmake","--build",build,"--config","Release","--parallel","1"],check=True)
    return build/"Release/probe81.exe",dict(os.environ,PATH=str(runtime/"libs")+os.pathsep+os.environ["PATH"])


def reduce(path,width,case,detail=False,trained=False):
    with path.open() as f:
        names=[f.readline().strip() for _ in range(2)]
        n,g,compile_n,compile_g,bind,shared=f.readline().split()
        data=np.loadtxt(f)
    if (not n.startswith("NPU") or not g.startswith("GPU") or data.shape!=(204,13)
        or not np.isfinite(data).all() or (data[:,2:]<0).any() or data[:,9].max()>.012):
        raise ValueError("Device, evidence or output mismatch")
    hz=width*9//16
    result=dict(npu=names[0],gpu=names[1],devices=[n,g],input_shape=[1,8,hz,width],output_shape=[1,3 if trained else 9 if detail else 1,hz,width],
                shared_heap_bytes=int(shared),compile_npu_ms=float(compile_n),compile_gpu_ms=float(compile_g),
                bind_both_ms=float(bind),max_abs_error=float(data[:,9].max()),peak_working_set=int(data[:,10].max()),
                coverage=case["coverage"],acpi_session_max_c=max((s["values"]["thermal_zone_max_celsius"] for s in case["samples"]
                    if s["values"].get("thermal_zone_max_celsius") is not None),default=None))
    for i,label in enumerate(("gpu","npu","concurrent")):
        block=data[data[:,1]==i]
        if not np.array_equal(block[:,0],np.arange(68)):
            raise ValueError("Unpaired trials")
        steady=block[4:]
        metrics=dict(producer=3,consumer=7,roundtrip=8)
        if not trained:
            metrics["prep"]=2
        if i!=0:
            metrics.update(npu_submit=4,npu_wait_inclusive=5,npu_callback=11)
        if i!=1:
            metrics.update(gpu_callback=12)
        if any(np.any(steady[:,j]<=0) for j in metrics.values()):
            raise ValueError("Incomplete timing")
        row={k+"_ms":quantiles(steady[:,j]) for k,j in metrics.items()}
        row.update(warm_roundtrip_ms=block[:4,8].tolist(),serial_capacity_per_s=1000/steady[:,8].mean())
        result[label+"_trial"]=row
    if trained:
        del result["max_abs_error"]
    return result


def profile(root,detail=False):
    manifest=json.loads((output(root)/"manifest.json").read_text())
    exe,env=compile_probe()
    session=datetime.now(timezone.utc).strftime("probe_%Y%m%dT%H%M%S.%fZ")
    raw=root/session
    raw.mkdir()
    owner=host.Owner()
    for w in ((640,) if detail else (160,320,640)):
        case={"width":w}
        label="detail" if detail else str(w)
        path=raw/f"{label}.txt"
        try:
            with host.base.monitor72.monitor(owner,case) as check, path.open("wb") as f:
                check()
                proc=owner.process=subprocess.Popen([exe,label],env=env,stdout=f,stderr=subprocess.STDOUT)
                try:
                    if proc.wait(timeout=55):
                        raise RuntimeError(f"Probe exit {proc.returncode} at {w}, see {path}")
                    check()
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()
                    owner.process=None
                    case["exit"]=proc.returncode
            row=reduce(path,w,case,detail)
            row.update(run=session,version=host.base.launch.ov.__version__,dataset=manifest["dataset"])
            save(output(root)/f"{session}_{label}.json",row)
            print(label,row["devices"],row["npu_trial"]["npu_callback_ms"],row["coverage"],flush=True)
        finally:
            save(raw/f"{w}.json",case)
