# NeuroBridge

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

Timestamped JSON files in [results/](results/) are tracked in Git for external review.

## Continuous selected-window preview

Rebuild both native targets before using the updated Python launcher.
See [continuous operation](docs/USAGE.md#continuous-operation) and the
[manual Elden Ring protocol](docs/GAMING_TESTS.md). **Gaming qualification
failed.** Thermal monitoring worked again, but the [controlled matrix](docs/BENCHMARKS.md#continuous-validation)
stopped at 97.05 C during the 30-second 960x540 depth-2 case. Defer gaming trials.
