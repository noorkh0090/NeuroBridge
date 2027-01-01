# Phase 80A — Internal rendering on an owned D3D11 source

**Build verified. Hardware qualification blocked before the first draw.**
The [900p preflight](../results/phase80a_20270101T144130.854105Z/summary.json)
returned a valid 96.05 °C ACPI zone maximum at the existing 95 °C emergency
limit. CPU core and package temperatures were unavailable. The campaign
stopped without a retry. No GPU duration, displayed FPS, image, NPU
contribution or 15% win can be reported for this prototype.

## What changed

[render.cpp](experiments/phase80a/render.cpp) owns a single 1920×1080
three-buffer flip-discard swap chain. Geometry and 16-tap AO run on two
internal RGBA8 textures. The light scene uses Phase 54 layered geometry.
The loaded scene uses the Phase 62 distributed-light courtyard, including
moving foliage and disocclusions. Both use the same frame-indexed sequence
at each size. Existing [AMD EASU](experiments/phase78a/easu.hlsl)
([MIT notice](experiments/phase78a/AMD-FSR-LICENSE.txt)) resolves the
finished SDR scene once. Native skips the resolve. Phase 56 draws the
bitmap HUD at output resolution. One common backbuffer copy and one
Present follow. No WGC, preview window, neural calls or in-loop readback.
The Python supervisor retains the installed OpenVINO dependency for LUID
discovery. Gameplay, its policy and all existing menu options are unchanged.

| Preset | Internal | Scene pixels | Fewer pixels vs native | GPU / display / fidelity |
|---|---|---:|---:|---|
| Native | 1920×1080 | 2,073,600 | — | Unrun |
| Ultra Quality | 1600×900 | 1,440,000 | 30.56% | Blocked |
| Quality | 1536×864 | 1,327,104 | 36% | Unrun |
| Balanced | 1280×720 | 921,600 | 55.56% | Unrun |

These are arithmetic counts. The shaders trace geometry in compute.
Changing a raster viewport or resizing the backbuffer alone would not save
this work. Texture dimensions, dispatch grids, constants and shader bounds
change together. The renderer checks client, texture and viewport dimensions.
An untimed replay checks actual [CSInvocations](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ns-d3d11-d3d11_query_data_pipeline_statistics)
including padded lanes, HUD and EASU. Invocation counts cannot establish
elapsed savings. Require lower measured scene and full GPU time.

The [archived scaler test](../results/phase78a_scaler_20261229T065441.786348Z/scalers.json)
favored EASU over Sharp for mean luma SSIM at 900p (0.936 vs 0.920)
and 720p (0.887 vs 0.872). Mean isolated EASU time was 0.610 and
0.665 ms respectively. Those D3D12 samples informed selection only.
[79B Smooth](../results/phase79b_20270101T074835.210618Z/summary.json)
confirmed 110/118 neural-positive events, 2.216 ms request mean and
31.29 ms callback-to-event vs 19.77 ms Sharp. This prototype starts
before scene rendering. The historical WGC boundary, HUD order, source
cap and second swap chain prevent a matched incremental latency claim.

## Integration choices

| Path | Can remove original rendering work while keeping 1080p? | Inputs, deployment and synchronization |
|---|---|---|
| Owned D3D11 immediate context | Yes, as implemented | Scene SRV followed by ordered UAV writes and explicit unbinding. HUD stays native. Synthetic depth only, no motion vectors. Requires renderer control. |
| Owned D3D12 or Vulkan | Yes, with corresponding engine passes | Renderer supplies color, optional depth/motion and later UI. Explicit command list barriers, queue fences or Vulkan semaphores. No additional Present required. No verified NPU import of arbitrary images. |
| Existing temporal provider | Only if the engine requests reduced inputs | [XeSS](https://github.com/intel/xess/blob/main/inc/xess/xess_d3d12.h) consumes provider inputs such as velocity. HUD isolation, depth convention and jitter depend on the host. An OptiScaler adapter still needs a compatible entry point. No such interface verified in a game here. |
| User render-scale setting | Yes where offered | Most deployable control. Game owns UI order, resolve and Present. No external access to earlier resources is implied. |
| API layer, final surface, Magpie-style capture | No general scene control | A final image lacks reliable pass semantics. Downsampling it adds work. External scaling retains composition cost and can only exploit savings the user already enabled upstream. |
| Shared D3D12 buffer lane | Only by replacing a pass | Retain independent heaps and requests through producer fence, terminal inference and GPU consumer retirement. Memory traffic and package power still compete. |

The [OpenVINO test](EXTERNAL_REFERENCES.md) under
`NPU&&GPU/openvino-master/openvino-master/src/plugins/intel_npu/tests/functional/behavior/remote_tensor_tests/dx12_remote_run.cpp`
uses a placed buffer on a shared heap. The new D3D11 SRV is neither that
buffer nor the Phase 79B capture handoff. The [79B lane](experiments/phase79a/lane.inl)
needs D3D12 packing and two FP16 [1,4,90,160] buffers per request,
115,200 logical bytes each way. Only 720p is compatible. The current frame
is needed immediately after AO. No demonstrated independent work covers even
the historical request mean. Adding a copy and blocking to raise contribution
would defeat the experiment. No NPU path was enabled.

The resolve boundary borrows scene color only until reuse. A future owner
must submit an early producer separately, keep two independently retained
inputs, and accept only a terminal result with the same frame serial before
resolve. Default to current GPU reconstruction on every miss. Count removed
GPU dispatches, contention and displayed contributions. Reject an additive
sharpen pass or a result that displaces no comparable work.

Both D: roots were unavailable. The local OptiScaler release provided
configuration and DLLs. See [provider assessment](PHASE_53_ARCHITECTURE_REVIEW.md)
and [deferred implementations](RESEARCH_BACKLOG.md#internal-rendering-follow-ups).
No external binaries were loaded. Dispatch and flip semantics follow
[Microsoft Dispatch](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-dispatch),
[Present](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgiswapchain-present)
and the [Vulkan dispatch contract](https://docs.vulkan.org/refpages/latest/refpages/source/vkCmdDispatch.html).

## Reproduce

Use the existing Windows project environment, x64 MSVC, Windows SDK and
1080p60 desktop. From the repository root in PowerShell run the build and
software checks independently of live qualification.

```powershell
$py = '.\.venv\Scripts\python.exe'
$run = 'research/experiments/phase80a/run.py'
& $py -B $run build
& $py -B -m unittest discover -s research/experiments/phase80a
```

Release and five CS 5.0 shader compilations passed with group and constant
buffer reflection. The original courtyard signed divide and remainder
generated X3556 warnings. The core suite and Phases 54, 60, 62, 63, 73–77,
78a, 79b and 80a passed 186 tests including eight new checks.

**Next implementation decision** — qualify this GPU control first.
Start a new guarded screen only when safe. Run each later command separately
after reviewing the preceding result. Stop on failure. Ctrl+C cancels.

```powershell
& $py -B $run screen
& $py -B $run confirm
& $py -B $run light
& $py -B $run sync
```

Screen starts at 900p, then native, 720p and 864p. Confirm reverses that
order. Light uses the simpler geometry. Sync uses the loaded scene with
interval one. The other cases request interval zero without an application
cap. Compositor throttling remains possible. Every case has a 25 s cooldown,
existing watchdog, 12 warm-up frames, 120 timed frames and a bounded child.
Compare matched order reversals and check tails before treating a 15%
throughput gain as useful. Require complete display evidence, comparable
quality and no material pacing regression. Do not generalize to games.

Local `build/phase80a_*` contains timing rows, ETW and RGBA frames.
`results/phase80a_*` gets a compact summary and matched native-left
crops when available. CPU throughput ends at Present return, excludes drain
and includes queue backpressure. GPU timestamps bracket scene, resolve, HUD
and copy. The slowest 1% is the reciprocal mean of the two slowest return
intervals and is noisy. Display rate requires full strict PresentMon joins,
counts distinct positive timestamps and uses the submission window as
denominator. Frame age starts at CPU draw preparation and ends at a positive
event. Physical scanout and input latency are unavailable. Short telemetry
samples may be absent. Package power counters are unvalidated.

Review replay IDs 3–5 and 32 for foliage, texture edges and reveal artifacts.
Check exact HUD bytes, RGB error, PSNR, 8×8 luma SSIM and changes in luma
error across consecutive IDs. Spatial EASU has no history. Flicker, halos,
ghosting and text readability still need visual review.
