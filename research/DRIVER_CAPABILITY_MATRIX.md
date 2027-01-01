# Phase 66 — Driver capability matrix

Read-only snapshot, 22 December 2026. Win32_PnPSignedDriver returned Intel Arc Graphics 32.0.101.9261 (oem86.inf) and Intel AI Boost 32.0.100.5600 (oem80.inf). IntelGraphicsSoftware.exe file version 26.40.2803.3. Installed software alone cannot identify an active game profile. No settings changed.

| Feature | Classification on this machine | Execution evidence and limits |
|---|---|---|
| D3D12 per-draw VRS | Application integration required | [Bistro](PHASE66_REALISTIC_RASTER.md) switched draw rates with RSSetShadingRate, checked support and produced different pixels and timings. No reliable invocation counts for this run. |
| Tier 2 image | Hardware supported but inactive in Bistro | [Phase 65](PHASE65_RASTER_FEASIBILITY.md) executed all seven rates, 8×8 tile and verified PS counts. No automatic activation in arbitrary applications. [Microsoft combiner contract](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/nf-d3d12-id3d12graphicscommandlist5-rssetshadingrate). |
| VALAR LP, adaptive shading | Application integration required | Intel LP ran in Phase 65. Bistro uses per-object blur and material tuning. Neither is a general driver replacement. |
| XeSS SR | Application integration required | [Intel SR](https://github.com/intel/xess/blob/main/doc/xess_sr_developer_guide_english.md) consumes renderer resources. No context, dispatch or per-game state verified. |
| XeFG and XeLL | Application integration required | [Intel XeSS SDK](https://github.com/intel/xess) and [XeLL markers](https://github.com/intel/xess/blob/main/doc/xell_developer_guide_english.md). Presentation and timing integration required. Version-specific eligibility and activation unverified. |
| Graphics overrides | Driver configurable, profile unverified | Installed Intel Graphics Software. No reliable per-title override readout captured. Application Vsync was off. A control panel's presence proves no override. |
| Adaptive tessellation | Unverified | No active policy or tessellation factor measurements. Per-draw shading rate cannot establish geometry reduction. |
| Hardware accelerated GPU scheduling | Unsupported as reported by current WDDM stack | GDI32 D3DKMTEnumAdapters and D3DKMTQueryAdapterInfo type 70 returned success. Display adapter LUID 0:85938 (four sources), WDDM 2.7 caps word 0, HwSchSupported and HwSchEnabled both clear. Windows SDK 10.0.26100 shared/d3dkmdt.h and d3dkmthk.h. Missing HwSchMode alone would be inconclusive. [Microsoft scheduling](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/). |
| Shader cache | Automatically active in sample | Observed DX12 cache load/save and cold recompilation messages. Separate [OS/driver cache flags](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/ne-d3d12-d3d12_shader_cache_support_flags) and hit rate unverified. |
| Dynamic resolution | Application integration required | Fixed final texture size checked per block. No adaptive controller tested. |
| GPU + NPU cooperation | Application integration required | [Phase 55](PHASE_55_SHARED_MEMORY.md) proved explicit shared execution. No automatic dispatch of game shading to AI Boost observed. |

Reuse the renderer's existing material analysis before predicting rate offsets. A broadly applicable external enhancement must add something beyond these features without requiring access to draw calls.
