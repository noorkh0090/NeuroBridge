"""Release replay through Phase 81A's two remote heaps. No gameplay or training here."""
from datetime import datetime, timezone
from pathlib import Path
import json
import shutil
import subprocess
import sys
import numpy as np

from learn import infer, ROOT, data
from probe81 import host, compile_probe, reduce


def predictions(folder,device):
    return np.memmap(folder/(device+".fp16"),dtype=np.float16,mode="r",shape=(64,3,360,640))


def validate(folder):
    weights = list(np.load(folder/"weights.npz").values())
    inputs = np.memmap(folder/"input.fp16",dtype=np.float16,mode="r",shape=(64,8,360,640))
    errors = {}
    for device in ("gpu","npu","mixed"):
        out = predictions(folder,device)
        peaks,means = [],[]
        for x,y in zip(inputs,out):
            features = (x+np.float16(1)).astype(np.float32).reshape(8,-1).T
            expected = infer(features,weights)
            error = np.abs((y.astype(np.float32)-1).reshape(3,-1).T-expected)
            if not np.isfinite(error).all() or error.max()>.025:
                raise ValueError(f"{device} failed at {len(peaks)} with peak {error.max()}")
            peaks.append(float(error.max()))
            means.append(float(error.mean()))
        errors[device] = dict(peak=max(peaks),mae=float(np.mean(means)),elements=int(out.size))
    return errors


def summary(folder):
    raw = json.loads((folder/"raw.json").read_bytes())
    if raw["exit"]!=0:
        raise ValueError("Device run failed")
    result = reduce(folder/"timing.txt",640,raw,trained=True)
    result.update(validation=validate(folder),openvino=host.base.launch.ov.__version__,
                  fit=json.loads((folder/"train.json").read_bytes()))
    data.save(ROOT/"results"/folder.name/"hardware.json",result)
    print(result["devices"],result["validation"],flush=True)
    for k in ("gpu_trial","npu_trial","concurrent_trial"):
        print(k,{name:round(d["p50"],4) for name,d in result[k].items() if isinstance(d,dict)})


def run(source):
    exe,env = compile_probe()
    folder = ROOT/"build"/datetime.now(timezone.utc).strftime("phase81b_proof_%Y%m%dT%H%M%S.%fZ")
    folder.mkdir()
    print(folder.name,flush=True)
    for f in ("trained.xml","trained.bin","input.fp16","weights.npz","train.json"):
        shutil.copyfile(source/f,folder/f)
    owner = host.Owner()
    case = {"fit":source.name}
    try:
        with host.base.monitor72.monitor(owner,case) as check, (folder/"timing.txt").open("xb") as log:
            check()
            proc = owner.process = subprocess.Popen([exe,"trained"],cwd=folder,env=env,stdout=log,
                                                      stderr=subprocess.STDOUT)
            try:
                if proc.wait(timeout=60):
                    raise RuntimeError(f"Device replay failed. See {folder/'timing.txt'}")
                check()
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                owner.process = None
                case["exit"] = proc.returncode
    finally:
        data.save(folder/"raw.json",case)
    summary(folder)


if __name__=="__main__":
    run(Path(sys.argv[1]))
