# Phase 73 — Where the external source waits

**Incomplete screen. Keep the original defaults.** On the owned source, waitable 3 moved most Sharp source Present blocking to the start of the frame. Time from Present return to callback remained about 90 ms. Capture-only at 1 delivered fewer unique frames. No evidence yet that changing the source queue improves latency beyond variation while maintaining throughput.

[Raw QPC and GPU traces](../results/phase73_20261227T123918.397710Z/raw.json.gz) · [Per-block distributions](../results/phase73_20261227T123918.397710Z/comparison.json) · [Commands](TEST_HANDOFF.md)

## Scope and stop

Windows build 26300, Intel Arc driver 32.0.101.9261, primary 1920×1080 60 Hz, project Python 3.11.9. No settings changed. Current HAGS state and queue occupancy were not established. The source is the [Phase 60 flip renderer](experiments/phase60/source.cpp) with [Phase 62 distributed lights](experiments/phase62/distributed.hlsl), free running, original scene sequence, triple flip-discard buffers and Present(0,0). Only the research build adds the waitable flag, sets and reads back latency 3 or 1, and waits before drawing including frame one. Original has no latency object. [Phase 63](experiments/phase63/runtime.cpp) keeps the latest eligible frame, four WGC pool buffers, requested 4 ms interval where available, one lane, three preview buffers and nonblocking Sharp Present. Capture-only has no preview or full-image copy. Both marked modes resolve a 384×1 complementary ID strip and wait for the D3D11 fence. This adds work compared with a pure drain. No NPU inference or game.

11 of 12 short blocks completed after cooling, 400 ms settling, 900 ms timing and 400 ms tail per block. The watchdog terminated Sharp 1 at **96.05 °C ACPI**. No CPU package reading, HWiNFO unavailable. No retry or confirmation pairs. No complete original 1080p or waitable native 720p controls in that initial schedule. No ranking across incomplete rounds.

## Observer first

PresentMon console 2.6.1 returned status 6, ETW session access denied. Used the already running Intel shared service via installed SDK 2.6.1.0 instead. [R12](EXTERNAL_REFERENCES.md) PresentMonAPI2/PresentMonAPI.h and SampleClient/PacedFramePlayback.cpp informed the frame query. Used installed enum order and verified element sizes. No service configuration, global tracing changes or elevation. Off means no client subscription. Underlying service cost is unknown. Compared original native 720 and unmarked Sharp play before testing queue changes.

| Source | Client off → on returns/s | GPU mean ms | Present mean ms | In-window source ETW matches on |
|---|---:|---:|---:|---:|
| Native 720 |37.78 → 40.00|26.65 → 26.70|26.14 → 26.28|0/36|
| Sharp play |40.00 → 42.22|24.95 → 23.76|24.66 → 23.39|4/38|

Both differences are just two frames. Decoder samples reached 11.57% during the first controls, then fell to zero. Activity source unknown. No causal observer overhead estimate. No preview count inferred for play. Across 34 one-second samples CPU averaged 11.64%, harness working set 167 MB, observed source working set 79 MB, available memory 4.11 GB, PDH package estimate 33.76 W. Windows engine readings are busiest instances by adapter, never summed. They span startup and adjacent blocks. The 900 ms windows have zero or one sample, insufficient to assign per-mode CPU, GPU utilization or energy deltas.

## Marked measurements

Queue O is original. Durations are means in ms unless labeled. Source counts use Present return. Useful rate counts distinct IDs completing the marker fence (C) or successful Sharp submissions (S) within the same time bounds. Age and unused counts follow the source cohort through the tail. Repeats, lost markers and busy preview rejections were zero in these completed blocks. Superseded dequeues and unused source IDs are different sets.

| Mode | Source /s | Useful /s | Used/source | Superseded | GPU span | Pre-draw wait | Present | Return → callback | Callback → dequeue | Dequeue → fence | Useful period p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C O |41.11|41.11|37/37|0|23.69|0|23.54|39.75|3.08|23.23|26.96|
| C 3 |44.44|38.89|35/40|1|22.22|.02|21.93|33.62|.56|22.32|49.11|
| C 1 |30.00|30.00|27/27|0|22.54|31.94|.51|36.48|.13|19.87|34.17|
| S O |44.44|16.67|15/40|25|22.56|0|22.18|87.18|2.78|32.82|69.72|
| S 3 |44.44|17.78|16/40|24|22.50|21.86|.29|89.88|2.06|26.31|71.61|

Native 1080p at limits 3 and 1 produced 20.00 and 15.56 returns/s, GPU spans 50.11 and 50.25 ms, pre-draw waits 38.77 and 62.27 ms. Limit 1 may constrain pacing even with near-identical draw spans.

| Sharp | Entry → preview return | Before wait → preview return mean / p95 | Fence → preview entry | Preview Present | Later source returns by callback |
|---|---:|---:|---:|---:|---:|
| Original |174.30|174.48 / 191.07|29.00|.46|3.20|
| Waitable 3 |148.70|171.06 / 191.14|29.61|.51|3.31|

**High confidence for these samples:** starting at Present entry hides the opportunity wait. The apparent 25.60 ms gap shrinks to 3.42 ms including it and p95 barely changes. Capture-only original → 1 similarly moves from 89.60 → 56.98 ms at entry to 89.80 → 89.37 ms before waiting. The earlier start is a loop timestamp, not input or photon time. GPU spans come from disjoint-checked D3D11 queries. Fence and composition spans include host waits and earlier queued work. Do not add GPU spans to host intervals.

**Limited attribution:** [Phase 64](PHASE64_TECHNOLOGY_AUDIT.md) saw 81.12 ms before Sharp callback. Here the late callback correlates with preview work. Multiple newer frames had already returned. Dequeue itself was short. The marker-only fence also took about 20 ms, so byte volume alone cannot explain the waits. Different presentation modes, queueing and device contention remain plausible. No evidence that the entire gap is WGC overhead.

## Event integrity and follow-up

QPC frequency 10 MHz. In raw source rows the 1-based row number must equal the DXGI Present count. Columns are pre-wait, draw start, Present entry/return, GPU duration, count, statistics HRESULT, statistics count, refresh count and sync QPC. Sync QPC is not an image timestamp. WGC rows hold callback entry, worker dequeue, decoded ID, fence observation, two unused neural fields, preview entry/return, status and inbox depth. Status 1 means submitted, 2 busy, 3 superseded, 5 marker-only. Callback entry precedes TryGetNextFrame. No SystemRelativeTime joins.

Match process-scoped PresentStartQPC inside a unique recorded call and require the API duration to agree with its return within .1 ms. Reject ambiguous chains. Preserve swap addresses, frame type, Present mode and missing fields in raw events. No ETW loss counter. Missing rows or display times cannot classify dropped frames. Service render-present latency estimates completion relative to runtime entry. Only three C1 matches (23.94 ms render, 32.80 ms until display, mode 8) and four S3 matches (66.70 ms render, one display event, mode 4). Two S3 matches had usable markers, with 27.66 ms mean from estimated render completion to callback. Preview display events matched 2/15 and 3/16. This thin, early subset cannot partition the full delay or prove physical display.

The [runner](experiments/phase73/suite73.py) now holds the source idle for 1.6 s after sampling to receive delayed events without changing ETW flush policy, includes all native controls, splits the screen with 25 s cooldowns and varies start phase deterministically. Release rebuild and offline tests passed. These revisions are **hardware unverified**. Confirmation alternates six orders and reports paired deltas and control ranges only for a complete matrix. No automated confirmation after a stop.

**Recommendation.** Keep [Phase 72 depth offload](PHASE72_CONTROLLED_VALIDATION.md) paused. An external window client cannot set an arbitrary source's DXGI latency. After validating event coverage, isolate preview backpressure by keeping the same accepted copy and Sharp dispatch but omitting only preview submission in a diagnostic control. Then compare a bounded GPU-side dependency instead of blocking the capture worker on every fence. Require better pre-wait age and tails beyond same-setting spread with stable unique rate and source throughput. Only consider asynchronous enhancement if the unenhanced preview can remain independent of it.
