"""Guarded VALAR ModelViewer integration. No interactive play changes."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from compile80c import build, EXE, APP
from upstream80c import HERE, ROOT, REV

sys.path.insert(0, str(HERE.parent/"phase80b"))
from bench import Display, Owner, base

MODES = ["original","identity","builtin","easu"]
N = (0,1920)
Q = (3,1536)
B = (2,1536)
SCREENS = {
    "screen":[N,Q],
    "shadow":[N,Q],
    "scale":[(3,1600),B,(1,1920),(3,1280),(2,1600),(2,1280)],
    "light":[Q,N],
    "medium":[N,Q],
    "confirm":[Q,B,N,(1,1920)],
    "reverse":[(1,1920),N,B,Q],
    "latency":[Q,Q,Q,Q],
    # Long queue comparison shares the final original-queue arm of reverse.
    "queue":[Q,Q,Q],
    "life":[Q],
    "visible":[N,B,Q],
}


def cases(stage):
    for i,(mode,width) in enumerate(SCREENS[stage]):
        yield dict(stage=stage,index=i,mode=mode,width=width,level={"light":0,"medium":1}.get(stage,2),
                   sync=int(stage=="visible" or (stage in ("latency","queue") and i in (1,2))),
                   limit=int(stage=="visible" or (stage in ("latency","queue") and i in (0,2))),
                   # A synchronized suffix drains the observer after all samples.
                   drain=int(stage not in ("visible","life")),
                   count=192 if stage in ("confirm","reverse","queue") else 64, life=int(stage=="life"),
                   shadow=8192 if stage=="shadow" else 4096 if stage!="light" else 2048,
                   warm=32,tail=48,qpc_hz=base.FREQ.value,complete=False)


def run(folder, case, check, owner, *, exe=EXE, app=APP, extra=None):
    env = dict(os.environ, NB_REPORT=str(folder),NB_SHADOW=str(case["shadow"]),NB_DRAIN=str(case["drain"]))
    env.update({"NB_"+k.upper():str(case[k]) for k in ("mode","width","level","sync","limit","count","life")})
    if extra:
        env.update(extra)
    with Display() as pm, (folder/"host.log").open("wb") as log:
        check()
        p = owner.process = subprocess.Popen([exe], cwd=app/"ModelViewer",env=env,stdin=subprocess.PIPE,
                                             stdout=log,stderr=log)
        try:
            pm.track(p.pid)
            check()
            p.stdin.write(b"G")
            p.stdin.flush()
            end=time.monotonic()+50
            case.update(events=[],polls=[])
            drained=None
            while True:
                check()
                if p.poll() is not None:
                    raise RuntimeError(f"ModelViewer stopped before drain: {p.returncode:#x}")
                if time.monotonic()>end:
                    raise TimeoutError("ModelViewer timed out")
                batch=pm.read(p.pid)
                case["events"].extend(batch)
                case["polls"].append([time.perf_counter_ns(),len(batch)])
                if len(case["events"])>1024:
                    raise RuntimeError("Unexpected event stream")
                if (folder/"done").exists():
                    drained=drained or time.monotonic()
                    if time.monotonic()-drained>3.2 or len(case["events"])>=case["warm"]+case["count"]+15:
                        break
                time.sleep(.1)
            p.stdin.write(b"Q")
            p.stdin.flush()
            if p.wait(timeout=6):
                raise RuntimeError(f"Shutdown failure {p.returncode:#x}")
            check()
        finally:
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdin.close()
            owner.process=None
            case["exit_code"]=p.returncode


def campaign(stage, reference=None):
    build()
    if stage=="build":
        return
    session=ROOT/"build"/datetime.now(timezone.utc).strftime("phase80c_%Y%m%dT%H%M%S.%fZ")
    session.mkdir()
    print(session.name,flush=True)
    owner=Owner()
    for c in cases(stage):
        folder=session/str(c["index"])
        folder.mkdir()
        try:
            time.sleep(25)
            with base.monitor72.monitor(owner,c) as check:
                d=c["display"]
                if not d or d["primary_wh"]!=[1920,1080] or d["refresh_hz"]!=60:
                    raise RuntimeError("Requires a 1080p60 desktop")
                run(folder,c,check,owner)
            c["complete"]=True
            print(stage,MODES[c["mode"]],c["width"],c["coverage"],len(c["events"]),flush=True)
        except BaseException as exc:
            c["error"]=repr(exc)
            raise
        finally:
            (folder/"raw.json").write_text(json.dumps(c,allow_nan=False))
    from reduce80c import report
    report(session, reference)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["build",*SCREENS])
    parser.add_argument("reference",nargs="?",type=Path,help="native raw case for matching scale images")
    args=parser.parse_args()
    campaign(args.stage,args.reference)
