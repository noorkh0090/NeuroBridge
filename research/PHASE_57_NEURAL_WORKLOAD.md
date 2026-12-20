# Phase 57 — Does the learned filter need the NPU?

**No win against the strongest GPU-only control.** A small learned 3:2 reconstruction improved held-out photographic detail over cubic filtering. The same learned function ran in one GPU dispatch in 0.835 ms end to end versus 2.497 ms with the NPU. They differed by at most one RGB code. On the controlled game-like sequence both lost to a cheap GPU filter. Keep native or GPU-only scaling for play. Preserve the shared execution testbed. No live game qualification is warranted.

## Reproduction and scope

```powershell
.\nb.cmd research57
```

Use the existing project venv, CMake, x64 MSVC and Windows SDK. [The suite](experiments/phase57/suite57.py) builds Release, runs the shadow deletion test before neural execution, fits the tiny head, verifies quality, then times the reconstruction matrix. There are 25 seconds between cases. Existing emergency checks and cancellation apply. The [native harness](experiments/phase57/workloads.cpp) includes the Phase 56 implementation in its own translation unit and reuses its LUID check, descriptors, heap import, NPU completion handling, D3D12 timestamps and fences. No production changes. Generated IR stays under build. The [record](../results/phase57_20261220T173552.145603Z/report.json) includes learned coefficients, model hash, per-frame quality, per-block timing and available telemetry.

The 125H ran Python 3.11.9 and OpenVINO 2026.5.1. Both graphs reported NPU.0. Fitting took 19.97 ms, compilation 21.23 ms for ESPCN and 376.88 ms for the new graph. Exclude all from steady state. No commercial games, training downloads or display measurements. This is a serial service-time test with one request at a time. It asks how much a frame costs before attempting to hide it with [Phase 56 overlap](PHASE_56_GPU_RESIDENT_PIPELINE.md). Its software times do not include the old scheduled hold.

## Why the previous workload failed

[Shi et al.](https://arxiv.org/abs/1609.05158) learn high-resolution subpixels from a lower-resolution input. Our [pinned x2 export](../artifacts/espcn_x2/provenance.json) reconstructs studio-range luminance using three convolutions, two tanh activations, DepthToSpace and clipping. The [upstream project](https://github.com/Lornatang/ESPCN-PyTorch) illustrates integer-scale image SR. Its examples do not establish the exact training data or degradation kernel of the converted weights.

1. The old path averages four source pixels into one at 640x360. A checkerboard and a constant field can become indistinguishable to the network. The original 720p RGB survives in a skip path. The model never sees its highest frequencies and predicts 720p luma, not the 1080p output.
2. Independent CPU recomputation of normalized BT.601 input from the actual GPU source differed by at most 1.79e-7. No evidence of swapped channels or incorrect range. A single signed luma correction is added to RGB, with no learned chroma reconstruction or motion history.
3. The raw absolute correction averaged 1.96 codes before gain. About 1.04% exceeded the measured quarter-gain rounding threshold for clipping at six codes. Reconstructing the same staged predictions offline using OpenCV linear enlargement produced 29.560 dB at zero gain, 29.535 at the current gain and 29.094 at full gain without the six-code cap. Increasing strength amplified errors. The CPU resize proxy differs slightly from hardware filtering.
4. Real photo crops below show a modest gain over bilinear for ESPCN. This failure is workload-specific. Neither incorrect normalization nor a larger model is a supported explanation for the synthetic regression.

## A direct 1.5x experiment

[Meta-SR](https://arxiv.org/abs/1903.00875) predicts scale-dependent filters and [LIIF](https://arxiv.org/abs/2012.09161) queries arbitrary coordinates. At one fixed rational ratio, each 2x2 input block maps to nine repeatable output positions. A general coordinate decoder adds unnecessary work to this first test. No verified local pretrained 3:2 checkpoint was found. The Apache-2.0 ESPCN remains an independent control. No 1440p intermediate is required.

[The small residual network](experiments/phase57/fractional.py) packs **all** 1280x720 luma samples losslessly in position into four 360x640 planes, with FP16 rounding. A fixed 3x3 filter bank computes signed horizontal and vertical curvature, then a threshold and ReLU give 16 channels. Ridge regression fits 144 output weights for nine luma residuals per block against the native target minus bilinear. The outermost block ring uses bilinear. The [GPU resolve](experiments/phase57/fractional.hlsl) interleaves the phases, bounds corrections to ±0.125 and adds them to bilinear RGB at 1920x1080. Chroma remains spatial. This is learned fractional reconstruction. Only the output layer is trained.

Dense convolution estimate before fitting was 230,400 × (4 × 9 × 16 + 16 × 9) = **0.166 GMAC** versus 4.881 GMAC for the earlier 360p ESPCN. The small fit was justified by the measured [Phase 56 request cost](../results/phase56_20261220T171917.599697Z/report.json) and avoided substantial training. Internal execution or sparse acceleration cannot be deduced from these counts. [OpenVINO NPU precision support](https://docs.openvino.ai/2025/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html) includes quantized networks. We exercised FP16 ports and FP16 constants. No calibrated INT8 graph was available. Even eliminating request time alone would leave a substantial GPU bridge. Quantizing narrow signed residuals needs its own error study.

The decisive counterexample is **direct**, a GPU shader that evaluates the same fixed features and fitted weights at source resolution and immediately writes all nine final samples. This removes the entire device handoff. The NPU and GPU versions differed by at most one code across all 20 frames, maximum per-frame mean absolute RGB difference 0.014. Independent NumPy evaluation on the first frame of each held-out photo agreed with the direct shader within one code. Both use the same fitted weights, so this checks implementation and packing, not generalization.

## Rendering cost

The same 12-position sequence repeats twice per block with 3 excluded warm-ups and 24 measurements per method in each of forward and reverse order. Two blocks per method. Native renders 1080p. All others render 720p with the same scene coordinates, AO and HUD before resolving. Times are ms, arithmetic means of block statistics. p50/p95/p99 use nearest rank within each block, hence p99 is the maximum. GPU columns are elapsed command timestamps. Host software time spans input render recording through final GPU fence. Request spans submission through callback and includes driver work. Fence waits overlap GPU time. Completion rates include loop overhead and verification of the watchdog, with no display pacing. No submission counts are physical FPS.

| Path | GPU mean | Request mean | Software mean | Software p50 / p95 / p99 | Completed/s | Over 16.67 ms |
|---|---:|---:|---:|---|---:|---:|
| Native | .504 | – | 1.057 | 1.031 / 1.293 / 1.440 | 956 | 0/48 |
| Bilinear | .416 | – | .875 | .866 / 1.126 / 1.436 | 1,124 | 0/48 |
| Catmull-Rom | .567 | – | 1.032 | .968 / 1.190 / 2.477 | 975 | 0/48 |
| Sharp phase | .412 | – | .899 | .832 / .999 / 2.570 | 1,132 | 0/48 |
| ESPCN | .746 | 9.254 | 11.611 | 10.641 / 15.427 / 19.300 | 86 | 1/48 |
| ESPCN block | .731 | 8.318 | 10.260 | 10.207 / 10.930 / 11.869 | 97 | 0/48 |
| Fraction NPU | .607 | 1.307 | 2.497 | 2.368 / 3.242 / 3.931 | 398 | 0/48 |
| Direct GPU | .559 | – | .835 | .826 / .967 / 1.075 | 1,172 | 0/48 |

All neural results were consumed. 47, 48 and 48 respectively completed inside a 60 Hz service budget. No fallback hides late work. That count is not proof of perceptual benefit. The two direct GPU blocks took .570 and .548 GPU ms versus .621 and .594 for the corresponding NPU path. Native was still cheaper in GPU time. Differences among fast GPU controls in host timing are sensitive to fence wake-ups. Peak observed process working set was about 452 MiB during replay. Power samples cannot resolve short blocks, so energy per frame is unavailable.

### Accounting for GPU overhead

* Recomputing [Phase 56's matched pair](../results/phase56_20261220T171917.599697Z/report.json), spatial averaged .490 GPU ms. Q2 averaged .788 with about .235 render, .080 extraction, .273 correction and .204 resolve on applicable frames. Component means differ in denominator when a frame falls back. There was no evidence of a large increase in source rendering alone.
* Here the original path measured .242 render, .076 extraction, .244 correction and .185 final scaling. [Block reconstruction](experiments/phase57/effects.hlsl) shares nine taps across four corrected pixels instead of sixteen logical loads. It changed **zero pixels**, yet correction averaged .253 ms. The lower total partly follows unrelated NPU variation. Reject the substitution. The one-sample sharp phase control adjusts bilinear coordinates toward pixel centers.
* Fraction uses .112 extraction and .276 fused correction/scale. It removes one dispatch and a 3,686,400-byte RGBA8 intermediate write and read. FP16 shared input/output total 5,990,400 logical bytes per frame versus 4,608,000 for old reduced FP32 Y. Lower precision did not guarantee less data. Direct GPU resolves in .338 ms without those shared buffers. Neither neural path uses application pixel copies during timing.
* GPU-only modes record a single command list. Both NPU paths require two submissions, D3D12 producer completion, terminal inference confirmation, UAV ordering and final fence. Mean fence waits were .822 ms bilinear, 2.089 ms ESPCN, 1.001 ms Fraction and .778 ms direct. Timestamp scopes include dispatch and associated transitions. Individual barrier duration, hardware bandwidth, cache traffic and physical zero-copy remain unmeasured. A frame-rate calculation from byte counts would be unjustified.

## Quality and transfer to games

The [fixture manifest](../artifacts/espcn_x2/quality/sources.json) records rights and origins. Fit uses astronaut, brick and the original neon corridor. Held-out canyon (U.S. National Park Service, public domain) and Chelsea (Stefan van der Walt, CC0) are 384x216 crops tiled to 1080p and translated by (5,2) pixels per frame across four frames each. Area downsampling generates aligned 720p input. These are moving photographs, not recorded game video. Photo upload and validation readback are excluded from timing. The synthetic sequence renders independently at both resolutions with text, railings, foliage, a pan, an occluder, disocclusion and cuts. This distinction matters because an area downsample is much closer to the fitting distribution than aliasing in a low-resolution render.

Each cell gives mean luma PSNR dB / 8x8 SSIM / temporal MAE / gradient error. Temporal error is the mean absolute change in signed error between adjacent frames, including cuts, without reprojection. Gradient error is mean Sobel magnitude of the luma error. Lower is better for the last two. Native is the exact reference. Block matches ESPCN.

| Method | Synthetic | Canyon | Chelsea |
|---|---|---|---|
| Linear | 29.56 / .9518 / 1.67 / 12.65 | 21.34 / .7436 / 22.49 / 94.44 | 33.98 / .9294 / 4.67 / 20.18 |
| Cubic | 29.52 / .9515 / 1.72 / 12.82 | 22.21 / .8006 / 20.22 / 80.58 | 35.07 / .9465 / 4.03 / 16.64 |
| Sharp | **29.65 / .9530 / 1.63 / 12.30** | 21.52 / .7583 / 21.95 / 91.20 | 34.12 / .9327 / 4.59 / 19.76 |
| ESPCN | 29.53 / .9513 / 1.73 / 12.88 | 21.46 / .7559 / 22.18 / 93.06 | 34.28 / .9344 / 4.45 / 19.37 |
| Fraction | 28.93 / .9401 / 2.20 / 15.91 | 23.01 / .8533 / 17.99 / 64.24 | 35.60 / .9553 / 3.75 / 14.14 |
| Direct | 28.93 / .9401 / 2.20 / 15.91 | 23.01 / .8533 / 17.99 / 64.23 | 35.60 / .9553 / 3.75 / 14.14 |

Inspect aligned nearest-neighbor 4x crops of [native foliage](../results/phase57_20261220T173552.145603Z/foliage_native_4x.png), [sharp](../results/phase57_20261220T173552.145603Z/foliage_sharp_4x.png), [fraction](../results/phase57_20261220T173552.145603Z/foliage_fraction_4x.png), [cubic canyon](../results/phase57_20261220T173552.145603Z/canyon_cubic_4x.png) and [learned canyon](../results/phase57_20261220T173552.145603Z/canyon_direct_4x.png). The result directory contains matching full reveal and shadow frames, photo tiles and text crops.

## Shadow deletion test

The repository had no production shadow denoiser. This experiment implements conventional depth-gated tent filtering for an area light projecting through a moving slatted screen onto two receiver depths. Four stratified visibility samples per pixel, jittered over time, versus a 64-sample stratified reference. The latter is a better finite estimate, not ground truth. No artificial shader delay. Four aligned quality frames, 48 timing samples per variant.

| 1080p strategy | GPU mean ms | GPU p95 by order | PSNR / SSIM | Temporal MAE |
|---|---:|---|---|---:|
| 64 sample reference | .722 | 1.114 / .679 | self | – |
| Four samples, no filter | .136 | .148 / .140 | 23.05 / .572 | 16.94 |
| Depth-aware 5x5 | .850 | 1.097 / .825 | 33.52 / .876 | 5.20 |
| Cheap depth-aware 3x3 | .479 | .549 / .479 | 31.20 / .818 | 6.76 |

Even deleting the wide pass only recovered .949 and .685 ms at p95. Deleting the cheap alternative recovered .401 and .339. Neither meets the [1 ms precondition](PHASE_53_ARCHITECTURE_REVIEW.md). The full reference even beat the wide filter in mean cost for this simple visibility function. Reject neural assistance here. Do not extrapolate to a complex ray tracer. [Phase 54's AO screen](PHASE_54_RENDER_SAVINGS.md) remains rejected too.

## Deployment and Phase 58

| Approach | External window | Authorized resolve / OptiScaler | Work displaced and required inputs |
|---|---|---|---|
| Bilinear, cubic, sharp, direct | Possible on captured color, with extra presentation | Possible given a compatible title and color contract | Replace spatial resolve only. No depth/motion. Lower game render scale must be requested separately |
| ESPCN or Fraction NPU | Technically possible with texture conversion and synchronization, not tested here | Only with producer submission and ownership guaranteed. A borrowed unsubmitted list cannot be waited on | Replace scaling, but add packing and handoff. No temporal inputs. No measured net advantage |
| Temporal/flexible-scale SR | A single captured image can feed spatial methods only reliably | Temporal integration needs jitter, motion, depth, resets and compatible exposure | Would replace an existing upscaler. No measured candidate here |
| Shadow or AO filtering | No access to underlying buffers | Too late at final resolve | Requires engine access to raw visibility and receiver depth before lighting |
| Existing neural animation or simulation inference | No | Outside the resolve boundary | Needs an authorized engine integration and actual per-character state, no image buffers |

**Strongest next bet:** move an already present, batched GPU neural workload with compact input/output off the graphics critical path, for example character motion matching or pose inference for non-player characters. First find a permitted renderer with an actual GPU inference pass and measure the cost of removing it. If none exists, do not add one merely to use the NPU. Compare the existing GPU batch, an optimized GPU baseline and the same trained computation on NPU with one-tick lookahead, bounded stale-pose rejection and matched animation error. Require improvement in whole-frame tails or energy without quality or pacing regression. [Phase 55](PHASE_55_SHARED_MEMORY.md) demonstrated sharing, not a free transfer. The result here argues for **avoiding full-frame transfers entirely**, even shared ones.

Offline checks passed (4 new and 11 earlier regression tests):

```powershell
.venv\Scripts\python.exe -B research/experiments/phase57/test_suite57.py
.venv\Scripts\python.exe -B research/experiments/phase56/test_suite56.py
.venv\Scripts\python.exe -B research/experiments/phase55/test_suite55.py
.venv\Scripts\python.exe -B research/experiments/phase54/test_suite.py
```
