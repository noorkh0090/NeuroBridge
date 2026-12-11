An experimental framework for NPU-powered frame generation and AI acceleration using low-latency GPU–NPU interoperability and asynchronous processing.

## Hardware validation and NPU stress test

From the repository root, use the interpreter with OpenVINO installed. The
validated environment uses Python 3.14.7 and OpenVINO 2026.5.1.

```powershell
python -m pip show openvino
python experiments/01_hardware_probe.py
python experiments/02_npu_stress_test.py --duration 2 --resolution 224 224 --requests 4
```

The probe checks a convolution and ReLU against a known output. It reports
compilation time separately from the wall-clock latency of the first synchronous
inference call. Both experiments target `NPU` directly and verify the compiled
model's execution device.

The stress test uses a synthetic FP16 CNN with four convolution layers. Set
`--duration` in seconds (default 30, range 0.1–3600), `--resolution WIDTH HEIGHT` (default
224 × 224, multiples of 4 from 32 to 1024), and `--requests` (default 4,
range 1–16). Compilation and warm-up are timed separately. Throughput is completed
requests divided by measured wall time, including the drain of in-flight requests.
Latency runs from submission with an idle request slot to its completion callback.
Percentiles use 0.1 ms histogram buckets and report the bucket's upper edge.
A percentile at or above the 10 s histogram limit is recorded as `null`.

Timestamped JSON benchmark results under `results/` are intentionally tracked in
Git for external review.
Ctrl+C stops submissions, drains in-flight requests, and saves partial measurements
if measurement has started. For a contention comparison, repeat the same game
scenario with and without the stress test. Collect game frame times and power
externally over the measurement window.

[OpenVINO NPU device documentation](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html) ·
[OpenVINO AsyncInferQueue API](https://docs.openvino.ai/2026/api/ie_python_api/_autosummary/openvino.AsyncInferQueue.html)
