"""Measure the controlled WGC test window through a bounded ESPCN NPU bridge."""

import argparse
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import json
import mmap
import platform
import signal
import struct
import subprocess
import sys
from collections import deque
from contextlib import ExitStack
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from threading import Event
from time import perf_counter_ns, sleep
from uuid import uuid4

import cv2
import numpy as np
import openvino as ov

from windows_telemetry import NPU, TEMP, WindowsTelemetry, bind, engine_prefix

offline = import_module("07_async_upscaling")
image = offline.image
WIDTH, HEIGHT = 640, 360
PAYLOAD_BYTES = WIDTH * HEIGHT * 3
HEADER = struct.Struct("<QQQdddd")
MAX_PENDING_NS = 50_000_000
WARMUP = 3

kernel = ct.WinDLL("kernel32", use_last_error=True)
create_mutex = bind(kernel, "CreateMutexW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.LPCWSTR)
create_event = bind(kernel, "CreateEventW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR)
wait_one = bind(kernel, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
set_event = bind(kernel, "SetEvent", wt.BOOL, wt.HANDLE)
release_mutex = bind(kernel, "ReleaseMutex", wt.BOOL, wt.HANDLE)
close_handle = bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
query_frequency = bind(kernel, "QueryPerformanceFrequency", wt.BOOL, ct.POINTER(ct.c_int64))
query_counter = bind(kernel, "QueryPerformanceCounter", wt.BOOL, ct.POINTER(ct.c_int64))


def verify_clock():
    """Bracket Windows QPC with CPython perf_counter_ns to check epoch and scale."""
    frequency, tick = ct.c_int64(), ct.c_int64()
    if not query_frequency(ct.byref(frequency)):
        raise ct.WinError(ct.get_last_error())
    bounds = []
    for _ in range(8):
        before = perf_counter_ns()
        if not query_counter(ct.byref(tick)):
            raise ct.WinError(ct.get_last_error())
        after = perf_counter_ns()
        qpc = tick.value * 1_000_000_000 // frequency.value
        if not before - 1 <= qpc <= after + 1:
            raise RuntimeError("Python and native QPC clock samples did not align.")
        bounds.append(after - before)
    return {"qpc_frequency_hz": frequency.value, "shortest_bracket_ns": min(bounds),
            "longest_bracket_ns": max(bounds), "bracketed_observations": len(bounds)}


class Mailbox:
    """One published frame, protected until the reader copies or discards it."""

    def __init__(self, stack):
        self.name = f"Local\\NeuroBridgeLive-{uuid4().hex}"
        self.mapping = stack.enter_context(mmap.mmap(-1, HEADER.size + PAYLOAD_BYTES,
                                                    tagname=self.name + ".pixels"))
        self.ready = self.handle(stack, create_event(None, False, False, self.name + ".ready"))
        self.stop = self.handle(stack, create_event(None, True, False, self.name + ".stop"))
        self.mutex = self.handle(stack, create_mutex(None, False, self.name + ".mutex"))
        # Release the exported ndarray before closing its backing map.
        self.rgb = np.ndarray((HEIGHT, WIDTH, 3), dtype=np.uint8, buffer=self.mapping, offset=HEADER.size)
        stack.callback(delattr, self, "rgb")

    @staticmethod
    def handle(stack, handle):
        error = ct.get_last_error()
        if handle:
            stack.callback(close_handle, handle)
        if not handle or error == 183:  # ERROR_ALREADY_EXISTS
            raise ct.WinError(error)
        return handle

    def read(self, destination):
        result = wait_one(self.mutex, 0)
        if result == 258:
            return None
        if result == 128:
            release_mutex(self.mutex)
        if result != 0:
            raise RuntimeError("Live mailbox mutex was lost.")
        try:
            sequence, acknowledged, marker, paint, dequeue, copied, deadline = HEADER.unpack_from(self.mapping)
            if sequence == acknowledged:
                return None
            now = perf_counter_ns()
            dequeue_ns = round(dequeue * 1e9)
            if not (0 < paint <= dequeue <= copied <= now / 1e9):
                raise RuntimeError("Native frame timestamps are inconsistent with the consumer clock.")
            stale = now - dequeue_ns > MAX_PENDING_NS or now >= round(deadline * 1e9)
            transfer = 0
            if not stale:
                started = perf_counter_ns()
                cv2.cvtColor(self.rgb, cv2.COLOR_RGB2BGR, dst=destination)
                transfer = perf_counter_ns() - started
            struct.pack_into("<Q", self.mapping, 8, sequence)
            return marker, round(paint * 1e9), dequeue_ns, round(copied * 1e9), round(deadline * 1e9), now, transfer, stale
        finally:
            release_mutex(self.mutex)


class Guard(WindowsTelemetry):
    """Cross-check the same ACPI fields that the native capture process checks."""

    def __init__(self, luids):
        super().__init__(luids)
        self.failed = Event()
        self.reason = None
        add = bind(ct.WinDLL("pdh"), "PdhAddEnglishCounterW", wt.DWORD, wt.HANDLE,
                   wt.LPCWSTR, ct.c_size_t, ct.POINTER(wt.HANDLE))
        for metric, counter in (("coarse_kelvin", "Temperature"), ("throttle_reasons", "Throttle Reasons"),
                                ("passive_limit_percent", "% Passive Limit")):
            handle = wt.HANDLE()
            if self.counters.query and not add(self.counters.query, rf"\Thermal Zone Information(*)\{counter}",
                                               0, ct.byref(handle)):
                self.counters.handles[metric] = handle

    def read(self):
        sample = super().read()
        high = dict(self.counters.values(TEMP))
        coarse = dict(self.counters.values("coarse_kelvin"))
        throttle = dict(self.counters.values("throttle_reasons"))
        passive = dict(self.counters.values("passive_limit_percent"))
        valid = (bool(high) and high.keys() == coarse.keys() == throttle.keys() == passive.keys()
                 and self.counters.temperature_scale == 10
                 and all(abs(high[k] / 10 - coarse[k]) <= 1 and 0 <= high[k] / 10 - 273.15 <= 130
                         and 0 <= throttle[k] and 0 <= passive[k] <= 100 for k in high))
        sample.update(safety_valid=valid, throttle_reasons=max(throttle.values(), default=None),
                      passive_limit_percent=min(passive.values(), default=None))
        if not valid or sample[TEMP] is None:
            self.reason = "Thermal safety counters are missing or inconsistent."
        elif sample[TEMP] >= 95 or sample["throttle_reasons"] or sample["passive_limit_percent"] < 100:
            self.reason = f"Thermal warning at {sample[TEMP]:.2f} C."
        if self.reason:
            self.failed.set()
        return sample

    def check(self):
        if self.failed.is_set():
            raise RuntimeError(self.reason)


def stats(values):
    if not values:
        return None
    values = sorted(values)
    return {"samples": len(values), "mean": sum(values) / len(values),
            **{f"p{p}": values[(len(values) * p + 99) // 100 - 1] for p in (50, 95, 99)}}


class Pipeline:
    def __init__(self, slots, mailbox, depth):
        self.slots = slots
        self.free = deque(slots)
        self.active = deque()
        self.mailbox = mailbox
        self.depth = depth
        self.sink = None if slots else np.empty((HEIGHT, WIDTH, 3), dtype=np.uint8)
        self.accepted = []
        self.processed = 0
        self.completed = []
        self.completions_in_window = []
        self.callback_order = []
        self.stale = 0
        self.samples = {key: [] for key in ("capture_paint_to_dequeue", "mailbox_queue_delay",
                                            "host_reformat_copy", "dequeue_to_admission", "preprocessing",
                                            "inference", "ordered_retirement_wait", "postprocessing",
                                            "capture_to_output_ready", "frame_age_at_output_ready")}
        self.references = [
            (np.empty((HEIGHT, WIDTH, 3), np.uint8), np.empty((HEIGHT*2, WIDTH*2, 3), np.uint8))
            for _ in range(2)
        ] if slots else []
        self.reference_ids = []

        def notified(completion):
            offline.Completion.mark(completion)
            set_event(mailbox.ready)

        for slot in slots:
            slot.request.set_callback(notified, slot.completion)

    def record(self, stage, nanoseconds):
        if nanoseconds < 0:
            raise RuntimeError(f"Invalid {stage} timing.")
        self.samples[stage].append(nanoseconds / 1e6)

    def accept(self):
        if self.depth and not self.free:
            return False
        slot = self.free[0] if self.depth else None
        frame = self.mailbox.read(slot.buffers.image if slot else self.sink)
        if frame is None:
            return False
        marker, paint, dequeue, copied, deadline, acquired, transfer, stale = frame
        if stale:
            self.stale += 1
            return True
        if self.accepted and marker <= self.accepted[-1]:
            raise RuntimeError("Mailbox accepted a duplicate or reversed source marker.")
        self.accepted.append(marker)
        self.record("capture_paint_to_dequeue", dequeue - paint)
        self.record("mailbox_queue_delay", acquired - copied)
        self.record("host_reformat_copy", transfer)
        self.record("dequeue_to_admission", acquired - dequeue)
        if slot is None:
            self.finish(marker, paint, dequeue, deadline, perf_counter_ns())
            return True
        start = perf_counter_ns()
        slot.buffers.preprocess()
        self.record("preprocessing", perf_counter_ns() - start)
        offline.submit(slot)
        self.active.append((self.free.popleft(), marker, paint, dequeue, deadline))
        return True

    def finish(self, marker, paint, dequeue, deadline, ready):
        self.completed.append(marker)
        if ready < deadline:
            self.completions_in_window.append(marker)
        self.record("capture_to_output_ready", ready - dequeue)
        self.record("frame_age_at_output_ready", ready - paint)

    def retire(self, drain=False):
        while self.active and (drain or self.active[0][0].completion.ready.is_set()):
            slot, marker, paint, dequeue, deadline = self.active.popleft()
            inference_done = offline.complete(slot)
            self.processed += 1
            self.callback_order.append((inference_done, marker))
            start = perf_counter_ns()
            slot.buffers.postprocess()
            ready = perf_counter_ns()
            self.record("inference", inference_done - slot.submitted_ns)
            self.record("ordered_retirement_wait", start - inference_done)
            self.record("postprocessing", ready - start)
            self.finish(marker, paint, dequeue, deadline, ready)
            if len(self.completed) in (1, 30):
                source, output = self.references[len(self.reference_ids)]
                np.copyto(source, slot.buffers.image)
                np.copyto(output, slot.buffers.pixels)
                self.reference_ids.append(marker)
            self.free.append(slot)

    def validate_references(self, guard, stop):
        if not self.slots:
            return []
        if not self.reference_ids:
            raise RuntimeError("No reference frames were retained.")
        slot = self.slots[0]
        verified = []
        for marker, (source, live) in zip(self.reference_ids, self.references):
            guard.read()
            guard.check()
            if stop.is_set():
                raise KeyboardInterrupt
            np.copyto(slot.buffers.image, source)
            # Reproduce the synchronous optimized color/inference sequence from experiment 06.
            slot.buffers.preprocess()
            slot.request.infer()
            image.validate_luma(slot.buffers.output_tensor.data)
            slot.buffers.postprocess()
            guard.read()
            guard.check()
            if not np.array_equal(live, slot.buffers.pixels):
                raise RuntimeError(f"Live and sequential ESPCN output differ at source marker {marker}.")
            verified.append({"source_marker": marker, "output_resolution_wh": list(slot.buffers.size),
                             "bgr_sha256": hashlib.sha256(live).hexdigest(), "max_abs_pixel_difference": 0})
        return verified


def execute(args, directory, stop, result):
    depth = args.queue_depth if args.mode == "npu" else 0
    result["clock_verification"] = verify_clock()
    with ExitStack() as stack:
        guard = stack.enter_context(Guard({}))
        guard.prime()
        gate = []
        for index in range(2):
            if index:
                sleep(1)
            gate.append(guard.read())
            result["initial_safety_samples"] = gate
            guard.check()
            if stop.is_set():
                raise KeyboardInterrupt
            if gate[-1][TEMP] > 75:
                result["status"] = "thermal_gate"
                raise RuntimeError(f"Start gate held at {gate[-1][TEMP]:.2f} C.")
        slots = []
        if depth:
            slots, meta, luids = offline.allocate(WIDTH, HEIGHT, depth, True)
            result.update(meta)
            guard.engine_prefixes[NPU] = engine_prefix(luids.get("NPU", ""))
            started = perf_counter_ns()
            for slot in slots:
                slot.buffers.image.fill(0)
                for _ in range(WARMUP):
                    guard.read()
                    guard.check()
                    if stop.is_set():
                        raise KeyboardInterrupt
                    slot.buffers.preprocess()
                    slot.request.infer()
                    slot.buffers.postprocess()
                image.validate_luma(slot.buffers.output_tensor.data)
            result["warmup_ms"] = (perf_counter_ns() - started) / 1e6
        command = [str(args.capture_exe.resolve()), "--test-window", "--fps", str(args.fps), "--seconds",
                   str(args.seconds), "--output-dir", str(directory.resolve())]
        mailbox = None if args.mode == "capture" else Mailbox(stack)
        if mailbox:
            command += ["--live-mailbox", mailbox.name]
        pipeline = Pipeline(slots, mailbox, depth) if mailbox else None
        before = guard.read()
        guard.check()
        start = perf_counter_ns()
        end = start
        process = None
        with guard.capture() as window:
            window.begin(start, 2**63 - 1)
            try:
                process = subprocess.Popen(command)
                while process.poll() is None:
                    guard.check()
                    if window.error is not None:
                        raise RuntimeError("Thermal safety sampling failed.") from window.error
                    if stop.is_set():
                        raise KeyboardInterrupt
                    if pipeline:
                        pipeline.retire()
                        if not pipeline.accept():
                            if wait_one(mailbox.ready, 10) == 0xFFFFFFFF:
                                raise ct.WinError(ct.get_last_error())
                    else:
                        sleep(0.05)
                if process.returncode != 0:
                    result["status"] = {3: "thermal_gate", 4: "thermal_stop", 130: "interrupted"}.get(
                        process.returncode, "capture_failed")
                    raise RuntimeError(f"Capture tool exited with status {process.returncode}.")
                if pipeline:
                    pipeline.retire(drain=True)
                end = perf_counter_ns()
            finally:
                if process and process.poll() is None:
                    if mailbox:
                        set_event(mailbox.stop)
                    try:
                        process.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        process.terminate()
                        process.wait()
                if pipeline:
                    with ExitStack() as drain:
                        for slot in slots:
                            if slot.in_flight:
                                drain.callback(offline.complete, slot)
                window.deadline_ns = end if end > start else perf_counter_ns()
        native_results = list(directory.glob("window_capture_*.json"))
        if len(native_results) != 1:
            raise RuntimeError("Expected exactly one native capture result.")
        native_path = native_results[0]
        native = json.loads(native_path.read_text(encoding="utf-8"))
        guard.check()
        after = guard.read()
        guard.check()
        resources = window.summarize()
        resources.update(before_processing=before, after_processing=after,
                         metadata=guard.describe({"capture": {"telemetry": resources}}))
        result.update(native_result=native_path.name, native_telemetry=native["telemetry"],
                      python_resource_usage=resources, source_submissions=native["source_submissions"],
                      captured_frames=native["captured_frames"], unique_captured=native["distinct_measured_markers"],
                      source_unobserved=native["submitted_markers_not_observed"],
                      source_skipped_ticks=native["source_timer_ticks_skipped"])
        interval = native["measurement_elapsed_s"]
        result["unique_capture_throughput_fps"] = native["distinct_measured_markers"] / interval
        if pipeline:
            pub = native["live_mailbox"]
            pending = pub["published"] - len(pipeline.accepted) - pipeline.stale - pub["replaced"]
            if pending not in (0, 1) or pipeline.accepted != pipeline.completed:
                raise RuntimeError("Frame ownership accounting did not balance.")
            result.update(
                accepted=len(pipeline.accepted), processed=pipeline.processed,
                completed=len(pipeline.completed), completed_in_window=len(pipeline.completions_in_window),
                unique_output_ready_fps=len(pipeline.completions_in_window) / interval,
                dropped_before_accept=pub["replaced"] + pub["writer_busy_drops"] + pending + pipeline.stale,
                drop_breakdown={"overwritten": pub["replaced"], "writer_busy": pub["writer_busy_drops"],
                                "expired": pipeline.stale, "pending_at_shutdown": pending},
                accepted_markers=pipeline.accepted, completed_markers=pipeline.completed,
                npu_callback_in_order=[marker for _, marker in sorted(pipeline.callback_order)] == pipeline.completed
                if depth else None, native_mailbox_copy_ms=pub["native_copy_ms"],
                latency_ms={stage: stats(values) for stage, values in pipeline.samples.items()},
                python_request_slot_bytes=sum(slot.buffers.memory_bytes()["retained_workspace_including_tensors"]
                                              + PAYLOAD_BYTES for slot in slots),
                shared_mailbox_bytes=HEADER.size + PAYLOAD_BYTES,
            )
            result["verification"] = pipeline.validate_references(guard, stop)
        else:
            result["latency_ms"] = native["latency_ms"]
        result["status"] = "completed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-exe", required=True, type=Path)
    parser.add_argument("--mode", choices=("capture", "bridge", "npu"), default="npu")
    parser.add_argument("--queue-depth", choices=(1, 2), default=1, type=int)
    parser.add_argument("--fps", choices=(30, 60), required=True, type=int)
    parser.add_argument("--seconds", choices=range(2, 7), default=3, type=int)
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    args = parser.parse_args()
    if not args.capture_exe.is_file():
        parser.error("Capture executable does not exist.")
    now = datetime.now(UTC)
    directory = args.output_dir / f"live_upscaling_{now:%Y%m%dT%H%M%S.%fZ}_{uuid4().hex[:6]}"
    directory.mkdir(parents=True, exist_ok=False)
    stop = Event()
    previous = signal.signal(signal.SIGINT, lambda *_: stop.set())
    result = {"started_at_utc": now.isoformat(), "status": "failed", "mode": args.mode, "source_fps": args.fps,
              "resolution_wh": [WIDTH, HEIGHT], "queue_depth": args.queue_depth if args.mode == "npu" else None,
              "seconds": args.seconds, "python": platform.python_version(), "openvino": ov.__version__,
              "opencv": cv2.__version__}
    code = 0
    try:
        execute(args, directory, stop, result)
    except KeyboardInterrupt:
        result["status"] = "interrupted"
        code = 130
    except (OSError, ValueError, RuntimeError, cv2.error) as error:
        result["error"] = str(error)
        if "Thermal safety" in str(error) or "Thermal warning" in str(error):
            result["status"] = "thermal_stop"
        code = {"thermal_gate": 3, "thermal_stop": 4, "interrupted": 130}.get(result["status"], 1)
        print(f"Live capture failed: {error}", file=sys.stderr)
    finally:
        signal.signal(signal.SIGINT, previous)
        with (directory / "metrics.json").open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")
    print(f"Live result: {directory / 'metrics.json'}", flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
