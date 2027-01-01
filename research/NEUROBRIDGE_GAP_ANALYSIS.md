# Where NeuroBridge spends work

## Color memory decision

In [snapshot O](references.md), GPU guide `G/docs/graph_optimization_passes.md`
13–16 separates necessary layout changes from redundant reorders. The
`G/docs/ocl_perf_guide/` chapters 02 (padded IO and tails) and 05 (negative
controls, lines 55 and 93) informed the CPU test design. GPU-specific SIMD
widths and speedups cannot be transferred to this host. Retain OpenCV dispatch
and the original arithmetic order. Fusing the color matrix with integer packing
would require independent rounding evidence. The smaller experiment instead
groups merge, transform and saturation by block while keeping resize full-frame.

Logical traffic estimates count one source read and one destination write per
stage. Per input pixel both capture paths touch 7 bytes for packing, 6 for
publication and 6 for consumption, counting all four BGRA source bytes.
Direct BGR removes a permutation. It saves no packed buffer. After chroma
resize both reconstruction paths touch an estimated 73 bytes per output pixel
across quantization (5), LUT (5), merge (24), transform (24) and saturation
(15), excluding table reads and hidden scratch. Reuse may improve locality
without reducing this sum. The [measured allocation reduction](../docs/BENCHMARKS.md#cpu-color-memory-comparison)
justifies keeping the candidate for testing. Retain RGB and full-frame live
reconstruction as defaults until matched timing and live validation are safe.

## Early admission follow-up

O `N/tools/protopipe/src/simulation/dummy_source.cpp` lines 54–65 counts
missed ticks and can advance to the next tick. The [optional capture path](../docs/ARCHITECTURE.md#optional-early-admission)
uses consumer demand and drops obsolete work without sleeping on a held
surface. The [simulation](../docs/BENCHMARKS.md#early-admission-simulation)
found 272 fewer admissions alongside reduced modeled readback counts.
The latest available mailbox image can already be useful when capacity
returns. Waiting for a subsequent surface trades that opportunity for less
speculative work. Keep the original control and A0. The thermal stop leaves
the practical tradeoff unresolved.

Baseline [B](references.md) and [B1–B6 measurements](EXPERIMENTS_AND_BENCHMARKS.md) describe Windows on this machine. Intel source references use [O and W](references.md). Findings here are an architecture comparison. No runtime changes were made.

## Trace a frame before choosing a replacement

| Boundary in B | Confirmed mechanism | Cost or risk |
|---|---|---|
| `experiments/native/cpp/window_capture.cpp` 400–438, 605–612, 724–730 | WGC BGRA texture → D3D11 staging → row-pitch-aware CPU RGB → shared mapping. Markers belong to the controlled fixture. | Copy submission can return before data is ready. Map can wait. Every captured frame can incur work even when admission later drops it. |
| `experiments/08_live_upscaling.py` 104–120, 533–575 | The consumer checks sequence, QPC ordering, expiry and cap, converts RGB back to BGR, then acknowledges the slot. | An extra channel reorder exists. A coordinated format change would affect the capture-only protocol, marker decoder and every reader. A new writer must never reinterpret an old mapping. |
| `05_image_upscaling.py` 95–96, 131–160 and `07_async_upscaling.py` 61–95 under `experiments/` | Each slot binds external FP32 luma tensors once. Preprocessing converts BGR to studio-range BT.601, extracts Y and retains chroma. One compiled NPU model feeds independent requests with callbacks. | O may shadow incompatible host allocations. Whether W does so here is unknown. Reuse avoids repeated allocation without establishing copy elimination. |
| `08_live_upscaling.py` 474–482, 588–639 | Ordered retirement, cubic chroma resize, rounded luma lookup, merge, color transform and saturation. | Full-resolution float intermediates dominate explicit workspace. Low chroma and high luma alias the same scratch space at different times. Moving postprocessing across stages without preserving that lifetime can corrupt pixels. |
| `08_live_upscaling.py` 145–202 and `native/cpp/window_present.cpp` 92–99, 334–340 | Latest BGR output → mapped copy → private BGR → BGRA → texture upload → nonblocking DXGI submission. | This consumes bandwidth and CPU. Private storage protects the presenter after mailbox acknowledgement. Removing the copy requires another ownership guarantee. |
| `08_live_upscaling.py` 266–333, `tests/test_live_request_shutdown.py` 47 onward | Timed polling, cancellation attempt and retention through terminal confirmation. | NPU cancellation failed in B6 and O explicitly throws. A hard shutdown deadline cannot guarantee safe in-process buffer release. Preserve isolation and stop admissions first. |

## Relative size of the opportunities

B5's [960×540 capture trace](../results/pacing/stability_20261212T055900.035864Z/10s_960_q2_cap0/external_window_20261212T060311.031397Z_b29ec0/window_capture_20261212T060325.690Z_13816.json) gives 424 samples. Mean copy submission was 0.011 ms, Map 0.842 ms and BGRA → RGB 1.240 ms. Native input publication averaged 0.185 ms over 423 samples. The admitted RGB → BGR mean was 0.191 ms. The WGC timestamp led dequeue by 13.18 ms on average. Use QPC dequeue as the common origin. A timestamp in the future cannot provide reliable frame age.

From the matching B5 metrics, mean mailbox delay was 6.544 ms, preprocessing 3.055 ms, submission to inference callback 30.757 ms, ordered retirement wait 0.139 ms and postprocessing 10.944 ms. Python output copy took 0.584 ms and native copy 0.561 ms. Different stages see different frames and overlap. Summing these means would misstate latency. The inference interval includes scheduling and any hidden transfers. It is the largest observed interval, with no decomposition proving a driver, Python or device bottleneck.

Two slots account for 160,704,000 reported bytes in this case. At 1920×1080 a float32 three-channel image alone occupies 24,883,200 bytes, derived from shape. The live path already aliases scratch storage and uses a 256-entry lookup. Reducing full-image traffic while preserving rounding merits a controlled comparison. B4's slower strip experiment is evidence against assuming smaller tiles always help.

**What changed between campaigns.** B5's 960 uncapped record contains `thermal_reduction.unchanged_s` of 8.5658 at 64.05 °C. Its 54 reduced admissions reflect an older equal-value policy. The current `Guard.read` and `observe` check sampling health and high values. Repeated readings alone cannot establish stale or fresh firmware data. Historical counts cannot establish present pacing behavior. The 20 pre-existing untracked local attempt records dated 2026-12-17 also say cooldown stopped before launch. They were excluded from the published measurement set and left untouched.

## Solved upstream, unresolved here

| Question | Existing Intel solution | Remaining decision |
|---|---|---|
| Who manages compatible allocations? | O `N/src/backend/src/zero_infer_request.cpp` 846–869 handles reuse or backing storage. W exposes request tensors and a Level Zero host tensor wrapper. | Compare ownership options with the exact luma contract. Do not rely on O-only `IMPORT_SIZE`. |
| Does a native scheduler buy throughput? | O already owns executors, context-aware queue pooling, command lists and event/fence completion. B1 shows near-identical standalone NPU throughput across two hosts. | Profile CPU wakeups and callback delivery before migrating. A C++ or Rust host can reduce copies only by changing data flow or ownership. |
| Can the GPU produce the NPU input? | Intel supplies separate D3D12 heap tests. B2 failed the resource variant and verified CPU VA input. | Establish same-allocation producer and consumer support plus visibility. WGC conversion, chroma retention and presentation remain separate problems. |
| Can preview work be skipped sooner? | Device queues schedule admitted work. Application freshness and output capacity remain the application's responsibility. | Measure rejected-frame readback and conversion cost. Consider a capacity signal before readback while continuing to drain WGC and release obsolete surfaces. Preserve capture-only accounting. |
| Does more parallelism help? | Intel performance hints and B3 demonstrate different throughput/latency objectives. | Q4 raised offline p95 and memory. Keep interactive Q1/Q2 bounded. Distinguish expired, overwritten, busy, completed and accepted-for-presentation frames. |
| Can cheaper precision or GPU color preserve quality? | O supplies typed kernels, graph conversion tools and numerical test patterns. | The pinned ONNX has three convolutions, two Tanh, DepthToSpace and clipping with FP32 Y IO. Synthetic FP16 RGB timings do not establish a valid precision change. Verify independently on motion, HUD edges and saturation. |

## Practices to retain

- Preserve the pinned model, compile-once static shapes, `EXECUTION_DEVICES` check, bounded latest-frame mailboxes, sequence validation, separate startup and drain, and CPU fallback prohibition. The external harness in `experiments/tests/validate_external_window.py` 99–118 uses a separate blocking request and storage. It shares the same compiled model and preprocessing. Keep independent image references as well.
- Compare session counts with session counts. The B5 JSON retains the latest 8,192 stage observations, 1,024 Python and 128 native resource observations and 120 queue-edge samples. These rolling views can conceal earlier stalls. Use matched intervals and preserve drop reasons.
- Keep the [audit](../docs/CODE_AUDIT.md), [safety gate](../docs/GAMING_TESTS.md) and thermal limits intact. A historical guard stop cannot be counted as a slow benchmark. No current gaming configuration was qualified here.
- Future interpolation would add temporal history, a second frame dependency, scene-cut handling, occlusion and pacing risks. A practical first question is whether a bounded history preserves deadlines on repeated and discontinuous motion. Spatial ESPCN quality gives no evidence for temporal synthesis.
