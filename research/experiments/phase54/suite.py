"""Bounded offscreen D3D11 replay with D3D12 discovery. No game access."""
import ctypes as ct
from datetime import datetime, UTC
import json
from pathlib import Path
import subprocess
import sys
import time

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT / "build/research54"
sys.path.insert(0, str(ROOT / "experiments"))
from thermal_guard import Guard, passive_gate

SCENES = ("masonry", "sky", "pan", "reeds", "reveal", "cpu_terrain")
MODES = "ABCDEF"
FIELDS = ("gpu_ms", "geometry_ms", "mask_ms", "ao_ms", "scale_ms",
          "cpu_submit_ms", "wall_ms", "completion_ms")
FRAMES = 8
PIXELS = 1920 * 1080


def check(error):
    if error:
        raise RuntimeError(error.decode(errors="replace"))


def build():
    import openvino as ov
    cmake = Path(ov.__file__).parent / "cmake"
    subprocess.run(["cmake", "-S", HERE, "-B", BUILD, "-A", "x64",
                    f"-DOpenVINO_DIR={cmake}"], check=True)
    subprocess.run(["cmake", "--build", BUILD, "--config", "Release"], check=True)
    dll = ct.CDLL(str(BUILD / "Release/render54.dll"))
    for fn in (dll.compile54, dll.probe54, dll.start54, dll.draw54):
        fn.restype = ct.c_char_p
    dll.memory54.restype = ct.c_size_t
    dll.draw54.argtypes = [ct.c_int]*3 + [ct.c_void_p]*3
    check(dll.compile54(str(HERE / "scene.hlsl")))
    return dll


def discover(dll, report):
    import openvino as ov
    info = (ct.c_int * 8)(*([-1]*8))
    error = dll.probe54(info)
    names = ("intel_device_id", "options6_hr", "vrs_tier", "tile_px", "additional_rates",
             "shared_fence_hr", "cross_adapter_heap_hr", "export_handle_hr")
    report["dx12"] = {k: v if v != -1 else None for k, v in zip(names, info)}
    if error:
        report["dx12_error"] = error.decode()
    if info[0] == -1:
        raise RuntimeError("No Intel hardware adapter")
    report["openvino"] = ov.__version__
    report["default_heap_import"] = "unverified"
    try:
        core = ov.Core()
        report["devices"] = core.available_devices
        report["npu"] = core.get_property("NPU", "FULL_DEVICE_NAME")
        context = core.get_default_context("NPU")
        report["context_device"] = context.get_device_name()
        report["context_keys"] = sorted(context.get_params())
    except (RuntimeError, AttributeError, TypeError) as exc:
        report["context_error"] = str(exc).splitlines()[0]


def imports(device_id):
    import openvino as ov
    import os
    with os.add_dll_directory(str(Path(ov.__file__).parent / "libs")):
        probe = ct.CDLL(str(BUILD / "Release/imports54.dll"))
    probe.imports54.restype = None
    stages = (ct.c_int*7)(*([-1]*7))
    errors = ct.create_string_buffer(2048)
    probe.imports54(device_id, stages, errors)
    names = ("factory", "device", "custom_heap", "placed", "export", "gpu", "npu")
    return dict(hresult={k: v if v != -1 else None for k, v in zip(names, stages)},
                errors=[errors.raw[i:i+1024].split(b"\0")[0].decode(errors="replace")
                        for i in (0, 1024)], visibility="untested")


def oracle(full, low, off):
    # Minimum tap count giving exact RGB per tile, including the last half row.
    def differs(other):
        diff = cv2.absdiff(full, other)
        diff[:, :, 3] = 0
        return cv2.dilate(diff.view(np.uint32).reshape(diff.shape[:2]).astype(np.float32),
                          np.ones((16, 16), np.uint8), anchor=(0, 0),
                          borderType=cv2.BORDER_CONSTANT, borderValue=0)[::16, ::16] > 0
    return np.where(differs(off), np.where(differs(low), 16, 4), 0).astype(np.uint32)


def samples(mask):
    return int(mask[:-1].sum())*256 + int(mask[-1].sum())*128


def stats(values):
    x = np.asarray(values)
    return dict(n=len(x), mean=float(x.mean()), **{
        f"p{p}": float(np.percentile(x, p, method="inverted_cdf")) for p in (50, 95, 99)})


def quality(ref, image, previous):
    a = cv2.cvtColor(ref, cv2.COLOR_RGBA2GRAY)
    b = cv2.cvtColor(image, cv2.COLOR_RGBA2GRAY)
    err = cv2.subtract(a, b, dtype=cv2.CV_16S)
    temporal = None if previous is None else cv2.norm(err, previous, cv2.NORM_L1)/a.size
    # Non-overlapping 8x8 luma windows.
    def mean(x):
        return cv2.resize(x, (x.shape[1]//8, x.shape[0]//8), interpolation=cv2.INTER_AREA)
    x, y = a.astype(np.float32), b.astype(np.float32)
    m, n = mean(x), mean(y)
    s = ((2*m*n+6.5025)*(2*(mean(x*y)-m*n)+58.5225) /
         ((m*m+n*n+6.5025)*(mean(x*x)+mean(y*y)-m*m-n*n+58.5225)))
    return dict(ssim=float(s.mean()), temporal_mae=temporal,
                max_rgb=int(max(channel.max() for channel in cv2.split(cv2.absdiff(ref, image))[:3]))), err


def validate(draw, report):
    masks = {}
    rows = report["quality"] = []
    for scene, name in enumerate(SCENES):
        previous = {}
        for frame in range(FRAMES):
            imgs = {}
            mask = np.empty((68, 120), np.uint32)
            for mode in "ACFDBE":
                image = np.empty((1080, 1920, 4), np.uint8)
                if mode == "E":
                    start = time.perf_counter()
                    mask = oracle(imgs["A"], imgs["C"], imgs["F"])
                    generation = (time.perf_counter()-start)*1000
                    masks[scene, frame] = mask
                draw(mode, scene, frame, mask, image)
                imgs[mode] = image
                if mode == "A":
                    if image[:, :, 0].max() == 0:
                        raise RuntimeError("Empty reference")
                    continue
                if mode in "DE":
                    if cv2.norm(imgs["A"], image, cv2.NORM_INF):
                        raise RuntimeError(f"RGB mismatch {name}/{mode}/{frame}")
                    metric = dict(ssim=1., max_rgb=0, temporal_mae=0 if frame else None)
                else:
                    metric, previous[mode] = quality(imgs["A"], image, previous.get(mode))
                taps = samples(mask) if mode in "DE" else {"B": 1280*720*16, "C": PIXELS*4, "F": 0}[mode]
                rows.append(dict(scene=name, frame=frame, mode=mode, taps=taps,
                                 offline_ms=generation if mode == "E" else None, **metric))
    return masks


def summarize(rows, length=FRAMES):
    out = {key: stats(col) for key, col in zip(FIELDS[:-1], zip(*rows))}
    intervals = np.diff(np.asarray(rows)[:, -1].reshape(-1, length)).ravel()
    if min(intervals) <= 0:
        raise ValueError("Invalid completion order")
    out["interval_ms"] = stats(intervals)
    return out


def sweep(draw, masks, case, dll, reverse):
    for scene, name in enumerate(SCENES):
        for mode in (MODES[::-1] if reverse else MODES):
            for f in (0, 1):
                draw(mode, scene, f, masks[scene, f])
            rows = [draw(mode, scene, f, masks[scene, f]) for f in range(FRAMES)]
            case["blocks"].append(dict(scene=name, mode=mode, samples=rows,
                                       working_set=dll.memory54() or None, summary=summarize(rows)))

def compare(cases):
    results = {}
    for scene in SCENES:
        blocks = [{b["mode"]: b["samples"] for b in c["blocks"] if b["scene"] == scene}
                  for c in cases]
        pooled = {m: summarize([row for b in blocks for row in b[m]]) for m in MODES}
        deltas = {}
        for a, b in ("AF", "DE", "AE"):
            deltas[a+b] = [stats([r[0] for r in block[a]])["p95"] -
                            stats([r[0] for r in block[b]])["p95"] for block in blocks]
        results[scene] = dict(pooled=pooled, gpu_p95_difference_ms=deltas)
    return results


def decision(cases):
    # Keep CPU terrain out of the GPU experiment. Never cross block boundaries for pacing.
    pooled = {mode: summarize([row for case in cases for block in case["blocks"]
                               if block["mode"] == mode and block["scene"] != "cpu_terrain"
                               for row in block["samples"]]) for mode in MODES}
    p95 = {mode: values["gpu_ms"]["p95"] for mode, values in pooled.items()}
    ceiling = p95["A"] - p95["F"]
    headroom = min(p95["A"], p95["D"]) - p95["E"]
    return dict(pooled=pooled, removal_ms=ceiling, exact_control_minus_oracle_ms=headroom,
                decision="reject" if min(ceiling, headroom) < 1 else "review variability")


def main():
    now = datetime.now(UTC)
    folder = ROOT / f"results/phase54_{now:%Y%m%dT%H%M%S.%fZ}"
    folder.mkdir()
    print(folder.name, flush=True)
    report = dict(utc=now.isoformat(), status="building", fields=FIELDS, cases=[],
                  joules_per_frame=None, resolution=[1920, 1080], warmup=2, frames=FRAMES)
    dll = None

    def save():
        (folder / "report.json").write_text(json.dumps(report, allow_nan=False)+"\n", encoding="utf8")

    try:
        dll = build()
        report["status"] = "compiled"
        cv2.setNumThreads(1)
        for i in range(6):
            if i:
                time.sleep(25)
            case = dict(index=i, passive=[], blocks=[])
            report["cases"].append(case)
            print("Replay", i+1, flush=True)
            with Guard({}, sample_cpu=True) as guard:
                report["status"] = "preflight"
                passive_gate(guard, case["passive"])
                with guard.capture() as monitor:
                    monitor.begin(time.perf_counter_ns(), 2**63-1)

                    def draw(mode, scene, frame, mask, image=None):
                        guard.check()
                        if monitor.error:
                            raise RuntimeError("Monitor failed")
                        times = (ct.c_double*8)()
                        check(dll.draw54(MODES.index(mode), scene, frame, mask.ctypes.data,
                                         image.ctypes.data if image is not None else None, times))
                        return list(times)

                    try:
                        if not i:
                            discover(dll, report)
                            guard.check()
                            check(dll.start54())
                            report["status"] = "validation"
                            masks = validate(draw, report)
                        report["status"] = "timing"
                        sweep(draw, masks, case, dll, i % 2)
                    finally:
                        case["samples"] = monitor.samples
                        case["failure"] = guard.failure_sample
                case["post"] = guard.read()
                guard.check()
                case["coverage"] = guard.screen(case["samples"])
            save()
        report["comparison"] = compare(report["cases"])
        report["gpu_screen"] = decision(report["cases"])
        print("GPU screen:", report["gpu_screen"]["decision"], flush=True)
        report["status"] = "custom_heap_probe"
        save()
        time.sleep(25)
        report["custom_probe"] = guarded_imports(report["dx12"]["intel_device_id"])
        report["status"] = "completed"
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        report.update(stage=report["status"], status="stopped", error=str(exc) or type(exc).__name__)
        print(report["error"], file=sys.stderr)
        return 1
    finally:
        if dll:
            dll.stop54()
        save()


def guarded_imports(device_id):
    record = dict(passive=[], utc=datetime.now(UTC).isoformat())
    with Guard({}, sample_cpu=True) as guard:
        passive_gate(guard, record["passive"])
        with guard.capture() as monitor:
            monitor.begin(time.perf_counter_ns(), 2**63-1)
            record.update(imports(device_id))
        record["post"] = guard.read()
        guard.check()
    return record


if __name__ == "__main__":
    sys.exit(main())
