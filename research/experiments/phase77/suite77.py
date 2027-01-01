"""Phase 77 owned-source trials. Preserve Phase 75 B and the Phase 76 gates."""
import ctypes as ct
import gzip
import json
import sys
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase76"))
import suite76 as prev
from analysis73 import stats, join
from analysis75 import observed
from flips import flip_endpoint, transition_metrics

base = prev.prior.prev


def schedule(stage):
    if stage=="confirm":
        return [[(m,True) for m in arms] for arms in (
            ("native1080","native720","ring"), ("paced_native720","paced_ring"),
            ("paced_ring","paced_native720"), ("ring","native720","native1080"))]
    if stage=="transition":
        arms = ["free","fixed","s97","adaptive"]
    elif stage=="cost":
        arms = ["native1080","native720","capture","pass","ring"]
    elif stage=="endpoints":
        arms = ["native1080","native720","pass","ring"]
    elif stage in ("paced","paced_flips"):
        arms = ["native720","ring"]
    else:
        raise ValueError("Unknown stage")
    return [[(m,True) for m in arms[::(-1)**i]] for i in range(4)]


def trial(stage,owner,b,check,*,ring_policy=78,sample_window=None):
    paced = stage.startswith("paced") or b["mode"].startswith("paced_")
    mode = b["mode"] = b["mode"].removeprefix("paced_")
    b.update(arm=mode,flips=stage!="cost",source_mhz=41952 if paced else 0,
             pool=4,warmup_ms=1000,check_visible=mode.startswith("native"))
    if stage=="transition":
        b.update(mode="ring",transition=2 if mode=="adaptive" else 1,
                 source_mhz={"free":0,"fixed":43250,"s97":41952,"adaptive":41952}[mode])
        mode="ring"
    if not b["check_visible"]:
        b.update(policy={"ring":ring_policy,"pass":87,"capture":79}[mode],depth=1 if mode=="capture" else 2)
    duration={"transition":2700,"confirm":3000}.get(stage,2000)
    base.trial74("check",owner,b,check,prev.prior.drain,1000,duration,sample_window)
    if mode in ("ring","pass"):
        records=((ct.c_double*6)*512)()
        owner.dll.read77.restype=None
        owner.dll.read77(records)
        b["preview_flips"]=[list(x) for x in records[:len(b["rows"])]]
        waits=(ct.c_double*512)()
        owner.dll.read75.restype=None
        owner.dll.read75(waits)
        b["capacity_ms"]=list(waits[:len(b["rows"])])
        if not any(r[8]==1 for r in b["rows"]):
            raise ValueError("No preview submissions")


def analyze(data):
    result=base.summarize(dict(data,stage="endpoints"))
    result["stage"]=data["stage"]
    blocks=[b for group in data["rounds"] for b in group["blocks"]]
    for row,b in zip(result["blocks"],blocks,strict=True):
        m=row["metrics"]
        if not m:
            continue
        m.update(prev.source_metrics(b,data["qpc_hz"]))
        row["arm"]=b["arm"]
        row["source_mhz"]=b["source_mhz"]
        if b["mode"]=="pass":
            m["dequeue_dependency_enqueue"]=m.pop("dequeue_fence")
        if b.get("transition"):
            m["segments"]=transition_metrics(b)
        visible=not b.get("check_visible") or (len(b.get("visible",[]))==4 and all(b["visible"]))
        if b.get("flips") and visible:
            m["dxgi"]=flip_endpoint(b,data["qpc_hz"])
        a,z=b["bounds"]
        source={i:s for i,s in enumerate(b["source"],1) if a<=s[3]<z}
        if "capacity_ms" in b:
            m.update(observed(b,data["qpc_hz"]))
            success=[r for r in b["rows"] if r[8]==1 and r[2] in source]
            m["legacy_dequeue_return"]=stats(r[7]-r[1] for r in success)
            pm=join({i:r[6:8] for i,r in enumerate(success)},b["events"][1],data["qpc_hz"])
            outputs={i:source[r[2]] for i,r in enumerate(success)}
            expected=len(success)
            ids={i:r[2] for i,r in enumerate(success)}
        else:
            pm=join({i:r[2:4] for i,r in source.items()},b["events"][0],data["qpc_hz"])
            positives={i:e[1]*1000/data["qpc_hz"]+e[5] for i,e in pm.items() if e[5] is not None and e[5]>0}
            m["native_visible"]=b.get("visible")
            m["native_positive"]=len(positives)
            m["native_age"]=stats(t-source[i][0] for i,t in positives.items())
            outputs=source
            expected=len(source)
            ids={i:i for i in source}
        m["endpoint_matches"]=len(pm)
        m["endpoint_expected"]=expected
        if len(pm)!=expected or not expected or not visible:
            continue
        verified={}
        post_return=[]
        dequeue_to_event=[]
        for i,e in pm.items():
            if e[5] is not None and e[5]>0:
                if ids[i] in verified:
                    continue
                event=e[1]*1000/data["qpc_hz"]+e[5]
                verified[ids[i]]=(event,outputs[i][0])
                if "capacity_ms" in b:
                    post_return.append(event-success[i][7])
                    dequeue_to_event.append(event-success[i][1])
        times=[t for t,start in verified.values()]
        if any(t<start for t,start in verified.values()):
            raise ValueError("Invalid display age")
        intervals=[y-x for x,y in zip(times,times[1:])]
        if any(delta<0 for delta in intervals):
            raise ValueError("Reversed OS events")
        m["endpoint"]=dict(n=len(times),distinct_s=len(times)*1000/(z-a),
             coverage=len(times)/len(source),unused=len(source)-len(times),
             preview_return_to_event=stats(post_return),dequeue_to_event=stats(dequeue_to_event),
             age=stats(t-start for t,start in verified.values()),interval=stats(intervals),
             jitter=statistics.pstdev(intervals) if intervals else None)
    result["paired"]=pairs(result,"endpoint")
    result["dxgi_pairs"]=pairs(result,"dxgi")
    return result


def pairs(result,key):
    out=[]
    for ref in result["blocks"]:
        if ref["mode"]!="native720" or not ref["metrics"]:
            continue
        for row in result["blocks"]:
            if (row["round"]!=ref["round"] or row["mode"] not in ("pass","ring")
                    or not row["metrics"] or row["source_mhz"]!=ref["source_mhz"]):
                continue
            left,right=ref["metrics"],row["metrics"]
            a,b=left.get(key),right.get(key)
            if a and b and a["age"] and b["age"] and not (a.get("invalid") or b.get("invalid")):
                out.append(dict(round=row["round"],mode=row["mode"],source_mhz=row["source_mhz"],
                                increment_ms=b["age"]["mean"]-a["age"]["mean"],
                                source_delta=right["source_fps"]-left["source_fps"]))
    return out


def write(root,data):
    (root/"comparison.json").write_text(json.dumps(analyze(data),indent=1,allow_nan=False)+"\n")


if __name__=="__main__":
    stage=sys.argv[1]
    if stage=="analyze":
        root=Path(sys.argv[2])
        with gzip.open(root/"raw.json.gz","rt") as f:
            write(root,json.load(f))
    else:
        base.campaign(stage,schedule(stage),trial,write,77)
