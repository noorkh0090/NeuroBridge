# NeuroBridge documentation

[Project overview](../README.md) · [Usage](USAGE.md) · [Architecture](ARCHITECTURE.md) · [Benchmarks](BENCHMARKS.md) · [Tracked results](../results/)

## Start here

| I want to… | Read first | Then inspect |
|---|---|---|
| Understand the prototype | [Window capture](ARCHITECTURE.md#native-windows-test-window-capture) | [NPU bridge](ARCHITECTURE.md#live-capture-to-espcn-bridge) and [presentation](ARCHITECTURE.md#native-presentation-of-live-espcn-output) |
| Develop locally | [Environment and commands](USAGE.md) | [Python experiments](../experiments/), [native C++](../experiments/native/cpp/) and [engineering audit](CODE_AUDIT.md) |
| Reproduce a result | [Timing methodology](BENCHMARKS.md#measurement-methodology) | [Parallel comparison](BENCHMARKS.md#parallel-gpu-and-npu-comparison) and [external prototype](BENCHMARKS.md#selected-external-window-prototype) |
| Review readiness | [Qualification procedure](USAGE.md#practical-qualification) | [Preflight stop](BENCHMARKS.md#practical-720p-preflight) and [manual test plan](GAMING_TESTS.md) |
| Collaborate on research | [Technology audit](../research/PHASE64_TECHNOLOGY_AUDIT.md) | [Reference registry](../research/EXTERNAL_REFERENCES.md) and [next experiments](../research/NEXT_EXPERIMENTS.md) |

## Current research

See the [research index](../research/RESEARCH_INDEX.md) and [test handoff](../research/TEST_HANDOFF.md). Start with [preview visibility and FSR 1](../research/PHASE78A_EXTERNAL.md), the [end-to-end comparison](../research/PHASE77_END_TO_END.md) and [timing boundaries](../research/LATENCY_BOUNDARIES.md). The original public diagram describes the ESPCN baseline.

- **Real windows.** [Silksong audit](../research/REAL_GAME_PERFORMANCE_AUDIT.md) and [sanitized numerical record](../results/native_runtime/game_audit_20261220T122058.351468Z.json). Compare captures, readbacks and submissions separately.
- **Device cooperation.** [Shared-memory execution](../research/PHASE_55_SHARED_MEMORY.md) and [GPU-resident reconstruction](../research/PHASE_56_GPU_RESIDENT_PIPELINE.md). Check the payload, ownership and completion boundaries.
- **Latency.** [Runtime instrumentation](../research/PHASE_63_GAMING_RUNTIME.md) and [timing reduction](../research/PHASE64_TECHNOLOGY_AUDIT.md#where-time-went). The diagnostic mode changes the workload.

<details>
<summary>Research history by engineering question</summary>

| Topic | Reports |
|---|---|
| Which optimizations survived review? | [Optimization summary](../research/OPTIMIZATION_SUMMARY.md) · [Frame age and queue depth](../docs/BENCHMARKS.md#phase-51-tail-latency) |
| Can the pipeline remove rendering work? | [53 · Architecture](../research/PHASE_53_ARCHITECTURE_REVIEW.md) · [54 · Rendering savings](../research/PHASE_54_RENDER_SAVINGS.md) |
| Where does neural processing compete with rendering? | [57 · Neural workloads](../research/PHASE_57_NEURAL_WORKLOAD.md) · [58 · External contention](../research/PHASE_58_EXTERNAL_GPU_CONTENTION.md) |
| Where are frames lost? | [59 · Delivery](../research/PHASE_59_FRAME_DELIVERY.md) · [60 · Cost isolation](../research/PHASE_60_BOTTLENECK_ISOLATION.md) |
| Can a smaller model help? | [61 · Compact guidance](../research/PHASE_61_COMPACT_GUIDANCE.md) · [62 · Neural models](../research/PHASE_62_NEURAL_MODELS.md) |
| What should change next? | [Architecture reassessment](../research/ARCHITECTURE_REASSESSMENT.md) · [Decision experiments](../research/NEXT_EXPERIMENTS.md) |

</details>

## Reproduce the artwork

Run `python tools/branding/generate_banner.py` from the repository root with Python 3.14 and Pillow 13. The [generator](../tools/branding/generate_banner.py) draws its own bitmap type, chips, circuitry and landscape. Pillow is only needed to regenerate these assets.

[Animated banner](assets/neurobridge-banner.gif) · [Static banner](assets/neurobridge-banner.png) · [Social preview](assets/neurobridge-social-preview.png) · [Prototype](assets/pipeline.svg) · [Proposal](assets/proposed.svg)
