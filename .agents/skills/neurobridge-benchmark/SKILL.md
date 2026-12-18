---
name: neurobridge-benchmark
description: Design matched NeuroBridge experiments or interpret recorded throughput, latency, energy and drop statistics.
---

# Evidence

Choose the primary outcome, denominator, control, allowed variation and failure criteria. Inspect [historical methods](../../../research/EXPERIMENTS_AND_BENCHMARKS.md) and raw per-run records.

# Workflow

Match inputs, device, hint, depth, pacing, build and timings. Separate setup, warm-up, common monotonic window and drain. Alternate paired runs when safe. Count in-window completions separately from submissions, drops and drain. Keep session rates distinct from rolling distributions.

# Validation and stops

Report sample counts, mean, p50, p95, p99 and variation where available. Label per-run versus pooled percentiles. Check clock validity and power sample coverage before deriving energy per useful frame. Exclude aborted trials from completed comparisons and retain stop evidence. Never infer displayed FPS from Present.

Keep HWiNFO optional and preserve emergency stops and requested pacing. Report matched measurements with throttling and coverage labels. Missing optional sensors and ordinary throttling do not invalidate results. Check current emergencies independently of prior stops.

Apply the [experiment gates](../../../docs/ENGINEERING_WORKFLOW.md) before any workload.
