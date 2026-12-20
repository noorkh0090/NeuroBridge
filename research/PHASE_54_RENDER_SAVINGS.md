# Phase 54 — Is there enough rendering work to pay for prediction?

**Reject training for this pass.** Across the five GPU scenes, removing screen-space ambient occlusion (AO) altogether recovered **0.416 ms** at GPU p95. An offline exact mask beat the adaptive GPU classifier by **0.135 ms**, but full shading already beat that classifier. Against the strongest exact pooled baseline the mask saved just **0.0485 ms**. Both [Phase 53 gates](PHASE_53_ARCHITECTURE_REVIEW.md) require 1 ms. There is no case for paying additional prediction and synchronization costs here.

## Deployment first

| Boundary | Can it affect an existing commercial game? | Practical limit |
|---|---|---|
| Game settings, built-in dynamic resolution, XeSS or FSR where offered | Yes, via user-selected supported options | Most credible first control. Can lower original render cost. Cannot install our own tile policy this way. |
| Authorized engine source or a documented render-pass extension | Only with a cooperating title or developer | Own the expensive pass before shading, access motion/depth and schedule queue handoffs. A developer-supplied material quality or sample-budget interface would also work without giving an extension the whole command list. |
| D3D11 compute shader or D3D12 compute/raster | Requires control over dispatch or draw | D3D11 supports explicit per-tile branching. D3D12 Tier 2 VRS changes raster shading frequency, not arbitrary compute or geometry. An application cannot set a rate image on somebody else's draws through a captured window. |
| OptiScaler provider | Conditional on supported upscaler calls, permission and distribution terms | [Phase 53 source audit](PHASE_53_ARCHITECTURE_REVIEW.md) places evaluation after most shading. Could replace a resolve. Cannot retroactively save AO. Waiting for a producer on the caller's unsubmitted list risks deadlock. |
| External WGC + GPU presentation | Works with compatible capturable windows without game changes | Can scale an explicitly reduced game resolution. Pays capture/composition cost, lacks scene depth and cannot remove prior shader work. Compare against the game's own scaling first. |
| Authorized offline texture packs or engine asset pipeline | Possible for games with permitted asset replacement | A learned map could select compression or mip budgets at load time without per-frame transfers. Compare to an offline GPU-only asset build. No benefit expected for games already shipping optimal assets. |

[Cauldron](https://github.com/GPUOpen-LibrariesAndSDKs/Cauldron) is an open DX12/Vulkan host for future experiments needing actual scene buffers. [Godot compositor effects](https://docs.godotengine.org/en/stable/tutorials/rendering/compositor.html) illustrate explicit extension points, subject to renderer stage and available buffers. Neither grants access to shipped titles. A new engine dependency would add little to this first rejection test. No injection, game launches, production processing changes or third-party binaries.

## Reproduce

From the repository root on Windows with the project venv (OpenVINO including its CMake package, NumPy, OpenCV), Visual Studio x64 C++ tools, Windows SDK and CMake:

```powershell
.\nb.cmd research54
```

The [suite](experiments/phase54/suite.py) builds Release, compiles HLSL, checks the existing emergency guard, probes the adapter, validates images, measures six replays and runs a separate guarded import probe. Wait at least 25 s between replay cases and before the custom probe. A case is a single interleaved workload, with no idle delay between its short strategy blocks. Ctrl+C stops at Python boundaries. The guard checks before draws and samples in the background. Fence waits have a 3 s timeout. Failed or incomplete cases do not qualify. See new `results/phase54_<UTC>/report.json`.

This execution used Python 3.11.9, OpenVINO 2026.5.1, MSVC 19.52 x64, SDK 10.0.26100 and Intel device 0x7D55. [Raw run](../results/phase54_20261220T163332.283716Z/report.json) completed through the launcher. The [pooled screen](../results/phase54_20261220T163332.283716Z/gpu_screen.json) was computed from its unchanged rows and the [custom probe](../results/phase54_20261220T163332.283716Z/custom_heap.json) ran separately after cooldown in response to the first heap failure. Both steps are now included in the command. The original report's unverified import field predates that follow-up. No repeated hardware run to test packaging.

## What the renderer measures

[Native D3D11](experiments/phase54/render.cpp) executes [SM5 compute passes](experiments/phase54/scene.hlsl) offscreen. The orthographic scene produces an RGBA8 color/depth buffer with detailed masonry and railings, smooth sky and ground, a horizontal camera pan, thin reeds and a fast occluder revealing surfaces. The sixth scene is a software-generated height field uploaded by the CPU. It is deliberately a CPU control, excluded from the GPU aggregate. These are deterministic 2.5D workloads without triangle throughput, material streaming, game simulation, UI, swap chain or an actual game camera.

A uses 16 range-weighted screen-space depth taps per pixel at 1920x1080. B renders the same normalized view at 1280x720 with a 16-tap pass and hardware bilinear resolve to 1080p. Fixed texel offsets change the physical filter footprint in B. C uses the first four taps at full size. F outputs unoccluded color directly, ignoring the depth byte. F is the deletion control, not acceptable output.

D checks a 16x16 tile and its full eight-pixel halo using group-shared state. It skips all taps on flat depth, otherwise uses 16. E picks the cheapest of zero, four and sixteen taps independently per tile producing exact RGB against A, including partial bottom tiles. It uses full reference knowledge from A/C/F before timing. Per-frame mask upload and shader consumption remain timed. Mean offline mask construction alone was **19.74 ms**, excluding generating and downloading references. E is optimistic for this exact sample set, not the theoretical optimum over all algorithms or quality tolerances. Both D and E were separately rendered and compared to A for every replay position before timing.

Each of three pairs uses ABCDEF then FEDCBA in each scene. Two warm-ups per block excluded, then eight identical frame indices. 1,728 measured frames overall. Single frame in flight for attribution. [Timestamp and disjoint queries](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_query) bracket geometry/upload, classification/upload, AO including mask lookup, and resolve. Empty scopes still have timestamp cost. A D3D11 fence gates resource reuse. CPU submit is elapsed host work through flush, wall includes fence wait. Completion intervals include host bookkeeping within blocks only. No interval crosses a cooldown or warm-up. CPU and GPU times overlap. Quality readbacks are separate. No displayed FPS or physical latency is inferred.

## Results

Pooled nearest-rank p50 / p95 / p99 in ms across 240 frames and 210 within-block intervals per mode. Eight-frame block p95 is the maximum, so short-block tails are noisy. Raw rows and per-scene summaries are retained.

| Mode | GPU | CPU submit | Wall to fence | Completion interval |
|---|---|---|---|---|
| A full | .530 / .615 / .935 | .097 / .188 / .227 | .779 / 1.142 / 1.584 | .815 / 1.109 / 1.395 |
| B lower | .460 / .511 / .630 | .104 / .209 / .443 | .731 / .964 / 1.203 | .762 / .989 / 1.227 |
| C four | .410 / .454 / .511 | .094 / .223 / .617 | .668 / .903 / 1.957 | .704 / .952 / 1.441 |
| D heuristic | .596 / .701 / 1.102 | .104 / .214 / .330 | .883 / 1.153 / 1.841 | .915 / 1.228 / 1.945 |
| E offline oracle | .489 / .566 / .584 | .112 / .213 / .254 | .769 / .967 / 1.955 | .800 / 1.003 / 2.064 |
| F deletion | .172 / .199 / .562 | .082 / .153 / .196 | .408 / .678 / .863 | .443 / .692 / .883 |

| Mode | Mean GPU geometry / mask / AO / resolve ms | AO taps avoided | Mean luma SSIM | Temporal error | Worst RGB error |
|---|---|---:|---:|---:|---:|
| A | .173 / – / .370 / – | 0% | 1 | 0 | 0 |
| B | .088 / – / .170 / .211 | 55.56% | .96296 | .741 | 217 |
| C | .174 / – / .242 / – | 75% | .96138 | .391 | 58 |
| D | .174 / .163 / .271 / – | 51.83% | 1 | 0 | 0 |
| E | .169 / .076 / .251 / – | 57.69% | 1 | 0 | 0 |
| F | .179 / – / – / – | 100% | .91901 | .641 | 85 |

Tap reductions count algorithmic sample requests from validated masks and shader loop bounds relative to 33,177,600/frame. They are not GPU instruction or memory counter readings. D saved .099 ms inside AO but paid .163 ms to classify. Across six sweeps GPU p95 ranged .542–.676 for A, .610–1.102 for D and .519–.580 for E. None of the five pooled scene-specific deletion deltas reached .43 ms. The CPU control had wall p95 113.40 ms full versus 121.29 ms without AO, despite GPU p95 .942 versus .448 ms. Removing GPU work did not fix that bottleneck.

Quality uses 8x8 non-overlapping luma SSIM and mean absolute change in signed luma error versus A between consecutive frames within each scene, in 8-bit units. Static frames dilute temporal errors. This is not motion-compensated or a blind review. D/E matched exactly over all 48 positions each including CPU terrain. B and C fail the mean .002 SSIM loss budget. As a simple alternative screen, B retained .99871 SSIM on sky but .93466 during the pan and .93927 on reeds. Even sky saved only .098 ms GPU p95. Do not apply a uniform resolution cut from this evidence.

Process working set after measured blocks ranged 206.7–235.0 MiB including Python, drivers and validation storage. No isolated VRAM measurement. ACPI samples reached 82.05 C. Optional HWiNFO was unavailable. Package power samples span multiple modes and CPU work at one-second cadence. No defensible per-mode joules/frame, core temperature or throttle-free qualification. Raw counter zeros at initialization should not be interpreted as zero energy.

## What actually interoperated

* D3D11 timestamp queries and completion fences worked. D3D12 OPTIONS6 returned [Tier 2 VRS](https://microsoft.github.io/DirectX-Specs/d3d/VariableRateShading), **8x8** shading-rate image tiles and additional rates. D3D12 shared fence creation succeeded. No raster rate image or external fence wait was tested. The compute masks use independent 16x16 groups.
* The default-type 64 KiB shared cross-adapter heap with buffer restriction failed with E_INVALIDARG (0x80070057). [Follow-up code](experiments/phase54/interop.cpp) used the custom L0, CPU-inaccessible heap layout in the local OpenVINO GPU and NPU functional tests (`remote_tensor_tests/dx12_remote_run.cpp`, also see [the source review](PHASE_53_ARCHITECTURE_REVIEW.md)). Flags and alignment also differed. Do not isolate the cause to one field.
* Custom heap creation, placement at offset zero, NT heap handle export and simultaneous OpenVINO GPU and Intel AI Boost NPU imports **all succeeded**, with matching 65,536-byte FP16 tensor sizes. The two tensor wrappers die before handle, resource, heap and device release. The experiment selects Intel by vendor/device ID without a cross-plugin LUID proof. No actual inference, changing data, cross-device visibility, synchronization latency, physical zero-copy or net benefit was established.

## Next implementation

**Do not train a tile predictor for AO.** The most promising reusable result is the heap import. Next run the existing isolated [cross-adapter comparison](experiments/cross_adapter.py) with an adapter match, a staged control, changing known values, completion before reuse and a corrupted control. Require zero mismatches and measure total handoff cost, including fences, in both directions before investing in a GPU-resident resolve. A successful transfer alone still removes no game work.

For deployment, prioritize replacing a costly existing reconstruction or denoising pass in an authorized renderer with a GPU-resident resolve and small asynchronous NPU guidance, only if deleting that specific pass first clears 1 ms. Compare to built-in GPU-only scaling and a cheap GPU filter. Reject stale guidance on motion and never wait for an unsubmitted producer. For closed games without an extension point, prefer built-in scaling. This experiment establishes no commercial game speedup.

Offline validation commands:

```powershell
.venv\Scripts\python.exe -B research/experiments/phase54/test_suite.py
.venv\Scripts\python.exe -B -m unittest discover -s experiments/tests -p test_nb.py
```

Three research tests and 21 existing launcher tests passed. Coverage includes partial tiles, corrupt images, error changes, warm-up exclusion, pacing boundaries, decision logic and launcher regressions.
