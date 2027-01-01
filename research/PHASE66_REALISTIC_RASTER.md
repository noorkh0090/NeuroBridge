# Phase 66 — Material-aware raster shading on Bistro

**Continue GPU-only validation. Hold neural training.** Intel's existing VRS-DoF sample offers a larger opportunity than Phase 65's lightweight scene. Its fastest configuration visibly softens detailed materials. The two high-fidelity settings saved under 0.7 ms on average with inconsistent paired wins. No game was run.

[Measurements](../results/phase66_20261222T125554.257606Z/summary.json) · [GPU timestamps reduced to scope durations](../results/phase66_20261222T125554.257606Z/gpu66.txt.gz) · [Host intervals](../results/phase66_20261222T125554.257606Z/host66.txt) · [Watchdog](../results/phase66_20261222T125554.257606Z/guard.json) · [Capabilities](DRIVER_CAPABILITY_MATRIX.md) · [Visual review](TEST_HANDOFF.md)

## Reproduction

```powershell
.venv\Scripts\python.exe -B research/experiments/phase66/suite66.py
```

Windows desktop, 1080p display, VS 18 Community x64 v145, Windows SDK, existing project environment and [Intel VRS-DoF](https://github.com/GameTechDev/VRS-DoF) MIT snapshot R15 in [the registry](EXTERNAL_REFERENCES.md). Set NB_INTEL to override D:\Intel Projects. Use only the trusted pinned local layout. [Prepare](experiments/phase66/prepare.py) copies into a new ignored build directory, adds missing standard headers, removes a conflicting legacy DXC declaration and tolerates modern compiler warnings. MSBuild uses the copied upstream NMake prebuild including BinaryToCppEmbedder for shaders and fonts. No installation. The first clean reproduction lacked that utility, corrected before final clean Release verification.

[Automation](experiments/phase66/auto.inc) uses AutoBenchTool, the original mini-script, material packs, flythrough, lighting, shadow setup, IBL, transparency, DoF and CMAA2. The sample's default high shading complexity is unchanged. Nominal camera time 3.00–3.55 s in 50 ms steps, play speed zero, eight stable settling yields per block. Six sweeps in three forward/reverse pairs, 12 timed yields per mode per sweep. One continuous case with the Phase 55 guard. An independent final sweep takes three PNGs per setting using the same first three positions. Scene stability and exposure history can still differ. No Skydive or secondary capture requested. A resident PresentMon service was observed, collection state unknown.

The original profiler's whole-frame timestamp pair was restored. Tags follow the query readback ring. GPU duration covers the traced D3D12 frame including UI work before Present. CPU-side intervals span mini-script yields and include waits. Host Hz below is reciprocal mean loop interval, **not** displayed FPS or pure CPU submission. Buffered scope logging adds overhead. GPU duty, frequency, isolated submission cost, physical delivery and per-mode energy unavailable. Optional telemetry insufficient, sampled ACPI maximum 89.05 °C, no CPU temperature conclusion. [Reducer](experiments/phase66/report.py) can replay archived timings without GPU access by supplying the result directory as its sole argument.

## Same-renderer comparison

Milliseconds, pooled nearest-rank percentiles, 72 frames each. Material offsets and directional choices apply through vaRenderMaterial::ComputeShadingRate. Of 131 supplied material XMLs, 115 have zero offset, 10 have −2 and 6 have −1. 67 prefer horizontal shading. Static names indicate requested base rates. DoF adds the existing conservative object blur test, max rate index 3 and offsets −0.25, +0.05 or +0.25. No separate material-neutral ablation. The original optimizer repeatedly scores materials over camera samples and changes preferences. Retained shipped tuning instead of running an unbounded calibration within timing.

| Mode | Mean | p50 | p95 | p99 | Forward | Host Hz | Mean saved | PSNR / SSIM |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Native |20.849|20.431|22.500|24.415|9.793|47.87|—|reference|
| 1×2 or 2×1 |19.765|19.364|21.773|22.328|8.643|50.58|5.20%|36.72 / .968|
| 2×2 |19.108|18.751|20.889|22.397|8.152|52.11|8.35%|32.27 / .918|
| 2×4 or 4×2 |18.118|17.891|20.278|20.896|7.565|55.15|13.10%|31.30 / .901|
| 4×4 |17.746|17.447|20.411|21.082|7.245|56.18|14.89%|29.57 / .870|
| DoF balanced |20.193|20.020|21.257|22.116|9.352|49.35|3.15%|51.07 / .998|
| DoF conservative |20.269|20.244|21.036|21.365|9.442|49.21|2.78%|56.80 / .9995|
| DoF aggressive |19.410|19.145|21.024|21.310|8.554|51.15|6.90%|36.56 / .967|

Balanced and conservative beat native on four of six paired means each. Conservative pooled p95 improved 1.464 ms, but aggressive gained only .012 ms more at materially lower quality. Even 4×4 buys only .625 ms at p95 over conservative and loses fidelity. These are differences of pooled percentiles. They cannot establish an optimal map bound.

Phase 65's luma block SSIM and PSNR applied to pre-UI PNGs. Native-edge MAE / temporal error change MAE were .105 / .063 conservative, .299 / .154 balanced, 5.717 / 1.781 aggressive and 14.364 / 4.041 at 4×4. Two transitions give limited motion evidence. No independent text or per-material segmentation score. Sign frames and reflective paving lose high-frequency structure. Rows follow replay order in the JSON. Columns show façade, paving and façade absolute RGB difference ×8.

![Bistro crops](../results/phase66_20261222T125554.257606Z/crops.png)

Rendered, cropped, labeled and differenced from [Amazon Lumberyard Bistro, ORCA, 2017](https://developer.nvidia.com/orca/amazon-lumberyard-bistro), Amazon Lumberyard, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No original scene assets redistributed.

## Limits and failures

- Windowed startup produced 1540×845. Excluded before timing. Process DPI awareness plus borderless mode fixed the actual texture size. The measured campaign completed independently of later instrumentation experiments.
- Whole-frame pipeline statistics failed twice with 0xc0000005 at offset 0xe526b, mapped to vaTextureDX12.cpp:1082 while naming a fence. Narrowing to Forward yielded Present failures and missing GPU rows despite exit zero. Cause unresolved. No PS count accepted. Excluded the unsafe query modifications from the reproducible build. Added Present failure rejection. See [attempt ledger](../results/phase66_20261222T125554.257606Z/attempts.json). Final clean rebuild and offline reduction verified separately, no further hardware run.
- Tier 1 uses RSSetShadingRate per draw. No rate image or map pass exists here. The [Phase 65 LP](PHASE65_RASTER_FEASIBILITY.md) .077 / .069 ms figures belong to different scenes. Its original LP shader expects color UAVs, a dedicated compute binding layout and an R8_UINT output. Bistro's command-list rate cache and material sorting bind per-draw state with default combiners. A safe image path requires color history, resource barriers, image combiners and restoration across list flushes. This exceeds a minimal compatibility patch.
- VALAR ModelViewer includes Sponza, but isolated MSBuild EnsureNuGetPackageBuildImports failed at zlib-msvc-x64.1.2.11.8900. DirectXTex, DirectXMesh and WinPix targets also absent. XeSS-VALAR lacks its XeSS submodule. DynamicCheckerboardRendering is a separate temporal reconstruction renderer. DeferredCoarsePixelShading uses compute and legacy DXSDK paths. Neither was executed or substituted for a controlled Tier 2 comparison.

## Decision

Native Forward dominates at 9.793 ms, followed by depth prepass 5.265 ms and tonemap/post 3.411 ms including nested effects. At 4×4 Forward still costs 7.245 ms. Further reducing invocations cannot remove vertex, depth and bandwidth costs. Do not add nested timer scopes. Neither a measured deletion ceiling nor a quality-matched oracle beating the best GPU path by 1 ms p95 exists yet.

For calibration, test whether existing material sensitivity optimization generalizes to unseen viewpoints before learning a substitute. For real time, investigate only an adviser that protects high-value edges while allowing more coarse shading elsewhere. Reuse compact features when available. Four FP16 values per 8×8 tile plus a byte decision cost at least 291,600 logical bytes/frame (17.50 MB/s at 60 Hz), excluding extraction, cache traffic, layout conversions, inference and fences. Previous-frame prediction also risks stale decisions. These costs must fit inside any gain. A completed external capture cannot alter earlier game draws. No general deployment route demonstrated.

Next measure pass deletion and an offline quality-constrained map against the conservative GPU policy on this renderer with held-out camera segments. Resolve counter validity independently. Keep both 1 ms screens and the external queue study pending.
