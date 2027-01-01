"""Bounded owned-renderer only. Each group has a separate emergency watchdog."""
import ctypes as ct
import gzip
import json
from pathlib import Path
import sys
import time
from datetime import datetime, UTC

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase73"))
import suite73 as base
from paired74 import compare
from analysis73 import summarize as original, stats, join

POLICY = dict(copy=74, dispatch=75, sharp=76, **{"pass":77}, ring=78, capture=79)
FIELDS = ("marker_retire", "flush", "copy_boundary", "submit_cpu", "retire_cpu",
          "exact_replay", "marker_gpu", "copy_gpu", "sharp_gpu", "output_copy_gpu")


def display_events(b, hz):
    # Intel MetricsCalculatorDisplay.cpp returns zero for non-displayed presents.
    a, z = b["bounds"]
    preview = [r for r in b["rows"] if r[8]==1 and a<=r[7]<z]
    events = join({i:r[6:8] for i,r in enumerate(preview)}, b["events"][1], hz)
    ids = set()
    ages = []
    for i,e in events.items():
        ident = int(preview[i][2])
        if ident and e[5] is not None and e[5]>0:
            ids.add(ident)
            ages.append(e[1]*1000/hz + e[5] - b["source"][ident-1][0])
    return dict(matched=len(events), distinct=len(ids), age=stats(ages))


def summarize(data):
    blocks = [b for case in data["rounds"] for b in case["blocks"]]
    # Reuse the source cohort and ID validation for all fence-only endpoints.
    cases = [dict(c, blocks=[dict(b, mode="capture") if b["mode"] in ("copy","dispatch")
                             else b for b in c["blocks"]]) for c in data["rounds"]]
    report = original(dict(data, rounds=cases))
    for result, b in zip(report["blocks"], blocks):
        mode = result["mode"] = b["mode"]
        m = result["metrics"]
        if m and len(b.get("events",[]))==2:
            m["preview_display_evidence"] = display_events(b, data["qpc_hz"])
        if not m or "detail" not in b:
            continue
        a,z = b["bounds"]
        rows = [(r, extra) for r, extra in zip(b["rows"], b["detail"], strict=True)
                if a <= r[1] < z and r[8] in (1,2,5)]
        if mode in ("dispatch","sharp","ring"):
            m["exact_replay"] = b["detail"][0][5] == 1
        for j,key in enumerate(FIELDS):
            if j==5 or (mode=="capture" and j==7) or (mode=="pass" and j==8):
                continue
            if mode in ("capture","copy") and j in (3,4,8,9):
                continue
            m[key] = stats(x[j] for r,x in rows if x[j]>=0)
        if mode=="ring":
            m["dequeue_dependency_enqueue"] = m.pop("dequeue_fence")
        elif mode=="dispatch":
            m["dequeue_dispatch_retired"] = m.pop("dequeue_fence")
    if data['complete'] and data['stage']=='pairs':
        report['paired'] = compare(report['blocks'])
    return report



def schedule(stage):
    if stage == "check":
        yield [("native720", False), ("native720", True), ("native1080", True)]
        yield [("sharp", True), ("sharp", False)]
    elif stage == "isolate":
        yield [(m, True) for m in ("native720", "capture", "copy", "dispatch")]
        yield [(m, True) for m in ("sharp", "pass", "ring")]
    elif stage == "pairs":
        for i in range(6):
            yield [("sharp", True), ("ring", True)][::(-1)**i]
    else:
        raise ValueError("Expected check, isolate or pairs")


def write(root, data):
    report = summarize(data)
    (root/"comparison.json").write_text(json.dumps(report, indent=1, allow_nan=False)+"\n")


def trial74(stage,owner,b,check,drain=None,warmup=400,duration=1400,sample_window=None):
    mode = b["mode"]
    if stage != "check" and mode in POLICY:
        b.update(policy=POLICY[mode], depth=2 if mode=="ring" else 1)
    base.trial(owner, b, check, duration, drain, warmup, sample_window)
    if "policy" in b:
        detail = ((ct.c_double*10)*512)()
        owner.dll.read74.restype = None
        owner.dll.read74(detail)
        b["detail"] = [list(x) for x in detail[:len(b["rows"])]]
        if mode in ("sharp","dispatch","ring") and detail[0][5]!=1:
            raise ValueError("Missing Sharp verification")
        if b["lost"] or (b["policy"]!=86 and any(not r[2] for r in b["rows"] if r[8] in (1,2,5))):
            raise ValueError("Missing marker")


def main(stage):
    campaign(stage, list(schedule(stage)), trial74, write, 74)


def campaign(stage, groups, run_block, report, phase):

    owner = base.Owner(base.build())
    root = base.ROOT / datetime.now(UTC).strftime(f"results/phase{phase}_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root.name, flush=True)
    data = dict(stage=stage, qpc_hz=base.FREQ.value, fields=list(base.FIELDS),
                rounds=[], complete=False, observer_drain_ms=1600, detail_fields=FIELDS)
    try:
        for i, order in enumerate(groups):
            time.sleep(25)
            case = dict(blocks=[], complete=False, round=i)
            data["rounds"].append(case)
            with base.monitor72.monitor(owner, case) as check:
                if case["display"] != dict(primary_wh=[1920,1080], refresh_hz=60):
                    raise RuntimeError("Expected 1080p60 primary")
                for mode, on in order:
                    b = dict(queue=0, mode=mode, observer=on, phase_ms=(7*i)%16)
                    case["blocks"].append(b)
                    run_block(stage,owner,b,check)
            case["complete"] = True
            print("Complete group", i, flush=True)
        data["complete"] = True
    except BaseException as exc:
        data["error"] = type(exc).__name__ + ": " + str(exc).replace(str(base.ROOT), "<repo>")
        raise
    finally:
        with gzip.open(root/"raw.json.gz", "wt") as f:
            json.dump(data, f, allow_nan=False)
        report(root, data)


if __name__ == "__main__":
    main(sys.argv[1])
