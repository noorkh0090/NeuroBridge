"""Only the owned distributed-light source and Phase 63 Sharp. No neural requests."""
import argparse
from contextlib import nullcontext
import ctypes as ct
from datetime import datetime,UTC
import gzip
import json
import os
import random
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/f"phase{i}") for i in (63,66,72)]
import launch
import native_tools
import monitor72
from present import Observer,FIELDS
from analysis73 import write

ROOT=launch.ROOT
SHADER=HERE.parent/"phase62/distributed.hlsl"
FREQ=ct.c_longlong()
ct.windll.kernel32.QueryPerformanceFrequency(ct.byref(FREQ))


def build():
    path=native_tools.configure(HERE,ROOT/"build/research73",Path(launch.ov.__file__).parent/"cmake")
    subprocess.run(["cmake","--build",path,"--config","Release","--parallel","1","--target","queue73_release"],check=True)
    launch.BUILD=path
    return launch.build()


def schedule(stage):
    overhead=[(0,mode,on) for mode in ("native720","play") for on in (False,True)]
    sweep=[(q,mode,True) for mode in ("native1080","native720","capture","sharp") for q in (0,3,1)]
    if stage=="screen":
        return [overhead,sweep[:3]+sweep[4:6],sweep[6:]]
    # The 720 observed reference doubles as the observer-on source control.
    return [(overhead[:1]+overhead[2:]+sweep)[::(-1)**p] for p in range(6)]


class Owner:
    process=None
    def __init__(self,dll):
        self.dll=dll
    def cancel55(self):
        self.dll.cancel55()
        p=self.process
        if p and p.poll() is None:
            p.terminate()


def trial(owner,b,check,duration,drain=None,warmup=400,sample_window=None):
    check()
    dll=owner.dll
    mode=b["mode"]
    args=[launch.BUILD/"Release/source73.exe",SHADER,"1920" if mode=="native1080" else "1280","0",str(b["queue"])]
    if "source_mhz" in b:
        args.append(str(b["source_mhz"]))
    if b.get("flips"):
        args.append(str(b.get("transition",0)))
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
        owner.process=p
        hwnd=None
        timeout=threading.Timer(16,p.kill)
        timeout.start()
        try:
            hwnd=int(p.stdout.readline())
            with Observer() if b["observer"] else nullcontext() as pm:
                if pm:
                    pm.track(p.pid)
                    if mode in ("play","sharp","pass","ring"):
                        pm.track(os.getpid())
                def observe(thread):
                    start=dll.clock56()+warmup+b["phase_ms"]
                    b["bounds"]=[start,start+duration]
                    wait=(duration+warmup+400+b["phase_ms"])/1000
                    if sample_window:
                        for delay in (warmup/1000, duration/2000, duration/2000, wait-(warmup+duration)/1000):
                            if thread:
                                thread.join(delay)
                                if not thread.is_alive():
                                    raise RuntimeError("Early capture stop")
                            else:
                                time.sleep(delay)
                            check()
                            sample_window(b,hwnd)
                    elif b.get("check_visible"):
                        user=ct.windll.user32
                        point=ct.c_longlong((300<<32)|500)
                        b["visible"]=[]
                        for delay in (warmup/1000, duration/2000, duration/2000, wait-(warmup+duration)/1000):
                            time.sleep(delay)
                            check()
                            b["visible"].append(user.WindowFromPoint(point)==hwnd)
                    elif thread:
                        if b.get("transition"):
                            thread.join((warmup+b["phase_ms"])/1000)
                            if not ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),0x8000+77,0,0):
                                raise RuntimeError("Source transition unavailable")
                            wait=(duration+400)/1000
                        thread.join(wait)
                        if not thread.is_alive():
                            raise RuntimeError("Early capture stop")
                    else:
                        time.sleep(wait)
                    check()
                if mode.startswith("native"):
                    observe(None)
                else:
                    out=launch.session(dll,hwnd,p.pid,(1280,720),(1920,1080),"S",
                        "play" if mode=="play" else "async",b.get("policy", 73 if mode=="capture" else 2),b.get("depth", 1),observe,flips=b.get("flips",False))
                    if out:
                        b.update(out)
                # Leave both tracked processes alive for deferred ETW delivery.
                if not ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),0x8000+73,0,0):
                    raise RuntimeError("Source drain failed")
                time.sleep(1.6)
                check()
                if pm and drain:
                    drain(pm,b,check)
                elif pm:
                    b["events"]=[pm.read(pid) for pid in pm.pids]
        finally:
            try:
                if hwnd and p.poll() is None:
                    ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),16,0,0)
                elif not hwnd and p.poll() is None:
                    p.kill()
                out,err=p.communicate(timeout=5)
                b["source"]=[list(map(float,line.split())) for line in out.splitlines()]
            finally:
                timeout.cancel()
                owner.process=None
                if p.poll() is None:
                    p.kill()
        if p.returncode:
            raise RuntimeError(err.strip() or f"Source exit {p.returncode}")
    check()
    if "bounds" not in b or not b["source"] or b["source"][-1][3]<b["bounds"][1]:
        raise ValueError("Incomplete source window")
    if not mode.startswith("native") and mode!="play" and not b.get("rows"):
        raise ValueError("No WGC trace")
    b["complete"]=True


def groups(stage):
    for i,order in enumerate(schedule(stage)):
        # Keep each guarded group short even when confirmation reverses the order.
        for start in range(0,len(order),6):
            yield i,order[start:start+6]


def main(stage):
    dll=build()
    owner=Owner(dll)
    root=ROOT/datetime.now(UTC).strftime("results/phase73_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root.name,flush=True)
    rng=random.Random(73)
    data=dict(stage=stage,qpc_hz=FREQ.value,fields=list(FIELDS),rounds=[],complete=False,
              observer_drain_ms=1600)
    def save():
        with gzip.open(root/"raw.json.gz","wt",compresslevel=2) as f:
            json.dump(data,f,allow_nan=False)
    try:
        for i,order in groups(stage):
            time.sleep(25)
            case=dict(blocks=[],complete=False,round=i)
            data["rounds"].append(case)
            with monitor72.monitor(owner,case) as check:
                for q,mode,on in order:
                    b=dict(queue=q,mode=mode,observer=on,phase_ms=rng.random()*1000/60)
                    case["blocks"].append(b)
                    trial(owner,b,check,900 if stage=="screen" else 1400)
            case["complete"]=True
            save()
            print("Complete group",len(data["rounds"]),flush=True)
        data["complete"]=True
    except BaseException as exc:
        data["error"]=type(exc).__name__+": "+str(exc).replace(str(ROOT),"<repo>")
        raise
    finally:
        save()
        write(root)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("screen","confirm"))
    main(parser.parse_args().stage)
