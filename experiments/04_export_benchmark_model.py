"""Export the synthetic CNN and check its OpenVINO IR on the NPU."""

import argparse
import hashlib
import json
import platform
import sys
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path

import numpy as np
import openvino as ov


stress = import_module("02_npu_stress_test")
RESOLUTIONS = ((224, 224), (1024, 576))
OUTPUT_SHAPE = (1, stress.LAYERS[-1][0])
NPU_CONFIG = {"PERFORMANCE_HINT": "THROUGHPUT"}
RTOL = 0.005
ATOL = 0.0001
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / "benchmark_model"


def infer(
    core: ov.Core, model: ov.Model, inputs: np.ndarray, device: str, config: dict,
) -> tuple[np.ndarray, list[str]]:
    compiled = core.compile_model(model, device, config)
    execution_devices = compiled.get_property("EXECUTION_DEVICES")
    if not execution_devices or any(name.split(".")[0] != device for name in execution_devices):
        raise RuntimeError(f"{device} compiled for unexpected devices: {execution_devices}")

    request = compiled.create_infer_request()
    output = np.array(request.infer({0: inputs})[compiled.output(0)], copy=True)
    if (
        output.shape != OUTPUT_SHAPE
        or output.dtype != np.float16
        or not np.isfinite(output).all()
        or not 0 <= output.min() < output.max()
    ):
        raise RuntimeError(f"{device} produced an invalid FP16 output of shape {output.shape}.")
    return output, execution_devices


def compare(actual: np.ndarray, reference: np.ndarray) -> dict:
    actual_f32 = actual.astype(np.float32)
    reference_f32 = reference.astype(np.float32)
    difference = np.abs(actual_f32 - reference_f32)
    mismatched = int(np.count_nonzero(~np.isclose(actual_f32, reference_f32, rtol=RTOL, atol=ATOL)))
    return {
        "passed": mismatched == 0,
        "mismatched_elements": mismatched,
        "max_absolute_error": float(difference.max()),
        "exact_match": bool(np.array_equal(actual, reference)),
    }


def file_record(root: Path, path: Path) -> dict:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def export_model(core: ov.Core, root: Path, width: int, height: int, entry: dict) -> None:
    shape = (1, 3, height, width)
    directory = root / f"{width}x{height}"
    directory.mkdir()
    xml_path = directory / "model.xml"
    weights_path = directory / "model.bin"
    input_path = directory / "input.fp16"
    reference_path = directory / "reference.fp16"

    rng = np.random.default_rng(stress.SEED)
    model = stress.build_model(shape, rng)
    inputs = rng.random(shape, dtype=np.float32).astype(np.float16)
    # The CPU reference is a separate execution of the original FP16 graph.
    reference, cpu_devices = infer(core, model, inputs, "CPU", {"INFERENCE_PRECISION_HINT": ov.Type.f32})
    original_output, original_devices = infer(core, model, inputs, "NPU", NPU_CONFIG)

    ov.save_model(model, xml_path, compress_to_fp16=False)
    inputs.astype("<f2", copy=False).tofile(input_path)
    reference.astype("<f2", copy=False).tofile(reference_path)
    entry["files"] = {
        label: file_record(root, path)
        for label, path in (
            ("ir_xml", xml_path), ("ir_weights", weights_path),
            ("input", input_path), ("reference_output", reference_path),
        )
    }

    reloaded = core.read_model(xml_path, weights_path)
    for port, expected_shape in ((reloaded.input(0), shape), (reloaded.output(0), OUTPUT_SHAPE)):
        if tuple(port.shape) != expected_shape or port.element_type != ov.Type.f16:
            raise RuntimeError(f"Unexpected input or output contract in {xml_path.name}.")
    saved_input = np.fromfile(input_path, dtype="<f2").reshape(shape).astype(np.float16, copy=False)
    saved_reference = np.fromfile(reference_path, dtype="<f2").reshape(OUTPUT_SHAPE)
    reloaded_output, npu_devices = infer(core, reloaded, saved_input, "NPU", NPU_CONFIG)
    vs_cpu = compare(reloaded_output, saved_reference)
    vs_original = compare(reloaded_output, original_output)
    entry["validation"] = {
        "status": "passed" if vs_cpu["passed"] and vs_original["passed"] else "failed",
        "cpu_reference_execution_devices": cpu_devices,
        "original_npu_execution_devices": original_devices,
        "reloaded_npu_execution_devices": npu_devices,
        "reloaded_npu_vs_saved_cpu_reference": vs_cpu,
        "reloaded_npu_vs_original_npu": vs_original,
    }


def export_bundle(output_dir: Path) -> int:
    core = ov.Core()
    if not any(device.split(".")[0] == "NPU" for device in core.available_devices):
        raise RuntimeError("OpenVINO did not discover an NPU.")
    output_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "openvino": ov.__version__,
        "model": "synthetic_fp16_cnn",
        "random_seed": stress.SEED,
        "opset": 13,
        "convolutions": [
            {"output_channels": channels, "kernel": [3, 3], "stride": stride, "padding": 1, "dilation": 1}
            for channels, stride in stress.LAYERS
        ],
        "activations": "ReLU after each convolution",
        "reduction": "Mean over height and width",
        "tensor_encoding": {"element_type": "FP16", "byte_order": "little-endian", "storage_order": "C"},
        "input_layout": "NCHW",
        "output_layout": "NC",
        "validation": {
            "rtol": RTOL,
            "atol": ATOL,
            "reference": "Original FP16 graph on CPU with the f32 inference precision hint",
            "npu_name": core.get_property("NPU", "FULL_DEVICE_NAME"),
            "npu_compile_config": NPU_CONFIG,
        },
        "models": [],
    }
    for width, height in RESOLUTIONS:
        entry = {
            "resolution_wh": [width, height],
            "input_shape": [1, 3, height, width],
            "output_shape": list(OUTPUT_SHAPE),
        }
        manifest["models"].append(entry)
        try:
            export_model(core, output_dir, width, height, entry)
        except (OSError, RuntimeError, ValueError) as error:
            entry["validation"] = {"status": "error", "message": str(error)}
            print(f"{width}x{height}: {error}", file=sys.stderr)
        else:
            validation = entry["validation"]
            cpu_error = validation["reloaded_npu_vs_saved_cpu_reference"]["max_absolute_error"]
            npu_error = validation["reloaded_npu_vs_original_npu"]["max_absolute_error"]
            print(f"{width}x{height}: {validation['status']} on {validation['reloaded_npu_execution_devices']}, "
                  f"max absolute error {cpu_error:.6g} vs CPU reference and {npu_error:.6g} vs original NPU")

    manifest_path = output_dir / "manifest.json"
    with manifest_path.open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2, allow_nan=False)
        file.write("\n")
    print(f"Saved: {manifest_path}")
    return int(any(entry["validation"]["status"] != "passed" for entry in manifest["models"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR,
        help="New destination directory (default: artifacts/benchmark_model).",
    )
    args = parser.parse_args()
    try:
        return export_bundle(args.output_dir.resolve())
    except FileExistsError:
        print(f"Output directory already exists. Choose a new --output-dir: {args.output_dir}", file=sys.stderr)
    except (OSError, RuntimeError) as error:
        print(f"Export failed: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
