"""Run a bounded synthetic CNN workload on the OpenVINO NPU."""

import argparse
import json
import platform
import signal
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import perf_counter_ns
from uuid import uuid4

import numpy as np
import openvino as ov
from openvino import opset13 as ops


LAYERS = ((24, 2), (32, 1), (48, 2), (48, 1))  # Output channels, spatial stride
SEED = 0
LATENCY_BIN_NS = 100_000
LATENCY_BINS = 100_000
NS_PER_SECOND = 1_000_000_000


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=30, help="Submission window in seconds (default: 30).")
    parser.add_argument("--resolution", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"),
                        default=(224, 224), help="Static input resolution (default: 224 224).")
    parser.add_argument("--requests", type=int, default=4, help="Concurrent inference requests (default: 4).")
    args = parser.parse_args()
    if not 0.1 <= args.duration <= 3600:
        parser.error("--duration must be between 0.1 and 3600 seconds.")
    if any(size < 32 or size > 1024 or size % 4 for size in args.resolution):
        parser.error("--resolution dimensions must be multiples of 4 between 32 and 1024.")
    if not 1 <= args.requests <= 16:
        parser.error("--requests must be between 1 and 16.")
    return args


def build_model(shape: tuple[int, ...], rng: np.random.Generator) -> ov.Model:
    image = ops.parameter(shape, np.float16)
    features = image
    input_channels = shape[1]
    for output_channels, stride in LAYERS:
        kernel_shape = (output_channels, input_channels, 3, 3)
        scale = (2 / (input_channels * 9)) ** 0.5
        weights = rng.normal(0, scale, kernel_shape).astype(np.float16)
        features = ops.convolution(features, weights, [stride, stride], [1, 1], [1, 1], [1, 1])
        features = ops.relu(features)
        input_channels = output_channels
    pooled = ops.reduce_mean(features, np.array([2, 3], dtype=np.int64), keep_dims=False)
    return ov.Model([pooled], [image], "synthetic_fp16_cnn")


def validate_output(request: ov.InferRequest, _userdata: object) -> None:
    output = request.get_output_tensor().data
    if (
        output.shape != (1, LAYERS[-1][0])
        or output.dtype != np.float16
        or not np.isfinite(output).all()
        or not 0 <= output.min() < output.max()
    ):
        raise RuntimeError("NPU warm-up produced an invalid CNN output.")


class LatencyStats:
    def __init__(self) -> None:
        # The last bin holds latencies beyond the histogram's range.
        self.bins = [0] * (LATENCY_BINS + 1)
        self.total_ns = 0
        self.completed = 0
        self.lock = Lock()

    def record(self, _request: ov.InferRequest, submitted_ns: int, completed_ns: int | None = None) -> None:
        if completed_ns is None:
            completed_ns = perf_counter_ns()
        latency_ns = completed_ns - submitted_ns
        bin_index = min(latency_ns // LATENCY_BIN_NS, LATENCY_BINS)
        with self.lock:
            self.bins[bin_index] += 1
            self.total_ns += latency_ns
            self.completed += 1

    def summarize(self, elapsed_ns: int) -> dict:
        cumulative = np.cumsum(self.bins, dtype=np.int64)
        percentiles = {}
        for percentile in (50, 95, 99):
            rank = (self.completed * percentile + 99) // 100
            index = int(cumulative.searchsorted(rank))
            percentiles[f"p{percentile}_latency_ms"] = (
                (index + 1) * LATENCY_BIN_NS / 1_000_000
                if rank and index < LATENCY_BINS else None
            )
        elapsed_seconds = elapsed_ns / NS_PER_SECOND
        return {
            "elapsed_seconds": elapsed_seconds,
            "completed_requests": self.completed,
            "throughput_requests_per_second": self.completed / elapsed_seconds,
            "mean_latency_ms": self.total_ns / self.completed / 1_000_000 if self.completed else None,
            **percentiles,
            "latency_histogram_bin_ms": LATENCY_BIN_NS / 1_000_000,
            "latency_samples_at_or_above_10s": self.bins[-1],
        }


def benchmark(args: argparse.Namespace, interrupted: Callable[[], bool]) -> int:
    width, height = args.resolution
    shape = (1, 3, height, width)
    initialization_started = perf_counter_ns()
    rng = np.random.default_rng(SEED)
    model = build_model(shape, rng)
    inputs = rng.random(shape, dtype=np.float32).astype(np.float16)
    # Reuse immutable host input across requests. The plugin manages device transfers.
    tensor = ov.Tensor(inputs, shared_memory=True)
    stats = LatencyStats()
    core = ov.Core()
    if not any(device.split(".")[0] == "NPU" for device in core.available_devices):
        raise RuntimeError("OpenVINO did not discover an NPU.")
    device_name = core.get_property("NPU", "FULL_DEVICE_NAME")
    print(f"Compiling synthetic FP16 CNN for {device_name} ({width}x{height})...", flush=True)
    compile_started = perf_counter_ns()
    compiled = core.compile_model(model, "NPU", {"PERFORMANCE_HINT": "THROUGHPUT"})
    compile_finished = perf_counter_ns()
    devices = compiled.get_property("EXECUTION_DEVICES")
    if not devices or any(device.split(".")[0] != "NPU" for device in devices):
        raise RuntimeError(f"Unexpected execution devices: {devices}")
    queue = ov.AsyncInferQueue(compiled, args.requests)
    queue.set_callback(validate_output)

    warmup_started = perf_counter_ns()
    warmup_requests = 3 * len(queue)
    try:
        for _ in range(warmup_requests):
            if interrupted():
                break
            queue.start_async(tensor)
    finally:
        queue.wait_all()
    warmup_finished = perf_counter_ns()
    if interrupted():
        print("Interrupted before measurement.")
        return 130

    queue.set_callback(stats.record)
    print(f"Measuring on {devices} with {len(queue)} requests for {args.duration:g} s...", flush=True)
    timestamp = datetime.now(UTC)
    started = perf_counter_ns()
    deadline = started + int(args.duration * NS_PER_SECOND)
    try:
        while not interrupted() and perf_counter_ns() < deadline:
            # Wait for capacity before starting the request's latency clock.
            queue.get_idle_request_id()
            submitted = perf_counter_ns()
            if interrupted() or submitted >= deadline:
                break
            queue.start_async(tensor, userdata=submitted)
    finally:
        queue.wait_all()
    elapsed_ns = perf_counter_ns() - started

    metrics = stats.summarize(elapsed_ns)
    result = {
        "started_at_utc": timestamp.isoformat(),
        "interrupted": interrupted(),
        "workload": "synthetic_fp16_cnn",
        "python": platform.python_version(),
        "openvino": ov.__version__,
        "device_name": device_name,
        "execution_devices": devices,
        "performance_hint": "THROUGHPUT",
        "model_element_type": "FP16",
        "input_shape_nchw": shape,
        "conv_layers": [{"channels": channels, "stride": stride} for channels, stride in LAYERS],
        "random_seed": SEED,
        "requested_duration_seconds": args.duration,
        "concurrent_requests": len(queue),
        "initialization_seconds": (
            warmup_started - initialization_started - (compile_finished - compile_started)
        ) / NS_PER_SECOND,
        "compilation_seconds": (compile_finished - compile_started) / NS_PER_SECOND,
        "warmup_requests": warmup_requests,
        "warmup_seconds": (warmup_finished - warmup_started) / NS_PER_SECOND,
        **metrics,
    }
    directory = Path(__file__).resolve().parents[1] / "results"
    directory.mkdir(exist_ok=True)
    filename = f"npu_stress_{timestamp:%Y%m%dT%H%M%S.%fZ}_{uuid4().hex[:8]}.json"
    path = directory / filename
    with path.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(json.dumps(metrics, indent=2))
    print(f"Saved: {path}")
    return 130 if interrupted() else 0


def main() -> int:
    args = parse_args()
    stop_requested = False

    def handle_interrupt(_signum: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True

    def interrupted() -> bool:
        return stop_requested

    previous_handler = signal.signal(signal.SIGINT, handle_interrupt)
    try:
        return benchmark(args, interrupted)
    except (RuntimeError, OSError) as error:
        print(f"NPU stress test failed: {error}", file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGINT, previous_handler)


if __name__ == "__main__":
    sys.exit(main())
