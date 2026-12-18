"""Run a bounded ESPCN NPU pipeline on a fixture or an explicitly selected window."""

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
from threading import Event, Lock, Thread
from time import perf_counter_ns, sleep
from uuid import uuid4

import cv2
import numpy as np
import openvino as ov

from windows_telemetry import GPU, NPU, TEMP, WindowsTelemetry, bind, engine_prefix
import window_selection
import hwinfo
from adaptive import Adaptive

offline = import_module("07_async_upscaling")
image = offline.image
WIDTH, HEIGHT = 640, 360
HEADER = struct.Struct("<QQQdddd")
MAX_PENDING_NS = 50_000_000
INFERENCE_TIMEOUT_NS = 250_000_000
STARTUP_TIMEOUT_NS = 1_500_000_000
WARMUP = 3

kernel = ct.WinDLL("kernel32", use_last_error=True)
create_mutex = bind(kernel, "CreateMutexW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.LPCWSTR)
create_event = bind(kernel, "CreateEventW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR)
wait_one = bind(kernel, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
set_event = bind(kernel, "SetEvent", wt.BOOL, wt.HANDLE)
reset_event = bind(kernel, "ResetEvent", wt.BOOL, wt.HANDLE)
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

    def __init__(self, stack, size=(WIDTH, HEIGHT), general=False, early=False, direct_bgr=False):
        width, height = size
        self.general = general
        self.bytes = width * height * 3
        self.name = f"Local\\NeuroBridgeLive-{uuid4().hex}"
        self.direct_bgr = direct_bgr
        suffix = ".bgr24-v1.pixels" if direct_bgr else ".pixels"
        self.mapping = stack.enter_context(mmap.mmap(-1, HEADER.size + self.bytes,
                                                    tagname=self.name + suffix))
        self.ready = self.handle(stack, create_event(None, False, False, self.name + ".ready"))
        self.stop = self.handle(stack, create_event(None, True, False, self.name + ".stop"))
        self.mutex = self.handle(stack, create_mutex(None, False, self.name + ".mutex"))
        self.demand = self.handle(stack, create_event(None, True, False, self.name + ".demand")) if early else None
        self.requested = False
        # Release the exported ndarray before closing its backing map.
        self.rgb = np.ndarray((height, width, 3), dtype=np.uint8, buffer=self.mapping, offset=HEADER.size)
        stack.callback(delattr, self, "rgb")

    @staticmethod
    def handle(stack, handle):
        error = ct.get_last_error()
        if handle:
            stack.callback(close_handle, handle)
        if not handle or error == 183:  # ERROR_ALREADY_EXISTS
            raise ct.WinError(error)
        return handle

    def request_frame(self, wanted):
        if self.demand and wanted != self.requested:
            if not (set_event if wanted else reset_event)(self.demand):
                raise ct.WinError(ct.get_last_error())
            self.requested = wanted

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
                self.request_frame(True)
                return None
            self.request_frame(False)
            now = perf_counter_ns()
            dequeue_ns = round(dequeue * 1e9)
            valid_paint = paint == 0 if self.general else 0 < paint <= dequeue
            if not valid_paint or not 0 < dequeue <= copied <= now / 1e9:
                raise RuntimeError("Native frame timestamps are inconsistent with the consumer clock.")
            stale = now - dequeue_ns > MAX_PENDING_NS or now >= round(deadline * 1e9)
            transfer = 0
            if not stale:
                started = perf_counter_ns()
                copy_pixels(self.rgb, destination, self.direct_bgr)
                transfer = perf_counter_ns() - started
            struct.pack_into("<Q", self.mapping, 8, sequence)
            return marker, round(paint * 1e9), dequeue_ns, round(copied * 1e9), round(deadline * 1e9), now, transfer, stale
        finally:
            release_mutex(self.mutex)


class OutputClosed(KeyboardInterrupt):
    pass


HISTORY = 8192


def rolling():
    return deque(maxlen=HISTORY)


def copy_pixels(source, destination, direct_bgr):
    if direct_bgr:
        np.copyto(destination, source)
    else:
        cv2.cvtColor(source, cv2.COLOR_RGB2BGR, dst=destination)


class Presenter:
    """One output mailbox and a separately stoppable native DXGI process."""

    HEADER = struct.Struct("<QQQddddd")

    def __init__(self, stack, args, directory, guard, stop, size=(WIDTH, HEIGHT), general=False):
        width, height = size
        self.name = f"Local\\NeuroBridgeOutput-{uuid4().hex}"
        self.path = directory / "presentation.json"
        self.mapping = stack.enter_context(mmap.mmap(-1, self.HEADER.size + height * width * 12,
                                                     tagname=self.name + ".out-pixels"))
        self.lock = Mailbox.handle(stack, create_mutex(None, False, self.name + ".out-lock"))
        self.ready = Mailbox.handle(stack, create_event(None, False, False, self.name + ".out-ready"))
        self.stop = Mailbox.handle(stack, create_event(None, True, False, self.name + ".out-stop"))
        started = Mailbox.handle(stack, create_event(None, True, False, self.name + ".out-started"))
        self.frame = np.ndarray((height * 2, width * 2, 3), np.uint8, buffer=self.mapping, offset=self.HEADER.size)
        stack.callback(delattr, self, "frame")
        self.published = self.replaced = self.busy = 0
        self.copies = rolling()
        self.attempts = rolling()
        command = [str(args.presenter_exe.resolve()), self.name, str(self.path.resolve()),
                   str(int(args.sample_image)), str(int(args.simulate_present_stall))]
        if general:
            command += [str(width * 2), str(height * 2)]
            if args.borderless:
                command.append("borderless")
        self.process = subprocess.Popen(command,
                                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        stack.callback(self.close)
        deadline = perf_counter_ns() + 5_000_000_000
        while True:
            self.check()
            guard.check()
            if stop.is_set():
                raise KeyboardInterrupt
            if perf_counter_ns() >= deadline:
                raise RuntimeError("Native presenter startup timed out.")
            status = wait_one(started, 10)
            if status == 0:
                break
            if status != 258:
                raise RuntimeError("Native presenter startup event failed.")

    def check(self):
        status = self.process.poll()
        if status == 130:
            raise OutputClosed
        if status is not None:
            raise RuntimeError(f"Native presenter exited with status {status}.")

    def publish(self, pixels, marker, paint, dequeue, ready, deadline):
        start = perf_counter_ns()
        status = wait_one(self.lock, 0)
        if status == 258:
            self.busy += 1
            self.attempts.append((perf_counter_ns() - start) / 1e6)
            return
        if status == 128:
            release_mutex(self.lock)
        if status != 0:
            raise RuntimeError("Output mailbox mutex was lost.")
        try:
            sequence, acknowledged = struct.unpack_from("<QQ", self.mapping)
            if sequence != acknowledged:
                self.replaced += 1
            copying = perf_counter_ns()
            np.copyto(self.frame, pixels)
            published = perf_counter_ns()
            self.HEADER.pack_into(self.mapping, 0, self.published + self.busy + 1, acknowledged, marker, paint / 1e9,
                                  dequeue / 1e9, ready / 1e9, published / 1e9, deadline / 1e9)
            self.published += 1
            self.copies.append((published - copying) / 1e6)
        finally:
            release_mutex(self.lock)
        if not set_event(self.ready):
            raise RuntimeError("Could not notify the native presenter.")
        self.attempts.append((perf_counter_ns() - start) / 1e6)

    def available(self):
        status = wait_one(self.lock, 0)
        if status == 258:
            return False
        if status == 128:
            release_mutex(self.lock)
        if status != 0:
            raise RuntimeError("Output mailbox mutex was lost.")
        try:
            sequence, acknowledged = struct.unpack_from("<QQ", self.mapping)
            return sequence == acknowledged
        finally:
            release_mutex(self.lock)

    def close(self):
        if self.process.poll() is None:
            set_event(self.stop)
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                # This process owns only display resources and private copies, never NPU requests.
                self.process.terminate()
                self.process.wait(timeout=2)

    def summarize(self, completed, total, interval, allow_empty=False):
        self.close()
        if self.process.returncode == 130:
            raise OutputClosed
        if self.process.returncode != 0:
            raise RuntimeError(f"Native presenter exited with status {self.process.returncode}.")
        native = json.loads(self.path.read_text(encoding="utf-8"))
        markers = [entry["marker"] for entry in native["submissions"]]
        retained = {m for m in markers if not completed or m >= completed[0]}
        if markers != sorted(set(markers)) or not retained.issubset(completed):
            raise RuntimeError("Presented source markers did not match ordered NPU outputs.")
        pending = self.published - self.replaced - native["acquired"]
        submitted = native["submitted_for_presentation"]
        dropped = native["expired"] + native["dxgi_busy"] + native["occluded"]
        if (pending not in (0, 1) or self.published + self.busy != total
                or native["acquired"] != submitted + dropped
                or len(markers) != min(HISTORY, submitted) or (not submitted and not allow_empty)):
            raise RuntimeError("Presentation ownership accounting did not balance.")
        in_window = native["submitted_in_window"]
        return {"native_result": self.path.name, "published": self.published, "submitted": submitted,
                "submitted_in_window": in_window, "unique_submission_fps": in_window / interval if interval else None,
                "drop_breakdown": {"overwritten": self.replaced, "writer_busy": self.busy,
                                   "unread_at_shutdown": pending, "expired": native["expired"],
                                   "dxgi_busy": native["dxgi_busy"], "occluded": native["occluded"]},
                "dropped": self.replaced + self.busy + pending + dropped,
                "python_copy_ms": stats(self.copies), "python_publish_attempt_ms": stats(self.attempts)}


def wait_request(slot, budget_ns, check=lambda: None):
    """Keep slot ownership until the runtime confirms the request is terminal."""
    deadline = slot.submitted_ns + budget_ns
    while True:
        check()
        remaining_ns = deadline - perf_counter_ns()
        if slot.completion.ready.is_set() and slot.request.wait_for(0):
            slot.in_flight = False
            if slot.completion.timestamp_ns <= deadline:
                return slot.completion.timestamp_ns
            raise RuntimeError("NPU inference completed after its deadline.")
        if remaining_ns <= 0:
            raise RuntimeError("NPU inference timed out; stopping frame admission.")
        if slot.request.wait_for(min(10, max(1, remaining_ns // 1_000_000))):
            remaining = max(0, deadline - perf_counter_ns()) / 1e9
            if slot.completion.ready.wait(remaining):
                slot.in_flight = False
                if slot.completion.timestamp_ns <= deadline:
                    return slot.completion.timestamp_ns
                raise RuntimeError("NPU inference completed after its deadline.")
            raise RuntimeError("NPU request became ready without a completion callback.")


def settle_cancelled(slots, result):
    """Request cancellation off the control thread, without recycling a live slot."""
    pending = {}
    report = []
    for slot in slots:
        if not slot.in_flight:
            continue
        entry = {"cancel_returned": False, "terminal_confirmed": False, "quarantined": False}

        def cancel(request=slot.request, record=entry):
            try:
                request.cancel()
                record["cancel_returned"] = True
            except RuntimeError as error:
                record["cancel_error"] = str(error)

        worker = Thread(target=cancel, name="openvino-cancel", daemon=True)
        pending[id(slot)] = (slot, worker, entry)
        report.append(entry)
        worker.start()
    if report:
        result["inference_shutdown"] = report
    timeout = perf_counter_ns() + INFERENCE_TIMEOUT_NS
    while pending:
        for key, (slot, worker, entry) in list(pending.items()):
            if not worker.is_alive():
                try:
                    terminal = slot.request.wait_for(10)
                except RuntimeError as error:
                    # A completed callback or an acknowledged cancellation error establishes finality.
                    terminal = slot.completion.ready.is_set() or (
                        entry["cancel_returned"] and any(x in str(error).lower() for x in ("canceled", "cancelled")))
                    if terminal:
                        entry["terminal_status"] = str(error)
                if terminal:
                    entry["terminal_confirmed"] = True
                    slot.in_flight = False
                    del pending[key]
                    continue
            if perf_counter_ns() >= timeout and not entry["quarantined"]:
                entry["quarantined"] = True
                print("NPU did not settle after cancellation. Holding its buffers until terminal confirmation.",
                      file=sys.stderr, flush=True)
        if pending:
            sleep(0.05)


class ThermalPolicy:
    """Latch a slower rate for the session. A successful poll cannot date the sensor."""

    def __init__(self):
        self.reduction = None

    def observe(self, temperature, now):
        if temperature >= 85:
            return f"Thermal warning at {temperature:.2f} C (early stop)."
        if self.reduction is None and temperature > 75:
            self.reduction = dict(qpc_ns=now, celsius=temperature, cap=15)
        return None


class Guard(WindowsTelemetry):
    """Cross-check the same ACPI fields that the native capture process checks."""

    def __init__(self, luids, require_cpu=False):
        super().__init__(luids)
        self.cpu_sensors = hwinfo.Reader() if require_cpu else None
        self.failure_sample = None
        self.presenter_pid = None
        self.last_read_ns = 0
        self.zones = None
        self.failed = Event()
        self.reason = None
        self.policy = None
        add = bind(ct.WinDLL("pdh"), "PdhAddEnglishCounterW", wt.DWORD, wt.HANDLE,
                   wt.LPCWSTR, ct.c_size_t, ct.POINTER(wt.HANDLE))
        for metric, counter in (("coarse_kelvin", "Temperature"), ("throttle_reasons", "Throttle Reasons"),
                                ("passive_limit_percent", "% Passive Limit")):
            handle = wt.HANDLE()
            if self.counters.query and not add(self.counters.query, rf"\Thermal Zone Information(*)\{counter}",
                                               0, ct.byref(handle)):
                self.counters.handles[metric] = handle

    def read(self):
        started = perf_counter_ns()
        sample = super().read()
        high = dict(self.counters.values(TEMP, require_all=True))
        coarse = dict(self.counters.values("coarse_kelvin", require_all=True))
        throttle = dict(self.counters.values("throttle_reasons", require_all=True))
        passive = dict(self.counters.values("passive_limit_percent", require_all=True))
        if self.zones is None:
            self.zones = set(high)
        valid = (bool(high) and self.zones == high.keys() == coarse.keys() == throttle.keys() == passive.keys()
                 and self.counters.temperature_scale == 10
                 and all(abs(high[k] / 10 - coarse[k]) <= 1 and 0 <= high[k] / 10 - 273.15 <= 130
                         and 0 <= throttle[k] and 0 <= passive[k] <= 100 for k in high))
        sample.update(safety_valid=valid, throttle_reasons=max(throttle.values(), default=None),
                      passive_limit_percent=min(passive.values(), default=None))
        if self.presenter_pid is not None:
            prefix = f"pid_{self.presenter_pid}_"
            sample["presenter_process_busiest_gpu_engine_percent"] = max(
                (value for name, value in self.counters.values(GPU)
                 if name.startswith(prefix) and 0 <= value <= 100), default=None)
        temperature = sample.get(TEMP)
        if getattr(self, "cpu_sensors", None):
            try:
                sample.update(self.cpu_sensors.read(started))
                if temperature is not None:
                    temperature = max(temperature, sample["core_max_c"], sample["cpu_package_c"],
                                      sample["hottest_core_reading_c"], sample["core_average_c"])
            except (OSError, ValueError) as error:
                sample.update(safety_valid=False, hwinfo_error=str(error), fan_rpm=None)
                self.reason = f"Thermal safety unavailable: {error}"
        sample["safety_max_c"] = temperature
        if perf_counter_ns() - (self.last_read_ns or started) > 3_000_000_000:
            sample["safety_valid"] = False
            self.reason = "Thermal safety sampling stalled."
        elif not valid or sample[TEMP] is None:
            sample["safety_valid"] = False
            self.reason = "Thermal safety counters are missing or inconsistent."
        elif temperature >= 95:
            self.reason = f"Thermal emergency at {temperature:.2f} C."
        elif sample.get("cpu_stop"):
            self.reason = f"Thermal warning: {sample['cpu_stop']} at {temperature:.2f} C."
        elif temperature >= 85 or sample["throttle_reasons"] or sample["passive_limit_percent"] < 100:
            self.reason = f"Thermal warning at {temperature:.2f} C."
        elif getattr(self, "policy", None) and not self.reason:
            self.reason = self.policy.observe(temperature, started)
            sample["reduced"] = self.policy.reduction is not None
        if self.reason:
            if not self.failed.is_set():
                self.failure_sample = sample
            self.failed.set()
        else:
            self.last_read_ns = started
        return sample

    def check(self):
        if not self.failed.is_set() and (not self.last_read_ns or perf_counter_ns() - self.last_read_ns > 3_000_000_000):
            self.reason = "Thermal safety sampling stalled."
            self.failed.set()
        if self.failed.is_set():
            raise RuntimeError(self.reason)


def stats(values):
    if not values:
        return None
    values = sorted(values)
    return {"samples": len(values), "mean": sum(values) / len(values),
            **{f"p{p}": values[(len(values) * p + 99) // 100 - 1] for p in (50, 95, 99)}}


def stop_capture_child(process, stop_handle):
    if process is None or process.poll() is not None:
        return
    set_event(stop_handle)
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.terminate()
        process.wait(timeout=2)


def verify_output_sample(directory, marker, verification, width, height):
    sample = cv2.imread(str(directory / "output-sample.bmp"), cv2.IMREAD_COLOR)
    if sample is None or sample.shape != (height * 2, width * 2, 3):
        raise RuntimeError("Could not verify dimensions of the controlled output sample.")
    digest = hashlib.sha256(sample).hexdigest()
    reference = next((entry for entry in verification if entry["source_marker"] == marker), None)
    if reference is not None and digest != reference["bgr_sha256"]:
        raise RuntimeError("Controlled output sample does not match its sequential reference.")
    return {"file": "output-sample.bmp", "source_marker": marker, "bgr_sha256": digest,
            "matches_sequential": True if reference is not None else None}


def checked_size(size, requested=None):
    width, height = size
    if not (16 <= width <= 1920 and 16 <= height <= 1080 and width * height <= image.MAX_PIXELS):
        raise ValueError("Source dimensions exceed the static workspace (16x16 minimum, 1920x1080 and 1,048,576 pixels maximum).")
    if requested is not None and requested != size:
        raise ValueError(f"Selected WGC content is {width}x{height}; the requested static size must match.")
    return width, height


NORMALIZED_LUMA = np.arange(256, dtype=np.float32) / np.float32(255)


def live_postprocess(b):
    """Reuse the exact float32 normalization for all 256 rounded luma codes."""
    cv2.resize(b.low_chroma, b.size, dst=b.high_chroma, interpolation=cv2.INTER_CUBIC)
    cv2.multiply(b.output_tensor.data[0, 0], 255., dst=b.quantized_luma, dtype=cv2.CV_8U)
    cv2.LUT(b.quantized_luma, NORMALIZED_LUMA, dst=b.high_luma)
    cv2.merge([b.high_luma, b.high_chroma], dst=b.high_ycc)
    cv2.transform(b.high_ycc, image.YCBCR_TO_BGR, dst=b.bgr_upscaled)
    cv2.add(b.bgr_upscaled, (0., 0., 0., 0.), dst=b.pixels, dtype=cv2.CV_8U)


class Pipeline:
    def __init__(self, slots, mailbox, depth, presenter=None, size=(WIDTH, HEIGHT)):
        width, height = size
        self.slots = slots
        self.free = deque(slots)
        self.active = deque()
        self.mailbox = mailbox
        self.depth = depth
        self.scheduler = None
        self.thermal_latched = False
        self.acknowledged_outputs = 0
        self.last_admission = None
        self.reduced_admissions = 0
        self.presenter = presenter
        self.sink = None if slots else np.empty((height, width, 3), dtype=np.uint8)
        self.accepted = rolling()
        self.admitted = self.finished = self.in_window = 0
        self.processed = 0
        self.completed = rolling()
        self.first_queue = deque(maxlen=120)
        self.callback_order = rolling()
        self.stale = 0
        self.samples = {key: rolling() for key in ("capture_paint_to_dequeue", "mailbox_queue_delay",
                                            "host_reformat_copy", "dequeue_to_admission", "preprocessing",
                                            "inference", "ordered_retirement_wait", "postprocessing",
                                            "capture_to_output_ready", "frame_age_at_output_ready")}
        self.references = [
            (np.empty((height, width, 3), np.uint8), np.empty((height*2, width*2, 3), np.uint8))
            for _ in range(2)
        ] if slots else []
        self.reference_ids = []
        self.callback_lock = Lock()
        self.notify = True

        def notified(completion):
            with self.callback_lock:
                offline.Completion.mark(completion)
                if self.notify:
                    set_event(mailbox.ready)

        for slot in slots:
            slot.request.set_callback(notified, slot.completion)

    def stop_notifications(self):
        with self.callback_lock:
            self.notify = False

    def record(self, stage, nanoseconds):
        if nanoseconds < 0:
            raise RuntimeError(f"Invalid {stage} timing.")
        self.samples[stage].append(nanoseconds / 1e6)

    def delay_ms(self, cap):
        if not cap or self.last_admission is None:
            return 0
        remaining = self.last_admission + (10**9 + cap - 1) // cap - perf_counter_ns()
        return max(0, min(10, (remaining + 999_999) // 1_000_000))

    def accept(self, cap=0, check=lambda: None):
        if self.depth and (not self.free or self.scheduler and len(self.active) >= self.scheduler.depth):
            return False
        if cap and self.delay_ms(cap):
            return False
        blocked = bool(cap and self.presenter and not self.presenter.available())
        if self.scheduler:
            if self.presenter and not blocked:
                self.acknowledged_outputs = self.presenter.published - self.presenter.replaced
            self.scheduler.check(perf_counter_ns(), blocked,
                                 self.acknowledged_outputs if self.presenter else self.finished)
            if len(self.active) >= self.scheduler.depth or self.delay_ms(self.scheduler.cap):
                return False
        if blocked:
            return False
        slot = self.free[0] if self.depth else None
        frame = self.mailbox.read(slot.buffers.image if slot else self.sink)
        if frame is None:
            return False
        marker, paint, dequeue, copied, deadline, acquired, transfer, stale = frame
        if stale or (self.scheduler and not self.scheduler.frame(marker, dequeue, perf_counter_ns())):
            self.stale += 1
            return True
        if self.accepted and marker <= self.accepted[-1]:
            raise RuntimeError("Mailbox accepted a duplicate or reversed source marker.")
        self.accepted.append(marker)
        self.last_admission = acquired
        if cap == 15 and (not self.scheduler or self.thermal_latched):
            self.reduced_admissions += 1
        self.admitted += 1
        if self.admitted <= 120:
            self.first_queue.append((acquired - copied) / 1e6)
        if paint:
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
        check()
        offline.submit(slot)
        self.active.append((self.free.popleft(), marker, paint, dequeue, deadline, acquired))
        return True

    def finish(self, marker, paint, dequeue, deadline, ready):
        if self.completed and marker <= self.completed[-1]:
            raise RuntimeError("Non-monotonic output.")
        self.completed.append(marker)
        self.finished += 1
        if ready < deadline:
            self.in_window += 1
        self.record("capture_to_output_ready", ready - dequeue)
        if paint:
            self.record("frame_age_at_output_ready", ready - paint)

    def retire(self, drain=False, check=lambda: None):
        if (self.active and not self.active[0][0].completion.ready.is_set()
                and perf_counter_ns() - self.active[0][0].submitted_ns >= INFERENCE_TIMEOUT_NS):
            raise RuntimeError("NPU inference exceeded the per-frame deadline.")
        while self.active and (drain or self.active[0][0].completion.ready.is_set()):
            slot, marker, paint, dequeue, deadline, acquired = self.active.popleft()
            inference_done = wait_request(slot, INFERENCE_TIMEOUT_NS, check)
            self.processed += 1
            self.callback_order.append((inference_done, marker))
            start = perf_counter_ns()
            live_postprocess(slot.buffers)
            ready = perf_counter_ns()
            self.record("inference", inference_done - slot.submitted_ns)
            self.record("ordered_retirement_wait", start - inference_done)
            self.record("postprocessing", ready - start)
            if self.scheduler:
                self.scheduler.complete(inference_done - slot.submitted_ns, ready - acquired, ready - dequeue)
            self.finish(marker, paint, dequeue, deadline, ready)
            if self.presenter:
                self.presenter.publish(slot.buffers.pixels, marker, paint, dequeue, ready, deadline)
            if self.finished in (1, 30):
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
            offline.submit(slot)
            wait_request(slot, STARTUP_TIMEOUT_NS, guard.check)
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
    general = args.select_window or args.window_handle is not None
    target = None
    if general:
        if args.select_window:
            saved_handler = signal.signal(signal.SIGINT, signal.default_int_handler)
            try:
                target = window_selection.choose_window()
            finally:
                signal.signal(signal.SIGINT, saved_handler)
        else:
            target = args.window_handle, window_selection.identity(args.window_handle)
        width, height = checked_size(window_selection.source_size(args.capture_exe, *target), args.size)
        print(f"Selected {width}x{height} WGC content -> {2*width}x{2*height}. Validating static ESPCN on NPU.", flush=True)
    else:
        width, height = WIDTH, HEIGHT
    result.update(resolution_wh=[width, height], output_resolution_wh=[width * 2, height * 2] if depth else None)
    result["clock_verification"] = verify_clock()
    with ExitStack() as stack:
        guard = stack.enter_context(Guard({}, require_cpu=bool(depth)))
        def save_warning():
            if guard.failure_sample is not None:
                result["thermal_failure_sample"] = guard.failure_sample

        stack.callback(save_warning)
        guard.prime()
        gate = []
        for index in range(5 if depth else 2):
            if index:
                sleep(1)
            gate.append(guard.read())
            result["initial_safety_samples"] = gate
            guard.check()
            if stop.is_set():
                raise KeyboardInterrupt
            if gate[-1]["safety_max_c"] > 75:
                result["status"] = "thermal_gate"
                raise RuntimeError(f"Start gate held at {gate[-1]['safety_max_c']:.2f} C.")
            if depth and gate[-1]["hwinfo_poll_unix_s"] > gate[0]["hwinfo_poll_unix_s"]:
                break
        if depth and gate[-1]["hwinfo_poll_unix_s"] == gate[0]["hwinfo_poll_unix_s"]:
            raise RuntimeError("Thermal safety unavailable: HWiNFO did not publish another sample.")
        slots = []
        if depth:
            guard.policy = ThermalPolicy()
            slots, meta, luids = offline.allocate(width, height, depth, True)
            stack.callback(settle_cancelled, slots, result)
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
                    offline.submit(slot)
                    wait_request(slot, STARTUP_TIMEOUT_NS, guard.check)
                    live_postprocess(slot.buffers)
                image.validate_luma(slot.buffers.output_tensor.data)
            result["warmup_ms"] = (perf_counter_ns() - started) / 1e6
        command = [str(args.capture_exe.resolve()), "--seconds", str(args.seconds),
                   "--output-dir", str(directory.resolve())]
        if target:
            command += ["--window-handle", str(target[0]), "--window-pid", str(target[1]),
                        "--width", str(width), "--height", str(height)]
        else:
            command += ["--test-window", "--fps", str(args.fps)]
        early = getattr(args, "early_admission", False)
        result["early_admission"] = early
        direct = getattr(args, "direct_bgr", False)
        mailbox = None if args.mode == "capture" else Mailbox(stack, (width, height), general, early, direct)
        if mailbox:
            command += ["--live-mailbox", mailbox.name]
            if direct:
                command.append("--direct-bgr")
            if early:
                command.append("--early-admission")
            capture_stop = mailbox.stop
        else:
            stop_name = f"Local\\NeuroBridgeCaptureStop-{uuid4().hex}"
            capture_stop = Mailbox.handle(stack, create_event(None, True, False, stop_name))
            command += ["--stop-event", stop_name]
        presenter = Presenter(stack, args, directory, guard, stop, (width, height), general) if args.presenter_exe else None
        if args.continuous or args.borderless:
            if window_selection.identity(target[0]) != target[1]:
                raise RuntimeError("Source changed before focus request.")
            activate = bind(window_selection.user, "SetForegroundWindow", wt.BOOL, wt.HWND)
            if not activate(target[0]):
                print("Select the source manually to restore keyboard focus.", flush=True)
        if presenter:
            guard.presenter_pid = presenter.process.pid
        pipeline = Pipeline(slots, mailbox, depth, presenter, (width, height)) if mailbox else None
        if args.adaptive:
            pipeline.scheduler = Adaptive(args.processing_cap or 60)
        if pipeline:
            stack.callback(pipeline.stop_notifications)
        before = guard.read()
        guard.check()
        start = perf_counter_ns()
        end = start
        process = None
        with guard.capture() as window:
            window.samples = deque(maxlen=1024)
            window.begin(start, 2**63 - 1)
            try:
                process = subprocess.Popen(command)
                while process.poll() is None:
                    guard.check()
                    if window.error is not None:
                        raise RuntimeError("Thermal safety sampling failed.") from window.error
                    if stop.is_set():
                        raise KeyboardInterrupt
                    if presenter:
                        presenter.check()
                    if pipeline:
                        pipeline.retire(check=guard.check)
                        guard.check()
                        cap = 15 if guard.policy and guard.policy.reduction else args.processing_cap
                        if pipeline.scheduler:
                            pipeline.thermal_latched = cap == 15
                            if not pipeline.thermal_latched:
                                cap = pipeline.scheduler.cap
                        if not pipeline.accept(cap, guard.check):
                            if early and (not pipeline.free or pipeline.delay_ms(cap) or
                                          pipeline.scheduler and len(pipeline.active) >= pipeline.scheduler.depth):
                                mailbox.request_frame(False)
                            if wait_one(mailbox.ready, pipeline.delay_ms(cap) or 10) == 0xFFFFFFFF:
                                raise ct.WinError(ct.get_last_error())
                    else:
                        sleep(0.05)
                if process.returncode != 0 and not (general and process.returncode in (5, 6, 7)):
                    result["status"] = {3: "thermal_gate", 4: "thermal_stop", 130: "interrupted"}.get(
                        process.returncode, "capture_failed")
                    raise RuntimeError(f"Capture tool exited with status {process.returncode}.")
                if pipeline:
                    guard.check()
                    if stop.is_set():
                        raise KeyboardInterrupt
                    pipeline.retire(drain=True, check=guard.check)
                end = perf_counter_ns()
            finally:
                try:
                    stop_capture_child(process, capture_stop)
                finally:
                    if pipeline and any(slot.in_flight for slot in slots):
                        try:
                            if presenter:
                                presenter.close()
                        finally:
                            settle_cancelled(slots, result)
                window.deadline_ns = end if end > start else perf_counter_ns()
                if guard.policy:
                    result["thermal_reduction"] = guard.policy.reduction
                    if pipeline.scheduler:
                        result["adaptive"] = pipeline.scheduler.report()
                    result["reduced_admissions"] = pipeline.reduced_admissions
                if end == start:
                    result["partial_resource_samples"] = list(window.samples.copy())
                    if pipeline:
                        result["partial_pipeline"] = dict(accepted=pipeline.admitted, completed=pipeline.finished,
                            expired=pipeline.stale, latency_ms={k: stats(v) for k, v in pipeline.samples.items()})
                if args.continuous and pipeline:
                    result["interactive_snapshot"] = {
                        "accepted": pipeline.admitted, "completed": pipeline.finished,
                        "expired": pipeline.stale, "physical_display_fps": None,
                        "latency_ms": {key: stats(v) for key, v in pipeline.samples.items()},
                    }
        native_results = list(directory.glob("window_capture_*.json"))
        if len(native_results) != 1:
            raise RuntimeError("Expected exactly one native capture result.")
        native_path = native_results[0]
        native = json.loads(native_path.read_text(encoding="utf-8"))
        stopped = general and native["status"] in ("source_resized", "source_closed", "source_unavailable")
        guard.check()
        after = guard.read()
        guard.check()
        resources = window.summarize()
        resources["samples"] = list(window.samples)
        if depth:
            polls = {row["values"]["hwinfo_poll_unix_s"]: row["values"] for row in window.samples}
            resources["hwinfo"] = {key: stats([v[key] for v in polls.values() if v[key] is not None])
                                   for key in ("core_average_c", "core_max_c", "cpu_package_c", "fan_rpm")}
        working_sets = [row["values"]["process_working_set_bytes"] for row in window.samples
                        if row["values"]["process_working_set_bytes"] is not None]
        resources["working_set_delta_bytes"] = (working_sets[-1] - working_sets[0]
                                                if len(working_sets) >= 2 else None)
        resources.update(before_processing=before, after_processing=after,
                         metadata=guard.describe({"capture": {"telemetry": resources}}))
        result.update(native_result=native_path.name, native_telemetry=native["telemetry"],
                      python_resource_usage=resources, source_submissions=native["source_submissions"],
                      captured_frames=native["captured_frames"], unique_captured=native["distinct_measured_markers"],
                      capture_sequence_count=native.get("capture_sequence_count"),
                      changed_source_wh=native.get("changed_source_wh"),
                      source_unobserved=native["submitted_markers_not_observed"],
                      source_skipped_ticks=native["source_timer_ticks_skipped"])
        interval = native["measurement_elapsed_s"]
        result["unique_capture_throughput_fps"] = native["distinct_measured_markers"] / interval if interval and not general else None
        result["capture_sequence_fps"] = native["capture_sequence_count"] / interval if interval and general else None
        if pipeline:
            pub = native["live_mailbox"]
            result["mailbox_format"] = pub.get("format", "RGB24")
            if result["mailbox_format"] != ("BGR24-v1" if direct else "RGB24"):
                raise RuntimeError("Capture mailbox format mismatch.")
            rejected = pub.get("rejected_before_readback", 0)
            if early and "received" not in pub:
                raise RuntimeError("Capture binary lacks early admission counters.")
            if "received" in pub and (pub["received"] != rejected + pub["read_back"]
                                      or pub["read_back"] != pub["converted"]
                                      or pub["published"] > pub["converted"]):
                raise RuntimeError("Native capture accounting did not balance.")
            pending = pub["published"] - pipeline.admitted - pipeline.stale - pub["replaced"]
            if pending not in (0, 1) or pipeline.admitted != pipeline.finished or pipeline.accepted != pipeline.completed:
                raise RuntimeError("Frame ownership accounting did not balance.")
            result.update(
                accepted=pipeline.admitted, processed=pipeline.processed,
                completed=pipeline.finished, completed_in_window=pipeline.in_window,
                unique_output_ready_fps=pipeline.in_window / interval if interval else None,
                dropped_before_accept=rejected + pub["replaced"] + pub["writer_busy_drops"] + pending + pipeline.stale,
                drop_breakdown={"before_readback": rejected, "overwritten": pub["replaced"], "writer_busy": pub["writer_busy_drops"],
                                "expired": pipeline.stale, "pending_at_shutdown": pending},
                accepted_markers=list(pipeline.accepted), completed_markers=list(pipeline.completed),
                history_limit=HISTORY, physical_display_fps=None,
                queue_first_ms=stats(pipeline.first_queue),
                queue_last_ms=stats(list(pipeline.samples["mailbox_queue_delay"])[-120:]),
                npu_callback_in_order=[marker for _, marker in sorted(pipeline.callback_order)] == list(pipeline.completed)
                if depth else None, native_mailbox_copy_ms=pub["native_copy_ms"],
                latency_ms={stage: stats(values) for stage, values in pipeline.samples.items()},
                python_request_slot_bytes=sum(slot.buffers.memory_bytes()["retained_workspace_including_tensors"]
                                              + mailbox.bytes for slot in slots),
                shared_mailbox_bytes=HEADER.size + mailbox.bytes,
            )
            result["verification"] = pipeline.validate_references(guard, stop) if pipeline.completed else []
            if presenter:
                result["presentation"] = presenter.summarize(pipeline.completed, pipeline.finished, interval, allow_empty=stopped)
                if args.sample_image and result["presentation"]["submitted"]:
                    native_present = json.loads(presenter.path.read_text(encoding="utf-8"))
                    marker = native_present["snapshot_marker"]
                    if native_present.get("snapshot_gpu_readback_equal") is not True:
                        raise RuntimeError("Presenter did not verify the controlled GPU back buffer sample.")
                    result["sample_image"] = verify_output_sample(directory, marker, result["verification"], width, height)
            result["frame_counts"] = {
                **{key: pub.get(key) for key in ("received", "rejected_before_readback", "read_back", "converted", "published")},
                "accepted_for_inference": pipeline.admitted if depth else None,
                "processed": pipeline.processed if depth else None,
                "submitted_for_presentation": result["presentation"]["submitted"] if presenter else None,
            }
        else:
            result["latency_ms"] = native["latency_ms"]
        if general:
            result["processing_fps"] = result["unique_output_ready_fps"]
            result["dxgi_submissions_per_second"] = result["presentation"]["unique_submission_fps"]
        result["status"] = native["status"] if stopped else "completed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-exe", required=True, type=Path)
    parser.add_argument("--mode", choices=("capture", "bridge", "npu"), default="npu")
    parser.add_argument("--queue-depth", choices=(1, 2), default=1, type=int)
    parser.add_argument("--adaptive", action="store_true", help="Adapt admissions within two NPU slots and a 60 FPS or lower ceiling.")
    parser.add_argument("--early-admission", action="store_true", help="Request readback only when ready for input.")
    parser.add_argument("--direct-bgr", action="store_true", help="Use the BGR24-v1 mailbox with a matching capture build.")
    parser.add_argument("--fps", choices=(30, 60), type=int)
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--processing-cap", type=int, choices=(0, 30, 45), default=0,
                        help="Maximum NPU admissions/s (0 for uncapped). Thermal limits always apply.")
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    parser.add_argument("--presenter-exe", type=Path, help="Enable the native DXGI output window.")
    parser.add_argument("--sample-image", action="store_true", help="Save one submitted controlled output image.")
    parser.add_argument("--simulate-present-stall", action="store_true",
                        help="Pause native mailbox consumption briefly without blocking the device.")
    selected = parser.add_mutually_exclusive_group()
    selected.add_argument("--select-window", action="store_true", help="Choose a visible window from a local list.")
    selected.add_argument("--window-handle", type=lambda value: int(value, 0), help="Explicit HWND for a known source.")
    parser.add_argument("--size", metavar="WIDTHxHEIGHT", help="Require this exact WGC content size.")
    parser.add_argument("--continuous", action="store_true")
    parser.add_argument("--borderless", action="store_true")
    args = parser.parse_args()
    if args.adaptive and (args.mode != "npu" or args.queue_depth != 2):
        parser.error("--adaptive requires NPU mode and --queue-depth 2.")
    if args.direct_bgr and args.mode == "capture":
        parser.error("Direct BGR requires a live mailbox.")
    if args.early_admission and args.mode != "npu":
        parser.error("Early admission requires NPU mode.")
    if args.processing_cap and args.mode != "npu":
        parser.error("Processing caps require NPU mode.")
    general = args.select_window or args.window_handle is not None
    if general and (not args.presenter_exe or args.mode != "npu" or args.fps is not None):
        parser.error("External windows require the NPU presenter and use their own source pacing.")
    if not general and (args.fps is None or args.size is not None):
        parser.error("Fixture mode requires --fps. --size applies only to external capture.")
    if args.window_handle is not None and not 0 < args.window_handle < 2 ** (ct.sizeof(wt.HWND) * 8):
        parser.error("The HWND value is outside the valid pointer range.")
    if args.size is not None:
        try:
            width, height = (int(part) for part in args.size.lower().split("x"))
            args.size = checked_size((width, height))
        except ValueError as error:
            parser.error(f"Invalid --size: {error}")
    if (args.continuous or args.borderless) and not general:
        parser.error("Continuous and borderless options require a selected window.")
    if args.continuous and (args.seconds is not None or args.sample_image or args.simulate_present_stall):
        parser.error("Continuous mode excludes benchmark options.")
    if args.seconds is None:
        args.seconds = 8 if general else 3
    if not 2 <= args.seconds <= (60 if general else 6):
        parser.error("Use 2-60 seconds for external capture or 2–6 for the fixture.")
    if args.continuous:
        args.seconds = 0
    if not args.capture_exe.is_file():
        parser.error("Capture executable does not exist.")
    if args.presenter_exe and (args.mode != "npu" or not args.presenter_exe.is_file()):
        parser.error("Presentation requires NPU mode and an existing native presenter executable.")
    if (args.sample_image or args.simulate_present_stall) and not args.presenter_exe:
        parser.error("The output sample and stall simulation require --presenter-exe.")
    now = datetime.now(UTC)
    prefix = "external_window" if general else "live_presentation" if args.presenter_exe else "live_upscaling"
    directory = args.output_dir / f"{prefix}_{now:%Y%m%dT%H%M%S.%fZ}_{uuid4().hex[:6]}"
    directory.mkdir(parents=True, exist_ok=False)
    stop = Event()
    previous = signal.signal(signal.SIGINT, lambda *_: stop.set())
    result = {"started_at_utc": now.isoformat(), "status": "failed", "mode": args.mode, "source_fps": args.fps,
              "source_kind": "selected_window" if general else "controlled_fixture",
              "queue_depth": args.queue_depth if args.mode == "npu" else None,
              "continuous": args.continuous, "borderless": args.borderless,
              "processing_cap": args.processing_cap, "postprocessing": "lut_merge_add" if args.mode == "npu" else None,
              "statistics_scope": {"counts_and_rates": "session", "latest_per_stage": HISTORY,
                                   "latest_python_resource_samples": 1024, "latest_native_resource_samples": 128,
                                   "queue_edge_samples": 120},
              "seconds": args.seconds, "python": platform.python_version(), "openvino": ov.__version__,
              "opencv": cv2.__version__, "presentation_enabled": bool(args.presenter_exe)}
    code = 0
    try:
        execute(args, directory, stop, result)
        if result["status"] == "source_resized":
            code = 5
            print(f"Source resized to {result['changed_source_wh']}. Select the window again to recompile.", file=sys.stderr)
        elif result["status"] == "source_unavailable":
            print("Source unavailable. Restore it and reselect to resume.")
            code = 7
        elif result["status"] == "source_closed":
            print("Selected source window closed.")
    except OutputClosed:
        result["status"] = "interrupted"
        result["stop_reason"] = "output_window_closed"
        code = 130
    except KeyboardInterrupt:
        result["status"] = "interrupted"
        result["stop_reason"] = "user_interrupted"
        code = 130
    except (OSError, ValueError, RuntimeError, cv2.error, subprocess.TimeoutExpired) as error:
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
