"""Compare sequential and bounded asynchronous offline ESPCN on the Intel NPU."""

import argparse
import hashlib
import json
import math
import platform
import signal
import sys
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from time import perf_counter_ns
from uuid import uuid4

import cv2
import numpy as np
import openvino as ov

video = import_module("06_video_upscaling")
image = video.image_sr
STAGES = ("decode", "preprocessing", "inference", "postprocessing", "encode",
          "slot_wait", "ready_wait", "end_to_end")


class Timings(video.Timings):
    def summarize(self) -> dict | None:
        result = super().summarize()
        if result is not None:
            index = int(self.bins.cumsum().searchsorted((self.count + 1) // 2))
            result["p50"] = (index + 1) / 10 if index < 100_000 else None
        return result


@dataclass
class Completion:
    timestamp_ns: int = 0
    ready: Event = field(default_factory=Event)

    @staticmethod
    def mark(completion: "Completion") -> None:
        completion.timestamp_ns = perf_counter_ns()
        completion.ready.set()


@dataclass
class Slot:
    buffers: object
    request: ov.InferRequest
    completion: Completion = field(default_factory=Completion)
    started_ns: int = 0
    submitted_ns: int = 0
    stages: dict = field(default_factory=dict)
    in_flight: bool = False


def allocate(width: int, height: int, depth: int, asynchronous: bool):
    provenance = json.loads((image.MODEL_DIR / "provenance.json").read_text(encoding="utf-8"))
    path = image.MODEL_DIR / provenance["file"]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != provenance["sha256"]:
            raise RuntimeError("ESPCN model SHA-256 does not match provenance.")
    core = ov.Core()
    model = core.read_model(path)
    model.reshape({0: [1, 1, height, width]})
    if model.output().shape != ov.Shape([1, 1, 2 * height, 2 * width]) or model.output().element_type != ov.Type.f32:
        raise RuntimeError("Unexpected ESPCN output contract for the static input.")
    started = perf_counter_ns()
    compiled = core.compile_model(model, "NPU", {"PERFORMANCE_HINT": "LATENCY"})
    compile_ms = image.elapsed_ms(started)
    devices = list(compiled.get_property("EXECUTION_DEVICES"))
    if not devices or any(device.split(".")[0] != "NPU" for device in devices):
        raise RuntimeError(f"Unexpected execution devices: {devices}")
    slots = []
    for _ in range(depth):
        buffers = image.OptimizedBuffers(np.empty((height, width, 3), dtype=np.uint8))
        request = compiled.create_infer_request()
        request.set_input_tensor(buffers.input_tensor)
        request.set_output_tensor(buffers.output_tensor)
        slot = Slot(buffers, request)
        if asynchronous:
            request.set_callback(Completion.mark, slot.completion)
        slots.append(slot)
    luids = {}
    if len(devices) == 1 and sys.platform == "win32":
        try:
            luids["NPU"] = core.get_property(devices[0], "DEVICE_LUID")
        except RuntimeError:
            pass  # The resource report identifies unavailable counters.
    metadata = {"execution_devices": devices, "model_sha256": provenance["sha256"],
                "compilation_ms": compile_ms, "performance_hint": "LATENCY"}
    return slots, metadata, luids


def read_frame(reader, frame) -> bool:
    ok, decoded = reader.read(frame)
    if ok:
        if decoded.shape != frame.shape or decoded.dtype != frame.dtype:
            raise RuntimeError("Source frame format changed or differs from the declared dimensions.")
        if not np.shares_memory(frame, decoded):
            np.copyto(frame, decoded)
    return ok


def submit(slot: Slot) -> None:
    slot.completion.ready.clear()
    slot.submitted_ns = perf_counter_ns()
    slot.request.start_async()
    slot.in_flight = True


def complete(slot: Slot) -> int:
    try:
        slot.request.wait()
    finally:
        slot.in_flight = False
    if not slot.completion.ready.wait(timeout=5):
        raise RuntimeError("OpenVINO did not deliver an inference completion callback.")
    return slot.completion.timestamp_ns


def process(reader, writer, slots, asynchronous, stop):
    timings = {name: Timings() for name in STAGES}
    source_hash, output_hash = hashlib.sha256(), hashlib.sha256()
    count = 0

    def prepare(slot, wait_ns=None):
        slot.started_ns = perf_counter_ns()
        if not read_frame(reader, slot.buffers.image):
            return False
        decode_done = perf_counter_ns()
        source_hash.update(slot.buffers.image)
        pre_start = perf_counter_ns()
        slot.buffers.preprocess()
        slot.stages = {"decode": decode_done - slot.started_ns,
                       "preprocessing": perf_counter_ns() - pre_start}
        if wait_ns is not None:
            slot.stages["slot_wait"] = wait_ns
        return True

    def finish(slot, inference_start, inference_end):
        nonlocal count
        post_start = perf_counter_ns()
        slot.buffers.postprocess()
        post_end = perf_counter_ns()
        slot.stages["inference"] = inference_end - inference_start
        slot.stages["postprocessing"] = post_end - post_start
        if asynchronous:
            slot.stages["ready_wait"] = post_start - inference_end
        finished = post_end
        if writer is not None:
            writer.write(slot.buffers.pixels)
            finished = perf_counter_ns()
            slot.stages["encode"] = finished - post_end
        slot.stages["end_to_end"] = finished - slot.started_ns
        output_hash.update(slot.buffers.pixels)
        for stage, elapsed in slot.stages.items():
            timings[stage].record(elapsed)
        count += 1

    if asynchronous:
        free, ordered = Queue(len(slots)), Queue(len(slots) + 1)
        for slot in slots:
            free.put_nowait(slot)
        errors = []

        def produce():
            try:
                started = perf_counter_ns()
                while not stop.is_set():
                    try:
                        slot = free.get(timeout=0.05)
                    except Empty:
                        continue
                    if stop.is_set() or not prepare(slot, perf_counter_ns() - started):
                        break
                    submit(slot)
                    ordered.put_nowait(slot)
                    started = perf_counter_ns()
            except BaseException as error:
                errors.append(error)
            finally:
                ordered.put_nowait(None)

        producer = Thread(target=produce, name="espcn-decode-preprocess")
        producer.start()
        try:
            while not stop.is_set():
                try:
                    slot = ordered.get(timeout=0.05)
                except Empty:
                    continue
                if slot is None:
                    break
                finish(slot, slot.submitted_ns, complete(slot))
                free.put_nowait(slot)
        finally:
            stop.set()
            producer.join()
            with ExitStack() as drain:
                for slot in slots:
                    if slot.in_flight:
                        drain.callback(complete, slot)
        if errors:
            raise errors[0]
    else:
        slot = slots[0]
        while not stop.is_set() and prepare(slot):
            inference_start = perf_counter_ns()
            slot.request.infer()
            finish(slot, inference_start, perf_counter_ns())

    return count, source_hash.hexdigest(), output_hash.hexdigest(), timings


def windows_monitor(luids, stop, warnings):
    import hwinfo
    import ctypes as ct
    from ctypes import wintypes as wt
    from windows_telemetry import TEMP, WindowsTelemetry, bind

    class ThermalMonitor(WindowsTelemetry):
        def __init__(self):
            super().__init__(luids)
            self.cpu_sensors = hwinfo.Reader()
            add = bind(ct.WinDLL("pdh"), "PdhAddEnglishCounterW",
                       wt.DWORD, wt.HANDLE, wt.LPCWSTR, ct.c_size_t, ct.POINTER(wt.HANDLE))
            self.thermal_paths = {}
            for metric, counter in (("throttle_reasons", "Throttle Reasons"),
                                    ("passive_limit_percent", "% Passive Limit")):
                path = rf"\Thermal Zone Information(*)\{counter}"
                handle = wt.HANDLE()
                status = add(self.counters.query, path, 0, ct.byref(handle))
                self.thermal_paths[metric] = {"path": path, "pdh_status": f"0x{status:08X}"}
                if status == 0:
                    self.counters.handles[metric] = handle

        def read(self):
            sample = super().read()
            sample["throttle_reasons"] = max((value for _, value in self.counters.values("throttle_reasons")),
                                             default=None)
            sample["passive_limit_percent"] = min(
                (value for _, value in self.counters.values("passive_limit_percent")), default=None)
            try:
                sample.update(self.cpu_sensors.read(perf_counter_ns()))
                if sample.get("cpu_stop"):
                    warnings.append(sample["cpu_stop"])
                    stop.set()
            except (OSError, ValueError) as error:
                warnings.append(str(error))
                stop.set()
            for metric, warned in ((TEMP, lambda value: not 0 <= value < 85),
                                   ("throttle_reasons", lambda value: value != 0),
                                   ("passive_limit_percent", lambda value: value != 100)):
                value = sample[metric]
                if value is None or warned(value):
                    warnings.append(f"{metric}={value}")
                    stop.set()
            return sample

    return ThermalMonitor()


def run(args) -> None:
    if not args.input.is_file():
        raise ValueError("Input must be a local video file.")
    timestamp = datetime.now(UTC)
    label = f"q{args.queue_depth}" if args.queue_depth else "sequential"
    mode = "noencode" if args.no_encode else "ffv1"
    directory = args.output_dir / f"async_upscaling_{timestamp:%Y%m%dT%H%M%S.%fZ}_{label}_{mode}_{uuid4().hex[:8]}"
    stop = Event()
    interrupted = Event()
    warnings = []

    def interrupt(_signal, _frame):
        interrupted.set()
        stop.set()

    def check_stop():
        if warnings:
            raise RuntimeError(f"Thermal warning, stopped: {', '.join(dict.fromkeys(warnings))}")
        if interrupted.is_set():
            raise KeyboardInterrupt

    with ExitStack() as stack:
        handler = signal.signal(signal.SIGINT, interrupt)
        stack.callback(signal.signal, signal.SIGINT, handler)
        with ExitStack() as warm:
            reader = video.capture(args.input, warm)
            fps = reader.get(cv2.CAP_PROP_FPS)
            count_expected = int(reader.get(cv2.CAP_PROP_FRAME_COUNT))
            width, height = (int(reader.get(prop)) for prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT))
            if not math.isfinite(fps) or fps <= 0 or min(width, height) <= 0 or width * height > image.MAX_PIXELS:
                raise ValueError("Source FPS or static dimensions are invalid for the ESPCN workspace.")
            monitor = (stack.enter_context(windows_monitor({}, stop, warnings))
                       if sys.platform == "win32" else None)
            if monitor:
                monitor.prime()
            initial = monitor.read() if monitor else None
            check_stop()
            if monitor:
                from windows_telemetry import TEMP, NPU, engine_prefix
                if max(initial[TEMP], initial["core_max_c"], initial["cpu_package_c"],
                       initial["hottest_core_reading_c"]) > 75:
                    raise RuntimeError("Thermal start gate exceeded 75 C.")
            slots, metadata, luids = allocate(width, height, args.queue_depth or 1, bool(args.queue_depth))
            if monitor:
                monitor.engine_prefixes[NPU] = engine_prefix(luids.get("NPU", ""))
                monitor.read()
                check_stop()
            if not read_frame(reader, slots[0].buffers.image):
                raise RuntimeError("Could not decode the warm-up frame.")
            warm_start = perf_counter_ns()
            for slot in slots:
                np.copyto(slot.buffers.image, slots[0].buffers.image)
                for _ in range(video.WARMUP):
                    check_stop()
                    slot.buffers.preprocess()
                    if args.queue_depth:
                        submit(slot)
                        complete(slot)
                    else:
                        slot.request.infer()
                    slot.buffers.postprocess()
                image.validate_luma(slot.buffers.output_tensor.data)
            warmup_ms = image.elapsed_ms(warm_start)
        size = (2 * width, 2 * height)
        directory.mkdir(parents=True, exist_ok=False)
        path = directory / "npu.avi"
        resources = {"status": "unavailable", "reason": "Windows telemetry requires Windows."}
        before = monitor.read() if monitor else None
        check_stop()
        with ExitStack() as processing:
            reader = video.capture(args.input, processing)
            writer = None
            if not args.no_encode:
                writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*video.CODEC), fps, size)
                processing.callback(writer.release)
                if not writer.isOpened():
                    raise RuntimeError("Could not open the FFmpeg FFV1 writer.")
            window = processing.enter_context(monitor.capture()) if monitor else None
            start = perf_counter_ns()
            if window:
                window.begin(start, 2**63 - 1)
            count, source_sha, output_sha, timings = process(reader, writer, slots, bool(args.queue_depth), stop)
            finalize = perf_counter_ns()
            if writer is not None:
                writer.release()
            end = perf_counter_ns()
            if window:
                window.deadline_ns = end
        if window:
            after = monitor.read()
            resources = window.summarize()
            resources.update(initial=initial, before_processing=before, after_processing=after,
                             metadata=monitor.describe({"video": {"telemetry": resources}}),
                             thermal_counter_registration=monitor.thermal_paths,
                             thermal_early_stop_c=85, thermal_abort_temperature_c=95)
        check_stop()
        if not count or (count_expected > 0 and count != count_expected):
            raise RuntimeError(f"Decoded {count} of {count_expected} reported source frames.")
        for slot in slots:
            image.validate_luma(slot.buffers.output_tensor.data)
        verification = video.verified_output(path, size, fps, count, output_sha) if writer is not None else None
        check_stop()
        memory = image.process_memory_bytes()

    per_slot = slots[0].buffers.memory_bytes()
    buffer_bytes = per_slot["input_image"] + per_slot["retained_workspace_including_tensors"]
    seconds = (end - start) / 1e9
    result = {
        "started_at_utc": timestamp.isoformat(), "input": args.input.name,
        "source_resolution_wh": [width, height], "output_resolution_wh": list(size),
        "source_fps": fps, "frames": count, "source_decoded_sha256": source_sha,
        "ordered_output_bgr_sha256": output_sha,
        "mode": "async" if args.queue_depth else "sequential", "queue_depth": args.queue_depth,
        "warmup_iterations_per_request": video.WARMUP, "warmup_ms": warmup_ms,
        "python": platform.python_version(), "openvino": ov.__version__, "opencv": cv2.__version__,
        **metadata, "codec": video.CODEC if verification else None,
        "output": path.name if verification else None, "encoded_video": verification,
        "processing_wall_seconds": seconds, "processing_throughput_fps": count / seconds,
        "encoder_finalize_ms": (end - finalize) / 1e6 if verification else None,
        "latency_histogram_bin_ms": 0.1,
        "latency_ms": {name: timing.summarize() for name, timing in timings.items()},
        "memory_bytes": {"request_slots": len(slots), "buffers_per_slot": buffer_bytes,
                         "total_slot_buffers": len(slots) * buffer_bytes, "process_after_validation": memory},
        "resource_usage": resources,
    }
    with (directory / "metrics.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    latency = result["latency_ms"]["end_to_end"]
    print(f"{label} {mode}: {count} frames, {count / seconds:.2f} processing FPS, "
          f"end-to-end {latency['mean']:.2f} ms mean / {latency['p95']:.1f} ms p95")
    print(f"Saved: {directory}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Input video file.")
    parser.add_argument("output_dir", type=Path, help="Parent for timestamped result directories.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--queue-depth", type=int, choices=(1, 2, 4), default=2)
    mode.add_argument("--sequential", action="store_const", const=0, dest="queue_depth",
                      help="Run the same stages serially as the sequential reference.")
    parser.add_argument("--no-encode", action="store_true", help="Hash outputs without writing a video.")
    args = parser.parse_args()
    try:
        run(args)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, cv2.error) as error:
        print(f"Upscaling failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
