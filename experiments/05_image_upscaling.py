"""Compare still-image ESPCN 2x upscaling on OpenVINO NPU, GPU, and bicubic."""

import argparse
import hashlib
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

import cv2
import numpy as np
import openvino as ov


MODEL_DIR = Path(__file__).resolve().parents[1] / "artifacts" / "espcn_x2"
WARMUP = 3
MAX_PIXELS = 1024 * 1024
CPU_ABSOLUTE_TOLERANCE = 0.01
PIXEL_MAX = 255.0

# The upstream checkpoint uses MATLAB-style studio-range BT.601 YCbCr.
BGR_TO_YCBCR = np.array([
    [24.966, 128.553, 65.481, 16 * 255],
    [112.000, -74.203, -37.797, 128 * 255],
    [-18.214, -93.786, 112.000, 128 * 255],
], dtype=np.float32) / (PIXEL_MAX ** 2)
YCBCR_TO_BGR = np.array([
    [0.00456621, 0.00791071, 0, -276.836 / (PIXEL_MAX ** 2)],
    [0.00456621, -0.00153632, -0.00318811, 135.576 / (PIXEL_MAX ** 2)],
    [0.00456621, 0, 0.00625893, -222.921 / (PIXEL_MAX ** 2)],
], dtype=np.float32) * (PIXEL_MAX ** 2)


def read_image(path: Path) -> np.ndarray:
    image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not decode image: {path}")
    return image


def save_png(path: Path, image: np.ndarray) -> None:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError(f"Could not encode image: {path.name}")
    with path.open("xb") as stream:
        stream.write(encoded.tobytes())


def elapsed_ms(start: int) -> float:
    return (perf_counter_ns() - start) / 1_000_000


def summarize(values: list[float]) -> dict:
    return {
        "mean": float(np.mean(values)),
        "p50": float(np.percentile(values, 50)),
        "p95": float(np.percentile(values, 95)),
        "samples": values,
    }


def quality(image: np.ndarray, reference: np.ndarray | None) -> dict | None:
    if reference is None:
        return None
    if image.shape != reference.shape:
        raise RuntimeError("Output dimensions do not match the reference.")
    actual, expected = image.astype(np.float64), reference.astype(np.float64)
    mse = float(np.mean((actual - expected) ** 2))
    psnr = None if mse == 0 else float(10 * np.log10(PIXEL_MAX ** 2 / mse))
    ssim = None
    if min(image.shape[:2]) >= 11:
        def gaussian(data: np.ndarray) -> np.ndarray:
            return cv2.GaussianBlur(data, (11, 11), 1.5)[5:-5, 5:-5]

        a, b = gaussian(actual), gaussian(expected)
        var_a, var_b = gaussian(actual * actual) - a * a, gaussian(expected * expected) - b * b
        cov = gaussian(actual * expected) - a * b
        c1, c2 = (0.01 * PIXEL_MAX) ** 2, (0.03 * PIXEL_MAX) ** 2
        score = ((2 * a * b + c1) * (2 * cov + c2)) / ((a * a + b * b + c1) * (var_a + var_b + c2))
        ssim = float(score.mean())
    return {"psnr_db": psnr, "ssim": ssim, "identical_to_reference": mse == 0}


class Buffers:
    """Original color pipeline from the first ESPCN experiment."""

    def __init__(self, image: np.ndarray) -> None:
        self.image = image
        height, width = image.shape[:2]
        self.size = (width * 2, height * 2)
        self.output_shape = (height * 2, width * 2, 3)
        self.input_tensor = ov.Tensor(ov.Type.f32, (1, 1, height, width))
        self.output_tensor = ov.Tensor(ov.Type.f32, (1, 1, height * 2, width * 2))
        self.bgr_float = np.empty(image.shape, np.float32)
        self.low_ycc = np.empty(image.shape, np.float32)
        self.high_ycc = np.empty(self.output_shape, np.float32)
        self.bgr_upscaled = np.empty(self.output_shape, np.float32)
        self.pixels = np.empty(self.output_shape, np.uint8)

    def preprocess(self) -> None:
        np.copyto(self.bgr_float, self.image)
        cv2.transform(self.bgr_float, BGR_TO_YCBCR, dst=self.low_ycc)
        np.copyto(self.input_tensor.data[0, 0], self.low_ycc[..., 0])

    def postprocess(self) -> None:
        y = self.high_ycc[..., 0]
        np.multiply(self.output_tensor.data[0, 0], PIXEL_MAX, out=y)
        np.clip(y, 0, 255, out=y)
        np.rint(y, out=y)
        y /= PIXEL_MAX
        self.high_ycc[..., 1:] = cv2.resize(self.low_ycc[..., 1:], self.size, interpolation=cv2.INTER_CUBIC)
        cv2.transform(self.high_ycc, YCBCR_TO_BGR, dst=self.bgr_upscaled)
        np.clip(self.bgr_upscaled, 0, 255, out=self.bgr_upscaled)
        np.rint(self.bgr_upscaled, out=self.bgr_upscaled)
        np.copyto(self.pixels, self.bgr_upscaled, casting="unsafe")

    def memory_bytes(self) -> dict:
        arrays = (self.bgr_float, self.low_ycc, self.high_ycc, self.bgr_upscaled, self.pixels)
        return {
            "input_image": self.image.nbytes,
            "retained_workspace_including_tensors": (
                sum(array.nbytes for array in arrays)
                + self.input_tensor.data.nbytes + self.output_tensor.data.nbytes
            ),
            "explicit_resize_output_temporary_per_frame": self.size[0] * self.size[1] * 2 * np.dtype(np.float32).itemsize,
        }


class OptimizedBuffers(Buffers):
    def __init__(self, image: np.ndarray) -> None:
        super().__init__(image)
        height, width = image.shape[:2]
        out_height, out_width = self.output_shape[:2]
        area = out_height * out_width
        # Use the BGR destination before the color transform, with nonoverlapping
        # resize src/dst. The low-resolution chroma expires before luma normalization.
        scratch = self.bgr_upscaled.reshape(-1)
        self.high_chroma = scratch[:2 * area].reshape(out_height, out_width, 2)
        self.low_chroma = scratch[2 * area:2 * area + 2 * height * width].reshape(height, width, 2)
        self.high_luma = scratch[2 * area:].reshape(out_height, out_width)
        self.quantized_luma = self.pixels.reshape(-1)[:area].reshape(out_height, out_width)

    def preprocess(self) -> None:
        np.copyto(self.bgr_float, self.image)
        cv2.transform(self.bgr_float, BGR_TO_YCBCR, dst=self.low_ycc)
        cv2.extractChannel(self.low_ycc, 0, dst=self.input_tensor.data[0, 0])
        cv2.mixChannels([self.low_ycc], [self.low_chroma], [1, 0, 2, 1])

    def postprocess(self) -> None:
        cv2.resize(self.low_chroma, self.size, dst=self.high_chroma, interpolation=cv2.INTER_CUBIC)
        cv2.multiply(self.output_tensor.data[0, 0], PIXEL_MAX, dst=self.quantized_luma, dtype=cv2.CV_8U)
        np.divide(self.quantized_luma, np.float32(PIXEL_MAX), out=self.high_luma, dtype=np.float32)
        cv2.mixChannels([self.high_luma, self.high_chroma], [self.high_ycc], [0, 0, 1, 1, 2, 2])
        cv2.transform(self.high_ycc, YCBCR_TO_BGR, dst=self.bgr_upscaled)
        cv2.multiply(self.bgr_upscaled, (1.0, 1.0, 1.0, 1.0), dst=self.pixels, dtype=cv2.CV_8U)

    def memory_bytes(self) -> dict:
        return {**super().memory_bytes(), "explicit_resize_output_temporary_per_frame": 0}


def process_memory_bytes() -> dict | None:
    if sys.platform != "win32":
        return None
    import ctypes as ct
    from ctypes import wintypes as wt
    from windows_telemetry import ProcessMemory, bind

    kernel = ct.WinDLL("kernel32")
    process = bind(kernel, "GetCurrentProcess", wt.HANDLE)()
    read = bind(kernel, "K32GetProcessMemoryInfo", wt.BOOL, wt.HANDLE, ct.POINTER(ProcessMemory), wt.DWORD)
    counters = ProcessMemory(size=ct.sizeof(ProcessMemory))
    if not read(process, ct.byref(counters), counters.size):
        return None
    return {"working_set": counters.working_set, "peak_working_set": counters.peak_working_set}


def setup_request(core: ov.Core, model: ov.Model, device: str, buffers: Buffers):
    config = {"PERFORMANCE_HINT": "LATENCY"}
    if device == "CPU":
        config["INFERENCE_PRECISION_HINT"] = ov.Type.f32
    started = perf_counter_ns()
    compiled = core.compile_model(model, device, config)
    compile_ms = elapsed_ms(started)
    devices = compiled.get_property("EXECUTION_DEVICES")
    if not devices or any(name.split(".")[0] != device for name in devices):
        raise RuntimeError(f"Unexpected execution devices for {device}: {devices}")
    request = compiled.create_infer_request()
    request.set_input_tensor(buffers.input_tensor)
    request.set_output_tensor(buffers.output_tensor)
    return request, devices, compile_ms


def validate_luma(actual: np.ndarray) -> None:
    if not np.isfinite(actual).all() or not 0 <= actual.min() <= actual.max() <= 1:
        raise RuntimeError("ESPCN returned nonfinite or out-of-range luminance.")


def measure_device(core: ov.Core, model: ov.Model, device: str, buffers: Buffers, samples: int,
                   cpu_luma: np.ndarray, reference: np.ndarray | None, output: Path) -> dict:
    request, devices, compile_ms = setup_request(core, model, device, buffers)
    stages = {key: [] for key in ("preprocessing", "inference", "postprocessing", "total")}
    warmup_started = perf_counter_ns()
    for iteration in range(WARMUP + samples):
        start = perf_counter_ns()
        buffers.preprocess()
        pre_done = perf_counter_ns()
        request.infer()
        infer_done = perf_counter_ns()
        buffers.postprocess()
        done = perf_counter_ns()
        if iteration == WARMUP - 1:
            warmup_ms = (done - warmup_started) / 1_000_000
        if iteration >= WARMUP:
            stages["preprocessing"].append((pre_done - start) / 1_000_000)
            stages["inference"].append((infer_done - pre_done) / 1_000_000)
            stages["postprocessing"].append((done - infer_done) / 1_000_000)
            stages["total"].append((done - start) / 1_000_000)
    actual = buffers.output_tensor.data
    validate_luma(actual)
    if buffers.pixels.shape != buffers.output_shape or actual.shape != cpu_luma.shape:
        raise RuntimeError(f"{device} returned incorrect dimensions.")
    max_error = float(np.abs(actual - cpu_luma).max())
    numerical_pass = max_error <= CPU_ABSOLUTE_TOLERANCE
    result = {
        "status": "passed" if numerical_pass else "failed",
        "execution_devices": devices,
        "compilation_ms": compile_ms,
        "warmup_ms": warmup_ms,
        "latency_ms": {name: summarize(values) for name, values in stages.items()},
        "numerical_validation": {"max_abs_error_vs_cpu_f32": max_error, "passed": numerical_pass},
        "quality": quality(buffers.pixels, reference),
    }
    if numerical_pass:
        save_png(output, buffers.pixels)
        result["image"] = output.name
    return result


def measure_bicubic(buffers: Buffers, samples: int, reference: np.ndarray | None, output: Path) -> dict:
    timings = []
    warmup_started = perf_counter_ns()
    for iteration in range(WARMUP + samples):
        started = perf_counter_ns()
        cv2.resize(buffers.image, buffers.size, dst=buffers.pixels, interpolation=cv2.INTER_CUBIC)
        if iteration == WARMUP - 1:
            warmup_ms = elapsed_ms(warmup_started)
        if iteration >= WARMUP:
            timings.append(elapsed_ms(started))
    if buffers.pixels.shape != buffers.output_shape:
        raise RuntimeError("Bicubic resize returned incorrect dimensions.")
    save_png(output, buffers.pixels)
    return {
        "status": "passed",
        "warmup_ms": warmup_ms,
        "latency_ms": {"preprocessing": None, "inference": None, "postprocessing": None, "total": summarize(timings)},
        "quality": quality(buffers.pixels, reference),
        "image": output.name,
    }


def run(args: argparse.Namespace) -> int:
    stamp = datetime.now(UTC)
    image = read_image(args.input)
    height, width = image.shape[:2]
    if height * width > MAX_PIXELS:
        raise ValueError(f"Input exceeds the experiment's {MAX_PIXELS:,}-pixel memory bound.")
    reference = read_image(args.reference) if args.reference else None
    if reference is not None and reference.shape != (height * 2, width * 2, 3):
        raise ValueError("The high-resolution reference must be exactly twice the input width and height.")
    provenance = json.loads((MODEL_DIR / "provenance.json").read_text(encoding="utf-8"))
    path = MODEL_DIR / provenance["file"]
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != provenance["sha256"]:
            raise RuntimeError("ESPCN model SHA-256 does not match its provenance.")

    core = ov.Core()
    model = core.read_model(path)
    model.reshape({0: [1, 1, height, width]})
    if (tuple(model.output().shape) != (1, 1, height * 2, width * 2)
            or model.input().element_type != ov.Type.f32 or model.output().element_type != ov.Type.f32):
        raise RuntimeError("ESPCN model does not match the expected FP32 luma contract.")
    memory_before = process_memory_bytes()
    buffers = Buffers(image) if args.pipeline == "baseline" else OptimizedBuffers(image)
    directory = args.output_dir / f"upscaling_{stamp:%Y%m%dT%H%M%S.%fZ}_{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    methods = {"bicubic": measure_bicubic(buffers, args.samples, reference, directory / "bicubic.png")}

    cpu_request, cpu_devices, cpu_compile_ms = setup_request(core, model, "CPU", buffers)
    buffers.preprocess()
    cpu_request.infer()
    cpu_luma = buffers.output_tensor.data.copy()
    validate_luma(cpu_luma)

    for device in ("NPU", "GPU"):
        try:
            methods[device.lower()] = measure_device(
                core, model, device, buffers, args.samples, cpu_luma, reference, directory / f"{device.lower()}.png",
            )
        except (RuntimeError, cv2.error) as error:
            methods[device.lower()] = {"status": "error", "error": str(error)}
            print(f"{device}: {error}", file=sys.stderr)

    result = {
        "started_at_utc": stamp.isoformat(),
        "python": platform.python_version(),
        "openvino": ov.__version__,
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "pipeline": args.pipeline,
        "model": {key: provenance[key] for key in ("name", "source", "release", "license", "sha256")},
        "input": args.input.name,
        "reference": args.reference.name if args.reference else None,
        "input_resolution_wh": [width, height],
        "output_resolution_wh": [width * 2, height * 2],
        "warmup_iterations_per_method": WARMUP,
        "timed_iterations_per_method": args.samples,
        "cpu_validation": {"execution_devices": cpu_devices, "compilation_ms": cpu_compile_ms,
                           "precision_hint": "f32", "absolute_tolerance": CPU_ABSOLUTE_TOLERANCE},
        "memory_bytes": {"buffers": buffers.memory_bytes(), "process_before_workspace": memory_before,
                         "process_after_methods": process_memory_bytes()},
        "methods": methods,
    }
    with (directory / "metrics.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    for name, method in methods.items():
        if "latency_ms" in method:
            print(f"{name}: {method['status']}, mean total {method['latency_ms']['total']['mean']:.3f} ms")
    print(f"Saved: {directory}")
    return int(methods["npu"]["status"] != "passed" or methods["gpu"]["status"] == "failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Input image.")
    parser.add_argument("output_dir", type=Path, help="Parent directory for timestamped outputs.")
    parser.add_argument("--reference", type=Path, help="Optional aligned 2x high-resolution reference.")
    parser.add_argument("--samples", type=int, default=12, help="Timed iterations per method (default: 12).")
    parser.add_argument("--pipeline", choices=("baseline", "optimized"), default="optimized",
                        help="Color processing pipeline (default: optimized).")
    args = parser.parse_args()
    if not 1 <= args.samples <= 100:
        parser.error("--samples must be between 1 and 100.")
    try:
        return run(args)
    except (OSError, ValueError, RuntimeError, cv2.error) as error:
        print(f"Upscaling failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
