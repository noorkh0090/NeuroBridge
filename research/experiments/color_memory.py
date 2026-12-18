"""Synthetic CPU color comparisons with no capture or model execution."""
import ctypes as ct
from datetime import UTC, datetime
import json
from time import perf_counter_ns, sleep

import cv2
import numpy as np

from tensor_ownership import ROOT, gate, live

image = live.image
SIZES = ((640, 360), (960, 540), (641, 361))


class ReusedBuffers(image.OptimizedBuffers):
    """Same A0 tensors. Reuse expired low-resolution storage for paired row blocks."""

    def __init__(self, frame):
        h, w = frame.shape[:2]
        self.image = frame
        self.size = (2*w, 2*h)
        self.output_shape = (2*h, 2*w, 3)
        self.input_tensor = live.ov.Tensor(live.ov.Type.f32, (1, 1, h, w))
        self.output_tensor = live.ov.Tensor(live.ov.Type.f32, (1, 1, 2*h, 2*w))
        self.bgr_float = np.empty(frame.shape, np.float32)
        self.low_ycc = np.empty_like(self.bgr_float)
        self.bgr_upscaled = np.empty(self.output_shape, np.float32)
        self.pixels = np.empty(self.output_shape, np.uint8)
        scratch = self.bgr_upscaled.ravel()
        self.high_chroma = scratch[:8*h*w].reshape(2*h, 2*w, 2)
        self.low_chroma = scratch[8*h*w:10*h*w].reshape(h, w, 2)
        self.high_luma = scratch[8*h*w:].reshape(2*h, 2*w)
        self.quantized_luma = self.pixels.ravel()[:4*h*w].reshape(2*h, 2*w)
        rows = h // 2
        self.blocks = []
        for start in range(0, 2*h, rows):
            stop = min(start + rows, 2*h)
            shape = (stop-start, 2*w, 3)
            self.blocks.append(([self.high_luma[start:stop], self.high_chroma[start:stop]],
                                self.low_ycc[:2*(stop-start)].reshape(shape),
                                self.bgr_float[:2*(stop-start)].reshape(shape),
                                self.pixels[start:stop]))

    def postprocess(self):
        # Finish cubic interpolation before reusing low_chroma. Finish the LUT
        # before writing pixels over quantized_luma. Never tile the resize.
        cv2.resize(self.low_chroma, self.size, dst=self.high_chroma, interpolation=cv2.INTER_CUBIC)
        cv2.multiply(self.output_tensor.data[0, 0], 255., dst=self.quantized_luma, dtype=cv2.CV_8U)
        cv2.LUT(self.quantized_luma, live.NORMALIZED_LUMA, dst=self.high_luma)
        for channels, ycc, bgr, pixels in self.blocks:
            cv2.merge(channels, dst=ycc)
            cv2.transform(ycc, image.YCBCR_TO_BGR, dst=bgr)
            cv2.add(bgr, (0., 0., 0., 0.), dst=pixels, dtype=cv2.CV_8U)


def native():
    dll = ct.CDLL(str(ROOT / "build/Release/capture_color_test.dll"))
    dll.pack_frame.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_int, ct.c_int, ct.c_int]
    dll.decode_frame.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_int]
    return dll


def inputs(w, h, index):
    rng = np.random.default_rng(42 + index)
    src = rng.integers(256, size=(h, w+7, 4), dtype=np.uint8)[:, :w]
    y = rng.random((2*h, 2*w), dtype=np.float32)
    src[:h//4, :, 0] = np.linspace(0, 255, w, dtype=np.uint8)
    src[:h//4, :, 1] = 127
    src[:h//4, :, 2] = src[0, ::-1, 0].copy()
    src[h//4:h//2, :, :3] = (0, 0, 255)
    src[h//4:h//2, ::4, :3] = (255, 255, 0)
    y[:h, ::2] = 0
    y[:h, 1::2] = 1
    y[-1, :255] = (np.arange(255, dtype=np.float32) + .5) / 255
    return src, y


def differences(actual, expected):
    if actual.shape != expected.shape or actual.dtype != expected.dtype:
        raise ValueError("Pixel layout changed")
    return int(np.count_nonzero(np.any(actual != expected, axis=2)))


def storage(b):
    arrays = [b.bgr_float, b.low_ycc, b.bgr_upscaled, b.pixels,
              b.input_tensor.data, b.output_tensor.data]
    if hasattr(b, "high_ycc"):
        arrays.append(b.high_ycc)
    return sum(a.nbytes for a in arrays)


def case(w, h, report, poll=None):
    dll = native()
    frame = np.empty((h, w, 3), np.uint8)
    packed, shared, received = [np.empty_like(frame) for _ in range(3)]
    control, candidate = image.OptimizedBuffers(frame), ReusedBuffers(frame)
    samples = {}
    changed = dict(rgb=0, bgr=0, live=0, reused=0)
    report.update(input_wh=[w, h], workspace_bytes_excluding_source=[storage(control), storage(candidate)],
                  capture_three_buffers_bytes=3*frame.nbytes, explicit_per_frame_scratch_bytes=0,
                  estimated_logical_bytes=dict(pack=7*w*h, publication=6*w*h, consume=6*w*h,
                                               post_after_resize=73*4*w*h),
                  pixel_differences=changed)
    for i in range(13 if poll else 2):
        if poll:
            poll()
        src, y = inputs(w, h, i)
        report["pitch"] = src.strides[0]
        np.copyto(frame, src[:, :, :3])
        control.output_tensor.data[0, 0] = y
        candidate.output_tensor.data[0, 0] = y
        control.preprocess()
        control.postprocess()
        gold = control.pixels.copy()
        if i == 0:
            corrupt = gold.copy()
            corrupt[0, 0, 0] ^= 1
            if differences(corrupt, gold) != 1:
                raise ValueError("Missed corrupted pixel")
            report["negative_detected"] = True

        def measure(label, operation, *args):
            if not poll:
                return operation(*args)
            start = perf_counter_ns()
            result = operation(*args)
            elapsed = (perf_counter_ns() - start) / 1e6
            if i:
                samples.setdefault(label, []).append(elapsed)
            return result

        order = (True, False) if i % 2 else (False, True)
        for direct in order:
            label = "bgr" if direct else "rgb"
            if not measure(label+"_pack", dll.pack_frame, src.ctypes.data, src.strides[0],
                           packed.ctypes.data, w, h, direct):
                raise ValueError("Invalid pitch")
            measure(label+"_publish", np.copyto, shared, packed)
            measure(label+"_consume", live.copy_pixels, shared, received, direct)
            changed[label] += differences(received, frame)
        for reuse in order:
            b = candidate if reuse else control
            b.preprocess()
            if reuse:
                measure("reused", b.postprocess)
            else:
                measure("live", live.live_postprocess, b)
            changed["reused" if reuse else "live"] += differences(b.pixels, gold)
        if any(changed.values()):
            raise ValueError("Reject color mismatch")
    if poll:
        report["latency_ms"] = {k: live.stats(v) for k, v in samples.items()}
        report["mean_reduction_percent"] = {
            b: 100*(1-sum(samples[b])/sum(samples[a])) for a, b in
            [("live", "reused"), ("rgb_pack", "bgr_pack"), ("rgb_consume", "bgr_consume"),
             ("rgb_publish", "bgr_publish")]}


def run(verify=False):
    now = datetime.now(UTC)
    mode = "verify" if verify else "timing"
    report = dict(utc=now.isoformat(), mode=mode, synthetic_cpu_only=True, opencv=cv2.__version__,
                  numpy=np.__version__, seed=42, cases=[], passive=[], safety=[])
    path = ROOT / f"results/native_runtime/color_{mode}_{now:%Y%m%dT%H%M%S.%fZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if verify:
            for size in SIZES:
                report["cases"].append({})
                case(*size, report["cases"][-1])
        else:
            report["status"] = "passive_stop"
            for size in SIZES:
                if report["cases"]:
                    sleep(25)
                report["status"] = "passive_stop"
                with live.Guard({}, sample_cpu=True) as guard:
                    samples = []
                    report["passive"].append(samples)
                    gate(guard, samples)

                    def poll():
                        row = guard.read()
                        report["safety"].append(row)
                        guard.check()

                    report["status"] = "stopped"
                    report["cases"].append({})
                    first = len(report["safety"])
                    case(*size, report["cases"][-1], poll)
                    poll()
                    screen = guard.screen([{"values": v} for v in report["safety"][first:]])
                    report["cases"][-1]["thermal_screen"] = screen
                    if screen == "affected":
                        raise RuntimeError("Thermal headroom lost. Exclude this trial and stop.")
        report["status"] = "passed"
    except Exception as exc:
        report.setdefault("status", "failed")
        report["error"] = str(exc)
    finally:
        with path.open("x", encoding="utf8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
        print(path.name, report["status"], report.get("error", ""))
    return int(report["status"] != "passed")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true", help="Untimed software verification only")
    raise SystemExit(run(parser.parse_args().verify))
