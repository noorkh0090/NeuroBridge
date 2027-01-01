"""Run isolated Release samples, with the existing emergency watchdog."""
from datetime import UTC, datetime
from pathlib import Path
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time

from restore import ROOT, DEST

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase66"))
from suite66 import Child, watchdog


def run(root, name, app):
    root.mkdir(parents=True)
    case = dict(start=datetime.now(UTC).isoformat())
    child = Child()
    b = name in ("bistro","advanced")
    exe = app/"VRS-DoF.exe" if b else DEST/"Build/x64/Release/Output/ModelViewer/ModelViewer.exe"
    files = ["host66.txt","gpu66.txt"] if b else ["trace67.txt","host67.txt"]
    if name=="advanced":
        files.append("draw67.txt")
    before = {f:(app/f).stat().st_mtime_ns for f in files if (app/f).exists()}
    try:
        with watchdog(child,case) as check:
            check()
            print(name,root,flush=True)
            env = dict(os.environ,NB66="1")
            env.pop("NB67_ORACLE",None)
            env.pop("NB67_LIGHT",None)
            if name=="light":
                env["NB67_LIGHT"]="1"
            if name=="oracle":
                env["NB67_ORACLE"]="1"
            try:
                proc = child.process = subprocess.Popen([exe],cwd=app,env=env)
            except OSError as exc:
                case.update(complete=False, launch_error=exc.winerror)
                return False
            end = time.monotonic()+150
            try:
                while proc.poll() is None:
                    check()
                    if time.monotonic()>end:
                        case["timeout"]=True
                        break
                    try:
                        proc.wait(.1)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                child.cancel55()
                case["exit"] = proc.wait(5)
        case["complete"] = not case.get("timeout") and not case["exit"] and all(
            (app/f).exists() and (app/f).stat().st_mtime_ns!=before.get(f) for f in files
        ) and (app/files[0 if b else 1]).read_text().strip().endswith("done")
        if b and "Present failed" in (app/"log.txt").read_text(errors="replace"):
            case["complete"] = False
    finally:
        (root/"guard.json").write_text(json.dumps(case)+"\n")
        for f in files:
            if (app/f).exists() and (app/f).stat().st_mtime_ns!=before.get(f):
                (root/(f+".gz")).write_bytes(gzip.compress((app/f).read_bytes()))
    if not case["complete"]:
        print(name,"incomplete",case["exit"])
        return False
    return True


if __name__=="__main__":
    import advanced
    import bistro
    import sponza
    from reduce67 import analyze, oracle

    root = ROOT/datetime.now(UTC).strftime("results/phase67_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    failures = {}
    last = None
    for name,builder in [("sponza",sponza.build),("oracle",None),("light",None),
                         ("bistro",bistro.build),("advanced",advanced.build)]:
        if not builder and "sponza" in failures:
            continue
        try:
            if builder:
                app = builder()
            elif name=="oracle":
                oracle(app)
            if name=="sponza":
                (root/"origins.json").write_bytes((DEST/"origins.json").read_bytes())
        except Exception as err:
            failures[name]=type(err).__name__
            print(name,err)
            continue
        if last is not None:
            time.sleep(max(0,25+last-time.monotonic()))
        # Never catch a monitor trip or cancellation to start a new renderer.
        ok=run(root/name,name,app)
        last=time.monotonic()
        if name=="oracle":
            manifest=dict(sha256=hashlib.sha256((app/"oracle.bin").read_bytes()).hexdigest(),
                          shape=[32,135,240],pitch=256)
            (root/name/"oracle.json").write_text(json.dumps(manifest,indent=2)+"\n")
        try:
            if not ok:
                raise ValueError("Incomplete replay")
            analyze(root/name,app)
        except Exception as err:
            failures[name]=type(err).__name__
            print(name,err)
    (root/"failures.json").write_text(json.dumps(failures))
    sys.exit(bool(failures))
