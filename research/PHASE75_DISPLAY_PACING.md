# Phase 75 — Preview pacing and GPU admission

[Reproduction](TEST_HANDOFF.md) · [Runner](experiments/phase75/suite75.py) · [Native control flow](experiments/phase63/runtime.cpp) · [Phase 74](PHASE74_BACKPRESSURE.md)

## Have we actually seen the frames?

In the Phase 74 pairs archive, rounds 1 and 3 B had 4 and 2 preview events, respectively. Their last PresentStartQPC preceded measurement by roughly 254 and 322 ms. Source event streams also ended early. A different block lost source coverage while retaining preview events. The two missing preview windows cannot be recovered by relaxing the match. A stale chain or out-of-order service read is possible elsewhere, so retain process-specific streams and validate each matched chain independently.

The installed Intel PresentMon shared service and SDK frame query run at user privilege. The [existing R12 research](EXTERNAL_REFERENCES.md) and installed PresentMonAPI.h describe a consuming queue. After the original 1.6 s idle drain, [Phase 75](experiments/phase75/suite75.py) consumes up to 12 more batches 200 ms apart until both streams cross the end. This happens outside measurement. Batches alone do not qualify a trace. The flag control got just three preview events initially, then 123 additional events 400 ms later. Deferred availability can reproduce the missing prefix problem. There is no ETW loss counter or retrospective proof of why the earlier service stopped returning rows.

The [analysis](experiments/phase75/analysis75.py) joins a unique process-scoped event inside each host Present call on QPC with return agreement within 0.1 ms. Reject mixed matched swap chains, duplicated matched QPC and reversed display times. Count raw chain multiplicity and unordered entries separately. Validate changing complementary ID marks against source Present counts. Positive UNTIL_DISPLAYED gives an OS display timestamp relative to PresentStartQPC. A match lacking positive timing is unconfirmed, never proof of panel behavior. Missing matches are separate. No input-to-photon claims.

- Source returns and unique successful preview returns use their own timestamps. No busy submission counts as useful. Source cohort fractions follow source returns through the tail to a same-ID positive preview. Distinct positive IDs per second use the preview-return cohort. A separate event-window rate uses OS timestamps with matching from session start. These can differ at boundaries.
- Display age starts before the source draw. It includes admission and every queue through the matched preview event. Host age stops at preview return. Intervals and jitter use consecutive positive timestamps and population standard deviation. GPU ms per positive ID sums marked D3D11 strip and texture intervals plus D3D12 dispatch and output copy intervals including busy attempts, divided by distinct positive IDs. No estimate of DWM or physical memory traffic. GPU intervals may include preemption.
- Only fully joined preview windows contribute display comparisons. Full source matches are additionally required for upstream aggregate breakdown. Missing data never receive zero cost. One-second CPU, memory and package observations are coarse and affected by other processes.

## Matched design

A reuses blocking Sharp. B is the original two-flight path. C and D add the preview waitable flag and verified maximum latency 1 or 2 respectively. Flag control requests 1 without consuming credits. Same owned free-running 720p distributed-light scene, original non-waitable source, 1080p60 primary, four WGC surfaces, 4 ms requested interval where supported, identical Sharp output and three preview buffers. The source and launcher are unchanged. No inference. Sequential Release build, 25 s cooldown before each guarded group, fresh source and preview per block, 800 ms settling plus matched phase offset, 1800 ms timing and 400 ms tail.

C/D retire the next reusable slot before waiting on the preview handle. The worker waits with message handling, a bounded timeout and emergency checks. No capture callback waits on GPU or preview. Keep one credit across empty inboxes and superseded frames, then choose the latest queued input before strip, texture copy or dispatch. Record host credit waiting separately. DO_NOT_WAIT still detects busy returns. Two preallocated texture leases and command allocators remain protected by shared D3D11 signal, D3D12 queue dependency and completion fence. No new per-frame readback. Keep the Final transition and DXGI copy because the current back buffers lack the shader UAV contract. A future neural consumer would require a separate bounded input lease and release fence. Skip enhancement when unavailable, consume only a completed matching ID and never delay the base lane.

## Observer and isolation

[Observer raw](../results/phase75_20261228T090352.391496Z/raw.json.gz) · [analysis](../results/phase75_20261228T090352.391496Z/comparison.json) · [screen raw](../results/phase75_20261228T090526.076761Z/raw.json.gz) · [analysis](../results/phase75_20261228T090526.076761Z/comparison.json)

B off/on then on/off. Source returns/s off 43.89, 44.44 vs on 42.22, 44.44. Submissions/s off 42.78, 43.33 vs on 41.67, 42.22. Observer on matched all 151 preview calls, 130 positive. The service remains resident when unsubscribed. Small rate differences could be observer-sensitive. Screen positive/submitted A 65/65, B 64/77, C 62/65, D 68/77, flag 64/76. The flag alone did not reproduce the admission change. One block per arm is insufficient for ranking.

## Matched results

[Raw traces](../results/phase75_20261228T090635.554359Z/raw.json.gz) · [Distributions and paired changes](../results/phase75_20261228T090635.554359Z/comparison.json)

Three ABCD/DCBA pairs, six blocks per arm. Rates below are means of block rates. Percentiles are means of per-block percentiles. Display columns use the **submission cohort** with positive OS events, six complete blocks for A/B/C and five for D. The additional event-window count is a lower bound when warm-up calls lack joins. All source returns matched. Preview matches were 374/374, 461/461, 401/401 and 450/451. D round 3 marker 87 had a single bracketed event with its API end 0.1241 ms before host return. Keep the existing 0.1 ms test. Exclude that block from display ranking and its pair from display deltas. All six blocks still count for host results.

| Same-session arm | Source/s | Source GPU ms | Unique submissions/s | Distinct positive/s | Positive / submitted, complete blocks | Useful / source | Display age mean / p50 / p95 / p99 ms |
|---|---:|---:|---:|---:|---:|---:|---|
| A blocking |42.69|23.41|34.63|33.43|361/374|78.7%|151.75 / 150.43 / 172.57 / 178.62|
| B two slots |42.50|23.23|42.69|36.39|393/461|84.7%|136.99 / 136.59 / 152.08 / 158.87|
| C latency 1 |42.50|23.19|37.13|35.46|383/401|82.8%|147.05 / 146.99 / 162.52 / 170.35|
| D latency 2 |41.94|23.50|41.76|36.67|330/375|87.8%|138.31 / 137.85 / 153.87 / 159.56|

| Arm | Display interval p95 / jitter ms | Capacity / CPU copy boundary / retirement ms | GPU intervals ms per positive ID | System CPU % | Runtime / source MiB | Reported package W |
|---|---:|---:|---:|---:|---:|---:|
| A |52.74 / 11.17|0 / 14.02 / 14.06|0.570|2.90|222.5 / 78.4|33.92|
| B |50.02 / 12.53|0 / 0.03 / 2.59|0.644|3.48|223.7 / 78.1|33.90|
| C |47.32 / 11.79|25.69 / 0.03 / <0.01|0.586|5.71|223.6 / 78.0|36.49|
| D |46.77 / 11.11|7.99 / 0.03 / 2.50|0.642|5.61|223.6 / 78.0|36.14|

CPU copy boundary is a GPU wait enqueue for B–D. Capacity includes idle time before input availability and overlaps other work. CPU differences varied substantially, especially in the first pair. System-wide samples and PDH estimates cannot establish per-process energy costs. Busiest 3D observations averaged 94.9–95.6%. No inference. No busy returns. Final replay matched every block, with no lost markers. This validates retained Sharp pixels against blocking replay, not every scan-out or every failure mode.

**Reject C and D for adoption.** C met 95% positive timing and eliminated 60 submissions relative to B. Calls without positive evidence fell from 68 to 18, but it lost 10 positive IDs. C minus B per alternating pair was 0, −1.11, −1.67 positive IDs/s and +9.26, +12.64, +8.28 ms age. Source rates stayed within the 42.22–42.78 B range. Moving the wait earlier increased callback-to-dequeue from 0.12 to 17.47 ms, superseding 9.83 arrivals/block instead of zero. D minus B over the two fully joined pairs was −0.28 and +0.83 positive IDs/s, age +1.43 and +0.67 ms. D source deltas over all pairs were −0.83, 0, −0.83/s. D did not show a repeatable win. A and B absolute rates also shifted since Phase 74. No direct cross-day speedup claim.

### Upstream attribution

Rejoining the [original Phase 74 B traces](../results/phase74_20261227T130933.969964Z/raw.json.gz) with the same Phase 73 brackets gives complete source joins only in rounds 2, 4, 5, 6. Across 51, 51, 56, 58 linked submissions, block means split into 73.43/21.22, 68.25/23.44, 68.68/23.28, 68.59/22.94 ms from return to estimated render completion and then to WGC callback. This accounts for roughly 92 ms in the matched subset. The old single-read archive remains unchanged.

B source Present return to callback averaged 80.07 ms this time. PresentMon estimated 70.03 ms from return to render completion and another 10.04 ms to callback on those same frames. C was 70.09 + 9.59 ms. The first interval is approximately three source GPU frame durations. This supports a queue of upstream GPU work rather than 80 ms of capture API processing. It does not measure exact driver queue depth. The source was often not independently shown. Sparse source display timestamps even followed capture by long intervals. Never treat those as prerequisites for WGC or infer a compositor-only cost from the residual.

## WGC pool and decision

[Separate raw traces](../results/phase75_20261228T091205.929852Z/raw.json.gz) · [paired results](../results/phase75_20261228T091205.929852Z/comparison.json)

B was selected for lowest measured display age and stable source rates. Six alternating rounds on B alone, all source and preview calls in-window joined. Four versus two WGC surfaces gave 42.22 vs 42.31 source/s, 42.41 vs 37.13 submissions/s, 396/458 vs 367/401 positives (36.67 vs 33.98/s). Useful source coverage fell from 86.9% to 80.3%. Mean display age was 138.80 vs 139.22 ms, p95 153.55 vs 156.80. Source return to callback stayed at 80.87 vs 81.01 ms. Pair changes in positive IDs/s were +0.28, −3.89, −4.44. Two surfaces reduced work but lost useful frames without reducing age. Retain four.

**Keep B with four surfaces as the research control. No production change.** The direct paired evidence does not support either waitable mode or a shallower pool for the combined objective. No arm reached 90% mean useful source coverage. Event-window rates remain unqualified because some early warm-up presents lack matches. The submission cohort provides the comparable evidence. No physical display or game-performance conclusion. Optional thermal coverage was insufficient throughout, ACPI supervision completed. Do not infer processor throttling status.

**Phase 76.** Isolate the upstream backlog against native bypass, capture-only and B with matching source render-completion events. Use one controlled change to the owned renderer, pacing source work slightly below measured GPU saturation before drawing. Compare against free-running source and a matched-rate external admission control. Require stable source throughput within control spread, lower render backlog, at least as many positive IDs and improved display tails. This tests a causal mechanism. An external client cannot impose a different swap chain on arbitrary games. Only pursue deployment through supported user-selectable game pacing or less competing preview work. Keep inference out of that diagnosis.

Release builds succeeded. Across test directories 60, 62, 63, 72, 73, 74 and 75, 44 passed including eight new checks. Phase 72 lighting expansion skipped because its Intel sample was unavailable. The external D: reference tree was not visible in this session. Used the installed SDK, archived Intel findings and existing renderer code. The raw captures are unchanged. Comparisons were regenerated offline after adding the strict join diagnostics.
