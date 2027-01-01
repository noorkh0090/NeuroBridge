# Phase 56 — GPU-resident neural image processing

**Keep the shared bridge for research. Reject Detail as the gaming default.** Actual D3D12 shaders exchanged FP32 images with Intel AI Boost in both directions. The shaders produced the same final pixels as the staged tensor control. They beat the old host implementation in this harness but cost more GPU time than rendering this scene at native 1080p and scored slightly worse than bilinear scaling.

## Reproduce

```powershell
.\nb.cmd research56
```

Use the project venv with OpenVINO including headers and CMake files, NumPy and OpenCV, Windows SDK, x64 MSVC and CMake. The command builds Release, verifies the [pinned Apache-2.0 model](../artifacts/espcn_x2/provenance.json), compiles shaders, validates images and runs bounded forward, reverse and overlap replays. Allow 25 seconds between cases. Ctrl+C stops at a Python boundary. The [Phase 55 watchdog](experiments/phase55/suite55.py) remains active. Workers retain outstanding storage through terminal completion. A request beyond three seconds stops work and drains without relying on NPU cancellation. A hung driver could still delay exit.

[First run](../results/phase56_20261220T171437.779023Z/report.json) and [second run](../results/phase56_20261220T171700.628677Z/report.json) each have a validation case and both 60 Hz orders. The first showed no actual two-request overlap. The second added the two-surface 120 Hz case. A [supplemental matched replay](../results/phase56_20261220T171917.599697Z/report.json) added the 120 Hz spatial control and recorded render costs during outstanding requests. The command now includes that comparison. No extra full sweep after adding this control and lossless compression. PNGs from the two validations matched. Compression was checked by decoding and comparing pixels.

## Data path and identity

* [Native D3D12 code](experiments/phase56/pipeline.cpp) matches the GPU LUID through OpenVINO, builds a direct queue, records GPU timestamp queries and waits on a fence before reusing the command allocator. [Compute shaders](experiments/phase56/pipeline.hlsl) reuse [Phase 54](experiments/phase54/scene.hlsl) geometry and 16-tap AO with added bitmap text and thin rules. The sequence includes fixed masonry, reeds, scrolling, a fast occluder, disocclusion and cuts. It is a small synthetic offscreen scene.
* The 1280x720 RGBA8 source remains on the GPU. A 2x2 box average and BT.601 studio-range transformation produce 640x360 normalized FP32 Y. The shader writes a structured UAV into a custom L0 placed buffer using the [Phase 55 allocator](../experiments/native/cpp/interop_common.hpp). The GPU fence precedes NPU submission. No OpenVINO GPU inference. The context compiles the unchanged ESPCN graph (three convolutions, tanh, DepthToSpace, clipping) for **NPU.0** with LATENCY hint, using 1x1x360x640 input and 1x1x720x1280 output. FP32 ports do not establish internal precision.
* Separate input and output heaps per slot, offset zero, checked dense strides, NT handles retained through request destruction. After successful callback and terminal wait, GPU reads output and input directly. A quarter-strength luma correction relative to linear enlargement, rounded and clamped to six codes, is added to 720p RGB. A linear GPU resolve produces 1920x1080. This is downsampled neural detail enhancement plus spatial scaling. It cannot predict native 1080p detail. Running fixed 2x ESPCN directly on 720p would reconstruct unnecessary 1440p.
* Per admitted frame the staged luma control transfers 921,600 input and 3,686,400 output bytes through host buffers. The original color path here downloads and uploads 3,686,400 RGBA bytes each way. D/E eliminate those **explicit application pixel transfers**. These are payload counts, not measured DDR traffic. CPU command recording, device synchronization, timestamp readback, GPU texture passes and possible internal driver copies remain. Validation takes extra snapshots outside steady state. No physical zero-copy claim.
* GPU textures, upload/readback storage, descriptors, command list, query heap, tensors, callbacks and requests are reused. Slot lifetimes include the consuming GPU fence. Two shared slots reserve 9,437,184 bytes of aligned shared heaps in total. The process also keeps control resources resident. Python orchestrates the replay, reuses preallocated measurement rows and still incurs interpreter and API overhead.
* [Scheduling](experiments/phase56/suite56.py) uses a 16.67 ms callback deadline. D/E/G compose at the target tick using only the matching ID or current spatial color. Expired requests remain owned until drained. A frame with less than half its budget at admission skips neural work. The 60 Hz comparison skips missed schedule ticks without chasing backlog and keeps the same ordered scene sequence. A/B/C/F finish immediately when their work completes. C preserves synchronous host behavior. Thus wall latency includes policy differences, not just faster transfers.
* [Independent overlap](experiments/phase56/overlap56.py) accepts a new source every 8.33 ms and composes two ticks later. Two alternating source textures keep the original image alive regardless of slot availability. No waiting for unfinished inference at the output deadline. Late acquisition selects the latest eligible scene. No reusing old corrections across motion or cuts. Q1 can only hold one result until consumption. Q2 can launch a second independent prediction. This is deliberately a lead-time versus throughput trade.

## 60 Hz results

Two forward/reverse pairs, three warm-up and 36 measured frames per block (144/mode). Times in ms are equal-weight block means. Software percentiles are means of four block percentiles, not pooled quantiles. JSON arrays give mean, p50, p95 and p99 using nearest ranks. Software timing spans source recording through final GPU fence, excluding capture, game render queues, physical presentation and scanout. CPU column is foreground elapsed excluding explicit pacing sleep and measured GPU fence waits. It includes the synchronous inference wait in C. Request times include drivers. Some addends overlap.

| Mode | GPU | CPU | NPU request | Software mean / p50 / p95 / p99 | Mean output interval | Applied / 144 | Neural/s |
|---|---:|---:|---:|---|---:|---:|---:|
| A native 1080p | .666 | .219 | – | 1.766 / 1.724 / 2.264 / 2.671 | 16.701 | – | – |
| B 720p bilinear | .576 | .385 | – | 2.469 / 2.326 / 3.770 / 4.275 | 16.695 | – | – |
| C host Detail | .933 | 16.703 | 11.418 | 19.925 / 19.410 / 25.303 / 25.628 | 19.907 | 144 | 50.17 |
| D shared Q1 | .791 | .446 | 9.250 | 16.647 / 16.583 / 17.801 / 18.702 | 16.668 | 141 | 58.56 |
| E shared Q2 | .739 | .398 | 9.025 | 16.660 / 16.559 / 17.855 / 18.830 | 16.679 | 144 | 59.78 |
| F GPU Catmull-Rom | .810 | .330 | – | 2.475 / 2.286 / 3.567 / 4.850 | 16.671 | – | – |
| G staged FP32 Q1 | .875 | .841 | 10.316 | 16.657 / 16.567 / 17.903 / 19.176 | 16.671 | 126 | 52.31 |

C uses the existing [Detail buffers and color code](../experiments/08_live_upscaling.py), independently compiled NPU request and a texture upload. It omits WGC, IPC and DXGI, so this is not a direct comparison to [game sessions](PHASE_53_ARCHITECTURE_REVIEW.md). C missed 27 schedule ticks. D skipped one admission and discarded two expired predictions (2.08% fallback). E used 100% but had no simultaneous pending requests at this cadence. G skipped seven admissions and discarded eleven completions (12.5% fallback). No CPU or GPU inference substitution. Counts measure neural use, not perceptual improvement or displayed FPS.

For E, GPU extraction / detail / resolve averaged .076 / .237 / .179 ms, fence waits 2.010 ms, ready-to-composition delay 5.364 ms. D and G had nearly identical scheduled latency. G spent .110 ms between producer return and submission versus under .001 ms for D. E was about 16% quicker to output than C under these policies. Its total GPU work still exceeded native by .073 ms and B by .163 ms. The extra work exceeded the rendering saved. Process working set was 498–519 MiB across 60 Hz blocks. Process CPU counters have coarse resolution. ACPI observations reached 83.05 C across runs. Optional sensor coverage was insufficient. Energy per useful frame is unavailable.

## Actual overlapping requests

Two Q1/Q2 pairs per 120 Hz replay, six warm-up and 48 measured outputs per block. Across both replays Q1 applied **95/192** (49.5%, 57.99 neural/s), with 96 not admitted and one expired. Q2 applied **191/192** (99.5%, 116.48 neural/s), one not admitted, no expired results. Q2 recorded 64 adjacent request overlaps by submission-to-callback timestamps. Mean software age was 16.68 / 16.69 ms. In both runs the deliberate wrong owner was rejected and both concurrently prepared images matched separate staged outputs exactly.

In the supplemental comparison, mean GPU render-only time was .246 ms spatial versus .235 ms Q2. The Q2 subset starting with a request outstanding averaged about .230 ms. This does not demonstrate a render-only slowdown or acceleration. Host request overlap cannot establish simultaneous silicon execution. **Total** GPU time rose from .490 to .788 ms (+61%) including extraction and reconstruction. This differs from [Phase 55's](PHASE_55_SHARED_MEMORY.md) independent high-volume Add workload. No isolated memory bandwidth or package energy attribution.

## Image quality and decision

Twelve aligned positions per method using blocking verification, independent of deadlines. Each neural frame was available for scoring. Per-frame mean luma PSNR in dB, non-overlapping 8x8 luma SSIM and mean absolute change in signed luma error across consecutive frames (including cuts, without motion compensation):

| Resolve | PSNR | SSIM | Temporal error, lower better |
|---|---:|---:|---:|
| B bilinear | 29.556 | .951807 | 1.670 |
| C/D/E/G neural | 29.533 | .951291 | 1.727 |
| F cubic | 29.519 | .951456 | 1.719 |

D/E matched G at every pixel. The independent CPU color reference differed by at most one code, as did C versus G. Shader arithmetic and CPU rounding need not be bit-identical. Neural PSNR beat bilinear on **zero** positions, SSIM on just one. That small synthetic set cannot establish subjective quality on games. See [native](../results/phase56_20261220T171700.628677Z/3_A.png), [bilinear](../results/phase56_20261220T171700.628677Z/3_B.png), [shared](../results/phase56_20261220T171700.628677Z/3_D.png) and [moving occluder](../results/phase56_20261220T171700.628677Z/8_D.png).

**Next recommendation.** Stop adding neural detail after shading. In an owned renderer measure the cost and motion quality ceiling for replacing an existing noisy low-sample shadow or reflection denoiser. Compare native, a cheap GPU filter and deletion first. Only pursue a trained compact confidence or residual network if the displaced GPU pass exceeds full handoff cost by a repeatable margin. A temporal network needs aligned depth, motion, exposure and disocclusion rejection. The pinned model has none. An alternative outside reconstruction is moving an existing GPU animation inference job onto the NPU with compact skeletal state and a prediction horizon. Require a real GPU job to displace before pursuing it. No training or commercial-game deployment is justified by this experiment. An authorized engine pass or compatible resolve provider can supply these resources. An external captured window cannot generally replace the game's original pass.

The first C++ build hit a Windows macro collision on shape identifiers, fixed by renaming. No shared execution failure occurred. Offline tests covered saturation, late drains, invalid timing, deliberate image corruption and earlier controls (4 + 4 + 3 passed):

```powershell
.venv\Scripts\python.exe -B research/experiments/phase56/test_suite56.py
.venv\Scripts\python.exe -B research/experiments/phase55/test_suite55.py
.venv\Scripts\python.exe -B research/experiments/phase54/test_suite.py
```
