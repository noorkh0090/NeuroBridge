# Usage

Run commands from the repository root in PowerShell. The recorded experiments
use Windows, Python 3.14.7, OpenVINO 2026.5.1, and NumPy. Use an interpreter
that already has the required packages. Verify the executable as well as the
packages because a different Python or virtual environment can resolve first
on `PATH`.

```powershell
Get-Command python
python --version
python -m pip show openvino numpy
python -c "import openvino as ov; print(ov.__version__); print(ov.Core().available_devices)"
```

## Run the experiments

```powershell
python experiments/01_hardware_probe.py
python experiments/02_npu_stress_test.py --duration 2 --resolution 224 224 --requests 4
python experiments/03_parallel_benchmark.py
python experiments/03_parallel_benchmark.py --duration 1.5 --resolution 192 128 --requests 2
```

The [hardware probe](../experiments/01_hardware_probe.py) takes no arguments.
Its key outputs are the discovered devices, the NPU execution-device check,
the first synchronous inference latency, and the numerical verification.
The [stress test](../experiments/02_npu_stress_test.py) requires an NPU.
The [parallel benchmark](../experiments/03_parallel_benchmark.py) requires both
GPU and NPU and runs three scenarios in order. Its console table compares
standalone and concurrent throughput, mean latency, and p95 latency per device.
The degradation column uses positive values for lower throughput or higher
latency. `n/a` means the value could not be computed.

Both benchmarks accept these arguments and provide `--help`.

| Option | NPU stress default | Parallel default | Accepted values |
|---|---:|---:|---|
| `--duration SECONDS` | 30 | 10 | 0.1–3600, including fractional seconds |
| `--resolution WIDTH HEIGHT` | 224 224 | 224 224 | Both dimensions multiples of 4 from 32 to 1024 |
| `--requests COUNT` | 4 | 4 | Integer from 1 to 16 per device |
| `--telemetry` | — | Off | Enable Windows resource sampling in the parallel benchmark |

Duration is the submission window for the stress test and the measurement
window **per scenario** for the parallel test. The default parallel run has
30 seconds of measurement, plus compilation, warm-up, and time to drain
in-flight requests. Accepted argument ranges describe the CLI. Successful
compilation and allocation still depend on device and plugin capabilities.

To reproduce the [recorded NPU request-count calibration](BENCHMARKS.md#npu-request-count-calibration),
keep the shape and duration fixed and run the request counts in sequence.

```powershell
foreach ($requestCount in 1, 2, 4, 8) {
    python experiments/02_npu_stress_test.py --duration 5 --resolution 224 224 --requests $requestCount
    if ($LASTEXITCODE -ne 0) { break }
}
```

### Windows telemetry

Run the same configuration with and without the flag to compare observed
performance. Both commands use a 10-second window per scenario.

```powershell
python experiments/03_parallel_benchmark.py --resolution 1024 576 --duration 10 --requests 4
python experiments/03_parallel_benchmark.py --resolution 1024 576 --duration 10 --requests 4 --telemetry
```

The enabled run adds top-level `telemetry.metrics` with units, sources, and
availability. Under each scenario, `telemetry.samples` holds the timestamped
values and `telemetry.summary` reports the valid sample count, minimum,
mean, and maximum. Missing readings are `null`. Use a window longer than one
second to allow time to prime rate counters and collect the first sample.
The [benchmark notes](BENCHMARKS.md) describe the observed differences and
counter coverage.

## Results and stopping

Both benchmarks print the path to a new timestamped JSON file in
[results/](../results/). These files are tracked in Git for external review.
To stop a run, press Ctrl+C. Both benchmarks stop submitting and drain work
already in flight. The NPU stress test writes a partial result if measurement
started, with `interrupted` set to `true`. The parallel benchmark saves a result
after all three scenarios complete. An interruption exits with status `130`.

## Troubleshooting

| Symptom | Check |
|---|---|
| `ModuleNotFoundError` for OpenVINO or NumPy | Compare `Get-Command python` and `python -m pip show openvino numpy`. Invoke the verified interpreter directly if another environment is active. |
| A probe property is unavailable | Read the other property lines and the inference result. Optional property queries can fail independently. |
| GPU or NPU is missing, or the execution device check fails | Run the probe and check the available and reported execution devices. Preserve the exact OpenVINO error when reporting the issue. |
| Compilation or allocation fails for a large configuration | Retry with the default shape and request count to distinguish a device or environment issue from configuration-specific limits. |
| The parallel table shows `n/a` for a latency percentile | Inspect `latency_samples_at_or_above_10s` in the JSON. Percentiles whose rank falls beyond the histogram's finite buckets are unavailable. |
| No JSON was saved | Check the exit status, the printed error, and write access to `results/`. An incomplete parallel run exits before saving the comparison. |

For device-specific property and configuration details, see the official
[GPU device guide](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/gpu-device.html)
and [NPU device guide](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html).
