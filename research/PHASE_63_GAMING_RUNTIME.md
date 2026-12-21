# Phase 63 — Isolating measurement from external play

[Manual instructions](../docs/GAMING_TESTS.md) · [Runtime](experiments/phase63/runtime.cpp) · [Launcher](experiments/phase63/launch.py) · [Comparison](experiments/phase63/bench63.py) · [Partial observations](../results/phase63_20261221T102708.986150Z/)

## What runs

From the root use `.\nb.cmd play`, `.\nb.cmd monitor` or `.\nb.cmd research63`. The first two use a visible HWND and recheck its PID, physical client dimensions and DWM bounds before copying the client region. Output is separate, centered, borderless, topmost, click-through and nonactivating. The source gets a foreground request. The output class is excluded from selection. The launcher stores only the mode under the ignored build directory. No game is started, inspected internally or modified. No benchmark prerequisite. Physical display latency is unavailable.

GPU Sharp supports 1024×576, 1280×720, 1360×768, 1366×768 and 1600×900, bounded by the monitor and 1920×1080 with aspect preservation. Native size bypasses work. Experimental A compact, C multi-task, D residual filter scores and H Hybrid require exactly 720p → 1080p. The [weights](experiments/phase63/weights.json) are A/C/D matrices and the game head from [Phase 62](../results/phase62_20261221T054537.112562Z/raw.json.gz). The launcher serializes only the selected graph into temporary build storage. It runs no training or image fixture. Shared shader and resource helpers are compiled from prior research sources. No ESPCN inference, fallback or game CPU pixel staging. Each neural lane requires one NPU execution device. Same-adapter D3D11→12 shared BGRA textures and GPU-produced FP16 guidance heaps retain the Phase 55–62 ownership constraints. No physical zero-copy claim.

A four-surface WGC pool feeds an event-driven consumer. A queued older surface is released immediately in play. Busy requests keep their own input, output and matching source lane until ordered retirement and GPU consumption. Q1 is the interactive default. Q2 is a research option. The three-buffer flip preview uses nonblocking Present. Busy submissions are discarded. D3D11 copy completion, command allocator reuse and NPU completion remain synchronization boundaries. A slot destructor waits through terminal completion. The callback signals completion only. Device errors, source size change, minimization, closure and hotkey exit terminate processing. A hung plugin without cancellation can delay final drain.

* **Play** specializes the same native loop without marker resources, Map, GPU timestamp queries, per-frame clock traces, diagnostic fences, snapshots, output counters or timed stop. The required watchdog uses coarse ticks and the existing ACPI high/coarse consistency and 95 °C emergency check. Native performance PDH counters, process sampling and optional sensors are compiled out of the active path. No HWiNFO dependency. Resources are allocated at setup. Per-frame COM references are scoped. Driver/runtime allocations were not independently profiled.
* **Monitor** increments only dequeue and successful submission counters. Console reporting every two seconds does not measure game FPS or physical scanout.
* **Research** calls the same DLL. A separate Python observer stops each trial and joins source Present logs after exit. The harness alone runs the historical emergency supervisor and telemetry. The async specialization discards obsolete surfaces before marker work. Accepted frames add a 1,536-byte strip copy before the existing ownership signal. Eight staging entries carry a sequence and trace destination. Retirement checks fence progress and uses DO_NOT_WAIT. Ring exhaustion or unfinished retirement counts as diagnostic loss. No extra wait solely for measurement. The accepted copy can still consume GPU time. Blocking reproduces the old discarded-marker copy, flush and wait inside the new core, with the same decoding ring. This isolates the wait without changing every Phase 62 variable.
* Latest-only compares pending availability without a timestamp cutoff. Research alternatives cap callback residence at 16.67 ms, 80% of smoothed arrival spacing clamped to 8–32 ms, or 33.33 ms minus smoothed service cost clamped to 4–30 ms. These are hypotheses. A short inbox age cannot establish freshness before WGC. A frame already in service may still arrive late.

## Actual evidence

Release on Windows, OpenVINO 2026.5.1. The Phase 62 distributed-light source ran unpaced. The first forward sweep used latest-only Q1. Each 1.4 s cohort starts after 250 ms settling with about 120 ms drain. Timing arrays are mean, p50, p95, p99 in ms. Source FPS counts source Present returns. Unique counts distinct source IDs from that cohort reaching successful preview Present through drain. Total spans source Present entry to preview Present return. No reliable external preview scanout evidence was available. The capture worker never receives the source log.

| Path | Source FPS | GPU ms | Unique/source | Total mean / p95 | Submission interval p95 |
|---|---:|---:|---:|---:|---:|
| Native 1080 |20.0|50.73|—|—|—|
| Native 720 |44.3|22.86|—|—|—|
| Sharp blocking |42.1|23.65|56/59|132.71 / 152.62|45.24|
| Sharp async |42.1|23.79|57/59|133.24 / 144.75|33.43|
| Sharp monitor |42.1|23.79|—|—|—|
| Sharp play |40.7|24.15|—|—|—|
| Compact blocking |42.1|23.62|28/59|156.55 / 169.38|82.39|
| Compact async |40.7|24.24|41/57|153.10 / 169.17|49.72|

Sharp monitor submitted 71 of 75 dequeues over the entire session including settling and drain. No per-frame proof for monitor or play. No orphan source was observed. Async dropped no diagnostic records and incurred no discarded-frame marker waits. Blocking spent 11.74 ms per discarded Sharp frame and 11.78 ms per discarded compact frame including host access and synchronization. Compact queue residence fell from 22.64 to 17.21 ms and unique delivery rose from 47.5% to 71.9%. Request through retirement averaged 2.34 ms async. Neither measurement establishes a repeated advantage. Source FPS in Sharp play was lower than native 720. Eliminating discarded-marker work did not resolve the long total delay.

**Interrupted.** During Compact monitor the guard reported a valid ACPI zone at **100.05 °C**. Core temperatures were unavailable. No retry. All rows are partial campaign evidence. No reverse order, remaining models, Q2 or fixed/rate-aware/adaptive comparison completed. No commercial game tested. Raw trace columns are arrival, dequeue, decoded ID, copy completion, request start, retirement, ready, Present return, outcome (1 submitted, 2 busy, 3 superseded, 4 expired), and pending count. Zero timestamp fields mean absent. Uninstrumented rows are absent by design.

**Decision.** Sharp is the best observed delivery control. Offer experimental manual access without claiming readiness or net benefit. Defer trials during an emergency. Next isolate source queue and compositor delay using independent presentation events before tuning neural complexity. A high throughput count cannot offset 130+ ms of software age.

Release rebuilt after adding a guard against accidental play tracing and temporary graph cleanup. No live rerun after the stop. Software tests include actual interrupted-trace accounting, reversal rejection, model layout, mode selection and an ABI check preventing play trace allocation.

```powershell
foreach($n in 63,62,61,60,59,58,57,56,55,54){$file=if ($n -eq 54){'test_suite.py'}else{"test_suite$n.py"}; .venv\Scripts\python.exe -B "research/experiments/phase$n/$file"; if ($LASTEXITCODE){exit 1}}
```
