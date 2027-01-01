# Phase 71 — Bistro lighting and material offload

**Decision.** Keep the GPU path. The new complete replay establishes a provisional control. The emergency stop leaves the full preset grid, lighting ablations and any 1 ms hybrid win unverified. Defer the CPU mask candidate for this scene. No game, training, driver change or production integration.

## Hardware evidence, 25 December 2026

[Replay JSON and compressed GPU, host and probe traces](../results/phase71_20261225T175057.222974Z/qualification68/). Reused the verified [Release artifacts](../results/phase71_20261225T175057.222974Z/reuse.json) and [720 link checks](../results/phase68_20261225T123048.414883Z/links.json). Arc DirectX 12, 1920×1080, Bistro, shading complexity 2. Three alternating pairs, eight stable warm-ups per arm, 20 timed frames across two camera segments per round and four separate quality frames. Exit 0 and teardown marker. GPU WholeFrame timestamps, nearest-rank ms, 120 per row. Forward is nested. These are renderer costs, not display latency.

| Phase 68 arm | Mean | p50 | p95 | p99 | Forward mean |
|---|---:|---:|---:|---:|---:|
| Native |20.546|20.337|23.157|23.771|9.570|
| Low ASSAO, one blur |19.810|19.580|23.074|23.765|9.458|
| Low, zero blur |19.625|19.523|21.855|22.593|9.418|
| Medium, zero blur |19.997|19.843|22.521|22.745|9.368|
| High, one blur |20.811|20.590|24.185|25.356|9.392|
| Native plus independent NPU |20.502|20.240|23.308|25.741|9.577|
| Depth extraction and pack |22.895|22.277|26.883|28.482|9.617|
| Shared diagnostic chain |25.917|25.362|31.115|32.793|9.796|
| Staged diagnostic chain |26.021|25.521|30.720|31.615|9.747|

* Low unblurred won both mean and pooled p95 among five passing presets. ASSAO GPU mean fell from 1.748 to 1.105 ms. Frame p95 fell 1.302 ms pooled, but the six paired differences were +1.178, +1.421, +0.480, +2.283, +0.420 and −0.010 ms (rounded). PSNR 48.27 dB, SSIM .99592, edge MAE .549 and temporal MAE .370 passed Phase 65 on two adjacent pairs only. AO and DoF deletions failed at .982 and .842 SSIM. No offload credit.
* Explicit NPU.0, 51.049 ms compilation. Independent request mean 2.038 ms, frame p95 +.151 ms versus native with mixed signs across rounds. The shared depth path increased p95 in every round. It extracted .202 ms, packed .016 ms, measured 2.165 ms submit-to-callback and .396 ms GPU reconstruction. Its 17.362 ms host input fence includes queued graphics. It cannot be added to GPU scope times or interpreted as memory latency. Two 259,200-byte FP16 edges, no effect removed. Staged request 2.242 ms. Neither chain establishes the cost of a small light list or a bandwidth cause.
* First replay after 25 s cooldown had 72 ACPI watchdog samples, peak 89.05 °C, optional SM2 unavailable. Preserve its insufficient CPU coverage label. The restored toolchain built encoder69 and the separate low-raw parent sample sequentially. After 90 s cooldown the [second run](../results/phase71_20261225T175057.222974Z/bistro.json) stopped before timing. Fresh HWiNFO publications two seconds apart showed 14-core mean 60.86 → 71.07 °C, hottest 66 → 86, DTS package 64 → 79, Enhanced package 78 → 98. Current P-core 8, P-core 9 and package/ring throttling asserted. The separate critical flag was false. ACPI stayed 66.05. Channel identity and freshness support the emergency decision, not absolute calibration or equivalence between providers. The 95 °C guard ended the child (exit 1). No retry. No Phase 69/70 32-control winner, hybrid deadline rate, fallback cost or lighting timing.

## What Forward contains

[Phase 70 archive](../results/phase70_20261225T172409.624920Z/screen.json) gave 10.362 ms mean and 11.522 p95. The new native run gave 9.570 and 10.985. Different sessions cannot establish savings. Removing opaque geometry previously saved 6.093 ms frame p95 but lost image content. Forward includes mesh work, lighting and sky. Filament evaluates punctual lights in a uniform loop, with the upstream froxel lookup commented out. Distance, normal and spot rejection precede conditional cube sampling. Basic has a separate loop. The scene lists an intensity-zero sun, ambient and 14 spotlights, eight requesting shadows. Actual uploads and resource use must be checked.

[Instrumentation](experiments/phase71/lighting.py) reuses the private VRS-DoF sample, Phase 66 timer ring and Phase 68 reducer. Hold low unblurred ASSAO, DoF, camera, resolution and full shading rate fixed. An unused uniform selects one change only around the primary opaque draw. No change to shadow generation, alpha coverage or later transparent draws. Compare intact and repeated intact for drift, then inspect each paired Forward and WholeFrame contrast.

| Diagnostic | Scope and limitation |
|---|---|
| Neutral Filament | Skip material loading on non-cutouts. Changed BRDF inputs can also change downstream work. |
| Albedo versus flat | Proxy for base texture evaluation including compiler dead-code effects. Neither isolates every material channel. |
| Directional or punctual off | Basic and Filament. Punctual includes shadow consumers. |
| IBL off | Filament local and distant evaluation. Excludes probe creation. |
| Cube lookup off | Preserve the punctual loop. Sampling changes attenuation and downstream shading. |

Reject missing or differing uploaded counts, missing tags and ineffective flat output. Suppress absent-light contrasts. Resource counts alone cannot prove shader activity. Review image differences and control spread before attribution. Never sum overlapping ablations. [SDK DXC checks](../results/phase71_20261225T180439.106669Z/offline.json) compiled six representative ps_6_0 permutations with and without the offline consumer (Basic unchanged). These use synthetic material macros. The new C++ harness, asset permutations and live descriptor bindings remain unverified.

## One offline candidate and alternatives

[CPU prototype](experiments/phase71/clusters.py) uses 32×18×8 frustum cells with logarithmic depth, bounding balls, conservative cone rejection and a separate emissive radius. One 32-bit word preserves shader order. [Geometric evidence](../results/phase71_20261225T180358.737899Z/clusters.json) uses real XML lights and three synthetic horizontal views, 90° horizontal FOV, depth .125–32. All ranges are 200 so distance alone rejected nothing. Cone rejection excluded 2,347, 430 and 414 of 64,512 pairs per view (3.64%, .67%, .64%). No required light omitted across 1,741,824 point checks at corners and centers. Deliberately empty masks failed every view. This is unweighted occupancy, not shaded pixels, timing or image equivalence.

* CPU can start from the camera and ordered light snapshot before Z. Fourteen packed shader records cost 896 B, plus camera data. Output 18,432 B, versus 36,864 B for a full set of 16-bit lists with four entries per cell before offsets. More than 32 lights requires fallback or another format. At Forward command recording take one immutable, complete, matching frame/camera/list snapshot or immediately use the original GPU loop. [Offline shader](experiments/phase71/offline71.py) also defaults to all lights outside coverage. A live upload would need per-frame descriptors and storage retained through the graphics fence. No live binding or deadline claim.
* Low-unblurred Z and AO average 5.014 and 1.105 ms on GPU. This is potential independent work. The CPU can record Forward earlier, so the actual publication window needs host timestamps. An NPU mask adds submission and visibility costs to the same small input and output. Prior 64,800 B shared Add chain .744 ms mean included both handoffs. Do not extrapolate it. Broad cones leave little opportunity even before consumer cost. Reject NPU development here.
* Per-pixel material and IBL work depends on visibility, derivatives, normals and textures. Even one 1080p RGBA16F field is 16,588,800 B each way. Prefer GPU sampling. Shadow dirtiness can be decided early using light and caster revisions, but this replay waits for stable shadows. No dynamic update savings measured.

[Filament](https://github.com/google/filament/blob/main/filament/src/Froxelizer.cpp) provides CPU clustering. [Intel tiled culling](https://github.com/GameTechDev/DeferredCoarsePixelShading/blob/master/ComputeShaderTile.hlsl) and [VALAR](https://github.com/GameTechDev/VALAR) FillLightGridCS use GPU tile tests. Depth bounds tighten rejection but depend on a depth pass. [Wicked Engine](https://wickedengine.net/category/devblog/2019/02/24/thoughts-on-light-culling-stream-compaction-vs-flat-bit-arrays/index.html) compares bit arrays with compact lists. [Virtual shadow maps](https://dev.epicgames.com/documentation/unreal-engine/virtual-shadow-maps-in-unreal-engine) illustrate page caching and invalidation. Reuse renderer implementations when their resource contracts match. Driver support for compute, VRS and shared resources does not activate these algorithms. Hardware caches and ordinary driver scheduling are already in the baseline, with no separate speedup attributed. An authorized renderer needs the ordered light buffer, camera, shadow indices, material shaders and draw deadline. WGC and color-only upscaler interfaces cannot replace work upstream.

## Reproduction and decision gate

From the repository root with the existing Intel tree and Windows SDK, offline only:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B research/experiments/phase71/offline71.py
& $py -B research/experiments/phase71/clusters.py
foreach ($n in 55,56,65,66,67,68,69,70,71) { & $py -B -m unittest discover -s research/experiments/phase$n }
```

43 tests passed across these suites, including re-reading all 13 arms from compressed traces. Future hardware runs only after the current emergency clears and the existing watchdog passes. Use `& $py -B research/experiments/phase69/suite69.py` for a fresh matched 68–70 campaign and separately `& $py -B research/experiments/phase71/suite71.py` for the diagnostic replay. Stop on failure. Rebase any replacement onto the fastest passing GPU control before claiming ≥1 ms p95 savings pooled and each round, with Phase 65 quality and temporal gates. Prioritize measuring active punctual and cube costs first in the lab. For an external product, investigate upstream queue latency instead of relying on unavailable light data.
