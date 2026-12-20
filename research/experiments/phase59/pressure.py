"""Matched Phase 58 replay, independent rendering and common-clock traces."""
import ctypes as ct
from datetime import UTC, datetime
import gzip
import json
from pathlib import Path
import sys
from time import sleep

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase58"))
import suite58 as old
from suite58 import ROOT, SEQUENCE, check, watchdog, Row, distribution, ov

MODES={"bypass":None,"sharp":3,"gpu":4,"npu":5}
MS=800


def window(rows,start,end):
    a,b,gpu=rows.T
    keep=(a>=start)&(b<end)
    finish=b[(b>=start)&(b<end)]
    if keep.sum()<2:
        raise ValueError("Missing independent renderer")
    intervals=np.diff(finish)
    tail=np.sort(intervals)[-int(np.ceil(len(intervals)*.01)):]
    return dict(frames=len(finish),fps=len(finish)*1000/(end-start),
                gpu_ms=distribution(gpu[keep]),interval_ms=distribution(intervals),
                queue_duty_pct=float(100*gpu[keep].sum()/(b[keep][-1]-a[keep][0])),
                low1=1000/float(tail.mean()) if len(intervals)>=1000 else None,
                jitter_ms=float(intervals.std()),over_60hz=int(sum(intervals>1000/60)))


def period(dll,mode,hz,authorize):
    start=dll.clock56()+3000/hz
    end=start+MS
    rows=[]
    for i in range(-3,MS*hz//1000):
        due=start+1000*i/hz
        delay=due-dll.clock56()
        if delay>0:
            sleep(delay/1000)
        authorize()
        if mode is None or dll.clock56()>=due+1000/hz:
            continue
        row=Row()
        check(dll.start58(mode,i+3,*SEQUENCE[i%len(SEQUENCE)],0,row))
        if mode==5:
            check(dll.retire58(mode,i+3,0,row))
        if i>=0:
            rows.append([i,due,*row])
    sleep(max(0,(end-dll.clock56())/1000))
    return dict(start=start,end=end,rows=rows,
                on_time=sum(r[-1]<=r[1]+1000/hz for r in rows))


def group(dll,case,authorize,kind,level,orders=range(3)):
    buf=np.empty((16384,3),np.float64)
    for i in orders:
        for hz in ((60,) if i>=3 else (30,45,60) if i!=1 else (60,45,30)):
            run=dict(pair=i,hz=hz,blocks={})
            case["runs"].append(run)
            n=ct.c_int()
            authorize()
            check(dll.launch58(kind,level))
            try:
                sleep(.08)
                for m in list(MODES)[::(-1 if i%2 else 1)]:
                    run["blocks"][m]=period(dll,MODES[m],hz,authorize)
            finally:
                check(dll.stop58(ct.c_void_p(buf.ctypes.data),ct.byref(n)))
                run["renderer"]=buf[:n.value].round(5).tolist()
            for b in run["blocks"].values():
                b.update(window(buf[:n.value],b["start"],b["end"]))
            print(kind,level,i,hz,flush=True)


def compare(report):
    summary=[]
    for case in report["cases"]:
        if not case.get("complete"):
            continue
        for hz in (30,45,60):
            runs=[r["blocks"] for r in case["runs"] if r["hz"]==hz]
            if not runs:
                continue
            row=dict(kind=case["kind"],level=case["level"],hz=hz,
                     paired_pct=[round(100*(r["npu"]["fps"]/r["gpu"]["fps"]-1),3) for r in runs])
            for mode in MODES:
                group=[r[mode] for r in runs]
                lat=[f[-1]-f[2] for b in group for f in b["rows"]]
                row[mode]=dict(fps=[b["fps"] for b in group],
                    queue_pct=np.mean([b["queue_duty_pct"] for b in group]),
                    gpu_mean=np.mean([b["gpu_ms"][0] for b in group]),
                    interval_p95=np.mean([b["interval_ms"][2] for b in group]),
                    age=distribution(lat) if lat else None,served=len(lat),
                    on_time=sum(b["on_time"] for b in group))
            summary.append(row)
    return summary


def confirmation(root):
    # Two additional 60 Hz orders, independent of the sign of any measured effect.
    dll=old.build()
    report=dict(cases=[],duration_ms=MS,status="running")
    try:
        with watchdog(dll,report) as auth:
            old.setup(dll,report)
            for kind,level in ((1,50),(1,100),(2,50),(2,100)):
                case=dict(kind=kind,level=level,runs=[])
                report["cases"].append(case)
                group(dll,case,auth,kind,level,(3,4))
                case["complete"]=True
        report["status"]="completed"
    finally:
        dll.close58()
        with gzip.open(root/"confirmation.json.gz","wt") as f:
            json.dump(report,f,allow_nan=False)
    matched(root)


def matched(root):
    cases=[]
    for tag in ("pressure","confirmation"):
        with gzip.open(root/(tag+".json.gz")) as stream:
            report=json.load(stream)
        if report["status"]!="completed":
            raise ValueError("Incomplete sweep")
        cases.append(report["cases"])
    result=[]
    for a,b in zip(*cases,strict=True):
        if (a["kind"],a["level"])!=(b["kind"],b["level"]):
            raise ValueError("Mismatched load")
        accepted=[]
        for r in a["runs"]+b["runs"]:
            if all(len(r["blocks"][m]["rows"])==MS*r["hz"]//1000 for m in ("sharp","gpu","npu")):
                accepted.append(r)
        for row in compare({"cases":[dict(a,runs=accepted)]}):
            row["orders"]=[r["pair"] for r in accepted if r["hz"]==row["hz"]]
            result.append(row)
    (root/"matched.json").write_text(json.dumps(result,indent=1,allow_nan=False))


def main(root):
    report=dict(openvino=ov.__version__,duration_ms=MS,cases=[],energy_per_frame=None,
                sequence=SEQUENCE,status="building")
    dll=None
    def save():
        with gzip.open(root/"pressure.json.gz","wt") as f:
            json.dump(report,f,allow_nan=False)
        (root/"paired.json").write_text(json.dumps(compare(report),indent=1,allow_nan=False))
    try:
        dll=old.build()
        for kind,level in ((1,50),(1,100),(2,50),(2,100)):
            if report["cases"]:
                sleep(25)
            case=dict(kind=kind,level=level,runs=[])
            report["cases"].append(case)
            report["status"]="running"
            with watchdog(dll,case,report.get("luids")) as auth:
                if "device" not in report:
                    old.setup(dll,report)
                group(dll,case,auth,kind,level)
            case["complete"]=True
            save()
        report["status"]="completed"
    except (Exception,KeyboardInterrupt) as e:
        report.update(status="stopped",error=str(e) or type(e).__name__)
        raise
    finally:
        if dll:
            dll.close58()
        save()


def directory():
    root=ROOT/f"results/phase59_{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    return root


if __name__=="__main__":
    main(directory())
