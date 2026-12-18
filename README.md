# NeuroBridge

**Windows launcher** — run `nb` in the activated project environment or
`.\nb.cmd` from the repository root. Start with `nb check` and `nb list`.
See [setup and shortcuts](docs/USAGE.md#terminal-launcher) and the
[qualification checklist](docs/GAMING_TESTS.md#first-manual-trial) before capture.

NeuroBridge measures standalone and concurrent Intel GPU and NPU inference
with synthetic OpenVINO workloads. The project uses these experiments to study
hardware behavior. The Windows ESPCN prototype captures an explicitly
selected window, upscales it on the Intel NPU, and presents the result
in a separate Direct3D window.

- [Usage](docs/USAGE.md) covers environment checks, commands, options, and troubleshooting.
- [Architecture](docs/ARCHITECTURE.md) explains the CNN, inference queues, and timing.
- [Benchmarks](docs/BENCHMARKS.md) describes the methodology and links to measured results.
- [Engineering audit](docs/CODE_AUDIT.md) records confirmed defects, regressions, and open issues.

Start with the [selected-window usage instructions](docs/USAGE.md#upscale-a-selected-window).
The [external game launcher](docs/USAGE.md#external-game-mode) has passed offline checks only.
See the [first manual trial checklist](docs/GAMING_TESTS.md#first-manual-trial) before use.

Timestamped JSON files in [results/](results/) are tracked in Git for external review.

## Continuous selected-window preview

Rebuild both native targets before using the updated Python launcher.
See [continuous operation](docs/USAGE.md#continuous-operation) and the
[manual Elden Ring protocol](docs/GAMING_TESTS.md). Live NPU runs require
[valid ACPI watchdog readings](docs/USAGE.md#practical-qualification). HWiNFO is optional.
The [optimization audit and regression procedure](research/OPTIMIZATION_SUMMARY.md)
keeps RGB24, application-owned tensors and fixed scheduling as controls.
**Defer gaming trials.** The [720p check at 30 FPS and depth 1](docs/BENCHMARKS.md#720p-at-30-fps-and-depth-1)
stopped before capture with 101 C Core Max and active throttling.
