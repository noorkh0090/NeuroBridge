"""Preview-only admission experiment on the Phase 74 owned renderer."""
import ctypes as ct
import gzip
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"phase74"))
import suite74 as prev
from analysis75 import observed
from report75 import aggregate, paired

ARMS = {"A":76, "B":78, "C":80, "D":81, "flag":82, "poolC":83, "poolD":84, "poolB":85}


def schedule(stage):
    if stage == "observer":
        return [[("B",on) for on in order] for order in ((False,True),(True,False))]
    if stage == "screen":
        return [[(arm,True) for arm in ("A","B","C","D","flag")]]
    if stage in ("pairs","poolC","poolD","poolB"):
        order = list("ABCD") if stage=="pairs" else [stage[-1],stage]
        return [[(arm,True) for arm in order[::(-1)**i]] for i in range(6)]
    raise ValueError("Expected observer, screen, pairs, poolB, poolC or poolD")


def drain(pm,b,check):
    events = b["events"] = [[] for _ in pm.pids]
    batches = b["batches"] = []
    end = b["bounds"][1]
    for i in range(13):
        if i:
            time.sleep(.2)
        check()
        batch = [pm.read(pid) for pid in pm.pids]
        batches.append([len(x) for x in batch])
        for saved, rows in zip(events,batch,strict=True):
            saved.extend(rows)
        if all(any(e[1]*1000/prev.base.FREQ.value>end for e in stream) for stream in events):
            break


def trial(stage,owner,b,check):
    arm = b["mode"]
    b.update(arm=arm,mode="sharp" if arm=="A" else "ring",warmup_ms=800,
             pool=2 if arm.startswith("pool") else 4)
    b.update(policy=ARMS[arm],depth=1 if arm=="A" else 2)
    prev.trial74("check",owner,b,check,drain,800,1800)
    waits = (ct.c_double*512)()
    owner.dll.read75.restype = None
    owner.dll.read75(waits)
    b["capacity_ms"] = list(waits[:len(b["rows"])])
    if not any(r[8]==1 for r in b["rows"]):
        raise ValueError("No successful submissions")


def write(root,data):
    result = prev.summarize(dict(data,stage="preview"))
    blocks = [b for c in data["rounds"] for b in c["blocks"]]
    for row,b in zip(result["blocks"],blocks,strict=True):
        row["arm"] = b["arm"]
        if row["metrics"] and "capacity_ms" in b:
            row["metrics"].update(observed(b,data["qpc_hz"]))
    result["summary"] = aggregate(result["blocks"])
    if data["complete"] and len(data["rounds"])==6:
        result["paired_delta"] = paired(result["blocks"])
    (root/"comparison.json").write_text(json.dumps(result,indent=1,allow_nan=False)+"\n")


if __name__=="__main__":
    stage = sys.argv[1]
    if stage=="analyze":
        root = Path(sys.argv[2])
        with gzip.open(root/"raw.json.gz","rt") as f:
            write(root,json.load(f))
    else:
        prev.campaign(stage,schedule(stage),trial,write,75)
