# Phase 70 — Hardware recovery and offload screen

**Build environment restored. Hardware qualification stopped before launch.** After authorization, the signed Microsoft Build Tools 2026 installer exited 0. Discovery found version 18.13.12514.329, MSBuild 18.13.2, MSVC 19.52.37032 (v145) and Windows SDK 10.0.26100.0. The full suite command below built the Release Phase 68 probe and private Bistro executable sequentially. After 25 seconds of cooldown, the [passive check](../results/phase69_20261225T173411.241200Z/qualification68/bistro.json) recorded a 96.05 °C ACPI zone (95 °C emergency limit). CPU core temperatures were unavailable. No Bistro process launched, no retry and no Phase 69 native build. [Suite status](../results/phase69_20261225T173411.241200Z/status.json). The prior [2170 termination](PHASE68_NEURAL_OFFLOADING.md) remains unqualified. No new GPU/NPU, fallback, energy, temporal quality or contention measurements.

Initially [clean CMake probes](../results/phase70_20261225T172409.624920Z/build.json) failed for both 2026 and 2022. The cached Community path was stale. The registered Installer directory and vswhere executable were missing, and only SDK UnionMetadata remained.

## Recovery and reproduction

Use [Microsoft Build Tools](https://visualstudio.microsoft.com/downloads/) with Desktop development with C++, MSBuild, [MSVC v145](https://learn.microsoft.com/en-us/cpp/overview/what-s-new-for-msvc) x64/x86 and [Windows 11 SDK 10.0.26100](https://learn.microsoft.com/en-us/visualstudio/install/workload-component-id-vs-build-tools). The earlier run used VS 18. [Discovery](experiments/phase66/native_tools.py) queries [vswhere](https://github.com/microsoft/vswhere/wiki/Find-MSBuild) when present, developer environment, PATH, installation trees and registered Kits roots. It verifies compiler, platform targets, headers, RC and x64 libraries, then selects both builds consistently. VS 17/v143 is an untested alternative. A separate CMake tree keyed by toolchain, SDK and paths preserves historical artifacts and excludes the old instance.

From the repository root with the existing [Bistro prerequisites](PHASE69_PARALLEL_DEPTH.md):

```powershell
.\.venv\Scripts\python.exe -B research/experiments/phase70/screen.py
.\.venv\Scripts\python.exe -B research/experiments/phase69/suite69.py --offline
foreach ($n in 55,56,65,66,67,68,69,70) { .\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase$n }
# For a separately authorized new run after the emergency resolves
.\.venv\Scripts\python.exe -B research/experiments/phase69/suite69.py
```

37 tests passed, including control coverage, synthetic SDK discovery, late results, negative controls and archived timing checks. [Offline run](../results/phase69_20261225T172534.177278Z/status.json) patched seven private sample files, compiled the two encoder shaders and evaluated six binary input pairs with zero errors and six corruptions detected. The extra far shader, native DLLs, driver synchronization and clean Windows shutdown still require hardware validation.

## Ownership and comparison

* Phase 68 synchronously requires both request terminal status and callback publication before reuse. Callback event and atomic storage outlive requests. Timeout latches failure and retains ownership for process exit. This wait applies only to the serial reference.
* Phase 69 has no inference callback. Each of two workers waits on its own GPU fence and request. Acquire/release publishes results. Reserve before transition and Flush so saturation avoids that work. AO and DoF decisions read only the current sequence, without waiting on a worker. Worker errors invalidate the run. Only shutdown waits on completion events (7 s per occupied lane), then joins before releasing request, tensors, heap and device. The process watchdog remains the outer bound. Shared GPU queue pressure can still delay rendering.
* The guarded launcher builds sequentially, cools 25 s before each replay, requires complete Phase 68 logs and reuses the verified links. Six alternating rounds of 20 measured frames per mode, eight stable warm-ups and four diagnostics. Four ASSAO presets × two blur counts × normal/reduced far × tile rejection off/on give 32 static GPU controls. Compare fused GPU, shadow and hybrid on the same Phase 68 parent. Re-rank passing controls by mean and p95. Check recorded AO blur draw and far dispatch counts against decisions. Counts describe API work, not tile invocations. Shadow minus parent includes all contention and instrumentation. Keep Phase 65 quality gates and require ≥1 ms full-frame p95 improvement pooled and each round. No credit for expired work or deleted effects.

## Opportunity ranking

[Recomputed evidence](../results/phase70_20261225T172409.624920Z/screen.json) uses the successful Phase 67 [Bistro](../results/phase67_20261222T180528.556555Z/advanced/) and [Sponza](../results/phase67_20261222T175855.883248Z/sponza/) timestamp archives. Verified six round p95 values per arm. Excluded diagnostics and failed processes. Native frame p50/p95/p99 were 21.633/23.625/24.405 ms (120 Bistro frames) and 8.586/9.854/11.031 ms (144 Sponza frames). Pass scopes can nest. Overlap and transfer implications below are hypotheses.

| Priority | Measured opportunity | Constraints and decision |
|---|---|---|
| 1. Opaque material and lighting | Bistro Forward mean 10.362 ms, p95 11.522. Omitting opaque draws changed frame p95 by 6.093 ms, but SSIM fell to .657. Balanced shading saved only .211 ms at p95 and lost two rounds. | Intel VRS-DoF vaMaterialFilament.hlsl combines IBL, directional and punctual lighting in EvaluateMaterialAndLighting. No isolated removable lighting or material cost. Test a light-list ablation first in an owned renderer. Compact light bounds could overlap Z, while per-pixel material inputs require much more traffic. Missing lights and specular changes pose high quality risk. Requires scene access. |
| 2. Shadow updates | No isolated shadow timestamp. Bistro waits for stable shadows. Intel VALAR ModelViewer.cpp renders a sun shadow pass but its timer is absent from the archived Release trace. | Bounds and dirty flags are small and may be available early. Incorrect reuse causes moving shadow errors. Require a dynamic-light reference and a named update contract before estimating savings. |
| 3. Post-processing | Bistro TonemapAndPostFX mean 3.663 ms includes DoF. PP_Tonemap alone averaged 1.157 ms, CMAA2 .490 ms. Sponza Post Effects averaged .654 ms. | Final color is externally available but arrives late. Dense maps have little slack and risk temporal exposure shifts. No independent pass deletion evidence. |
| 4. AO and DoF | Removing whole effects saved 1.431 and 1.553 ms p95 separately. Both failed quality. Far blur averaged .739 ms. | Freeze further tuning pending the combined screen. If it misses the gate, stop this track. The missing native comparison cannot establish a failure or a win. |

[Phase 68 links](../results/phase68_20261225T123048.414883Z/links.json) verified 720 chains. At 64,800 bytes per edge the shared FP16 Add path averaged .744 ms with .892 ms p95. That includes compute and both handoffs. No subtraction from raster p95 or inference estimate for the 129,600-byte encoder.

[VALAR](https://github.com/GameTechDev/VALAR), [Masked Occlusion Culling](https://github.com/GameTechDev/MaskedOcclusionCulling) and [D3D12 VRS](https://learn.microsoft.com/en-us/windows/win32/direct3d12/vrs) require application input and activation. Driver support alone does not enable them. Existing GPU rejection is already included in native timings. No isolated driver optimization savings were measured. Sponza fixed 2×2 saved 2.419 ms p95 but failed quality, while passing LP balanced saved .542 ms. Window capture cannot cancel previous draws. No portable, quality-passing offload with measured headroom was identified, so no new alternative prototype or training was justified.
