"""Measure the same synthetic CNN on the GPU, NPU, and both concurrently."""

from __future__ import annotations

import argparse
import json
import platform
import signal
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from importlib import import_module
from pathlib import Path
from threading import Barrier, BrokenBarrierError, Event
from time import perf_counter_ns
from typing import TYPE_CHECKING
from uuid import uuid4

import numpy as np
import openvino as ov

if TYPE_CHECKING:
    from windows_telemetry import WindowsTelemetry


stress = import_module("02_npu_stress_test")
PERFORMANCE_HINT = "THROUGHPUT"
NS_PER_SECOND = stress.NS_PER_SECOND
PUBLISHED_RESOLUTIONS = ((224, 224), (1024, 576))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--duration", type=float, default=10, help="Measurement window per scenario in seconds.")
    parser.add_argument(
        "--resolution", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
        default=(224, 224), help="Static input resolution.",
    )
    parser.add_argument("--requests", type=int, default=4, help="Asynchronous requests per device.")
    parser.add_argument("--published-ir", action="store_true", help="Load the published FP16 IR and input fixture.")
    parser.add_argument("--telemetry", action="store_true", help="Sample Windows resource usage during each scenario.")
    args = parser.parse_args()
    if not 0.1 <= args.duration <= 3600:
        parser.error("--duration must be between 0.1 and 3600 seconds.")
    if any(size < 32 or size > 1024 or size % 4 for size in args.resolution):
        parser.error("--resolution dimensions must be multiples of 4 between 32 and 1024.")
    if not 1 <= args.requests <= 16:
        parser.error("--requests must be between 1 and 16.")
    if args.published_ir and tuple(args.resolution) not in PUBLISHED_RESOLUTIONS:
        parser.error("--published-ir supports --resolution 224 224 or 1024 576.")
    if args.telemetry and sys.platform != "win32":
        parser.error("--telemetry requires Windows.")
    return args


@dataclass
class Device:
    queue: ov.AsyncInferQueue
    tensor: ov.Tensor
    full_name: str
    execution_devices: list[str]
    compilation_seconds: float


def prepare_device(core: ov.Core, model: ov.Model, inputs: np.ndarray, target: str, requests: int) -> Device:
    full_name = core.get_property(target, "FULL_DEVICE_NAME")
    print(f"Compiling for {target} ({full_name})...", flush=True)
    started = perf_counter_ns()
    compiled = core.compile_model(
        model, target, {"PERFORMANCE_HINT": PERFORMANCE_HINT, "PERFORMANCE_HINT_NUM_REQUESTS": requests}
    )
    compilation_seconds = (perf_counter_ns() - started) / NS_PER_SECOND
    execution_devices = compiled.get_property("EXECUTION_DEVICES")
    if not execution_devices or any(device.split(".")[0] != target for device in execution_devices):
        raise RuntimeError(f"{target} compiled for unexpected devices: {execution_devices}")
    return Device(
        ov.AsyncInferQueue(compiled, requests), ov.Tensor(inputs),
        full_name, execution_devices, compilation_seconds,
    )


def warm_up(device: Device, requests: int, interrupted: Callable[[], bool]) -> float:
    device.queue.set_callback(stress.validate_output)
    started = perf_counter_ns()
    try:
        for _ in range(requests):
            if interrupted():
                raise InterruptedError
            device.queue.start_async(device.tensor)
    finally:
        device.queue.wait_all()
    return (perf_counter_ns() - started) / NS_PER_SECOND


def measure(
    devices: dict[str, Device], duration: float, interrupted: Callable[[], bool],
    telemetry: WindowsTelemetry | None,
) -> dict:
    warmup_requests = {target: 3 * len(device.queue) for target, device in devices.items()}
    warmup_seconds = {
        target: warm_up(device, warmup_requests[target], interrupted) for target, device in devices.items()
    }
    stats = {target: stress.LatencyStats() for target in devices}
    stop = Event()
    window_started_at = None
    started_ns = deadline_ns = 0

    def start_window() -> None:
        nonlocal window_started_at, started_ns, deadline_ns
        window_started_at = datetime.now(UTC)
        started_ns = perf_counter_ns()
        deadline_ns = started_ns + int(duration * NS_PER_SECOND)
        if capture is not None:
            capture.begin(started_ns, deadline_ns)

    def record(target: str, request: ov.InferRequest, submitted_ns: int) -> None:
        completed_ns = perf_counter_ns()
        if completed_ns < deadline_ns:
            stats[target].record(request, submitted_ns, completed_ns)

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
    print(f"Measuring {' + '.join(devices)} for {duration:g} s...", flush=True)
    capture_context = telemetry.capture() if telemetry is not None else nullcontext()
    with capture_context as capture, ThreadPoolExecutor(max_workers=len(devices)) as executor:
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
            "warmup_requests": warmup_requests[target],
            "warmup_seconds": warmup_seconds[target],
            "first_submission_offset_ms": (first_ns - started_ns) / 1_000_000,
            "completed_during_drain": count - device_stats.completed,
            **device_stats.summarize(deadline_ns - started_ns),
        }
    scenario = {"started_at_utc": window_started_at.isoformat(), "devices": measurements}
    if capture is not None:
        scenario["telemetry"] = capture.summarize()
    return scenario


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


def print_summary(scenarios: dict, comparison: dict) -> None:
    metrics = (
        ("Throughput (req/s)", "throughput_requests_per_second", "throughput_decrease_percent"),
        ("Mean latency (ms)", "mean_latency_ms", "mean_latency_increase_percent"),
        ("p95 latency (ms)", "p95_latency_ms", "p95_latency_increase_percent"),
    )
    print(f"\n{'Device':<7} {'Metric':<20} {'Standalone':>11} {'Concurrent':>11} {'Degradation':>12}")
    for target, changes in comparison.items():
        standalone = scenarios[f"{target.lower()}_only"]["devices"][target]
        concurrent = scenarios["gpu_and_npu"]["devices"][target]
        for label, metric, change in metrics:
            alone = f"{standalone[metric]:.3f}" if standalone[metric] is not None else "n/a"
            together = f"{concurrent[metric]:.3f}" if concurrent[metric] is not None else "n/a"
            percent = f"{changes[change]:+.2f}%" if changes[change] is not None else "n/a"
            print(f"{target:<7} {label:<20} {alone:>11} {together:>11} {percent:>12}")
    print("Positive degradation means lower throughput or higher latency.")


def load_published(core: ov.Core, width: int, height: int) -> tuple[ov.Model, np.ndarray]:
    root = Path(__file__).resolve().parents[1] / "artifacts" / "benchmark_model" / f"{width}x{height}"
    shape = (1, 3, height, width)
    model = core.read_model(root / "model.xml", root / "model.bin")
    if (
        len(model.inputs) != 1 or len(model.outputs) != 1
        or tuple(model.input().shape) != shape or model.input().element_type != ov.Type.f16
        or tuple(model.output().shape) != (1, stress.LAYERS[-1][0])
        or model.output().element_type != ov.Type.f16
    ):
        raise RuntimeError("Unexpected shape or data type in the published FP16 model.")
    path = root / "input.fp16"
    if path.stat().st_size != 2 * 3 * height * width:
        raise RuntimeError("Published FP16 input fixture has the wrong byte size.")
    inputs = np.fromfile(path, dtype="<f2").reshape(shape).astype(np.float16, copy=False)
    return model, inputs


def benchmark(args: argparse.Namespace, interrupted: Callable[[], bool]) -> Path:
    timestamp = datetime.now(UTC)
    width, height = args.resolution
    shape = (1, 3, height, width)
    core = ov.Core()
    if args.published_ir:
        model, inputs = load_published(core, width, height)
    else:
        rng = np.random.default_rng(stress.SEED)
        model = stress.build_model(shape, rng)
        inputs = rng.random(shape, dtype=np.float32).astype(np.float16)
    devices = {}
    for target in ("GPU", "NPU"):
        if interrupted():
            raise InterruptedError
        if not any(device.split(".")[0] == target for device in core.available_devices):
            raise RuntimeError(f"OpenVINO did not discover a {target}.")
        devices[target] = prepare_device(core, model, inputs, target, args.requests)

    telemetry_context = nullcontext()
    if args.telemetry:
        from windows_telemetry import WindowsTelemetry

        device_luids = {}
        for target, device in devices.items():
            if len(device.execution_devices) == 1:
                try:
                    device_luids[target] = core.get_property(device.execution_devices[0], "DEVICE_LUID")
                except RuntimeError:
                    # Unavailable adapter IDs are reported in the telemetry metadata.
                    continue
        telemetry_context = WindowsTelemetry(device_luids)
    with telemetry_context as telemetry:
        scenarios = {
            "gpu_only": measure({"GPU": devices["GPU"]}, args.duration, interrupted, telemetry),
            "npu_only": measure({"NPU": devices["NPU"]}, args.duration, interrupted, telemetry),
            "gpu_and_npu": measure(devices, args.duration, interrupted, telemetry),
        }
        telemetry_metadata = telemetry.describe(scenarios) if telemetry is not None else None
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
        "implementation": "python",
        "model_source": "published_ir" if args.published_ir else "generated",
        "input_shape_nchw": shape,
        "model_element_type": "FP16",
        "conv_layers": [{"channels": channels, "stride": stride} for channels, stride in stress.LAYERS],
        "random_seed": stress.SEED,
        "concurrent_requests_per_device": args.requests,
        "performance_hint": PERFORMANCE_HINT,
        "performance_hint_num_requests": args.requests,
        "device_metadata": {
            target: {
                "full_name": device.full_name,
                "execution_devices": device.execution_devices,
                "compilation_seconds": device.compilation_seconds,
            }
            for target, device in devices.items()
        },
        "measurement_window_seconds": args.duration,
        "throughput_definition": "Completion callbacks within the common window divided by window seconds.",
        "latency_definition": "Host time from submission after a slot is idle to a callback within the window.",
        "scenarios": scenarios,
        "degradation_vs_device_only": comparison,
    }
    if telemetry_metadata is not None:
        result["telemetry"] = telemetry_metadata
    if args.published_ir:
        result["model_manifest"] = "artifacts/benchmark_model/manifest.json"
    if interrupted():
        raise InterruptedError
    directory = Path(__file__).resolve().parents[1] / "results"
    directory.mkdir(exist_ok=True)
    path = directory / f"parallel_benchmark_{timestamp:%Y%m%dT%H%M%S.%fZ}_{uuid4().hex[:8]}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print_summary(scenarios, comparison)
    return path


def main() -> int:
    args = parse_args()
    stop_requested = False

    def handle_interrupt(_signum: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True

    previous_handler = signal.signal(signal.SIGINT, handle_interrupt)
    try:
        path = benchmark(args, lambda: stop_requested)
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
