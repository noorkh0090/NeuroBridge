# Phase 67 — Advanced raster measurements

**Hold training.** The additional quality-matched p95 opportunity did not reach 1 ms. In Bistro, cutting opaque pixel shader invocations by 47% saved 0.599 ms mean while worsening both quality and p95. Neither renderer permits an external window consumer to change a draw already submitted.

## Reproduction

From repository root on a 1080p Windows desktop with the existing environment:

```powershell
.\.venv\Scripts\python.exe -B research\experiments\phase67\suite67.py
.\.venv\Scripts\python.exe -B research\experiments\phase67\test67.py
```

The [runner](experiments/phase67/suite67.py) builds Release samples and runs independent guarded processes with at least 25 s between cases. Ctrl+C cancels. No games, Skydive, production launcher changes or model training. Runs below used the same individual build/run/reduction functions during development, separately timestamped. The assembled command has not had an additional full hardware replay. Use a fresh ignored build/v67 directory for a clean restore. Leave free disk space for two private Bistro copies and ~1.2 GB of local color buffers. No third-party tree, model, object file or executable is distributed.

- Same Core Ultra 5 125H host as the [driver snapshot](DRIVER_CAPABILITY_MATRIX.md). Bistro reported Intel Arc Graphics D3D12. Both integrations require OPTIONS6 Tier 2 and 8×8 tiles. MiniEngine uses its hardware adapter selection and requires R11G11B10 typed loads. No new per-process PCI trace or evidence of active driver-injected shading. Existing material, depth, shader compiler and driver optimizations stay in place.
- Set NB_INTEL to the [local reference root](EXTERNAL_REFERENCES.md), default D:\Intel Projects. [Restore](experiments/phase67/restore.py) copies GameTechDev [VALAR](https://github.com/GameTechDev/VALAR) with Microsoft MiniEngine, checks NuGet endpoint and package ID/version from packages.config. [Origins and SHA-256](../results/phase67_20261222T175855.883248Z/origins.json) cover zlib-msvc-x64 1.2.11.8900, DirectXMesh desktop 2021.1.10.1, DirectXTex desktop 2021.1.10.2 and WinPixEventRuntime 1.0.210209001. These are observed hashes, no independent signature audit. Local VS 18 v145, SDK 10 D3D12 headers, MSBuild Windows release mapping to x64, HLSL 2018 for older vector ternaries, SDK DXC cs_6_0 for [VALAR-API](https://github.com/GameTechDev/VALAR-API) LP. Original sample builds without the separate XeSS demo's missing submodule.
- [Sponza](experiments/phase67/sponza.py) retains Legacy and adapts Intel LP to the existing nine constants and three UAVs. Upscaled velocity and quarter rate disabled, unused accesses compiled away. Fixed images use the same dispatch grid. Sponza and hero, 1920×1080, no debug overlay, fixed exposure, Present without VSync. Two deterministic translations with a cut, 32 ticks per block, first eight excluded. Six forward/reverse sweeps, 144 timed samples/mode. Query zero measures queue elapsed time between MiniEngine readback boundaries including bubbles, Present work and waits. Read after the resolve fence, tagged two updates back. The unchanged blocking scene Finish(true) host interval includes GPU completion. Never add it to GPU time. Bind67 includes rate state and image binding, Map67 includes dispatch and transitions toward next-frame use. No isolated barrier duration or GPU utilization inferred.
- [Bistro](experiments/phase67/bistro.py) extends [Phase 66](PHASE66_REALISTIC_RASTER.md) via a separate build. Camera time 3.00–3.45 and 8.00–8.45 s at 50 ms steps, eight stable warm-up yields then 20 timed frames per sweep, 120 per mode. WholeFrame ends before Present. Host intervals include waiting. No cross-renderer timing comparison, physical display FPS, isolated CPU instruction cost, reliable energy or bandwidth numbers. Guard coverage insufficient for attribution, ACPI only, peak 92.05 °C across cases. Per-case GPU frequency and throttle state unknown.
- Separate seventh diagnostic sweeps. Four pre-UI images per mode across two adjacent pairs with temporal state reset at the cut for scoring. Phase 65 luma metrics, nonoverlapping 8×8 SSIM, Sobel edge MAE and change in signed error. R11G11B10 translated to clipped sRGB8 for MiniEngine. Thresholds 40 dB, .99 SSIM, edge ≤2, temporal ≤1. No protected HUD in these captures, no proof of game UI preservation. Uniform 1×1 differs by at most one byte level from native. Temporal filter history and exposure in Bistro can vary. Percentiles use nearest rank, p99 is exploratory. JSON contains six round distributions and pass means. Buffered logging and timers are common overhead, no subtraction.

## Sponza Tier 2

[Measured traces and summaries](../results/phase67_20261222T175855.883248Z/sponza/) · [implementation](experiments/phase67/sponza.py). Milliseconds. PS M is mean millions of invocations across the model scene query, including work outside opaque color. Thresholds .075/.15/.30, K 2.13, environment .05. Only motion LP requests scene velocity. The other LP paths decide from luminance. Hero receives full rate. Fixed images pay generation cost too.

| Mode | Mean | p50 | p95 | p99 | Color | Map | PS M | Mean saved | PSNR / SSIM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Native |8.444|8.586|9.854|11.031|3.114|–|3.108|–|reference|
| Map 1×1 |8.521|8.695|9.670|10.339|3.134|.005|3.108|−0.91%|101.41 / 1.000|
| 1×2 |7.841|7.974|8.477|8.778|2.714|.005|2.049|7.14%|34.51 / .9324|
| 2×1 |7.655|7.637|8.746|9.365|2.483|.005|2.170|9.35%|34.97 / .9530|
| 2×2 |6.609|6.896|7.435|7.999|1.680|.005|1.507|21.73%|31.95 / .8897|
| Legacy |8.346|8.193|9.330|10.275|2.903|.302|2.714|1.17%|43.76 / .9850|
| LP conservative |8.419|8.509|9.393|9.578|3.118|.107|3.065|0.30%|55.10 / .9990|
| LP balanced |8.371|8.620|9.311|9.497|3.067|.106|2.992|0.87%|49.50 / .9966|
| LP aggressive |8.305|8.144|9.475|10.217|3.007|.106|2.830|1.65%|44.31 / .9897|
| LP motion |8.263|8.273|9.039|9.292|2.985|.182|2.895|2.14%|46.54 / .9938|

Motion won six mean comparisons here, edge .649 and temporal .420. Balanced had .244 and .211. Native host mean 8.446 including 7.259 in scene finish. GPU bind interval around .0005 ms excludes most transition work. [Held-out camera offset and moving sun](../results/phase67_20261222T180906.191656Z/light/) gave native 8.705/10.078 mean/p95, balanced 8.496/9.112 (.9964), motion 8.455/9.459 (.9934), fixed 6.707/7.532 (.8985). Native p99 16.813 and p50 8.362 versus motion p50 8.412 caution against a guaranteed win.

![Sponza crops](../results/phase67_20261222T175855.883248Z/sponza/crops.png)

Crops from the rendered [Intel sample](https://github.com/GameTechDev/VALAR), Sponza by Marko Dabrovic, Frank Meinl/Crytek, Morgan McGuire edits, PBR textures Alexandre Pestana per ModelViewer/Sponza/PBR/copyright.txt. Both sheets show central and lower-left crops plus absolute central RGB difference ×8. No source assets included.

## Restricted oracle

[Separate paired replay](../results/phase67_20261222T180039.360502Z/oracle/) · [reducer](experiments/phase67/reduce67.py). For every tick use a native frame and actual fixed 1×2, 2×1 and 2×2 outputs. Prefer the last eligible rate with maximum RGB error ≤4 on each tile, else full. This uses future knowledge. The same maps run again one tick late including at the cut. CPU selection is free in timing, but the aligned 34,560-byte upload and transitions are included (~.010 ms binding scope). Validated row pitches, all fixed codes and exact uploaded maps on samples. Nonlinear filtering across tiles means the final output can exceed the selection threshold. No mathematical upper bound or material labels.

| Strategy | Mean | p50 | p95 | p99 | PSNR / SSIM | Edge / temporal |
|---|---:|---:|---:|---:|---|---|
| Native |8.741|8.565|9.877|11.318|reference|–|
| Balanced |8.636|8.843|9.459|10.104|49.50 / .9966|.247 / .215|
| Motion |8.773|9.158|9.879|10.180|46.59 / .9939|.642 / .414|
| Current oracle |8.631|8.948|9.881|10.496|52.46 / .9966|.130 / .378|
| Previous oracle |8.599|8.604|9.852|10.167|49.83 / .9954|.319 / .463|

Relative to balanced, current saved .006 ms mean (~.06%) but lost .422 ms p95. Previous saved .037 ms mean (~.43%) and lost .393 ms p95. Maximum RGB deviation rose from 23 to 74 on reuse. Motion did not reproduce its lead. Fixed 2×2 removed 2.419 ms p95 in the first study at rejected quality.

## Bistro within-renderer comparison

[Advanced build](experiments/phase67/advanced.py) · [DX12 instrumentation](experiments/phase67/tier2.inc) · [results](../results/phase67_20261222T180528.556555Z/advanced/). The original [Intel VRS-DoF](https://github.com/GameTechDev/VRS-DoF) object/material decisions remain. LP reads the final pre-UI color SRV through its existing view, with no history copy. Its sampling domain differs from Sponza. It writes an R8_UINT image for the next frame on the same queue. Dispatch ends with a rate-source barrier and list flush restoring the original descriptor heaps and roots. The image is bound only for opaque batches, with override or per-axis MAX with conservative Tier 1. MAX can defeat material protection. Reset to 1×1 and unbind before EndItems may flush. Fixed history resource identity required. No UI, sky, transparency, post or depth shading-rate override. Screen at .15 is a single candidate, no universal Tier 2 rejection.

| Mode | Mean | p50 | p95 | p99 | Z | Forward | PS M | Mean saved | PSNR / SSIM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Native |21.696|21.633|23.625|24.405|5.171|10.362|3.026|–|reference|
| Conservative |21.249|20.895|25.202|26.290|5.236|9.937|2.503|2.06%|51.57 / .9987|
| Balanced |21.120|21.028|23.413|25.201|5.382|9.665|2.349|2.66%|49.41 / .9977|
| Aggressive |20.525|20.483|23.861|25.378|5.366|9.018|1.647|5.40%|36.45 / .9717|
| Fixed 2×2 base |19.886|19.720|22.383|23.910|5.269|8.739|1.412|8.34%|32.62 / .9328|
| LP |21.539|21.443|24.207|25.135|5.123|10.256|1.760|0.73%|36.48 / .9643|
| Conservative + LP |21.098|21.037|24.452|27.861|5.298|9.515|1.604|2.76%|36.43 / .9640|
| No ASSAO |20.110|19.956|22.194|22.837|5.346|10.454|3.026|7.31%|39.37 / .9818|
| No ASSAO or Z pass |17.016|16.750|19.524|21.686|–|12.441|4.095|21.57%|30.25 / .9492|
| No ASSAO, selective Z |19.752|19.741|22.229|23.738|4.331|10.971|3.190|8.96%|30.25 / .9492|
| No opaque color |16.584|16.587|17.532|17.850|9.959|.069|–|23.56%|20.49 / .6569|
| No DoF |19.890|19.565|22.071|22.509|5.240|10.439|3.026|8.33%|26.64 / .8421|

LP map scope .135 ms alone or .171 combined. Combined saved only .023 ms mean over balanced, lost 1.039 ms p95 and failed quality. Balanced won five of six mean rounds versus native and saved .211 ms p95. Host interval increased 21.854 → 21.911. Edge/temporal .179/.249 versus combined 5.915/1.593. [Separate ablation control](../results/phase67_20261222T175419.097417Z/bistro/) retained a real 854.211 ms interval at tag 30204, making balanced mean 26.827 versus median 19.942. Native 21.191 and conservative 19.603. No pooling across builds. No-opaque removal recovered 10.046 ms mean there but only 5.113 here, with depth time changing dramatically. Neither represents a realizable improvement.

![Bistro crops](../results/phase67_20261222T180528.556555Z/advanced/crops.png)

Derived from Amazon Lumberyard Bistro, ORCA 2017, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [original](https://developer.nvidia.com/orca/amazon-lumberyard-bistro). Rows follow JSON order.

### Depth and query interpretation

VanillaSample::DrawSceneDepthPrePass submits opaque meshes front-to-back with VRS disabled. Forward normally tests equal without writing. Depth feeds ASSAO, so compare the last two depth variants against no ASSAO. Clear to camera far, enable reversed-Z-aware inclusive depth and writes in Forward. Selective omits alpha-tested meshes only from prepass. Relative to no AO, removal saved 3.094 ms mean and 2.670 p95, yet Forward grew 1.987 ms and PS calls grew 35.3%. Selective saved .358 mean and lost .036 p95. Reject both. Differences beyond AO are unresolved, including possible masked-material coverage. Depth-only still pays submission, vertex fetch, raster, depth traffic and cutout tests. Native opaque color sample averages 1.832 M input primitives and 1.707 M VS invocations, evidence of geometry scale, not measured Z-pass counters. Early rejection benefit is consistent with the PS delta. Bandwidth, precise early-Z effectiveness and vendor internal culling unobserved. [Intel MaskedOcclusionCulling](https://github.com/GameTechDev/MaskedOcclusionCulling) needs projected occluders and bounds before submission. No such inputs or draw authority through WGC.

Phase 66's device failure is not causally diagnosed. Avoided spanning lists by opening one query per diagnostic opaque batch and resolving before EndItems can reset the list. Flush, signal a dedicated direct queue fence, await completion, verify device, map only the defined range before reuse. Forty-four positive rows from 11 modes, identical primitive counts on matching ticks. Sponza uses its own query after scene completion with corrected read range. No query waits in timed sweeps. Early pilots 175601 and 175756 excluded for Release timer elision and mismatched nesting around Finish respectively. Initial light case 180755 ended with 0xc0000005 after its final tick. Local PDB resolved offset 0x29c76 to TextureRef destructor, TextureManager.cpp:182. Hero resources survived texture cache teardown. Releasing the hero model alongside Sponza before Renderer::Shutdown yielded exit zero on 180906. Keep failed evidence separate.

## Budget and decision

No positive incremental p95 budget for exposed inference, synchronization or extraction. Even treating the previous oracle mean advantage as repeatable would leave only 37 µs average including all extra work. A hypothetical 240×135×4 FP16 tensor of local contrast, two directional gradients and change costs 259,200 bytes. One byte per rate adds 32,400. One producer write and consumer read per tensor totals 583,200 logical bytes per prediction before layout conversion, caches and fences. No NPU measurement. At 60 Hz every 1/2/4/8 frames would consume about 35/17.5/8.75/4.37 MB/s logically, with additional reuse ages up to 0/16.7/50/116.7 ms before inference. A previous-frame asynchronous classifier would need to identify high-cost low-error tiles beyond LP. Deadline misses or scene changes require current GPU fallback. Event-only recomputation still needs change detection. One stale tick already worsened error. No training.

**Next experiment:** test a GPU-only external fast path that measures scene-change confidence on a compact grid and skips redundant enhancement on unchanged regions, preserving current-frame geometry and UI with a full-rate fallback. Compare against native bypass and GPU Sharp on held-out motion and text. Count all detection and composition work. Require ≥1 ms p95 net removal and no delivery or quality regression, then another ≥1 ms over the best GPU-only decision before neural work. VRS and depth decisions here require renderer cooperation. Only the sampling, change-detection and quality tests transfer directly to independent capture.
