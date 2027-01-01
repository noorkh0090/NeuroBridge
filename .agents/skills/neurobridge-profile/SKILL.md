---
name: neurobridge-profile
description: Localize a NeuroBridge latency, throughput, memory or power bottleneck and evaluate one optimization.
---

# Evidence

Find the slow case, stage distributions, compiler configuration, device, cap and thermal reductions in the [frame trace](../../../research/NEUROBRIDGE_GAP_ANALYSIS.md) and matching JSON.

# Workflow

Follow the same frame ID from dequeue to submission. Separate queue delay, API call, wait and callback timing. Identify overlap and rejected work before ranking costs. Check Release flags and active SIMD path before attributing a gain to code. Isolate one change and include its downstream costs.

# Validation and stops

Require unchanged pixels and ownership plus a repeatable improvement in the chosen user metric. Reject a microbenchmark win that worsens frame age or useful submissions. Stop attribution if intervals or thermal policies differ.

Keep HWiNFO optional and preserve emergency stops and requested pacing. Report matched measurements with throttling and coverage labels. Missing optional sensors and ordinary throttling do not invalidate results. Check current emergencies independently of prior stops.

Apply the [experiment gates](../../../docs/ENGINEERING_WORKFLOW.md) before any workload.
