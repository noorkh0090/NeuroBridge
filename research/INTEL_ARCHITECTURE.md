# Execution and memory on the Intel stack

The [source key](references.md) defines O (OpenVINO master snapshot), W (installed wheel), Z (Windows SDK), L (Ubuntu packages) and B (project baseline). Paths beginning N, G, H and D expand under O. Source behavior below describes O unless qualified. No driver was queried in this study.

## From model to device

| Boundary | Mechanism and evidence | Consequence |
|---|---|---|
| Application → runtime | `src/inference/src/cpp/core.cpp`, `Core::read_model`, `compile_model`, `import_model` delegate to the runtime. `N/src/plugin/src/plugin.cpp` lines 266 onward handles compilation and 551 exposes the default context. | A portable model, a compiled model, a context and an inference request have different lifetimes. Record the resolved execution devices. |
| NPU discovery | `N/src/utils/src/zero/zero_init.cpp` 12–21 obtains driver, device and context. `zero_driver.cpp` 26–34, 41–100, 172–208 handles loader differences, legacy VPU-only initialization, extension versions and function tables. | Level Zero core availability does not establish a usable NPU graph extension. Loader fallback here changes initialization API, never the requested inference device. |
| Hardware view | `zero_device.cpp` 42–94 discovers PCI identity, import flags and a compute queue group. Its version-gated GOPS estimate combines clock rate, slice count and SIMD width, with different Windows/Linux driver checks. | This is a scheduling and capability abstraction. It provides no measured sustained ESPCN rate, per-layer silicon mapping or public custom NPU shader interface. |
| GPU discovery | `G/src/plugin/plugin.cpp` 345–364, `G/src/runtime/device_query.cpp`, `ocl/ocl_device_detector.cpp` 180 onward enumerate and select a runtime/device. `ze/ze_engine.cpp` 103–104 has a separate import path. O release notes 2026.5 line 94 describe initial build-gated GPU Level Zero support. | B's GPU context was OpenCL. A ZE backend in the tree does not merge the GPU and NPU contexts. Check the actual context and adapter identity. |
| Distribution choices | `cmake/features.cmake` 31–42, 83–91, `N/CMakeLists.txt` 5–40, 92 and `G/CMakeLists.txt` 115–125 condition plugins, compiler, diagnostics and tests. The GPU build rejects SYCL plus LTO together here. | Distinguish build-time options from installed plugin properties. Check the build before relying on debug logging, alternative engines or test tools. |

**GPU runtime constraint.** O `G/docs/gpu_plugin_with_level_zero.md` 3–4, 32–34 describes a single-runtime experimental build and excludes pre-Xe2. `G/docs/gpu_dual_runtime_dispatch.md` 36–54 favors ZE on eligible Xe2+ and OpenCL otherwise. `G/src/runtime/device.cpp` 84–104 distinguishes MTL/ARL-S from the newer families. Combined with B2's actual OCL context, this argues against designing around a ZE-only GPU plugin on this laptop. It does not rule out every lower-level GPU API. `G/docs/blog/ze_ocl_interop_2026_3.md` 10–18 requires `cl_intel_level_zero_interop` for the GPU bridge. It supplies no NPU synchronization contract.

**Build caveat.** O `cmake/developer_package/OpenVINODeveloperScriptsConfig.cmake` 247–256 checks IPO support and `compile_flags/functions.cmake` 142 onward selects compiler-specific SIMD flags. `N/src/CMakeLists.txt` 5–6 locally disables LTO due to a partitioning issue. A global optimization switch alone cannot identify the settings of the installed plugin.

## Compiler and graph boundary

**Meteor Lake exception.** O `N/README.md` 13–19 maps Meteor Lake to NPU 3720, PCI 0x7D1D, including Windows 11. Lines 95–99 describe a single enumerated Level Zero device and reuse of a compiled graph. `D/npu-device.rst` 107–111 distinguishes FP32 interface support from FP16 hardware computation. This does not establish the exact precision of every compiled ESPCN operation.

The same device guide at 351–366 explicitly describes `PREFER_PLUGIN` selecting the **driver compiler on 3720** because of potential compatibility issues below driver v2565. This selection keeps execution on the NPU. `N/src/plugin/src/plugin.cpp` 305–308 resolves compiler settings through the adapter factory. Record the resolved compiled-model `ov::intel_npu::compiler_type` where supported. B2's reported driver value 1005600 cannot be compared directly with that guide's version notation without a verified mapping. Avoid forcing a compiler.

**Documented.** `N/README.md` lines 25–37 describes the compiler-in-plugin preference from 2026.1 and the compiler-in-driver alternative. `N/docs/runtime-requirements.md` 11–33 ties the compiled artifact to a compatibility descriptor and `ov::runtime_requirements`. The plugin compiler path uses VCL. The driver path uses graph extensions. The actual compiler chosen in earlier B runs cannot be inferred solely from the preference.

**Source trace.** Under `N/src/compiler_adapter/src/`, `DriverCompilerAdapter::compile` in `driver_compiler_adapter.cpp` 94–134 serializes IR, negotiates options and emits IO/config flags. `model_serializer.cpp` includes serialization and operation conversion support. `ze_graph_ext_wrappers.cpp` 389–397, 482–535 distinguishes query, `ZE_GRAPH_FORMAT_NGRAPH_LITE` and `ZE_GRAPH_FORMAT_NATIVE` at graph creation via `pfnCreate2`. Lines 254–276 retrieve a native binary. Lines 285–324 bind graph arguments. `N/src/plugin/src/compiled_model.cpp` 91 onward provides the application export boundary. No evidence establishes that an entire OpenVINO export file is a raw driver graph accepted without parsing.

**Implication.** Keep the hash-pinned original as the source of truth. Cache experiments must separate cold compilation, cache hit, first inference and sustained execution. `D/npu-device.rst` 79–103 describes driver caching and `ov::cache_dir`. Verify compatibility across driver, compiler, device, shape and configuration changes and reject stale blobs. Startup savings alone cannot explain a steady-state improvement.

**Direct execution would still need** the right extension ABI, compiler output, argument metadata and alignment, graph initialization, execution lists, completion checks, error translation and dependency-ordered cleanup. `N/src/utils/src/zero/zero_driver.cpp` includes `ze_graph_ext.h`. Lines 230–250 query `ZE_GRAPH_EXT_NAME` and reject an absent extension or incompatible major version. O's `.gitmodules` 74–79 identifies separate Level Zero and NPU extension repositories. The submodule payloads are absent. Z exposes core discovery and dispatch, without that graph header. L has a graph extension string in an ELF driver. None of these supplies a verified, version-matched Windows graph development environment. Direct execution is conditional research.

## Request lifecycle and ownership

1. `src/inference/src/dev/iasync_infer_request.cpp` 45–107 provides executor, timed wait and callback machinery. `N/src/plugin/src/async_infer_request.cpp` 12–35 separates `infer_async` and `get_result`, throws on cancellation and waits during destruction. A timeout establishes only that completion has yet to be confirmed.
2. `N/src/backend/src/zero_infer_request.cpp` 296–328, 575–608, 846–869 allocates request tensors, avoids some unchanged bindings and attempts compatible memory reuse. The illustrated path depends on mutable command lists and shape metadata. Failure to reuse may require another allocation and copies, as documented in `N/docs/inference-request.md` 18–34. A successful binding or identical Python pointer cannot prove absence of staging.
3. `N/src/utils/src/zero/zero_cmd_queue_pool.cpp` 21–54 keys queues by context, device and descriptor. It uses a mutex and weak references, including a replacement check during destruction. `N/docs/inference-request.md` 75–93 describes a separate allocation registry. A pool entry is neither permanent ownership nor a completion signal.
4. `N/src/utils/src/zero/zero_wrappers.cpp` 98–128, 211–218 wraps event operations and graph initialization/execution. `N/src/backend/src/zero_pipeline.cpp` 145–160, 242–253, 269–339 records work, submits lists and synchronizes using fences or events before reset. Optional ordered execution adds dependencies. Multiple application requests can overlap host work without guaranteeing parallel graph execution.
5. A safe consumer gates reuse on terminal execution and completion of any reader, including postprocessing and presentation copies. Stop admissions on failure, drain, release dependent requests and tensors, then free backing allocations and contexts. A user callback alone cannot guarantee device cancellation. B's recorded cancellation failure corroborates the source restriction.

**Why fresh requests matter.** In O `ZeroInferRequest::get_tensor` at 1043–1118 an existing user binding can be returned directly. With no such binding, `allocate_tensor` at 1132–1155 constructs a `ZeroTensor` from compiler metadata. Calling the accessor after setting an external tensor would confound the experiment. Separately, `N/src/plugin/src/remote_context.cpp` 114–122 creates `ZeroHostTensor` for non-string host storage.

Z's `ze_api.h` exposes list close/reset (4266, 4298), copy append (4899), queue submission (3845), host event/fence waits (6634, 7218) and host allocation (7825). A fence bounds submitted work. Events can express dependencies within supported contexts. No cross-API D3D-to-NPU wait primitive has been verified in these materials. The conservative experiment orders producer completion, consumer access and return of the slot explicitly. Host waits and any cache or ownership transitions must be measured.

## What can actually be shared

| Mechanism | Source contract | Limit |
|---|---|---|
| Request or context-owned host storage | W `infer_request.hpp` tensor accessors, H `intel_npu/level_zero/level_zero.hpp` 176–181 `create_l0_host_tensor`, O benchmark sample | A remote tensor may require explicit copies. Demonstrate writable/readable host views separately before calling a path direct. |
| CPU virtual address | `N/src/utils/src/zero/zero_mem.cpp` 42–75 checks standard allocation support, alignment and overlap. `D/npu-device/remote-tensor-api-npu-plugin.rst` 128–169 covers size and lifetime. `G/src/plugin/remote_context.cpp` 246–255 has a separate CPU VA path. | Retain page-aligned allocation through request completion **and destruction**, then tensor destruction. B demonstrated shared host input. Internal driver movement remains unknown. |
| External buffer | `zero_device.cpp` 71–90 and `zero_mem.cpp` 77–100 select opaque Win32 handles or Linux DMA-BUF and call `zeMemAllocHost` with an import descriptor. `G/src/runtime/ocl/ocl_engine.cpp` 109–123 checks OpenCL extension and platform support. | Z `ze_api.h` 453–459 distinguishes opaque, heap and resource flags. Handle type, heap properties, placement, size, offset, lifetime and synchronization all matter. Shared physical DRAM cannot answer those questions. |
| D3D11 surfaces | W/H `intel_gpu/ocl/dx.hpp` includes `D3DContext::create_tensor_nv12` 160–165. GPU tests cover D3D resources. | NV12 planes differ from WGC BGRA and ESPCN FP32 luma. A conversion is still required. No matching direct NPU texture import was established. |

A useful concrete constraint follows from the FP32 input contract. At 640×360 one plane occupies 921,600 bytes, exactly 225 pages of 4,096 bytes. At 960×540 it occupies 2,073,600 bytes, 506 pages plus 1,024 bytes. Page alignment of the base alone is insufficient. O adds `intel_npu::import_size` in H `intel_npu/remote_properties.hpp` line 182. W lacks that declaration. Do not pad the logical tensor or assume a newer property works. Keep request-owned storage as a control.

## GPU optimization, power and portability

O `G/docs/graph_optimization_passes.md` 13–20 describes layout selection, removal and insertion of reorders and memory dependencies. `gpu_kernel_synchronization.md` 7–13 distinguishes event wait lists, barriers and reliance on in-order submission. `gpu_record_replay.md` 9–17 limits command replay to certain static graphs and in-order streams. `use_device_mem.md` 6–13 describes synthetic device-local inputs. A device-resident microbenchmark omits the cost of producing real capture inputs.

`G/src/kernel_selector/kernel_selector.cpp` 71–111 separates candidate selection from execution. `cl_kernels/reorder_data.cl` under that directory specializes data types and surface layouts. The [kernel guide evidence](EXPERIMENTS_AND_BENCHMARKS.md) explains how SIMD width, access coalescing, register pressure and barriers interact. A streaming pixel transform needs pitch-safe loads, exact rounding and tail checks. A new kernel that saves host work can increase graphics queue time and package contention.

`D/npu-device.rst` 134–148 and 250–259 identifies priority, tiles and a turbo hint with sustained power costs. Keep system settings unchanged. Z `zes_api.h` 6463, 6571, 8109 and `zet_api.h` 1430 define power-domain enumeration, energy, temperature and metric streaming. They establish no local availability or sample freshness. Compare energy per useful submission only with valid synchronized measurements and explicit package scope. L's compiler, userspace driver and IVPU firmware illustrate the Linux boundary. Their dependencies, file descriptors and extension strings provide no Windows driver guarantee.

### Phase 29 — NPU remote host memory

The installed Python 2026.5.1 binding exposes `Core.get_default_context("NPU")`
and `RemoteContext.create_host_tensor(Type.f32, Shape(...))`. It returns an
ordinary host-accessible Tensor. The bundled implementation calls this
`ZeroHostTensor`. There is no need to assume a public RemoteHostTensor class.
The previous native interop probe used a different interface,
`create_l0_host_tensor` with explicit staging for one input.

In snapshot N, `src/plugin/src/remote_context.cpp` 114–122 and
`src/utils/src/zero/zero_host_tensor.cpp` 11–30 wrap L0_INTERNAL_BUF
and expose original memory. The matching `zero_remote_tensor.cpp` branch
requests standard-page alignment. `zero_mem.cpp` 16–31 rounds allocation
size for zeMemAllocHost. Its separate standard-allocation import checks
both size and address. Do not impose that import contract on ordinary
host views. Intel's functional batched_run.cpp exercises context host
inputs. This does not establish support for ESPCN outputs on this driver.

A2 uses the same Core as explicit NPU compilation and checks the context
device. Python does not expose CompiledModel.get_context here.
`src/backend/src/zero_infer_request.cpp` 846–869 attempts compatible
rebinding, 1367–1419 and 1447–1493 allow copies around pipeline work.
The snapshot may differ from the wheel. A2 retains the context, views,
tensors and requests through callback and terminal wait, including
interruption. Binding success and stable addresses cannot exclude staging.
[Experiment and evidence](EXPERIMENTS_AND_BENCHMARKS.md#phase-29--three-ownership-modes).

### D3D12 cross-adapter heap candidate

The old [probe](../results/native_interop_20261211T141230.777173Z.json)
exported an ID3D12Resource. Intel's snapshot O tests export an ID3D12Heap.
See `src/plugins/intel_npu/tests/functional/behavior/remote_tensor_tests/dx12_remote_run.cpp`
47–85 and `src/plugins/intel_gpu/tests/functional/remote_tensor_tests/dx12_remote_run.cpp`
44–105. The GPU test has an OpenCL 3.0 prerequisite. Separate plugin tests
cannot demonstrate a working producer-consumer pair.

A1 uses CUSTOM, CPU_PAGE_PROPERTY_NOT_AVAILABLE, MEMORY_POOL_L0,
SHARED and SHARED_CROSS_ADAPTER. The sole row-major buffer allows cross-adapter
and unordered access. The allocation query and created descriptors must agree
on 65,536 bytes and 65,536-byte alignment. Placement is at zero because neither
import in this probe communicates a suballocation offset. D3D12 pool L0 is a
memory pool designation. No direct Level Zero commands are issued.

The GPU default context selects a DXGI adapter via DEVICE_LUID. Its D3D12
device must report that same nonzero LUID. The NPU has a separate context.
Both models must report only their requested device family. Installed headers
expose GPU BUFFER_FROM_HANDLE with OS_HANDLE and NPU SHARED_BUF with INPUT.
Snapshot G `src/plugin/remote_context.cpp` 268 and `src/runtime/ocl/ocl_engine.cpp`
109–123 lead to OpenCL external memory import. N `src/utils/src/zero/zero_mem.cpp`
77–100 passes an opaque Win32 import descriptor to zeMemAllocHost.
The OpenVINO wheel and driver can differ from these sources.

The [harness](../experiments/native/cpp/interop_probe.cpp) keeps one slot.
Blocking GPU inference finishes before NPU inference starts. The CPU waits
but never maps the intermediate heap. No D3D12 command queue writes the
resource. The final CPU-visible NPU output is checked before GPU reuse.
Requests and imported tensors unwind before the owned NT handle closes,
then the placed buffer, heap and device release. The same ordering applies
on exceptions. No independent cross-API cache-coherence guarantee or
driver-internal copy trace is available.

### ESPCN precision and fusion evidence

The [pinned Apache-2.0 model](../artifacts/espcn_x2/provenance.json)
has SHA-256 `6c806349be7f963f3d0895050a771a5de15e9950361e2a2f92624e4b1f675044`.
The production path in `07_async_upscaling.allocate` reshapes it to static
NCHW, selects NPU with LATENCY and checks execution devices. No precision
override is supplied. FP32 describes the graph's 21,284 trained values
and external luma tensors. It cannot establish instruction precision.

Evidence in [snapshot O](references.md) and the installed 2026.5.1 API:

- The installed bindings expose PERFORMANCE_HINT, OPTIMIZATION_CAPABILITIES
  and INFERENCE_PRECISION_HINT. The NPU header declares NPU_COMPILER_TYPE.
  Snapshot N `src/plugin/src/plugin_property_manager.cpp` 797 advertises FP16,
  INT8 and export/import. `src/al/include/intel_npu/config/options.hpp` 51–77
  defaults the precision option to f16 and validates f16 or i8.
  `tests/functional/internal/plugin/test_properties.cpp` 111 registers the option.
  Availability depends on compiler support, including the driver adapter
  version check in `src/compiler_adapter/src/driver_compiler_adapter.cpp` 50.
  The local device guide D `npu-device.rst` 107–111 describes FP16 hardware
  computation and quantized support. See the Meteor Lake compiler caveat above.
  Live supported values, compiler selection and per-layer execution remain unknown.
- ONNX import exposes bias reshapes and adds, DepthToSpace and scalar-first
  Maximum/Minimum for Clip. There are no explicit activation Converts.
  Static reshape alone leaves shape arithmetic. In this wheel, saving with
  FP16 compression disabled and reloading preserved baseline op counts.
  An explicit ConstantFolding pass on inspection copies resolves the bias
  shape subgraphs. The generic common optimization pipeline registers folding
  and a DepthToSpace conversion matcher in
  `src/common/transformations/src/transformations/common_optimizations/common_optimizations.cpp`
  186–225. The adjacent `clamp_fusion.cpp` 26–53 matches scalar bounds on
  the right. The imported order differs. Automatic canonicalization or
  backend fusion may still erase any advantage.
- N `src/compiler_adapter/src/model_serializer.cpp` 307–326 conditionally
  downgrades Interpolate and eliminates Identity for compatibility. Neither
  op occurs here. Driver graph lowering is opaque. Intel's
  `tests/functional/behavior/dynamic_host_pipeline/espcn_x2_model.hpp`
  uses generated weights, ReLU and a different shuffle/activation sequence.
  It cannot validate this checkpoint.

| Rank | Change | Potential gain and tradeoff |
|---|---|---|
| 1 | Move scalar clipping before pixel shuffle | Exact for finite values, small change. One fewer pointwise node and an opportunity to fuse clipping into the final convolution. Benefit could vanish after lowering. |
| 2 | Pre-fold static bias shape arithmetic | Exact and simple, likely only setup savings if compilation already folds constants. |
| 3 | FP16 ports or weight storage | Half the corresponding logical bytes. Extra host conversions and rounding risk. Existing internal FP16 may limit compute benefit. |
| 4 | Calibrated INT8 | Targets the dominant convolution, high calibration and quality risk. Requires representative data, supported quantized lowering and independent validation of edges and motion. A precision hint alone cannot establish quantization. |

Only rank 1 is a candidate. The other rows are untested alternatives.
