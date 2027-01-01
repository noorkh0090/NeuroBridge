<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/neurobridge-banner.png">
    <img src="docs/assets/neurobridge-banner.gif" width="100%" alt="NeuroBridge — Two Processors. One Frame. A GPU and an NPU assemble a pixel landscape.">
  </picture>
</p>

<p align="center">
  <img src="docs/assets/stack.svg" width="310" alt="Windows 11 · OpenVINO · Direct3D 11">
</p>

<p align="center">
  <a href="#how-it-works">Pipeline</a> &nbsp;·&nbsp;
  <a href="#what-we-measured">Measurements</a> &nbsp;·&nbsp;
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="docs/README.md">Research index</a> &nbsp;·&nbsp;
  <a href="#collaborate">Collaborate</a>
</p>

**NeuroBridge** is an independent engineering project investigating whether an integrated GPU and a neural processing unit (NPU) can work together to improve real-time graphics on consumer hardware. The goal is to beat an optimized GPU-only path while preserving responsiveness and image quality, without modifying individual game engines.

**Research status** · Both processors can exchange data and process frames. A repeatable gaming advantage over GPU-only rendering remains unproven.

## How it works

A game still renders its own window. An external upscaler can help if rendering at a lower resolution saves more time than capture, reconstruction and presentation consume. On an integrated system, both processors also compete for memory bandwidth and power.

![Implemented main prototype. A D3D11 capture sends RGB through host memory for NPU upscaling and a separate DXGI preview.](docs/assets/pipeline.svg)

The diagram tracks the original [ESPCN bridge](docs/ARCHITECTURE.md#live-capture-to-espcn-bridge). Native C++ captures a selected client area, Python processes luminance on the NPU and a second C++ process presents the restored color image.

The newer [GPU research path](research/PHASE77_END_TO_END.md) keeps captured textures on the GPU. D3D11 signals a shared fence, D3D12 scales the latest client image, and a separate preview presents it. The game remains untouched. The manual GPU trial leaves inference disabled.

## What we measured

Each row compares two configurations within one experiment. Timing boundaries differ across rows.

| Experiment | Observed trade-off |
|---|---|
| [Concurrent inference](results/parallel_benchmark_20261211T091601.716253Z_c2131e3f.json) | NPU throughput fell from **5,631.8 to 3,869.1 requests/s** (−31.3%) when the GPU ran the synthetic network alongside it. |
| [Shared memory](research/PHASE_55_SHARED_MEMORY.md) | Mean GPU → NPU → GPU round trip fell from **6.059 ms staged to 3.610 ms shared** for a 5.53 MB FP16 payload. At 8 KiB the gap was only 0.002 ms. |
| [Frame pacing](docs/BENCHMARKS.md#phase-51-tail-latency) | At a 30/s cap, moving from one request to two with early demand raised preview submissions from **20.9 to 29.2/s**. The cost was higher p95 frame age, up from 32.21 to 44.37 ms. |
| [Compact guidance](research/PHASE_61_COMPACT_GUIDANCE.md) | With identical learned coefficients under GPU load, source-to-preview time averaged **11.21 ms on GPU and 12.71 ms on NPU**. |

**Owned renderer.** [Phase 77](research/PHASE77_END_TO_END.md) recorded 20 positive OS display events/s at native 1080p, 44.17 at native 720p and 35.50 with 720p to 1080p GPU Sharp. Compared with native 720p, Sharp added 117.38 ms of mean event age free-running and 44.45 ms under matched source pacing. Rendering fewer pixels trades detail for speed. [Timing definitions](research/LATENCY_BOUNDARIES.md) distinguish submissions, OS events and physical display.

**Game observation.** Two 30-second sessions reported as [Silksong](research/REAL_GAME_PERFORMANCE_AUDIT.md) captured about 59 frames/s but submitted **38.47** and **23.90** previews/s. The records omit window identity and lack a matched native baseline. The experiment could not establish a gaming speedup.

<details>
<summary>Timing boundaries, sample sizes and caveats</summary>

- The first row uses a synthetic 224 × 224 CNN, four requests per device and 10-second windows. [Both recorded runs](docs/BENCHMARKS.md#parallel-gpu-and-npu-comparison) show contention.
- The shared-memory test alternated two short pairs of deterministic arithmetic chains at depth one. It verified output bytes. Physical zero-copy remains unconfirmed.
- The overlap result comes from a single controlled comparison. Useful submissions count successful in-window DXGI Present returns. Age runs from capture dequeue to Present return and includes drain samples. Neither metric measures game FPS or physical display latency.
- Compact guidance used two short blocks per mode with a 60 Hz source under GPU pressure. Mean time spans source Present entry to preview Present return for matching frames. GPU delivered 280/285, NPU 281/287. The wider campaign stopped before completion.

</details>

## Current direction

[Phase 78A](research/PHASE78A_EXTERNAL.md) found that even a stationary fullscreen preview increased outstanding source work from roughly one frame to three. Changing the preview sync interval improved positive display events but increased mean age. The default stays unchanged. [Phase 78B](research/TEST_HANDOFF.md) integrates AMD EASU and optional RCAS. DirectComposition did not reduce the source queue. Early Elden Ring feedback is subjective. No controlled gaming advantage has been established.

![Proposed design. A GPU spatial path can complete independently. Optional NPU guidance must match the frame and arrive on time.](docs/assets/proposed.svg)

1. **Separate capture from display.** Isolate composition and window coverage under matched load.
2. **Test optional guidance.** Keep a GPU result available and discard late neural advice. Require better pacing, quality or energy per useful frame against the strongest GPU control.
3. **Measure work removed.** [Owned-renderer shading](research/PHASE72_CONTROLLED_VALIDATION.md) can explore savings inaccessible through external capture. Current-frame depth offload missed its deadlines.

[Architecture alternatives](research/ARCHITECTURE_REASSESSMENT.md) · [Experiment plan](research/NEXT_EXPERIMENTS.md)

## Quick start

The recorded system ran Windows 11 on an Intel Core Ultra 5 125H with integrated Arc graphics, Intel AI Boost and 16 GB dual-channel DDR5. Compatibility on other systems is unverified.

From the repository root in PowerShell, use the [Windows setup](docs/USAGE.md#terminal-launcher). Recent research used Python 3.11.9 in `.venv` and OpenVINO 2026.5.1. The original [hardware probe](docs/USAGE.md#run-the-experiments) used Python 3.14.7. Discovery alone cannot verify inference.

```powershell
.\nb.cmd check
.\nb.cmd list
.\nb.cmd gaming
```

**Manual GPU trial (pending fixture checks)**
Pick a window, choose **3 Sharp** or **4 AMD EASU**, then press Enter twice for Low Latency and continuous play. Ctrl+Alt+F10 exits. [Quick start and options](docs/GAMING_TESTS.md#quick-start). No game starts automatically.

<details>
<summary>Build, research modes and safety</summary>

The gaming experiment builds its own Release targets. For the original launcher use `.\nb.cmd build`, then `.\nb.cmd` or `nb` in the [activated environment](docs/USAGE.md#terminal-launcher). [NPU Detail](docs/USAGE.md#external-game-mode) provides Q1 and Q2 modes. The [performance matrix](docs/USAGE.md#performance-matrix) uses a controlled source. Output is limited to the monitor or 1080p. Full-input 2x ESPCN remains a [legacy comparison](docs/USAGE.md#legacy-espcn-research-flags).

Follow the [native build instructions](docs/USAGE.md#run-native-capture-on-the-built-in-test-window) and [presenter setup](docs/USAGE.md#present-the-controlled-live-espcn-output) for [continuous ESPCN](docs/USAGE.md#continuous-operation). Guarded runs require working ACPI readings. HWiNFO is optional. An earlier [720p attempt](docs/BENCHMARKS.md#720p-at-30-fps-and-depth-1) stopped before capture. Follow the [qualification procedure](docs/USAGE.md#practical-qualification). [Sanitized results](results/) are tracked for review.

</details>

## Collaborate

For the proposed alpha, see [integration status](research/BRANCH_INTEGRATION.md#alpha-review). Research snapshots are optional. Start with the [documentation and research index](docs/README.md). Reproductions, timing audits and image-quality reviews are especially useful. Include the revision, hardware, driver versions, workload, comparison baseline and measurement boundaries. Share sanitized results and keep private window content out of reports.

[MIT license](LICENSE) · [Static banner](docs/assets/neurobridge-banner.png)
