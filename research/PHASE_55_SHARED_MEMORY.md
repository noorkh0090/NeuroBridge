# Phase 55 — Actual shared GPU and NPU execution

## Experiment and reproduction

```powershell
.\nb.cmd research55
```

Requires the project venv with OpenVINO including C++ headers and CMake files, NumPy, CMake and the x64 Windows C++ toolchain. Builds Release, checks the original heap software controls, compiles Phase 54 HLSL offline and launches a bounded suite without games. Eight cases separated by 25 s, including compilation, warm-ups and paired short blocks inside each case. Ctrl+C ends the suite at a Python boundary. The existing ACPI emergency monitor and optional CPU diagnostics remain active. A supervisor signals the native stop flag on a failed guard. A request exceeding 3 s stops admissions and drains to terminal completion before resources can die. No assumed support for cancellation. A permanently hung driver may still block shutdown.

[Native execution](experiments/phase55/bridge.cpp) reuses the [original probe helpers](../experiments/native/cpp/interop_common.hpp) extracted from [interop_probe.cpp](../experiments/native/cpp/interop_probe.cpp), the [Phase 54 custom heap](PHASE_54_RENDER_SAVINGS.md) design and existing [renderer](experiments/phase54/render.cpp). [Python orchestration](experiments/phase55/suite55.py) follows the [earlier guarded comparison](experiments/cross_adapter.py). No default-heap or resource-handle retry, model training, WGC or runtime integration.

* A and B run GPU then NPU (GN). C and D reverse them (NG). E runs GPU, NPU and GPU (GNG) with separate input and return edges. Each device adds one using an independently compiled static FP16 OpenVINO graph, latency hint, explicit remote context and execution-device check. Shape is [1,1,rows,columns]. RGB-equivalent payloads flatten three FP16 values per pixel into columns. No color transform, texture filtering, learned denoising or super-resolution. Host endpoints are identical across pairs.
* Staging uses a GPU remote tensor, ordinary host tensor and NPU context host allocation. Two synchronous application copies per link, including the reverse direction. This is the historical control, not a lower bound on all staging designs. Shared links import an NT **heap** handle at offset zero as GPU BUFFER_FROM_HANDLE and NPU SHARED_BUF with the proper input/output role. CPU-inaccessible custom L0 shared cross-adapter heap, row-major placed buffer, actual allocation and dense strides checked. No application copy between requests. The original LUID check matches DXGI/D3D12 to the OpenVINO GPU, also used by D3D11.
* Each lane owns a complete request chain, endpoint buffers and links. Request completion precedes the next device's submission. Reverse destruction keeps imports, handle, placed resource, heap and device alive until dependent requests are gone. Q2 and Q3 overlap distinct chains via independent host workers, never simultaneous readers and writers of a borrowed payload. This measures host-confirmed visibility. Neither a shared fence between plugins nor physical zero-copy has been demonstrated.
* Each iteration moves to a different starting offset in a deterministic waveform. Integer values and increments are exactly representable. Compare every final FP16 byte to an independent CPU sequence plus two or three. Each warm-up also corrupts the last element and must fail the same checker. Q1, Q2 and Q3 use two warm-ups per lane, then 12 measured patterns per block, staged/shared then shared/staged. Pair inputs match. Per-block p95 and p99 are both the maximum at n=12. Short repetitions screen feasibility, not sustained performance.
* Times use a monotonic host clock. Chain spans first submission through final confirmed completion. Per-request times include submission, driver and blocking wait. The reported wait is a subset, not pure synchronization cost. Handoff is previous completion to next submission including explicit copies if applicable. Internal copies or coherence can appear inside requests. Input preparation, validation, cold compilation, binding and thread creation are outside chain latency. Verified throughput includes input copy, validation and batch drain from common release. Queue is release-to-lane admission of a simultaneous 12-job burst, not game age. Occupancy is summed chain duration divided by batch span, not device utilization. Superseded counts IDs whose later ID finished earlier. A 33.33 ms diagnostic deadline is reported separately for service and burst response. All correct completions count toward verified throughput, even late ones.

## Measured on the 125H, 20 December 2026

[Block statistics and telemetry](../results/phase55_20261220T165517.491191Z/report.json) and [paired comparisons](../results/phase55_20261220T165517.491191Z/comparison.json). All eight cases completed, GPU.0 and NPU.0, Python 3.11.9, OpenVINO 2026.5.1, MSVC 19.52 Release. **1,680 measured chains matched byte for byte, 448 negative controls detected** in the transfer matrix. No hardware configuration failed. This advances [Phase 54](PHASE_54_RENDER_SAVINGS.md) from dual import to functional bidirectional execution, without proving physical zero-copy or access from a game texture.

Mean milliseconds, staged / shared, across two equal blocks each. Final column is verified shared round trips per second, 24 divided by combined batch seconds. These are small Add graphs, not gaming FPS.

| Payload and bytes per edge | GN Q1 | NG Q1 | GNG Q1 | GNG Q2 | GNG Q3 | Shared/s Q1 / Q2 / Q3 |
|---|---|---|---|---|---|---|
| Guidance 8,192 | .701 / .611 | .653 / .618 | .667 / .665 | .704 / .692 | .948 / .547 | 1497 / 2855 / 5093 |
| Tensor 65,536 | .697 / .592 | .669 / .675 | .985 / .971 | 1.105 / .871 | 1.192 / .843 | 1013 / 2248 / 3317 |
| Features 131,072 | 1.151 / 1.000 | .939 / .840 | 1.327 / .971 | 1.299 / 1.298 | 1.495 / 1.187 | 997 / 1448 / 2353 |
| Y 640x360 460,800 | .916 / .783 | .944 / .798 | 1.294 / .985 | 1.829 / 1.097 | 1.657 / 1.216 | 962 / 1699 / 2232 |
| Y 1280x720 1,843,200 | 1.888 / 1.334 | 1.808 / 1.804 | 2.429 / 1.648 | 3.455 / 1.817 | 3.740 / 2.182 | 502 / 919 / 1076 |
| RGB 1280x720 5,529,600 | 4.219 / 2.912 | 3.824 / 2.772 | 6.059 / 3.610 | 7.678 / 4.747 | 10.598 / 6.489 | 215 / 323 / 348 |
| RGB 1920x1080 12,441,600 | 7.315 / 5.485 | 8.734 / 5.392 | 12.418 / 6.463 | 16.353 / 8.566 | 20.609 / 13.131 | 112 / 159 / 155 |

**Size matters.** Both paired Q1 GNG comparisons favored sharing from 128 KiB through both RGB sizes. The 64 KiB round trip reversed between pairs and 8 KiB saved only about .002 ms on average with worse tails. The 720p Y reverse direction also reversed. Do not infer a universal crossover. RGB720 and RGB1080 round trips fell about 40% and 48% at Q1. At RGB1080 the staged block medians were 12.206 and 12.867 ms versus shared 6.634 and 6.303. Corresponding p95/p99 were 12.962 and 13.758 versus 7.545 and 6.637.

**Where time went.** At Y720 Q1 the first staged block averaged .397 GPU producer, .424 handoff, .745 NPU, .434 handoff and .456 GPU consumer ms. The paired shared block averaged .420, .00032, .699, .00021 and .554 ms. Shared waits alone were .407, .687 and .545 ms within their respective requests. Sub-microsecond handoff gaps mean little explicit host work. No isolated cache-flush timing. In particular the shared consumer can cost more. Compilation on the first tensor was 816.5 GPU and 352.2 NPU ms and excluded.

**Buffering.** At all four image-sized payloads Q1 had the lowest shared service time. Q3 had the most throughput except at RGB1080 where Q2 won. Across seven equally weighted sizes shared Q1/Q2/Q3 mean concurrent chains were .89 / 1.75 / 2.53. Average burst queue delay fell from 15.59 to 8.82 to 7.21 ms. Out of 168 completions per depth, 0 / 12 / 32 were superseded and 29 / 18 / 17 exceeded 33.33 ms from release. None exceeded that budget in service alone. This is backlog sensitivity, not proof of stale device data. Prefer terminal-confirmed Q1 for freshness and Q2 with explicit latest-ID rejection for a throughput trial. Q3 is not a default. No comparison to device-native semaphore chaining was possible here.

**Resource limits.** Process working set after matrix blocks ranged 314–1,445 MiB including compilation caches, reference arrays and validation. Each shared edge reserves logical bytes rounded up to 64 KiB, twice per round-trip lane. Process CPU time over all Q1 GNG measured calls was 609.375 ms staged versus 390.625 shared, including validation and workers. Windows process-time quantization is coarse (15.625 ms observed), so per-block zeros cannot establish idle CPU. Background power coverage was too sparse for energy per frame. ACPI peaked at 90.05 C. Optional diagnostics had insufficient coverage. No throttle-free or sustained-power claim.

## Does concurrent NPU work slow GPU rendering?

Phase 54 full-quality D3D11 rendering at 1920x1080 replayed identical cycling indices across the five GPU scenes. Three alternating pairs, 10 excluded warm-ups then 100 frames per block. Concurrent blocks ran an independent Q1 NPU stream of changing 720p RGB-equivalent Add inputs with checked host output. No OpenVINO GPU inference ran during this comparison. Precompiled resources stayed resident in both arms.

| Metric | GPU alone | Concurrent |
|---|---:|---:|
| GPU timestamp mean ms | .538 | .572 |
| Mean CPU-start to GPU fence ms | .757 | .909 |
| Mean completion interval ms | .776 | .929 |
| GPU p95 by pair ms | .569 / .528 / .607 | .592 / .632 / .631 |
| In-window NPU completions | 0 | 20 / 25 / 18 |

GPU timestamp means increased in all three pairs, **6.3% overall**. The additional stream occupied about 64–67% of each window by host request spans. It also added host copying, checking, threading and memory traffic. These short 74–108 ms windows establish interference under this load. They cannot identify bandwidth versus package power, isolate silicon contention from host work or predict actual games. This is not the simultaneous cost of the shared GNG chain.

## Decision

**Proceed with an isolated GPU-resident prototype only.** This result removes explicit staging in a compute chain. It does not overturn [Phase 53's](PHASE_53_ARCHITECTURE_REVIEW.md) requirement to displace real rendering work. GPU alone remains the gaming default. The rejected AO predictor stays rejected.

1. First implement an owned D3D12 compute producer packing low-resolution luminance or features directly into a placed buffer and a GPU consumer applying a compact NPU residual in the existing resolve. Verify actual shader writes and reads with fences and changing patterns before substituting a trained model. Compare against the same GPU-only filter, conventional host control and bypass. Measure packing, synchronization, quality on motion and total frame p95. Do not wait on an unsubmitted list.
2. A compact confidence or residual map for replacing an existing denoiser is a better bet than moving full RGB through a second display pipeline. Full-resolution neural anti-aliasing needs aligned jitter, motion and disocclusion data from an authorized renderer. The 6.46 ms RGB1080 Q1 Add chain already consumes a substantial part of 16.67 ms, without learned processing. Cheap guidance helps only if the GPU work removed exceeds its entire cost.
3. If renderer cooperation is unavailable, test replacing an existing recurring GPU inference task with a delay-tolerant NPU job such as asset enhancement in a permitted streaming pipeline. Compare against precomputed assets. External presentation still cannot remove prior shading. Reject the extra job if the best GPU-only alternative ties on quality, pacing and energy.

## Verification

The launcher ran the original native heap self-test and all hardware cases. The [paired analysis](experiments/phase55/analysis55.py) was applied offline to the saved run and added to the launcher for future runs. No repeat hardware run for that reporting change. Offline tests passed (4 + 3 + 4):

```powershell
.venv\Scripts\python.exe -B research/experiments/phase55/test_suite55.py
.venv\Scripts\python.exe -B research/experiments/phase54/test_suite.py
.venv\Scripts\python.exe -B -m unittest discover -s research/experiments -p test_cross_adapter.py
```
