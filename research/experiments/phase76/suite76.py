"""Owned queue attribution, sharing the Phase 74 watchdog and Phase 75 event joins."""
import argparse
import ctypes as ct
import gzip
import json
from pathlib import Path
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase75"))
import suite75 as prior
from analysis73 import join, stats
from analysis75 import observed
from report75 import per_block

RATES = (97,95,90)


def schedule(stage, pct=None):
    if stage in ("baseline","calibrate"):
        arms = ["native","capture","control","unmarked","off"]
        if stage=="calibrate":
            arms = ["native","capture","control","off"]
        orders = [arms,arms[::-1]]
    elif stage=="screen":
        orders = [["control","S97","X97","X95"],["S95","S90","X90","control"]]
    elif stage=="confirm" and pct in RATES:
        arms = ["control",f"S{pct}",f"X{pct}"]
        orders = [arms[::(-1)**i] for i in range(6)]
    else:
        raise ValueError("Select one screened percentage for confirmation")
    return [[(name,name!="off") for name in group] for group in orders]


def trial(owner,b,check,reference):
    arm = b["mode"]
    rate = round(reference*10*int(arm[1:])) if arm[0] in "SX" else 0
    mode = {"native":"native720","capture":"capture"}.get(arm,"ring")
    b.update(arm=arm,mode=mode,pool=4,reference_fps=reference,warmup_ms=1000,
             source_mhz=rate if arm.startswith("S") else 0,
             preview_mhz=rate if arm.startswith("X") else 0)
    if arm!="native":
        b.update(policy={"capture":79,"unmarked":86}.get(arm,b["preview_mhz"] or 78),
                 depth=1 if arm=="capture" else 2)
    prior.prev.trial74("check",owner,b,check,prior.drain,1000,2000)
    if mode=="ring":
        waits = (ct.c_double*512)()
        owner.dll.read75.restype = None
        owner.dll.read75(waits)
        b["capacity_ms"] = list(waits[:len(b["rows"])])
        if not any(r[8]==1 for r in b["rows"]):
            raise ValueError("No preview submissions")


def source_metrics(b,hz):
    a,z = b["bounds"]
    src = {i:r for i,r in enumerate(b["source"],1) if a<=r[3]<z}
    last = 0
    for i,r in enumerate(b["source"],1):
        if not (len(r)>=13 and last<=r[11]<=i and r[11].is_integer()
                and r[10]<=r[1] and r[3]<=r[12]):
            raise ValueError("Invalid fence watermark or timestamps")
        last = r[11]
    result = dict(outstanding=stats(i-r[11] for i,r in src.items()),
                  fence_sample_delay=stats(r[12]-r[3] for r in src.values()),
                  scheduled_late=stats(r[1]-r[10] for r in src.values()))
    # Independent interval censoring. The fence was still outstanding at
    # the previous read and had completed by the first covering read.
    lo,hi = [],[]
    rows = b["source"]
    for i,r in src.items():
        end = next((k for k in range(i-1,len(rows)) if rows[k][11]>=i),None)
        if end is not None:
            lo.append(max(0,rows[end-1][3]-r[3]) if end else 0)
            hi.append(rows[end][12]-r[3])
    result.update(fence_lower=stats(lo),fence_upper=stats(hi))
    if not b["observer"]:
        return result
    pm = join({i:r[2:4] for i,r in src.items()},b["events"][0],hz)
    ends = {i:e[1]*1000/hz+e[4] for i,e in pm.items() if e[4] is not None and e[4]>=0}
    result.update(return_backlog=stats(end-src[i][3] for i,end in ends.items()),
                  prewait_render=stats(end-src[i][0] for i,end in ends.items()),
                  render_callback=stats(r[0]-ends[r[2]] for r in b.get("rows",[])
                                        if r[8] in (1,5) and r[2] in ends))
    return result


def summarize_rows(rows):
    groups = {}
    for row in rows:
        arm,m = row["arm"],row["metrics"]
        if not m:
            continue
        values = per_block(row) if "capacity" in m else {"source_fps":m["source_fps"]}
        for k in ("gpu","opportunity","present","draw_host","source_period","outstanding",
                  "fence_lower","fence_upper","return_backlog","prewait_render",
                  "render_callback","return_callback","marker_gpu","marker_retire"):
            if m.get(k):
                values[k] = m[k]["mean"]
        for k,v in row["resources"].items():
            if v:
                values[k] = v["mean"]
        if not m.get("return_backlog") or m["return_backlog"]["n"]!=m["source"]:
            for k in ("return_backlog","prewait_render","render_callback"):
                values.pop(k,None)
        groups.setdefault(arm,{})[row["round"]] = values
    summary = {}
    for arm,rounds in groups.items():
        summary[arm] = {}
        for metric in sorted(set().union(*rounds.values())):
            values = [r[metric] for r in rounds.values() if r.get(metric) is not None]
            if not values:
                continue
            item = dict(n=len(values),mean=mean(values),low=min(values),high=max(values))
            summary[arm][metric] = item
            if arm!="control" and len(rounds)==6:
                base = groups["control"]
                delta = []
                for i in range(0,6,2):
                    pair = [(rounds[j].get(metric),base[j].get(metric)) for j in (i,i+1)]
                    delta.append(mean(a-b for a,b in pair) if all(a is not None and b is not None for a,b in pair) else None)
                item["paired_delta"] = delta
    return summary


def analyze(data):
    report = prior.prev.summarize(dict(data,stage="queue"))
    blocks = [b for case in data["rounds"] for b in case["blocks"]]
    for row,b in zip(report["blocks"],blocks,strict=True):
        row["arm"] = b["arm"]
        m = row["metrics"]
        if not m:
            continue
        m.update(source_metrics(b,data["qpc_hz"]))
        if b["arm"]=="unmarked":
            for key in ("unused","unique","unique_per_s","cohort_unique","repeats","marker_gpu"):
                m[key] = None
        elif "capacity_ms" in b:
            m.update(observed(b,data["qpc_hz"]))
    if data["complete"] and data["stage"] in ("baseline","calibrate"):
        controls = [r["metrics"] for r in report["blocks"] if r["arm"]=="control"]
        if len(controls)!=2 or not all(m["exact_replay"] and m["gpu"] for m in controls):
            raise ValueError("Incomplete calibration")
        report["reference_fps"] = mean(m["source_fps"] for m in controls)
    report["summary"] = summarize_rows(report["blocks"])
    return report


def write(root,data):
    (root/"comparison.json").write_text(json.dumps(analyze(data),indent=1,allow_nan=False)+"\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage",choices=("baseline","calibrate","screen","confirm","analyze"))
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--pct",type=int,choices=RATES)
    args = parser.parse_args()
    if args.stage=="analyze":
        with gzip.open(args.archive/"raw.json.gz","rt") as f:
            write(args.archive,json.load(f))
    else:
        ref = 0
        if args.stage not in ("baseline","calibrate"):
            calibration = json.loads((args.archive/"comparison.json").read_text())
            ref = calibration["reference_fps"]
            if not calibration["complete"] or not 12<=ref<=120:
                raise ValueError("Invalid calibration")
        prior.prev.campaign(args.stage,schedule(args.stage,args.pct),
                            lambda _,owner,b,check:trial(owner,b,check,ref),write,76)
