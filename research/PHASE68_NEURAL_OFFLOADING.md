# Phase 68 — Direct GPU workload replacement

## December 25 recheck

[Link matrix](../results/phase68_20261225T123048.414883Z/links.json) completed on GPU.0 and NPU.0 with 720 verified chains and 216 detected corruptions. Staged → shared FP16 Q1 Add round-trip means in ms were .941 → .744 (240×135), .993 → .809 (480×270), 1.880 → 1.193 (960×540) and 4.945 → 3.279 (1080p). ACPI peaked at 90.05 °C during links and 93.05 °C during Bistro. Optional telemetry coverage was insufficient.

[Bistro](../results/phase68_20261225T123048.414883Z/bistro.json) used the existing Release sample and a refreshed probe after cooldown. Despite the host completion marker, Windows reported exit 2170, event 1000 exception 0x87a. Only the NPU.0 header and one untagged sample remained in the probe log. [Unqualified offline recovery](../results/phase68_20261225T123048.414883Z/unqualified.json) matched 120 WholeFrame records per mode and four images each. Native averaged 20.006 ms, concurrent 20.275, shared shadow 26.840 and staged shadow 26.826. No confirmed overlap, isolated request latency or functional replacement gain. Investigate probe recreation and log truncation during shutdown before another run. No automatic retry.

## December 24 initial attempt

**Hardware qualification blocked.** The [single preflight](../results/phase68_20261224T163729.570631Z/links.json) recorded a valid 97.05 °C ACPI zone reading at the 95 °C emergency stop. CPU core and package temperatures were unavailable. CPU utilization was 90.91% while a separate sample build was underway. This was not an idle thermal study. No causal attribution or power estimate. The watchdog raised before init55, with zero rows. No retry, NPU execution, game, renderer replay or Skydive interaction followed. The full command now builds sequentially and allows a cooldown before measurement.

The new DLL and renderer compiled. Shader compilation and offline graph construction passed. No trained replacement was available locally with a verified contract. **No measured Phase 68 communication, concurrency, image fidelity, device compatibility, hybrid cost or gain.** Keep the GPU path. The timing screen below uses existing measurements only.

## Evidence and decision budget

[Archived reduction](../results/phase68_20261224T163729.570631Z/archived.json) and [paired headroom](../results/phase68_20261224T163729.570631Z/prior_budget.json) derive from [Phase 55](../results/phase55_20261220T165517.491191Z/report.json) and [Phase 67](../results/phase67_20261222T180528.556555Z/advanced/summary.json). The programs, timings and scenes differ. Do not subtract a Phase 55 mean from a Bistro p95.

| Phase 67 control | Frame mean / p95 ms | Mean removed | p95 removed | p95 margin after 1 ms target | SSIM |
|---|---:|---:|---:|---:|---:|
| Original |21.696 / 23.625|–|–|–|1|
| No ASSAO |20.110 / 22.194|1.586 (7.31%)|1.431|.431|.9818|
| No DoF |19.890 / 22.071|1.806 (8.33%)|1.553|.553|.8421|
| Neither AO nor depth prepass |17.016 / 19.524|4.680 (21.57%)|4.100|3.100|.9492|

All removals fail the quality screen. Differences of pooled percentiles give a screening margin for **everything exposed** including feature extraction, synchronization, contention and resolve. They cannot specify an inference deadline by themselves. Six paired p95 differences range .703–2.404 ms for AO and −.530–3.498 for DoF. Precision here uses unrounded records. Bistro balanced Tier 1 achieved 21.120 ms at .9977 SSIM and must also be considered before claiming a net win. Tier 2 combined failed quality. [Phase 54](PHASE_54_RENDER_SAVINGS.md) recovered only .416 ms p95 from AO deletion on another scene. A screen-space model cannot claim the depth prepass saving while consuming depth.

| Old verified Q1 FP16 Add chain | Staged ms | Shared ms | Shared NPU request ms |
|---|---:|---:|---:|
| 8,192 B per edge |.667|.665|.463|
| 65,536 |.985|.971|.555|
| 131,072 |1.327|.971|.584|
| 460,800 |1.294|.985|.568|
| 1,843,200 |2.429|1.648|.702|
| 5,529,600 |6.059|3.610|1.372|
| 12,441,600 |12.418|6.463|2.214|

These means include two GPU requests and one NPU request. At 460,800 bytes explicit staged GN/NG handoff gaps were .128/.141 ms, shared .00033/.00030 ms. Internal visibility costs can move into requests. No physical zero-copy inference. Independent rendering with an NPU stream increased GPU mean .538 → .572 ms (+6.3%, all three pairs slower) on the Phase 54 scene. This includes extra validation, copies and host scheduling. Bandwidth, clocks and package power remain unseparated. These numbers justify prioritizing overlap over serial replacement.

## Ranked resource audit

Read the original VRS-DoF VanillaSample::DrawScene, DrawSceneOpaque, vaGBuffer, vaASSAOLite, vaDepthOfField and vaRenderMesh. Phase 67 native GPU means below are nested where noted. Each skip needs an authorized renderer contract. A captured final window exposes none of the original pre-consumer resources.

| Rank and pass | Producer → consumer and resource lifetime | GPU ms and feasible substitute |
|---|---|---|
| 1. AO generation and filter | D32 depth on R32_TYPELESS after Z, projected depth and reconstructed RGBA8 normals. Half-resolution depth layers and R8/RG8 AO results feed R8_UNORM plus mip before opaque lighting. No motion required. | 1.761 including .506 preparation, .865 generate/blur and .343 apply. Very little same-frame slack. Skip only with valid current AO. Test lower quality and blur count first, then XeGTAO. |
| 2. DoF guidance | Depth and lens settings after Z, tonemapped RGBA8 with linear/sRGB views after lighting. Full R8 circle of confusion, half RGBA16F near/far ping-pong, resolve before CMAA2. | 2.015 including .536 split, .739 far, .421 near and .316 resolve. Predict blur support early in parallel with Forward. Color blur still depends on late color. Compare existing separable plane filtering and GPU tile rejection. |
| 3. Indirect lighting or shadow update | Scene lights, cubemap/IBL, shadow depth, material maps and normal inputs before Forward, R11G11B10 radiance consumed by transparency and tonemap. | 10.362 includes geometry and all opaque lighting. Removing opaque color recovered 5.113 mean with SSIM .657. No isolated lighting budget. Existing cached probes and queued shadow work favor sparse invalidation. |
| 4. Reconstruction and denoising | Tonemapped color and R8 exported luma after DoF, in-place CMAA2 before final stretch. A temporal replacement additionally needs motion, disocclusion and history ownership. | .490 total for CMAA2. No measured stochastic ray pass to replace. Keep compact GPU edge processing. |
| 5. Exposure, bloom, presentation | HDR radiance before tone mapping, reduced luma and half blur feeding color and final RGBA8 output. | Tonemap/post 3.663 inclusive, PP_Tonemap 1.157, half blur .394, final apply .246. Fuse bandwidth-bound GPU work first. |
| Reject direct depth substitution | Meshes, alpha cutouts and camera → D32 required for equal-depth shading and AO. | 5.171. Removing it increased Forward cost and changed coverage. Existing sorting and hardware rejection already apply. |

## Implemented experiment

[Runner](experiments/phase68/suite68.py) · [sample adapter](experiments/phase68/sample.py) · [probe](experiments/phase68/probe.cpp) · [shaders](experiments/phase68/probe.hlsl) · [analysis](experiments/phase68/report68.py).

1. [Links](experiments/phase68/links.py) calls the unchanged Phase 55 DLL with adapter matching, device assertions and changing inputs. Q1 GNG staged/shared AB BA AB, three excluded warm-ups with last-element corruption checks then ten measured chains per block. For each of 240×135, 480×270, 960×540 and 1920×1080 measure one, two and eight bytes per location. The first and last represent packed byte and four-channel **byte volumes** flattened through FP16 ports. They do not establish native U8, INT8 arithmetic or multi-channel layout performance. Per-edge payload ranges 32,400–16,588,800 bytes. Separate setup, waits, handoffs and whole chain. No waiting-time sums.
2. Phase 66 private build with Phase 67 camera segments. Original AO medium one blur, low with one/zero, medium zero, high one, AO deletion, DoF deletion, independent concurrent NPU, extraction only, complete shared and staged shadow paths, shared without AO and shared without DoF. Three forward/reverse pairs, eight stable warm-ups per block, 20 measured frames, four additional diagnostic images per mode. Six round distributions, 120 samples/mode. No automatic test on a commercial game. No driver changes.
3. Independent NPU work starts before Z and drains before the script advances. A callback records completion, the render thread checks terminal ownership. This tests permitted overlap, with no GPU timeline proof of simultaneous execution yet. Real depth modes flush after Z or immediately before DoF. Use the same direct queue, tracked SRV state and a separate list, roots, descriptor heap and fence. The sample's flush restores its own state. Phase 56 helper allocations include unused scratch textures and must be counted in any residency study. Only one request can own a lane. No history reads, cancellation-based reuse or synthetic shading of displayed pixels.
4. DX12 extracts a relative depth edge at 480×270 into 129,600 packed R8 bytes, then converts into 259,200 FP16 bytes. Two shared heaps each round to 262,144 B. Staging instead uses reusable readback/host/upload storage. One 3×3 convolution selecting eight neighbors, ReLU and 1×1 averaging on explicitly verified OpenVINO NPU, latency hint. The fixed analytic filter tests shapes, without learned quality claims. Depth-aware horizontal interpolation writes a separate 1080p RGBA8 diagnostic texture. A changing tag and independent interior pixel checks (absolute tolerance .001) are reserved for diagnostics. Shader markers separate extraction, packing, copy scopes and reconstruction. Host fences include queued renderer work. The request spans submit to callback. GN and NG host gaps include recording/copies, not direct cache measurements. WholeFrame and host yield capture the end-to-end impact including the sample flush. The isolated span starts after that flush.
5. The live output remains GPU-rendered in shadow modes, even on missed deadlines. Diagnostic deletion modes deliberately omit the effect. There is no acceptable trained output to switch to, so functional arm F, useful replacement latency and real savings are unavailable. Serial tests intentionally wait for both endpoints. The reducer computes the signed gap to the fastest passing AO control, or native for the isolated DoF arm, then adds back the measured serial request duration to estimate a replacement request budget. This estimate assumes unchanged overhead. No savings credited for invalid images. Phase 65 luma PSNR ≥40 dB, block SSIM ≥.99, edge MAE ≤2, adjacent error change ≤1. These coarse image tests also need AO-local shadows, thin-edge halos and defocus occlusion review before adoption.

## Reuse and deployment

- [Registry](EXTERNAL_REFERENCES.md), [driver evidence](DRIVER_CAPABILITY_MATRIX.md) and [Phase 64](PHASE64_TECHNOLOGY_AUDIT.md). Hardware support for Tier 2, heap import and queue fences does not activate renderer passes. No demonstrated automatic driver AO/DoF replacement. [ASSAO](https://github.com/GameTechDev/ASSAO) points to [XeGTAO](https://github.com/GameTechDev/XeGTAO), an MIT alternative with depth prefilter, main pass and denoise. XeGTAO was absent locally. No downloads. The shipped sample already uses lower-than-high AO, one blur and half-resolution DoF.
- [Deep Shading](https://arxiv.org/abs/1603.06078) motivates sharing screen-space features. [NNAO](https://github.com/simeonradivoev/NNAO) uses Unity G-buffer access. [BokehMe](https://github.com/JuewenPeng/BokehMe) combines learned and classical rendering with disparity. [OIDN](https://github.com/RenderKit/oidn/blob/master/doc/overview.md) addresses ray-traced noise. [Recurrent denoising](https://research.nvidia.com/publication/2017-07_interactive-reconstruction-monte-carlo-image-sequences-using-recurrent) requires history validation. No compatible local pretrained artifact and redistribution permission established. No new dependencies, external weights or training.
- [NPU remote tensors](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device/remote-tensor-api-npu-plugin.html) and local 2026.5.1 GPU/NPU dx12_remote_run.cpp tests inform heap ownership. Local NPU compiler core/dma_cost_model_utils.hpp and VPUNN README describe modelled layout and hardware costs. They cannot time Windows interop or establish automatic overlap. Quantized ports need separate validation against real weights and depth precision.
- [GITS](https://github.com/intel/gits) DirectX recorder captureCustomizationLayer.cpp observes resource creation and render target binding. For authorized traces follow descriptor writes, heap aliases, subresources, barriers, PSO, draw/dispatch ranges, queue dependencies and last readers. A depth format or Dispatch event lacks effect semantics. Replacing a pass requires output format, mip, root state, fences and downstream expectations. Middleware exposing named resources can generalize by contract, DX12 tracking is API-specific, renderer hooks here are lab-only. No GITS capture, observation overhead or second-renderer replacement measured. Reject universal shader matching per game. Window capture cannot remove a completed draw.

## Independent proposal and reproduction

Test a shared early **depth encoder** producing visibility confidence and defocus support in a single packed map. Spend GPU work only on ambiguous pixels with current-frame depth validation. The GPU computes circle of confusion cheaply already, so credit only blur taps actually skipped. A late AO head must fall back to GPU before lighting while the defocus head has a longer window. Invalidate on camera cuts, lens changes, disocclusions or moving edges. Compare against a GPU-only fused mask first. Measure overlap, fallback frequency and complete p95, without adding separate deletion savings. If neither head can retire meaningful work, stop before training. A portable provider of named depth and effect outputs is a deployment prerequisite.

From repository root, Windows 11, 1080p desktop, existing VS 18 v145, SDK 10.0.26100, CMake, project Python 3.11.9 and OpenVINO 2026.5.1, local Intel VRS-DoF tree under NB_INTEL (default D:\Intel Projects). Keep UI idle.

```powershell
.\.venv\Scripts\python.exe -B research\experiments\phase68\suite68.py
```

Use --build-only for compilation and offline HLSL/graph checks. The separate build steps passed. Five Phase 68 offline tests and 18 prior tests passed with python -B -m unittest discover -s research/experiments/phaseNN for NN 55, 56, 65, 66, 67, 68. The full assembled hardware command remains unexecuted. Keep existing emergency protections and 25-second cooldown. No automatic retries.
