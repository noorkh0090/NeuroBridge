# Engineering decisions for NeuroBridge

Use only the steps within the assignment. A review can end with a falsifiable hypothesis.
No skill authorizes implementation, device work, publication or a change to safety policy.

## Experiment sequence

1. Trace the existing path and locate the matching raw result through [benchmarks](BENCHMARKS.md). Record the revision and user-visible outcome.
2. Search by symbol in the [Intel source map](../research/references.md). Read only the relevant declaration, implementation and test. If the local package is absent, record the gap. Keep documented support, test intent and observed behavior distinct.
3. Identify a measured bottleneck or correctness failure. Specify the interval, denominator and evidence that could disprove the proposed cause.
4. Select the simplest viable remedy. Compare quality, tail latency, useful throughput, energy, memory, recovery and maintenance against keeping the current path.
5. Freeze the independent baseline, fixture, model hash, expected outputs and acceptance rule before changing code.
6. Implement one authorized change with a reproducible control. Record build options and any new ownership boundary.
7. Verify output and lifecycle independently. Include a failing control, interrupted work and delayed consumers where applicable. Retain requests and backing allocations while device access remains possible.
8. When permitted and safe, compare paired runs under matched conditions. Include setup separately, warm up, use identical monotonic windows and account for drain. Preserve raw timestamped records.
9. Accept a repeatable improvement beyond observed variation only when required quality, reliability and resource constraints hold. Reject regressions. Keep the baseline when evidence is inconclusive.
10. Document commands, versions, sample counts, actual results, failed or skipped checks, limitations and the resulting decision. Preserve earlier measurements.

## Experiment gates

Temperature is passive in every application path from 80F. Interactive gameplay
does not need sampling. Timed qualification and research can record optional
Windows ACPI zone names, CPU sensors, throttling and coverage. Missing sensors
remain unknown. Affected labels (including the historical 95 ?C indicator)
provide context for comparisons. They never control startup, pacing,
termination, cooldowns or correctness. Do not infer CPU temperature from ACPI
or throttling from temperature alone. Historical instructions reflect older runs.

Keep experiments bounded. Stop on cancellation, device loss, execution failure
or timeout. Preserve synchronization, observation drains, safe request retirement
and OS, firmware, processor and driver protections. Keep interrupted evidence.
Do not automatically retry failures.

## Choose one starting skill

| Question | Repository skill |
|---|---|
| Which interface is supported on this machine? | [neurobridge-architecture](../.agents/skills/neurobridge-architecture/SKILL.md) |
| Where does frame time go? | [neurobridge-profile](../.agents/skills/neurobridge-profile/SKILL.md) |
| When can a shared slot be reused? | [neurobridge-interop](../.agents/skills/neurobridge-interop/SKILL.md) |
| Would the reference catch a bad frame? | [neurobridge-verify](../.agents/skills/neurobridge-verify/SKILL.md) |
| Which change caused a failure? | [neurobridge-review](../.agents/skills/neurobridge-review/SKILL.md) |
| Are two trials comparable? | [neurobridge-benchmark](../.agents/skills/neurobridge-benchmark/SKILL.md) |

Follow the [Codex repository skill convention](https://learn.chatgpt.com/docs/build-skills).
For example, request `$neurobridge-benchmark` to compare archived runs without launching them.
Static validation covers layout and metadata. Actual selection requires observation in a session that discovers the skills.

## Attribution

These original checklists draw on Intel and OpenVINO contributors' engineering methods
from the Apache-2.0 OpenVINO source tree, snapshot O in the source map.
The [agent study](../research/AGENT_KNOWLEDGE.md) locates the role handoffs, API review,
debugging and kernel verification guides. The [runtime study](../research/INTEL_ARCHITECTURE.md)
locates allocation and synchronization evidence. No upstream files or automation are bundled.
