# External reference registry

Read before selecting infrastructure. Scores rank research relevance to the current bottleneck on a 1–10 scale, not code quality. S = selected implementation inspected, H = headers or guides, P = package metadata only. No vendor code executed. Audit details and exact symbols are in [Phase 64](PHASE64_TECHNOLOGY_AUDIT.md). Repository links identify upstream families, not hashes of downloaded builds.

## Portable recovery

[Lockfile](references.lock.json) ? [Ideas and reopening criteria](RESEARCH_BACKLOG.md). Gameplay and Release builds do not call this utility. Use Python 3.11+ from the project environment or the standard-library fallback.

```powershell
.\nb.cmd refs list
.\nb.cmd refs status
.\nb.cmd refs missing
.\nb.cmd refs verify
.\nb.cmd refs restore --dry-run
.\nb.cmd refs restore R12
.\nb.cmd refs restore
```

All commands accept one R ID. List/status check entry hashes. Missing also reports damaged entries and unavailable roots. Verify additionally checks any retained archive and hashes every file, which can take several minutes. A verified tree means this local snapshot matches the lock. It says nothing about unobserved upstream files or trustworthiness. The digest is SHA-256 over sorted relative POSIX paths, each followed by NUL, lowercase file SHA-256 and LF in UTF-8. Empty directories are excluded.

Set process-local `NB_REFS_INTEL`, `NB_REFS_REFS` or `NB_REFS_LOCAL` to relocate Intel Projects, NeuroBridge References or NPU&&GPU respectively. Connect the correct drive or create a dedicated root first. Never place it inside a tracked source tree. Only missing destinations are eligible. Preserve and investigate any modified folder separately. Restore prefers a matching local ZIP, otherwise uses an exact GitHub commit URL when recorded. It verifies the staged tree even if the upstream archive wrapper changes. No branch fallback, upgrades, link creation, script execution or installation. Keep AMD notices with the shipped headers. Check individual package and model terms before reuse.

**2026-12-29 audit.** All 43 historical entry fingerprints matched. 22 ZIPs matched full extracted content including the newly extracted R42. Of those, 19 have commit IDs from archive comments and pinned recovery URLs. R17/R19/R20 rely on retained package ZIPs. R11 stores the archive link payload as inert text as in the Windows extraction. R22 differs only by the 45 paths renamed from `.claude` to `.codex`. Its archive commit is separate from the local snapshot. Keep R22 manual. R21, R23 and R24?R41 also require manual recovery from trusted backups. Source branch labels come from folder names. Unknown release tags and original download URLs remain null. No initial fingerprint proves archive provenance or complete upstream history. R21's tarball has a local hash only. The separate remote-only list preserves uninstalled leads. Loose files and the PresentMon installer are outside the managed source trees.

## Local root keys

Append paths in the next table to these literal roots. NPU&&GPU is relative to the checkout. Recursive counts include third-party files. Binary count uses DLL/EXE/LIB/A/SO/BIN extensions and excludes archives, DEBs and installers. Branch suffixes are snapshot names with unknown revisions. Separate ZIPs, tarball and PresentMon-v2.6.1.msi were not opened.

| Key | Extracted directory | Files | Binary suffixes |
|---|---|---:|---:|
| R0 | `D:/Intel Projects/compute-runtime-master/compute-runtime-master` | 7729 | 0 |
| R1 | `D:/Intel Projects/d3dext-sdk-d3dext-sdk-4.21.12/d3dext-sdk-d3dext-sdk-4.21.12` | 38 | 2 |
| R2 | `D:/Intel Projects/DeferredCoarsePixelShading-master/DeferredCoarsePixelShading-master` | 182 | 0 |
| R3 | `D:/Intel Projects/drivers.gpu.control-library-master/drivers.gpu.control-library-master` | 76 | 0 |
| R4 | `D:/Intel Projects/DX12-Multi-Adapter-master/DX12-Multi-Adapter-master` | 30 | 0 |
| R5 | `D:/Intel Projects/DynamicCheckerboardRendering-master/DynamicCheckerboardRendering-master` | 623 | 1 |
| R6 | `D:/Intel Projects/gits-main/gits-main` | 2055 | 0 |
| R7 | `D:/Intel Projects/intel-graphics-compiler-master/intel-graphics-compiler-master` | 8124 | 0 |
| R8 | `D:/Intel Projects/NNERuntimeOpenVINO-main/NNERuntimeOpenVINO-main` | 85 | 36 |
| R9 | `D:/Intel Projects/npu-nn-cost-model-1.10.7x_ud44_2 (1)/npu-nn-cost-model-1.10.7x_ud44_2` | 529 | 0 |
| R10 | `D:/Intel Projects/npu_compiler-develop/npu_compiler-develop` | 7899 | 48 |
| R11 | `D:/Intel Projects/openvino-2026.5.1/openvino-2026.5.1` | 19091 | 26 |
| R12 | `D:/Intel Projects/PresentMon-main/PresentMon-main` | 1180 | 2 |
| R13 | `D:/Intel Projects/VALAR-API-main/VALAR-API-main` | 32 | 0 |
| R14 | `D:/Intel Projects/VALAR-main/VALAR-main` | 741 | 1 |
| R15 | `D:/Intel Projects/VRS-DoF-master/VRS-DoF-master` | 1337 | 5 |
| R16 | `D:/Intel Projects/Vulkan-Samples-main/Vulkan-Samples-main` | 2312 | 0 |
| R17 | `D:/Intel Projects/w_vpux_compiler_l0_win_windows_2022-7_10_1-Release_dyntbb_postcommit_cid_fb82376a2eaa7e2b418e661443f660847301b03a_261112_1148` | 88 | 5 |
| R18 | `D:/Intel Projects/XeSS-VALAR-Demo-main/XeSS-VALAR-Demo-main` | 1229 | 3 |
| R19 | `D:/Intel Projects/XeSS_SDK_3.0.2` | 429 | 13 |
| R20 | `NPU&&GPU/level-zero-win-sdk-1.37.0` | 18 | 3 |
| R21 | `NPU&&GPU/linux-npu-driver-v1.39.1.20261119-44517102376-ubuntu2604` | 8 | 0 |
| R22 | `NPU&&GPU/openvino-master/openvino-master` | 20341 | 26 |
| R23 | `NPU&&GPU/Optiscaler_0.9.5-final.20261116` | 23 | 14 |

| Key | Upstream | Priority | License | Depth | Entry path | Next question |
|---|---|---:|---|---|---|---|
| R0 | [intel/compute-runtime](https://github.com/intel/compute-runtime) | 6 | MIT | S | `level_zero/api/opencl/source/sharings/leo_sharing.cpp` | Compare Windows import descriptor types |
| R1 | [GameTechDev/d3dext-sdk](https://github.com/GameTechDev/d3dext-sdk) | 5 | MIT | S | `sdk/src/igdext_api.cpp` | Probe optional context versions |
| R2 | [GameTechDev/DeferredCoarsePixelShading](https://github.com/GameTechDev/DeferredCoarsePixelShading) | 6 | Apache-2.0 | S | `ComputeShaderTile.hlsl` | Estimate safe per-pixel exceptions |
| R3 | [intel/drivers.gpu.control-library](https://github.com/intel/drivers.gpu.control-library) | 7 | Intel agreement | S | `Samples/Telemetry_Samples/Sample_TelemetryAPP.cpp` | Validate read-only energy domains |
| R4 | [GameTechDev/DX12-Multi-Adapter](https://github.com/GameTechDev/DX12-Multi-Adapter) | 8 | Apache-2.0 | S | `DX12_MASample/Source/DXCrossAdapterResources.cpp` | Audit fence and heap boundaries |
| R5 | [GameTechDev/DynamicCheckerboardRendering](https://github.com/GameTechDev/DynamicCheckerboardRendering) | 5 | MIT + notices | S | `MiniEngine/ModelViewer/Shaders/CheckerboardColorResolveCS.hlsl` | Test temporal failure ceiling |
| R6 | [intel/gits](https://github.com/intel/gits) | 8 | MIT | S | `apis/DirectX/recorder/captureLayerManager.cpp` | Attribute pass cost offline |
| R7 | [intel/intel-graphics-compiler](https://github.com/intel/intel-graphics-compiler) | 5 | MIT + notices | S | `IGC/Compiler/CISACodeGen/ConstantCoalescing.cpp` | Compare redundant loads |
| R8 | [GameTechDev/NNERuntimeOpenVINO](https://github.com/GameTechDev/NNERuntimeOpenVINO) | 4 | MIT-style + third-party terms | S | `Source/NNERuntimeOpenVINO/Private/NNERuntimeOpenVINONpu.cpp` | Compare NNE host binding contract |
| R9 | [intel/npu-nn-cost-model](https://github.com/intel/npu-nn-cost-model) | 7 | Apache-2.0 | S | `include/vpu_cost_model.h` | Rank DPU shapes before timing |
| R10 | [openvinotoolkit/npu_compiler](https://github.com/openvinotoolkit/npu_compiler) | 8 | Apache-2.0 | S | `src/vpux_compiler/src/dialect/VPU/transforms/passes/cmx_concat.cpp` | Identify CMX spills |
| R11 | [openvinotoolkit/openvino](https://github.com/openvinotoolkit/openvino) | 10 | Apache-2.0 | S | `src/plugins/intel_npu/src/plugin/src/remote_context.cpp` | Recheck host and remote imports |
| R12 | [GameTechDev/PresentMon](https://github.com/GameTechDev/PresentMon) | 10 | MIT | S | `PresentData/PresentMonTraceConsumer.cpp` | Correlate both swap chains |
| R13 | [GameTechDev/VALAR-API](https://github.com/GameTechDev/VALAR-API) | 9 | MIT | S | `VALAR/src/ValarLPCS.hlsl` | Establish low-power mask control |
| R14 | [GameTechDev/VALAR](https://github.com/GameTechDev/VALAR) | 7 | MIT | S | `Core/VRS.cpp` | Review legacy comparison |
| R15 | [GameTechDev/VRS-DoF](https://github.com/GameTechDev/VRS-DoF) | 6 | MIT-style | S | `Source/Project/VRS-DoF.cpp` | Test focus-sensitive rates |
| R16 | [KhronosGroup/Vulkan-Samples](https://github.com/KhronosGroup/Vulkan-Samples) | 6 | Apache-2.0 | S | `samples/extensions/fragment_shading_rate_dynamic/fragment_shading_rate_dynamic.cpp` | Verify Vulkan attachment requirements |
| R17 | [openvinotoolkit/npu_compiler](https://github.com/openvinotoolkit/npu_compiler) | 5 | package terms unresolved | P | `cid/lib/openvino_intel_npu_compiler.dll` | Check compiler ABI before any separate use |
| R18 | [GameTechDev/XeSS-VALAR-Demo](https://github.com/GameTechDev/XeSS-VALAR-Demo) | 7 | MIT + SDK terms | S | `Source/DemoApp.cpp` | Measure resolve after shading reduction |
| R19 | [intel/xess](https://github.com/intel/xess) | 8 | Intel Simplified Software License | H | `inc/xess/xess_d3d12.h` | Owner-side SR, latency and presentation controls |
| R20 | [oneapi-src/level-zero](https://github.com/oneapi-src/level-zero) | 7 | MIT upstream, verify package | H | `include/level_zero/ze_api.h` | Check Win32 memory handle enums |
| R21 | [intel/linux-npu-driver](https://github.com/intel/linux-npu-driver) | 3 | MIT upstream, verify packages | P | `*.deb` | Linux-only reference |
| R22 | [openvinotoolkit/openvino](https://github.com/openvinotoolkit/openvino) | 6 | Apache-2.0 | H | `.codex/skills/ov-debug/SKILL.md` | Trace regressions against release |
| R23 | [optiscaler/OptiScaler](https://github.com/optiscaler/OptiScaler) | 7 | GPL-3.0 upstream, DLL terms separate | P | `OptiScaler.dll` | Study supported provider boundary |

## Remote source exceptions

R23 contains binaries and configuration locally. Inspected the separate [public provider tree](https://github.com/optiscaler/OptiScaler/tree/e7af17efdbce8ad987707efb8076b17437e53d9f/OptiScaler/upscalers) at e7af17ef. No established correspondence with that package.

| Repository | Priority | License | Function and follow-up |
|---|---:|---|---|
| [mesa/mesa](https://gitlab.freedesktop.org/mesa/mesa) | 5 | mixed, inspect SPDX | No local tree. Remote main excerpts inspected in `src/intel/vulkan/anv_physical_device.c` and `genX_cmd_buffer.c`. Compare ANV attachment synchronization, never infer Windows support. |

## Remote backlog

All entries below are absent as standalone local projects in the two roots. Metadata only. No implementation inspection or validated local source paths. Start at the repository root and verify current README, tree and per-file notices before using code. Licenses are GitHub metadata where classified. Unknown means absent or unclassified. Mixed GitLab trees require file-level review.

| Repository | Priority | License | Function and follow-up |
|---|---:|---|---|
| [GameTechDev/D3D12VariableRateShading](https://github.com/GameTechDev/D3D12VariableRateShading) | 9 | MIT | Rate-image baseline |
| [GameTechDev/Multi-Adapter-Particles](https://github.com/GameTechDev/Multi-Adapter-Particles) | 6 | MIT | Split graphics queues and particle simulation |
| [GameTechDev/DynamicResolutionRendering](https://github.com/GameTechDev/DynamicResolutionRendering) | 8 | Apache-2.0 | Compare resolution controllers |
| [GameTechDev/MaskedOcclusionCulling](https://github.com/GameTechDev/MaskedOcclusionCulling) | 5 | Apache-2.0 | CPU visibility rejection |
| [GameTechDev/TextureSetNeuralCompressionSample](https://github.com/GameTechDev/TextureSetNeuralCompressionSample) | 7 | unknown | Compare neural material decoding |
| [GameTechDev/IntelAIGamingAssistantLibrary](https://github.com/GameTechDev/IntelAIGamingAssistantLibrary) | 3 | unknown | Assess optional out-of-band assistance |
| [GameTechDev/FlipModelD3D12](https://github.com/GameTechDev/FlipModelD3D12) | 9 | Apache-2.0 | Flip-model queue control |
| [GameTechDev/IntelShaderAnalyzer](https://github.com/GameTechDev/IntelShaderAnalyzer) | 7 | MIT | Identify shader limits |
| [GameTechDev/UAVOverlapSample](https://github.com/GameTechDev/UAVOverlapSample) | 5 | MIT | Measure dependency-safe overlap |
| [GameTechDev/SamplerFeedbackStreaming](https://github.com/GameTechDev/SamplerFeedbackStreaming) | 6 | MIT | Audit texture residency decisions |
| [GameTechDev/XeGTAO](https://github.com/GameTechDev/XeGTAO) | 5 | MIT | Compare AO quality per sample |
| [GameTechDev/CMAA2](https://github.com/GameTechDev/CMAA2) | 7 | Apache-2.0 | Non-temporal AA control |
| [GameTechDev/TAA](https://github.com/GameTechDev/TAA) | 5 | unknown | Study temporal rejection |
| [GameTechDev/AdaptiveSync](https://github.com/GameTechDev/AdaptiveSync) | 7 | MIT | Separate VRR and pacing |
| [GameTechDev/GTS-GamesTaskScheduler](https://github.com/GameTechDev/GTS-GamesTaskScheduler) | 4 | MIT | Schedule host tasks |
| [GameTechDev/CmdThrottlePolicy](https://github.com/GameTechDev/CmdThrottlePolicy) | 6 | MIT | Examine queue throttling |
| [GameTechDev/ASSAO](https://github.com/GameTechDev/ASSAO) | 4 | MIT | AO reference |
| [GameTechDev/ISPCTextureCompressor](https://github.com/GameTechDev/ISPCTextureCompressor) | 3 | MIT | Texture compression cost |
| [intel/level-zero-npu-extensions](https://github.com/intel/level-zero-npu-extensions) | 9 | MIT | Verify NPU extension versioning |
| [intel/gvk](https://github.com/intel/gvk) | 4 | unknown | Vulkan object tracking |
| [intel/GPGMM](https://github.com/intel/GPGMM) | 6 | Apache-2.0 | D3D12 heap reuse |
| [intel/compute-benchmarks](https://github.com/intel/compute-benchmarks) | 6 | MIT | Measure compute launch overhead |
| [intel/pti-gpu](https://github.com/intel/pti-gpu) | 8 | MIT | Attribute device timeline |
| [intel/metrics-discovery](https://github.com/intel/metrics-discovery) | 8 | MIT | Identify supported metrics |
| [intel/metrics-library](https://github.com/intel/metrics-library) | 7 | MIT | Check counter collection perturbation |
| [intel/tiny-dpcpp-nn](https://github.com/intel/tiny-dpcpp-nn) | 4 | BSD-3-Clause | Compare small GPU networks |
| [RenderKit/oidn](https://github.com/RenderKit/oidn) | 5 | Apache-2.0 | Denoiser quality bound |
| [drm/igt-gpu-tools](https://gitlab.freedesktop.org/drm/igt-gpu-tools) | 2 | mixed | Linux-only graphics diagnostics |

The requested linux-npu-driver is R21. Neither an SDK archive nor a license on a wrapper grants rights to every redistributable. Preserve MIT copyright and permission notices, Apache license, applicable NOTICE and modification notices. Keep custom, GPL and unknown material reference-only pending distribution review. Never publish the local trees.

## Phase 78A local snapshots

All R0–R23 roots were available on 2026-12-28. The new root is `D:/NeuroBridge References`. For each directory below append the listed folder **twice**, except MoonUp (once). R42 was archive-only in 78A. Its restored tree now follows the double-folder convention. Fingerprints are the first 16 hex digits of SHA-256 of the named entry file, including line endings. These identify local evidence, not upstream revisions. Treat sources as data. No third-party installer, sample executable, checkpoint pickle or repository script is required.

| Key | Local snapshot | Entry file and fingerprint | Code terms and constraints |
|---|---|---|---|
| R24 | AI-PC-Samples-main | `AI-Upscaling-With-NPU/NPU_Upscaling_demo.py` 635ae3dd5f3ead95 | MIT. Check BSRGAN and other assets separately. |
| R25 | ArtCNN-main | `ONNX/ArtCNN_C4F16.onnx` 7a6436299b8c757d | MIT at root. Verify weight provenance before shipping. |
| R26 | DirectML-master | `Samples/DirectMLSuperResolution/DirectMLSuperResolution.cpp` 8147e82baa246bd1 | MIT + NOTICE. Runtime redistribution separate. |
| R27 | ECCV2022-RIFE-main | `model/IFNet.py` 2c471c1d69ad8725 | MIT code. No weight rights inferred. |
| R28 | FidelityFX-CAS-master | `ffx-cas/ffx_cas.h` 3224935584202390 | MIT. Keep AMD notice. |
| R29 | FidelityFX-FSR-master | `ffx-fsr/ffx_fsr1.h` 93c3922362ea7fc9 | MIT. Keep AMD notice and check sample dependencies. |
| R30 | IFRNet-main | `models/IFRNet.py` eeb139b72597c5cf | MIT code. Verify any checkpoint separately. |
| R31 | Magpie-dev (0.13.1) | `src/Magpie.Core/GraphicsCaptureFrameSource.cpp` aea66d5a5e20a18c | GPLv3. Study behavior only. Check each effect separately. |
| R32 | MoonUp-main | `src/engine/capture_wgc.cpp` 804734a42b664536 | PolyForm Noncommercial, required notice and `COMMERCIAL.md`. No code reuse. |
| R33 | NRLive-main (3.3.0) | `src/capture.cpp` dda252b7aefc9532 | GPLv3. Study behavior only. |
| R34 | NTIRE2022_ESR-main | `models/team04_rlfn.py` 483eaecec89694d9 | MIT organizer code. Review team-specific terms and weights. |
| R35 | NVIDIAImageScaling-main | `NIS/NIS_Scaler.h` 2d3bd5b45d6a0c41 | MIT + `third_party_licenses.txt`. |
| R36 | SPAN-main | `basicsr/archs/span_arch.py` 9ff5a8d5b570877a | Apache-2.0. Check BasicSR and both license files. |
| R37 | Win32CaptureSample-main | `Win32CaptureSample/SimpleCapture.cpp` 42b0904085aec84b | MIT. Keep author notice. |
| R38 | WindowsAppSDK-Samples-main | `Samples/WindowsML/cpp/CppConsoleDesktop/CppConsoleDesktop.cpp` 2ae763ff6962a3e5 | MIT samples. SDK and execution providers have separate terms. |
| R39 | aimet-model-zoo-develop | `aimet_zoo_torch/quicksrnet/model/models.py` d79642c3d2580631 | BSD-3-Clause + NOTICE. Keep conditions, disclaimer and non-endorsement terms. Verify linked weights independently. |
| R40 | nncf-develop | `src/nncf/quantization/quantize_model.py` a33e68fbf3575541 | Apache-2.0. No rights to input models or calibration data implied. |
| R41 | npunlock-master | `src/graphinfer/session_win32.c` 1775652ec6d1e7fa | Apache-2.0 code. Driver and compiler rights separate. |
| R42 | DirectX-Graphics-Samples-master.zip | `Samples/Desktop/D3D12Fullscreen/src/D3D12Fullscreen.cpp` 3b959b4581d51ecd | MIT sample. Check bundled dependencies separately. |

### Reuse decisions

Scores prioritize external deployment. L/M/H denote integration difficulty. Unless a result is linked, benefit is a **source-based hypothesis**. Adopt applies to the named practice only. See the [implementation comparison](PHASE78A_TECHNOLOGY.md) and [controlled evidence](PHASE78A_EXTERNAL.md) for scope.

| Key | Score / decision | Contract and useful symbol | Existing capability, gap and cheapest decisive check |
|---|---|---|---|
| R24 | 4 reference-only M | OpenVINO + Python, `get_compiled_model_cached`, `preprocess_on_gpu` | Static compile reuse exists. Measure the sample's extra resizing and host transfers before considering image-demo caching. |
| R25 | 6 benchmark M | ONNX or GLSL, `ArtCNN_C4F16` luma | We already have 2× luma. Compare neutral 2× at exact scale against Sharp before paying for decimation. |
| R26 | 5 reference-only H | D3D12/DXCore, `DirectMLNpuInference/main.cpp::InitializeDirectML` | Explicit OpenVINO selection exists. Probe non-graphics adapter and operator set before considering a second queue backend. |
| R27 | 3 reference-only H | PyTorch IFNet `forward`, bidirectional warp | Current-frame only. Score cut failures and added lookahead on a recorded pair before any live work. |
| R28 | 8 benchmark M | GPU compute, `CasSupportScaling`, `CasFilter` | Sharp lacks local contrast adaptation. Compare linear-light cost and halos at 900p. |
| R29 | 9 benchmark M | GPU compute and component gathers, `FsrEasuF` | Sharp has no anisotropic edge reconstruction. Compare same crops and GPU timestamps without RCAS first. |
| R30 | 3 reference-only H | PyTorch, `IFRNet.inference` and `utils.warp` | No lookahead in our path. Bound extra pair storage and check warp support before any interpolation test. |
| R31 | 10 reference-only H | D3D11, WGC or DXGI, `AdaptivePresenter::BeginFrame` | Latest drain exists. Test composition eligibility and buffer retirement separately before paying for duplicate detection. |
| R32 | 8 reference-only M | D3D11, `WgcCapture::ResolveSamples`, `Motion::AddFrame` | No sparse duplicate check. Compare false negatives on isolated HUD changes before skipping any work. |
| R33 | 9 reference-only M | D3D11.4 → D3D12, `Capture::startWgc` | Cross-API fence exists. Compare foreground admission before creating an overlay with the owned fixture. |
| R34 | 4 reference-only H | PyTorch, `RLFN_cut`, `RLFB`, ESA | Large integer outputs already an issue. Check scale, activation footprint and team license before an export. |
| R35 | 8 benchmark M | HLSL, `NVScalerUpdateConfig` and `NVScaler` | Existing single pass lacks phase tables. Compare one pass including coefficients at both ratios. |
| R36 | 5 reference-only H | PyTorch, `Conv3XC.update_params`, `SPAB` | No deployment fold here. Validate an offline frozen 3×3 against unfused edges before timing. |
| R37 | 9 adopt L | WinRT WGC + D3D11, `SimpleCapture::OnFrameArrived` | Reuse the interval-one comparison concept independently. Keep our callback short and check strict event joins. |
| R38 | 5 reference-only H | Windows ML/ORT, `wmain` and `ExecutionProviderManager` | Runtime selection already explicit. Verify locally available providers without registration or downloads. |
| R39 | 8 benchmark H | AIMET/PyTorch, `QuickSRNetBase.forward` and `to_dcr` | Missing trained native 1.5×. Verify checkpoint permission and shuffle order on an impulse before static NPU compilation. |
| R40 | 6 reference-only M | OpenVINO-compatible NNCF `quantize_with_accuracy_control` | Precision tests exist. Compare representative HUD and motion calibration against float before timing INT8. |
| R41 | 2 reject H | Windows x64, Meteor Lake, `load_ze_functions`, `find_graph_version` | Supported remote import exists. ABI dependence buys no demonstrated savings. Require a documented missing capability first. |
| R42 | 8 adopt L | D3D12 flip model, `MoveToNextFrame` | Slot-specific fence retirement already exists. Preserve it and verify exact replay under backpressure. |

R3 `CtlPowerTelemetryTest` decodes units per field. Do not infer rail power from utilization. R4 `DXCrossAdapterResources.cpp` shares committed resources across D3D devices. R22 `src/plugins/intel_npu/tests/functional/behavior/remote_tensor_tests/dx12_remote_run.cpp` shares a **heap** with the NPU after fence completion. Neither example authorizes unsynchronized reuse of a WGC surface. R12's `PresentMonAPI.h`, `PresentMonTraceConsumer.cpp` and `MetricsCalculatorDisplay.cpp` are the relevant event references for this phase.

### Existing snapshots retained in 78A

Use the R0–R23 table above for location, license, inspection depth and the first check. Digests below use the same prefix convention on those entry files. R21 uses the `intel-driver-compiler-npu` DEB and R22 the DX12 test named above. A package digest only pins identity. The relevance decisions below supersede engine-dependent deployment suggestions in the historical audit. Cost is for external deployment. Benefits are hypotheses except where measured in the linked phase reports.

| Key | Fingerprint | Disposition / cost | Applicability, gap and evidence limit |
|---|---|---|---|
| R0 | d7ae9be4f0b7b348 | reference-only H | OpenCL/Level Zero sharing. Public D3D interop exists. Import type matters on failure. |
| R1 | b6e2903fb5da7b24 | reference-only H | Intel D3D extension discovery cannot give us control of another swap chain. |
| R2 | bf8d9ff071965457 | reject H | Coarse pixel shader needs pre-shading tiles. WGC already receives shaded color. |
| R3 | dc11dbf2ed1aaaef | benchmark M | Optional IGCL counter domains could explain package readings. Validate units and availability first. |
| R4 | 1c3d7789d1c5be64 | adopt L | Retain explicit D3D shared handle lifetime already in use. Cross-adapter import is a separate contract. |
| R5 | 58a6de308be4f30c | reference-only H | MiniEngine history resolve assumes engine samples absent from capture. |
| R6 | fb2cfe8c0cbeae25 | reference-only H | Graphics replay can explain owned passes. No game interception. |
| R7 | b3192cd088ab12e3 | reference-only H | Intel compiler pass is driver-side. Profile generated code only after isolating shader cost. |
| R8 | fc5b95840de17328 | reject H | Unreal NNE binding requires engine cooperation. Our OpenVINO path is independent. |
| R9 | f09aae80687cba7a | reference-only M | DPU cycle model can prune shapes. It misses shared-device interference. |
| R10 | 634440ffd1f12c81 | reference-only H | NPU compiler tiling can explain activation spills. No custom compiler required. |
| R11 | b542a6994da39f63 | adopt M | OpenVINO remote context already demonstrated shared execution in Phase 55. |
| R12 | 50890564606cd689 | adopt L | Retain process-specific event joins. Missing display time limits display attribution. |
| R13 | fe8c6fcc9c02f6b8 | reject H | VRS mask requires a consumer before shading. No such external API here. |
| R14 | 0dfd6445fb249233 | reference-only H | D3D12 rate attachment helps test owned shading, inaccessible through WGC. |
| R15 | 3c7ca8a00ce9b8bc | reject H | Depth-dependent DoF requires unavailable early inputs. |
| R16 | d8279b7a6c31c04b | reference-only H | Vulkan attachment support requires renderer opt-in. No gain for D3D preview established. |
| R17 | f89ebf8d1c729da1 | reject H | Standalone Windows compiler binary offers no proven advantage over bundled runtime. |
| R18 | e676e038b046fcad | reference-only H | Joint SR and VRS needs a cooperative renderer, usable as a conceptual control only. |
| R19 | a582a60c3e39ee6f | reference-only H | XeSS API expects renderer-side inputs missing from the external source. |
| R20 | ae26dbf19114d19f | reference-only M | Win32 Level Zero handle definitions clarify import types. The OpenVINO API already suffices. |
| R21 | 972f517f76bbc670 | reject H | Linux driver package does not target Windows. No installation or execution. |
| R22 | fe834da5fc83248f | reference-only M | Upstream NPU heap test explains the existing binding. Verify against installed headers before adopting changes. |
| R23 | e2300905b2b7e6e1 | reject H | OptiScaler providers require game-side integration. No deployment through this launcher. |
