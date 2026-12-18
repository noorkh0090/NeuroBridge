# Experiments and benchmark evidence

See the [phase 24-31 audit](OPTIMIZATION_SUMMARY.md) for current decisions,
qualification gates and software checks. Earlier records retain the safety
policy in effect when collected.

## Tensor ownership experiment

The [standalone comparison](experiments/tensor_ownership.py) targets the possible
shadow copies described in [request allocation](INTEL_ARCHITECTURE.md).
The [2026-12-17 record](../results/native_runtime/ownership_20261217T185053.082403Z.json)
stopped on the first passive sample. HWiNFO SM2 returned WinError 2. ACPI alone
could not satisfy the gate. No inference, device correctness or speed comparison
was possible. A [second passive check](../results/native_runtime/ownership_20261217T185413.198524Z.json)
after HWiNFO startup detected throttling before any workload. One sample cannot
establish the cause or duration. A0 remains the baseline pending device validation.

When safe and authorized, run `python -B research/experiments/tensor_ownership.py`.
Each depth uses A0/A1 then A1/A0 with 25 seconds between cases, a fresh passive
check and separate NPU LATENCY compilation per case. Q2 requires all Q1 cases
to succeed. Flag thermal throttling when comparing performance.
Both arms use the pinned ESPCN and the same five seeded 640×360 BGR inputs.
A0 binds application FP32 tensors. A1 obtains both tensors from a new request.
The shared scratch layout mirrors OptimizedBuffers without its tensor allocations.
Recheck that layout if the production workspace changes.

Request setup covers creation and tensor acquisition or binding. Eight warm-up
frames compare input Y, output Y and 1280×720 BGR exactly with a separate blocking
request using the sequential color path. A corrupted pixel must fail comparison.
The 96-frame measured batch includes final retirement. Ready latency starts before
preprocessing and ends after live postprocessing. Submission overlaps the callback
interval. Output access times obtaining a view, with pixel consumption in postprocessing.
Process CPU uses one logical core as 100%. Only in-window telemetry samples count.
Short windows may have none. Pointer stability cannot establish zero-copy.

Software checks passed with `python -B research/experiments/test_tensor_ownership.py`
(six tests) and `python -B -m unittest discover -s experiments/tests -p "test_*.py"`
(30 tests). Simulated requests use host tensors and repeated pixels in place of
model computation. They check changing frames, both depths, storage isolation,
fresh binding behavior, mismatch detection and fail-closed gates.

See [references](references.md) for versions and path prefixes. The Intel examples and tests below were inspected as source. No test was run during this study. Numerical results come from bundled Intel material or pre-existing NeuroBridge records.

## Intel results that are actually present

**Published data bundled in O.** `docs/sphinx_setup/_static/benchmarks_files/data/graph-data-ov.json` contains 469 rows. The table reads zero-based records directly, with the original throughput unit FPS and latency in ms. Empty cells remain unavailable. None of the platform labels contains 125H. These rows lack a per-row runtime build, driver, thermal history and raw repetitions. The active documentation in `docs/articles_en/about-openvino/performance-benchmarks.rst` 25–30 points readers to Model Hub. Treat the static payload as historical.

| Row | Core Ultra 7 155H device | Model | FP16 throughput | INT8 throughput | INT8 latency |
|---|---|---|---:|---:|---:|
| 104 | NPU only | MobileNet V2 | 1354.14 | — | — |
| 116 | iGPU only | MobileNet V2 | 1380.22 | 1308.56 | 1.35 |
| 106 | NPU only | ResNet-50 | 394.18 | 771.77 | 1.61 |
| 120 | iGPU only | ResNet-50 | 408.42 | 558.48 | 2.37 |

Throughput and latency are separate modes. No row establishes ESPCN performance, simultaneous execution or power efficiency on the target. The adjacent OVMS and GenAI files cover different workloads.

**Published engineering cases.** O `G/docs/ocl_perf_guide/README.md` 11–18 defines evidence labels. Chapter `09-general-lessons-for-new-kernels.md` 26 onward labels a causal FP16 DG2 attention prefill case measured, with head size 128 and 4096 tokens. It reports 126.7 to 4.25 ms and a 4.52 ms reference. Reducing unrolling relieved register pressure. Chapter `02-memory-io-prefetch-barriers.md` 133 reports a B70 case where 256 GRF eliminated spilling but timing worsened from 9.57 to 14.12 ms. These are author-reported examples with different hardware and arithmetic. They motivate testing occupancy and memory access together. Neither ratio predicts a pixel pipeline gain.

## Reusable Intel experiments

All paths in this section refer to O. Test names identify checks supplied by Intel. **No corresponding pass log was established.** `N/tests/functional/README.md` 11–16 explicitly documents driver-flavor skips. Runtime support, build headers and disabled-test configuration can change coverage.

| Source and entry point | Experiment supplied | What it can establish if run correctly |
|---|---|---|
| `samples/cpp/benchmark_app/main.cpp` 952–967, 1241–1254, 1303–1318 and `tools/benchmark_tool/openvino/tools/benchmark/benchmark.py` 72–102 | Static inference-only eligibility, first inference, timer reset, asynchronous dispatch and drain. Python also has `inference_rate_delay`. | A device-only baseline. Match the completion window, hint and request count before comparing numbers with B. |
| `samples/cpp/benchmark_app/remote_tensors_filling.cpp` 228–235, `samples/cpp/hello_remote_tensor/main.cpp` 65–110 | NPU Level Zero host tensor input in one tool. GPU device memory and explicit copy completion in another. | Two device-specific examples. The GPU sample's context bridge relies on an Intel extension. Neither runs the entire GPU → NPU chain. |
| `N/tools/compile_tool/main.cpp` 525–539, `N/tools/single-image-test/README.md`, `N/tools/protopipe/README.md` 2–4, 237–260 | Compile/export, single-image accuracy, multi-stream scenario simulation using OpenCV G-API. | Separate startup and inference, then compare competing streams. Example configuration and illustrative output are insufficient as measured local results. |
| `N/tests/unit/npu/ze_graph_ext_wrappers_test.cpp` 54–88 and `N/tests/functional/behavior/compiled_model/blob_compatibility.cpp` | Reject inconsistent ranks and ABI overflows, exercise blob compatibility. | Validate metadata and errors before trusting an imported executable. |
| `N/tests/functional/internal/utils/zero/zero_mem_pool_tests.cpp` 97–256 and `behavior/remote_tensor_tests/remote_run.cpp` under the functional suite | Parallel allocation reuse, destruction and context isolation, host tensor continuity. | Adapt the lifetime cases to repeated frame-slot reuse and shutdown. |
| `N/tests/functional/behavior/remote_tensor_tests/dx12_remote_run.cpp` 49–85, 211–275 and `G/tests/functional/remote_tensor_tests/dx12_remote_run.cpp` 43–48, 69–105, 182–230 | Each plugin separately imports a handle from a shared cross-adapter heap, with placed resources and changing tensors. GPU test requires OpenCL 3.0 headers. | A different candidate from B's default resource. An inference that throws no error provides weaker evidence than checking changing output patterns from a verified producer. |
| GPU suite above, `dx11_nthandle.cpp` 169–200, `dx12_nthandle.cpp` 169–238, `l0_remote_tensor_tests.cpp` 29–59, `ze_remote_tensor_tests.cpp` 14–28 | NT-handle copies, aligned host memory and runtime/context matching. | Distinguish resource handles from heap handles. Runtime checks can skip. |
| `G/tests/unit/dynamic_execution/zero_copy_output_test.cpp` 37–51 and NPU `dma_buf_remote_run.cpp` in the suite above | USM-dependent output substitution and Linux buffer sharing. | Neither establishes Windows cross-device texture sharing. |
| `tests/memory_tests/README.md`, `tests/stress_tests/README.md`, `N/tests/functional/shared_tests_instances/behavior/ov_infer_request/perf_counters.cpp` | Memory, repeated execution and profiling coverage. | Separate allocation growth, process working set and profiling overhead. A performance-counter test supplies no frame rate by itself. |

The NPU `CheckRemoteTensorSharedBuf` case at lines 225–232 explicitly expects ordinary `data()` access on its imported remote tensor to throw, while binding and inference should succeed. Do not assume the CPU color pipeline can write that object directly. In `N/tools/protopipe/src/simulation/dummy_source.cpp` 44–64, the source counts missed ticks and can advance to the next scheduled tick. B's latest-frame mailbox instead admits the freshest eligible completed frame. Compare age and skipped work separately when studying either policy.

## Local measurements on the project machine

**B1, matched synthetic CNN.** [Run order and eight raw file names](../results/native_python_comparison_20261211T134043.774347Z.json). Two runs per language and shape, reversed order, identical published FP16 IR and inputs, four requests per device, throughput hint, five seconds per scenario. Means below use completed callbacks inside the shared window, with drain excluded. Latency spans submission to callback. Compilation and warm-up were separate.

| Shape and device | Python alone / concurrent req/s | Release C++ alone / concurrent req/s | Python mean ms alone / concurrent | C++ mean ms alone / concurrent |
|---|---:|---:|---:|---:|
| 224×224 GPU | 2124.6 / 1916.2 | 2182.7 / 1965.4 | 1.856 / 2.045 | 1.815 / 2.026 |
| 224×224 NPU | 5807.2 / 3896.8 | 5813.8 / 3928.9 | 0.675 / 0.990 | 0.682 / 1.008 |
| 1024×576 GPU | 216.0 / 185.9 | 206.8 / 180.2 | 18.469 / 21.447 | 19.293 / 22.113 |
| 1024×576 NPU | 450.7 / 312.7 | 451.3 / 314.2 | 8.836 / 12.739 | 8.841 / 12.706 |

The concurrent NPU loss at 1024×576 is about 30% in both languages, derived from the paired means. The data cannot allocate that loss among memory traffic, power budgeting, scheduling or driver work. There is no Rust comparison.

**B2, interop.** [Initial](../results/native_interop_20261211T141201.763634Z.json) and [repeat](../results/native_interop_20261211T141230.777173Z.json). GPU.0 OpenCL accepted the 64 KiB D3D12 default-heap resource NT handle. NPU.0 returned `ZE_RESULT_ERROR_INVALID_ARGUMENT` (0x78000004). The same-handle producer → consumer test therefore did not run. Both devices accepted shared page-aligned CPU VA input with two patterns. The UMA adapter reported cache-coherent UMA false.

| FP16 RGB shape | Bytes | GPU → host mean / p95 ms, first → repeat | Host → NPU mean / p95 ms, first → repeat |
|---|---:|---|---|
| 640×360 | 1,382,400 | 0.263 / 0.377 → 0.278 / 0.458 | 0.064 / 0.088 → 0.081 / 0.132 |
| 1280×720 | 5,529,600 | 0.701 / 0.801 → 0.663 / 0.831 | 0.370 / 0.462 → 0.358 / 0.517 |

Each shape/run verified 27 frames including three warm-ups. The 24 timed samples measure blocking tensor copy calls into staging and Level Zero host memory. These times exclude inference and do not isolate bus activity. This is a different format and path from WGC readback and FP32 luma.

**B3, quality and bounded concurrency.** [Five-image evaluation](../results/espcn_pipeline_evaluation_20261211T150842.609048Z.json) and [benchmark tables](../docs/BENCHMARKS.md) report higher ESPCN NPU PSNR and SSIM on all five controlled references. For the neon corridor, bicubic scored 23.721 dB / 0.85327 and ESPCN 25.111 dB / 0.88486. Reconstructed detail, HUD legibility and temporal consistency on unknown content remain open.

[Offline validation](../results/async_upscaling_validation_20261211T184136.798624Z.json) used a 90-frame 640×360 source without encoding. Means across two repetitions are shown. End-to-end spans decode entry through postprocess. The p95 column averages two reported bucket percentiles.

| Mode | Processing frames/s | Mean / p95 ms | Slot MiB |
|---|---:|---:|---:|
| Sequential | 44.51 | 21.00 / 24.75 | 34.06 |
| Q1 | 46.93 | 19.70 / 23.70 | 34.06 |
| Q2 | 91.66 | 20.07 / 24.10 | 68.12 |
| Q4 | 111.41 | 33.15 / 39.60 | 136.23 |

**B4, CPU control.** [Selected synthetic comparison](../results/color_cpu_20261212T055623.881226Z.json) at 1920×1080, 12 samples. Mean BGR packing took 15.96 ms with /Od, 2.03 with /O2 and 0.69 with /O2 plus SSSE3. The LUT/merge color path took 12.71 versus 15.26 ms, with byte agreement. [Earlier strips](../results/color_cpu_20261212T055557.573072Z.json) regressed to 21.75 versus 16.21 ms. Release flags explain a substantial part of the packing improvement.

**B5, live controlled window.** [Pacing campaign](../results/pacing/stability_20261212T055900.035864Z), per-case `external_window_*/metrics.json`. One 10-second Q2 trial each. The requested cap could be reduced to 15 by thermal policy. All six report equal output-ready and submission rates and zero presentation drops. Drops before acceptance include deliberately skipped work.

| Input / requested cap | Ready and DXGI calls accepted per second | Pre-accept drops | Reduced admissions | Mean pre / inference / post ms | Mean dequeue → ready ms |
|---|---:|---:|---:|---:|---:|
| 640×360 / uncapped | 49.7 | 1 | 0 | 0.89 / 9.55 / 4.48 | 16.57 |
| 640×360 / 30 | 21.4 | 274 | 56 | 1.41 / 16.77 / 5.21 | 36.31 |
| 640×360 / 45 | 25.4 | 197 | 54 | 1.13 / 14.04 / 4.92 | 32.88 |
| 960×540 / uncapped | 28.9 | 134 | 54 | 3.05 / 30.76 / 10.94 | 54.15 |
| 960×540 / 30 | 19.2 | 263 | 55 | 2.41 / 26.42 / 9.67 | 50.80 |
| 960×540 / 45 | 19.8 | 233 | 55 | 2.48 / 26.96 / 10.23 | 53.22 |

For [960 uncapped](../results/pacing/stability_20261212T055900.035864Z/10s_960_q2_cap0/external_window_20261212T060311.031397Z_b29ec0/metrics.json), two verification samples matched the independent synchronous path exactly. The resource summary spans 12 samples around the run. Mean system CPU was 17.33%, Python's busiest NPU engine 60.69%, package power 28.52 W, peak Python working set 622,596,096 bytes. Python GPU engine data was unavailable. The historical guard reduced admissions after 8.57 seconds of unchanged ACPI readings at 64.05 °C. Equal values alone cannot establish firmware freshness.

The [presentation record](../results/pacing/stability_20261212T055900.035864Z/10s_960_q2_cap0/external_window_20261212T060311.031397Z_b29ec0/presentation.json) has 290 samples including drain, 289 submissions in-window. Mean native mailbox copy, conversion, upload call and Present were 0.561, 1.181, 0.961 and 0.333 ms. Dequeue → Present return mean / p50 / p95 / p99 was 57.92 / 56.28 / 78.66 / 87.50 ms. GPU completion, physical display and input-to-photon delay remain unknown.

[Earlier 960 Q2](../results/continuous/stability_20261212T052318.697549Z/10s_960_q2/external_window_20261212T052322.698013Z_1638a4/metrics.json) reported 39.6 ready and 29.5 submissions/s, 83 overwrites plus 18 busy writes, 13.17 ms postprocessing and 18.01 ms native conversion in its sibling presentation record. Compiler, color path, admission and thermal conditions changed. These two traces cannot isolate one optimization.

**B6, safety exclusions.** The [30-second attempt](../results/continuous/stability_20261212T052318.697549Z/30s_960_q2/external_window_20261212T052736.496762Z_9d82c0/metrics.json) stopped at 97.05 °C, with cancellation rejected and terminal confirmation recorded. The later [720p Q1 cap-30 preflight](../results/practical/720p_q1_cap30_20261212T103522.459965Z/idle.json) started no workload. Its [sample](../results/practical/720p_q1_cap30_20261212T103522.459965Z/cooldown.json) recorded 89.93 °C average core, 101 °C core max and package, active throttling, ACPI 96.05 °C and unavailable RPM. Current temperatures remain unknown. No qualification or game readiness follows from these results.

### Adaptive admission replay

The 1024×576 NPU contention result above motivates testing variable service
times. GPU counters cannot identify rendering pressure. Following Intel
Protopipe's missed-tick handling (snapshot O, `src/plugins/intel_npu/tools/protopipe/src/simulation/dummy_source.cpp`,
lines 52–65), discard elapsed opportunities and pace from the last admission.
No catch-up credits accrue. The replay uses a 1 ms grid, independent synthetic
request times of 8–55 ms plus 2 ms overhead, ordered retirement, latest-only
mailboxes, a 16 ms consumer, a two-second stall and a one-second source gap.
The source moves between 30, 60 and 120 Hz. Early demand can miss a tick
because the source runs first. Tick quantization and idealized overlap
limit extrapolation. [Results and decision](../docs/BENCHMARKS.md#adaptive-scheduling-and-thermal-guard)
retain fixed scheduling. No GPU utilization signal drives admission.

### Phase 29 — Three ownership modes

For a separately authorized safe campaign run
`python -B research/experiments/tensor_ownership.py --remote-host`.
Without the flag the original A0/A1 comparison remains available.
A2 binds both FP32 tensors from the NPU default context. Unsupported
allocation, access or binding ends the experiment without substitution.
A0, A1, A2 then reverse order at Q1 precede the same Q2 sequence.
Each case has a new gate and at least 25 seconds between cases.

Logical input and output occupy 921,600 and 3,686,400 bytes per slot.
The test checks natural alignment, strides, writability and disjoint storage
and reports 64-byte and 4096-byte alignment without storing addresses.
Setup separates context, request, pair allocation or retrieval, and binding.
A1 retrieval may allocate lazily. Driver allocations remain unknown.

Ten checked warm-ups rotate five changing images through each slot.
Compare normalized Y, output Y and final BGR with a separate blocking
A0 request, sharing preprocessing. An intentional pixel flip must fail.
Two untimed copies precede ten timed host probes per case using preallocated
arrays. These measure view access and optional NumPy staging, outside the
direct preprocessing and reconstruction path. Inference latency runs from
submission to callback. Useful throughput counts 96 ordered output-ready
frames over the full batch including drain. Final slot values are checked
after timing. Intermediate timed frames are not individually compared.
Process CPU is normalized to one core. Working sets include reference
storage and runtime overhead. Short cases may lack in-window telemetry.
See [validation](../docs/BENCHMARKS.md#phase-29--npu-remote-host-memory).

### Shared heap feasibility protocol

Use the [native setup](../docs/USAGE.md) to set `$openvinoCmake`, then run
from the repository root in PowerShell.

```powershell
cmake -S experiments/native/cpp -B build/heap -G "Visual Studio 18 2026" -A x64 "-DOpenVINO_DIR=$openvinoCmake"
cmake --build build/heap --config Release --target native_interop_probe
python -B research/experiments/cross_adapter.py --blocked-by results/native_runtime/remote_host_20261218T070304.951907Z.json
```

Without arguments the launcher only runs the native software controls.
The recorded command links the prior stop without reading sensors.
For a future independently cleared run only, use
`python -B research/experiments/cross_adapter.py --hardware`.
The parent requires fresh passive gates before each case, waits 25 seconds
between cases and checks the live guard before granting work over stdin.
An emergency stop, failed required telemetry, interruption or a failed control ends the pair.
Closing input prevents further grants. An outstanding synchronous call
must return before cleanup. A wedged driver can therefore delay shutdown.

A0 uses GPU remote output → host staging → NPU host-visible input. A1
binds the same heap handle to GPU output and NPU input. Both use LATENCY
and the same FP16 [1,32768] add-one graph twice. Change the signed integer
pattern on every iteration. Compare every output with the analytical
input plus two, exactly representable in FP16. A0 also checks the intermediate
plus one. Two warm-ups and six samples reuse one allocation. Timing covers
each blocking inference and A0's combined copies separately. It excludes
gate messages, setup, pattern generation and verification. This is a
feasibility probe, insufficient for an adoption decision on performance.
See [results](../docs/BENCHMARKS.md#cross-adapter-heap-feasibility).

### ESPCN clamp experiment

[Script](experiments/espcn_clamp.py) and [two static IR pairs](experiments/clamp_ir/)
derived from [ESPCN x2 release 1.0.0](../artifacts/espcn_x2/provenance.json)
under the [original license](../artifacts/espcn_x2/LICENSE).
The only functional edit replaces DepthToSpace → max(0,x) → min(1,x)
with Clamp(0,1) → DepthToSpace. A scalar function commutes with this
fixed permutation. NCHW input, depth-first mode, block size two and
FP32 weights are preserved. The clip still processes 4HW values.

Run `python -B research/experiments/espcn_clamp.py` to reload and check
the committed candidate. The initial export used
`python -B research/experiments/espcn_clamp.py --export --blocked-by results/native_runtime/cross_adapter_20261218T082438.234369Z.json`.
Export requires absent destination files. It uses ov.serialize to avoid
default weight compression. XML node IDs can vary across exports.
The report includes file hashes and original versus candidate graph data.

The OpenVINO reference evaluator could evaluate both tails, but failed on
the first Convolution of the complete original. The software check therefore
compares the imported and reloaded tails with a separate NumPy permutation
and clipping oracle at both static sizes. A small second check reads each
graph's own weights and biases into the same NumPy cross-correlation and
Tanh implementation. This shared prefix can mask a common error. Separate
tail evaluations feed sequential and live BT.601 reconstruction with cubic
chroma and unchanged rounding. Require exact finite Y, BGR and consecutive
frame differences. Reject stale or corrupt output, including subpixel swaps.
These are software comparisons, not full-resolution compiled inference.

Only for a future authorized, safely gated campaign, `--npu` runs a fixed-order
screen at each resolution. It requires fresh passive readings and 25 seconds
between arms. It stops at 95 C or on required telemetry failure, mismatch or device
substitution. Four changing frames warm up each arm. Compare against stored
blocking baseline Y and BGR, then time 24 synchronous requests on the last
preprocessed frame. Throughput excludes preprocessing and reconstruction.
Working sets include reference storage. This single pair cannot establish
repeatability. Retain production until matched replicated device evidence
shows a useful improvement with exact output.

## Phase 35 — End-to-end latency instrumentation

The [latency audit](../docs/ARCHITECTURE.md#frame-latency-instrumentation)
and [six archived cases](../docs/BENCHMARKS.md#phase-35-latency-replay)
separate queue residence, host calls, callback timing, submission pacing
and software age. Deterministic tests exercise reversed completion, bounded
slot ownership, missing data, invalid ordering, rollover and exact budgets.
No thermal policy or default changed.

Next, when separately authorized and safe, measure the unchanged 720p
RGB24 Q1 cap-30 control with the new trace. Compare mailbox residence
and submit-to-callback on the same late and on-time IDs before choosing a
candidate. Check observer overhead against a matched uninstrumented build.
Keep the [qualification gates](OPTIMIZATION_SUMMARY.md#hardware-qualification-procedure).

## Phase 36 — Deadline scheduling

Run the [virtual experiment](experiments/deadline_simulation.py) from the
repository root. It creates a new timestamped JSON file under
`results/native_runtime/`. These commands use no device execution.

~~~powershell
python -B research/experiments/deadline_simulation.py
python -B -m unittest discover -s experiments/tests
python -B -m unittest discover -s research/experiments
~~~

The [340 comparisons](../docs/BENCHMARKS.md#phase-36-virtual-admission)
retain relative scheduling. Strict absolute scheduling cannot recover
late admissions under the same minimum interval. Relaxation violates
spacing. Latest successful publication is already the input policy.
The [control flow audit](../docs/ARCHITECTURE.md#phase-36-admission-audit)
identifies a possible 10 ms fallback when eligibility changes between
checks. Its real incidence is unknown.

Next, only after approval and safe qualification, compare a fixed 720p
Q1 cap-30 RGB24 control against a single change that rechecks eligibility
once when the pacing deadline expires between checks. First instrument
wait reasons, deadline slack and acknowledgement state in bounded traces
and verify the change offline. Keep timeout fallback on genuine blocking.
Use the same 60 Hz fixture and matched alternating runs. Require exact
pixels, zero spacing violations, no spin, stable useful submissions and
lower paired mailbox and software-age tails. Preserve all existing gates.

## Phase 37 — Expired wait recheck

The [wait audit](../docs/ARCHITECTURE.md#phase-37-admission-waits) and
[offline comparisons](../docs/BENCHMARKS.md#phase-37-expired-wait-comparison)
support keeping a single optional retry. The baseline stays unchanged.
The two unittest discovery commands above passed 58 and 37 tests.
Native components did not change. No hardware runs were performed.

When independently authorized and safe, first count expired waits and
their actual duration on the controlled 720p fixed RGB24 Q1 cap-30 baseline.
If material, alternate baseline and retry with identical diagnostics,
60 Hz source, 10-second windows, gates and cooldowns. Check exact pixels,
ordered completion, no short spacing, CPU and wake rates, useful submissions
and tail age. Reject activation if the edge is rare or tail costs persist.

## Phase 38 — Direct BGR reconstruction

[Audit and allocation table](MEMORY_TRAFFIC.md) and [exactness results](../docs/BENCHMARKS.md#phase-38-color-fusion).
The following commands built and checked the isolated Windows x64 candidate
on MSVC with AVX2 and FMA3. The two suites passed 58 and 39 tests.

~~~powershell
cmake --build build --config Release --target fused_color_test
python -B research/experiments/fused_color.py
python -B -m unittest discover -s experiments/tests
python -B -m unittest discover -s research/experiments
~~~

The separate `python -B research/experiments/fused_color.py --timing`
attempt stopped at the safety gate. Do not retry this failed gate.
For a future authorized, safe comparison, use two warm-up pairs and eight
alternating timed pairs per size with preallocated buffers and identical
inputs, separating cases by at least 25 s. Record operating conditions. Require
exact pixels and repeatable median and tail improvements before considering
integration. Check real archived model luma when available. Current scope
leaves the production path unchanged.

## Phase 39 — Fused color integration

The [integrated test](experiments/test_integrated_color.py) uses real
host tensors and simulated completions. [Results](../docs/BENCHMARKS.md#phase-39-integrated-verification)
support controlled testing only. The four [Release targets](../docs/USAGE.md#phase-39-qualification-commands)
built and the Phase 38 unittest commands passed 58 and 41 tests.
No timing retry, hardware qualification or game was launched.

## Phase 40 — Controlled comparison blocked

One passive readiness check using the live Guard and passive_gate stopped
on missing CPU telemetry. [Recorded findings](../docs/BENCHMARKS.md#phase-40-controlled-ab-qualification).
No retry or simulation. For a newly authorized [A/B sequence](../docs/USAGE.md#phase-39-qualification-commands)
begin with A. Apply the current [comparison policy](../docs/ENGINEERING_WORKFLOW.md#experiment-gates).

## Phase 42 controlled hardware attempt

The four [Release targets](../docs/USAGE.md#phase-39-qualification-commands)
built successfully. The pinned SHA-256 matched, the AVX2/FMA3 check passed,
the reconstruction DLL loaded and OpenVINO 2026.5.1 discovered Intel AI Boost.
Python 3.14.7 unittest discovery passed 57 tests in experiments/tests and
41 in research/experiments. The [control preflight](../docs/BENCHMARKS.md#phase-42-controlled-npu-comparison)
stopped at 101 C before inference. No comparison qualified.

## Phase 43 optional diagnostics

[One passive observation](../docs/BENCHMARKS.md#phase-43-sensor-identity)
identified two separate CPU package channels. The current emergency prevented
both benchmark arms. No prior stop or throttle flag was used as a gate.
