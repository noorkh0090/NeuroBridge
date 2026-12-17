# Evidence key and reproducibility

Research date 2026-12-17. Citations use the exact local snapshots below. Line numbers are one-based unless a JSON row is explicitly labeled zero-based. Remote project links identify provenance or discovery locations. The locally inspected files take precedence for this report. No upstream checkout, external test service or model download was used.

## Materials

| ID | Local object below `NPU&&GPU/` | Bytes | SHA-256 of archive |
|---|---|---:|---|
| O | `openvino-master.zip` | 139144961 | `ac246628fed987c705d82d000bc2a72617a6f4f1c4e566c37f41b5eb3d598f64` |
| Z | `level-zero-win-sdk-1.37.0.zip` | 344577 | `2a8c1b8c1de476c61954f688a39cbe6c97fb71a5f569721993b45300f1e70752` |
| L | `linux-npu-driver-v1.39.1.20261119-44517102376-ubuntu2604.tar.gz` | 67245273 | `8003e3edc70ba5e4015df3c526a263fc950ee451d05d10c32813debad8957e96` |

Hashes identify the inspected bytes. They do not authenticate a publisher. The archive comment on O is `958e12bac5529a963e814d682d7bcefcef2e2fab`. Treat it as a snapshot identifier pending upstream verification. `src/core/include/openvino/core/version.hpp` lines 22–24 says 2027.0.0. The bundled release page includes 2026.5. Neither establishes the revision of the installed plugin.

### OpenVINO path expansion

O paths start after the archive's `openvino-master/` prefix. On disk prepend `NPU&&GPU/openvino-master/openvino-master/`, then substitute `.codex/` for the original `.claude/`. The other two archives have same-stem unpacked directories.

| Shorthand | Relative directory in O |
|---|---|
| N | `src/plugins/intel_npu` |
| G | `src/plugins/intel_gpu` |
| H | `src/inference/include/openvino/runtime` |
| D | `docs/articles_en/openvino-workflow/running-inference/inference-devices-and-modes` |
| NPU backend | `N/src/backend/src` for `zero_infer_request.cpp`, `zero_pipeline.cpp` and dynamic variants |
| NPU allocation and discovery | `N/src/utils/src/zero` for `zero_driver.cpp`, `zero_device.cpp`, `zero_mem.cpp`, wrappers and pools |
| NPU compiler | `N/src/compiler_adapter/src` for `driver_compiler_adapter.cpp`, `plugin_compiler_adapter.cpp`, `model_serializer.cpp`, `ze_graph_ext_wrappers.cpp` |
| NPU plugin | `N/src/plugin/src` for `plugin.cpp`, `compiled_model.cpp`, `remote_context.cpp`, `async_infer_request.cpp` |
| NPU remote test suite | `N/tests/functional/behavior/remote_tensor_tests` |
| GPU remote test suite | `G/tests/functional/remote_tensor_tests` |

[OpenVINO source locator](https://github.com/openvinotoolkit/openvino/tree/958e12bac5529a963e814d682d7bcefcef2e2fab) and the two submodule origins recorded in O `.gitmodules` 74–79, [Level Zero](https://github.com/oneapi-src/level-zero) and [NPU extensions](https://github.com/intel/level-zero-npu-extensions), are navigation aids. Those external submodule sources were absent.

### Windows SDK Z and Ubuntu driver L

Z header references are relative to `include/level_zero/`. `lib/pkgconfig/level-zero.pc` and `libze_loader.pc` identify SDK/loader 1.37.0. `ze_api.h` 1594 identifies header API 1.22. Actual installed driver and extension versions are separate facts. `loader/ze_loader.h` 74 declares `zelLoaderGetVersions`. `ze_api.h` 1550, 1847, 2919 declares driver initialization, extension lookup and external memory property discovery.

L names expand to `<package>_1.39.1.20261119-44517102376~ubuntu26.04_amd64.deb`, with `.ddeb` for debug symbols. Evidence comes from each ar member's `control.tar.*` control metadata and `data.tar.*` filenames, links, ELF magic and selected printable identifiers. Package contents and limits are indexed in [coverage](RESEARCH_INDEX.md). Detached signatures were inventoried without establishing trust.

### Installed W

Python 3.14.7 AMD64 and OpenVINO 2026.5.1 were read from the interpreter and distribution metadata. B2 recorded `2026.5.1-23908-ab249a03430-releases/2026/5.1`. No loaded DLL or live device check was made here. W paths start at the installed `openvino/` package.

| Static check | Finding |
|---|---|
| `include/openvino/runtime/` compared with H | `intel_npu/level_zero/level_zero.hpp`, `intel_gpu/ocl/dx.hpp` and `infer_request.hpp` matched as decoded text. Matching declarations cannot establish runtime support. |
| `intel_npu/remote_properties.hpp` in that directory | W declares `SHARED_BUF` and `CPU_VA` at 26–28. O adds `IMPORT_SIZE` at 182. |
| `intel_gpu/remote_properties.hpp` | W declares `BUFFER_FROM_HANDLE` and `CPU_VA` at 121–123. O additionally declares a SYCL context type. |
| `_pyopenvino/__init__.pyi` | `get_input_tensor`, `get_output_tensor` and `wait_for` at 1498–1530 and 1899. Stub declarations only. |
| `include/openvino/c/` | `ov_infer_request.h` 158–182, 251–298, `ov_remote_context.h` 33–110, `ov_property.h` 251 onward and `ov_compiled_model.h` 187–195 describe tensors, callbacks, property arrays, model export and lifetime. `libs/openvino_c.dll` and `openvino_c.lib` were listed. No `ze_graph` header was found in the wheel inventory. |
| Rust | `rustc`, `cargo` and `rustup` did not resolve on the inspected PATH. [Prior toolchain notes](../docs/USAGE.md) lines 113–134 record a review of [openvino-rs v0.11.1](https://github.com/intel/openvino-rs/tree/v0.11.1). That historical review does not establish current crate compatibility or DLL exports. |

### NeuroBridge B

Source baseline `c5ea6daee9ecf485d5968e68d087ac65cb64d64e`. The measured records predate this study. B1–B6 refer to the linked raw files, index records and sibling outputs in [experiments and benchmarks](EXPERIMENTS_AND_BENCHMARKS.md). The [frame trace](NEUROBRIDGE_GAP_ANALYSIS.md) provides source lines for the host pipeline.

- [ESPCN provenance](../artifacts/espcn_x2/provenance.json) records [upstream release 1.0.0](https://github.com/clibdev/ESPCN-PyTorch/releases/tag/1.0.0), Apache-2.0, ONNX opset 17 and SHA-256 `6c806349be7f963f3d0895050a771a5de15e9950361e2a2f92624e4b1f675044`. The same hash appears in B5.
- [Parallel Python](../experiments/03_parallel_benchmark.py) 69–167, 211 onward and [native C++](../experiments/native/cpp/parallel_benchmark.cpp) 180–284 define matched dispatch and callback accounting. [Interop](../experiments/native/cpp/interop_probe.cpp) 146–234, 257–263, 317–387 defines the exact handle and staging experiments.
- [Image](../experiments/05_image_upscaling.py) 24, 95–160, 276–284, [video](../experiments/06_video_upscaling.py) 60–144 and [asynchronous pipeline](../experiments/07_async_upscaling.py) 61–126 establish the color and ownership controls.
- [Capture](../experiments/native/cpp/window_capture.cpp), [live processing](../experiments/08_live_upscaling.py), [presentation](../experiments/native/cpp/window_present.cpp), [external reference](../experiments/tests/validate_external_window.py) and [stability harness](../experiments/tests/validate_stability.py) establish measurement boundaries and error handling.
- [Architecture](../docs/ARCHITECTURE.md), [benchmarks](../docs/BENCHMARKS.md), [audit](../docs/CODE_AUDIT.md) and [gaming decision](../docs/GAMING_TESTS.md) provide the historical context. Prior thresholds and disabled diagnostics in old runs do not supersede the current safeguards.
