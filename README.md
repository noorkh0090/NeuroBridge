# NeuroBridge

**Manual GPU trial** — run `.\nb.cmd gaming` from the repository root. Select a
window, then 1 Native, 2 DXGI stretch or 3 GPU Sharp. Use T for ten seconds or
Enter for continuous play. Exit with Ctrl+Alt+F10. [Phase 77 results and trial guide](research/PHASE77_END_TO_END.md).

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
**Defer gaming trials.** The [720p check at 30 FPS and depth 1](docs/BENCHMARKS.md#720p-at-30-fps-and-depth-1)
stopped before capture with 101 C Core Max and active throttling.
