"""Phase 59. Only the child fixture HWND is capturable."""
import ctypes as ct
import json
import os
from pathlib import Path
import subprocess
from time import sleep

import numpy as np
import pressure
from pressure import HERE, ROOT, old, check, watchdog, distribution

BUILD=ROOT/"build/research59"
MODES=("bypass","drain","transfer","linear","sharp","gpu","q1","q2","hybrid")


def build():
    subprocess.run(["cmake","-S",HERE,"-B",BUILD,"-A","x64",f"-DOpenVINO_DIR={old.LIB.parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",BUILD,"--config","Release"],check=True)
    with os.add_dll_directory(str(old.LIB)):
        dll=ct.CDLL(str(BUILD/"Release/external59.dll"))
    for name in ("compile56","init56","extraInit","fractionDevice","setup58","window59"):
        getattr(dll,name).restype=ct.c_char_p
    dll.close58.restype=dll.cancel55.restype=None
    dll.clock56.restype=ct.c_double
    dll.window59.argtypes=[ct.c_void_p,ct.c_ulong,ct.c_int,ct.c_void_p,ct.c_void_p]
    check(dll.compile56(str(HERE.parent/"phase56/pipeline.hlsl")))
    old.BUILD=BUILD
    return dll


def analyze(b,paints):
    first,last=b["bounds"]
    source={i:p for i,p in enumerate(paints,1) if first<=p[3]<last}
    if not source:
        raise ValueError("No paints aligned with QPC")
    result=dict(paints=len(source),paint_ids=[min(source),max(source)],
                source_skips=sum(max(0,round((y[0]-x[0])*.06)-1)
                                 for x,y in zip(list(source.values()),list(source.values())[1:])),
                paint_period=distribution(np.diff([p[3] for p in source.values()])))
    if b["mode"]=="bypass":
        return result
    rows=[r for r in b["rows"] if r[7] in source]
    if not rows or any(r[7]<0 for r in b["rows"]):
        raise ValueError("Missing or corrupt WGC marker")
    ids=[int(r[7]) for r in rows]
    if ids!=sorted(ids):
        raise ValueError("Source ID reversal")
    output=[r for r in rows if r[16]==1]
    def stats(x):
        return distribution(x) if len(x) else None
    result.update(captured=len(set(ids)),missing=sorted(set(source)-set(ids)),
        duplicates=len(rows)-len(set(ids)),superseded=sum(r[16]==3 for r in rows),
        expired=sum(r[16]==4 for r in rows),busy=sum(r[16]==2 for r in rows),
        submissions=len(output),useful=len(set(r[7] for r in output)),
        in_window=sum(first<=r[15]<last for r in b["rows"] if r[16]==1),
        max_queue=max(r[17] for r in rows),
        paint_to_event=stats([r[0]-source[r[7]][3] for r in rows]),
        event_wait=stats([r[1]-r[0] for r in rows]),copy=stats([r[4]-r[2] for r in rows]),
        request=stats([r[10]-r[8] for r in rows if r[8]]),
        dequeue_age=stats([r[15]-r[1] for r in output]),
        paint_age=stats([r[15]-source[r[7]][3] for r in output]),
        present=stats([r[15]-r[14] for r in output]),
        period=stats(np.diff([r[15] for r in output])))
    return result


def fixture(dll,case,auth,precise,interval_test=False):
    args=[BUILD/"Release/fixture59.exe","--fixture-source","--width","1280","--height","720",
          "--fps","60","--seconds","50"]
    if precise:
        args.append("--paint-log")
    run=dict(precise=precise,blocks=[])
    case["sources"].append(run)
    auth()
    with subprocess.Popen(args,stdout=subprocess.PIPE,text=True) as child:
        line=child.stdout.readline()
        if not line.startswith("Fixture HWND: "):
            raise RuntimeError("Fixture failed: "+line)
        hwnd=int(line.split()[-1])
        try:
            if interval_test=="swap":
                order=[18,38,38,18,18,38]
            elif interval_test:
                order=[1,11,8,18,18,8,11,1]
            else:
                order=list(range(9))+[8,1] if precise else [0,1,8]
            for i in order:
                auth()
                if child.poll() is not None:
                    raise RuntimeError("Fixture exited")
                raw=np.zeros((256,18),np.float64)
                times=np.zeros(5)
                if i:
                    check(dll.window59(hwnd,child.pid,i,raw.ctypes.data,times.ctypes.data))
                else:
                    times[0]=dll.clock56()+250
                    times[1]=times[0]+1500
                    for _ in range(18):
                        sleep(.1)
                        auth()
                run["blocks"].append(dict(mode=MODES[i%10],bounds=times[:2].tolist(),
                                          buffers=(3 if i>=20 else 2) if i%10>=3 else None,
                                          interval_ms=times[3:].tolist() if i else None,
                                          rows=raw[:int(times[2])].round(6).tolist()))
                print(precise,MODES[i%10],times[3:],int(times[2]),flush=True)
        finally:
            if child.poll() is None:
                ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),16,0,0)
            try:
                text,_=child.communicate(timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
            run["paints"]=[list(map(float,x.split())) for x in text.splitlines()]
        if child.returncode:
            raise RuntimeError(f"Fixture exit {child.returncode}")
    for block in run["blocks"]:
        block["summary"]=analyze(block,run["paints"])


def delivery(root,interval_test=False):
    tag="swap" if interval_test=="swap" else "interval" if interval_test else "delivery"
    if (root/f"{tag}.json").exists():
        raise FileExistsError("Use a new results folder")
    dll=build()
    case=dict(sources=[],status="running")
    try:
        with watchdog(dll,case) as auth:
            old.setup(dll,case)
            if not interval_test:
                fixture(dll,case,auth,False)
            fixture(dll,case,auth,True,interval_test)
        case["status"]="completed"
    except (Exception,KeyboardInterrupt) as e:
        case.update(status="stopped",error=str(e) or type(e).__name__)
        raise
    finally:
        dll.close58()
        (root/f"{tag}.json").write_text(json.dumps(case,allow_nan=False))
        compact=[dict(precise=s["precise"],mode=b["mode"],interval=b["interval_ms"],buffers=b["buffers"],**b["summary"])
                 for s in case["sources"] for b in s["blocks"] if "summary" in b]
        (root/f"{tag}_summary.json").write_text(json.dumps(compact,indent=1))


def main():
    root=pressure.directory()
    pressure.main(root)
    sleep(25)
    pressure.confirmation(root)
    sleep(25)
    delivery(root)
    sleep(25)
    delivery(root,True)
    sleep(25)
    delivery(root,"swap")
    from quality59 import compare
    compare(root)


if __name__=="__main__":
    main()
