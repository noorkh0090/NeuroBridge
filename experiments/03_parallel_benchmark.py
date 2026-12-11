"""Measure the same synthetic CNN on the GPU, NPU, and both concurrently."""

import json
import platform
import signal
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from importlib import import_module
from pathlib import Path
from threading import Barrier, BrokenBarrierError, Event
from time import perf_counter_ns
from uuid import uuid4

import numpy as np
import openvino as ov


stress = import_module("02_npu_stress_test")
INPUT_SHAPE = (1, 3, 224, 224)
REQUESTS = 4
WARMUP_REQUESTS = 3 * REQUESTS
DURATION_SECONDS = 10
PERFORMANCE_HINT = "THROUGHPUT"
NS_PER_SECOND = stress.NS_PER_SECOND


@dataclass
class Device:
    queue: ov.AsyncInferQueue
    tensor: ov.Tensor
    full_name: str
    execution_devices: list[str]
    compilation_seconds: float


def prepare_device(core: ov.Core, model: ov.Model, inputs: np.ndarray, target: str) -> Device:
    full_name = core.get_property(target, "FULL_DEVICE_NAME")
    print(f"Compiling for {target} ({full_name})...", flush=True)
    started = perf_counter_ns()
    compiled = core.compile_model(
        model, target, {"PERFORMANCE_HINT": PERFORMANCE_HINT, "PERFORMANCE_HINT_NUM_REQUESTS": REQUESTS}
    )
    compilation_seconds = (perf_counter_ns() - started) / NS_PER_SECOND
    execution_devices = compiled.get_property("EXECUTION_DEVICES")
    if not execution_devices or any(device.split(".")[0] != target for device in execution_devices):
        raise RuntimeError(f"{target} compiled for unexpected devices: {execution_devices}")
    return Device(
        ov.AsyncInferQueue(compiled, REQUESTS), ov.Tensor(inputs),
        full_name, execution_devices, compilation_seconds,
    )


def warm_up(device: Device, interrupted: Callable[[], bool]) -> float:
    device.queue.set_callback(stress.validate_output)
    started = perf_counter_ns()
    try:
        for _ in range(WARMUP_REQUESTS):
            if interrupted():
                raise InterruptedError
            device.queue.start_async(device.tensor)
    finally:
        device.queue.wait_all()
    return (perf_counter_ns() - started) / NS_PER_SECOND


def measure(devices: dict[str, Device], interrupted: Callable[[], bool]) -> dict:
    warmup_seconds = {target: warm_up(device, interrupted) for target, device in devices.items()}
    stats = {target: stress.LatencyStats() for target in devices}
    stop = Event()
    window_started_at = None
    started_ns = deadline_ns = 0

    def start_window() -> None:
        nonlocal window_started_at, started_ns, deadline_ns
        window_started_at = datetime.now(UTC)
        started_ns = perf_counter_ns()
        deadline_ns = started_ns + DURATION_SECONDS * NS_PER_SECOND

    def record(target: str, request: ov.InferRequest, submitted_ns: int) -> None:
        if perf_counter_ns() < deadline_ns:
            stats[target].record(request, submitted_ns)

    def submit(device: Device) -> tuple[int, int | None]:
        submitted_count = 0
        first_submission_ns = None
        try:
            start_barrier.wait(timeout=10)
            while not interrupted() and not stop.is_set() and perf_counter_ns() < deadline_ns:
                device.queue.get_idle_request_id()
                submitted_ns = perf_counter_ns()
                if interrupted() or stop.is_set() or submitted_ns >= deadline_ns:
                    break
                device.queue.start_async(device.tensor, userdata=submitted_ns)
                submitted_count += 1
                if first_submission_ns is None:
                    first_submission_ns = submitted_ns
        except Exception:
            stop.set()
            start_barrier.abort()
            raise
        finally:
            device.queue.wait_all()
        return submitted_count, first_submission_ns

    start_barrier = Barrier(len(devices), action=start_window)
    for target, device in devices.items():
        device.queue.set_callback(partial(record, target))

    if interrupted():
        raise InterruptedError
    print(f"Measuring {' + '.join(devices)} for {DURATION_SECONDS} s...", flush=True)
    with ThreadPoolExecutor(max_workers=len(devices)) as executor:
        workers = {target: executor.submit(submit, device) for target, device in devices.items()}
        submissions = {target: worker.result() for target, worker in workers.items()}
    if interrupted():
        raise InterruptedError

    measurements = {}
    for target, (count, first_ns) in submissions.items():
        device_stats = stats[target]
        if not device_stats.completed or first_ns is None:
            raise RuntimeError(f"{target} completed no requests within the measurement window.")
        measurements[target] = {
            "warmup_requests": WARMUP_REQUESTS,
            "warmup_seconds": warmup_seconds[target],
            "first_submission_offset_ms": (first_ns - started_ns) / 1_000_000,
            "completed_during_drain": count - device_stats.completed,
            **device_stats.summarize(deadline_ns - started_ns),
        }
    return {"started_at_utc": window_started_at.isoformat(), "devices": measurements}


def degradation(baseline: dict, concurrent: dict) -> dict:
    def latency_increase(metric: str) -> float | None:
        if not baseline[metric] or concurrent[metric] is None:
            return None
        return 100 * (concurrent[metric] / baseline[metric] - 1)

    throughput = "throughput_requests_per_second"
    return {
        "throughput_decrease_percent": 100 * (1 - concurrent[throughput] / baseline[throughput]),
        "mean_latency_increase_percent": latency_increase("mean_latency_ms"),
        "p95_latency_increase_percent": latency_increase("p95_latency_ms"),
    }


def benchmark(interrupted: Callable[[], bool]) -> Path:
    timestamp = datetime.now(UTC)
    rng = np.random.default_rng(stress.SEED)
    model = stress.build_model(INPUT_SHAPE, rng)
    inputs = rng.random(INPUT_SHAPE, dtype=np.float32).astype(np.float16)
    core = ov.Core()
    devices = {}
    for target in ("GPU", "NPU"):
        if interrupted():
            raise InterruptedError
        if not any(device.split(".")[0] == target for device in core.available_devices):
            raise RuntimeError(f"OpenVINO did not discover a {target}.")
        devices[target] = prepare_device(core, model, inputs, target)

    scenarios = {
        "gpu_only": measure({"GPU": devices["GPU"]}, interrupted),
        "npu_only": measure({"NPU": devices["NPU"]}, interrupted),
        "gpu_and_npu": measure(devices, interrupted),
    }
    comparison = {
        target: degradation(
            scenarios[f"{target.lower()}_only"]["devices"][target],
            scenarios["gpu_and_npu"]["devices"][target],
        )
        for target in devices
    }
    result = {
        "started_at_utc": timestamp.isoformat(),
        "python": platform.python_version(),
        "openvino": ov.__version__,
        "workload": "synthetic_fp16_cnn",
        "input_shape_nchw": INPUT_SHAPE,
        "model_element_type": "FP16",
        "conv_layers": [{"channels": channels, "stride": stride} for channels, stride in stress.LAYERS],
        "random_seed": stress.SEED,
        "concurrent_requests_per_device": REQUESTS,
        "performance_hint": PERFORMANCE_HINT,
        "device_metadata": {
            target: {
                "full_name": device.full_name,
                "execution_devices": device.execution_devices,
                "compilation_seconds": device.compilation_seconds,
            }
            for target, device in devices.items()
        },
        "measurement_window_seconds": DURATION_SECONDS,
        "throughput_definition": "Completion callbacks within the common window divided by window seconds.",
        "latency_definition": "Host time from submission after a slot is idle to a callback within the window.",
        "scenarios": scenarios,
        "degradation_vs_device_only": comparison,
    }
    if interrupted():
        raise InterruptedError
    directory = Path(__file__).resolve().parents[1] / "results"
    directory.mkdir(exist_ok=True)
    path = directory / f"parallel_benchmark_{timestamp:%Y%m%dT%H%M%S.%fZ}_{uuid4().hex[:8]}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(json.dumps({"scenarios": scenarios, "degradation_vs_device_only": comparison}, indent=2))
    return path


def main() -> int:
    stop_requested = False

    def handle_interrupt(_signum: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True

    previous_handler = signal.signal(signal.SIGINT, handle_interrupt)
    try:
        path = benchmark(lambda: stop_requested)
        print(f"Saved: {path}")
    except InterruptedError:
        print("Interrupted after draining in-flight requests.", file=sys.stderr)
        return 130
    except (RuntimeError, OSError, BrokenBarrierError) as error:
        print(f"Parallel benchmark failed: {error}", file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGINT, previous_handler)
    return 0


if __name__ == "__main__":
    sys.exit(main())
