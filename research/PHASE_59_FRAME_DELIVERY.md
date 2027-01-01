# Phase 59 — External frame delivery and the contention claim

**Decision.** The 6.4% compute signal from [Phase 58](PHASE_58_EXTERNAL_GPU_CONTENTION.md) did not reproduce. Keep GPU Sharp as the external quality control and native bypass for play. A shorter WGC interval combined with three swap buffers is worth testing further. It delivered 262/270 distinct paints (97.04%), below the 98% target. No adaptive device switch or production change.

## Reproduction and data

Run `.\nb.cmd research59` from the repository root with the existing Windows venv and x64 Release toolchain. It opens only an owned moving 1280×720 window and its separate 1920×1080 preview. Ctrl+C stops between native calls. Bounded pressure sweeps, a confirmation sweep, source isolation, interval comparison, swap comparison and offline quality run sequentially. Retain 25 s cooldowns between hardware cases and the existing watchdog. One run creates one timestamped folder. Development ran these components separately as the hypotheses were tested:

* [Initial pairs](../results/phase59_20261220T181154.255009Z/paired.json), [all matched pairs](../results/phase59_20261220T181154.255009Z/matched.json), [raw pressure](../results/phase59_20261220T181154.255009Z/pressure.json.gz) and [60 Hz confirmation](../results/phase59_20261220T181154.255009Z/confirmation.json.gz). Gzip files contain JSON.
* [A–I](../results/phase59_20261220T181657.200435Z/delivery_summary.json), [interval](../results/phase59_20261220T181657.200435Z/interval_summary.json), [swap](../results/phase59_20261220T181657.200435Z/swap_summary.json), [quality](../results/phase59_20261220T181657.200435Z/quality.json). Corresponding raw traces omit `_summary`. The earlier capture attempt read the last complement bit beyond the strip width, failed validation and was excluded. The corrected strip starts at x=8 with a compile-time bound. No earlier pressure data depends on the strip.
* MSVC 19.52, OpenVINO 2026.5.1, NPU.0. [Phase 55](PHASE_55_SHARED_MEMORY.md) heap ownership, [56](PHASE_56_GPU_RESIDENT_PIPELINE.md) terminal-confirmed requests, [57](PHASE_57_NEURAL_WORKLOAD.md) fractional weights and 58's hybrid are preserved. No CPU/GPU inference fallback. Diagnostics had insufficient power coverage for energy per useful frame. ACPI only, peak 90.05 C in delivery, no emergency. No CPU-core temperature or throttle-free claim.

## Which frames disappeared?

[Fixture instrumentation](../experiments/native/cpp/window_capture.cpp) is compiled only for the research target. Unique paint IDs are one-based log indices, encoded with a 16-bit complement in the window. QPC timestamps mark due time, draw start, BitBlt submission and return from draw after GdiFlush. This is a GDI fixture, not an engine render clock. ID matching needs no source instrumentation in a deployed scaler. [Capture](experiments/phase59/delivery.cpp) timestamps WGC callback entry and takes the frame there, then wakes an event-driven consumer. Four bounded surfaces, at most two active requests, ordered retirement, one shared BGRA texture per lane, copy fence before D3D12 reads and a terminal callback before composition. No wait for a hypothetical next frame to retire Q2. Stale or superseded frames skip full copies. A nonblocking Present busy return is a drop. Tracing copies a 384×1 marker strip per callback even for drain-only B, mapped once after the window. No full-frame CPU processing. Duplicate IDs are identified retrospectively, so duplicate work can still occur.

Each 1.5 s paint cohort follows 250 ms warm-up with at least 100 ms drain. Count IDs with draw returns in the cohort through drain. A separate in-window counter includes all successful Present returns in the interval. Captured = distinct decoded IDs. Missing = cohort IDs never observed. Duplicates = further observations. Useful = unique submitted source IDs. No internal superseded, expired, queue overflow, ordering or Present-busy losses in the measured blocks. Maximum observed inbox depth one. No simultaneous inference observed in the precise H replay.

| Precise source, 90 paints | Captured | Missing | Duplicates | Useful | Dequeue to Present return mean / p95 ms |
|---|---:|---:|---:|---:|---|
| A bypass | — | — | — | — | — |
| B drain | 79 | 11 | 0 | — | — |
| C shared transfer | 82 | 8 | 3 | — | — |
| D bilinear | 82 | 8 | 0 | 82 | 2.38 / 2.94 |
| E Sharp | 81 | 9 | 0 | 81 | 2.50 / 3.46 |
| F learned GPU | 87 | 3 | 0 | 87 | 2.79 / 3.69 |
| G same weights NPU Q1 | 79 | 11 | 0 | 79 | 8.17 / 12.58 |
| H same weights NPU Q2 | 85 | 5 | 0 | 85 | 6.99 / 8.34 |
| I game hybrid | 83 | 7 | 0 | 83 | 6.64 / 7.52 |
| I repeat | 77 | 13 | 0 | 77 | 6.94 / 8.34 |
| B repeat | 75 | 15 | 5 | — | — |

The original 2 ms timeout loop produced 88 bypass paints with 31.74 ms p95 interval. Its drain block captured 72/87 with nine duplicates. Hybrid captured 76/91 with six duplicates. The high-resolution fixture timer cut bypass p95 to 17.26 ms. It removes source jitter as a major confound, but is only a fixture control. **Most lost IDs were already absent between paint and WGC callback**, before full transfer or neural work. Neither GdiFlush nor WGC exposes which missing paints the compositor sampled. Cannot separate DWM coalescing, source visibility and WGC internals exactly, or recover the missing IDs from Phase 58's two endpoint markers.

### Two isolated interventions

1. The installed WinRT IGraphicsCaptureSession5 reported a 16 ms minimum update interval. Requesting 4 ms for this session and reading it back gave 180/180 unique drain paints vs 161/180 at default in reversed pairs. Hybrid improved only from 172 to 174 of 180, with worse latency. The 4 ms setting is a minimum interval, not a 250 Hz source.
2. At 4 ms, hold hybrid, Q1 and nonblocking Present fixed. Alternate 2/3, 3/2, 2/3 swap-chain buffers. Two buffers delivered 88/84/83 unique IDs (255/270) with 13 duplicates. Three delivered 86/89/87 (262/270) with five duplicates. Across all cohort submissions mean / p95 / p99 dequeue-to-return fell from **14.44 / 17.30 / 17.76** to **6.22 / 7.34 / 8.71 ms**. Retirement through back-buffer copy and fence fell from 9.80 to 1.43 ms. Request time stayed near 2.9 ms, Present host time near .38 ms. This localizes the stall before Present, consistent with back-buffer availability. It does not isolate hardware wait time. A third buffer may also add unseen display queueing. Paint-return to submission p95 was 27.07, 12.75 and 14.47 ms with three buffers. Submission rate in-window was 59.33/s, unique delivery 58.22/s. Neither measures physical scanout.

Raw row order in ms: arrival, consumer dequeue, surface acquired, D3D11 copy issued, fence observed, D3D12 prepared, pack GPU duration, decoded ID, request submit, start_async return, callback, retirement, composition GPU duration, swap copy GPU duration, Present call, return, status (0 drain/transfer, 1 submitted, 2 busy, 3 superseded, 4 expired), pending depth. Zero placeholders for stages outside the mode are unused. Summary arrays are mean/p50/p95/p99. Never use WGC SystemRelativeTime for age.

## Matched contention

[Pressure runner](experiments/phase59/pressure.py) keeps the independent Phase 58 renderer unchanged. 64-sample moving shadow or layered full-frame filtering on its own D3D12 queue. Same 12-frame foreground replay, three warm-up ticks, 800 ms measured per method vs approximately 183 ms before. Bypass leaves the renderer alone. Sharp, GPU and NPU include identical foreground render work. Independent of WGC. Three alternating orders per cell, plus two opposite orders for every 60 Hz cell after observing skipped deadlines. Exclude an entire pair from matched analysis if any active method missed admission. Raw files retain all orders and timing, including late completions. Renderer FPS counts in-window completions. These tiny frames are **synthetic throughput**, not projected game FPS.

| Load | Rate | Pairs | Bypass | Sharp | GPU fit | NPU fit | NPU vs GPU |
|---|---:|---:|---:|---:|---:|---:|---:|
| Compute mid | 30 | 3 | 601 | 642 | 610 | 625 | +2.46% |
| | 45 | 3 | 628 | 625 | 631 | 576 | −8.65% |
| | 60 | 4 | 612 | 601 | 598 | 582 | −2.82% |
| Compute maximum | 30 | 3 | 1050 | 1057 | 1061 | 1053 | −0.79% |
| | 45 | 3 | 1071 | 1045 | 1006 | 1003 | −0.29% |
| | 60 | 4 | 942 | 953 | 962 | 881 | **−8.38%** |
| Memory mid | 30 | 3 | 645 | 622 | 648 | 613 | −5.34% |
| | 45 | 3 | 658 | 663 | 688 | 648 | −5.70% |
| | 60 | 4 | 674 | 643 | 616 | 642 | +4.31% |
| Memory maximum | 30 | 3 | 1179 | 1150 | 1164 | 1113 | −4.37% |
| | 45 | 3 | 1127 | 1103 | 1201 | 1118 | −6.94% |
| | 60 | 3 | 1213 | 1115 | 1143 | 1061 | **−7.15%** |

Percentages use ratios of unrounded mean throughput. At maximum compute 60 Hz the four changes were −5.97%, −6.04%, −5.34% and −15.90%. Memory maximum gave +.53%, −1.24%, −20.95%, sensitive to one slow block. Even the positive mid-memory cell changed sign and did not beat Sharp. Scheduling, power state and background variation remain possible explanations for the earlier signal. A Release build overlapped part of the initial memory sweep, so treat it as especially noisy. No stable crossover, no device-switch policy.

Measured bypass timestamp duty at 60 Hz was 42.8/71.8% compute and 39.4/70.8% memory. Combined busiest GPU engine samples peaked at 91.3% and 88.6% in maximum sweeps. Engine telemetry unavailable in the initial compute-mid and confirmation sweeps. Intermediate duty pacing follows measured cost and is sensitive to clock changes. At maximum 60 Hz, GPU vs NPU renderer timestamp means were .730/.821 ms compute and .590/.602 memory. Mean block p95 completion intervals were 1.592/1.526 ms and 1.360/1.398 ms respectively. Foreground mean costs 1.26/5.18 and 1.18/5.29 ms. The renderer runs freely, so over-16.67 ms intervals are deadline proxies. Raw renderer triplets are start, end, GPU duration. Foreground rows prepend tick and due time to Phase 58 block fields. Each block includes interval distributions, jitter, budget overruns and reciprocal mean slowest 1% only for at least 1,000 intervals. Just four blocks reached that threshold, too few for paired 1% low claims.

## Held-out quality and next decision

[Offline ablation](experiments/phase59/quality59.py) independently rasterizes eight moving frames with a score, branches and wires at 768×432 and 1152×648. Same 3:2 math on crops, no device timing. Fixed trained hybrid head with NumPy and OpenCV approximations. Limit the hybrid to the Sharp neighborhood and protect high-contrast edges. No new weights or live filter. [Reference](../results/phase59_20261220T181657.200435Z/native.png), [Sharp](../results/phase59_20261220T181657.200435Z/sharp.png), [hybrid](../results/phase59_20261220T181657.200435Z/hybrid.png), [limited](../results/phase59_20261220T181657.200435Z/limited.png).

| Method | PSNR / SSIM | Temporal MAE | HUD / wires / foliage MAE | Outside local range |
|---|---|---:|---|---:|
| Sharp | 26.175 / .91593 | 5.172 | 5.36 / 3.64 / 2.60 | 1.38% |
| Hybrid | 26.104 / .91404 | 5.583 | 5.52 / 4.04 / 2.87 | 4.10% |
| Limited | 26.172 / .91553 | 5.239 | 5.40 / 3.71 / 2.64 | 1.75% |

Local range checks a three-code tolerance around 3×3 reference extrema. It includes aliasing and potential ringing. The guard mostly recovers Sharp, so reject the added work. Keep the learned reference isolated.

**Next:** compare the 4 ms / three-buffer capture control against externally captured flip-model output from an owned D3D game-like source under the same independent load. Start with Sharp and bypass. Correlate per-paint IDs with compositor presentation evidence and assess visible queue delay before spending further inference budget. The present GDI source and split experiments cannot qualify a real game.

Release builds passed. Run the 28 offline tests from PowerShell with:

```powershell
foreach ($n in 59,58,57,56,55,54) {
    $file = if ($n -eq 54) { 'test_suite.py' } else { "test_suite$n.py" }
    .venv\Scripts\python.exe -B "research/experiments/phase$n/$file"
}
```
