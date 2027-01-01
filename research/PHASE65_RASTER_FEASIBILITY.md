# Phase 65 — Real rasterization savings on Intel Arc

**Decision. Stop before neural training for these scenes.** Hardware VRS eliminated up to 93% of measured pixel shader invocations. Even deleting the entire scene draw recovered only **0.594 and 0.478 ms** at GPU p95. This experiment addresses the raster track in [the plan](NEXT_EXPERIMENTS.md). The separate upstream queue investigation remains pending.

[Raw timings, diagnostics and watchdog](../results/phase65_20261221T183214.171900Z/trace.json) · [All modes and paired differences](../results/phase65_20261221T183214.171900Z/comparison.json) · [Independent rank check](../results/phase65_20261221T183214.171900Z/audit.json)

## Reproduce

Windows x64, MSVC 19.52 Release, Windows SDK 10.0.26100.0, CMake, existing project environment with NumPy, OpenCV and the Phase 55 watchdog dependencies. From PowerShell at the root:

```powershell
.venv\Scripts\python.exe -B research/experiments/phase65/suite65.py
```

The [suite](experiments/phase65/suite65.py) builds the [DLL](experiments/phase65/raster.cpp), compiles the local Intel LP shader and runs two bounded cases. Use `--intel "<VALAR-API checkout>\VALAR\src"` to override the [R13](EXTERNAL_REFERENCES.md) path, `--build-only` for offline validation or `--lights 0` through `--lights 6` for separate lighting studies. Only the default three lights were measured. No downloads, game, capture, Present, injection, NPU execution or training. The application launcher stays unchanged.

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase65
.venv\Scripts\python.exe -B research/experiments/phase65/review65.py results/phase65_20261221T183214.171900Z
```

[Review](experiments/phase65/review65.py) rechecks the raw rows against the stored reduction. On a new run substitute the printed directory. When original scene PNGs are available it also builds compact sheets. Full-size exports remain local. The three software suites for phases 54, 55 and 65 passed 3, 4 and 4 tests respectively, including deliberate corruption, an incomplete comparison and last-tile bounds.

## Device and experiment

* The [Phase 54](PHASE_54_RENDER_SAVINGS.md) compute AO test recovered 0.416 ms p95 on deletion. Here D3D12 selected Intel Arc Graphics, PCI vendor 8086, device 7D55 hex, adapter LUID high 0 / low 85938. OPTIONS6 **Tier 2**, 8×8, additional rates and per-primitive rate with viewport indexing supported. OPTIONS10 sum combiner reported. The tested combiner overrides with an R8_UINT image. All seven image rates were applied in single-sample draws and verified by map readback and pipeline statistics. No per-primitive or MSAA claim. The direct queue clock was 19.2 MHz.
* **Raw field correction.** The first serializer divided the tier enum by ten, yielding 0. SDK `um/d3d12.h` defines Tier 2 as 2. Initialization explicitly required that enum and tile size before any draw. The original trace is unchanged. The audit records the correction. After measurement the serializer, timeout retention and incomplete-run checks were corrected and Release rebuilt without another GPU campaign.
* [Scene](experiments/phase65/scene.hlsl) renders 52 instanced boxes, 624 triangles, two-sided depth-tested surfaces with a procedural 256² material, per-pixel normal variation, directional and local diffuse/specular lighting. A moving camera and crossing box reveal pillars or narrow rails against sky. High texture frequencies, no mip chain and two-sided overdraw limit generalization. A separate full-rate 160×52 opaque HUD includes bitmap lettering and fine rules. No production material stack, shadows, temporal AA or game draw distribution.
* [Intel VALAR-API](https://github.com/GameTechDev/VALAR-API) MIT source read locally, hashes in trace. FXC rejected the enum in VRSCommon.hlsli. SDK DXC compiled the unchanged ValarLPCS.hlsl entry with cs_6_0, -O3 and embedded root signature stripped. A compatible 13-DWORD + four UAV layout binds the previous frame, output and null motion views. No velocity or upscaling, sensitivity 0.2, environmental luma 0.05, K 2. These are lab settings, not an Intel quality preset. LP derives directional rates from four central colors. The [contrast control](experiments/phase65/contrast.hlsl) samples nine lumas per tile and uses 2×2 only below 0.035 range. Both read the preceding rendered frame including HUD, then transition before clearing and drawing. No CPU map upload per timed frame.
* A separate diagnostic replay counts PSInvocations only around the scene pass, reads back images and checks fixed and offline maps. The oracle admits 2×2 only where the native vs fixed comparison at the same tick has maximum channel difference ≤4 across the tile. It uses future knowledge, preloaded for free, and is a restricted optimistic candidate, not an exhaustive optimum. Stale uses that map one tick late. Fixed images also preload. Dynamic modes seed history with native tick 0. Every block excludes ticks 0–1 and measures identical ticks 2–9.
* Each scene ran three forward/reverse pairs of 13 modes, 48 timed frames/mode. Diagnostics excluded from timings. Commands are serialized by a host fence before resource reuse. GPU span includes map production, clears, draw, restoration and HUD. Draw includes geometry, depth and VRS state. Delete omits the whole scene draw, retaining clears and HUD. CPU submission includes recording through queue signal. Serial FPS is 1000/mean milliseconds from recording through fence completion, excluding Python orchestration and query readout. It is an offscreen service rate. GPU timestamps remain enabled. No estimate of scanout, input latency or sustained game FPS.
* Phase 55 watchdog, manual interruption at frame boundaries, 25 s cooldown between scenes. Sampled ACPI zone peaks 68.05 / 78.05 °C. Optional HWiNFO unavailable, CPU temperature, throttle status and attribution of energy to individual modes unknown. Both cases completed with insufficient optional telemetry coverage.

## GPU results

Milliseconds, nearest rank. Each tuple gives mean / p95 across the 48 samples. PS reduction uses mean invocations over eight separate matched diagnostic frames.

| Scene pass | Court | Quay | PS reduction % court / quay |
|---|---:|---:|---:|
| Native | .552 / .635 | .463 / .523 | 0 / 0 |
| Deleted, invalid image | .038 / .041 | .040 / .045 | 100 / 100 |
| 1×1 image | .556 / .614 | .455 / .510 | 0 / 0 |
| 1×2 | .345 / .456 | .289 / .319 | 49.55 / 49.25 |
| 2×1 | .343 / .388 | .292 / .321 | 49.03 / 48.80 |
| 2×2 | .259 / .284 | .233 / .263 | 74.28 / 74.01 |
| 2×4 | .247 / .275 | .215 / .240 | 86.90 / 86.59 |
| 4×2 | .250 / .276 | .219 / .256 | 86.66 / 86.40 |
| 4×4 | .250 / .269 | .225 / .291 | 93.20 / 92.98 |
| VALAR LP | .435 / .523 | .368 / .436 | 44.53 / 48.76 |
| Contrast | .622 / .705 | .425 / .484 | 10.03 / 39.37 |
| Offline oracle | .482 / .547 | .312 / .365 | 19.26 / 49.42 |
| One tick stale | .481 / .709 | .316 / .438 | 19.34 / 49.29 |

Native averaged 4,064,612 / 3,180,232 invocations. LP averaged 2,254,528 / 1,629,440. Native draw alone took .518 / .427 ms, LP .327 / .267. LP map generation **including barriers** cost .077 / .069 ms, leaving .117 / .095 ms mean GPU savings. Contrast map cost .112 / .100 ms, with net savings −.070 / +.038 ms. The 1×1 image changed mean time by +.004 / −.008 ms, too small and inconsistent for an overhead claim. LP used 2×2 on 38.6% / 67.9% of all tiles, including sky. Tile proportions do not count covered samples.

Native vs LP serial service rates were 1194 vs 1418 and 1293 vs 1308 frames/s. CPU submission averaged .060 vs .060 and .074 vs .076 ms. Quay contrast reduced GPU mean yet serial rate fell to 814/s. Driver and host waiting can dominate these short blocks. See JSON for all p50/p95/p99, SD, map bins, host and pass costs. P99 is the maximum here. Block p95 is also a maximum at n=8. LP beat native on all six block p95 comparisons in both scenes. Neither the oracle nor contrast had uniformly better tails than every eligible control.

## Quality and motion

Native vs full-rate map matched exactly, including invocation counts. Zero HUD changes on every compared output. These checks cover protected UI only. Screen for luma PSNR ≥40 dB, 8×8 block SSIM ≥.99, native Sobel edge MAE ≤2, signed error change MAE ≤1 and exact HUD. These are experiment criteria, not a perceptual study. Each entry is court / quay.

| Path | PSNR dB | SSIM | Edge MAE | Temporal MAE | Eligible |
|---|---|---|---|---|---|
| Fixed 2×2 | 32.73 / 43.63 | .906 / .981 | 8.73 / 4.65 | 4.34 / 1.07 | neither |
| LP | 37.41 / 47.87 | .966 / .993 | 4.25 / 2.26 | 2.04 / .52 | neither |
| Contrast | 46.91 / 48.88 | .995 / .992 | .58 / .66 | .35 / .47 | both |
| Oracle | 53.19 / 52.95 | .997 / .996 | .01 / .10 | .27 / .36 | both |
| Stale | 45.32 / 50.31 | .993 / .994 | .84 / .71 | .58 / .43 | both |

LP floor texture MAE was 1.33 / .33 and error change on stable reference pixels .47 / .06. Delaying the oracle increased revealed-region error from .007 to 1.145 on court and .153 to .297 on quay. This uses a color-based silhouette proxy, not a ground-truth visibility buffer. The short unwarped temporal metric mixes motion with instability. A stale map may pass aggregate checks while visibly losing local fidelity.

Tick 6. Left to right are overview, native-scale crop, maximum channel difference ×10 with saturation and the rate map. Dark means 1×1, cyan 1×2, green 2×1 and purple 2×2.

![Court](../results/phase65_20261221T183214.171900Z/court.png)
![Quay](../results/phase65_20261221T183214.171900Z/quay.png)

## Hybrid budget and deployment

* **Reject training.** Deletion falls below the 1 ms gate even before pricing communication. Relative to contrast, the free oracle buys .158 / .119 ms p95. Relative to the fastest eligible GPU control (1×1 image / contrast) it buys **.067 / .119 ms**. These differences of pooled percentiles are optimistic break-even budgets for all uncovered inference, synchronization and extra traffic together. For a 1 ms gain there is no positive budget. Even comparing native directly yields only .088 / .158 ms. Actual NPU costs were not measured.
* At 240×135, R8_UINT uses 32,400 logical bytes, 34,560 upload footprint bytes with row padding and 65,536 allocated bytes per image here. Ten offline maps plus a working image use 704 KiB of allocations. A hypothetical four-FP16 feature vector per tile needs 259,200 input bytes. At 60 Hz that means 15.552 MB/s in and 1.944 MB/s out, before padding, format conversion or extra copies. At 30 Hz halve both. No evidence of direct NPU writes into a legal D3D12 shading-rate image.
* A one-frame forecast at 60 Hz has at most 16.67 ms nominal lead, less feature availability and submission deadlines. This unpaced serialized lab demonstrates no such overlap. A missed deadline should choose a safe current-frame GPU policy. Extra latency or stale prediction can erase the entire margin.
* [Registry](EXTERNAL_REFERENCES.md) R14 legacy support checks, R15 focus-specific decisions, R18 shading-rate binding before scene draws and R16 Vulkan attachment sizing all require renderer context. R2 deferred compute tile lists cannot change fixed-function raster frequency. An external completed window cannot recover those draws.
* **GITS remains an authorized lab tool candidate.** In R6 under apis/DirectX, recorder/captureCustomizationLayer.cpp Pre(OMSetRenderTargets) maps handles to heap keys and indices, including contiguous ranges. layers/command_list_split/commandListStateService.cpp StoreCommand tracks both RSSetShadingRate and RSSetShadingRateImage and emits copies around lines 604–610. A minimal diagnostic layer could track list reset, PSO, render pass, RTV writes and known color passes per command list, avoid recording payloads, and restore the exact previous image, base rate and combiners before subsequent draws. Keep images alive until fence completion. Skip unknown state, bundles, aliases, unsupported sample counts and UI. Descriptor reuse, multithreaded lists, state copies and barriers incur costs. Profile layer-off vs observe-only first. Target identity alone cannot classify safe draws across games. No integration, overhead measurement or distribution permission is implied.

**Next.** Obtain an authorized, independently representative pixel-bound pass and measure deletion against its optimized baseline before attempting a predictor. Preserve the external delivery investigation independently. No reason to inflate this scene or tune it until it passes.
