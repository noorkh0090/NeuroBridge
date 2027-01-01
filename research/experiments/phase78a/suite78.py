"""Phase 78A. Owned 720p source, external GPU preview, no neural lane."""
import argparse
from collections import Counter
import ctypes as ct
from ctypes import wintypes as wt
import gzip
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase77"))
import suite77 as control
from nb import client_size

POLICIES = {"sharp": 78, "sync": 90, "dcomp": 93, "flip": 94}
DIAGNOSTICS = {"hidden":91, "held":92}


def schedule(stage):
    if stage == "screen":
        orders = [("native720", "sharp", "sync", "native1080")]
    elif stage == "visibility":
        orders = [("native720", "capture", "sharp", "native1080"),
                  ("native1080", "sharp", "capture", "native720")]
    elif stage == "paced":
        orders = [("native720", "sharp", "sync"), ("sync", "sharp", "native720")]
    elif stage == "cover":
        orders = [("hidden","held","sharp"), ("sharp","held","hidden")]
    elif stage in ("dcomp","flip"):
        orders = [("sharp", stage), (stage, "sharp")]
    elif stage in ("pairs","paced_pairs"):
        orders = [("sharp", "sync")[::(-1)**i] for i in range(6)]
    else:
        raise ValueError("Unknown stage")
    # One independently supervised case and a 25 s cooldown per block.
    return [[(f"{i}:{arm}", True)] for i, order in enumerate(orders) for arm in order]


def sample_window(block, hwnd):
    """Geometry/visibility samples only. Never enumerate or log other window titles."""
    user = ct.WinDLL("user32")
    user.FindWindowW.restype = user.GetForegroundWindow.restype = user.WindowFromPoint.restype = wt.HWND
    source = wt.HWND(hwnd)
    preview = user.FindWindowW("NeuroBridgeESPCNOutput", "NeuroBridge")
    owner = wt.DWORD()
    if preview:
        user.GetWindowThreadProcessId(wt.HWND(preview), ct.byref(owner))
    visible = bool(user.IsWindowVisible(source) and not user.IsIconic(source))
    hit = user.WindowFromPoint(wt.POINT(500,300)) == hwnd
    rect = wt.RECT()
    own = bool(preview and owner.value == os.getpid() and user.IsWindowVisible(wt.HWND(preview)))
    if own and not user.GetClientRect(wt.HWND(preview),ct.byref(rect)):
        raise RuntimeError("Cannot verify preview dimensions")
    block.setdefault("visibility", []).append(dict(
        source_visible=visible, foreground=user.GetForegroundWindow()==hwnd, hit_source=hit,
        source_wh=client_size(hwnd), preview_wh=client_size(preview) if own else None,
        preview_caller_wh=[rect.right,rect.bottom] if own else None,
        preview_dpi=user.GetDpiForWindow(wt.HWND(preview)) if own else None))
    if block["mode"] != "ring":
        block["check_visible"] = True
        block.setdefault("visible", []).append(visible and hit and not own)


def trial(stage, owner, b, check):
    pair, arm = b["mode"].split(":")
    b.update(pair=int(pair), phase_ms=(7*int(pair))%16, treatment=arm)
    if arm in DIAGNOSTICS:
        b.update(mode="ring",arm="ring",policy=DIAGNOSTICS[arm],depth=2,flips=True,
                 source_mhz=0,warmup_ms=1000,pool=4)
        print(stage,pair,arm,flush=True)
        control.base.trial74("check",owner,b,check,control.prev.prior.drain,1000,3000,sample_window)
        return
    b["mode"] = ("paced_" if stage.startswith("paced") else "") + ("ring" if arm in POLICIES else arm)
    print(stage, pair, arm, flush=True)
    control.trial("confirm",owner,b,check,ring_policy=POLICIES.get(arm,78),sample_window=sample_window)


def histogram(events):
    counts = Counter((int(e[2]), bool(e[5] is not None and e[5]>0)) for e in events.values())
    return {str(mode):dict(positive=counts[mode,True], other=counts[mode,False])
            for mode in sorted({mode for mode,_ in counts})}


def focused_pairs(result):
    """Post-run sensitivity check. Reject the whole pair on any failed focus sample."""
    def focused(row):
        return row["eligible"] and len(row["visibility"])==4 and all(
            sample["foreground"] and sample["hit_source"] for sample in row["visibility"])

    rows={(r["pair"],r["arm"]):r for r in result["blocks"]}
    return [p for p in result["paired"] if all(focused(rows[p["pair"],key])
            for key in (p["ref"],p["arm"]))]


def audit(row, b, hz):
    m = row["metrics"]
    a,z = b["bounds"]
    source = {i:r for i,r in enumerate(b["source"],1) if a<=r[3]<z}
    src = control.join({i:r[2:4] for i,r in source.items()},b["events"][0],hz)
    m["source_modes"] = histogram(src)
    m["source_complete"] = len(src)==len(source)
    seen = b.get("visibility",[])
    row["visibility"] = seen
    expected = (1920,1080) if b["mode"]=="native1080" else (1280,720)
    # The first screen lacks physical sizes. Only its native controls had
    # the original source visibility and hit-test evidence.
    visible = len(seen)==4 and all(x["source_visible"] and
        (tuple(x.get("source_wh") or ())==expected or
         ("source_wh" not in x and "capacity_ms" not in b and b["mode"].startswith("native")))
        for x in seen)
    if "capacity_ms" in b:
        visible = visible and all(tuple(x["preview_wh"] or ())==(1920,1080) for x in seen)
        calls = {i:r for i,r in enumerate(b["rows"]) if r[8]==1 and r[2] in source}
        pm = control.join({i:r[6:8] for i,r in calls.items()},b["events"][1],hz)
        m["preview_modes"] = histogram(pm)
        m["unmatched"] = len(calls)-len(pm)
        m["without_positive"] = sum(e[5] is None or e[5]<=0 for e in pm.values())
        if not m.get("exact_replay") or m["marker_loss"] or m["unknown"]:
            raise ValueError("Unverified Sharp output")
        # Include busy attempts in work spent on the same originating cohort.
        costs = [detail[k] for r,detail in zip(b["rows"],b["detail"],strict=True)
                 if r[8] in (1,2) and r[2] in source for k in (6,7,8,9)]
        n = m.get("endpoint",{}).get("n")
        m["gpu_ms_per_positive"] = sum(costs)/n if n and costs and min(costs)>=0 else None
    else:
        visible = visible and len(b.get("visible",[]))==4 and all(b["visible"])
    row["eligible"] = bool(visible and m.get("endpoint",{}).get("age"))


def analyze(data):
    if data["stage"]=="cover":
        return diagnose(data)
    result = control.analyze(data)
    blocks = [b for c in data["rounds"] for b in c["blocks"]]
    groups = {}
    for row,b in zip(result["blocks"],blocks,strict=True):
        row.update(pair=b["pair"],arm=b["treatment"],eligible=False)
        if row["metrics"]:
            audit(row,b,data["qpc_hz"])
            if row["eligible"]:
                groups.setdefault(row["pair"],{})[row["arm"]] = row
    # Each C++ process has its own source ID space. Compare arm means within a pair.
    deltas = []
    for pair,group in groups.items():
        for ref,arm in (("native720","sharp"),("native720","sync"),("sharp","sync"),("sharp","dcomp"),("sharp","flip")):
            if not {ref,arm}<=group.keys():
                continue
            x,y = group[ref]["metrics"],group[arm]["metrics"]
            if group[ref]["source_mhz"]!=group[arm]["source_mhz"]:
                raise ValueError("Mismatched pacing")
            p,q = x["endpoint"],y["endpoint"]
            deltas.append(dict(pair=pair,ref=ref,arm=arm,source_s=y["source_fps"]-x["source_fps"],
                positive_s=q["distinct_s"]-p["distinct_s"], coverage=q["coverage"]-p["coverage"],
                age_ms=q["age"]["mean"]-p["age"]["mean"],p95_ms=q["age"]["p95"]-p["age"]["p95"]))
    result["paired"] = deltas
    return result


def diagnose(data):
    # Measure only the source queue and processing of marked frames. The
    # deliberately frozen and hidden outputs cannot be performance candidates.
    cases = data["rounds"]
    blocks = [b for c in cases for b in c["blocks"]]
    result = control.base.summarize(dict(data,rounds=[
        dict(c,blocks=[dict(b,mode="dispatch") if b["treatment"] in DIAGNOSTICS else b
                       for b in c["blocks"]]) for c in cases]))
    result.update(stage="cover",paired=[])
    for row,b in zip(result["blocks"],blocks,strict=True):
        arm = b["treatment"]
        row.update(arm=arm,pair=b["pair"],eligible=False,visibility=b.get("visibility",[]))
        m = row["metrics"]
        if not m:
            continue
        if arm in DIAGNOSTICS:
            m["dequeue_dependency_enqueue"] = m.pop("dequeue_dispatch_retired")
            if sum(r[8]==1 for r in b["rows"])!=int(arm=="held"):
                raise ValueError("Unexpected diagnostic Present count")
        m.update(control.prev.source_metrics(b,data["qpc_hz"]))
        a,z = b["bounds"]
        source = {i:r[2:4] for i,r in enumerate(b["source"],1) if a<=r[3]<z}
        events = control.join(source,b["events"][0],data["qpc_hz"])
        m.update(source_modes=histogram(events),source_complete=len(events)==len(source))
        expected = () if arm=="hidden" else (1920,1080)
        row["eligible"] = bool(m["exact_replay"] and m["sharp_gpu"] and m["output_copy_gpu"]
            and not m["marker_loss"] and not m["unknown"] and len(b["visibility"])==4
            and all(x["source_visible"] and tuple(x["source_wh"])==(1280,720)
                    and tuple(x["preview_wh"] or ())==expected for x in b["visibility"]))
    return result


def write(root, data):
    (root/"comparison.json").write_text(json.dumps(analyze(data),allow_nan=False,indent=1)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("dcomp","flip","screen","visibility","cover","paced","pairs","paced_pairs","replay","focused"))
    parser.add_argument("archive",nargs="?",type=Path)
    args = parser.parse_args()
    if args.stage in ("replay","focused"):
        if not args.archive:
            parser.error("Specify the archive directory")
        with gzip.open(args.archive/"raw.json.gz") as f:
            report=analyze(json.load(f))
            print(json.dumps(focused_pairs(report) if args.stage=="focused" else report,allow_nan=False))
    else:
        control.base.campaign(args.stage,schedule(args.stage),trial,write,"78b" if args.stage in ("dcomp","flip") else "78a")
