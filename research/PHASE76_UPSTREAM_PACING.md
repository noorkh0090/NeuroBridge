# Phase 76 — Where the external queue forms

[Handoff and commands](TEST_HANDOFF.md) · [runner and analysis](experiments/phase76/suite76.py) · [source](experiments/phase60/source.cpp) · [preview](experiments/phase63/runtime.cpp) · [Phase 75 control](PHASE75_DISPLAY_PACING.md)

## What changes

Keep the owned 720p distributed-light shader sequence, three original flip buffers, Present(0,0), original queue and 1080p60 desktop. Full arms use Phase 75 B, two GPU flights, four WGC surfaces, GPU Sharp and nonblocking preview. Same scene order by ID, not guaranteed equal numbers of frames per scene. No inference, production or game changes. One second settling plus matched phase offsets, two seconds measurement, 400 ms tail, bounded PresentMon drain, 25 seconds before each watchdog group. Warm-up and drain are excluded from rates.

The installed Windows SDK and Intel PresentMon SDK/service were available. D: was absent both inside and outside the sandbox. Could not inspect current Intel Projects files. Used prior [R3/R12 findings](EXTERNAL_REFERENCES.md), installed headers and the existing Intel event adapter. No new IGCL clock, energy or driver scheduling claims.

- Each Phase 76 source signals a monotonically increasing D3D11 fence immediately after the final texture copy and timestamp commands, before calling Present. It reads the completed serial immediately after return without waiting. Outstanding is the submitted ID minus that watermark, including the current ID. This counts unfinished source work, not swap-chain occupancy. In addition to the original ten columns, raw rows store scheduled draw time, completed serial and QPC after reading it. The first column starts **before** the timer. Source GPU duration remains the non-disjoint timestamp interval and can include preemption.
- Independent completion bounds use the preceding still-incomplete observation and first covering read. These wide bounds locate a fence crossing relative to host return, not exact render timestamps. For duration estimates use the existing strict process, chain, QPC and API-duration match with Intel render-present latency. Render completion may differ from the fence signal. Exclude partial source joins from aggregate backlog. Completion to WGC uses linked IDs only.
- Display age includes all pre-draw timer waits through positive OS preview events on in-window successful submission IDs. Distinct/s divides distinct positive IDs by two seconds. Useful fraction follows source-return IDs through drain. Jitter is the standard deviation of positive event intervals. No physical display or input-latency inference. Only completely matched preview windows enter comparisons. Calls without positive timing remain unconfirmed.
- S sets absolute deadlines on the source before drawing. X leaves the renderer free-running and applies the same period on the preview worker after retirement but before taking the freshest WGC input. Both use high-resolution waitable timers, message wakes and skipped elapsed periods. These are average target rates, not minimum inter-frame spacing. X retains its two-slot ownership, drains obsolete frames before copy and never blocks the callback on presentation. No priority changes or spin waits. Rates in raw source_mhz and preview_mhz are millihertz.
- Controller calibration takes the arithmetic mean of two observed control source return rates. No per-frame feedback from the owned source enters X. A generic client cannot rely on owning the source fence. Matched settings do not imply identical achieved demand.

## Controls and interruptions

[Partial raw](../results/phase76_20261228T092853.345265Z/raw.json.gz) · [partial analysis](../results/phase76_20261228T092853.345265Z/comparison.json) · [calibration raw](../results/phase76_20261228T093020.546666Z/raw.json.gz) · [calibration analysis](../results/phase76_20261228T093020.546666Z/comparison.json)

The initial group stopped on “Invalid isolation mode” at the unmarked diagnostic. The old native upper bound still excluded the new mode. Corrected the guard to admit the new diagnostic and bounded rate range. No automatic retry of that diagnostic. Its host overhead comparison remains unverified. Preserve the first three blocks separately. They include one outstanding fence in native and capture and three in preview, evidence against a universal fixed queue length.

Fresh calibration used native, marked capture-only, control, control without the observer subscription, then reversed. Capture-only includes the 384×1 strip and fence, no full image copy. Native returned 46/s with 21.76–21.79 ms GPU time and 64.64–64.80 ms backlog. Capture returned 42.5/44.0 with 23.62/22.92 ms GPU time. Only the second capture had render timing (68.38 ms). B returned 44.0/42.5 with 22.31/23.43 ms GPU and 67.80/70.67 ms backlog. All eight blocks measured three outstanding signals on average, including native without WGC. B off returned 42.5/42.5. Both on and off submitted 42.5 unique IDs/s in both orders. No isolated observer penalty established. Service cost persists with the client off.

## Screen

[Screen raw](../results/phase76_20261228T093220.201403Z/raw.json.gz) · [per-block measurements](../results/phase76_20261228T093220.201403Z/comparison.json)

Targets derive from 43.25/s. Times in ms. Single observations, controls bookend the groups.

| Arm | Target | Source/s | Outstanding | Backlog | Wait before draw | Positive/s | Display mean / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| B start |free|41.5|3|71.27|0|38|139.94 / 157.84|
| S97 |41.952|42|1.39|23.64|23.09|39.5|83.48 / 99.59|
| X97 |41.952|42.5|3|70.04|0|37.5|139.50 / 155.25|
| X95 |41.088|42.5|3|70.03|0|37.5|141.92 / 156.10|
| S95 |41.088|41|1.15|22.68|23.53|39|81.90 / 91.89|
| S90 |38.925|39|1.03|22.15|24.86|36|81.12 / 90.98|
| X90 |38.925|42.5|3|69.87|0|35.5|143.27 / 156.78|
| B end |free|43|3|69.93|0|37|135.45 / 148.74|

Selected 97% for confirmation because S97 retained the most positive events with mean age below 100 ms. S90 bought a further 2.36 ms at a loss of three source returns/s relative to S97. X90 cut submissions to 39/s yet left approximately 70 ms queued. Reducing competing preview work alone was insufficient in this range.

## Confirmation and decision

[Raw](../results/phase76_20261228T093418.515143Z/raw.json.gz) · [Per-block statistics and paired deltas](../results/phase76_20261228T093418.515143Z/comparison.json)

Six rounds, B/S97/X97 then reverse, three pairs. Equal-weight block means, including means of within-block percentiles. Preview matches 510/510, 505/505 and 503/503, positive distinct IDs 446, 445 and 457. Source matches 509/510, 502/502 and 510/510. Exclude B round 3 from render-event summaries and the middle pair from render deltas. Independent fence observations and display measures retain all blocks. All 18 final-frame Sharp replays exactly matched retained-input blocking replay. No claim of exhaustive pixel checks.

| Metric | B | S97 | X97 |
|---|---:|---:|---:|
| Source returns/s |42.50|41.83|42.50|
| Source GPU ms |23.20|22.90|23.33|
| Wait before draw / host draw / Present ms |0 / 0.52 / 22.87|23.14 / 0.48 / 0.26|0 / 0.47 / 22.96|
| Outstanding at return |3.00|1.72|3.00|
| Mean fence bounds ms |47.03–70.56|17.10–41.22|47.13–70.71|
| Return to estimated completion ms |69.97|30.91|70.12|
| Before wait to estimated completion ms |93.36|54.79|93.56|
| Completion to callback ms |10.25|10.42|10.16|
| External admission wait ms |0|0|20.53|
| Unique submissions/s |42.50|42.08|41.92|
| Positive distinct/s |37.17|37.08|38.08|
| Useful source coverage |87.25%|87.45%|89.22%|
| Display age mean / p50 / p95 / p99 ms |136.38 / 136.27 / 150.08 / 157.82|91.92 / 90.94 / 109.70 / 119.03|139.49 / 139.39 / 154.88 / 160.70|
| Display interval p95 / jitter ms |50.01 / 11.25|47.23 / 11.46|50.00 / 10.81|
| Measured preview GPU intervals per useful ID ms |0.626|0.619|0.603|
| System CPU % |3.54|4.80|3.44|
| Runtime / source working set MiB |223.2 / 80.2|223.6 / 77.7|223.2 / 79.6|
| Reported package W |33.87|33.93|34.08|

**Backlog hypothesis supported under this workload.** B and X97 both had three pending frames. The native calibration also had three. S97 reduced display age by 28.60, 52.84 and 51.95 ms in the three pairs despite counting its wait. In its first block the queue stayed at three, backlog was 63.5 ms and age 130.72 ms. The other five blocks had 1.37–1.53 pending and 23.8–24.9 ms backlog. The eventual delay is sensitive to load relative to the cap. The intervention moved waiting from Present to before drawing and generally drained upstream work. Changing the timing of WGC alone cannot recover that time.

**No demonstrated efficiency win.** S97 source deltas were −1.00, −0.25 and −0.75/s. Its mean fell 1.57% below B and outside B's 42–43 range. Positive deltas −1.50, +1.50 and −0.25/s were small in aggregate. Jitter did not improve. System CPU changed by +4.44, −1.39 and +0.73 percentage points. X97 increased display age in every pair (+2.18, +4.70, +2.44 ms). Positive changes +0.25, +2.75, −0.25/s do not establish a repeatable gain. Retain B with four surfaces as the external research control. No adoption.

GPU intervals include measured strip, input copy, shader and output copy, not compositor work. Calibration strip cost averaged 0.014 ms GPU and marker retirement 0.008 ms host. Additional signaling and observer costs cannot be separated completely. Sparse system CPU and PDH power samples are descriptive only. Optional thermal coverage was insufficient, required emergency monitoring remained active. No per-device energy or thermal clearance claim.

## Deployment and Phase 77

Only the owned renderer can place this timer before draw or expose this completion fence. A user-selectable game cap near a measured sustainable rate is a plausible equivalent to test, with unknown placement and precision. It is not an automatic Intel optimization. The externally available timer, latest-frame drain and bounded GPU retirement cannot remove work already in an arbitrary source queue. No evidence supports queue-priority changes or estimating spare capacity from utilization. Preserve a separate bounded, same-ID future neural lane with no base wait.

**Next test:** keep B and compare a user-selectable fixed cap with a conservative cap recommendation updated only between windows using measured render-completion lag. First check the estimate against owned fence counts during a workload transition. Reject any recommendation that reduces source rate beyond control variation, increases display tails or loses useful IDs. Use passive reporting only when the source does not expose a supported cap or event joins are incomplete. Do not control game processes.

Release builds succeeded. Offline suites 60, 62, 63 and 72–76 yielded 52 passes including eight new tests. Phase 72 lighting expansion skipped for the unavailable Intel sample. Comparisons were regenerated from raw archives after adding interval bounds and summaries.
