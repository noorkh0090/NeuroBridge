"""Offline sequential 2x video upscaling with ESPCN or bicubic."""

import argparse
import hashlib
import json
import math
import platform
import sys
from contextlib import ExitStack
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

import cv2
import numpy as np
import openvino as ov


image_sr = import_module("05_image_upscaling")
WARMUP = 3
CODEC = "FFV1"
STAGES = ("decode", "preprocessing", "inference", "postprocessing", "resize", "encode", "total")


class Timings:
    """Fixed-size 0.1 ms histogram with a 10-second overflow bucket."""

    def __init__(self) -> None:
        self.bins = np.zeros(100_001, dtype=np.int64)
        self.total_ns = 0
        self.count = 0

    def record(self, nanoseconds: int) -> None:
        self.count += 1
        self.total_ns += nanoseconds
        self.bins[min(nanoseconds // 100_000, 100_000)] += 1

    def summarize(self) -> dict | None:
        if not self.count:
            return None
        cumulative = self.bins.cumsum()
        result = {"samples": self.count, "mean": self.total_ns / self.count / 1e6,
                  "overflow_samples": int(self.bins[-1])}
        for percentile in (95, 99):
            index = cumulative.searchsorted((self.count * percentile + 99) // 100)
            result[f"p{percentile}"] = (int(index) + 1) / 10 if index < 100_000 else None
        return result


def capture(path: Path, stack: ExitStack):
    reader = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    stack.callback(reader.release)
    if not reader.isOpened():
        raise RuntimeError(f"FFmpeg backend could not open the video: {path.name}")
    return reader


def verified_output(path: Path, size: tuple[int, int], fps: float, expected_count: int, digest: str) -> dict:
    width, height = size
    frame = np.empty((height, width, 3), dtype=np.uint8)
    checksum = hashlib.sha256()
    count = 0
    with ExitStack() as stack:
        reader = capture(path, stack)
        output_fps = reader.get(cv2.CAP_PROP_FPS)
        while True:
            ok, decoded = reader.read(frame)
            if not ok:
                break
            if decoded.shape != frame.shape:
                raise RuntimeError("Encoded video has incorrect frame dimensions.")
            checksum.update(decoded)
            count += 1
    if count != expected_count or not math.isclose(output_fps, fps, rel_tol=1e-6, abs_tol=1e-6):
        raise RuntimeError(f"Encoded video verification failed: {count} frames at {output_fps:g} FPS.")
    if checksum.hexdigest() != digest:
        raise RuntimeError("Encoded frames differ from the frames sent to the lossless writer.")
    return {"frames": count, "fps": output_fps, "resolution_wh": list(size),
            "decoded_frames_sha256": digest, "lossless_and_order_verified": True}


def prepare_model(core, buffers, device):
    provenance = json.loads((image_sr.MODEL_DIR / "provenance.json").read_text(encoding="utf-8"))
    path = image_sr.MODEL_DIR / provenance["file"]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != provenance["sha256"]:
            raise RuntimeError("ESPCN model SHA-256 does not match provenance.")
    model = core.read_model(path)
    model.reshape({0: list(buffers.input_tensor.shape)})
    if model.output().shape != buffers.output_tensor.shape or model.output().element_type != ov.Type.f32:
        raise RuntimeError("ESPCN output contract differs from the preallocated luma tensor.")
    request, devices, compilation_ms = image_sr.setup_request(core, model, device, buffers)
    return request, devices, compilation_ms, provenance["sha256"]


def run(args: argparse.Namespace) -> None:
    if not args.input.is_file():
        raise ValueError("Input must be a local video file.")
    started_at = datetime.now(UTC)
    directory = args.output_dir / f"video_{started_at:%Y%m%dT%H%M%S.%fZ}_{args.device}_{uuid4().hex[:8]}"
    timings = {key: Timings() for key in STAGES}
    source_hash, output_hash = hashlib.sha256(), hashlib.sha256()
    count = 0
    with ExitStack() as stack:
        reader = capture(args.input, stack)
        fps = reader.get(cv2.CAP_PROP_FPS)
        declared_count = int(reader.get(cv2.CAP_PROP_FRAME_COUNT))
        width, height = (int(reader.get(prop)) for prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
        if not math.isfinite(fps) or fps <= 0 or min(width, height) <= 0:
            raise RuntimeError("Video must report positive dimensions and a constant source FPS.")
        if width * height > image_sr.MAX_PIXELS:
            raise ValueError("Input exceeds the ESPCN workspace pixel bound.")
        frame = np.empty((height, width, 3), dtype=np.uint8)
        first_decode = perf_counter_ns()
        ok, decoded = reader.read(frame)
        first_decode = perf_counter_ns() - first_decode
        if not ok or decoded.shape != frame.shape:
            raise RuntimeError("Could not decode a first frame matching the declared video dimensions.")
        size = (2 * width, 2 * height)
        device = args.device.upper()
        core = ov.Core()
        metadata = {"execution_devices": [], "compilation_ms": None, "model_sha256": None}
        luids = {}
        if device == "BICUBIC":
            output = np.empty((size[1], size[0], 3), dtype=np.uint8)

            def process():
                start = perf_counter_ns()
                cv2.resize(frame, size, dst=output, interpolation=cv2.INTER_CUBIC)
                return {"resize": perf_counter_ns() - start}
        else:
            buffers = image_sr.OptimizedBuffers(frame)
            output = buffers.pixels
            request, devices, compilation_ms, model_hash = prepare_model(core, buffers, device)
            metadata = {"execution_devices": devices, "compilation_ms": compilation_ms, "model_sha256": model_hash}
            if sys.platform == "win32" and len(devices) == 1:
                try:
                    luids[device] = core.get_property(devices[0], "DEVICE_LUID")
                except RuntimeError:
                    pass  # The telemetry collector reports an unavailable engine counter.

            def process():
                start = perf_counter_ns()
                buffers.preprocess()
                pre_done = perf_counter_ns()
                request.infer()
                infer_done = perf_counter_ns()
                buffers.postprocess()
                done = perf_counter_ns()
                return {"preprocessing": pre_done - start, "inference": infer_done - pre_done,
                        "postprocessing": done - infer_done}

        if not np.shares_memory(frame, decoded):
            np.copyto(frame, decoded)
        start = perf_counter_ns()
        for _ in range(WARMUP):
            process()
        warmup_ms = image_sr.elapsed_ms(start)
        if device != "BICUBIC":
            image_sr.validate_luma(buffers.output_tensor.data)

        directory.mkdir(parents=True, exist_ok=False)
        path = directory / f"{args.device}.avi"
        with ExitStack() as processing:
            writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*CODEC), fps, size)
            processing.callback(writer.release)
            if not writer.isOpened():
                raise RuntimeError("Could not open the FFmpeg FFV1 writer.")
            monitor = window = None
            before = after = None
            if sys.platform == "win32":
                from windows_telemetry import WindowsTelemetry

                monitor = stack.enter_context(WindowsTelemetry(luids))
                before = monitor.read()
                window = processing.enter_context(monitor.capture())
            started = perf_counter_ns()
            if window:
                window.begin(started, 2**63 - 1)
            decode_ns = first_decode
            while True:
                source_hash.update(frame)
                start = perf_counter_ns()
                stages = process()
                encode_started = perf_counter_ns()
                writer.write(output)
                encoded = perf_counter_ns()
                output_hash.update(output)
                stages.update(decode=decode_ns, encode=encoded - encode_started,
                              total=decode_ns + encoded - start)
                for name, value in stages.items():
                    timings[name].record(value)
                count += 1
                decode_started = perf_counter_ns()
                ok, decoded = reader.read(frame)
                if not ok:
                    break
                if decoded.shape != frame.shape or decoded.dtype != frame.dtype:
                    raise RuntimeError("Mid-stream frame dimensions or format changed.")
                if not np.shares_memory(frame, decoded):
                    np.copyto(frame, decoded)
                decode_ns = perf_counter_ns() - decode_started
            finalize = perf_counter_ns()
            writer.release()
            ended = perf_counter_ns()
        if declared_count > 0 and count != declared_count:
            raise RuntimeError(f"Decoded {count} of {declared_count} reported source frames.")
        resources = {"status": "unavailable", "reason": "Windows telemetry is unavailable on this platform."}
        if monitor and window:
            after = monitor.read()
            window.deadline_ns = ended
            resources = window.summarize()
            resources.update(before_processing=before, after_processing=after,
                             metadata=monitor.describe({"video": {"telemetry": resources}}))
        if device != "BICUBIC":
            image_sr.validate_luma(buffers.output_tensor.data)
        verification = verified_output(path, size, fps, count, output_hash.hexdigest())

    wall_seconds = (ended - started + first_decode) / 1e9
    result = {
        "started_at_utc": started_at.isoformat(),
        "input": args.input.name,
        "source_resolution_wh": [width, height],
        "source_fps": fps,
        "source_decoded_frames": count,
        "source_decoded_sha256": source_hash.hexdigest(),
        "method": args.device,
        "openvino": ov.__version__,
        "opencv": cv2.__version__,
        "python": platform.python_version(),
        **metadata,
        "warmup_iterations": WARMUP,
        "warmup_ms": warmup_ms,
        "codec": CODEC,
        "output": path.name,
        "output_verification": verification,
        "processing_wall_seconds": wall_seconds,
        "processing_throughput_fps": count / wall_seconds,
        "encoder_finalize_ms": (ended - finalize) / 1e6,
        "latency_histogram_bin_ms": 0.1,
        "latency_ms": {key: timing.summarize() for key, timing in timings.items()},
        "resource_usage": resources,
    }
    with (directory / "metrics.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"{args.device}: {count} verified frames, {count / wall_seconds:.2f} processing FPS, {fps:g} encoded FPS")
    print(f"Saved: {directory}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Local constant-frame-rate video.")
    parser.add_argument("output_dir", type=Path, help="Parent directory for timestamped outputs.")
    parser.add_argument("--device", required=True, choices=("npu", "gpu", "bicubic"))
    try:
        run(parser.parse_args())
    except KeyboardInterrupt:
        print("Video processing interrupted. Any partial video is unverified.", file=sys.stderr)
        return 130
    except (RuntimeError, ValueError, OSError, cv2.error) as error:
        print(f"Video upscaling failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
