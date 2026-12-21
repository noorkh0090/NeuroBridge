"""External observation uses only the owned renderer's post-run Present log."""
import ctypes as ct
from datetime import datetime,UTC
import gzip
import json
import subprocess
import sys
import time

import numpy as np
import openvino as ov
import launch as app

HERE=app.HERE
SOURCE=app.ROOT/"build/research62"
sys.path.insert(0,str(HERE.parent/"phase55"))
from suite55 import watchdog,distribution


def schedule():
    modes=[("S","native1080",2,1),("S","native720",2,1)]
    for model in ("S","A","C"):
        modes.extend((model,level,2,1) for level in ("blocking","async","monitor","play"))
    # Isolate age rejection from diagnostic method.
    policies=[("A","blocking",0,1)]+[("A","async",p,1) for p in (0,1,2,3)]+[("A","async",2,2)]
    return [modes,modes[::-1],policies,policies[::-1]]


def analyze(b):
    a,z=b["bounds"]
    source={i:s for i,s in enumerate(b["source"],1) if a<=s[3]<z}
    if len(source)<3:
        raise ValueError("Insufficient source timing")
    result=dict(source_frames=len(source),source_fps=len(source)*1000/(z-a),
                source_period=distribution(np.diff([s[3] for s in source.values()])),
                source_gpu=distribution([s[4] for s in source.values() if s[4]>=0]))
    if "rows" not in b:
        return result
    rows=[r for r in b["rows"] if a<=r[1]<z]
    valid=[r for r in b["rows"] if r[2] in source and r[8]==1]
    ids=[r[2] for r in valid]
    if ids!=sorted(ids):
        raise ValueError("Frame order reversal")
    result.update(dequeued=len(rows),skips=sum(r[8]>=3 for r in rows),
                  unique=len(set(ids)),duplicates=len(ids)-len(set(ids)),
                  unidentified=sum(r[8]==1 and not r[2] for r in rows),
                  in_window=sum(a<=r[7]<z and r[8]==1 for r in b["rows"]))
    for key,values in dict(discard_wait=[r[3]-r[1] for r in rows if r[8]>=3 and r[3]],
            dequeue_wait=[r[1]-r[0] for r in rows],
            request_to_retire=[r[5]-r[4] for r in valid if r[4]],
            total=[r[7]-source[r[2]][2] for r in valid],
            submission_period=np.diff([r[7] for r in valid])).items():
        result[key]=distribution(values) if len(values) else None
    return result


def trial(dll,b,auth):
    level=b["level"]
    auth()
    args=[SOURCE/"Release/source60.exe",HERE.parent/"phase62/distributed.hlsl",
          "1920" if level=="native1080" else "1280","0"]
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as child:
        try:
            hwnd=int(child.stdout.readline())
            def observe(thread):
                a=dll.clock56()+250
                b["bounds"]=[a,a+1400]
                if thread:
                    thread.join(1.77)
                    if not thread.is_alive():
                        raise RuntimeError("Unexpected runtime exit")
                else:
                    time.sleep(1.77)
            if level.startswith("native"):
                observe(None)
            else:
                b.update(app.session(dll,hwnd,child.pid,(1280,720),(1920,1080),
                        b["mode"],level,b["policy"],b["depth"],observe))
        finally:
            if child.poll() is None and 'hwnd' in locals():
                ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),16,0,0)
            try:
                out,err=child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
            b["source"]=[list(map(float,s.split())) for s in out.splitlines()]
            if child.returncode:
                raise RuntimeError(err.strip() or f"Source exit {child.returncode}")
    auth()
    b["metrics"]=analyze(b)
    print(b["mode"],level,b["policy"],b["depth"],round(b["metrics"]["source_fps"],1),
          b["metrics"].get("unique"),flush=True)


def main():
    root=app.ROOT/f"results/phase63_{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    dll=app.build(True)
    subprocess.run(["cmake","-S",HERE.parent/"phase62","-B",SOURCE,"-A","x64",
                    f"-DOpenVINO_DIR={app.Path(ov.__file__).parent/'cmake'}"],check=True)
    subprocess.run(["cmake","--build",SOURCE,"--config","Release","--target","source60"],check=True)
    report=dict(status="running",cases=[],openvino=ov.__version__)
    def save():
        with gzip.open(root/"raw.json.gz","wt") as f:
            json.dump(report,f,allow_nan=False)
        table=[dict(complete=bool(c.get("complete")),**{k:v for k,v in b.items() if k not in ("source","rows")})
               for c in report["cases"] for b in c["blocks"]]
        (root/"comparison.json").write_text(json.dumps(table,indent=1))
    try:
        for order in schedule():
            if report["cases"]:
                time.sleep(25)
            case=dict(blocks=[])
            report["cases"].append(case)
            with watchdog(dll,case) as auth:
                for mode,level,policy,depth in order:
                    b=dict(mode=mode,level=level,policy=policy,depth=depth)
                    case["blocks"].append(b)
                    trial(dll,b,auth)
                    save()
            case["complete"]=True
        report["status"]="completed"
    except (Exception,KeyboardInterrupt) as err:
        report.update(status="stopped",error=str(err) or type(err).__name__)
        raise
    finally:
        save()
