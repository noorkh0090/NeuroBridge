"""Offline reduction for the owned raster host. No device or ETW session needed."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase80a"))
from report80 import frame, quality, join, stats


def classify(e):
    # The SDK can report a missing time without an explicit discard.
    _, _, _, kind, _, delay, _, dropped = e
    if dropped == 1 and delay is None and kind != 3:
        return "discarded"
    if dropped == 0 and delay is not None and delay > 0:
        if kind == 3:
            return "repeated"
        if kind in (0, 1, 2):
            return "positive"
    return "unknown"


def pacing(times):
    dt = np.diff(times)
    if not len(dt):
        return None
    if np.any(dt <= 0):
        raise ValueError("Timing order")
    return dict(interval_ms=stats(dt), jitter_ms=float(dt.std()),
                slowest_one_pct_hz=(1000 / float(np.sort(dt)[-int(np.ceil(len(dt)*.01)):].mean())
                                    if len(dt) >= 100 else None))


def event_metrics(c, rows, gpu_finish):
    hz, lo, n = c["qpc_hz"], c["warm"], c["frames"]
    spans = {i: [int(x)*1000/hz for x in r[4:6]] for i, r in enumerate(rows)}
    full = join(spans, c["events"], hz)
    matched = {i: e for i, e in full.items() if lo <= i < lo+n}
    counts = Counter(map(classify, matched.values()))
    counts["unknown"] += n - len(matched)
    shown = {i: e[1]*1000/hz + e[5] for i, e in matched.items() if classify(e) == "positive"}
    times = sorted(set(round(t*hz/1000) for t in shown.values()))
    complete = counts["unknown"] == 0 and counts["repeated"] == 0
    ordered = all(b >= a for a, b in zip(shown.values(), list(shown.values())[1:]))
    cadence = [t*1000/hz for t in times] if complete and ordered else []
    # The SDK supplies no DXGI PresentCount for this query. Validate it
    # independently in the host sequence and only join by strict QPC brackets.
    info = dict(rendered=n, submitted=n, present_s_ok=n, matched=len(matched),
                classified_pct=100*(n-counts["unknown"])/n,
                positive=counts["positive"], repeated=counts["repeated"],
                discarded=counts["discarded"], unknown=counts["unknown"],
                distinct_times=len(times), ordered=ordered,
                display_event_hz=((len(cadence)-1)*1000/(cadence[-1]-cadence[0])
                                  if len(cadence) > 1 else None),
                display_cadence=pacing(cadence),
                modes=dict(Counter(e[2] for e in matched.values())),
                pre_wait_age_ms=stats(t-int(rows[i, 0])*1000/hz for i, t in shown.items()),
                admitted_age_ms=stats(t-int(rows[i, 1])*1000/hz for i, t in shown.items()),
                present_to_event_ms=stats(matched[i][5] for i in shown),
                render_present_ms=stats(e[4] for e in matched.values() if e[4] is not None),
                gpu_end_to_event_ms=(stats(t-gpu_finish[i] for i,t in shown.items())
                                     if gpu_finish is not None else None),
                observer=dict(raw=len(c["events"]), unmatched=len(c["events"])-len(full),
                              batches=[k for _, k in c["polls"] if k],
                              final_unmatched_suffix=len(rows)-max(full, default=-1)-1,
                              first_read=c.get("first_read")))
    return info


def timings(c, clock, rows):
    hz, ghz = c["qpc_hz"], clock[0]
    lo, n = c["warm"], c["frames"]
    if (rows.shape != (lo+n+c["tail"], 13) or min(hz, ghz) <= 0
            or np.any(np.diff(rows[:, :6].ravel()) < 0)
            or np.any(np.diff(rows[:, 7]) != 1) or rows[0, 7] != 1
            or np.any(np.diff(rows[:, 8:].ravel()) < 0)
            or np.any(rows[:, 9] <= rows[:, 8]) or np.any(rows[:, 6] > 2)
            or np.any(rows[:, 6] < 0)):
        raise ValueError("Invalid clock, frame sequence or queue bounds")
    if len(c["raster"]) != 4 or any(a != 2672 or b <= 0 for a,b in c["raster"]):
        raise ValueError("Invalid replay workload")
    _, g0, q0, g1, q1 = clock
    drift = (q1-q0)*1000/hz - (g1-g0)*1000/ghz
    calibrated = abs(drift) < 1
    t = rows[lo:lo+n]
    wall = t[:, :6].astype(float)*1000/hz
    start, end = wall[0, 0], wall[-1, 5]
    gpu = (rows[:, 8:] - g0)*1000./ghz + q0*1000/hz
    g = gpu[lo:lo+n]
    samples = [s["values"] for s in c["samples"] if start <= s["monotonic_ns"]/1e6 < end]
    def avg(key, engine=False):
        values = [(s["busiest_instance_percent"] if engine else s).get(key) for s in samples]
        return mean(v for v in values if v is not None) if any(v is not None for v in values) else None

    return dict(submissions_hz=1000*n/(end-start), window_ms=end-start,
                return_cadence=pacing(wall[:, 5]), present_ms=stats(wall[:, 5]-wall[:, 4]),
                admission_ms=stats(wall[:, 1]-wall[:, 0]), reuse_ms=stats(wall[:, 2]-wall[:, 1]),
                record_ms=stats(wall[:, 3]-wall[:, 2]), execute_signal_ms=stats(wall[:, 4]-wall[:, 3]),
                previous_inflight=stats(t[:, 6]), calibration_drift_ms=drift,
                execute_to_gpu_ms=stats(g[:, 0]-wall[:, 3]) if calibrated else None,
                scene_ms=stats(g[:, 1]-g[:, 0]), gpu_ms=stats(g[:, 4]-g[:, 0]),
                easu_ms=stats(g[:, 2]-g[:, 1]) if c["width"] != 1920 else None,
                copy_ms=stats(g[:, 3]-g[:, 2]) if c["width"] != 1920 else None,
                hud_ms=stats(g[:, 4]-g[:, 3]), raster=c["raster"],
                cpu_ms_per_frame=c["renderer_cpu_ms"]/n, working_set_bytes=c["working_set_bytes"],
                sample_count=len(samples), system_cpu_pct=avg("system_cpu_utilization_percent"),
                gpu_3d_pct=avg("gpu_3d",True), package_power_counter_w=avg("package_power_watts"),
                thermal_coverage=c["coverage"],
                acpi_session_max_c=max((s["values"]["thermal_zone_max_celsius"] for s in c["samples"] if s["values"].get("thermal_zone_max_celsius") is not None), default=None),
                **event_metrics(c, rows, gpu[:, 4] if calibrated else None))


def compare(ref, img, previous):
    if not np.array_equal(ref[:52,:160], img[:52,:160]):
        raise ValueError("Native HUD changed")
    metrics, error = quality(ref, img, previous)
    metrics["rgb_mae"] = list(cv2.mean(cv2.absdiff(ref,img))[:3])
    metrics["psnr_rgb_db"] = cv2.PSNR(ref[:,:,:3], img[:,:,:3]) if any(metrics["rgb_mae"]) else None
    return metrics, error


def reduce_case(folder, c, native):
    row = {key: c.get(key) for key in ("stage", "width", "sequence", "complete", "display",
           "light", "sync", "latency", "present_flags", "warm", "tail", "frames")}
    if not c["complete"]:
        return dict(row, error=c["error"].replace(str(HERE.parents[2]), "<repo>"))
    with (folder/"timing.txt").open() as f:
        clock = list(map(int, f.readline().split()))
        row.update(timings(c, clock, np.loadtxt(f, dtype=np.int64)))
    if native and c["width"] != 1920:
        previous = None
        row["quality"] = {}
        for idx in (3,4,5,18):
            row["quality"][idx], previous = compare(frame(native,idx), frame(folder,idx),
                                                   previous if idx in (4,5) else None)
    return row


def report(root):
    inputs = [(p.parent,json.loads(p.read_text())) for p in sorted(root.glob("*/raw.json"))]
    if not inputs:
        raise ValueError("Missing raw session")
    dest = HERE.parents[2]/"results"/root.name
    dest.mkdir()
    def key(c):
        return (c["stage"], c["light"], c["sync"], c["latency"], c["display"]["refresh_hz"])
    refs = {key(c): p for p,c in inputs if c["complete"] and c["width"] == 1920}
    rows = [reduce_case(p,c,refs.get(key(c)) if c["complete"] else None) for p,c in inputs]
    for row in rows:
        print(row["stage"], row["width"], row.get("classified_pct"), row.get("display_event_hz"))
    (dest/"summary.json").write_text(json.dumps(dict(output=[1920,1080], cases=rows),
                                                indent=2, allow_nan=False)+"\n")
    if rows[0]["stage"] == "confirm" and len(rows)==4 and all(r["complete"] for r in rows):
        for idx in (3,18):
            crops = []
            for p,c in sorted(inputs,key=lambda x:-x[1]["width"]):
                a = frame(p,idx)
                crops.append(np.vstack([a[:52,:300],a[490:740,400:700]]))
            if not cv2.imwrite(str(dest/f"detail{idx}.png"), cv2.cvtColor(np.hstack(crops),cv2.COLOR_RGBA2BGR)):
                raise OSError("Cannot save comparison")


if __name__=="__main__":
    report(Path(sys.argv[1]))
