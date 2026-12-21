# External reference registry

Read before selecting infrastructure. Scores rank research relevance to the current bottleneck on a 1–10 scale, not code quality. S = selected implementation inspected, H = headers or guides, P = package metadata only. No vendor code executed. Audit details and exact symbols are in [Phase 64](PHASE64_TECHNOLOGY_AUDIT.md). Repository links identify upstream families, not hashes of downloaded builds.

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
