"""Short CPU-only comparison. No capture, display or model compilation."""
import ctypes as ct
from datetime import UTC, datetime
from importlib import import_module
import json
from pathlib import Path
import platform
import sys
from time import perf_counter_ns

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")


def conversions(build, rng, guard, samples):
    bgr = rng.integers(256, size=(1080, 1920, 3), dtype=np.uint8)
    expected = cv2.cvtColor(bgr, cv2.COLOR_BGR2BGRA)
    result = np.empty_like(expected)
    stats = {}
    for mode, simd in (("Od", 0), ("O2", 0), ("O2", 1)):
        measure = ct.CDLL(str((build / f"conversion_{mode}.dll").resolve())).measure
        measure.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_int, ct.c_int, ct.c_int]
        measure.restype = ct.c_double
        samples = []
        for count in [*range(1, 21), *([1920 * 1080] * 12)]:
            elapsed = measure(bgr.ctypes.data, result.ctypes.data, count, simd, 1)
            if elapsed < 0:
                break
            if not np.array_equal(result.reshape(-1, 4)[:count], expected.reshape(-1, 4)[:count]):
                raise RuntimeError("Native conversion mismatch")
            if count > 20:
                samples.append(elapsed)
        stats[mode + ("_ssse3" if simd else "")] = live.stats(samples)
        samples.append({"values": guard.read()})
        guard.check()
    return stats


def stages(b):
    return {
        "chroma": lambda: cv2.resize(b.low_chroma, b.size, dst=b.high_chroma, interpolation=cv2.INTER_CUBIC),
        "quantize": lambda: cv2.multiply(b.output_tensor.data[0, 0], 255., dst=b.quantized_luma, dtype=cv2.CV_8U),
        "divide": lambda: np.divide(b.quantized_luma, np.float32(255), out=b.high_luma, dtype=np.float32),
        "mix": lambda: cv2.mixChannels([b.high_luma, b.high_chroma], [b.high_ycc], [0, 0, 1, 1, 2, 2]),
        "transform": lambda: cv2.transform(b.high_ycc, live.image.YCBCR_TO_BGR, dst=b.bgr_upscaled),
        "saturate": lambda: cv2.multiply(b.bgr_upscaled, (1.,)*4, dst=b.pixels, dtype=cv2.CV_8U),
    }


def run():
    now = datetime.now(UTC)
    rng = np.random.default_rng(42)
    report = dict(utc=now.isoformat(), python=platform.python_version(), opencv=cv2.__version__,
                  numpy=np.__version__, openvino=live.ov.__version__, seed=42, input_wh=[960, 540],
                  synthetic_cpu_only=True, conversion_buffer_bytes=1920*1080*7)
    with live.Guard({}, sample_cpu=True) as guard:
        report["passive"] = []
        live.passive_gate(guard, report["passive"])
        row = report["passive"][-1]
        report["initial_c"] = row[live.TEMP]
        report["samples"] = []
        report["conversion_ms"] = conversions(Path("build/Release"), rng, guard, report["samples"])
        b = live.image.OptimizedBuffers(rng.integers(256, size=(540, 960, 3), dtype=np.uint8))
        b.output_tensor.data[:] = rng.random(b.output_tensor.shape, dtype=np.float32)
        b.preprocess()
        b.postprocess()
        expected = b.pixels.copy()
        timings = {}
        for i in range(13):
            variants = {"profile": stages(b), "original": {"original": b.postprocess},
                        "live": {"live": lambda: live.live_postprocess(b)}}
            for name in (reversed(variants) if i % 2 else variants):
                b.preprocess()
                for label, operation in variants[name].items():
                    start = perf_counter_ns()
                    operation()
                    elapsed = (perf_counter_ns() - start) / 1e6
                    if i:
                        timings.setdefault(label, []).append(elapsed)
                if not np.array_equal(expected, b.pixels):
                    raise RuntimeError(f"{name} output mismatch")
            report["samples"].append({"values": guard.read()})
            guard.check()
        report.update(postprocess_ms={k: live.stats(v) for k, v in timings.items()},
                      memory=b.memory_bytes(), final_c=guard.read()[live.TEMP], pixel_differences=0)
        guard.check()
        report["thermal_screen"] = guard.screen(report["samples"])
    path = Path(f"results/color_cpu_{now:%Y%m%dT%H%M%S.%fZ}.json")
    with path.open("x") as stream:
        json.dump(report, stream, indent=2)
    print(path, report)


if __name__ == "__main__":
    run()
