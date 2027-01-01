"""Offline reduction. Keep ETW holes, queue time and failed gates explicit."""
import json
from pathlib import Path
from statistics import mean
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / name) for name in ("phase54", "phase73")]
from analysis73 import join, stats
from suite import quality

SAMPLES = (3, 4, 5, 32)


def work(width):
    height = width*9//16
    scene = 2*((width+15)//16)*((height+15)//16)*256
    scale = 120*68*64 if width != 1920 else 0
    return scene + scale + 27*5*256


def timings(case, trace):
    if trace.shape != (132, 7) or not np.isfinite(trace).all():
        raise ValueError("Expected 12 warm-up and 120 timed frames")
    if case["invocations"] != [work(case["width"])] * len(SAMPLES):
        raise ValueError("Unexpected shader invocations")
    t = trace[12:]
    if (np.any(np.diff(t[:, :3].ravel()) < 0) or np.any(t[:, 3:] < 0)
            or np.any(np.diff(t[:, 2]) <= 0) or np.any(t[:, 3] <= 0)):
        raise ValueError("Invalid timeline")
    start, end = t[0, 0], t[-1, 2]
    elapsed = (end-start)/1000
    dt = np.diff(t[:, 2])
    hz = case["qpc_hz"]
    events = join({i: r[1:3] for i, r in enumerate(t)}, case["events"], hz)
    shown = {i: e[1]*1000/hz+e[5] for i, e in events.items() if e[5] and e[5] > 0}
    shown_times = sorted(set(shown.values()))
    samples = [s["values"] for s in case["samples"] if start <= s["monotonic_ns"]/1e6 < end]

    def avg(key, engine=False):
        values = [(s["busiest_instance_percent"] if engine else s).get(key) for s in samples]
        return mean(v for v in values if v is not None) if any(v is not None for v in values) else None

    return dict(submissions=len(t), submitted_per_s=len(t)/elapsed,
                gpu_frame_ms=stats(t[:, 3:].sum(axis=1)), scene_ms=stats(t[:, 3]),
                easu_ms=stats(t[:, 4]) if case["width"] != 1920 else None,
                hud_ms=stats(t[:, 5]), backbuffer_copy_ms=stats(t[:, 6]),
                recording_wall_ms=stats(t[:, 1]-t[:, 0]), present_ms=stats(t[:, 2]-t[:, 1]),
                return_interval_ms=stats(dt), return_jitter_ms=float(dt.std()),
                slowest_one_percent_per_s=1000/float(np.sort(dt)[-int(np.ceil(.01*len(dt))):].mean()),
                matched=len(events), positive=len(shown) if events else None,
                distinct_display_times=len(shown_times) if events else None,
                observer_error=bool(case.get("observer_error")),
                renderer_cpu_ms_per_frame=case["renderer_cpu_ms"]/len(t),
                display_event_per_s=len(shown_times)/elapsed if len(events)==len(t) else None,
                display_interval_ms=stats(np.diff(shown_times)) if len(events)==len(t) else None,
                begin_to_positive_ms=stats(ms-t[i, 0] for i, ms in shown.items()),
                present_to_positive_ms=stats(e[5] for e in events.values() if e[5] and e[5]>0),
                invocations=case["invocations"][0], working_set_bytes=case["working_set_bytes"],
                sample_count=len(samples), system_cpu_pct=avg("system_cpu_utilization_percent"),
                gpu_busiest_pct=avg("renderer_gpu", True), npu_busiest_pct=avg("renderer_npu", True),
                package_power_counter_w=avg("package_power_watts"))


def frame(path, idx):
    rgba = np.fromfile(path/f"{idx}.rgba", np.uint8).reshape(1080, 1920, 4)
    if np.any(rgba[:, :, 3] != 255) or np.ptp(rgba[72:, :, :3]) == 0:
        raise ValueError("Incomplete render")
    return rgba


def compare(ref, image, previous):
    if not np.array_equal(ref[:72, :420], image[:72, :420]):
        raise ValueError("HUD changed")
    metrics, error = quality(ref, image, previous)
    delta = cv2.absdiff(ref, image)
    metrics["rgb_mae"] = list(cv2.mean(delta)[:3])
    metrics["psnr_rgb_db"] = cv2.PSNR(ref[:, :, :3], image[:, :, :3]) if np.any(delta) else None
    metrics["identical"] = not np.any(delta)
    return metrics, error


def comparisons(rows):
    native = next((r for r in rows if r["width"] == 1920 and r["complete"]), None)
    if native is None:
        return []
    results = []
    for row in rows:
        if not row["complete"] or row is native:
            continue
        if any(row[k] != native[k] for k in ("stage", "light", "sync", "display")):
            raise ValueError("Unmatched native comparison")

        def change(field):
            a, b = native[field], row[field]
            return (b/a-1)*100 if a and b is not None else None

        results.append(dict(width=row["width"],
            scene_ms_saved=native["scene_ms"]["mean"]-row["scene_ms"]["mean"],
            gpu_ms_saved=native["gpu_frame_ms"]["mean"]-row["gpu_frame_ms"]["mean"],
            submitted_pct_change=change("submitted_per_s"),
            display_pct_change=change("display_event_per_s")))
    return results


def report(root, destination):
    result = []
    for file in sorted(root.glob("*/raw.json")):
        case = json.loads(file.read_text())
        width = case["width"]
        row = {k: case[k] for k in ("stage","preset","width","light","sync","complete","display")}
        row["sequence"] = case.get("sequence", 0)
        result.append(row)
        if not case["complete"]:
            row["error"] = case["error"].replace(str(HERE.parents[2]), "<repo>")
            sample = case["passive"][-1] if case.get("passive") else {}
            row["passive"] = {k: sample.get(k) for k in ("safety_valid","thermal_zone_max_celsius",
                "core_average_c","cpu_package_c","thermal_throttling","thermal_state")}
            continue
        row["coverage"] = case["coverage"]
        row.update(timings(case, np.loadtxt(file.parent/"timing.txt")))
        if width != 1920 and (root/"1920/raw.json").exists():
            native = json.loads((root/"1920/raw.json").read_text())
            if not native["complete"] or any(native[k] != case[k] for k in ("light", "sync", "display", "stage")):
                continue
            previous = None
            row["quality"] = {}
            for idx in SAMPLES:
                ref, img = frame(root/"1920", idx), frame(file.parent, idx)
                metrics, previous = compare(ref, img, previous if idx in (4, 5) else None)
                row["quality"][idx] = metrics
                if idx == 3:
                    crop = np.hstack([np.vstack([a[:72,:420], a[610:850,810:1230]]) for a in (ref,img)])
                    if not cv2.imwrite(str(destination/f"native_vs_{width}.png"), cv2.cvtColor(crop,cv2.COLOR_RGBA2BGR)):
                        raise OSError("Cannot write crop")
    if not result:
        raise ValueError("No case records")
    summary = dict(output=[1920,1080],warmup=12,planned_frames=120,
                   cases=sorted(result, key=lambda r: r["sequence"]), vs_native=comparisons(result))
    (destination/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    target = HERE.parents[2]/"results"/folder.name
    target.mkdir()
    report(folder, target)
