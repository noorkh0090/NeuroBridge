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
from contextlib import ExitStack, nullcontext
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter_ns, sleep
from uuid import uuid4

import cv2
import numpy as np
import openvino as ov

from windows_telemetry import GPU, NPU, TEMP, bind, engine_prefix
import window_selection
from thermal_guard import Guard, passive_gate
from adaptive import Adaptive, wait_timeout
from latency_report import FIELDS, breakdown, stats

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
        self.deduplicate = False
        self.previous_source = None
        self.grants = rolling()
        self.duplicates = 0
        self.max_pending_ns = MAX_PENDING_NS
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
            if wanted and self.deduplicate:
                self.grants.append(perf_counter_ns())

    def read(self, destination):
        self.read_block = "input_mutex"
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
                self.read_block = "no_input"
                self.request_frame(True)
                return None
            self.request_frame(False)
            now = perf_counter_ns()
            dequeue_ns = round(dequeue * 1e9)
            valid_paint = paint == 0 if self.general else 0 < paint <= dequeue
            if not valid_paint or not 0 < dequeue <= copied <= now / 1e9:
                raise RuntimeError("Native frame timestamps are inconsistent with the consumer clock.")
            stale = now - dequeue_ns > self.max_pending_ns or now >= round(deadline * 1e9)
            transfer = 0
            if not stale:
                started = perf_counter_ns()
                # Compare with the last admitted source even when alternating slots.
                # Compare under the existing mutex before copying or requesting inference.
                if self.deduplicate and self.previous_source is not None and same_pixels(self.rgb, self.previous_source):
                    self.duplicates += 1
                    struct.pack_into("<Q", self.mapping, 8, sequence)
                    self.read_block = "duplicate"
                    return None
                copy_pixels(self.rgb, destination, self.direct_bgr)
                if self.deduplicate:
                    self.previous_source = destination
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


_memcmp = ct.CDLL("msvcrt").memcmp
_memcmp.argtypes = (ct.c_void_p, ct.c_void_p, ct.c_size_t)
_memcmp.restype = ct.c_int


def same_pixels(a, b):
    if a.shape != b.shape or a.dtype != b.dtype or not (a.flags.c_contiguous and b.flags.c_contiguous):
        raise ValueError("Expected matching packed frames.")
    return _memcmp(a.ctypes.data, b.ctypes.data, a.nbytes) == 0


class Presenter:
    """One output mailbox and a separately stoppable native DXGI process."""

    HEADER = struct.Struct("<QQQddddd")

    def __init__(self, stack, args, directory, guard, stop, size=(WIDTH, HEIGHT), general=False):
        width, height = size
        self.name = f"Local\\NeuroBridgeOutput-{uuid4().hex}"
        if not getattr(args, "detail", False):
            width, height = width * 2, height * 2
        self.path = directory / "presentation.json"
        self.mapping = stack.enter_context(mmap.mmap(-1, self.HEADER.size + height * width * 3,
                                                     tagname=self.name + ".out-pixels"))
        self.lock = Mailbox.handle(stack, create_mutex(None, False, self.name + ".out-lock"))
        self.ready = Mailbox.handle(stack, create_event(None, False, False, self.name + ".out-ready"))
        self.stop = Mailbox.handle(stack, create_event(None, True, False, self.name + ".out-stop"))
        started = Mailbox.handle(stack, create_event(None, True, False, self.name + ".out-started"))
        self.frame = np.ndarray((height, width, 3), np.uint8, buffer=self.mapping, offset=self.HEADER.size)
        stack.callback(delattr, self, "frame")
        self.published = self.replaced = self.busy = 0
        self.copies = rolling()
        self.attempts = rolling()
        command = [str(args.presenter_exe.resolve()), self.name, str(self.path.resolve()),
                   str(int(args.sample_image)), str(int(args.simulate_present_stall))]
        if general:
            command += [str(width), str(height)]
            if args.borderless:
                command.append("borderless")
                if getattr(args, "game_mode", False):
                    command.append(str(args.window_handle))
        self.process = subprocess.Popen(command,
                                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        stack.callback(self.close)
        deadline = perf_counter_ns() + 5_000_000_000
        while True:
            self.check()
            if guard:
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
        self.block = "presenter_mutex"
        status = wait_one(self.lock, 0)
        if status == 258:
            return False
        if status == 128:
            release_mutex(self.lock)
        if status != 0:
            raise RuntimeError("Output mailbox mutex was lost.")
        try:
            sequence, acknowledged = struct.unpack_from("<QQ", self.mapping)
            self.block = "unacknowledged"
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
        self.native = native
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
    if not (16 <= width <= 1920 and 16 <= height <= 1080 and (width * height <= image.MAX_PIXELS or size == (1600, 900))):
        raise ValueError("Source dimensions exceed the static workspace (16x16 minimum, 1920x1080 and 1,048,576 pixels maximum except 1600x900).")
    if requested is not None and requested != size:
        raise ValueError(f"Selected client size is {width}x{height}; the requested static size must match.")
    return width, height


NORMALIZED_LUMA = np.arange(256, dtype=np.float32) / np.float32(255)


def load_fused_kernel():
    # NumPy already detected OS-enabled SIMD. Never probe by calling the AVX2 DLL.
    features = getattr(getattr(getattr(np, "_core", None), "_multiarray_umath", None), "__cpu_features__", {})
    if not all(features.get(key) for key in ("AVX2", "FMA3")):
        raise RuntimeError("--fused-color requires verified AVX2 and FMA3 support.")
    path = Path(__file__).resolve().parents[1] / "build/Release/fused_color_test.dll"
    try:
        kernel = ct.CDLL(str(path)).reconstruct
    except (OSError, AttributeError) as error:
        raise RuntimeError("Build the Release fused_color_test target in build/ before using --fused-color.") from error
    kernel.argtypes = [ct.c_void_p]*5 + [ct.c_int]
    return kernel


GAME_SIZES = ((1024, 576), (1280, 720), (1360, 768), (1366, 768), (1600, 900), (1920, 1080))
FUSED_SIZES = ((640, 360), (960, 540), (1280, 720), (1600, 900))
TAIL = 16


class Detail:
    """Use the trained x2 network as a bounded detail filter at source resolution."""
    def __init__(self, low):
        h, w = low.shape[:2]
        self.low = low
        self.size = (2*w, 2*h)
        self.image = np.empty((2*h, 2*w, 3), np.uint8)
        self.input_tensor = ov.Tensor(ov.Type.f32, (1, 1, h, w))
        self.output_tensor = ov.Tensor(ov.Type.f32, (1, 1, 2*h, 2*w))
        self.low_float = np.empty(low.shape, np.float32)
        self.base = np.empty((2*h, 2*w), np.float32)
        self.codes = np.empty(self.base.shape, np.uint8)
        self.pixels = np.empty_like(self.image)

    def memory_bytes(self):
        arrays = (self.low, self.low_float, self.base, self.codes, self.pixels,
                  self.input_tensor.data, self.output_tensor.data)
        return dict(retained_workspace_including_tensors=sum(a.nbytes for a in arrays),
                    input_image=self.image.nbytes)

    def preprocess(self):
        cv2.resize(self.image, self.low.shape[1::-1], dst=self.low, interpolation=cv2.INTER_AREA)
        np.copyto(self.low_float, self.low)
        cv2.transform(self.low_float, image.BGR_TO_YCBCR[:1], dst=self.input_tensor.data[0, 0])

    def postprocess(self):
        cv2.resize(self.input_tensor.data[0, 0], self.size, dst=self.base, interpolation=cv2.INTER_LINEAR)
        # Studio-range Y to full-range delta, quarter gain, at most six BGR codes.
        cv2.subtract(self.output_tensor.data[0, 0], self.base, dst=self.base)
        np.multiply(self.base, np.float32(255*255/(219*4)), out=self.base)
        np.rint(self.base, out=self.base)
        cv2.add(self.base, 128., dst=self.codes, dtype=cv2.CV_8U)
        np.clip(self.codes, 122, 134, out=self.codes)
        cv2.cvtColor(self.codes, cv2.COLOR_GRAY2BGR, dst=self.pixels)
        cv2.addWeighted(self.image, 1., self.pixels, 1., -128., dst=self.pixels)


def detail_reference(source, prediction):
    h, w = source.shape[:2]
    small = cv2.resize(source, (w//2, h//2), interpolation=cv2.INTER_AREA)
    y = cv2.transform(small.astype(np.float32), image.BGR_TO_YCBCR[:1])
    base = cv2.resize(y, (w, h), interpolation=cv2.INTER_LINEAR)
    delta = np.rint((prediction - base) * np.float32(255*255/(219*4)))
    return np.clip(source.astype(np.int16) + np.clip(delta, -6, 6)[:, :, None], 0, 255).astype(np.uint8)


class Fused:
    preprocess = image.OptimizedBuffers.preprocess

    def __init__(self, frame):
        h, w, channels = frame.shape
        if (w, h) not in FUSED_SIZES or channels != 3 or frame.dtype != np.uint8 or not frame.flags.c_contiguous:
            raise ValueError("Expected packed BGR8 at a production size")
        self.kernel = load_fused_kernel()
        self.image = frame
        self.size = (2*w, 2*h)
        self.input_tensor = ov.Tensor(ov.Type.f32, (1, 1, h, w))
        self.output_tensor = ov.Tensor(ov.Type.f32, (1, 1, 2*h, 2*w))
        self.bgr_float = np.empty(frame.shape, np.float32)
        self.low_ycc = np.empty_like(self.bgr_float)
        self.low_chroma = self.bgr_float.ravel()[:2*w*h].reshape(h, w, 2)
        self.high_chroma = np.empty((2*h, 2*w, 2), np.float32)
        self.pixels = np.empty((2*h, 2*w, 3), np.uint8)
        self.y = self.output_tensor.data[0, 0]
        self.planes = (self.y, self.high_chroma, NORMALIZED_LUMA, image.YCBCR_TO_BGR, self.pixels)
        if not all(a.flags.c_contiguous and a.flags.aligned for a in self.planes):
            raise RuntimeError("Fused color requires contiguous, naturally aligned planes.")
        self.args = [a.ctypes.data for a in self.planes] + [self.y.size - TAIL]
        # Preserve OpenCV's scalar tail using disjoint, expired low-resolution scratch.
        scratch = self.low_ycc.reshape(-1, 3)
        self.tail_input = self.y[-1:, -TAIL:]
        self.codes = scratch[:TAIL, :].view(np.uint8).reshape(-1)[:TAIL].reshape(1, TAIL)
        self.norm = scratch[TAIL:2*TAIL].reshape(-1)[:TAIL].reshape(1, TAIL)
        self.channels = [self.norm, self.high_chroma[-1:, -TAIL:]]
        self.ycc = scratch[2*TAIL:3*TAIL].reshape(1, TAIL, 3)
        self.bgr = scratch[3*TAIL:4*TAIL].reshape(1, TAIL, 3)
        self.dst = self.pixels[-1:, -TAIL:]

    def memory_bytes(self):
        arrays = (self.input_tensor.data, self.y, self.bgr_float, self.low_ycc, self.high_chroma, self.pixels)
        return dict(retained_workspace_including_tensors=sum(a.nbytes for a in arrays),
                    input_image=self.image.nbytes, explicit_resize_output_temporary_per_frame=0)

    def postprocess(self):
        cv2.resize(self.low_chroma, self.size, dst=self.high_chroma, interpolation=cv2.INTER_CUBIC)
        if not self.kernel(*self.args):
            raise RuntimeError("Unsupported rounding mode or vector length")
        cv2.multiply(self.tail_input, 255., dst=self.codes, dtype=cv2.CV_8U)
        cv2.LUT(self.codes, self.planes[2], dst=self.norm)
        cv2.merge(self.channels, dst=self.ycc)
        cv2.transform(self.ycc, self.planes[3], dst=self.bgr)
        cv2.add(self.bgr, (0., 0., 0., 0.), dst=self.dst, dtype=cv2.CV_8U)


def live_postprocess(b):
    """Reuse the exact float32 normalization for all 256 rounded luma codes."""
    if isinstance(b, (Fused, Detail)):
        return b.postprocess()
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
        self.acknowledged_outputs = 0
        self.last_admission = None
        self.phase = self.overlap = False
        self.released = rolling()
        self.retried = False
        self.waits = self.pending_wait = None
        self.presenter = presenter
        self.sink = None if slots else np.empty((height, width, 3), dtype=np.uint8)
        self.accepted = rolling()
        self.admitted = self.finished = self.in_window = 0
        self.processed = 0
        self.completed = rolling()
        self.first_queue = deque(maxlen=120)
        self.callback_order = rolling()
        self.trace = np.empty((HISTORY, len(FIELDS)), dtype=np.int64) if depth else None
        self.stale = 0
        self.samples = {key: rolling() for key in ("capture_paint_to_dequeue", "mailbox_queue_delay",
                                            "host_reformat_copy", "dequeue_to_admission", "preprocessing",
                                            "inference", "ordered_retirement_wait", "postprocessing",
                                            "capture_to_output_ready", "frame_age_at_output_ready")}
        scale = 1 if slots and isinstance(slots[0].buffers, Detail) else 2
        self.references = [
            (np.empty((height, width, 3), np.uint8), np.empty((height*scale, width*scale, 3), np.uint8))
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
        if self.phase or not cap or self.last_admission is None:
            return 0
        remaining = self.last_admission + (10**9 + cap - 1) // cap - perf_counter_ns()
        return max(0, min(10, (remaining + 999_999) // 1_000_000))

    def accept(self, cap=0, check=lambda: None):
        self.presenter_available = None
        if self.depth and (not self.free or self.scheduler and len(self.active) >= self.scheduler.depth):
            self.reason = "depth" if self.free else "full"
            return False
        if cap and self.delay_ms(cap):
            self.reason = "pacing"
            return False
        if (cap or self.overlap) and self.presenter:
            self.presenter_available = self.presenter.available()
        blocked = self.presenter_available is False
        if self.scheduler:
            if self.presenter and not blocked:
                self.acknowledged_outputs = self.presenter.published - self.presenter.replaced
            self.scheduler.check(perf_counter_ns(), blocked,
                                 self.acknowledged_outputs if self.presenter else self.finished)
            if len(self.active) >= self.scheduler.depth:
                self.reason = "depth"
                return False
            if self.delay_ms(self.scheduler.cap):
                # A newly lowered adaptive cap can still be pending after the old deadline.
                self.reason = self.presenter.block if blocked else "adaptive_pacing"
                return False
        if blocked:
            self.reason = self.presenter.block
            return False
        slot = self.free[0] if self.depth else None
        frame = self.mailbox.read(slot.buffers.image if slot else self.sink)
        if frame is None:
            self.reason = getattr(self.mailbox, "read_block", "no_input")
            if self.reason == "duplicate":
                # Charge the readback to this cap interval, without counting an inference.
                self.last_admission = perf_counter_ns()
                return True
            return False
        marker, paint, dequeue, copied, deadline, acquired, transfer, stale = frame
        self.last_marker = marker
        if stale or (self.scheduler and not self.scheduler.frame(marker, dequeue, perf_counter_ns())):
            self.reason = "stale"
            self.stale += 1
            return True
        if self.accepted and marker <= self.accepted[-1]:
            raise RuntimeError("Mailbox accepted a duplicate or reversed source marker.")
        self.reason = "accepted"
        self.accepted.append(marker)
        self.last_admission = acquired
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
        prepared = perf_counter_ns()
        self.record("preprocessing", prepared - start)
        check()
        offline.submit(slot)
        returned = perf_counter_ns()
        self.active.append((self.free.popleft(), marker, paint, dequeue, deadline, acquired,
                            copied, start, prepared, returned, len(self.active) + 1))
        return True

    def admission_step(self, cap, check, early, recheck):
        handled = self.accept(cap, check)
        if self.pending_wait is not None:
            self.pending_wait.update(next_result=self.reason, admitted=self.reason == "accepted",
                                     next_marker=self.last_marker if handled else None)
            self.pending_wait = None
        if handled:
            self.retried = False
            return
        if early and (not self.free or self.delay_ms(cap) or
                      self.scheduler and len(self.active) >= self.scheduler.depth):
            self.mailbox.request_frame(False)
        delay = self.delay_ms(cap)
        pacing = self.reason == "pacing"
        if self.reason == "adaptive_pacing":
            cap = min(cap, self.scheduler.cap) if cap else self.scheduler.cap
            pacing = self.delay_ms(cap) == 0
        timeout = wait_timeout(pacing, delay, recheck, self.retried)
        # The presenter acknowledges under its mutex without signaling the input event.
        if self.phase and self.presenter_available is False:
            timeout = 1
        self.retried = timeout is None
        if self.waits is not None:
            start = perf_counter_ns()
        if timeout is not None:
            code = wait_one(self.mailbox.ready, timeout)
            if code == 0xFFFFFFFF:
                raise ct.WinError(ct.get_last_error())
        if self.waits is not None:
            elapsed = perf_counter_ns() - start if timeout else 0
            slack = (self.last_admission + (10**9 + cap - 1) // cap - start
                     if cap and self.last_admission is not None else None)
            self.pending_wait = dict(ns=start, reason="expired" if pacing and not delay else self.reason,
                                     timeout_ms=timeout, elapsed_ns=elapsed, cap=cap, slack_ns=slack,
                                     free=len(self.free), presenter_available=self.presenter_available,
                                     last_id=self.accepted[-1] if self.accepted else None,
                                     wake="recheck" if timeout is None else "event" if code == 0 else "timeout",
                                     next_result="loop_exit", admitted=None, next_marker=None)
            self.waits.append(self.pending_wait)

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
            (slot, marker, paint, dequeue, deadline, acquired,
             copied, pre, prepared, returned, occupied) = self.active.popleft()
            inference_done = wait_request(slot, INFERENCE_TIMEOUT_NS, check)
            if self.overlap and not drain:
                # One capture grant into independent input IPC. Slot remains owned
                # until postprocessing, publication and verification snapshots finish.
                self.mailbox.request_frame(True)
            self.processed += 1
            self.callback_order.append((inference_done, marker))
            start = perf_counter_ns()
            live_postprocess(slot.buffers)
            ready = perf_counter_ns()
            self.trace[self.finished % HISTORY] = (marker, dequeue, copied, acquired, pre, prepared,
                                                  slot.submitted_ns, returned, inference_done, start, ready, occupied)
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
            if self.phase:
                self.released.append((marker, perf_counter_ns()))

    def retained_trace(self):
        if self.finished <= HISTORY:
            return self.trace[:self.finished].tolist()
        split = self.finished % HISTORY
        return self.trace[split:].tolist() + self.trace[:split].tolist()

    def validate_references(self, guard, stop):
        if not self.slots:
            return []
        if not self.reference_ids:
            raise RuntimeError("No reference frames were retained.")
        slot = self.slots[0]
        # The candidate must never serve as its own correctness oracle.
        reference = (image.OptimizedBuffers(slot.buffers.image)
                     if isinstance(slot.buffers, Fused) else slot.buffers)
        verified = []
        for marker, (source, live) in zip(self.reference_ids, self.references):
            guard.read()
            guard.check()
            if stop.is_set():
                raise KeyboardInterrupt
            np.copyto(slot.buffers.image, source)
            # Reproduce the synchronous optimized color/inference sequence from experiment 06.
            slot.buffers.preprocess()
            guard.check()
            offline.submit(slot)
            wait_request(slot, STARTUP_TIMEOUT_NS, guard.check)
            image.validate_luma(slot.buffers.output_tensor.data)
            if reference is not slot.buffers:
                reference.preprocess()
                np.copyto(reference.output_tensor.data, slot.buffers.output_tensor.data)
            if isinstance(reference, Detail):
                reference.pixels[:] = detail_reference(source, reference.output_tensor.data[0, 0])
            else:
                reference.postprocess()
            guard.read()
            guard.check()
            if not np.array_equal(live, reference.pixels):
                raise RuntimeError(f"Live and sequential ESPCN output differ at source marker {marker}.")
            verified.append({"source_marker": marker, "output_resolution_wh": list(slot.buffers.size),
                             "bgr_sha256": hashlib.sha256(live).hexdigest(), "max_abs_pixel_difference": 0})
        return verified


def allocate_live(width, height, depth, fused):
    return offline.allocate(width, height, depth, True, Fused if fused else image.OptimizedBuffers)


def execute(args, directory, stop, result):
    depth = args.queue_depth if args.mode == "npu" else 0
    general = args.select_window or args.window_handle is not None or args.window_title is not None
    target = None
    if general:
        if args.window_title:
            target = window_selection.titled_window(args.window_title)
            args.window_handle = target[0]
        elif args.select_window:
            saved_handler = signal.signal(signal.SIGINT, signal.default_int_handler)
            try:
                target = window_selection.choose_window()
            finally:
                signal.signal(signal.SIGINT, saved_handler)
        else:
            target = args.window_handle, window_selection.identity(args.window_handle)
            if args.selected_owner is not None and target[1] != args.selected_owner:
                raise ValueError("Window owner changed. Refresh the list.")
        actual = window_selection.source_size(args.capture_exe, *target)
        if args.spatial:
            if actual != args.size or actual not in GAME_SIZES:
                raise ValueError("Spatial client size changed or unsupported.")
            width, height = actual
        else:
            width, height = checked_size(actual, args.size)
        if args.detail:
            print("NPU detail: 1280x720 source, 640x360 inference, 1280x720 residual blend, DXGI stretch.")
        elif depth:
            print(f"Selected {width}x{height} client -> {2*width}x{2*height}. Validating static ESPCN on NPU.", flush=True)
    else:
        width, height = WIDTH, HEIGHT
    result.update(resolution_wh=[width, height], output_resolution_wh=[width * 2, height * 2] if depth else None)
    if args.detail:
        result.update(inference_wh=[640, 360], output_resolution_wh=[width, height])
    if args.fused_color:
        if (width, height) not in FUSED_SIZES:
            raise ValueError("--fused-color requires a supported game resolution.")
        load_fused_kernel()
    result["clock_verification"] = verify_clock()
    with ExitStack() as stack:
        interactive = args.game_mode and args.continuous
        guard = None if interactive else stack.enter_context(Guard({}, sample_cpu=bool(depth or args.spatial)))

        def check():
            if guard:
                guard.check()
            if stop.is_set():
                raise KeyboardInterrupt

        if guard:
            def save_warning():
                if guard.failed.is_set() or result.get("status") == "thermal_stop":
                    result["thermal_screen"] = "excluded"
                elif guard.affected:
                    result["thermal_screen"] = "affected"
                if guard.failure_sample is not None:
                    result["thermal_failure_sample"] = guard.failure_sample

            stack.callback(save_warning)
            result["initial_safety_samples"] = []
            passive_gate(guard, result["initial_safety_samples"], stop)
        slots = []
        if depth:
            slots, meta, luids = (offline.allocate(640, 360, depth, True, Detail) if args.detail
                                  else allocate_live(width, height, depth, args.fused_color))
            stack.callback(settle_cancelled, slots, result)
            result.update(meta)
            if guard:
                guard.engine_prefixes[NPU] = engine_prefix(luids.get("NPU", ""))
            started = perf_counter_ns()
            for slot in slots:
                slot.buffers.image.fill(0)
                for _ in range(WARMUP):
                    if guard:
                        guard.read()
                    check()
                    if stop.is_set():
                        raise KeyboardInterrupt
                    slot.buffers.preprocess()
                    offline.submit(slot)
                    wait_request(slot, STARTUP_TIMEOUT_NS, check)
                    live_postprocess(slot.buffers)
                image.validate_luma(slot.buffers.output_tensor.data)
            result["warmup_ms"] = (perf_counter_ns() - started) / 1e6
        command = [str(args.capture_exe.resolve()), "--seconds", str(args.seconds),
                   "--output-dir", str(directory.resolve())]
        if args.phase_pacing:
            command += ["--phase-rate", str(args.processing_cap)]
        if args.spatial:
            command += ["--spatial-cap", str(args.processing_cap)]
        if args.game_mode:
            command.append("--exit-hotkey")
            if interactive:
                command.append("--interactive-window")
            print("Ctrl+Alt+F10 exits after capture starts. Ctrl+C interrupts.", flush=True)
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
            mailbox.deduplicate = args.detail
            if args.fresh_input:
                mailbox.max_pending_ns = 20_000_000
            result["input_age_limit_ms"] = mailbox.max_pending_ns / 1e6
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
        if guard and presenter:
            guard.presenter_pid = presenter.process.pid
        pipeline = Pipeline(slots, mailbox, depth, presenter, (width, height)) if mailbox else None
        if pipeline:
            pipeline.phase = args.phase_pacing
            pipeline.overlap = args.overlap_demand
        result["recheck_expired_deadline"] = args.recheck_expired_deadline
        if args.wait_diagnostics and pipeline:
            pipeline.waits = deque(maxlen=2048)
        if args.adaptive:
            pipeline.scheduler = Adaptive(args.processing_cap or 60)
        if pipeline:
            stack.callback(pipeline.stop_notifications)
        before = guard.read() if guard else None
        check()
        start = perf_counter_ns()
        end = start
        def save_partial():
            if args.detail and mailbox:
                result["duplicate_frames"] = mailbox.duplicates
                result["demand_ns"] = list(mailbox.grants)
                result["slot_release_ns"] = list(pipeline.released)
                if "frame_trace_ns" not in result:
                    result.update(frame_trace_fields=FIELDS, frame_trace_ns=pipeline.retained_trace())
            if pipeline and "completed" not in result:
                result["partial_pipeline"] = dict(accepted=pipeline.admitted, completed=pipeline.finished,
                    expired=pipeline.stale, latency_ms={k: stats(v) for k,v in pipeline.samples.items()})
            if window and "python_resource_usage" not in result:
                result["partial_resource_samples"] = list(window.samples)
        process = None
        with (guard.capture() if guard else nullcontext()) as window:
            stack.callback(save_partial)
            if window:
                window.samples = deque(maxlen=1024)
                window.begin(start, 2**63 - 1)
            try:
                process = subprocess.Popen(command)
                while process.poll() is None:
                    check()
                    if window and window.error is not None:
                        raise RuntimeError("Thermal safety sampling failed.") from window.error
                    if stop.is_set():
                        raise KeyboardInterrupt
                    if presenter:
                        presenter.check()
                    if pipeline:
                        pipeline.retire(check=check)
                        check()
                        cap = pipeline.scheduler.cap if pipeline.scheduler else args.processing_cap
                        pipeline.admission_step(cap, check, early, args.recheck_expired_deadline)
                    else:
                        sleep(0.05)
                if process.returncode != 0 and not (general and process.returncode in (5, 6, 7)):
                    result["status"] = {4: "thermal_stop", 130: "interrupted"}.get(
                        process.returncode, "capture_failed")
                    raise RuntimeError(f"Capture tool exited with status {process.returncode}.")
                if pipeline:
                    check()
                    if stop.is_set():
                        raise KeyboardInterrupt
                    pipeline.retire(drain=True, check=check)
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
                if window:
                    window.deadline_ns = end if end > start else perf_counter_ns()
                if pipeline and pipeline.waits is not None:
                    result["admission_waits"] = list(pipeline.waits)
                if pipeline and pipeline.scheduler:
                    result["adaptive"] = pipeline.scheduler.report()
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
        stopped = general and native["status"] in ("source_resized", "source_closed", "source_unavailable", "manual_exit")
        check()
        begin_s = native["measurement_start_qpc_seconds"]
        end_s = begin_s + native["measurement_elapsed_s"]
        resources = {}
        if guard:
            after = guard.read()
            guard.check()
            resources = window.summarize()
            result["thermal_screen"] = guard.screen(
                s for s in window.samples if begin_s <= s["monotonic_ns"] / 1e9 < end_s)
            if native.get("thermal_affected") is True:
                result["thermal_screen"] = "affected"
            elif "thermal_affected" not in native:
                result["thermal_screen"] = "insufficient_coverage"
            resources["samples"] = list(window.samples)
            if depth:
                polls = {row["values"]["hwinfo_poll_unix_s"]: row["values"] for row in window.samples
                         if "hwinfo_poll_unix_s" in row["values"]}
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
            pending = pub["published"] - pipeline.admitted - pipeline.stale - mailbox.duplicates - pub["replaced"]
            if pending not in (0, 1) or pipeline.admitted != pipeline.finished or pipeline.accepted != pipeline.completed:
                raise RuntimeError("Frame ownership accounting did not balance.")
            result.update(
                accepted=pipeline.admitted, processed=pipeline.processed,
                completed=pipeline.finished, completed_in_window=pipeline.in_window,
                unique_output_ready_fps=pipeline.in_window / interval if interval else None,
                dropped_before_accept=rejected + pub["replaced"] + pub["writer_busy_drops"] + pending + pipeline.stale + mailbox.duplicates,
                drop_breakdown={"before_readback": rejected, "overwritten": pub["replaced"], "writer_busy": pub["writer_busy_drops"],
                                "expired": pipeline.stale, "duplicate": mailbox.duplicates, "pending_at_shutdown": pending},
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
            result["verification"] = pipeline.validate_references(guard, stop) if guard and pipeline.completed else []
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
        if general and depth:
            result["processing_fps"] = result["unique_output_ready_fps"]
            result["dxgi_submissions_per_second"] = result["presentation"]["unique_submission_fps"]
        if depth:
            result["frame_trace_fields"] = FIELDS
            result["frame_trace_ns"] = pipeline.retained_trace()
            result["latency_breakdown"] = breakdown(result, native, presenter.native if presenter else {})
        result["status"] = native["status"] if stopped else "completed"


def session_stats(result):
    if "session" in result:
        return " | ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v if v is not None else 'n/a'}"
                          for k, v in result["session"].items() if k.endswith(("_fps","_mean_ms","_percent","_drops")))
    stages = result.get("latency_breakdown", {}).get("stage_ms", {})
    resources = result.get("python_resource_usage", {}).get("summary", {})
    metrics = {
        "Captured/s": result.get("capture_sequence_fps"),
        "Processed/s": result.get("processing_fps"),
        "Submissions/s": result.get("dxgi_submissions_per_second"),
        "NPU request ms": (stages.get("inference") or {}).get("mean"),
        "Software age ms": (stages.get("dequeue_to_present_return") or {}).get("mean"),
        "Input drops": result.get("dropped_before_accept"),
        "Output drops": result.get("presentation", {}).get("dropped"),
        "System CPU %": resources.get("system_cpu_utilization_percent", {}).get("mean"),
    }
    return " | ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v if v is not None else 'n/a'}"
                      for k, v in metrics.items())


def main(argv=None, *, selected_owner=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-exe", type=Path)
    parser.add_argument("--mode", choices=("capture", "bridge", "npu"), default="npu")
    parser.add_argument("--queue-depth", choices=(1, 2), default=1, type=int)
    parser.add_argument("--wait-diagnostics", action="store_true", help="Retain latest 2048 admission waits.")
    parser.add_argument("--recheck-expired-deadline", action="store_true", help="Retry once on pacing expiry.")
    parser.add_argument("--adaptive", action="store_true", help="Adapt admissions within two NPU slots and a 60 FPS or lower ceiling.")
    parser.add_argument("--early-admission", action="store_true", help="Request readback only when ready for input.")
    parser.add_argument("--fused-color", action="store_true", help="Experimental AVX2/FMA3 BGR reconstruction.")
    parser.add_argument("--direct-bgr", action="store_true", help="Use the BGR24-v1 mailbox with a matching capture build.")
    parser.add_argument("--fps", choices=(30, 60), type=int)
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--processing-cap", type=int, choices=(0, 30, 45, 60), default=None,
                        help="Maximum NPU admissions/s (0 for uncapped). Thermal limits always apply.")
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    parser.add_argument("--presenter-exe", type=Path, help="Enable the native DXGI output window.")
    parser.add_argument("--sample-image", action="store_true", help="Save one submitted controlled output image.")
    parser.add_argument("--simulate-present-stall", action="store_true",
                        help="Pause native mailbox consumption briefly without blocking the device.")
    selected = parser.add_mutually_exclusive_group()
    selected.add_argument("--list-windows", action="store_true", help="List visible titles without capturing.")
    selected.add_argument("--window-title", help="Exact title for borderless game mode, ignoring case.")
    selected.add_argument("--select-window", action="store_true", help="Choose a visible window from a local list.")
    selected.add_argument("--window-handle", type=lambda value: int(value, 0), help="Explicit HWND for a known source.")
    parser.add_argument("--fresh-input", action="store_true", help="Reject Detail inputs over 20 ms old before copying.")
    parser.add_argument("--overlap-demand", action="store_true", help="Pre-grant Detail capture after terminal confirmation.")
    parser.add_argument("--phase-pacing", action="store_true", help="Average cap at native dequeue. Explicit zero disables pacing.")
    parser.add_argument("--detail", action="store_true", help="Experimental 720p NPU detail plus DXGI stretch.")
    parser.add_argument("--spatial", action="store_true", help="External D3D11/DXGI scaling without inference.")
    parser.add_argument("--stats", action="store_true", help="Print a session summary on exit.")
    parser.add_argument("--output-resolution", help="Require the exact 2x game output.")
    parser.add_argument("--size", "--input-resolution", metavar="WIDTHxHEIGHT", help="Require this exact client size.")
    parser.add_argument("--continuous", action="store_true")
    parser.add_argument("--borderless", action="store_true")
    args = parser.parse_args(argv)
    args.selected_owner = selected_owner
    args.game_mode = args.window_title is not None or selected_owner is not None
    if selected_owner is not None and args.window_handle is None:
        parser.error("A selected owner requires a window handle.")
    if args.list_windows:
        try:
            for _, _, title in window_selection.visible_windows():
                print(title)
        except (OSError, RuntimeError) as error:
            parser.error(str(error))
        return 0
    if args.processing_cap is None:
        if args.detail or args.spatial:
            parser.error("Specify --processing-cap 30, 45, 60 or explicit 0 for uncapped research.")
        args.processing_cap = 0
    if args.fresh_input and not args.overlap_demand:
        parser.error("Fresh input requires overlap demand.")
    if args.overlap_demand and (args.adaptive or not (args.detail and args.phase_pacing)):
        parser.error("Overlap demand requires Detail and phase pacing.")
    if args.phase_pacing and not (args.detail or args.spatial):
        parser.error("Phase pacing requires Spatial or Detail.")
    if args.detail:
        if (not args.game_mode or args.mode != "npu" or args.size != "1280x720" or (args.queue_depth != 1 and not args.overlap_demand)
                or (not args.processing_cap and not args.overlap_demand) or args.output_resolution or args.spatial or args.fused_color):
            parser.error("Detail requires a 1280x720 game, Q1 or experimental overlap Q2, automatic display size and overlap for uncapped.")
        args.early_admission = args.direct_bgr = True
    if args.spatial:
        if (not args.game_mode or args.mode != "npu" or args.queue_depth != 1 or args.presenter_exe
                or args.output_resolution or args.fused_color or args.direct_bgr or args.early_admission
                or args.adaptive):
            parser.error("Spatial requires a selected game, Q1 and no inference options.")
        args.mode = "capture"
    if args.game_mode:
        if (args.window_title is not None and not args.window_title.strip()) or args.sample_image or args.simulate_present_stall:
            parser.error("Game mode requires a title and excludes fixture options.")
        release = Path(__file__).resolve().parents[1] / "build" / "Release"
        args.capture_exe = args.capture_exe or release / "native_window_capture.exe"
        if not args.spatial:
            args.presenter_exe = args.presenter_exe or release / "native_window_present.exe"
        args.borderless = True
        if args.seconds is None:
            args.continuous = True
        outputs = {f"{w}x{h}": f"{2*w}x{2*h}" for w, h in (GAME_SIZES if args.spatial else FUSED_SIZES)}
        if not args.size or args.size.lower() not in outputs:
            parser.error("Game input must be one of " + ", ".join(outputs))
        if args.output_resolution is not None and args.output_resolution.lower() != outputs[args.size.lower()]:
            parser.error("Game output must be exactly twice the selected input dimensions.")
    elif args.output_resolution is not None:
        parser.error("--output-resolution requires --window-title.")
    if not args.capture_exe:
        parser.error("--capture-exe is required outside game mode.")
    if args.adaptive and (args.mode != "npu" or args.queue_depth != 2):
        parser.error("--adaptive requires NPU mode and --queue-depth 2.")
    if args.fused_color and args.mode != "npu":
        parser.error("--fused-color requires NPU mode.")
    if args.direct_bgr and args.mode == "capture":
        parser.error("Direct BGR requires a live mailbox.")
    if args.early_admission and args.mode != "npu":
        parser.error("Early admission requires NPU mode.")
    if args.processing_cap and args.mode != "npu" and not args.spatial:
        parser.error("Processing caps require NPU mode.")
    general = args.select_window or args.window_handle is not None or args.window_title is not None
    if general and (args.fps is not None or (not args.spatial and (not args.presenter_exe or args.mode != "npu"))):
        parser.error("External windows require the NPU presenter and use their own source pacing.")
    if not general and (args.fps is None or args.size is not None):
        parser.error("Fixture mode requires --fps. --size applies only to external capture.")
    if args.window_handle is not None and not 0 < args.window_handle < 2 ** (ct.sizeof(wt.HWND) * 8):
        parser.error("The HWND value is outside the valid pointer range.")
    if args.size is not None:
        try:
            width, height = (int(part) for part in args.size.lower().split("x"))
            args.size = (width, height) if args.spatial else checked_size((width, height))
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
              "processing_cap": args.processing_cap, "postprocessing": "fused_color" if args.fused_color else "lut_merge_add" if args.mode == "npu" else None,
              "statistics_scope": {"counts_and_rates": "session", "latest_per_stage": HISTORY,
                                   "latest_python_resource_samples": 1024, "latest_native_resource_samples": 128,
                                   "queue_edge_samples": 120},
              "seconds": args.seconds, "python": platform.python_version(), "openvino": ov.__version__,
              "opencv": cv2.__version__, "presentation_enabled": bool(args.presenter_exe)}
    result["overlap_demand"] = args.overlap_demand
    result["pacing_policy"] = "uncapped" if not args.processing_cap else "phase" if args.phase_pacing else "strict"
    if args.spatial:
        result.update(mode="spatial", queue_depth=1, presentation_enabled=True, scaling="DXGI stretch")
    elif args.detail:
        result.update(scaling="npu_detail_dxgi", postprocessing="bounded_luma_residual")
    elif args.game_mode:
        print("Legacy research: fixed 2x ESPCN reconstruction, display capped at 1080p.")
        result["scaling"] = "legacy_espcn_x2"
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
        if str(error).startswith("Thermal "):
            result["status"] = "thermal_stop"
            result["thermal_screen"] = "excluded"
        code = {"thermal_stop": 4, "interrupted": 130}.get(result["status"], 1)
        print(f"Live capture failed: {error}", file=sys.stderr)
    finally:
        if code and "thermal_screen" in result:
            result["thermal_screen"] = "excluded"
        signal.signal(signal.SIGINT, previous)
        if general:
            from session_report import recover
            result["session"] = recover(directory, result)
            result["display_wh"] = result["session"]["display_wh"]
        with (directory / "metrics.json").open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")
    print(f"Live result: {directory / 'metrics.json'}", flush=True)
    if args.stats:
        print(session_stats(result))
    elif selected_owner is not None:
        print(f"{result['status']} | Processed {result.get('processed', 'n/a')} | "
              f"Submitted {result.get('presentation', {}).get('submitted', 'n/a')}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
