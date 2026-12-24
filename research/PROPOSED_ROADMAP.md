# Proposed experiments, pending approval

## Effect replacement decision

First qualify the [Phase 68](PHASE68_NEURAL_OFFLOADING.md) probes in a new authorized
session under the existing emergency policy. Check the cheapest acceptable ASSAO
preset before budgeting inference. A possible Phase 69 experiment is one early
depth encoder with separate AO and defocus guidance heads. Start with GPU-only
fusion and an independent late-result fallback. Require correct depth edges,
stable adjacent frames and at least 1 ms lower full-frame p95 than the best
matched GPU path after synchronization. Require a portable renderer contract
before considering deployment. No training or game integration is approved here.

## Earlier runtime plan

Follow the [audit and prioritized qualification order](OPTIMIZATION_SUMMARY.md).
The tensor ownership comparison below is implemented and awaiting hardware
evidence. Start live qualification with the unchanged control.

## Conditions for any future run

This report grants no execution approval. The [recorded safety stop](EXPERIMENTS_AND_BENCHMARKS.md) remains a blocker to automatic testing. Follow the existing [qualification procedure](../docs/USAGE.md#practical-qualification), [manual test status](../docs/GAMING_TESTS.md) and [shared safety policy](../docs/ARCHITECTURE.md#live-cpu-monitoring).

- Follow the [current emergency policy](../docs/ENGINEERING_WORKFLOW.md#experiment-gates). Keep 25 seconds between cases and report measured results with coverage and throttling labels.
- Keep CPU core average for analysis and preserve hottest-core, package and ACPI emergency checks. Record throttling as context. Missing optional RPM stays unavailable. Stop admission on errors and keep allocations alive through terminal confirmation. No change to cooling, system power or device settings is part of this plan.
- Start with a small controlled 640×360 source and 1280×720 result. No games. Longer qualification would require safe completion of the existing 10, 30 and 60 second progression. 1080p is a separate decision.

## Isolated tensor comparison

1. Freeze the ESPCN SHA-256, input sequence, static layout, NPU-only execution, latency hint, Q1, warm-up, cap and timing boundaries. Record W build, driver and resolved compiler if queryable. Hold the same compiled model for both ownership variants where practical and report per-variant request setup separately.
2. Control A0 uses `07_async_upscaling.allocate` semantics. In A1 get both tensors from a **fresh** request and retain the owning request, tensor objects and views for the slot lifetime. Confirm input writability, output readability, type, shape, byte strides, contiguity and non-aliasing across slots. If inaccessible, record the limitation and retain A0. No raw pointer workaround.
3. Compare known changing frames against the separate blocking reference in `validate_external_window.py` 99–118. Check finite luma, exact reconstructed BGR, dimensions, ID ordering, tail pixels, empty and stalled consumer cases and no premature buffer reuse. Verify that a deliberately mismatched frame is detected. Reject changed outputs.
4. Subject to safety, alternate matched short A0/A1 trials. Separate setup, first inference and drain. Include input filling, submission overhead, submission → callback, callback → retirement, postprocessing and ready latency. Report counts, mean, p50/p95/p99, working set, CPU and available device and power samples. Compare unpaced processing separately from live cap-30 submission and skips.
5. Advance only for a repeatable benefit beyond run variation in useful latency, CPU, memory or energy without correctness, thermal or pacing regressions. If results are ambiguous, retain the simpler control. If a change matters, isolate input-only and output-only effects. A rate capped at 30 can hide reduced work.

## Priority after the first decision

Rank outcomes by useful frame age, fidelity, energy, reliability and maintenance cost.
Use the [engineering workflow](../docs/ENGINEERING_WORKFLOW.md) to reassess the order
after each result. The feasibility IDs identify options. No migration is required.

IDs refer to the [feasibility matrix](FEASIBILITY.md). Value ranks the information or likely application benefit. Difficulty ranks the scope of a controlled experiment. No gains are assumed.

| Order | Direction | Expected value / difficulty | Evidence and decision rule |
|---|---|---|---|
| 1 | A. Request-owned tensors | High / low | O allocation and shadow paths, W accessors, B5 longest interval. Follow the protocol above. |
| 2 | B. Skip obsolete capture work, then test BGR mapping separately | High / medium | B5 dropped frames and measured Map and packing time. Keep only if useful submissions and freshness hold while host work falls. Intel Protopipe's target-latency policy is a comparison point, distinct from latest-frame replacement. |
| 3 | C. CPU color traffic | High / medium | B4 and B5 measured full-resolution cost. Compare Release builds against the current LUT path. Reject any quality drift or single-stage gain lost end to end. |
| 4 | D. Context-owned host tensors or CPU VA | Conditional / medium | B2 shared input and O alignment restrictions. Advance if A suggests copy cost or cannot expose a usable view. Include output extraction. |
| 5 | E. Cross-adapter D3D12 heap | High information / high | Intel's two tests differ from B2. Start with an isolated changing-pattern test. Stop at the first unsupported import or unprovable synchronization contract. |
| 6 | F. GPU color conversion | Conditional / high | B1 shows contention. Advance only with an identified residency advantage, and compare against C with waits and upload included. |
| 7 | I. OpenVINO compiled cache | Startup only / low to medium | Prioritize sooner only if cold launch is a measured user problem. Verify cache invalidation and output. |
| 8 | G/H. Reduce measured callback or IPC overhead | Conditional / medium to high | B1 gives little support for a rewrite. Compare one boundary in the existing host first. Consider another language only for an identified cost or ownership problem. Verify ABI and shutdown. |
| 9 | J. Reduce graph dispatch overhead | Low current value / very high | Establish avoidable plugin cost first. Direct execution also needs matching extension headers and a validated Windows graph artifact. |
| 10 | K. Temporal interpolation | Separate objective / very high | Evaluate only after a safe spatial baseline and separate approval. Establish temporal quality and latency tests before choosing a model. |

Keep raw samples and versions with any future conclusions. State which frames entered each denominator, preserve failed trials, and distinguish API return, GPU completion and physical display. No change to architecture or gaming readiness is authorized by this ranking.
