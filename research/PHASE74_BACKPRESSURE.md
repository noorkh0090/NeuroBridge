# Phase 74 — External Sharp backpressure

## Design and evidence

The [Phase 73](PHASE73_UPSTREAM_QUEUE.md) stop remains a separate, incomplete observation. Here the owned Phase 60 renderer uses the Phase 62 distributed-light shader, original free-running queue and Present(0,0). The external process sees only WGC. No inference, game, source queue edits or production changes. The primary was checked at 1920×1080 60 Hz. All isolation and paired blocks use 1280×720 input, the four-surface latest inbox, requested 4 ms interval when supported and three preview buffers where present. Source workload is identical but wall-time windows do not guarantee identical scene frame counts.

[Runner](experiments/phase74/suite74.py) · [operator instructions](TEST_HANDOFF.md) · [initial checks](../results/phase74_20261227T130416.143622Z/comparison.json) · [raw checks](../results/phase74_20261227T130416.143622Z/raw.json.gz) · [isolation](../results/phase74_20261227T130755.477101Z/comparison.json) · [raw isolation](../results/phase74_20261227T130755.477101Z/raw.json.gz)

Each guarded group starts after a 25 s cooldown. Each block uses a fresh renderer, at least 400 ms settling, 1400 ms measured, 400 ms tail and 1600 ms idle ETW drain. IDs come from complementary marks, validated against source DXGI counts. Phase 73 analysis checks call ordering, unique QPC joins, duration and chain identity. Unique/s uses successful endpoint returns inside the window. Age starts before drawing, ends at host return or diagnostic retirement and follows source IDs in the source-return cohort through drain. Unused counts that cohort's missing IDs. Superseded counts dequeues within time, so these totals can differ. Pacing is the interval between successful operations. No physical panel measurements.

### Validate first

Original 720p native off/on both 58 returns (41.43/s), GPU 24.02/23.83 ms. Observed coverage 58/58. Native 1080p 26 returns (18.57/s), GPU 52.32 ms, only 5/26 matched. Marked original Sharp on/off 40.71/39.29 source and 40.71/37.14 unique submissions/s, age p95 143.24/157.59 ms. On matched 57/57 for both processes. The longer drain improves some cases but does not guarantee coverage. Service remains running in both arms. One order cannot establish observer cost. The high original Sharp rate independently challenges any fixed 16.67/s ceiling. Compare the instrumented E and G directly.

### Isolation screen

Single blocks, ms or events/s. GPU stamps bracket marker, accepted copy, dispatch and final copy including transitions. CPU copy boundary includes event setup, waiting and frame release for B–F. G measures queue Wait submission there. Retirement is the CPU time checking or waiting for D3D12 completion, potentially on a later iteration. Neither is pure transfer time.

| Arm | Source/s | Unique/s | Age p95 | CPU copy boundary / retirement | GPU copy / Sharp / output |
|---|---:|---:|---:|---:|---:|
| A native |44.29|—|—|—|—|
| B drain + ID |42.14|38.57|116.44|23.69 / —|—|
| C accepted copy |44.29|40.71|109.71|22.29 / —|0.137 / — / —|
| D Sharp offscreen |43.57|22.14|142.90|23.37 / 20.41|0.141 / 0.195 / 0.209|
| E original Sharp |44.29|17.86|206.99|27.04 / 27.52|0.143 / 0.198 / 0.208|
| F passthrough |43.57|19.29|200.15|25.18 / 25.71|0.146 / — / 0.136|
| G async Sharp |43.57|37.14|124.39|0.026 / 5.68|0.136 / 0.192 / 0.201|

B–D are diagnostics, never presentation. B still issues the 384×1 ID read. D copies the actual Sharp output to a full-size offscreen resource and fences before reuse. F copies the BGRA input into a 720p DXGI chain stretched to the same preview window. F changes both format and scaling, so cannot isolate shader cost alone. E retains the original blocking boundaries with matching timestamp instrumentation. E mean marker retirement (including nonblocking Map), Flush and Present took 0.004, 0.006 and 0.540 ms respectively. Short host calls can cause deferred work. The D3D11 timestamp interval on the marker was 0.016 ms in E but 0.85 in F. These queue intervals can include preemption.

**Strong evidence of serialized waits under this load.** Even B waited roughly a source frame. D lost throughput before any Present. F still incurred both waits. GPU timestamps do not support blaming Sharp arithmetic or copy volume for tens of ms. D to E also changed source-return to callback from 35.16 to 87.90 ms. The preview changes desktop composition and scheduling conditions. This association does not identify a driver, DWM or bandwidth cause.

### Ownership

[Research build](experiments/phase63/runtime.cpp) and [ring](experiments/phase74/ring.inl) reuse the Phase 59/60 D3D11 signal and D3D12 queue dependency. See [Intel R4](EXTERNAL_REFERENCES.md) DXMultiAdapterRenderer.cpp per-frame fence checks. Same adapter, shared input textures, explicit copy, no zero-copy claim. No new polling worker. Latest selection occurs after reclaiming capacity. Two independent texture leases, allocators and command lists stay owned until the ordered D3D12 completion serial covers their D3D11 signal. One queue orders Final UAV, transition, copy and return to UAV. Nonblocking Present may return busy. G can submit before GPU completion. Its host age therefore excludes work E already waited for. Inspect display-event evidence too.

The ID staging ring maps with DO_NOT_WAIT after signal completion. GPU query storage is preallocated, resolved and read after drain. No per-frame texture or query allocation. WGC surface acquisition and API-internal allocations remain opaque. Each completed D/E/G block compares all 1920×1080 RGBA bytes of its last Final against blocking replay from the retained input after drain. This checks synchronization with the same shader, not every frame, panel output or independent filter quality. The preview display subset uses positive UNTIL_DISPLAYED from matched PresentStartQPC per [Intel R12](EXTERNAL_REFERENCES.md) MetricsCalculatorDisplay.cpp, ComputeMsUntilDisplayed. Missing matches cannot prove drops.

## Alternating comparison and decision

[Six rounds E/G, G/E repeated three times](../results/phase74_20261227T130933.969964Z/comparison.json) · [raw](../results/phase74_20261227T130933.969964Z/raw.json.gz). All 12 blocks completed. Means of six block statistics per arm, including means of within-block percentiles. AB/BA deltas average the two G minus E differences in each adjacent pair. Observed variation is descriptive on short windows.

| Metric | E blocking | G two flights | Three paired changes |
|---|---:|---:|---|
| Source returns/s |43.81|42.50|−1.43, −1.07, −1.43|
| Source GPU ms |22.562|22.957|+0.65, +0.43, +0.10|
| Unique preview submissions/s |17.86|38.93|+18.57, +21.07, +23.57|
| Unused IDs/block |36.5|5.5|−28, −30, −35|
| Superseded/block |36.17|5.00|−29.5, −30.5, −33.5|
| Mean host age ms |171.90|117.11|−53.07, −54.56, −56.74|
| Age p50 / p95 / p99 ms |170.62 / 197.66 / 209.13|115.90 / 134.58 / 144.23|p95 −56.80, −59.38, −73.04|
| Interval mean / p95 ms |55.70 / 68.72|25.79 / 43.56|p95 −23.70, −19.32, −32.46|
| Copy CPU boundary ms |26.306|0.028|G enqueues only|
| D3D12 CPU retirement ms |27.514|8.309|−17.71, −15.57, −24.33|
| GPU input / Sharp / output ms |0.135 / 0.194 / 0.205|0.135 / 0.198 / 0.209|near unchanged per operation|

No repeated submitted IDs or lost markers, two busy returns in G versus none in E. Exact final replay passed in all 12 blocks. E throughput ranged 17.14–19.29, G 36.43–41.43. Source rates overlapped (42.86–45 vs 40.71–43.57), but the paired mean regression was 2.99%. G moves work past the host boundary. **Display cross-check** in rounds 2, 4, 5, 6 with complete preview joins in both arms yielded positive display timing for 99/100 E and 175/219 G submissions. Mean per-block age to those events was 190.80 vs 154.33 ms. Other two G rounds had zero preview joins, excluded from this subset. Selected events favor G less than host submissions do. No physical scan-out or game FPS conclusion.

Sparse one-second samples averaged by block showed system CPU 5.15→10.02%, observer/runtime working set 220.6→222.1 MiB, renderer 80.6→80.5 MiB, busiest 3D instance 96.45→95.15%, reported package power 35.76→38.52 W. These are coarse observations, not attribution or energy guarantees. No decoded video load in those samples. ACPI watchdog completed, optional thermal classification insufficient throughout. No CPU temperature or throttling clearance inferred.

**Reject promotion.** Host serialization is avoidable and useful submissions increased without increased input discards. The source-rate requirement failed. Even after overlap, source Present return to WGC callback averaged 92.53 ms vs 87.15 in E, compared with callback to dequeue 0.51 vs 6.29. This upstream delay dominates G. Causes of the shifting upstream delay and the extra CPU load remain unresolved. The two-slot design and GPU dependency were tested together. No isolated effect assigned to either.

**Phase 75 recommendation.** Test compositor-paced preview admission using a preview-only DXGI frame-latency handle before spending GPU work. Keep source queue untouched. Compare G against one outstanding preview credit with the same shader and paired display-event joins. Check whether fewer unshown submissions recover source rate without increasing display age or reducing distinct displayed IDs. Require full event coverage and an observer-off crossover before adopting. A later optional neural side lane would need its own retained input, bounded credits and same-ID completed results only. Never gate base preview on that lane.

Release build and 37 offline tests passed across phases 60, 62, 63, 72, 73 and 74. The saved comparisons include a post-run display analysis recomputed from the original event arrays. No hardware rerun after analysis.
