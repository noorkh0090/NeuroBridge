"""Report OpenVINO device properties and verify inference on the Intel NPU."""

import platform
import sys
from time import perf_counter

import numpy as np
import openvino as ov
from openvino import opset13 as ops


def report_device(core: ov.Core, device: str) -> None:
    print(f"\n{device}")
    for name in (
        "FULL_DEVICE_NAME",
        "DEVICE_ARCHITECTURE",
        "SUPPORTED_PROPERTIES",
        "OPTIMIZATION_CAPABILITIES",
        "INFERENCE_PRECISION_HINT",
    ):
        try:
            value = core.get_property(device, name)
        except RuntimeError as error:
            print(f"  {name} unavailable: {error}")
        else:
            print(f"  {name}: {value}")


def verify_npu(core: ov.Core) -> None:
    shape = (1, 1, 8, 8)
    image = ops.parameter(shape, np.float16)
    kernel = np.ones((1, 1, 3, 3), dtype=np.float16)
    features = ops.convolution(image, kernel, [1, 1], [0, 0], [0, 0], [1, 1])
    model = ov.Model([ops.relu(features)], [image], "npu_probe")

    started = perf_counter()
    compiled = core.compile_model(model, "NPU")
    compile_seconds = perf_counter() - started
    devices = compiled.get_property("EXECUTION_DEVICES")
    if not devices or any(device.split(".")[0] != "NPU" for device in devices):
        raise RuntimeError(f"Unexpected execution devices: {devices}")

    inputs = np.arange(-32, 32, dtype=np.float16).reshape(shape)
    windows = np.lib.stride_tricks.sliding_window_view(inputs, (3, 3), axis=(2, 3))
    expected = np.maximum(windows.sum(axis=(-2, -1), dtype=np.float32), 0)
    request = compiled.create_infer_request()
    started = perf_counter()
    result = request.infer(inputs)
    inference_ms = (perf_counter() - started) * 1_000
    output = result[compiled.output(0)]
    if output.shape != expected.shape or not np.array_equal(output, expected):
        raise RuntimeError("NPU output did not match the expected convolution and ReLU.")
    print(f"\nNPU inference passed on {devices}.")
    print(f"Compilation: {compile_seconds:.3f} s")
    print(f"First synchronous inference latency: {inference_ms:.3f} ms")
    print(f"Verified output: shape={output.shape}, dtype={output.dtype}")


def main() -> int:
    print(f"Python: {platform.python_version()} ({sys.executable})")
    print(f"OpenVINO: {ov.__version__}")
    try:
        core = ov.Core()
        devices = core.available_devices
        print(f"Available devices: {', '.join(devices) or 'none'}")
        for device in devices:
            report_device(core, device)
        if not any(device.split(".")[0] == "NPU" for device in devices):
            raise RuntimeError("OpenVINO did not discover an NPU.")
        verify_npu(core)
    except RuntimeError as error:
        print(f"Hardware validation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
