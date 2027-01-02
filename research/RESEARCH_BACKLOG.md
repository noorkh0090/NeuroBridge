# Research backlog

Keep IDs stable. Each group supplies the common history, resources and compatibility conditions. R IDs resolve to exact paths and entry points in [the registry](EXTERNAL_REFERENCES.md) and [lock](references.lock.json). Other names are search leads only. No untested provider, license or model support is implied. P/D = priority/difficulty out of ten. The last column gives the reopening condition and smallest test. Require matched useful display events, tails, source cost, image quality and energy before adoption.

## External capture and presentation

Windows 11, owned WGC source, D3D11/12 and PresentMon. [74](PHASE74_BACKPRESSURE.md) recovered submissions, [75](PHASE75_DISPLAY_PACING.md) screened waitables, [76](PHASE76_UPSTREAM_PACING.md) found upstream backlog and [78B](TEST_HANDOFF.md) retained three outstanding frames. Use phase63/runtime.cpp loop63 and phase74/ring.inl submit74.

| ID | Concept and source | Status · P/D | Evidence, expected value and decisive test |
|---|---|---|---|
| C01 | Magpie R31 AdaptivePresenter::BeginFrame | NEEDS VALIDATION 8/6 | Earlier preview gating lost opportunities. Compare capacity wake before acquisition only when busy returns recur. |
| C02 | NRLive R33 Capture::acquire, latest-frame processing | IMPLEMENTED 9/5 | Shared fence and newest lease avoid CPU waits. Replay changing IDs under saturation on driver changes. |
| C03 | MoonUp R32 Motion::AddFrame | PROMISING 7/5 | Duplicate GPU work may be avoidable. On static scenes compare sparse differences against full HUD changes before skipping. |
| C04 | Win32CaptureSample R37 OnFrameArrived | IMPLEMENTED 8/4 | Four WGC surfaces and interval choice exist. Recheck callback age after OS updates. |
| C05 | OBS Studio libobs-winrt/winrt-capture.cpp | DEFERRED 6/5 | WGC recreation works on fixture. Compare access-loss behavior on monitor switch before borrowing ideas under GPL review. |
| C06 | DXGI Desktop Duplication AcquireNextFrame | BLOCKED 4/7 | Monitor scope risks recursion and unrelated pixels. Require isolated authorized output before a drain-only timing comparison. |
| C07 | DirectComposition PreviewSurface::open | REJECTED WITH EVIDENCE 5/5 | Lost 2–3 events/s with queue unchanged. Retain option, repeat only with a distinct composition mode. |
| C08 | Independent Flip, hardware overlays/MPO, R12 PresentMonTraceConsumer | PROMISING 10/6 | Visible stationary cover alone changed mode. Test non-overlap vs cover with a second monitor if available. Require mode evidence, never force overlays. |
| C09 | Source occlusion and R32 CreateWindowAndChain | NEEDS VALIDATION 9/4 | Unredirected HWND had mixed deltas. Hold output size fixed and vary overlap on an owned desktop. |
| C10 | Presentation queue management R42 MoveToNextFrame | IMPLEMENTED 8/5 | Bounded retirement works. If busy spikes return, log fence age before changing depth. |
| C11 | Adaptive pacing phase60/source.cpp scheduled | PROMISING 9/5 | S97 reduced age with FPS loss. Compare user-selectable in-game limits over a load transition. No process control. |
| C12 | Dynamic interval selection ring.inl Present | NEEDS VALIDATION 8/4 | Smooth recovered events with extra age. Replay interval decisions with hysteresis only after paired manual data. |
| C13 | Client vs internal resolution, gaming.py output | IMPLEMENTED 10/3 | Phase 78D reports WGC and client dimensions at the output ceiling. Internal render scale remains unknown. |
| C14 | Matched manual comparison, gaming.py SourceEvents | READY TO IMPLEMENT 10/4 | Elden Ring feedback lacks matched timing. Check process and preview event coverage separately on one repeatable route before tuning. |

## Reconstruction and renderer boundaries

External shaders use SDR UNORM and the phase78a scaler harness. Compare identical held-out HUD, edges and motion at 720p and 900p. Renderer-only rows require an owned renderer and cannot reduce arbitrary games' original shading. [64](PHASE64_TECHNOLOGY_AUDIT.md), [65–67](PHASE67_ADVANCED_RASTER.md), [72](PHASE72_CONTROLLED_VALIDATION.md), [78A](PHASE78A_TECHNOLOGY.md).

| ID | Concept and source | Status · P/D | Evidence, expected value and decisive test |
|---|---|---|---|
| G01 | FSR 1 R29 FsrEasuF and FsrRcasF | IMPLEMENTED 9/4 | Better isolated EASU metrics with added cost. Compare RCAS halos on fine HUD before recommending sharpening. |
| G02 | FidelityFX CAS R28 CasFilter | PROMISING 8/4 | Linear-light path missing. Compare 900p total conversion and dispatch against EASU. |
| G03 | NVIDIA Image Scaling R35 NVScaler | PROMISING 8/5 | One pass may replace two. Include coefficient upload and ringing in a 720p comparison. |
| G04 | XeSS R19 xessD3D12Execute | BLOCKED 3/9 | Temporal inputs unavailable externally. Require authorized depth and vectors for an owned quality bound. |
| G05 | VRS and adaptive shading R14 VRS.cpp, R13 VALAR API ValarLPCS | NEEDS VALIDATION 3/8 | [80E](PHASE_80E.md) selective 2×2 saved 22.3% of scene PS calls at 720p. Submissions +12.86/+9.52% vs 1×1. [80F](PHASE_80F.md) verified 1080 mixed and 900 selective savings. Native coarse missed sample quality. Test a second host. |
| G06 | Dynamic Checkerboard Rendering R5 CheckerboardColorResolveCS | BLOCKED 3/8 | Needs renderer sample history. Test disocclusion on a camera pan only if renderer scope changes. |
| G07 | Deferred Coarse Pixel Shading R2 ComputeShaderTile | BLOCKED 3/8 | Requires G-buffer. Measure tile classification and edge rejection on an owned deferred pass first. |
| G08 | Dynamic resolution GameTechDev/DynamicResolutionRendering | NEEDS VALIDATION 6/5 | [80A](PHASE_80A.md) static scale and HUD, [80B](PHASE_80B.md) event coverage. [80E](PHASE_80E.md) VRS hysteresis tested offline and [80F](PHASE_80F.md) feedback live. Recovery remains offline only. Validate live pressure, resource retirement and history before changing size. |
| G09 | Selective regional processing R32 ResolveSamples | PROMISING 7/6 | Full-frame filtering dominates static content only if unchanged regions persist. Measure dirty area with interpolation halos. |
| G10 | Temporal reconstruction GameTechDev/TAA | NEEDS VALIDATION 6/8 | [81A](PHASE_81A.md) validated owned-host camera motion. Causal SSIM .89818 vs host .89959. Raw oracle recovered 43.57%. Test pre-DoF HDR and moving objects. External games still lack these inputs. |
| G11 | GPU workload scheduling R4 DXCrossAdapterResources | NEEDS VALIDATION 7/6 | 79B measured copy and pack. Next isolate earlier GPU texture access with R37 SimpleCapture::OnFrameArrived and R31 GraphicsCaptureFrameSource. Require same-ID pixel replay before comparing age. |
| G12 | AO and DoF phase69 depth encoder | REJECTED WITH EVIDENCE 2/8 | Current depth misses deadlines before inference. Reopen only with earlier authorized inputs and over 1 ms removable p95. |
| G13 | Bistro Forward phase71 lighting | BLOCKED 2/9 | Large inclusive cost does not establish removable lighting. Require renderer access and isolate punctual-light ablation before offload. |

## Neural reconstruction

[55](PHASE_55_SHARED_MEMORY.md), [57–61](PHASE_61_COMPACT_GUIDANCE.md), [62](PHASE_62_NEURAL_MODELS.md), [63](PHASE_63_GAMING_RUNTIME.md) and 78A. Require licensed trained weights, static provider compilation, independent changing-frame reference and a GPU control. A smaller tensor alone proves no latency gain.

| ID | Concept and source | Status · P/D | Evidence, expected value and decisive test |
|---|---|---|---|
| N01 | Qualcomm QuickSRNet 1.5x R39 QuickSRNetBase.forward | BLOCKED 9/6 | Architecture present, compatible weights unconfirmed. Verify license, unshuffle 2 and shuffle 3 on an impulse before NPU compile. |
| N02 | ArtCNN R25 C4F16 and C4F32 ONNX | NEEDS VALIDATION 6/5 | Luma 2x exceeds common target. Compare exact 2x only with neutral content and checked weights. |
| N03 | SPAN R36 Conv3XC.update_params | DEFERRED 5/6 | Folding may lower dispatch cost. Compare fused edges and activation memory before deployment. |
| N04 | ESPCN experiments/05_image_upscaling.py | IMPLEMENTED 4/4 | Fixed 2x legacy reference. Recheck pinned hash and BT.601 round trip on runtime updates. |
| N05 | Residual reconstruction phase61/guide.hlsl guided, D | NEEDS VALIDATION 6/6 | Small output still needs GPU blending. Compare residual vs Sharp at matched edge quality. |
| N06 | Learned sharpening R24 NPU_Upscaling_demo.py | PROMISING 7/6 | No proven saving over RCAS. First bound quality with a small frozen detail filter on text. |
| N07 | Compact NPU guidance A, guide.hlsl prepare | IMPLEMENTED 7/6 | 115200 output bytes. Compare whole path against same GPU weights when source backlog is controlled. |
| N08 | Multi-task NPU C, phase63 weights.json | IMPLEMENTED 6/7 | Extra objectives may conflict. Replay foliage and text independently against A. |
| N09 | Hybrid NPU H, phase58/hybrid.hlsl | IMPLEMENTED 6/7 | Dense output and variable timing. Recheck matched transfers before any default change. |
| N10 | Selective neural enhancement R32 Motion::AddFrame | PROMISING 8/8 | May avoid full-screen work. Bound active tiles and seam errors with an offline mask before dispatch. |
| N11 | LIIF paper, query_rgb | DEFERRED 4/8 | Arbitrary scales attractive, coordinate cost unknown. Count per-pixel decoder operations at 1080p. |
| N12 | NTIRE efficient SR R34 team04_rlfn.py | DEFERRED 5/6 | Leaderboard ratios differ. Check weights, exact ratio and one static operator graph. |
| N13 | Real-CUGAN UpCunet2x | DEFERRED 3/7 | Anime prior may damage UI. Compare a licensed offline sprite crop before considering cost. |
| N14 | Real-ESRGAN RealESRGANer.enhance | DEFERRED 3/8 | Hallucination risk. Compare temporal edge stability to EASU before any live attempt. |
| N15 | BSRGAN degradation_bsrgan | DEFERRED 3/7 | Camera degradations may mismatch games. Compare synthetic blur distribution against captured SDR edges. |

## Execution and architecture

[Ownership and precision history](OPTIMIZATION_SUMMARY.md), [shared execution](PHASE_55_SHARED_MEMORY.md), [contention](PHASE_59_FRAME_DELIVERY.md) and 63. Target Windows x64, explicit device identity and bounded memory. Cross-API visibility does not establish physical zero-copy.

| ID | Concept and source | Status · P/D | Evidence, expected value and decisive test |
|---|---|---|---|
| X01 | OpenVINO R11 remote_context.cpp, R22 dx12_remote_run.cpp | IMPLEMENTED 9/7 | Shared heap works for selected payloads. Repeat corruption control on driver changes. |
| X02 | ONNX Runtime DirectML R26 DirectMLSuperResolution | DEFERRED 5/5 | GPU competition possible. Compare identical static graph and inspect provider partitioning. |
| X03 | Windows ML R38 ExecutionProviderManager | NEEDS VALIDATION 5/6 | Provider availability unknown. Enumerate installed providers without registration before choosing one. |
| X04 | NNCF R40 quantize_with_accuracy_control | PROMISING 7/6 | INT8 calibration may shift HUD edges. Compare held-out temporal error against FP16 first. |
| X05 | AIMET R39 quantization-aware optimization | DEFERRED 4/8 | Requires permitted calibration or training assets. Inspect encodings before any training decision. |
| X06 | INT4 weight compression NNCF compress_weights | DEFERRED 3/6 | Small layers may be activation bound. Verify operator execution and weight share first. |
| X07 | Mixed precision and graph fusion R11 compile_model | NEEDS VALIDATION 6/5 | Port type is insufficient. Compare compiled conversions and exact luma on changing frames. |
| X08 | Model compilation caching R24 get_compiled_model_cached | PROMISING 7/3 | Helps startup only. Measure cold and warm load with versioned keys after launcher consolidation. |
| X09 | Custom preprocessing and postprocessing phase61 prepare/guided | IMPLEMENTED 7/6 | Fused GPU path avoids host passes. Validate pitch and saturation at each new format. |
| X10 | npunlock R41 find_graph_version and ACT-SHAVE | BLOCKED 2/10 | ABI and support risks. Require public extension and operator documentation before even a capability check. |
| X11 | Intel NPU compiler R10 cmx_concat, R9 vpu_cost_model | DEFERRED 5/7 | Cost estimates may miss contention. Compare one predicted spill with a measured device profile. |
| X12 | Level Zero extensions R20 ze_api.h, intel/level-zero-npu-extensions | NEEDS VALIDATION 5/7 | Imported pointers prove no copy savings. Check supported fence types before testing a shared handoff. |
| X13 | Native C++ experiments/native/cpp CMake targets | IMPLEMENTED 5/5 | Existing harness isolates host work. Benchmark bindings only if CPU profiles implicate orchestration. |
| X14 | Vulkan and DirectX interop R16 external memory | DEFERRED 4/8 | Extra API transitions. Validate adapter, handle type and one semaphore round trip first. |
| X15 | Tencent NCNN Vulkan, Net::create_extractor | DEFERRED 4/6 | GPU runtime only a candidate. Compare one graph and transfer count if DirectML coverage fails. |
| X16 | Alibaba MNN Interpreter::createSession | DEFERRED 3/6 | Windows provider value unknown. Check operator coverage before adding dependencies. |
| X17 | Parallel GPU and NPU asynchronous side lane, phase63 Lane63 | IMPLEMENTED 9/8 | [80D](PHASE_80D.md) verified an owner-side lane. No net gain or external deployment proof. [79B](PHASE_79B.md) external misses precede inference. Keep GPU defaults. |
| X18 | Adaptive workload balancing and dynamic model selection phase59 | DEFERRED 6/8 | Compute crossover did not repeat. Require repeatable load thresholds and simulate hysteresis from measured traces. |
| X19 | Shared-memory bandwidth management phase55 buffers | PROMISING 7/6 | Logical bytes differ from bus traffic. Compare matched map sizes with independent renderer p95. |
| X20 | Power-aware scheduling R3 CtlPowerTelemetryTest | BLOCKED 5/6 | Rail attribution uncertain. Validate units and timestamps before computing energy per useful ID. |
| X21 | Blood programming language feasibility | BLOCKED 1/9 | No validated Windows graphics toolchain or measured need. Require identifiable upstream, ABI and a build-only COM example. |
| X22 | Alternative workflow, refs.py and clean index builds | IMPLEMENTED 8/3 | Local drift can invalidate comparisons. Run fixture restoration and fresh Release checks before promotion. |
| X23 | Request-owned and remote host tensors, phases 24–31 | NEEDS VALIDATION 5/5 | Pointer equality is insufficient. Reopen only with matched alternating runs and exact output checks. |

## Motion processing

[78A motion review](PHASE78A_TECHNOLOGY.md). Offline only, licensed paired frames and independent intermediate references. Waiting for a future frame adds a source interval. No generated frame counts as native throughput.

| ID | Concept and source | Status · P/D | Evidence, expected value and decisive test |
|---|---|---|---|
| M01 | RIFE R27 IFNet.forward | DEFERRED 4/8 | Motion estimation and warp operators may partition. Inspect one static graph and two-frame storage first. |
| M02 | IFRNet R30 inference and warp | DEFERRED 4/8 | Future-frame cost risks input lag. Compare disocclusion error and memory on one sequence. |
| M03 | Google FILM paper, multi-scale interpolation | DEFERRED 2/9 | Large-motion quality may be expensive. Count pyramid activations at 720p first. |
| M04 | MoonUp R32 Motion::AddFrame, optical flow | NEEDS VALIDATION 5/6 | No engine motion. Test block-flow consistency on scrolling backgrounds and isolated sprites. |
| M05 | Motion-compensated interpolation R30 warp | DEFERRED 4/7 | Occlusion holes need masks. Compare forward/backward consistency on newly exposed edges. |
| M06 | Scene-cut detection and HUD preservation R32 | PROMISING 7/5 | Ghosting and frozen HUD risk. Validate histogram jumps against flashes and changing text. |
| M07 | Adaptive frame generation phase59 deadlines | BLOCKED 3/9 | No verified latency slack. Replay cadence with missed slots before enabling any generation. |
| M08 | Frame prediction and extrapolation R27 flow | DEFERRED 4/9 | Avoids lookahead but fails on reversals. Score abrupt turns against held-out next frames. |

## Internal rendering follow-ups

Use the [registry](EXTERNAL_REFERENCES.md) for snapshot provenance and licensing.
These remain owner-side experiments after the [80B raster control](PHASE_80B.md).

[80C VALAR integration](PHASE_80C.md) verifies G08 fixed sizes inside an
independent host. Adaptive scale still needs transitions and history validation.
G11, X17, N06 and N07 now have [80D](PHASE_80D.md) paired controls.
NPU gains arrived for composition but missed shading and DoF, consistent
with the G12 restriction. Depth alone left the quality gap to 900p.
Require a later replaceable operation and matched GPU control. [80E](PHASE_80E.md#neural-decision-and-unused-techniques)
proposed a four-weight oracle for N07. [80F](PHASE_80F.md#four-filter-ceiling) rejected this filter bank before training.
[81A](PHASE_81A.md) also rejected training a scalar temporal gate. Even target-assisted
640×360 weights recovered 20.40%. X17 would need earlier valid features
and a verified handoff. Avoid adding a blocking neural pass.

[81B](PHASE_81B.md) updates G05, G08, G10, N07 and X17. Godot internal
scaling worked, adaptive pressure recovery is open, and D3D12 attachment
allocation did not establish effective VRS. The raw HDR oracle reached
68.25% with target access. Reject the trained pointwise predictor and
two-frame reuse for deployment. Test subpixel phase and local context
against the fixed residual before allocating another shared model.

- G04 - `D:/Intel Projects/XeSS_SDK_3.0.2/inc/xess/xess_d3d12.h` and
  `D:/Intel Projects/XeSS-VALAR-Demo-main/XeSS-VALAR-Demo-main/Source/DemoApp.cpp`.
  Compare temporal resolve when jitter, motion and history resets are trustworthy.
- G08 - `D:/Intel Projects/DynamicCheckerboardRendering-master/DynamicCheckerboardRendering-master/MiniEngine/ModelViewer/Shaders/CheckerboardColorResolveCS.hlsl`.
  Test sparse shading on disocclusions after establishing spatial cost. Requires history.
- G11 - `D:/Intel Projects/DX12-Multi-Adapter-master/DX12-Multi-Adapter-master/DX12_MASample/Source/DXCrossAdapterResources.cpp`.
  Compare explicit cross-queue retirement if adding another queue to 80B. A second GPU
  device sample cannot establish NPU tensor compatibility.

- G04 - [FidelityFX SDK `ffx_upscale.h`](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/Kits/FidelityFX/upscalers/include/ffx_upscale.h).
  Validate motionVectors and jitterOffset on a cooperating host first.
- G05 - [VALAR API `ValarLPCS.hlsl`](https://github.com/GameTechDev/VALAR-API/blob/main/VALAR/src/ValarLPCS.hlsl)
  and [ModelViewer](https://github.com/GameTechDev/VALAR/blob/main/ModelViewer/ModelViewer.cpp).
  Cost the 8?8 map pass and resource barriers. Preserve fine cutouts.
  [Khronos attachment example](https://github.com/KhronosGroup/Vulkan-Samples/blob/main/samples/extensions/fragment_shading_rate_dynamic/fragment_shading_rate_dynamic.cpp)
  checks format features in create_shading_rate_attachment before Vulkan experiments.
- G11 - [Intel extension loader](https://github.com/GameTechDev/d3dext-sdk/blob/d3dext-sdk-4.21.12/sdk/src/igdext_api.cpp)
  requires explicit device context setup. [GITS CaptureLayerManager::LoadLayers](https://github.com/intel/gits/blob/3d7bb0b797510be2a687c5a4ba80a4cdc16e945c/apis/DirectX/recorder/captureLayerManager.cpp)
  is a possible owned replay diagnostic. Neither is enabled here. Keep trace overhead separate.
