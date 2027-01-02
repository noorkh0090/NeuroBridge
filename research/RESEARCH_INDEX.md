# NeuroBridge native runtime research

[Phase 81B](PHASE_81B.md) adds playable Godot D3D12 presets and rejects
the tested learned detail predictor after real Arc and AI Boost replay.

[Phase 81A](PHASE_81A.md) isolates recoverable temporal detail, validates
camera motion and profiles synthetic shared GPU/NPU graphs in isolation.

[Phase 80F](PHASE_80F.md) covers passive telemetry, verified lifecycle recovery,
VALAR VRS presets, synchronized latency and the rejected four-filter oracle.

[Phase 80D](PHASE_80D.md) measures same-frame depth guidance on Intel AI Boost.
The host scaler remains preferred.

[Phase 80E](PHASE_80E.md) confirms selective GPU VRS savings at 720p in both orders.
See 80F for subsequent mixed and feedback trials.

[Phase 80C](PHASE_80C.md) integrates the spatial resolve into Intel VALAR ModelViewer. Compare against the host scaler and native HUD.

[Phase 80B](PHASE_80B.md) tests pre-HUD D3D12 EASU, strict PresentMon accounting and waitable admission.

[Phase 80A](PHASE_80A.md) isolates internal scene scaling with a native HUD and one Present. Loaded GPU savings verified. Display coverage incomplete.

[Phase 79B](PHASE_79B.md) measures the capture fence and tests opt-in Residual scheduling.

[Phase 79A](PHASE_79A.md) tests same-frame neural contributions in the optional gaming preview.

[Phase 78C integration](BRANCH_INTEGRATION.md#alpha-review) ? [Reference recovery](EXTERNAL_REFERENCES.md#portable-recovery) ? [Research backlog](RESEARCH_BACKLOG.md) ? [Test handoff](TEST_HANDOFF.md)

[Phase 78B gaming](TEST_HANDOFF.md) integrates live AMD FSR 1, compares preview backends and checks focus, resizing and shutdown. [Quick start](../docs/GAMING_TESTS.md#quick-start).

[Phase 78A · Preview visibility and FSR 1](PHASE78A_EXTERNAL.md) separates the cost
of covering a source from continuously presenting it. See the [source review](PHASE78A_TECHNOLOGY.md),
[integration audit](BRANCH_INTEGRATION.md) and [current handoff](TEST_HANDOFF.md).

[Phase 77 end-to-end qualification](PHASE77_END_TO_END.md) compares native and
external display events, tests pacing under changing load and prepares manual
game trials. [Latency boundaries](LATENCY_BOUNDARIES.md) defines comparable endpoints.

[Phase 76 upstream pacing](PHASE76_UPSTREAM_PACING.md) separates pre-draw source
control from external-only preview limits. See the [handoff](TEST_HANDOFF.md).

[Phase 75 preview pacing](PHASE75_DISPLAY_PACING.md) compares measured OS display
events against the same-session Phase 74 controls. See the [handoff](TEST_HANDOFF.md).

[Phase 74 Sharp isolation](PHASE74_BACKPRESSURE.md) supersedes the queue screen for
external scheduling decisions. Keep current-frame depth offload paused.

[Phase 73 upstream queue](PHASE73_UPSTREAM_QUEUE.md) preserves a partial
distributed-light screen, PresentMon joins and replayable offline tests.
No confirmed queue winner. See the [handoff](TEST_HANDOFF.md).

[Phase 72 controlled qualification](PHASE72_CONTROLLED_VALIDATION.md) covers the
isolated 68–71 replays, observed work counts, late depth results and lighting ablations.
See the [operator handoff](TEST_HANDOFF.md) for background playback conditions.

[Phase 68 offloading](PHASE68_NEURAL_OFFLOADING.md) uses the
[Phase 67 raster measurements](PHASE67_ADVANCED_RASTER.md) and
[Phase 55 shared execution](PHASE_55_SHARED_MEMORY.md) to screen effect replacement.
The December 25 link matrix completed. Bistro exited abnormally and remains unqualified.

[Phase 66 Bistro](PHASE66_REALISTIC_RASTER.md) extends the raster track to Intel's
renderer. See the [driver audit](DRIVER_CAPABILITY_MATRIX.md) and [visual handoff](TEST_HANDOFF.md).

**Earlier lab evidence** — [Phase 65 hardware VRS](PHASE65_RASTER_FEASIBILITY.md)
tested the [Phase 64 alternatives](ARCHITECTURE_REASSESSMENT.md) in an owned
renderer. Neither scene cleared the training gates. See [pending experiments](NEXT_EXPERIMENTS.md).
Earlier decisions below describe their original revisions.

**Decision as of 2026-12-17.** Retain the existing Windows capture → OpenVINO NPU → DXGI control. The first experiment worth authorizing is a matched comparison of request-owned and application-owned luma storage. Intel's implementation provides a specific mechanism to investigate. The current measurements do not justify a language or runtime replacement. The historical thermal stop remains a qualification blocker. No hardware, external program or repository experiment was run for this review.

## Reading order and evidence labels

| Document | Question answered |
|---|---|
| [Agent knowledge](AGENT_KNOWLEDGE.md) | How do the upstream roles, skills, debug and verification routines divide work? |
| [Intel architecture](INTEL_ARCHITECTURE.md) | Where do compilation, allocation, submission and synchronization happen? |
| [Experiments and benchmarks](EXPERIMENTS_AND_BENCHMARKS.md) | Which tests exist, which numbers were published and what did this machine measure? |
| [NeuroBridge gap analysis](NEUROBRIDGE_GAP_ANALYSIS.md) | Which work is already optimized and where is the next measurable cost? |
| [Feasibility](FEASIBILITY.md) | Which Windows, Rust, Level Zero and sharing paths have support or blockers? |
| [Proposed roadmap](PROPOSED_ROADMAP.md) | What should be tested first, what would count as a win and when should work stop? |
| [References and versions](references.md) | How can a reader locate exact local sources, API declarations and result records? |

**Documented** means a guide or header describes a contract. **Source** means the inspected revision contains a mechanism. **Test supplied** means an upstream case encodes expected behavior with no observed run here. **Published** means Intel bundled a number or described a measured case. **Measured locally** refers only to historical NeuroBridge records. **Derived** denotes arithmetic on those records or shapes. **Hypothesis** requires a future control. **Unsupported** is scoped to a rejected configuration or explicit restriction. Missing evidence remains **unverified**.

## Coverage ledger

The review started from recursive file names, archive tables of contents and package metadata, then narrowed to relevant declarations, implementations, tests, documentation and results. This ledger records coverage by group. The linked chapters give exact paths, functions and line ranges for detailed reads. An inventory count never signifies that every line was read.

### O — OpenVINO master

The ZIP has 22,159 entries and 20,341 non-directory paths, including a symlink. Names and sizes matched the unpacked tree after normalizing the skill directory rename. The case-insensitive inventory found 451 Markdown files, 555 RST files, 105 README.md, 25 SKILL.md, 238 CMakeLists.txt, zero AGENTS.md and zero CLAUDE.md. There are 17,276 files under `src/`, 1,087 under `tests/`, 1,018 under `docs/`, 399 under `.github/`, 167 under `tools/`, 151 under `samples/` and 120 under `cmake/`.

| Group | Examined in detail or sampled | Main finding and limit |
|---|---|---|
| Agent and governance | All 15 primary skill descriptions, routing and selected procedure sections, 13 prototype role files and 10 prototype skill names, detailed NPU, verification, operator and GPU orchestration, Copilot, LTO checklist, AI policy, workflow check and ci-doctor inventory | Two separate systems, broken original alias after rename. Of 102 workflow files, generated jobs and unrelated platform builds were indexed only. See [agent review](AGENT_KNOWLEDGE.md). |
| Release and configuration | Root README and CMake entry points, `.gitmodules`, version header, `docs/RELEASE.MD`, `docs/articles_en/about-openvino/release-notes-openvino.rst`, D device guides, plugin READMEs, developer CMake flags and packaging changelogs | Snapshot version differs from W. Debian and RPM changelogs under `cmake/developer_package/packaging/` include 2022.3 packaging history. They cannot establish current driver compatibility. |
| Runtime and C interface | `src/inference/` (188 files), `src/bindings/c/` (63). Detailed Core, async state, remote context, property marshalling and public tensor declarations | A supported request API can still have device-specific restrictions. Compare [W headers](references.md) before targeting a feature. |
| NPU | N (907 files, 332 under tests). Detailed inference-request and runtime-requirements docs, plugin, compiler adapters, serializer, graph wrappers, initialization, memory, queue and pipeline paths | Compiler selection has a 3720 exception. Compatible memory can be reused. Cancellation is explicitly unsupported in O. See [execution trace](INTEL_ARCHITECTURE.md). |
| GPU | G (3,579 files, 832 under tests). Device query, OCL and ZE engines, remote contexts, kernel selector, reorder kernel, dual dispatch, ZE/OCL interop, memory formats, synchronization, debug utilities, record/replay and optimization passes | A GPU compute backend is distinct from a cross-device memory protocol. `G/docs/gpu_plugin_driver_troubleshooting.md` 25–50 separates device discovery, runtime presence and access. Linux ICD guidance cannot fix a Windows handle import. |
| Kernels and performance | Nine chapters of `G/docs/ocl_perf_guide/` mapped by topic. Selected measured cases and methodology read closely. Dynamic preallocation and GPU unit-test guides sampled. | Evidence distinguishes device measurements from estimates. Detailed inline assembly and attention-specific tuning are outside the pixel workload. |
| Benchmarks, examples, tests | C++ and Python benchmark tools, sync and throughput sample READMEs, hello_remote_tensor, NPU compile tool, single-image test and Protopipe, memory and stress suites, graph ABI, pools, blob, DX11/12 and DMA-BUF cases | [Experiment inventory](EXPERIMENTS_AND_BENCHMARKS.md) separates runnable designs from results. Protopipe README 263–266 and `N/tools/protopipe/src/parser/config.cpp` 763–765 provide frame-interval and target-latency controls, including dropping the next late iteration. |
| Published data | `docs/sphinx_setup/_static/benchmarks_files/` graph configuration, three JSON dataset structures, four LLM CSV names and selected CSV headers, all 469 OV rows filtered by device/model | 155H comparison rows exist. No 125H ESPCN match. OVMS, LLM and attention results cannot qualify the local live path. |

**Maintenance signals, not confirmed defects in W.** O `N/src/backend/src/zero_dynamic_infer_request.cpp` 205, 216 flags output growth and batching. `zero_dynamic_pipeline.cpp` 371 flags a batch check. Static shape qualification avoids depending on that behavior. `G/src/runtime/ze/ze_device.cpp` 251–258 marks capability retrieval incomplete and assigns several flags directly. `G/src/plugin/hsm_reader_handler.cpp` 166 postpones Windows prefetch pending compile-time evidence. These comments justify capability checks and controlled comparisons, without predicting failure.

### Z — Level Zero Windows SDK 1.37.0

All 18 ZIP files matched their unpacked bytes. Header names below are under `include/level_zero/`.

| Group | Inspection and outcome |
|---|---|
| Core and dispatch | `ze_api.h`, `ze_ddi.h`, `ze_ddi_common.h`, `zer_api.h`, `zer_ddi.h`. Read core version, initialization, properties, allocation, list, copy and synchronization declarations. Reviewed dispatch table entry `zeGetDriverProcAddrTable` and helper `zerGetDefaultContext`. |
| Tools and management | `zet_api.h`, `zet_ddi.h`, `zes_api.h`, `zes_ddi.h`. Sampled metric streaming, temperature and energy signatures. DDI inventories do not establish device support. |
| Loader and tracing | `loader/ze_loader.h`, `layers/zel_tracing_api.h`, `zel_tracing_ddi.h` and `zel_tracing_register_cb.h` in the same layers directory. Reviewed version query and `zelTracerCreate` declaration. No tracing enabled. |
| Libraries | `lib/ze_loader.lib`, `ze_tracing_layer.lib`, `ze_validation_layer.lib` have archive magic and matching DLL name strings. Read both pkg-config descriptors. No DLL, NPU graph header, example, test or standalone release guide in this package. |

### L — Intel Linux NPU Driver 1.39.1

The Ubuntu 26.04 amd64 tarball contains one directory and eight files. Each of three packages and one debug package has an adjacent `.asc`. Inspected inner package metadata and payload directory tables without installing, extracting to disk or running maintainer scripts.

| Package | Detailed evidence | Boundary |
|---|---|---|
| `intel-driver-compiler-npu` | Control describes OpenVINO IR via Level Zero Graph Extension. Includes `libopenvino_intel_npu_compiler.so` and `libopenvino_intel_npu_compiler_loader.so` under `usr/lib/x86_64-linux-gnu/`. Loader contains `vclCompilerCreate`. Dependencies include libc6 ≥ 2.43, libstdc++6 ≥ 14 and TBB. | Compiler distribution, no Windows import library or source. |
| `intel-level-zero-npu` | Same library directory, `libze_intel_npu.so` → `.so.1` → `.so.1.39.1`. ELF strings include `ZE_extension_graph`, `ZE_extension_command_queue_npu` and `ZE_extension_external_memmap_sysmem`. Control includes libc6 ≥ 2.38 and libstdc++6 ≥ 14. | Printable names are clues. They establish neither callable ABI nor Windows support. |
| `intel-level-zero-npu-dbgsym` | Matching driver dependency and a build-ID debug object under `usr/lib/debug/.build-id/fd/`. | No disassembly, symbol execution or inference. |
| `intel-fw-npu` | `lib/firmware/updates/intel/vpu/` contains 37xx, 40xx, 50xx and 60xx v1 firmware and three aliases. `mtl_vpu_v0.0.bin` resolves through the 37xx alias. Control references IVPU. | Inventory only. No firmware load, modification or Windows substitution. |

### B — NeuroBridge

Reviewed the existing experiment map and [documentation](../docs/ARCHITECTURE.md). Sampled hardware probe, CNN builder, export, native validation and telemetry entry points. Read matched dispatch, interop, image, async, capture, live, presenter, thermal and independent reference paths in detail. Inspected the historical result index, selected raw JSON and the linked audit and gaming decisions. There were 304 tracked JSON paths below `results/` at B. Local untracked preflight records were kept outside the commit. No baseline file was edited.

## Deliberate exclusions and open questions

Unrelated model frontends, LLM-only graph passes, other accelerators, generated workflow bodies, language translations and third-party source were inventoried or sampled only where relevant. Binary fixtures, model weights, videos and firmware were not executed or decoded for new measurements. No archive content was committed. No tests, hardware probes, benchmark tools or downloaded automation were launched.

The decisive unknowns are actual W buffer residency and compiler selection, Windows graph-extension ABI, same-heap visibility and hidden copies, CPU cost of callbacks, sustained package power and present-day thermal readiness. The [roadmap](PROPOSED_ROADMAP.md) defines future controls. None of those checks is implicit authorization to run them.
