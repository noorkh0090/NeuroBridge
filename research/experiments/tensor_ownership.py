"""ESPCN ownership trials. No device access before passive preflight."""
import argparse
from collections import deque
from datetime import UTC, datetime
import hashlib
from importlib import import_module
import json
from pathlib import Path
import signal
import sys
from time import perf_counter_ns as clock, process_time, sleep

import cv2
import numpy as np
import openvino as ov

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))
live = import_module("08_live_upscaling")
image, offline = live.image, live.offline
H, W = 360, 640
SHAPES = ((1, 1, H, W), (1, 1, H * 2, W * 2))
COUNT = 96


def gate(guard, samples):
    guard.prime()
    for i in range(5):
        if i:
            sleep(1)
        row = guard.read()
        samples.append(row)
        guard.check()
        if row["safety_max_c"] > 75:
            raise RuntimeError("Passive thermal gate exceeded 75 C")
        if i >= 2 and all(s["safety_max_c"] <= 72 for s in samples[-3:]):
            if row["hwinfo_poll_unix_s"] > samples[-3]["hwinfo_poll_unix_s"]:
                return
    raise RuntimeError("Insufficient cooldown or missing fresh HWiNFO publication")


def workspace(tensors):
    # Mirror only the storage layout of OptimizedBuffers. Its constructor always
    # creates external tensors. Reuse its actual preprocessing for both arms.
    b = image.OptimizedBuffers.__new__(image.OptimizedBuffers)
    b.input_tensor, b.output_tensor = tensors
    b.image = np.empty((H, W, 3), np.uint8)
    b.size, b.output_shape = (2 * W, 2 * H), (2 * H, 2 * W, 3)
    b.bgr_float = np.empty(b.image.shape, np.float32)
    b.low_ycc = np.empty_like(b.bgr_float)
    b.high_ycc = np.empty(b.output_shape, np.float32)
    b.bgr_upscaled = np.empty_like(b.high_ycc)
    b.pixels = np.empty(b.output_shape, np.uint8)
    area = 4 * H * W
    scratch = b.bgr_upscaled.ravel()
    b.high_chroma = scratch[:2 * area].reshape(2 * H, 2 * W, 2)
    b.high_luma = scratch[2 * area:].reshape(2 * H, 2 * W)
    b.low_chroma = scratch[2 * area:2 * area + 2 * H * W].reshape(H, W, 2)
    b.quantized_luma = b.pixels.ravel()[:area].reshape(2 * H, 2 * W)
    return b


def views(request):
    return request.get_input_tensor(), request.get_output_tensor()


def inspect_storage(tensors, previous):
    info = []
    for tensor, shape in zip(tensors, SHAPES, strict=True):
        a = tensor.data
        if (tensor.element_type != ov.Type.f32 or a.dtype != np.float32 or a.shape != shape
                or not a.flags.c_contiguous or not a.flags.writeable or not a.flags.aligned
                or a.nbytes != tensor.byte_size
                or tuple(tensor.strides) != a.strides or any(np.shares_memory(a, v) for v in previous)):
            raise ValueError("Invalid or overlapping tensor storage")
        previous.append(a)
        info.append(dict(shape=a.shape, strides=a.strides, dtype=str(a.dtype), bytes=a.nbytes,
                         aligned_64=a.ctypes.data % 64 == 0, aligned_4096=a.ctypes.data % 4096 == 0,
                         writable=a.flags.writeable, contiguous=a.flags.c_contiguous))
    return info


def host_context(core, report):
    start = clock()
    context = core.get_default_context("NPU")
    report["context_ms"] = (clock() - start) / 1e6
    name = report["context_device"] = context.get_device_name()
    if name.split(".")[0] != "NPU":
        raise RuntimeError("Unexpected host context device")
    return context


def initialize(compiled, variant, depth, report, context=None):
    if variant not in ("A0", "A1", "A2") or (variant == "A2" and context is None):
        raise ValueError("Invalid ownership variant or missing NPU context")
    slots, retained = [], []
    report["slots"] = []
    for _ in range(depth):
        start = clock()
        req = compiled.create_infer_request()
        created = clock()
        if variant == "A0":
            tensors = tuple(ov.Tensor(ov.Type.f32, shape) for shape in SHAPES)
        elif variant == "A2":
            tensors = tuple(context.create_host_tensor(ov.Type.f32, ov.Shape(shape)) for shape in SHAPES)
        else:
            tensors = views(req)
        acquired = clock()
        if variant != "A1":
            req.set_input_tensor(tensors[0])
            req.set_output_tensor(tensors[1])
        bound = clock()
        info = inspect_storage(tensors, retained)
        slot = offline.Slot(workspace(tensors), req)
        slot.storage = tuple(retained[-2:])
        req.set_callback(offline.Completion.mark, slot.completion)
        slots.append(slot)
        report["slots"].append(dict(request_init_ms=(bound-start)/1e6, tensors=info,
                                    workspace_bytes=slot.buffers.memory_bytes(),
                                    create_request_ms=(created-start)/1e6,
                                    allocate_or_get_pair_ms=(acquired-created)/1e6,
                                    bind_pair_ms=(bound-acquired)/1e6 if variant != "A1" else None))
    return slots


def compare(actual, expected):
    if not np.array_equal(actual, expected):
        raise ValueError("Sequential reference mismatch")


def copy_probe(slots, gold, check):
    """Optional host staging costs outside inference, using idle slots only."""
    target = np.empty(SHAPES[1], np.float32)
    rows = []
    for i in range(12):
        check()
        slot = slots[i % len(slots)]
        if slot.in_flight:
            raise RuntimeError("Copy attempted on active request")
        b = slot.buffers
        source = gold[i % len(gold)][0]
        start = clock()
        dst = b.input_tensor.data
        access = clock()
        np.copyto(dst, source)
        copied = clock()
        output = b.output_tensor.data
        read = clock()
        np.copyto(target, output)
        end = clock()
        compare(dst, source)
        compare(target, output)
        if i >= 2:
            rows.append(dict(input_access=access-start, input_copy=copied-access,
                             output_access=read-copied, output_copy=end-read))
    return dict(scratch_bytes=target.nbytes,
                latency_ms={k: live.stats([r[k]/1e6 for r in rows]) for k in rows[0]})


def references(compiled, frames, check):
    b = image.OptimizedBuffers(frames[0])
    req = compiled.create_infer_request()
    req.set_input_tensor(b.input_tensor)
    req.set_output_tensor(b.output_tensor)
    outputs = []
    for frame in frames:
        check()
        b.image = frame
        b.preprocess()
        req.infer()
        check()
        image.validate_luma(b.output_tensor.data)
        b.postprocess()
        outputs.append((b.input_tensor.data.copy(), b.output_tensor.data.copy(), b.pixels.copy()))
    return outputs


def batch(slots, frames, count, check, expected=None):
    pending = deque()
    rows = []
    budget = live.STARTUP_TIMEOUT_NS if expected is not None else live.INFERENCE_TIMEOUT_NS

    def retire():
        slot, index, start, submit_end = pending.popleft()
        callback = live.wait_request(slot, budget, check)
        b = slot.buffers
        access = clock()
        output = b.output_tensor.data
        post = clock()
        live.live_postprocess(b)
        end = clock()
        if expected is not None:
            for tensor, original in zip(views(slot.request), slot.storage):
                if tensor.data.ctypes.data != original.ctypes.data:
                    raise ValueError("Request storage changed on reuse")
            for value, gold in zip((b.input_tensor.data, output, b.pixels), expected[index]):
                compare(value, gold)
        sent = slot.submitted_ns
        rows.append(dict(preprocess=sent-start, submission=submit_end-sent,
                         to_callback=callback-sent, output_access=post-access,
                         postprocess=end-post, ready=end-start))

    begin = clock()
    for i in range(count):
        if len(pending) == len(slots):
            retire()
        check()
        slot = slots[i % len(slots)]
        if slot.in_flight:
            raise RuntimeError("Premature reuse")
        index = i % len(frames)
        slot.buffers.image = frames[index]
        start = clock()
        slot.buffers.preprocess()
        slot.completion.ready.clear()
        slot.in_flight = True
        slot.submitted_ns = clock()
        slot.request.start_async()
        pending.append((slot, index, start, clock()))
    while pending:
        retire()
    elapsed = (clock() - begin) / 1e9
    return dict(frames=len(rows), elapsed_s=elapsed, fps=len(rows)/elapsed,
                latency_ms={k: live.stats([r[k]/1e6 for r in rows]) for k in rows[0]})


def trial(guard, record, frames, interrupted=lambda: False, remote_host=False):
    guard.policy = live.ThermalPolicy()

    def check():
        if interrupted():
            raise KeyboardInterrupt
        guard.check()
        if guard.policy.reduction:
            raise RuntimeError("Thermal reduction triggered. End matched campaign.")

    core = ov.Core()
    meta = json.loads((image.MODEL_DIR / "provenance.json").read_text())
    path = image.MODEL_DIR / meta["file"]
    record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    if record["sha256"] != meta["sha256"]:
        raise ValueError("Model hash mismatch")
    model = core.read_model(path)
    model.reshape({0: list(SHAPES[0])})
    check()
    start = clock()
    compiled = core.compile_model(model, "NPU", {"PERFORMANCE_HINT": "LATENCY"})
    record["compile_ms"] = (clock()-start)/1e6
    devices = record["devices"] = list(compiled.get_property("EXECUTION_DEVICES"))
    if not devices or any(d.split(".")[0] != "NPU" for d in devices):
        raise RuntimeError("Unexpected execution device")
    for key, name in ((live.NPU, devices[0]), (live.GPU, "GPU")):
        try:
            guard.engine_prefixes[key] = live.engine_prefix(core.get_property(name, "DEVICE_LUID"))
        except RuntimeError:
            record.setdefault("unavailable_luid", []).append(name)
    guard.read()
    check()
    context = host_context(core, record) if record["variant"] == "A2" else None
    check()
    slots = initialize(compiled, record["variant"], record["depth"], record, context)
    try:
        with guard.capture() as monitor:
            now = clock()
            monitor.begin(now, now + 60_000_000_000)
            gold = references(compiled, frames, check)
            bad = gold[0][-1].copy()
            bad[0, 0, 0] ^= 1
            try:
                compare(bad, gold[0][-1])
            except ValueError:
                record["negative_detected"] = True
            else:
                raise RuntimeError("Missed corrupted output")
            record["warmup"] = batch(slots, frames, 10 if remote_host else 8, check, gold)
            record["reference_match"] = True
            if remote_host:
                record["copy_probe"] = copy_probe(slots, gold, check)
                record["before_bytes"] = image.process_memory_bytes()
            check()
            start = clock()
            cpu = process_time()
            measured = batch(slots, frames, COUNT, check)
            end = clock()
            measured["cpu_seconds"] = process_time() - cpu
            if remote_host:
                measured["useful_output_ready_fps"] = measured["fps"]
                record["after_bytes"] = image.process_memory_bytes()
                for offset in range(len(slots)):
                    i = COUNT - 1 - offset
                    slot = slots[i % len(slots)]
                    b = slot.buffers
                    for value, expected in zip((b.input_tensor.data, b.output_tensor.data, b.pixels),
                                               gold[i % len(frames)], strict=True):
                        compare(value, expected)
                measured["final_slots_verified"] = len(slots)
            measured["process_cpu_one_core_percent"] = 100 * measured["cpu_seconds"] / ((end-start)/1e9)
            measured["samples"] = [s for s in list(monitor.samples) if start <= s["monotonic_ns"] < end]
            record["measured"] = measured
            check()
        record["postflight"] = guard.read()
        check()
    finally:
        record["thermal_reduction"] = guard.policy.reduction
        record["failure_sample"] = guard.failure_sample
        live.settle_cancelled(slots, record)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote-host", action="store_true", help="Compare A0/A1/A2 with the NPU default context.")
    remote = parser.parse_args().remote_host
    directory = ROOT / "results/native_runtime"
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    prefix = "remote_host" if remote else "ownership"
    path = directory / f"{prefix}_{now:%Y%m%dT%H%M%S.%fZ}.json"
    report = dict(started=now.isoformat(), python=sys.version.split()[0], openvino=ov.__version__,
                  opencv=cv2.__version__, shapes=SHAPES, hint="LATENCY", seed=42,
                  decision="retain A0 pending evidence", trials=[])
    frames = None
    order = ("A0", "A1", "A2") if remote else ("A0", "A1")
    report.update(order_per_depth=order + order[::-1], depths=[1, 2],
                  logical_fp32_bytes_per_slot=[int(np.prod(s))*4 for s in SHAPES])
    try:
        for depth in (1, 2):
            for variant in report["order_per_depth"]:
                if report["trials"]:
                    sleep(25)
                record = dict(depth=depth, variant=variant, passive=[], workload_started=False)
                report["trials"].append(record)
                report["status"] = "passive_stop"
                with live.Guard({}, require_cpu=True) as guard:
                    gate(guard, record["passive"])
                    report["status"] = "trial_failed"
                    if frames is None:
                        frames = np.random.default_rng(42).integers(0, 256, (5, H, W, 3), dtype=np.uint8)
                    record["workload_started"] = True
                    # Defer Ctrl+C through start_async and terminal cleanup.
                    interrupted = live.Event()
                    old = signal.signal(signal.SIGINT, lambda *_: interrupted.set())
                    try:
                        trial(guard, record, frames, interrupted.is_set, remote)
                    finally:
                        signal.signal(signal.SIGINT, old)
                    if interrupted.is_set():
                        raise KeyboardInterrupt
                    record["passed"] = True
        report["status"] = "completed"
    except (Exception, KeyboardInterrupt) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with path.open("x", encoding="utf8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
        print(path, report["status"], report.get("error", ""))
    return int(report["status"] != "completed")


if __name__ == "__main__":
    sys.exit(main())
