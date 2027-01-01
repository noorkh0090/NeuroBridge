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
| `--published-ir` | — | Off | Load the published IR and fixture at 224 × 224 or 1024 × 576 |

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

## Export and reuse the benchmark model

```powershell
python experiments/04_export_benchmark_model.py
```

The default destination is `artifacts/benchmark_model/`. The output directory
must be new. In a checkout that already has the published bundle, use a
fresh destination to regenerate it.

```powershell
$exportDir = Join-Path $env:TEMP "neurobridge-model-$([guid]::NewGuid())"
python experiments/04_export_benchmark_model.py --output-dir $exportDir
```

Read `manifest.json` for tensor shapes, encoding, hashes, and validation
status. Load `model.xml` with its adjacent `model.bin`, select the target
device explicitly, and pass the raw `input.fp16` using the recorded shape.
Compare the output with `reference.fp16` using the [recorded tolerance](BENCHMARKS.md#portable-model-validation).
The exporter returns a nonzero status if either model fails validation.

## Native environment readiness

| Component | Checked on the benchmark machine |
|---|---|
| OpenVINO 2026.5.1 x64 | The installed Python package contains `include/openvino/openvino.hpp`, `include/openvino/c/openvino.h`, both C and C++ import libraries and DLLs in `libs/`, the IR frontend, NPU plugin, and `cmake/OpenVINOConfig.cmake`. |
| MSVC and Windows SDK | Visual Studio Community 2026, x64 MSVC 19.52.37029.0, and Windows SDK 10.0.26100.0. CMake selected this compiler and SDK. |
| CMake | 4.4.4 with the `Visual Studio 18 2026` x64 generator. Temporary C and C++ version probes compiled, linked, and reported the installed OpenVINO build. |
| Rust and Cargo | `rustc`, `cargo`, and `rustup` were absent from `PATH` and the standard user Rust locations. LLVM's `libclang.dll` 23.1.5 was present. |

Use the x64 MSVC and Windows SDK toolchain for a native Windows build. The
OpenVINO C++ CMake target `openvino::runtime` requires C++17. C consumers use
`openvino::runtime::c`. To find the installed CMake package, run
`python -c "from openvino.utils import get_cmake_path; print(get_cmake_path())"`
and pass the returned directory as `OpenVINO_DIR` when configuring. Native
executables need the matching runtime DLLs and target plugin dependencies
at execution time. [OpenVINO integration guide](https://docs.openvino.ai/2026/openvino-workflow/running-inference.html) · [OpenVINO system requirements](https://docs.openvino.ai/2026/about-openvino/release-notes-openvino/system-requirements.html)

The upstream Rust `openvino` crate wraps the C API through `openvino-sys`.
Use an x64 `x86_64-pc-windows-msvc` Rust toolchain with Cargo. The checked
`openvino-rs` v0.11.1 manifest declares Rust 1.80 as its minimum and its
release notes target OpenVINO 2026.4.1. Build-time linking on Windows uses
the matching `.lib` import libraries. The `runtime-linking` feature loads
the C API DLL at execution, with an explicit path available if discovery
fails. Regenerating the C bindings with bindgen uses libclang. Compatibility
between the Rust bindings and the installed 2026.5.1 DLLs remains untested
on this machine. [Rust Windows MSVC targets](https://doc.rust-lang.org/rustc/platform-support/windows-msvc.html) · [Upstream bindings](https://github.com/intel/openvino-rs/tree/v0.11.1) · [Upstream releases](https://github.com/intel/openvino-rs/releases/tag/v0.11.1)

## Build and run the native C++ validator

Run from the repository root with the x64 MSVC and OpenVINO environment
described above. The commands place build outputs in a temporary directory
and expose the OpenVINO DLLs to the validator process.

```powershell
$openvinoCmake = python -c "from openvino.utils import get_cmake_path; print(get_cmake_path())"
$openvinoLibs = Join-Path (Split-Path -Parent $openvinoCmake) "libs"
$nativeBuild = Join-Path $env:TEMP ('neurobridge-cpp-' + [guid]::NewGuid().ToString('N'))
cmake -S experiments/native/cpp -B $nativeBuild -G "Visual Studio 18 2026" -A x64 "-DOpenVINO_DIR=$openvinoCmake"
cmake --build $nativeBuild --config Release
cmake -E env "PATH=$openvinoLibs;$env:Path" (Join-Path $nativeBuild "Release\native_inference_validation.exe")
```

The executable takes no arguments. It reads `artifacts/benchmark_model/`
relative to the current directory, runs both resolutions on GPU and NPU,
and writes `results/native_validation_<UTC timestamp>.json`. It reports
compilation time, first synchronous inference latency, and numerical
agreement with the saved reference tensors. It exits with status 1 if
any case fails. After changing manifest tolerances, rebuild so CMake
refreshes the values used by the executable.

## Run the matched parallel benchmarks

Use the same CMake configuration above and build the separate performance
target in Release mode. From the repository root, run either implementation
using the published 224 × 224 or 1024 × 576 bundle. The default native
resolution is 224 × 224, with 10 seconds per scenario and four requests per
device. It accepts `--duration` from 0.1 to 3600 seconds and `--requests`
from 1 to 16. Ctrl+C stops both implementations after draining outstanding
requests. A completed native run saves `results/native_parallel_<UTC timestamp>.json`.

```powershell
cmake --build $nativeBuild --config Release --target native_parallel_benchmark
$nativeBenchmark = Join-Path $nativeBuild "Release\native_parallel_benchmark.exe"
$benchmarkArgs = @('--resolution', '224', '224', '--duration', '5', '--requests', '4')
python experiments/03_parallel_benchmark.py --published-ir @benchmarkArgs
cmake -E env "PATH=$openvinoLibs;$env:Path" $nativeBenchmark @benchmarkArgs
```

Use `'1024', '576'` as the resolution arguments for the larger fixture.
For paired measurements, omit `--telemetry`, alternate language order
between repeats, and wait for the system to cool between runs. Review the
[comparison protocol](BENCHMARKS.md#matched-c-and-python-comparison) for the
thermal conditions used in the recorded runs.

The corresponding read-only Windows counters can be inspected from a
separate PowerShell session. The high-precision temperature is in tenths
of a kelvin.

```powershell
Get-Counter '\Thermal Zone Information(*)\High Precision Temperature',
            '\Thermal Zone Information(*)\Throttle Reasons',
            '\Thermal Zone Information(*)\% Passive Limit' -Continuous
```

## Run the GPU/NPU interoperability probe

The Windows-only target uses the existing OpenVINO build configuration
and Windows SDK. From the repository root, reuse the `$nativeBuild` and
`$openvinoLibs` variables from the [native build commands](#build-and-run-the-native-c-validator).

```powershell
cmake --build $nativeBuild --config Release --target native_interop_probe
$interopProbe = Join-Path $nativeBuild "Release\native_interop_probe.exe"
cmake -E env "PATH=$openvinoLibs;$env:Path" $interopProbe
```

The probe takes no arguments. It checks the documented D3D12 NT-handle
and host virtual-address import paths, then runs three warm-up frames
and 24 measured frames at each resolution. It saves capability statuses
and staging measurements to `results/native_interop_<UTC timestamp>.json`.
A rejected optional import is a probe result. A staging failure returns
exit status 1 and records its error. See the [interoperability results](BENCHMARKS.md#gpu-and-npu-interoperability-and-host-staging)
for device and driver details.

## Upscale a still image

The experiment uses the checked-in ESPCN x2 ONNX release and the existing
Python packages OpenVINO, NumPy, and OpenCV (`cv2`). Model provenance,
the published SHA-256, and the [Apache-2.0 license](../artifacts/espcn_x2/LICENSE)
are in [artifacts/espcn_x2/](../artifacts/espcn_x2/). The repository's
original code and synthetic test images use its MIT license.

Run from the repository root. The second positional argument is the
parent output directory. `--reference` is optional and should point to
an aligned image with twice the input width and height. `--samples`
sets the timed iterations per method from 1 to 100 (default 12).
Use `--pipeline baseline` to reproduce the original color pipeline.
`--pipeline optimized` is the default. Both use the same model, reference
validation, and stage timing boundaries.

```powershell
python experiments/05_image_upscaling.py artifacts/espcn_x2/fixtures/320x180_input.png results --reference artifacts/espcn_x2/fixtures/320x180_reference.png
python experiments/05_image_upscaling.py artifacts/espcn_x2/fixtures/640x360_input.png results --reference artifacts/espcn_x2/fixtures/640x360_reference.png
```

Each invocation writes PNGs and `metrics.json` in a new timestamped
`upscaling_…` subdirectory. The model runs explicitly on NPU and GPU.
A GPU runtime error is recorded while the NPU and bicubic outputs remain
available. The experiment returns exit status 1 on NPU failure or a
failed numerical check. The input must decode as a still image within
the 1,048,576-pixel experiment bound. Static device compilation can
impose additional shape limits. Without a reference, the quality
fields are `null`.

To compare the pipelines, repeat a command above with
`--pipeline baseline --samples 36` and `--pipeline optimized --samples 36`.
Keep the same input and reference. The result reports retained buffer
sizes and the explicit chroma resize temporary. On Windows it also
records process working-set snapshots outside the timed loop. Reusable
400 × 224 references and their 200 × 112 inputs are in
[the quality fixture manifest](../artifacts/espcn_x2/quality/sources.json).

## Upscale an offline video

Use a local constant-frame-rate video supported by the installed OpenCV
FFmpeg backend. The experiment writes lossless FFV1 AVI video only. Audio,
variable frame timestamps, and mid-stream format changes are outside
the supported input contract. The GPU and NPU modes use the published
ESPCN model and require static compilation at the input dimensions.

```powershell
foreach ($device in 'npu', 'gpu', 'bicubic') {
    python experiments/06_video_upscaling.py artifacts/espcn_x2/video/motion_input.avi results --device $device
    if ($LASTEXITCODE -ne 0) { break }
}
```

Each run writes an AVI and `metrics.json` in a timestamped output
subdirectory. Processing throughput is wall-clock frames per second.
Encoded FPS is the playback rate read back from the file. Windows
telemetry is collected automatically. Metrics without valid samples have
unavailable status or null values. See the [original motion fixture](../artifacts/espcn_x2/video/README.md)
for the sequence and frame markers.

## Compare sequential and asynchronous NPU upscaling

Use the same local constant-frame-rate video in each run. `--sequential`
runs one synchronous request. `--queue-depth` accepts 1, 2, or 4 and
defaults to 2. `--no-encode` skips the writer while retaining decoding,
inference, color reconstruction, and ordered pixel checksums.

```powershell
$fixture = 'artifacts/espcn_x2/video/motion_input.avi'
python experiments/07_async_upscaling.py $fixture results --sequential --no-encode
python experiments/07_async_upscaling.py $fixture results --queue-depth 1 --no-encode
python experiments/07_async_upscaling.py $fixture results --queue-depth 2 --no-encode
python experiments/07_async_upscaling.py $fixture results --queue-depth 4 --no-encode
python experiments/07_async_upscaling.py $fixture results --queue-depth 4
```

Omit `--no-encode` to write and verify a lossless `npu.avi` at the
source playback rate. The output directory for each run includes
`metrics.json` with the processing FPS, latency percentiles, slot
memory, source and output hashes, and Windows resource samples.
Compare hashes across runs to check pixel and frame-order equivalence.
Ctrl+C stops submissions and drains outstanding requests before exit.
An interrupted run or an emergency stop can leave an incomplete
output directory without a completed measurement record. A reported
NPU compilation or execution failure stops the run.

## Run native capture on the built-in test window

Use an interactive Windows desktop with WGC and a hardware D3D11
device. The capture-only Release build uses the Windows SDK and can
be configured without OpenVINO.

```powershell
$build = Join-Path $env:TEMP 'neurobridge-window-capture'
cmake -S experiments/native/cpp -B $build -G 'Visual Studio 18 2026' -A x64 -DNEUROBRIDGE_CAPTURE_ONLY=ON
cmake --build $build --config Release --target native_window_capture
$capture = Join-Path $build 'Release/native_window_capture.exe'
& $capture --thermal-only
& $capture --test-window --width 640 --height 360 --fps 30 --seconds 3
```

Use 640 × 360 or 1280 × 720, 30 or 60 FPS, and a duration of two to
six seconds. `--lifecycle` changes to the other resolution mid-run and
closes the window at the end. `--output-dir` defaults to `results/`;
only a timestamped JSON record is written. Ctrl+C requests cleanup.
Keep the test window visible during measurement.

Leave at least 25 seconds between repetitions. Exit 4 indicates invalid safety counters
or an emergency stop. Stop on this code. The safety check requires
matching ACPI zones for high-precision and coarse temperature.
Throttle reasons and passive limits are optional. It records missing readings as
`null`. `--thermal-only` samples the counters without opening a window.

## Run the controlled live ESPCN experiment

Use the Release capture executable from the previous section and the
Python environment used for experiment 07. The bridge only attaches
to its own controlled 640 × 360 window. Select 30 or 60 FPS source
pacing and use `--queue-depth 1` or `--queue-depth 2` for NPU runs.

```powershell
$capture = Join-Path $env:TEMP 'neurobridge-window-capture/Release/native_window_capture.exe'
python experiments/08_live_upscaling.py --capture-exe $capture --mode capture --fps 30 --seconds 3
python experiments/08_live_upscaling.py --capture-exe $capture --mode bridge --fps 60 --seconds 2
python experiments/08_live_upscaling.py --capture-exe $capture --mode npu --fps 60 --queue-depth 2 --seconds 3
```

`capture` measures the native capture baseline. `bridge` measures
host transfer without OpenVINO inference. `npu` measures the full
pipeline through 1280 × 720 output-ready pixels in memory. Each run
writes a timestamped result directory containing the live metrics and
the native capture JSON. Keep the window visible and allow at least
25 seconds of cooldown between runs. Both guards enforce the [emergency policy](#practical-qualification).
Exit 4 means to stop the campaign and inspect the recorded safety
samples. Ctrl+C stops admissions and lets submitted requests finish
before releasing their buffers.

## Present the controlled live ESPCN output

Build both native targets with the same capture-only configuration.
Launch experiment 08 with `--presenter-exe` to open the separate
resizable DXGI output window. The ordinary experiment 08 commands
continue to run headless.

```powershell
$build = Join-Path $env:TEMP 'neurobridge-window-capture'
cmake -S experiments/native/cpp -B $build -G 'Visual Studio 18 2026' -A x64 -DNEUROBRIDGE_CAPTURE_ONLY=ON
cmake --build $build --config Release --target native_window_capture native_window_present
$capture = Join-Path $build 'Release/native_window_capture.exe'
$present = Join-Path $build 'Release/native_window_present.exe'
python experiments/08_live_upscaling.py --capture-exe $capture --presenter-exe $present --fps 60 --queue-depth 2 --seconds 3 --output-dir results/desktop_presentation
```

Use 30 or 60 FPS and queue depth 1 or 2. `--sample-image` saves
one controlled output image verified by GPU back-buffer readback.
`--simulate-present-stall` pauses
output consumption for 350 ms and resizes the window, then
resumes from the latest frame. Leave at least 25 seconds between
runs and keep the 95 C emergency stop enabled.
Close the output window or press Ctrl+C to stop. If shutdown
reports an unsettled inference request, keep its process alive
so the owned buffers remain valid until the runtime settles.
The mock request and presenter-timeout tests require no device
work. Run them with
`python -m unittest discover -s experiments/tests -p test_live_request_shutdown.py`.

## Terminal launcher

From PowerShell at the repository root, run `.\nb.cmd`. For bare `nb`,
activate the existing project environment with `.\.venv\Scripts\Activate.ps1`.
If scripts are restricted, use the local wrapper directly. No profile or
system PATH changes are needed. For a new or recreated environment, add
the local shortcut once before activation:

~~~powershell
if (!(Test-Path .venv\Scripts\nb.cmd)) { Set-Content -Encoding ascii .venv\Scripts\nb.cmd '@call "%~dp0..\..\nb.cmd" %*' }
~~~

| Command | Action |
| --- | --- |
| `nb help` | Show shortcuts |
| `nb build` | Configure if necessary and build Release capture, presentation and fused color with x64 Visual Studio and CMake |
| `nb check` | Import dependencies, check executable presence, model digest, SIMD and fused DLL. No inference. |
| `nb list` | Show local titles, handles, client sizes without capture |
| `nb` | Select a numbered window, or press R to refresh or Q to quit |

Only start after [controlled qualification](GAMING_TESTS.md#first-manual-trial).
Supported clients are 1024x576, 1280x720, 1360x768, 1366x768, 1600x900 and
1920x1080. The display fits the current monitor mode within 1920x1080 with
nearest-pixel aspect rounding. Match the desktop mode to the panel before
comparing. The launcher does not change display settings. Native-size clients
bypass automatically. Unsupported clients are rejected without resizing.

1. Native exits without opening capture, inference or a presenter.
2. Spatial defaults to 30/s, depth one and 10 seconds. D3D11 copies the client on GPU and
   DXGI scales for presentation. No NPU or host image readback.
3. NPU Detail Balanced Q1 requires a 1280x720 client. It predicts luma
   from a 640x360 copy and blends a limited correction into the original
   720p image. DXGI performs the final stretch.
4. Performance Q2 overlaps two independent requests. Both Detail choices use
   phase pacing, early demand, direct BGR and the experimental 20 ms freshness
   check. Neither permits inference fallback. Choose 30, 45, 60 or explicit
   0 for uncapped research. Spatial offers the same rates with strict spacing.
5. Advanced retains legacy NPU research on 1280x720 or 1600x900 only.
   Confirm the full internal 2x workspace before proceeding. Standard, fused
   color, direct BGR and combined remain selectable. Early admission is opt-in.

Confirm with Y. Ctrl+Alt+F10 ends capture. Ctrl+C interrupts. Allow 25 seconds
between cases. Window titles stay local. Review the session section of metrics.json
even on interruption. See [qualification](GAMING_TESTS.md#first-manual-trial).

## External game mode

Use the menu above. Equivalent spatial command for the running controlled source:

~~~powershell
python -B experiments/08_live_upscaling.py --window-title "NeuroBridge capture test" --input-resolution 1280x720 --spatial --processing-cap 30 --seconds 10 --stats
~~~

For NPU Detail replace `--spatial` above with `--detail`. For both paths use
`.\nb.cmd benchmark` and select one 1280x720 source on a monitor supporting
1920x1080. Confirm with Y. The launcher runs Spatial then Detail at Q1,
cap 30, ten seconds each with a 25-second cooldown. Keep the scene and
foreground window stable. It checks geometry and owner again before each
case and stops on cancellation, failed checks or incomplete runs.
`results/comparison_*/comparison.json` retains each available session and
links to local raw records. Inspect status, sample coverage, thermal labels,
display dimensions and verification before comparing. No automatic retries.
Native bypass has no instrumented pipeline. Measure game frame times independently.

### Performance matrix

With the Release build current, run one command from the repository root.

~~~powershell
.\nb.cmd benchmark --performance
~~~

Keep a 1080p-capable primary monitor and the automatically created fixture
in focus. The launcher closes each source before the 25-second cooldown.
Budget at least 220 seconds plus setup. Ctrl+Alt+F10 stops capture and
Ctrl+C cancels the sequence. Failures stop the run without retries.

* Throughput requests a 120 Hz fixture, with Q2 at 30, 45, 60 and uncapped.
* Practical requests 60 Hz with Spatial, Balanced and Performance all
  phase-paced at cap 30. All cases use 720p input, 1080p presentation
  and ten seconds of measurement. No game is launched.

Inspect `results/performance_*/comparison.json`. Compare requested Hz,
successful fixture paint returns per second and WGC dequeues per second
separately. A source or compositor shortfall can hide runtime capacity.
Use the linked per-case records for verification and incomplete cases.

### Controlled overlap benchmark

Build with `.\nb.cmd build` after updating. From the repository root run

~~~powershell
.\nb.cmd benchmark --overlap
~~~

This starts only the owned 60 Hz fixture, selects its window by PID and
title, then cleans it up. Use a 1080p-capable primary display and keep
the source active. Detail Phase runs 720p to 1080p at cap 30 for ten
seconds per case, with 25 seconds between cases. A uses existing Q1,
B uses early demand Q1, C uses early demand Q2. Ctrl+Alt+F10 exits
capture. Ctrl+C cancels including cooldown. A source exit, emergency,
failed verification or incomplete case ends the comparison without retry.

Read `results/comparison_*/comparison.json` and linked session records.
The experimental runtime flags are `--detail --phase-pacing --processing-cap 30
--overlap-demand --queue-depth 2`. Omit the last option and value for Q1.
This historical comparison retains the 50 ms input limit. Add `--fresh-input`
to a standalone overlap command to reproduce the new menu limit.

### Phase pacing

After rebuilding Release, select the same active 720p controlled source
on a 1080p-capable desktop with one command:

~~~powershell
.\nb.cmd benchmark --pacing
~~~

Run Spatial strict then phase, followed by Detail strict then phase.
Each uses 10 seconds, Q1 and cap 30, with 25 seconds between cases.
For the [controlled source](GAMING_TESTS.md#controlled-qualification)
use `--seconds 180` instead of 45 to cover setup and cooldown. The source
watchdog stays active. The launcher never starts a game. Keep the scene
moving and comparable. Ctrl+C cancels. Normal benchmark keeps strict spacing.

Review each case in comparison.json. Session pacing uses in-window Present
returns for mean intervals and population SD jitter. For timed captures,
the native opportunities array holds up to 4096 rows of dequeue ID,
relative ns, decision and Spatial return ns (zero when unavailable).
The loss counter counts 30 Hz bins with dequeues but no attempt, excluding
bins with no observed input. Decisions describe the first blocking check.
Incomplete traces cannot establish loss totals. Compare useful rate,
age tails, system CPU, busiest NPU engine, readback efficiency and drops.
Require at least 28 useful/s plus repeatable acceptable latency and resource
costs before adoption. A single fixed-order comparison is exploratory.

### Legacy ESPCN research flags

Without `--spatial` or `--detail` the research script keeps the old fixed 2x path.
The output-resolution assertion refers only to the internal reconstruction.
The game presenter caps display independently.

| Option | Contract |
| --- | --- |
| `--window-title` | Unique case-insensitive title from the list. No substring selection. Enables the separate borderless output and Release paths. |
| `--input-resolution` | Required client size, 640x360, 960x540, 1280x720 or 1600x900. Alias for `--size`. |
| `--output-resolution` | Optional assertion of 1280x720, 1920x1080, 2560x1440 or 3200x1800 respectively. Never changes the model scale. |
| `--processing-cap` | 0 (legacy default uncapped), 30, 45 or 60. Spatial and Detail require an explicit rate. |
| `--queue-depth` | 1 by default, or 2. |
| `--seconds` | 2 to 60. Omit for continuous operation. |
| `--fused-color` | Opt in to the AVX2/FMA3 reconstruction DLL. |
| `--direct-bgr` | Independently select BGR24-v1 capture. Both switches off keeps RGB24 and OpenCV reconstruction. |
| `--stats` | Print the available summary at exit. Missing values show as n/a. |

Ctrl+Alt+F10 requests a normal stop during capture. Registration failure
aborts startup. Ctrl+C interrupts, including during setup. Source closure
ends capture. A resize exits with code 5. Minimization, lost visibility
or no surfaces for three seconds can end the session with code 7.
Restore the source and explicitly select it again. See
[measurement boundaries](ARCHITECTURE.md#external-game-presentation).

## Upscale a selected window

Build both Release targets as described above. Open the source
application, then run the launcher from an interactive PowerShell
session. The list is local. Choose a visible source window by
number, or press Enter to cancel. The native presenter is a
separate resizable window.

```powershell
$build = Join-Path $env:TEMP 'neurobridge-window-capture'
$capture = Join-Path $build 'Release/native_window_capture.exe'
$present = Join-Path $build 'Release/native_window_present.exe'
python experiments/08_live_upscaling.py --capture-exe $capture --presenter-exe $present --select-window --queue-depth 2
```

`--window-handle` accepts an explicit HWND for a known test source.
`--size WIDTHxHEIGHT` can require an exact client size.
Omitting it uses the measured client size. This prototype preserves
the static shape throughout the run and supports visible content
from 16 × 16 through 1920 × 1080 within a 1,048,576-input-pixel
budget, with a specific exception for 1600x900. Device compilation and warm-up determine whether a shape
is supported. External benchmark sessions run for 2-60 seconds. Queue depths
1 and 2 remain available. External windows supply their own pacing.

If the source changes size, the program reports the new size and
ends the session with code 5. Launch again to validate the new
shape. Closing the source ends the session. Closing the output or
pressing Ctrl+C interrupts capture and settles active requests.
Exit 4 indicates unavailable thermal safety readings or a thermal
stop. The output title reports software submission rate and
dequeue-to-submission time. Physical display timing is unavailable.

To validate with a separate controlled application, run
`python experiments/tests/validate_external_window.py --capture $capture --presenter $present normal`.
The harness only launches and selects its own fixture and reports
actual results in `results/external_window_validation/`.

## Troubleshooting

| Symptom | Check |
|---|---|
| `ModuleNotFoundError` for OpenVINO or NumPy | Compare `Get-Command python` and `python -m pip show openvino numpy`. Invoke the verified interpreter directly if another environment is active. |
| A probe property is unavailable | Read the other property lines and the inference result. Optional property queries can fail independently. |
| GPU or NPU is missing, or the execution device check fails | Run the probe and check the available and reported execution devices. Preserve the exact OpenVINO error when reporting the issue. |
| Compilation or allocation fails for a large configuration | Retry with the default shape and request count to distinguish a device or environment issue from configuration-specific limits. |
| The parallel table shows `n/a` for a latency percentile | Inspect `latency_samples_at_or_above_10s` in the JSON. Percentiles whose rank falls beyond the histogram's finite buckets are unavailable. |
| No JSON was saved | Check the exit status, the printed error, and write access to `results/`. An incomplete parallel run exits before saving the comparison. |
| The native executable cannot load an OpenVINO DLL | Run it with the process-local DLL path shown in the native build commands. Use the DLL directory from the installation selected at configure time. |
| The native validator cannot find the IR or fixture files | Run from the repository root and check that both resolution folders are present under `artifacts/benchmark_model/`. |

For device-specific property and configuration details, see the official
[GPU device guide](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/gpu-device.html)
and [NPU device guide](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html).

## Continuous operation

Run from the repository root in a local Windows graphics session with the
pinned model cached. Rebuild both programs together. No game starts here.

~~~powershell
cmake -S experiments/native/cpp -B build -G "Visual Studio 18 2026" -A x64 -DNEUROBRIDGE_CAPTURE_ONLY=ON
cmake --build build --config Release --target native_window_capture native_window_present
python experiments/launch.py --depth 1 --presentation windowed
~~~

Select the numbered source. The console prints physical WGC input and
2x model output dimensions. The visible client may be smaller. Use depth
2 for two in-flight requests or add the option pair --presentation borderless
in place of --presentation windowed for a frameless preview at the primary
screen origin. It is neither topmost nor a mouse passthrough overlay.
Keep the source accessible. The launcher requests source focus once.
If Windows declines, activate the source yourself. The output does not
request activation. Use the console for Ctrl+C, especially in borderless mode.

The launcher supplies --select-window --continuous to experiment 08.
Explicit --seconds, snapshots and stall simulation are excluded in this
mode. Omitting --continuous keeps the bounded defaults. A change in size
ends capture (5). Minimization, hiding, loss of owner or a frame gap over
three seconds ends the session (7). Static windows can also hit this timeout.
Restore and select again. Closing output or Ctrl+C returns 130 and may leave
only partial counters. Closing the source finishes normally. No automatic
retargeting or desktop fallback occurs. Stop if protected content is blank.

Run the controlled matrix before any manual gaming trial.

~~~powershell
python -m compileall -q experiments
python -m unittest discover -s experiments/tests
python experiments/tests/validate_stability.py --build build/Release
~~~

The harness uses a separate animated source at 60 target FPS. For each
duration (10, 30, 60 s) it tries 640x360 and 960x540 at depths 1 and 2.
Each case has its own start gate and the first failure stops progression.
Inspect the timestamped results under results/continuous. Do not run with
Python assertions disabled. With valid thermal counters, repeat lifecycle
checks individually, substituting normal, odd, chooser, resize, source-close,
output-close, interrupt, or mismatch for minimize. Stop on a safety hold.

~~~powershell
python experiments/tests/validate_external_window.py --capture build/Release/native_window_capture.exe --presenter build/Release/native_window_present.exe minimize
~~~

Exit 4 includes missing safety counters. Require
valid Thermal Zone Information high-precision and coarse readings
in the current session. Never override the guard.

### Diagnosing a thermal stop

Check the current session before any workload. Use the same Python that
imports OpenVINO and OpenCV. The capture-only CMake configuration above
does not require the OpenVINO C++ package.

~~~powershell
Get-Counter -ListSet 'Thermal Zone Information' | Select-Object -ExpandProperty PathsWithInstances
Get-Counter '\Thermal Zone Information(*)\*' -MaxSamples 5
build/Release/native_window_capture.exe --thermal-only --output-dir results/continuous/local
~~~

Inspect `thermal_instances`, `pdh_last_status_hex` and every telemetry row.
Expect 0x800007d2 for array sizing and success on the subsequent read.
Missing, inconsistent or stalled required readings and emergencies stop admissions. Retain the result.

The matrix sleeps at least 25 seconds after each success and checks the
watchdog once before launching each case. Use at least the same
cooldown between separate lifecycle commands. The
interrupt and minimize cases exercise windowed and borderless continuous
operation respectively. Use only the owned fixture and leave the keyboard
and mouse idle during focus checks.

### CPU comparison and frame pacing

targets. The native presenter needs neither DLL at runtime. After checking
the watchdog the CPU test runs a short fixed synthetic
valid samples the CPU test runs a short fixed synthetic
comparison without device inference. It writes results/color_cpu_*.json.

~~~powershell
cmake --build build --config Release --target conversion_Od conversion_O2 native_window_present native_window_capture
python experiments/tests/benchmark_color.py
python -m unittest discover -s experiments/tests
~~~

Experiment 08 accepts `--processing-cap 30` or `--processing-cap 45`
in NPU mode. The default 0 leaves processing uncapped. Use the following command only
with reliable readings and after cooling. It uses only the separate
animated fixture. Stop on an emergency or failed watchdog.

~~~powershell
python experiments/tests/validate_stability.py --pacing --build build/Release --output-dir results/pacing
~~~

This mode targets depth 2, where output loss was measured. It tries 30,
45 and uncapped at 640x360 before 960x540 for each of 10, 30 and 60 s.
Without --pacing the existing two-depth benchmark remains available.
Review throttle reasons and passive limits for potential timing bias.

### Practical qualification

Windows 07, live NPU and supervised research workloads require the ACPI
watchdog. HWiNFO Sensors with Shared Memory Support adds optional CPU
diagnostics. Missing or stale SM2 readings leave CPU coverage unavailable.
Keep ACPI zones separate from CPU temperatures. Stop at 95 C on any monitored
temperature, on a current critical temperature alert or if the required
watchdog fails. Ctrl+C still interrupts work. There is no separate cool-start
threshold or thermal pacing override. Keep the original requested cap.
Use the [single-arm procedure](../research/OPTIMIZATION_SUMMARY.md) first.
If Windows returns error 2, check that the feed is published in the
current session. See the [HWiNFO settings discussion](https://hwinfo.com/forum/threads/shared-memory-cannot-be-turned-back-on-free-version-file-not-found.7617/).
The native thermal-only probe checks ACPI separately. It cannot establish
NPU readiness by itself.

After a safe cooldown, with both Release targets built, use the owned
fixture and leave keyboard focus on the source.

~~~powershell
python experiments/tests/validate_stability.py --practical 720 --build build/Release --output-dir results/practical
~~~

Each stage runs 30 then 45 admissions/s, each at depth 1 then 2.
All cases must pass before progressing from 10 to 30 to 60 s.
The harness checks foreground and keyboard focus and the borderless
window style. Compare queue edges, expired frames and working sets in
the JSON. At least 25 s separate cases. Any nonzero exit blocks progression.
The validator records `validation_passed` after a successful child exit.
Report performance with the `thermal_screen` label even when throttling
occurs or optional telemetry is unavailable. Neither condition rejects a result.
Only after safe 720p validation, use `--practical 1080` for the independent
960x540 suite if thermal conditions permit.

### Adaptive scheduling research

Run `python -B research/experiments/adaptive_simulation.py` for deterministic
software replay. Use `--windows-only` for just the per-second supplement.
For an authorized, safely gated experiment 08 NPU command add
`--queue-depth 2 --adaptive`. Omit `--adaptive` for fixed scheduling.
A processing cap of 30 or 45 sets the adaptive ceiling, otherwise it is 60.
Early admission remains opt-in. Check the current watchdog before work.

## Offline latency report

Live NPU runs write `latency_breakdown` inside metrics.json after drain.
Rebuild capture and presentation together for the extended fields. The
offline reader requires only Python and the original sibling JSON files.
From the repository root, reproduce one recorded case without opening devices.

~~~powershell
$case = 'results/pacing/stability_20261212T055900.035864Z/10s_640_q2_cap30/external_window_20261212T055926.512721Z_b230fd'
python -B experiments/latency_report.py "$case/metrics.json"
~~~

Read `software_latency_budgets` for dequeue through successful Present
return and `submission_interval_budgets` for consecutive return spacing.
Each reports within-budget count and denominator at 30, 45 and 60 FPS.
The comparison uses the exact reciprocal rate before rounding. Useful
submission FPS counts distinct successful in-window IDs over measurement
seconds. Latency and interval distributions use retained history. Session
drop counts include stale frames, so avoid counting them twice.

Mean, median, nearest-rank p50/p95/p99, maximum and sample count are in
each populated new distribution. For even counts the median averages
the middle pair while p50 takes the lower one. Empty distributions are
null. Older aggregates lack some fields. Review run status and thermal
coverage before interpretation. See [boundaries](ARCHITECTURE.md#frame-latency-instrumentation).

## Admission wait diagnostics

Experiment 08 accepts two independent options, both off by default.
Use `--wait-diagnostics` to include the latest 2048 decisions in
`admission_waits` in metrics.json. Use `--recheck-expired-deadline` only
for the experimental arm of a capped comparison. Uncapped operation has
no pacing deadline. Keep diagnostics identical across arms and follow
the existing qualification gates.

For [offline comparisons](BENCHMARKS.md#phase-37-expired-wait-comparison)
run `python -B research/experiments/admission_waits.py` from the root.
This creates timestamped synthetic JSON without opening devices.

## Phase 39 qualification commands

Prepared only. Do not run during this phase. On Windows x64 build the
Release targets and verify the installed NumPy CPU flags include AVX2 and
FMA3. The live launcher loads the DLL from build/Release relative to the
repository. It accepts `--fused-color` in NPU mode at the four game sizes,
Q1 or Q2. Without that flag the original OpenCV path remains selected.

~~~powershell
cmake --build build --config Release --target fused_color_test native_window_capture native_window_present capture_color_test
python -B research/experiments/test_integrated_color.py
~~~

Future supervised qualification requires fresh authorization and the
[existing gates](#practical-qualification). Use one command at a time.
Each screen uses the owned 60 Hz external source, 640x360 to 1280x720,
borderless presentation, pinned ESPCN NPU LATENCY, fixed Q1, cap 30,
10 seconds and no scheduler candidates. Stop on failure. Label observed throttling
and incomplete coverage. Allow at least 25 s between cases.

~~~powershell
# A
python -B experiments/tests/validate_stability.py --screen control --build build/Release --output-dir results/native_runtime
# B
python -B experiments/tests/validate_stability.py --screen fused-color --build build/Release --output-dir results/native_runtime
# C
python -B experiments/tests/validate_stability.py --screen direct-bgr --build build/Release --output-dir results/native_runtime
~~~

Only after B and C independently qualify against A, compare D against the
best individual arm. This sequencing is an operator requirement.

~~~powershell
# D
python -B experiments/tests/validate_stability.py --screen direct-bgr+fused-color --build build/Release --output-dir results/native_runtime
~~~

Use AB/BA and AC/CA. Inspect each attempt, metrics, presentation and capture
JSON. Require exact sample pixels against the independent synchronous path,
ordered IDs, original hash, NPU-only execution, expected mailbox and
postprocessing labels, focus and clean child exit. Compare useful in-window
submissions/s, dequeue-to-return software age and its tail, interval budgets,
postprocessing, stale and other drops, CPU samples, working-set growth and
request bytes. External source paint age and scanout remain unavailable.
Require repeatable benefits beyond run variation without quality, pacing
or stability regression. See [readiness](../research/OPTIMIZATION_SUMMARY.md#phase-39-readiness).
