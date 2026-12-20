# Optimization audit and qualification

## Follow-up at 5098e22

The [Detail candidate](../docs/ARCHITECTURE.md#experimental-720p-npu-detail)
is opt-in for controlled comparison with Spatial. The only local trained
SR checkpoint identified was ESPCN. Intel's OpenVINO
`src/plugins/intel_npu/tests/functional/behavior/dynamic_host_pipeline/espcn_x2_model.hpp`
generates weights. It is unsuitable for restoration. The bundled
`src/common/low_precision_transformations/src/depth_to_space.cpp` matches
a Multiply input for quantization handling. It does not calibrate the
FP32 checkpoint. Retain FP32 ports and avoid assuming the compiler's
internal precision. FP16 ports would add host conversion and rounding,
and calibrated INT8 needs representative data and verified device lowering.
The [previous analysis](INTEL_ARCHITECTURE.md) and clamp results below
offer no evidence that these would remove the dominant convolution work.
Channel pruning would require new quality evidence. The reduced-area branch
keeps the weights and source pixels while avoiding oversized reconstruction.
See [results and open targets](../docs/BENCHMARKS.md#npu-detail-feasibility).

## Historical audit

Reviewed through 81d039c on research/native-runtime. The engineering workflow
(phase 24, 8ee34fb) requires an independent reference and a measured benefit.
**Keep the production control. No candidate from phases 24–31 has a qualified
live speedup. Gaming remains deferred.** No fresh hardware or sensor run was
part of this audit.

## Evidence and disposition

**Earlier measurements already in the control.** In the [12-sample CPU
comparison](../results/color_cpu_20261212T055623.881226Z.json), 1080p
BGR packing averaged 15.96 ms with /Od, 2.03 with /O2 and 0.69 with
/O2 plus SSSE3. LUT/merge reconstruction averaged 12.71 versus 15.26 ms
with equal pixels. Keep these paths. Reject the [strip variant](../results/color_cpu_20261212T055557.573072Z.json)
at 21.75 versus 16.21 ms. Compiler flags explain part of the gain.
[Historical live traces](EXPERIMENTS_AND_BENCHMARKS.md) show inference,
postprocessing, presenter contention and overwritten work. Reduced admissions
and different builds prevent ranking the new candidates with those traces.

| Phase and experiment | Evidence and limitations | Decision |
|---|---|---|
| 25 [tensor ownership](experiments/tensor_ownership.py) | A0 binds separate application FP32 input/output per slot. A1 obtains fresh request views before binding. Host tests cover shape, type, strides, independent storage, changing frames and corrupt output. [Throttling](../results/native_runtime/ownership_20261217T185413.198524Z.json) blocked device work. | Keep A0. A1 needs real writable views, callback timing and exact sequential output at Q1 before Q2. |
| 26 [early readback](../results/native_runtime/admission_sim_20261217T190103.986004Z.json) | Simulation only. Across 54 cases readbacks fell from 7,560 to 3,295 (56.4% skipped), admissions from 3,559 to 3,287. A demand signal can race withdrawal. Native capture drains old surfaces and the mutex protects the single latest publication. | Opt-in only. Check starvation, age and useful submissions before crediting saved work. |
| 27 [direct BGR and scratch reuse](../results/native_runtime/color_verify_20261217T191009.393390Z.json) | Exact software pixels including odd sizes, padded rows and corruption controls. BGR24-v1 has a distinct mapping and avoids consumer channel reversal. Packed mailbox size stays fixed. Per-slot reconstruction storage fell 35,020,800 → 23,961,600 bytes at 640 and 78,796,800 → 53,913,600 at 960 (31.58%). | Direct BGR opt-in. Keep scratch reuse isolated. It relies on non-overlapping scratch lifetimes within one slot. No measured DRAM traffic, RSS or time saving. |
| 28 [adaptive admission](../results/native_runtime/scheduling_20261218T064630.970985Z.json) | 18 s simulation, useful outputs/s Q1 33.22, Q2 36.78, adaptive 28.56. Adaptive made nine changes, missed 42 deadlines versus Q2's 63 and matched its 60 ms p95 age. Shrinking the limit leaves active requests owned until retirement. | Reject default adoption. Fixed scheduling wins useful throughput on this trace. Preserve the Q2 opt-in for research. |
| 29 [NPU context host tensors](../results/native_runtime/remote_host_software_20261218T070030.973803Z.json) | A2 uses the NPU context host allocator with 4,608,000 logical FP32 bytes/slot at 640. Real host arrays with simulated device calls cover binding and reuse. [Emergency hold](../results/native_runtime/remote_host_20261218T070304.951907Z.json) at ACPI 95.05 C with CPU feed missing. | Isolated. Driver allocation, alignment, internal copies and latency remain unknown. |
| 30 [cross-adapter heap](../results/native_runtime/cross_adapter_20261218T081918.416328Z.json) | [Default-resource import](../results/native_interop_20261211T141230.777173Z.json) failed with 0x78000004. The placed-resource heap alternative validates bounds and handles in software. Producer completion precedes synchronous consumption. Retain tensors, resource and heap until completion. [Gate blocked](../results/native_runtime/cross_adapter_20261218T082438.234369Z.json). | Reject the failed resource path on this stack. Retain host staging. Dual heap import, visibility and physical zero-copy remain unverified. |
| 31 [ESPCN clamp](../results/native_runtime/espcn_clamp_20261218T083820.068845Z.json) | Moving clipping ahead of the subpixel permutation matched 2,995,200 tail values and four tiny moving HUD frames exactly, SSIM 1 against control. The 1.6% smaller IR retains 4.881/10.982 GMAC at 640/960. Middle convolution dominates at 87%. [Device gate blocked](../results/native_runtime/espcn_clamp_20261218T084307.133499Z.json). | Preserve the pinned model. Full-resolution compiled numerics, precision, fusion and timing remain open. |

## Software regression procedure

From the Windows repository root with the existing x64 MSVC, SDK, CMake
and project Python environment, stop at the first nonzero exit. Use the
installed Visual Studio generator. Build before discovery so the color
test DLL matches the checkout.

~~~powershell
cmake -S experiments/native/cpp -B build -A x64 -DNEUROBRIDGE_CAPTURE_ONLY=ON
cmake --build build --config Release --target native_window_capture native_window_present capture_color_test fused_color_test
$ov = python -B -c "from openvino.utils import get_cmake_path;print(get_cmake_path())"
cmake -S experiments/native/cpp -B build/heap -A x64 "-DOpenVINO_DIR=$ov"
cmake --build build/heap --config Release --target native_interop_probe native_inference_validation native_parallel_benchmark
python -B -m unittest discover -s experiments/tests
python -B -m unittest discover -s research/experiments
$libs = Join-Path (Split-Path -Parent $ov) 'libs'
cmake -E env "PATH=$libs;$env:Path" build/heap/Release/native_interop_probe.exe --heap-self-test
~~~

Audit outcome on 2026-12-18 using existing build trees: six Release targets
built, 44 + 32 tests passed, software heap check passed with 65,536 host bytes
and zero device patterns. No benchmark timings were collected. The
[code audit](../docs/CODE_AUDIT.md) describes the guard and shutdown tests.

## Hardware qualification procedure

The [first controlled 720p screen](../docs/BENCHMARKS.md#720p-rgb24-qualification)
stopped before launch. RGB24 remains the control and Direct BGR remains opt-in.
For future supervised work apply [safety gates](../docs/USAGE.md#practical-qualification)
before any case, including the first. Keep at least 25 s between cases.
Stop on a failed watchdog, emergency, error or invalid output. Retain partial evidence.
Report matched results with their telemetry labels. Missing optional CPU samples or
throttling limit attribution without invalidating performance or correctness.
A clear screen alone cannot certify
fresh firmware, causality or thermal equivalence. Check the actual sample
intervals, power, CPU and ACPI histories across arms. Short research probes
can remain feasibility-only, particularly when samples include setup.

1. Run one baseline with the controlled external 60 Hz source, 640×360 to
   1280×720, borderless, Q1, fixed cap 30, RGB24, application tensors and the
   original ESPCN. The live CLI still defaults to uncapped Q1. The cap here
   is a test condition. Use one command per arm and inspect its result.

~~~powershell
python -B experiments/tests/validate_stability.py --screen control --build build/Release --output-dir results/native_runtime
~~~

2. Change only the screen name to `direct-bgr`. If successful, complete the
   reverse pair, candidate then control. Preserve revision, builds, model
   hash, driver, foreground source, size, cap and load. Inspect each
   timestamped attempt, metrics, native capture and presentation JSON.
   Require NPU-only execution, exact independent synchronous sample pixels,
   ordered IDs, balanced drops, correct dimensions, focus and child exit.
   Report paired changes in host reformat time, dequeue-to-submit p50/p95/p99,
   processing and submission rates, pacing, expired frames, CPU and working
   set. Record power and device utilization only where valid. Submission
   cannot establish scanout or input-to-photon latency.
3. Test `early-admission` separately against RGB24 control in the same order
   only if readback waste matters. Compare received, rejected, read back,
   converted, published, accepted, completed and submitted counts. Reject
   savings that cost useful cadence, raise tail age or cause starvation.
4. Defer isolated [color timings](experiments/color_memory.py) and
   [ownership trials](experiments/tensor_ownership.py) until the corresponding
   stage warrants it. Keep setup, warm-up, useful work and drain separate.
   Require changing inputs and negative controls. Test A1 before A2 and Q1
   before Q2. Heap import and clamp require independent staged and original
   controls respectively. Never combine unqualified candidates.
5. Keep the control if paired changes disagree or fall within repeat variation.
   Require a repeatable benefit without quality, resource or latency regression.
   Before any readiness change, complete [10, 30 and 60 s stability and
   lifecycle checks](../docs/USAGE.md#practical-qualification) for the exact
   configuration, including interruption, source closure, queue age, memory
   growth and orphan checks. The single-arm screen cannot qualify a new
   default. Qualify 1080p independently.

## Phase 39 readiness

Readiness describes code eligibility. All live execution remains subject
to the safety gates. The [timing stop](../docs/BENCHMARKS.md#phase-38-color-fusion)
describes only that attempt.

| Path | Classification | Evidence or restriction |
|---|---|---|
| Original RGB24 A0 | READY FOR CONTROLLED TEST | First control, original scheduler and color |
| Direct BGR | READY FOR CONTROLLED TEST | Matched BGR24-v1 mapping required |
| Fused color | READY FOR CONTROLLED TEST | Offline equality on both sizes, AVX2/FMA3 and matching DLL required |
| Early admission | RESEARCH ONLY | Demand can reduce admissions and change age |
| Expired deadline recheck | RESEARCH ONLY | Production incidence unknown, simulated tail risk |
| Adaptive scheduler | RESEARCH ONLY | Separate Q2-only experiment |
| Relaxed deadline recovery | REJECTED | Violates minimum spacing |
| Request-owned A1 and context-host A2 | RESEARCH ONLY | No verified live bindings or device benefit |
| Default-resource sharing | REJECTED | Import failed on this stack |
| Cross-adapter heap | BLOCKED | Dual import, visibility and device correctness unverified |

Fused color and Direct BGR meet at packed BGR8. The latter saves no
additional slot bytes. Scratch-only reuse overlaps the fused storage
plan and cannot be added. Keep A0 ownership, host staging and fixed
admission throughout A–D. No zero-copy claim. Follow the [commands](../docs/USAGE.md#phase-39-qualification-commands).
Before a monitored manual game trial, check current safety and qualify the
chosen individual configuration and complete the controlled 10/30/60 s
stability and lifecycle checks. Combined optimization and 1080p are optional.
