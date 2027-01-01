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

In the legacy prototype, native C++ captures a selected window. Python prepares its luminance channel for a pretrained 2× ESPCN model in OpenVINO, checks NPU execution and restores color. A second C++ process presents the result. [Follow a frame through the queues](docs/ARCHITECTURE.md#live-capture-to-espcn-bridge).

The [research snapshot](https://github.com/noorkh0090/NeuroBridge/tree/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196) explores GPU-resident processing, shared Direct3D 12 resources and smaller learned filters. This branch also includes the experimental launcher and research suites through Phase 61.

## What we measured

Each row compares two configurations within one experiment. Timing boundaries differ across rows.

| Experiment | Observed trade-off |
|---|---|
| [Concurrent inference](results/parallel_benchmark_20261211T091601.716253Z_c2131e3f.json) | NPU throughput fell from **5,631.8 to 3,869.1 requests/s** (−31.3%) when the GPU ran the synthetic network alongside it. |
| [Shared memory](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/research/PHASE_55_SHARED_MEMORY.md) | Mean GPU → NPU → GPU round trip fell from **6.059 ms staged to 3.610 ms shared** for a 5.53 MB FP16 payload. At 8 KiB the gap was only 0.002 ms. |
| [Frame pacing](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/docs/BENCHMARKS.md#phase-51-tail-latency) | At a 30/s cap, moving from one request to two with early demand raised preview submissions from **20.9 to 29.2/s**. The cost was higher p95 frame age, up from 32.21 to 44.37 ms. |
| [Compact guidance](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/research/PHASE_61_COMPACT_GUIDANCE.md) | With identical learned coefficients under GPU load, source-to-preview time averaged **11.21 ms on GPU and 12.71 ms on NPU**. |

**Game observation.** Two 30-second sessions reported as [Silksong](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/research/REAL_GAME_PERFORMANCE_AUDIT.md) captured about 59 frames/s but submitted **38.47** and **23.90** previews/s. The records omit window identity and lack a matched native baseline. The experiment could not establish a gaming speedup.

<details>
<summary>Timing boundaries, sample sizes and caveats</summary>

- The first row uses a synthetic 224 × 224 CNN, four requests per device and 10-second windows. [Both recorded runs](docs/BENCHMARKS.md#parallel-gpu-and-npu-comparison) show contention.
- The shared-memory test alternated two short pairs of deterministic arithmetic chains at depth one. It verified output bytes. Physical zero-copy remains unconfirmed.
- The overlap result comes from a single controlled comparison. Useful submissions count successful in-window DXGI Present returns. Age runs from capture dequeue to Present return and includes drain samples. Neither metric measures game FPS or physical display latency.
- Compact guidance used two short blocks per mode with a 60 Hz source under GPU pressure. Mean time spans source Present entry to preview Present return for matching frames. GPU delivered 280/285, NPU 281/287. The wider campaign stopped before completion.

</details>

## Current direction

In one [interrupted diagnostic sweep](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/research/PHASE64_TECHNOLOGY_AUDIT.md#where-time-went), 57 successful GPU Sharp frames averaged 133.24 ms from source submission to preview return. **104.50 ms elapsed before the capture callback.** That interval includes upstream work. Its cause is still open.

![Proposed design. A GPU spatial path can complete independently. Optional NPU guidance must match the frame and arrive on time.](docs/assets/proposed.svg)

1. **Locate the delay.** Compare native rendering, capture alone and GPU preview with controlled presentation queue depths.
2. **Test optional guidance.** Keep a GPU result available and discard late neural advice. Require better pacing, quality or energy per useful frame against the strongest GPU control.
3. **Measure work removed.** Study variable rate shading in an owned renderer. Applying it inside arbitrary games would require access beyond external window capture.

[Architecture alternatives](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/research/ARCHITECTURE_REASSESSMENT.md) · [Experiment plan](https://github.com/noorkh0090/NeuroBridge/blob/5fe7beaa3f80c66be929b0db9e79f2e8bc6ce196/research/NEXT_EXPERIMENTS.md)

## Quick start

The recorded system ran Windows 11 on an Intel Core Ultra 5 125H with integrated Arc graphics, Intel AI Boost and 16 GB dual-channel DDR5. Compatibility on other systems is unverified.

From the repository root in PowerShell, check an existing Python environment. The recorded versions were Python 3.14.7 and OpenVINO 2026.5.1.

```powershell
python --version
python -m pip show openvino numpy
python -c "import openvino as ov; print(ov.Core().available_devices)"
```

Look for GPU and NPU entries. Device discovery alone cannot confirm inference. For a first execution, follow the [hardware probe guide](docs/USAGE.md#run-the-experiments).

<details>
<summary>Build and run the selected-window prototype with ESPCN</summary>

Use the [native build instructions](docs/USAGE.md#run-native-capture-on-the-built-in-test-window) and [presenter setup](docs/USAGE.md#present-the-controlled-live-espcn-output). Rebuild both Release targets before using [selected-window capture](docs/USAGE.md#upscale-a-selected-window) or [continuous operation](docs/USAGE.md#continuous-operation).

This checkout requires HWiNFO sensor sharing and valid ACPI readings for live operation. Its [720p qualification attempt](docs/BENCHMARKS.md#720p-at-30-fps-and-depth-1) stopped before capture. Follow the [qualification procedure](docs/USAGE.md#practical-qualification) on a controlled source before considering a game trial.

</details>

## Experimental launcher

**Windows launcher** — run `nb` in the activated project environment or
`.\nb.cmd` from the repository root. Start with `nb check` and `nb list`.
See [setup and shortcuts](docs/USAGE.md#terminal-launcher) and the
[qualification checklist](docs/GAMING_TESTS.md#first-manual-trial) before capture.

NeuroBridge targets better game frame times, responsiveness and energy efficiency.
The launcher compares native bypass with a GPU spatial reference capped at the
monitor or 1080p. Experimental NPU Detail enhances the original 720p frame
before GPU scaling. After controlled qualification, use [nb benchmark](docs/USAGE.md#external-game-mode)
to compare both paths. Hardware utilization alone is not a benefit. Full-input
2x ESPCN remains a legacy experiment. See the [recovered sessions](docs/BENCHMARKS.md#silksong-recovery).
Choose **3 Balanced Q1** or **4 Performance Q2** for Detail. Run
`nb benchmark --performance` for the [controlled seven-case comparison](docs/USAGE.md#performance-matrix).
The previous Q2 recorded 29.2 useful submissions/s at cap 30 in one
controlled trial. The new freshness policy and higher rates await measurement.

- [Usage](docs/USAGE.md) covers environment checks, commands, options, and troubleshooting.
- [Architecture](docs/ARCHITECTURE.md) explains the CNN, inference queues, and timing.
- [Benchmarks](docs/BENCHMARKS.md) describes the methodology and links to measured results.
- [Engineering audit](docs/CODE_AUDIT.md) records confirmed defects, regressions, and open issues.

Start with the [selected-window usage instructions](docs/USAGE.md#upscale-a-selected-window).
Controlled results do not establish a benefit in games.
See the [first manual trial checklist](docs/GAMING_TESTS.md#first-manual-trial) before use.

Timestamped JSON files in [results/](results/) are tracked in Git for external review.

## Continuous selected-window preview

Rebuild both native targets before using the updated Python launcher.
See [continuous operation](docs/USAGE.md#continuous-operation) and the
[manual Silksong protocol](docs/GAMING_TESTS.md). Live NPU runs require
[valid ACPI watchdog readings](docs/USAGE.md#practical-qualification). HWiNFO is optional.
The [optimization audit and regression procedure](research/OPTIMIZATION_SUMMARY.md)
keeps RGB24, application-owned tensors and fixed scheduling as controls.
**Historical qualification hold.** The [720p check at 30 FPS and depth 1](docs/BENCHMARKS.md#720p-at-30-fps-and-depth-1)
stopped before capture with 101 C Core Max and active throttling.

## Collaborate

Start with the [documentation and research index](docs/README.md). Reproductions, timing audits and image-quality reviews are especially useful. Include the revision, hardware, driver versions, workload, comparison baseline and measurement boundaries. Share sanitized results and keep private window content out of reports.

[MIT license](LICENSE) · [Static banner](docs/assets/neurobridge-banner.png)
