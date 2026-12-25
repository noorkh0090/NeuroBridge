"""One bounded command. No installs, changes to game code or external tools."""
import argparse
import gzip
import ctypes as ct
from datetime import datetime, UTC
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic,sleep

from links import HERE, measure, watchdog
from suite55 import LIB
sys.path.insert(0,str(HERE.parent/"phase66"))
from suite66 import Child
import sample
from report68 import ROOT, historic, summarize

BUILD=ROOT/"build/research68"


def build_probe():
    subprocess.run(["cmake","-S",HERE,"-B",BUILD,"-A","x64",
                    f"-DOpenVINO_DIR={LIB.parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",BUILD,"--config","Release","--parallel","1"],check=True)
    path=BUILD/"Release/probe68.dll"
    with os.add_dll_directory(str(LIB)):
        dll=ct.CDLL(str(path))
    dll.offline68.restype=ct.c_char_p
    old=Path.cwd()
    try:
        os.chdir(HERE)
        error=dll.offline68()
        if error:
            raise RuntimeError(error.decode(errors="replace"))
    finally:
        os.chdir(old)
    return path


def replay(root,app,reduce=None):
    case={"complete":False}
    logs=["host66.txt","gpu66.txt","probe68.txt","closed68.txt","encoder69.txt"]
    if any((app/name).exists() for name in logs):
        raise RuntimeError("Use a fresh benchmark directory")
    child=Child()
    try:
        with watchdog(child,case) as check:
            check()
            env=dict(os.environ,NB66="1",PATH=str(LIB)+os.pathsep+os.environ["PATH"])
            p=child.process=subprocess.Popen([app/"VRS-DoF.exe"],cwd=app,env=env)
            end=monotonic()+180
            try:
                while p.poll() is None:
                    check()
                    if monotonic()>end:
                        raise TimeoutError("Bistro timeout")
                    try:
                        p.wait(.1)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                child.cancel55()
                case["exit"]=p.wait(5)
            if p.returncode or "Present failed" in (app/"log.txt").read_text(errors="replace"):
                raise RuntimeError(f"Bistro failure {p.returncode}. Check {app} for failure68.txt")
        if (app/"closed68.txt").read_text().strip()!="stopped":
            raise ValueError("Incomplete teardown")
        case.update(reduce(app) if reduce else summarize(app,sample.MODES))
        case["complete"]=True
    except BaseException as exc:
        case["error"]=type(exc).__name__+": "+str(exc).replace(str(app),"<sample>")
        raise
    finally:
        for name in logs:
            if (app/name).exists():
                (root/(name+".gz")).write_bytes(gzip.compress((app/name).read_bytes(),mtime=0))
        (root/"bistro.json").write_text(json.dumps(case,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--build-only",action="store_true")
    args=parser.parse_args()
    dll=build_probe()
    app=sample.build()
    shutil.copy2(dll,app)
    shutil.copy2(HERE/"probe.hlsl",app)
    if not args.build_only:
        root=ROOT/datetime.now(UTC).strftime("results/phase68_%Y%m%dT%H%M%S.%fZ")
        root.mkdir()
        print(root,flush=True)
        (root/"archived.json").write_text(json.dumps(historic(),indent=2)+"\n")
        sleep(25)
        measure(root)
        sleep(25)
        replay(root,app)
