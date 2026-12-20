# Benchmarks

## Phase 51 tail latency

The [Phase 50 comparison](../results/comparison_20261220T114636.629766Z/)
preceded the new freshness check. The [tail analysis](../results/native_runtime/detail_tail_20261220T115504.501200Z.json)
joins submitted markers and matching QPC dequeues, including drain for age
and only in-window returns for useful rate. Percentiles use nearest rank.

| Detail cap 30 | Useful/s | Mean / p95 age ms | Input mailbox p95 ms |
|---|---:|---:|---:|
| Reference Q1 | 20.9 | 29.56 / 32.21 | 0.15 |
| Overlap Q1 | 23.8 | 28.98 / 31.46 | 0.14 |
| Overlap Q2 | 29.2 | 30.54 / 44.37 | 12.82 |

Q2 had 38 submissions with two occupied slots. The slowest 15 averaged
14.52 ms waiting for input acquisition and 3.65 ms from ready to output
acknowledgement. Across Q2, request p95 was 17.28 ms, callback-to-retirement
p95 1.06 ms and GPU staging Map p95 1.64 ms. Map is aggregate only.
Queue residence dominates the observed tail difference. The trace cannot
assign all waiting to presenter contention. Of 13 returns over 45 ms, nine
were already over 20 ms old at acquisition. Twelve inputs crossed that
threshold, including three within budget. Median acquisition-to-return
was 22.87 ms. The new gate trades possible drops for avoiding late work.

Q2 averaged 15.58 ms request time, 12.79% system CPU, 37.94% busiest
process NPU engine and 2.33/2.39% capture/presenter GPU engines. Sampled
Python peak was 471,420,928 bytes. Interval SD was 10.73 ms. Admission used
292 of 296 readbacks with no replacements. Both samples matched exactly.
Session package power averaged 15.27 W. Matched-window estimates were
0.528 J/submission or 1.89 submissions/s per watt. These counters cannot
establish available compute capacity or isolate inference energy.

The [new matrix](USAGE.md#performance-matrix) has no live results yet.
Targets are 28/40/50 useful submissions/s at caps 30/45/60 respectively,
mean age below 35 ms, p95 below 45 ms, replacements below 5% and exact
sampled pixels. Compare against source delivery, jitter, energy and memory.
Uncapped is exploratory. One fixed-order run cannot establish repeatability.

## Phase 50 demand audit

Reprocessing the [four Phase 49 cases](../results/comparison_20261220T113227.722849Z/)
with `session_report.recover` produced this [offline audit](../results/native_runtime/overlap_audit_20261220T114256.395958Z.json).
Spatial Strict and Phase delivered 20.9 and 28.8 useful submissions/s.
Detail Strict and Phase delivered 17.2 and 20.4/s. These are single cases.

Detail Phase recorded 426 dequeues, 98 pacing skips, 123 missing grants
and 205 readbacks with no replacements. All 205 readback IDs yielded the
same QPC origin after subtracting native relative time from Python dequeue.
For each missing grant, compare its dequeue with the preceding readback's
callback, ready and Present timestamps. 62 preceded callback. **61 were
after ready**, including three before Present, three within the call and
55 after return. At least 58 had passed the presenter's copy acknowledgement
by program order. Waiting for that copy alone cannot explain these losses.
The archive lacks actual grant, acknowledgement and release timestamps.
Delayed consumer wakeup, publication and scheduling shares remain unknown.
Rejected opportunities are not guaranteed additional useful frames.

Detail Phase mean request was 16.940 ms. Mean/p95 software age was
30.170/32.827 ms, interval population SD 9.679 ms and busiest process NPU
engine 29.24%. The new [controlled comparison](USAGE.md#controlled-overlap-benchmark)
is unmeasured. Compare A/B for grant timing and B/C for concurrency.
Require at least 28 useful submissions/s, mean age below 35 ms, p95 below
45 ms, fewer than 5% replaced readbacks and exact sampled verification.
Check output drops, jitter and resource costs too. A single ordered run
cannot establish repeatability.

Package joules per useful submission estimate mean sampled in-window
package watts times elapsed seconds divided by useful returns. Require
at least two readings and positive power throughout the sampled window.
This is a package proxy subject to counter and sampling error. It cannot
isolate NPU energy. Working set growth compares first and last in-window
Python samples. GPU/NPU values are process engine counters, CPU is system-wide.

## Phase 49 throughput audit

Run `python -B research/experiments/audit_pacing.py` from the root to
recompute the [audit](../results/native_runtime/pacing_audit_20261220T112150.599502Z.json)
from the [uploaded records](../results/comparison_20261220T111349.386741Z/).
Both strict-cap sessions completed. Historical measurements only.

| Ten-second measurement | Spatial | Detail |
|---|---:|---:|
| Dequeues / useful returns per second | 54.4 / 22.6 | 53.4 / 18.2 |
| Skipped before GPU copy or readback | 318 | 351 |
| Mean software age ms | 0.908 | 30.307 |
| System CPU % | 5.63 | 11.19 |

Spatial has 544 dequeues and 226 submissions but no per-return trace.
Its age is the native aggregate. Detail joins all 183 markers to the
presenter's QPC dequeues. One return missed the measurement end. Of 182
in-window returns, 177 took at most 33.33 ms. All returns give a mean
interval of 54.645 ms (population SD 8.937). Mean submission-to-callback
was 17.025 ms and postprocessing 3.096 ms. The busiest process NPU
engine averaged 25.94%. All 183 readbacks reached inference with zero
replacements. Neither submission counts nor age measure game FPS or scanout.
The Detail thermal screen reports insufficient coverage.

**Confirmed timing loss.** Strict Detail starts its 33.333334 ms period
at host acquisition, already 5.741 ms after dequeue on average. It requests
the next readback only after expiry. Across 182 transitions the next chosen
dequeue arrived another 15.676 ms after this gate on average. This accounts
for about 54.75 ms between selected dequeues. Mean acquisition-to-ready
was 21.878 ms. All 182 predecessors were ready within one period of
dequeue and 181 had even returned from Present before the acquisition gate.
Q2 cannot advance that gate. Preparing another frame earlier could overlap
readback but risks older frames and invalidates the single retired-buffer
duplicate check. Retain Q1 until new traces show a capacity problem.

**Unresolved attribution.** Successive Detail dequeue IDs advanced by
two 39 times, three 117 times and four 26 times. At perfect 60 Hz the
second tick precedes Detail's delayed gate. Spatial's strict gate starts
at dequeue, so a slightly early second tick also fails. Neither archive
contains rejected timestamps. IDs count WGC dequeues, not source paints.
Median intervals were 16.761/16.785 ms and p95 about 33 ms, inconsistent
with assuming uninterrupted 60 Hz. Exact missed ticks, coalescing, cap
rounding, focus, presenter and scheduler wake delays cannot be separated.
No improvement is established. Test [the four cases](USAGE.md#phase-pacing)
before considering adoption.

## NPU Detail feasibility

Rechecking the two [raw Q1](../results/external_window_20261218T154148.231750Z_1f4684/)
and [Q2](../results/external_window_20261218T154413.737365Z_06544d/) sessions
confirmed 723/971 (74.46%) and 509/876 (58.11%) replacements. Total
submissions divided by capture duration give 13.73 and 18.76/s. See
[recovery](#silksong-recovery) for the stricter in-window rates.

The pinned graph costs 1,600 + 18,432 + 1,152 convolution MACs per input
pixel. The middle layer accounts for 87%. Reducing just the prediction
branch from 720p to 360p changes the estimate from 19.523 to 4.881 GMAC.
The output BGR payload falls from 11,059,200 to 2,764,800 bytes.
Detail explicitly retains 15,436,800 bytes plus a 2,764,800-byte source
per slot, excluding IPC, snapshots, library scratch and device storage.
These are logical sizes, not measured bandwidth or speedups.

Run `python -B research/experiments/detail_quality.py` for the
[offline quality check](../results/native_runtime/detail_quality_20261220T105502.653692Z.json).
Five 144x96 center crops were reduced to 96x64. The Phase 31 software
evaluator ran the trained weights at 48x32. Both variants used OpenCV
linear resize as a display proxy. Mean BGR PSNR rose from 28.497 to
29.110 dB and mean SSIM from 0.85684 to 0.86436. Both increased on all
five crops. Zero pixels differed from the blend oracle. This small sample
cannot establish temporal quality, DXGI filtering or gameplay benefit.

All targets remain unverified on hardware. For each completed comparison
inspect mean request time below 15 ms, postprocessing below 5 ms, dequeue
to Present return below 40 ms and replacements below 15% of readbacks.
Also examine tail latency, unused readbacks, CPU, memory, power and useful
submissions. Spatial has no inference or readback denominator. The two
paths differ in multiple stages and order is fixed. No causal timing or
energy conclusion follows from one pair. Keep Spatial as the menu default.

## Silksong recovery

[Recovered session summaries](../results/native_runtime/silksong_recovery_20261220T101737Z.json)
from December 18, 2026. Both used 1280x720 RGB24, NPU.0 ESPCN,
2560x1440 reconstruction and 1920x1080 presentation. Both stopped on
emergencies. Different caps and depths preclude isolating either effect.

| Observed metric | 15:41:48 UTC Q1 uncapped | 15:44:13 UTC Q2 cap 30 |
|---|---:|---:|
| Capture seconds | 17.991 | 19.511 |
| Captured, read back and published (each) | 971 | 876 |
| Capture and readback rate (each/s) | 53.97 | 44.90 |
| Unused readbacks (replaced) | 724 (723) | 509 (509) |
| Accepted / completed / submitted | 247 / 247 / 247 | 367 / 366 / 366 |
| Completed per capture second including drain | 13.73 | 18.76 |
| In-window submissions (per second) | 246 (13.67) | 365 (18.71) |
| Mean mailbox / preprocessing ms | 8.69 / 7.62 | 7.66 / 6.26 |
| Request mean / p95 ms | 41.46 / 48.78 | 41.03 / 48.66 |
| Mean postprocessing ms | 21.95 | 23.32 |
| Mean dequeue to ready ms | 85.24 | 84.79 |
| Dequeue to Present return mean / p95 ms | 93.05 / 106.94 | 93.53 / 113.28 |
| System CPU / process busiest NPU engine % | 27.74 / 50.27 | 30.23 / 66.73 |
| Capture / presenter busiest GPU engine % | 4.00 / 1.96 | 3.58 / 2.80 |
| Peak sampled Python working set bytes | 526807040 | 867815424 |
| PDH package W / peak ACPI zone °C | 37.23 / 95.05 | 38.46 / 98.05 |

Q1 recorded both Python emergency and native thermal stop. Their order
is unknown. Q2 recorded native thermal stop (exit 4), with one unfinished
request and terminal confirmation after unsupported cancellation. Both
presenters finished. Each returned once after the capture window. Only
returns within the half-open QPC interval count toward useful rate.
Completion timestamps were insufficient to filter processed totals.
Request time includes submission through callback. Overlapping stages
cannot be summed. No game render rate, physical display latency, whole-GPU
load, core temperature, throttling state or attributable energy is established.
Historical CPU topology is unknown. The user reports HT now disabled.

Request time exceeded the 33.33 ms frame budget on average. Reconstruction
and unused readbacks also cost work. Spatial removes these application
steps by design. Its actual benefit remains [untested](GAMING_TESTS.md).
On orderly interruption the supervisor retains bounded samples and joins
available child records in metrics.json. Missing data remains null. A hard
process kill can still prevent final writes.

## Phase 43 sensor identity

**BLOCKED**. Automatic approval review declined A pending evidence that the
previous emergency had cleared. A [single passive read](../results/native_runtime/thermal_identity_20261218T131704.544784Z.json)
on 2026-12-18 found a current emergency. No A or B window ran. Live FPS,
latencies, drops, load resources, pixel equality and percentage changes
remain unavailable. Production defaults are unchanged.

| SM2 source | Group / reading ID | Current value |
| --- | --- | --- |
| DTS CPU Package | 2 / 16777726 | 78 C |
| DTS Core Max | 2 / 16777727 | 74 C |
| Enhanced CPU Package | 3 / 16777220 | 102 C |
| Enhanced CPU Package Power | 3 / 83886080 | 26.31 W |

The 14-core mean was 70.71 C and ACPI maximum 87.05 C. P-cores 8-11 and
package/ring reported throttling. Critical flags were false. The Enhanced
temperature crossed the independent 95 C boundary. Both package readings
were current type 1 Celsius fields in SM2 poll 1797599822, not historical
maxima. Phase 42 lacked group IDs, so its 101 and 75 C readings cannot be
assigned retrospectively. The physical reason for the discrepancy is unknown.

Windows PerformanceCounter.CounterHelp for Energy Meter / RAPL_Package0_PKG /
Power confirms interval-average milliwatts. Dividing by 1000 gave 37.66 W.
Host collection began at Unix 1797599824.780 s, roughly 2.78 seconds after
the integer SM2 poll timestamp. SM2 type 5 reports watts. The sampling
intervals were not synchronized. Neither this pair nor Phase 42's 90.92
and 20.59 W establishes calibration or workload power. Passive CPU usage
was 13.33% and working set 24,760,320 bytes.

Release capture, presenter and both color targets built. Software suites
passed 57 and 41 tests with the [existing commands](CODE_AUDIT.md#phase-41-thermal-policy).

## Phase 42 controlled NPU comparison

**BLOCKED** at revision `615553d`. The [control attempt](../results/native_runtime/stability_20261218T131050.468901Z/10s_640_q1_cap30/attempt.json)
used [command A](USAGE.md#phase-39-qualification-commands) for the controlled
60 Hz source, 640x360 to 1280x720, fixed Q1, cap 30 and 10 seconds.
The [single preflight sample](../results/native_runtime/stability_20261218T131050.468901Z/10s_640_q1_cap30/cooldown.json)
triggered the 95 C emergency stop before fixture launch. No retry, B or BA.

| Preflight only | A | B |
| --- | --- | --- |
| Core average / maximum, C | 72.93 / 99 | Unavailable |
| Package sensors / ACPI maximum, C | 101 and 75 / 88.05 | Unavailable |
| Current SM2 throttling | P-cores 8 to 11 and package/ring | Unavailable |
| Process working set / system RAM used, bytes | 77,127,680 / 12,317,085,696 | Unavailable |
| PDH / SM2 package watts | 90.92 / 20.59 | Unavailable |

Temperature triggered the stop independently of throttling. The two power
sources disagree. CPU utilization and fan RPM were unavailable. No in-window
submissions, postprocessing distribution, request latency, software age,
mailbox wait, drops, pacing or workload resource samples exist for either arm.
No percentage change or bottleneck can be established. NPU discovery did
not verify live execution, exact pixels, ordering or child shutdown.
Keep OpenCV as default.

## Phase 41 measurement policy

Earlier stops and rate reductions describe the policy in effect at collection.
For new runs use the [current watchdog and classification rules](ENGINEERING_WORKFLOW.md#experiment-gates).
The cleanup used software tests and a Release build only. No live timing or readiness change follows.

## 720p RGB24 qualification

On 2026-12-18 the [control attempt](../results/native_runtime/stability_20261218T092933.045981Z/10s_640_q1_cap30/attempt.json)
stopped at the first [passive sample](../results/native_runtime/stability_20261218T092933.045981Z/10s_640_q1_cap30/cooldown.json).
The command was `python -B experiments/tests/validate_stability.py --screen control --build build/Release --output-dir results/native_runtime`.
Python 3.14.7 and OpenVINO 2026.5.1 were installed. The original ONNX SHA-256
matched the [pinned provenance](../artifacts/espcn_x2/provenance.json).
Requested settings were fixed Q1, 30 admissions/s, a controlled 60 Hz
640x360 source, 1280x720 borderless output and ten seconds on NPU.

SM2 was unavailable (WinError 2) despite a running HWiNFO process.
The ACPI maximum of 76.05 C also exceeded the 75 C start limit. CPU
temperature and throttling were unknown. The passive sample reported
13,485,195,264 bytes system RAM in use and 77,172,736 bytes process
working set. CPU utilization was unavailable and the raw zero watt
reading was unverified. No workload ran and there was no retry. Direct
BGR was skipped. Useful FPS, latency, frame age, drops, load resources,
output equivalence and performance changes remain unmeasured.

## Comparison eligibility after the thermal audit

Use the [audit and qualification procedure](../research/OPTIMIZATION_SUMMARY.md).
Compare completed, correct runs under matched settings and report coverage
and throttling alongside the measurements. Missing optional data limits
attribution. Aborted runs provide diagnostics only. The phase 24-31 review found no qualified
live speedup. This audit ran software checks and Release builds only.

## CPU color memory comparison

[Untimed software verification](../results/native_runtime/color_verify_20261217T191009.393390Z.json)
used two changing seeded frames per shape, gradients, high-contrast stripes,
clipping extremes and half-code luma inputs. Native packing used 28 bytes of
padding per row. Both mailbox formats reproduced the original BGR bytes.
Live and scratch-reuse reconstruction each matched the separate sequential
postprocess on synthetic luma. Each deliberately altered pixel was detected.

| Input → output | Control bytes per slot | Reuse bytes per slot | Saved bytes | Changed pixels |
|---|---:|---:|---:|---:|
| 640×360 → 1280×720 | 35,020,800 | 23,961,600 | 11,059,200 | 0 |
| 960×540 → 1920×1080 | 78,796,800 | 53,913,600 | 24,883,200 | 0 |
| 641×361 → 1282×722 | 35,172,952 | 24,065,704 | 11,107,248 | 0 |

Explicit retained array and tensor storage fell **31.58%** excluding source,
the shared LUT and validation buffers. Both paths allocate zero additional
explicit per-frame image scratch bytes. Library temporaries, allocator overhead,
process memory and physical memory traffic were not measured. Capture needs
three packed buffers totaling nine bytes per input pixel in either format.

The [single timing preflight](../results/native_runtime/color_timing_20261217T191030.392227Z.json)
recorded **53 °C core average**, core max 57 °C, package 58 °C and ACPI
67.05 °C. HWiNFO reported throttling, so the guard stopped before warm-up.
No latency mean, p50, p95, p99, speed change or relationship between throttling
and performance can be estimated. No live throughput or energy claim follows.

Reproduction from the repository root on Windows

```powershell
cmake --build build --config Release --target native_window_capture capture_color_test
python -B research/experiments/color_memory.py --verify
python -B -m unittest discover -s experiments/tests
python -B -m unittest discover -s research/experiments
```

The Release build and 30 existing plus 14 research tests passed, including
marker corruption, format mismatch, mapping lifetime, ordinary and early demand.
Actual WGC and inference were excluded. The separate guarded timing command
`python -B research/experiments/color_memory.py` plans one warm-up and 12
alternating paired iterations per shape. It isolates native packing including
the ctypes call, a NumPy copy modeling publication, actual consumer conversion
or copy, and reconstruction excluding preprocessing. At 12 samples nearest-rank
p95 and p99 both select the maximum. No combined candidate was timed.

## Early admission simulation

[One passive check](../results/native_runtime/admission_gate_20261217T185824.143242Z.json)
stopped on HWiNFO throttling at 84 °C Core Max and 82 °C package. No matched
device run started. There are no measured FPS, latency or power deltas.

`python -B research/experiments/admission_simulation.py` writes a new
[simulation record](../results/native_runtime/admission_sim_20261217T190103.986004Z.json).
Each policy sees the same 54 two-second schedules, crossing 30/60/120 Hz
sources with 30/45/60 caps, depths 1/2 and three service profiles.
Each profile receives 2,520 frames across its 18 cases.

| Simulated service | Control accepted | Early accepted | Readbacks skipped |
|---|---:|---:|---:|
| 14 ms | 1440 | 1360 | 1160 |
| 52 ms | 963 | 843 | 1677 |
| 14 ms with consumer stalled from 500 to 900 ms | 1156 | 1084 | 1428 |
| Total | 3559 | 3287 | 4265 |

The control models 7,560 readbacks, conversions and publications each,
versus 3,295 each with early admission. At 18,000 virtual ticks per second
the model checks capacity before coincident arrivals. Slots have independent
service times and drain in order. Every completion assumes a successful
submission. No driver, presentation contention, OS wakeup jitter, mutex
failures or GPU cost is modeled. Waiting for a fresh surface can miss a
processing opportunity. Keep the control default pending safe device evidence.

The recorded runs used an Intel Core Ultra 5 125H system with Intel Arc
integrated graphics and Intel AI Boost, Python 3.14.7, and OpenVINO 2026.5.1.
Each result below links to its timestamped JSON. The reported rates and
latencies describe repeated inference on a synthetic FP16 CNN.

## Measurement methodology

- **Hardware probe.** Times NPU compilation and the first blocking inference
  call separately. Request creation and the NumPy output check are outside
  the inference timer. This one call can include first-use overhead.
- **NPU stress test.** Separately records initialization, compilation, and
  warm-up. The timed interval starts before the first measured submission
  and ends after the drain. Throughput divides all timed-phase completions
  by that elapsed interval, so it includes requests completed during the drain.
- **Parallel benchmark.** Compiles each device once and warms up the active
  queues before each scenario. The three scenarios run in sequence, with
  standalone GPU first, standalone NPU second, and both devices last. The
  concurrent workers share a start time and deadline. Throughput divides
  callbacks received within that window by its duration. The JSON records
  completions after the deadline separately. This accounting also applies to
  the two standalone scenarios in the parallel benchmark.

Both asynchronous tests measure host-observed latency from submission after
an idle request slot is available to the completion callback. This interval
can include runtime queueing and host callback scheduling. The mean uses the
accumulated elapsed times. The p50, p95, and p99 use the nearest rank
in a histogram with 0.1 ms buckets and report the upper edge of the selected
bucket. A percentile whose rank falls in the overflow bucket at 10 seconds
or more is reported as `null`. Parallel results use only in-window callbacks
for these latency statistics.

Parallel degradation compares each device with its own standalone baseline
in the same JSON. Throughput degradation is
`100 × (1 − concurrent / standalone)`. Latency degradation is
`100 × (concurrent / standalone − 1)`. Positive values indicate worse
performance. The table values below are rounded from the JSON.

## NPU request-count calibration

One run per request count, using 224 × 224 input and a 5-second submission
window on `NPU.0`.

| Requests | Completed | Throughput (req/s) | Mean (ms) | p95 (ms) | Result |
|---:|---:|---:|---:|---:|---|
| 1 | 7,183 | 1,436.49 | 0.654 | 0.9 | [JSON](../results/npu_stress_20261211T085101.098369Z_95ef2f10.json) |
| 2 | 11,232 | 2,245.85 | 0.824 | 1.1 | [JSON](../results/npu_stress_20261211T085107.877534Z_a585b81c.json) |
| 4 | 22,584 | 4,516.08 | 0.849 | 1.0 | [JSON](../results/npu_stress_20261211T085114.316943Z_48ed3315.json) |
| 8 | 19,664 | 3,931.33 | 1.990 | 2.2 | [JSON](../results/npu_stress_20261211T085120.695150Z_e57fe832.json) |

Four requests gave the highest observed throughput among the tested depths.

## Parallel GPU and NPU comparison

The two saved default-configuration runs used 224 × 224 input, four requests
per device, and a 10-second measurement window per scenario. In the table
each metric is shown as standalone → concurrent for the same device.

| Run | Device | Throughput (req/s) | Mean (ms) | p95 (ms) | Throughput drop | Mean increase | p95 increase |
|---|---|---:|---:|---:|---:|---:|---:|
| [09:16 UTC](../results/parallel_benchmark_20261211T091601.716253Z_c2131e3f.json) | GPU.0 | 2,034.0 → 1,862.1 | 1.933 → 2.098 | 2.5 → 2.7 | 8.45% | 8.53% | 8.00% |
| 09:16 UTC | NPU.0 | 5,631.8 → 3,869.1 | 0.691 → 0.993 | 1.0 → 1.1 | 31.30% | 43.72% | 10.00% |
| [09:21 UTC](../results/parallel_benchmark_20261211T092127.578595Z_d18ea70e.json) | GPU.0 | 2,096.3 → 1,983.0 | 1.875 → 1.940 | 2.1 → 2.2 | 5.40% | 3.44% | 4.76% |
| 09:21 UTC | NPU.0 | 5,564.8 → 3,821.9 | 0.699 → 0.961 | 0.8 → 1.1 | 31.32% | 37.48% | 37.50% |

The NPU throughput drop was similar across the two recorded runs. The latency
percentages varied, including from a 0.8 ms standalone p95 in the second NPU
run versus 1.0 ms in the first. These are two observations with fixed
scenario order and 0.1 ms p95 resolution.

### Earlier 640 × 360 and 1024 × 576 runs

These runs used four requests per device and 10 seconds per scenario.
Each metric is shown as standalone → concurrent for the same device.

| Resolution | Device | Throughput (req/s) | Mean (ms) | p95 (ms) | Throughput drop |
|---|---|---:|---:|---:|---:|
| [640 × 360](../results/parallel_benchmark_20261211T113508.793100Z_fa24f2c0.json) | GPU.0 | 712.4 → 650.2 | 5.572 → 6.112 | 6.5 → 6.8 | 8.73% |
| 640 × 360 | NPU.0 | 1,045.4 → 708.9 | 3.803 → 5.605 | 3.9 → 6.0 | 32.19% |
| [1024 × 576](../results/parallel_benchmark_20261211T113558.712932Z_f4e37e6a.json) | GPU.0 | 249.7 → 205.5 | 15.959 → 19.402 | 17.2 → 20.9 | 17.70% |
| 1024 × 576 | NPU.0 | 446.6 → 310.7 | 8.921 → 12.823 | 9.6 → 13.9 | 30.43% |

### CLI smoke test

The [smoke-test JSON](../results/parallel_benchmark_20261211T103043.812325Z_a7ec8ad4.json)
records a separate 192 × 128 run with two requests per device and a 1.5-second
window per scenario. All three scenarios completed with those CLI settings.
Metrics are shown as standalone → concurrent for each device.

| Device | Throughput (req/s) | Mean (ms) | p95 (ms) | Throughput drop |
|---|---:|---:|---:|---:|
| GPU.0 | 3,150.67 → 2,886.67 | 0.605 → 0.649 | 0.8 → 0.9 | 8.38% |
| NPU.0 | 5,398.67 → 3,681.33 | 0.349 → 0.500 | 0.6 → 0.8 | 31.81% |

## Windows telemetry validation

The [telemetry-off run](../results/parallel_benchmark_20261211T115848.200466Z_abf2f33b.json)
and [adapter-matched telemetry run](../results/parallel_benchmark_20261211T120113.940557Z_48073e8a.json)
used 1024 × 576 input, four requests per device, and 10 seconds per scenario.
Each metric shows telemetry off → on. The percentage column uses the off run
as the baseline.

| Scenario | Device | Throughput (req/s) | Throughput change | Mean (ms) | p95 (ms) |
|---|---|---:|---:|---:|---:|
| GPU only | GPU.0 | 254.6 → 241.0 | −5.34% | 15.652 → 16.524 | 17.0 → 18.7 |
| NPU only | NPU.0 | 453.9 → 447.7 | −1.37% | 8.776 → 8.891 | 9.0 → 9.6 |
| Concurrent | GPU.0 | 201.9 → 194.2 | −3.81% | 19.740 → 20.511 | 21.6 → 22.9 |
| Concurrent | NPU.0 | 315.0 → 306.8 | −2.60% | 12.633 → 12.960 | 14.0 → 14.1 |

The enabled run retained nine samples per scenario, at roughly one through
nine seconds. The table reports means of valid samples for each metric.

| Scenario | System RAM (GiB) | Process working set (MiB) | System CPU (%) | GPU engine (%) | NPU engine (%) | Package power (W) | ACPI zone (°C) |
|---|---:|---:|---:|---:|---:|---:|---:|
| GPU only | 11.72 | 669.99 | 18.65 | 98.38 | 0.00 (9/9) | 34.17 | 72.05 |
| NPU only | 11.43 | 354.39 | 10.80 | 0.00 | 99.95 (7/9) | 34.21 | 78.05 |
| Concurrent | 11.46 | 356.27 | 24.25 | 97.81 | 99.87 (6/9) | 41.22 | 82.38 |

The engine values describe the busiest engine for the benchmark process on
each matched adapter. The NPU-only and concurrent windows contained two
and three missing NPU readings, respectively. Those readings were saved as
`null` and omitted from the means. The zero in the GPU-only NPU column
comes from valid zero-activity samples. The greatest observed ACPI zone
temperature was 91.05 °C during concurrent execution.

The [initial counter-discovery run](../results/parallel_benchmark_20261211T115919.995510Z_9bc4b228.json)
is preserved. That run collected the process-wide GPU Engine counter before
adapter IDs were matched. Windows exposed multiple adapters through that set,
so use the adapter-matched result for device-specific utilization.

The paired runs show a throughput difference of 1.37% to 5.34% with
monitoring enabled. Each mode ran once for the comparison, with fixed
scenario order and uncontrolled background load and thermal conditions.
The experiment does not isolate the sampler's overhead.

## Portable model validation

Both exported FP16 IRs were reloaded and verified on `NPU.0` with
OpenVINO 2026.5.1. Each output has 48 elements. A value passes when
`abs(actual - reference) <= 0.0001 + 0.005 × abs(reference)`.

| Resolution | Max absolute error vs CPU reference | Max absolute error vs original NPU graph | Elements outside tolerance |
|---|---:|---:|---:|
| 224 × 224 | 1.52587890625 × 10⁻⁵ | 0 | 0/48 |
| 1024 × 576 | 3.814697265625 × 10⁻⁶ | 0 | 0/48 |

All eight artifact SHA-256 hashes matched a second export in the same
environment. Git preserves the published artifact bytes across checkouts.
A fresh export with other runtime versions or hardware may produce different
bytes. The [manifest](../artifacts/benchmark_model/manifest.json) records
the validation and individual hashes. The exporter ran its CPU reference
and NPU round-trip validation through Python. The C++ experiment below
uses those same exported files and references.

## Native C++ first-inference validation

The [initial run](../results/native_validation_20261211T131144.961460Z.json)
and [repeat run](../results/native_validation_20261211T131251.909638Z.json)
used OpenVINO 2026.5.1, the published FP16 fixtures, and the `LATENCY`
hint. Each case made one synchronous inference. The table shows initial →
repeat timings. The maximum absolute error was the same in both runs.

| Resolution | Execution device | Compilation (ms) | First inference (ms) | Max absolute error vs CPU reference | Elements outside tolerance |
|---|---|---:|---:|---:|---:|
| 224 × 224 | GPU.0 | 338.501 → 234.872 | 3.647 → 2.320 | 9.765625 × 10⁻⁴ | 0/48 |
| 224 × 224 | NPU.0 | 431.375 → 25.845 | 136.535 → 4.077 | 1.52587890625 × 10⁻⁵ | 0/48 |
| 1024 × 576 | GPU.0 | 1169.312 → 45.422 | 12.719 → 5.108 | 9.765625 × 10⁻⁴ | 0/48 |
| 1024 × 576 | NPU.0 | 448.756 → 4.911 | 27.901 → 10.795 | 3.814697265625 × 10⁻⁶ | 0/48 |

Compilation timing covers the `compile_model()` call. First inference
timing covers the blocking `infer()` call after request creation and input
binding. Model and fixture I/O and output comparison are outside both
timers. The runs used no warm-up or cache reset. The timings can reflect
runtime initialization and existing caches, so the two observations
describe first-call behavior in the recorded runs. They provide no
steady-state throughput or language-performance comparison.

## Matched C++ and Python comparison

The native Release target and Python's `--published-ir` mode used the
same FP16 IR, input fixture, OpenVINO 2026.5.1 build, throughput hint,
and four-request hint and pool depth. At each resolution, two repeats per
language covered standalone GPU, standalone NPU, and concurrent GPU + NPU
with five seconds per scenario. Language order was reversed for the second
repeat at each resolution. Benchmark telemetry was disabled.

An external Windows PDH monitor polled the ACPI thermal zone roughly once
per second. After each run the next start required at least 15 seconds of
cooldown and a reported zone temperature of 75 °C or below. The stop
conditions were a reported throttle reason, a passive limit below 100%,
a temperature at or above 95 °C, or unavailable safety readings. The
temperature cutoffs were chosen for this comparison. ACPI zone
temperature is a platform reading with limited temporal and sensor
coverage. [Microsoft thermal zone counters](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/examples--requirements-and-diagnostics)

Both languages count callbacks that enter within the shared measurement
window, record latency from submission after a slot is available, and
exclude warm-up, compilation, and drain from performance totals. The
implementations still differ in request dispatch, callback delivery,
thread synchronization, and binding overhead. Short runs, cache state,
and hardware variation can affect the comparison.

The [comparison record](../results/native_python_comparison_20261211T134043.774347Z.json)
lists the eight raw result files in execution order, along with the
thermal readings and cooldown intervals. All eight runs completed. The
seven cooldowns lasted 15.0–17.0 seconds, starting temperatures were
63.05–69.05 °C, and the highest sampled zone temperature was 87.05 °C.
The monitor reported no thermal warnings.

Each metric shows Python → C++, using the arithmetic mean of two runs.
The p95 column averages the two reported p95s. Throughput change uses
the Python mean as its baseline.

| Resolution | Scenario and device | Throughput (req/s) | Mean (ms) | p95 (ms) | C++ throughput change |
|---|---|---:|---:|---:|---:|
| 224 × 224 | GPU standalone | 2124.6 → 2182.7 | 1.856 → 1.815 | 2.20 → 2.15 | +2.73% |
| 224 × 224 | NPU standalone | 5807.2 → 5813.8 | 0.675 → 0.682 | 0.80 → 0.80 | +0.11% |
| 224 × 224 | GPU concurrent | 1916.2 → 1965.4 | 2.045 → 2.026 | 2.40 → 2.50 | +2.57% |
| 224 × 224 | NPU concurrent | 3896.8 → 3928.9 | 0.990 → 1.008 | 1.15 → 1.15 | +0.82% |
| 1024 × 576 | GPU standalone | 216.0 → 206.8 | 18.469 → 19.293 | 19.70 → 20.90 | −4.26% |
| 1024 × 576 | NPU standalone | 450.7 → 451.3 | 8.836 → 8.841 | 9.00 → 9.00 | +0.13% |
| 1024 × 576 | GPU concurrent | 185.9 → 180.2 | 21.447 → 22.113 | 22.50 → 23.10 | −3.07% |
| 1024 × 576 | NPU concurrent | 312.7 → 314.2 | 12.739 → 12.706 | 13.35 → 13.40 | +0.48% |

The C++ GPU throughput mean was higher at the smaller resolution and lower
at the larger resolution. The ordering of standalone GPU throughput also
reversed between the two pairs at each resolution. NPU throughput means
were within 1% at both resolutions. These observations describe the two
implementations on the tested machine.

## GPU and NPU interoperability and host staging

The [initial run](../results/native_interop_20261211T141201.763634Z.json)
and [repeat run](../results/native_interop_20261211T141230.777173Z.json)
used OpenVINO 2026.5.1, Intel Arc driver 32.0.101.9175 as reported by
Windows CIM, and Intel AI Boost driver value `1005600` as reported by
OpenVINO. GPU inference ran on `GPU.0` and NPU inference on `NPU.0`.
Both runs reported the same capability outcomes.

| Probe | Observed result |
|---|---|
| Default remote contexts | GPU OpenCL context and queue. NPU Level Zero context. |
| Shared D3D12 buffer | Created a 64 KiB default-heap buffer and NT handle on the matching DXGI adapter. D3D12 reported UMA and reported cache-coherent UMA as false. |
| Same NT handle on both devices | GPU accepted `BUFFER_FROM_HANDLE`. NPU `SHARED_BUF` returned `ZE_RESULT_ERROR_INVALID_ARGUMENT` (`0x78000004`). The device-to-device proof was skipped. |
| Same page-aligned host allocation | Both accepted `CPU_VA` and inferred correctly from two changing patterns. This verifies shared host input. |
| Alternate paths | D3D11 surfaces, GPU USM tensors, mapped files, and D3D12 cross-adapter heaps were unverified. |

The baseline used FP16 NCHW RGB tensors, three warm-up frames, and 24
timed frames per resolution in each run. All 27 staged frames and all
27 final outputs matched exactly at each resolution in both runs.
Values are call durations in milliseconds, shown as initial → repeat.

| Resolution | Bytes per frame | GPU → host mean / p95 | Host → NPU mean / p95 | GPU inference mean | NPU inference mean |
|---|---:|---:|---:|---:|---:|
| 640 × 360 | 1,382,400 | 0.263 / 0.377 → 0.278 / 0.458 | 0.064 / 0.088 → 0.081 / 0.132 | 1.299 → 1.351 | 2.986 → 2.709 |
| 1280 × 720 | 5,529,600 | 0.701 / 0.801 → 0.663 / 0.831 | 0.370 / 0.462 → 0.358 / 0.517 | 1.817 → 1.876 | 7.702 → 7.863 |

The JSON records allocation and request setup outside the measured
loop, plus compilation, inference submission, and inference wait.
Allocation time measures the allocation calls. Runtime initialization,
cache state, and lazy memory setup can affect the timings. Transfers
are blocking API calls. The host-to-NPU destination is a Level Zero
host allocation used as NPU input, and the measurements do not
isolate physical DMA or driver-internal copies. They provide no
evidence of GPU/NPU zero-copy or graphics-pipeline performance.

## ESPCN 2× still-image super-resolution

The [320 × 180 run](../results/upscaling_20261211T144427.340586Z_27d61ce0/metrics.json)
and [640 × 360 run](../results/upscaling_20261211T144429.134651Z_293e9adc/metrics.json)
used the Apache-2.0 [ESPCN 1.0.0 ONNX release](../artifacts/espcn_x2/provenance.json)
with OpenVINO 2026.5.1. Both compiled and inferred on `NPU.0` and `GPU.0`
with FP32 input and output tensors. No operation in the statically
shaped graphs blocked compilation for either tested resolution.
The unreshaped dynamic NPU graph failed compilation with
`ZE_RESULT_ERROR_INVALID_ARGUMENT` and a negative shape dimension bound.
The experiment reshapes the OpenVINO graph in memory for each input.

The two fixtures are purpose-built synthetic images with gradients,
colored shapes, edges, and fine patterns. The inputs are bicubic
downsamples of their known 2× references. PSNR uses full-frame 8-bit
color, and SSIM averages channel scores over valid 11 × 11 Gaussian
windows. Bicubic times cover the resize. Device totals cover
preprocessing, synchronous inference, and postprocessing. Decoding,
encoding, compilation, three warm-ups, and numerical and quality checks
are outside the 12 timed samples. Results record raw samples and p50/p95.

| Input → output | Method | Pre (ms) | Inference (ms) | Post (ms) | Total mean / p95 (ms) | PSNR (dB) | SSIM |
|---|---|---:|---:|---:|---:|---:|---:|
| 320 × 180 → 640 × 360 | Bicubic | — | — | — | 0.704 / 0.753 | 23.95 | 0.8634 |
| 320 × 180 → 640 × 360 | NPU.0 | 0.212 | 4.873 | 3.877 | 8.962 / 9.835 | 26.16 | 0.9089 |
| 320 × 180 → 640 × 360 | GPU.0 | 0.285 | 1.743 | 4.767 | 6.794 / 7.697 | 26.15 | 0.9074 |
| 640 × 360 → 1280 × 720 | Bicubic | — | — | — | 2.432 / 2.746 | 24.72 | 0.9350 |
| 640 × 360 → 1280 × 720 | NPU.0 | 1.020 | 17.831 | 17.492 | 36.343 / 38.292 | 28.73 | 0.9703 |
| 640 × 360 → 1280 × 720 | GPU.0 | 1.138 | 7.314 | 18.939 | 27.391 / 28.971 | 28.73 | 0.9689 |

Against the separate FP32 CPU reference, the maximum absolute normalized
luminance error was 0.001197 and 0.001300 on the NPU and 0.008056 and
0.006574 on the GPU, in resolution order. All four passed the 0.01
absolute limit. The quality scores describe these two synthetic fixtures
and their known degradation. Photographic quality, video, and game
performance remain unmeasured.

## ESPCN color pipeline optimization

The [baseline profile](../results/espcn_color_profile_20261211T150530.777468Z.json)
and [optimized profile](../results/espcn_color_profile_20261211T151032.420988Z.json)
record individual CPU color operations. Each replayed fixed smooth luma
with the same fixture and excluded inference, using 60 samples after
three warm-ups. At 640 × 360 the baseline interleaved chroma copy averaged
4.790 ms and chroma resize averaged 2.718 ms. Separate BGR clipping,
rounding, and casting took 4.529 ms combined. The optimized color path
removed the resize output allocation, and its contiguous chroma resize
averaged 0.735 ms. The YCbCr merge and inverse transform remained the two
largest optimized color operations at 1.806 and 1.566 ms. These profiles
isolated changes in the existing native OpenCV calls and buffer layout.
The experiment uses those optimizations through Python.

The [evaluation record](../results/espcn_pipeline_evaluation_20261211T150842.609048Z.json)
links all four hardware performance runs. Each used 36 samples after
three warm-ups. The baseline ran first at 320 × 180, and the optimized
variant ran first at 640 × 360. All BGR outputs matched pixel-for-pixel.
The table shows **mean / p95** milliseconds, **baseline → optimized**.

| Input | Device | Preprocessing | Inference | Postprocessing | Total |
|---|---|---:|---:|---:|---:|
| 320 × 180 | NPU | 0.145 / 0.170 → 0.253 / 0.295 | 3.821 / 5.043 → 2.674 / 3.224 | 2.917 / 3.497 → 1.047 / 1.341 | 6.884 / 8.295 → 3.974 / 4.489 |
| 320 × 180 | GPU | 0.151 / 0.207 → 0.297 / 0.362 | 1.658 / 1.884 → 1.597 / 1.892 | 3.039 / 3.453 → 1.263 / 1.713 | 4.848 / 5.343 → 3.158 / 3.784 |
| 640 × 360 | NPU | 0.758 / 0.965 → 1.069 / 1.748 | 13.278 / 15.771 → 11.231 / 12.914 | 13.050 / 15.076 → 5.003 / 6.397 | 27.086 / 30.454 → 17.303 / 20.139 |
| 640 × 360 | GPU | 0.910 / 1.104 → 1.198 / 1.627 | 7.135 / 8.753 → 6.571 / 7.473 | 18.195 / 22.571 → 5.676 / 7.109 | 26.241 / 32.339 → 13.445 / 15.338 |

Preprocessing includes extracting the contiguous chroma before inference.
Inference stayed the largest optimized stage. The spread in inference
latency occurred with identical graph and device settings. These runs
provide one process per pipeline and size, so the total differences also
include run-to-run variation.

Retained image workspace including host tensors stayed at 8,755,200 and
35,020,800 bytes for the two sizes. The explicit resize output temporary
fell from 1,843,200 and 7,372,800 bytes to zero. This counts the arrays
owned by the pipeline. OpenCV internals and accelerator allocations are
outside that count. Windows peak process working sets were 309.9 →
311.2 MiB at 320 × 180 and 646.8 → 647.8 MiB at 640 × 360. These
whole-process values include inference plugins, image encoding, and
quality calculations as well as color processing.

## ESPCN quality on reusable scenes

The [fixture manifest](../artifacts/espcn_x2/quality/sources.json) records
source URLs, credits, licenses, crop coordinates, and hashes. Four images
are licensed or public-domain photographs, and the corridor is an
original game-like still. Each 400 × 224 reference was downsampled
with Pillow bicubic to 200 × 112. Scoring used the aligned references
and the same color PSNR and SSIM definitions as the first experiment.
Each measurement used 24 samples after three warm-ups. The
[equivalence results](../results/espcn_quality_equivalence_20261211T151033.097130Z.json)
confirm that both accelerator outputs also matched the original pipeline
pixel-for-pixel on these five inputs.

Each cell shows **PSNR (dB) / SSIM / mean total processing (ms)**.
The [evaluation record](../results/espcn_pipeline_evaluation_20261211T150842.609048Z.json)
links each result directory, which contains the comparison PNGs and the
full timing distributions.

| Scene | Bicubic | ESPCN NPU | ESPCN GPU |
|---|---:|---:|---:|
| Grand Canyon | 20.333 / 0.62464 / 0.198 | 21.200 / 0.71271 / 2.785 | 21.199 / 0.71265 / 2.007 |
| Chelsea fur and whiskers | 33.310 / 0.89530 / 0.147 | 34.051 / 0.91540 / 3.481 | 34.030 / 0.91479 / 2.226 |
| Brick and mortar | 36.691 / 0.97007 / 0.262 | 37.335 / 0.97575 / 3.289 | 37.298 / 0.97514 / 2.108 |
| Astronaut | 29.581 / 0.93034 / 0.195 | 31.915 / 0.94991 / 3.246 | 31.902 / 0.94916 / 2.116 |
| Neon corridor | 23.721 / 0.85327 / 0.245 | 25.111 / 0.88486 / 3.118 | 25.111 / 0.88418 / 1.608 |

ESPCN scored higher on both metrics for all five references. Visual
inspection showed clearer canyon ridges and a sharper helmet rim, while
fine rock grain, whiskers, and mortar detail remained softened. In the
corridor, the HUD borders sharpened, but small text and saturated
one-pixel lines remained smeared. The model learns luminance only, and
chroma still uses bicubic interpolation. The results apply to the five
aligned references and this degradation. They do not measure gameplay,
motion, or quality on other forms of image degradation.

## Offline video upscaling at 30 FPS source rate

The [original fixture](../artifacts/espcn_x2/video/README.md) contains 90
frames at 640 × 360. All three methods decoded the same ordered input
pixels and wrote 90 frames at 1280 × 720 and 30 FPS. The output pixel
hashes matched the frames passed to the encoder. The NPU and GPU runs
reported `NPU.0` and `GPU.0` respectively.

Each stage shows **mean / p95 / p99** milliseconds. The bicubic mode
has a single resize stage. Per-frame total covers decode, resize or
ESPCN processing, and the writer call. Processing throughput includes
stream overhead, checksum work, and writer finalization. Both measures
exclude compilation, three warm-up iterations, and the final verification
pass. The first decode is included, so decoder startup can affect p99.

| Method | Decode | Preprocess | Inference | Postprocess or resize | Encode | Per-frame total | Processing FPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| NPU | 0.549 / 0.7 / 10.4 | 0.996 / 1.9 / 2.0 | 18.269 / 19.7 / 20.4 | 5.066 / 6.2 / 7.5 | 21.960 / 28.7 / 47.3 | 46.848 / 53.4 / 81.3 | 20.49 |
| GPU | 0.682 / 0.9 / 10.8 | 1.505 / 2.3 / 2.7 | 7.699 / 9.3 / 10.3 | 6.946 / 8.5 / 9.2 | 32.341 / 41.1 / 58.2 | 49.182 / 60.0 / 75.5 | 19.55 |
| Bicubic | 0.688 / 0.8 / 12.4 | — | — | 2.322 / 3.7 / 4.4 | 21.632 / 27.9 / 44.7 | 24.645 / 31.8 / 58.6 | 37.59 |

The [NPU](../results/video_20261211T152214.311778Z_npu_633fce6b/metrics.json),
[GPU](../results/video_20261211T152220.058381Z_gpu_8b5eaaa0/metrics.json),
and [bicubic](../results/video_20261211T152226.092364Z_bicubic_d0e73d6c/metrics.json)
results include resource samples. The Windows monitor collected four,
four, and two in-window samples, respectively. Mean process working
sets were approximately 313, 375, and 199 MiB, and mean system CPU
utilization was 14.1%, 18.3%, and 12.9%. The highest sampled ACPI zone
temperature was 80.05 °C. Endpoint temperatures differed between runs,
and engine counters describe the busiest matched process engine.

FFV1 encoding dominated these short runs. The GPU had shorter inference
latency and a longer encoder call in its single run. These measurements
depend on the codec, content, and host conditions. They do not establish
a general device ranking or live-processing performance.

### Frame order and temporal consistency

The [validation record](../results/video_validation_20261211T152300.774604Z.json)
confirms that all 90 binary frame markers matched the reference in order
and that every low-resolution input frame matched the 2× area downsample
of the reference. PSNR and SSIM use the decoded color output on all
90 frames. Temporal error is the mean absolute difference between the
output and reference signed grayscale frame differences, over all 89
adjacent pairs. Lower temporal error means frame-to-frame changes are
closer to the reference for this fixture.

| Method | Mean PSNR (dB) | Mean SSIM | Temporal error (8-bit grayscale levels) |
|---|---:|---:|---:|
| NPU | 38.38726 | 0.97769 | 0.17353 |
| GPU | 38.37931 | 0.97741 | 0.17678 |
| Bicubic | 36.06872 | 0.97559 | 0.24727 |

The ESPCN circle outline tracked the reference more closely in the
representative view. Thin grid lines and small glyphs still show
softening. The metric is frame-aligned and includes both motion and
changes to the frame markers. This synthetic clip does not establish
temporal quality on natural footage, cuts, or camera shake.

## Asynchronous NPU video processing

Experiment 07 compares the sequential ESPCN control with bounded
queues using the same original 90-frame, 640 × 360, 30 FPS fixture and
1280 × 720 output. The sequential control reproduces experiment 06's
synchronous model and color path with encoding switched off. All runs
use the same pinned ESPCN weights and the NPU latency hint. Compilation,
buffer setup, three warm-up passes per request, and the verification
decode are outside the processing window.

Throughput counts completed frames over wall time, including pipeline
overhead, checksums, and FFV1 finalization when enabled. End-to-end
latency is measured per frame from decode entry through postprocessing
or the writer call. Inference latency spans submission through the
Python completion callback in async mode, including any runtime queue
time and callback scheduling. `slot_wait` measures producer backpressure
before decoding and is outside the frame's end-to-end interval.
`ready_wait` is the gap from callback completion to the start of
in-order postprocessing. Percentiles are nearest ranks reported at
the upper edge of a 0.1 ms bucket.

The table shows each unencoded repetition's throughput and the arithmetic
mean of the two runs' latency statistics. Percentiles are averaged across
runs and are not pooled percentiles.

| Mode | Processing FPS, runs 1 / 2 | Mean FPS | End-to-end mean / p50 / p95 / p99 (ms) | Slot buffers (MiB) | Peak process working set (MiB) |
|---|---:|---:|---:|---:|---:|
| Sequential | 44.18 / 44.85 | 44.51 | 21.00 / 20.55 / 24.75 / 36.95 | 34.06 | 228.3–228.6 |
| Depth 1 | 47.14 / 46.72 | 46.93 | 19.70 / 19.15 / 23.70 / 37.55 | 34.06 | 225.0–225.5 |
| Depth 2 | 88.82 / 94.49 | 91.66 | 20.07 / 19.65 / 24.10 / 35.25 | 68.12 | 317.5–318.1 |
| Depth 4 | 108.02 / 114.79 | 111.41 | 33.15 / 32.40 / 39.60 / 45.15 | 136.23 | 502.9 |

Per-stage values below are **mean / p95** milliseconds, averaged across
the two repetitions. Each JSON retains the individual means and
percentiles, along with the per-stage sample counts.

| Mode | Decode | Preprocess | Inference | Postprocess | Slot wait | Ready wait |
|---|---:|---:|---:|---:|---:|---:|
| Sequential | 0.64 / 0.85 | 1.35 / 1.85 | 11.84 / 16.10 | 6.82 / 8.10 | — | — |
| Depth 1 | 0.59 / 0.70 | 1.38 / 1.85 | 10.62 / 15.10 | 6.69 / 7.85 | 18.70 / 23.35 | 0.07 / 0.20 |
| Depth 2 | 0.71 / 1.10 | 1.52 / 2.05 | 10.44 / 14.00 | 6.79 / 7.85 | 8.03 / 12.20 | 0.25 / 1.00 |
| Depth 4 | 0.94 / 1.30 | 1.84 / 2.50 | 21.52 / 29.20 | 6.84 / 8.40 | 5.33 / 7.85 | 1.59 / 5.75 |

Depth 1 is the low-latency choice for this offline proxy. It has the
lowest measured mean and p95 end-to-end latency and uses one 34.06 MiB
slot. Depth 2 nearly doubles its throughput at a cost of around 0.4 ms
in average p95 and one additional slot. The latency difference is small
relative to run-to-run variability. Depth 4 achieves the highest throughput
and has the highest latency, with more time spent between submission
and the completion callback. The test drives a finite clip as fast as
possible and measures time from decode entry. Live input pacing and
the display path would add different latency and scheduling behavior.

The two depth-4 FFV1 runs processed **23.95 and 20.22 FPS** while
writing verified 30 FPS files. Mean encoding latency was 32.68 and
39.83 ms. End-to-end means were 161.72 and 190.92 ms, with p95 of
173.5 and 207.7 ms. The average ready wait grew to 111.80 ms because
completed outputs waited behind earlier postprocessing and writer calls.
Peak process working set was about 592 MiB in both runs. The two AVIs
are byte-identical.

The [validation index](../results/async_upscaling_validation_20261211T184136.798624Z.json)
links all ten runs in execution order. Every run reported `NPU.0` and
matched the original sequential run's ordered input and output pixel
SHA-256 for all 90 frames. Both encoded outputs were also checked
frame by frame against the sequential output. All position markers
matched, and the maximum 8-bit channel difference was zero.

The first two runs used a 15-second minimum cooldown with a 75 °C
restart threshold. The next cooldown exceeded two minutes near 85 °C,
so the remaining runs used at least 25 seconds and an 86 °C restart
threshold. The abort conditions stayed at 95 °C, reported throttling,
or a passive limit below 100%. No abort condition was reported during the
runs, and their highest recorded temperature was 83.05 °C. A separate
post-run spot check reached 96.05 °C, so the pending hardware interruption
smoke test was canceled. A simulated SIGINT verified request draining
and worker cleanup.
The 13 in-window samples across all runs reported 12.7–32.9% system CPU
use, 33.1–80.9% busiest matched NPU process engine, and 22.0–40.5 W
package power. GPU utilization was unavailable. Three unencoded runs
finished before the first one-second sample and retain endpoint readings
and the process peak working set. The ACPI zone is a coarse thermal
signal, separate from NPU die temperature.

## Native Windows test-window capture

The controlled animation ran on the 1920 × 1080, 60 Hz desktop using
the Intel graphics adapter and Windows Graphics Capture. The Release
target was built with MSVC 19.52.37029 and Windows SDK 10.0.26100.0 on
Windows build 26300. The two source resolutions and pacing rates use
the same fixture, pixel checks, two-frame pool, and staging path.
The fixed three-second measurement follows 0.5 seconds of warm-up
and allows up to 0.15 seconds after the window to observe a final
submitted marker.

Captured FPS counts WGC frames dequeued within the three seconds,
including repeats. For each valid marker, paint-to-dequeue latency
starts just before the source draw and ends at its first observed
dequeue. Inter-arrival intervals use successive dequeue times. Copy
submission, blocking staging-map time, and CPU BGRA8-to-RGB8 conversion
are recorded independently. The map can include previously queued GPU
work, so it measures the application's wait for readable data.
A submitted marker that never appears is counted as unobserved.
Window composition, coalescing, and the capture pipeline can each
contribute to that count. Skipped source timer ticks are recorded
separately.

| Resolution and pacing | Captured FPS, runs 1 / 2 | Unobserved submitted markers, runs 1 / 2 | Paint to dequeue mean / p95 / p99 (ms) | Dequeue interval p95 (ms) | Staging map p95 (ms) | RGB conversion p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 640 × 360 at 30 FPS | 30.00 / 30.00 | 3 / 1 | 24.10 / 24.89 / 40.37 | 34.05 | 0.99 | 0.37 |
| 640 × 360 at 60 FPS | 58.33 / 57.33 | 15 / 10 | 11.74 / 19.51 / 27.64 | 18.48 | 1.06 | 0.34 |
| 1280 × 720 at 30 FPS | 30.00 / 30.00 | 1 / 10 | 28.80 / 31.72 / 37.65 | 41.78 | 1.30 | 1.15 |
| 1280 × 720 at 60 FPS | 54.67 / 57.67 | 24 / 21 | 11.93 / 20.42 / 27.99 | 25.79 | 1.53 | 1.22 |

The latency columns average the two per-run statistics. All eight
passes submitted at the selected source rate with zero skipped timer
ticks and zero pixel-check, unknown-marker, or ordering failures.
Duplicates explain how 30 captured frames per second can coexist with
unobserved source markers. Almost all WGC surface timestamps were
ahead of the QPC time sampled at dequeue, leaving only two usable
surface-age samples across the steady runs. The table uses the source
marker's paint timestamp and the first dequeue where it appeared.

Peak process working set was 58.6–58.8 MiB at 640 × 360 and
65.5–65.8 MiB at 1280 × 720. The mapped staging footprint was
0.88 / 3.52 MiB, the CPU RGB buffer was 0.66 / 2.64 MiB, and the
fixture's paint buffer was 0.88 / 3.52 MiB. These buffer figures cover
the application-visible resources, with driver and compositor memory
outside that accounting. Within the steady measurement windows,
system RAM use was 9.80–10.57 GiB, system CPU was 0–24.1%, package
power was 14.0–35.2 W, and the busiest matched capture-process GPU
engine was 0.84–2.73% where exposed. The GPU counter does not cover
the compositor's process. NPU utilization was unavailable.

The lifecycle run captured 90 frames, verified both sizes with zero
pixel-check failures, recreated the pool once, and observed the WGC
window-closed event. All completed capture runs sampled 66.05–74.05 °C
with no reported throttling and a 100% passive limit. The record also
preserves the initial smoke test that failed five pixel checks before
the fixture switched to a single blit, and one refused start at
75.05 °C. [Raw runs and validation index](../results/window_capture_validation_20261211T190209.704972Z.json)

### Thermal safeguard and the previous post-run reading

The earlier 96.05 °C observation came from the ACPI zone's
`High Precision Temperature` counter. A raw value of 3692 tenths of
kelvin converts to 96.05 °C. The same spot check reported a throttle
reason of 0 and a 100% passive limit. Those counters do not disprove
the temperature reading. It came after the benchmark window and
outside the fixed-rate telemetry recorded in its results.

The follow-up System log query for Kernel-Power and
Kernel-Processor-Power in the 18:40–18:46 UTC window on December 11
returned no matching events. Non-elevated WMI access to
`MSAcpi_ThermalZoneTemperature` returned `0x80041003` (access denied).
The new validation compares the high-precision value with the coarse
temperature counter for every visible ACPI zone. The counters are two
views of the same telemetry, so this checks scale and coverage without
establishing an independent die-temperature reading. The historical
spike's duration and cause remain unknown.

The campaign waits at least 25 seconds between repetitions. Capture
requires two valid samples at or below 75 °C, one second apart.
During capture the process samples about once per second and stops
for missing or inconsistent safety readings, any nonzero throttle
reason, a passive limit below 100%, or a temperature of at least
95 °C. It also samples immediately after the capture loop.
[Microsoft ACPI thermal counters](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/examples--requirements-and-diagnostics)

## Live capture-to-ESPCN validation

The benchmark uses the same animated window and marker checks as the
standalone capture experiment. The 640 × 360 source is paced at 30
or 60 FPS for three seconds per run. Capture-only runs use the same
native executable. The NPU runs use one or two independent request
slots and compile and warm up before opening the window. The output
is reconstructed 1280 × 720 BGR in memory.

In a separate two-second, 60 FPS bridge-only probe, all 114 eligible
markers crossed the mailbox. The native host copy had 0.086 ms p95,
the consumer's RGB-to-BGR copy had 0.137 ms p95, and publish-to-reader
wait had 0.101 ms p95. The native and consumer copies are measured
separately from staging readback and inference. This overhead was
small enough to keep the shared-memory bridge and reuse the existing
OpenCV pipeline. The alternative would require a separately validated
C++ color pipeline, so the comparison uses implementation effort
alongside the bridge measurements.

Capture latency starts immediately before the test window's draw
and ends at the first WGC dequeue carrying that marker. Capture to
output-ready begins at dequeue and ends after ESPCN color
postprocessing. Frame age at output-ready starts at the draw and
ends at the same output-ready event. Mailbox queue delay runs from
the native payload copy finishing to the consumer acquiring the
mailbox. Inference spans async submission through its callback.
FIFO retirement wait spans that callback through the start of
postprocessing.

The native record distinguishes WGC frames dequeued during the run,
unique measured source markers, and source submissions never
observed. Its short end-of-run marker drain can count additional
unique markers, but publishes only before the deadline. Integration
drops include mailbox overwrite, a busy writer lock, expiry, and
any unread frame remaining in the mailbox at shutdown. Accepted counts
refer to markers copied into a private slot. Processed counts refer
to synchronized inference results, and completed counts refer to
reconstructed outputs. Unique output-ready FPS counts only outputs
ready before the deadline, even when the corresponding timing
distribution includes a drained in-flight request.

| Source and mode | Unique capture FPS, runs 1 / 2 | Output-ready FPS, runs 1 / 2 | Source markers unobserved | Bridge drops before admission | Dequeue-to-output mean / p50 / p95 / p99 (ms) | Frame-age p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 30 FPS, capture only | 29.67 / 30.00 | — | 1 / 0 | — | — | — |
| 30 FPS, NPU depth 1 | 29.67 / 29.67 | 29.33 / 29.67 | 1 / 1 | 0 / 0 | 21.57 / 21.18 / 24.50 / 29.31 | 51.87 |
| 30 FPS, NPU depth 2 | 30.00 / 29.67 | 29.67 / 29.33 | 0 / 1 | 0 / 0 | 21.28 / 21.05 / 23.37 / 28.40 | 53.94 |
| 60 FPS, capture only | 58.00 / 58.67 | — | 6 / 4 | — | — | — |
| 60 FPS, NPU depth 1 | 57.67 / 58.67 | 57.00 / 57.67 | 7 / 4 | 1 / 2 | 17.69 / 16.20 / 28.21 / 36.59 | 38.77 |
| 60 FPS, NPU depth 2 | 54.67 / 57.33 | 54.00 / 57.00 | 16 / 8 | 1 / 0 | 17.96 / 17.33 / 23.84 / 27.05 | 32.76 |

Latency columns average the two individual run statistics.

| Source and mode | Paint-to-dequeue p95 (ms) | Staging map p95 (ms) | Mailbox wait p95 (ms) | Preprocessing p95 (ms) | Inference p95 (ms) | Postprocessing p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 30 FPS, capture only | 31.51 | 0.99 | — | — | — | — |
| 30 FPS, NPU depth 1 | 29.09 | 0.84 | 1.48 | 1.08 | 16.19 | 5.93 |
| 30 FPS, NPU depth 2 | 32.85 | 0.86 | 0.09 | 1.19 | 15.35 | 6.20 |
| 60 FPS, capture only | 12.08 | 0.87 | — | — | — | — |
| 60 FPS, NPU depth 1 | 11.45 | 0.99 | 8.31 | 1.23 | 11.81 | 6.15 |
| 60 FPS, NPU depth 2 | 8.78 | 1.06 | 2.88 | 1.45 | 11.15 | 6.87 |

All eight NPU runs reported `NPU.0`, retired accepted markers in
order, and matched two same-input sequential ESPCN outputs per run
byte for byte. At 60 FPS, depth 2 had a smaller mailbox-delay tail
and fewer bridge drops, while its two runs also captured fewer
unique source markers. Two repetitions cannot separate capture
variability from effects of the request count. Inference,
postprocessing, and the capture cadence mattered more to frame age
than the host copies.

In-window Intel package power was 10.25–34.05 W and system CPU was
0–22.5%. The busiest matched native capture GPU engine was
1.15–2.80%, and the busiest matched Python NPU engine was 2.35–83.88%
where available. These are process engine counters and package power.
System RAM was 9.61–10.18 GiB. Working sets sampled in-window were
59.1–60.9 MiB for the native process and 71.7–290.6 MiB for Python,
including the capture-only wrapper. Each NPU slot owned 34.06 MiB
of frame and workspace buffers. The bridge-only probe reached
84.05 °C, the highest recorded temperature. The fixed restart
and abort limits remained 75 °C and 95 °C, and neither process
reported a thermal abort.

In every run, all eight native QPC samples fell inside their Python
clock brackets, which ranged from 0.4 to 4.2 µs. WGC surface timestamps
were still ahead at dequeue for 1,709 of 1,710 frames and remained
ahead after readback for 1,708. The steady scenario averages of
the per-run p95 lead were 14.27–15.21 ms. The clock check rules out
an epoch mismatch between the capture and consumer clocks. The
reason for the compositor timestamp lead remains undetermined.
The comparison uses the validated marker and QPC events.
[Raw results and validation index](../results/live_upscaling_validation_20261211T192159.781964Z.json)

## Live ESPCN through DXGI presentation

The comparison uses the 640 × 360 animated source and a fixed
1280 × 720 swap-chain back buffer. Each display and headless
configuration runs twice for three seconds, with the second
pass in reverse order. The program keeps the preceding 25-second
minimum cooldown, 75 °C restart gate, and 95 °C abort threshold.
The capture and inference stages retain the same model, window
source, marker checks, and request depths.

Unique capture FPS counts observed source markers. Output-ready
FPS counts reconstructed BGR frames completed within the capture
window. Submission FPS counts successful DXGI Present returns
within the same window. Input and output drop counts are separate.
The native device may submit an output after the measurement
deadline during drain. Those frames remain in the trace and are
excluded from the in-window rate.

Python output transfer measures the copy into the output mailbox.
The presenter separately times its private copy, BGRA conversion
and marker check, DXGI queue-capacity wait, texture upload call,
and Present call. The texture timing measures the CPU call
duration. GPU completion timing is unavailable. Frame pacing
uses intervals between successive successful Present returns.
The full frame-age measurement starts at the animated source
paint and ends when Present returns. The capture boundary
is the matched WGC dequeue, with no dependency on the WGC
surface timestamp. Physical presentation and scanout timing
are unavailable.

| Source and queue | Headless output-ready FPS, runs 1 / 2 | Display output-ready FPS, runs 1 / 2 | DXGI submissions/s, runs 1 / 2 | Output drops, runs 1 / 2 | Paint-to-submission mean / p50 / p95 / p99 (ms) |
|---|---:|---:|---:|---:|---:|
| 30 FPS, depth 1 | 30.00 / 30.00 | 29.00 / 29.33 | 29.00 / 29.33 | 0 / 0 | 46.93 / 49.59 / 52.96 / 59.28 |
| 30 FPS, depth 2 | 29.67 / 30.00 | 28.33 / 28.33 | 28.33 / 28.33 | 0 / 0 | 48.79 / 52.23 / 57.15 / 71.39 |
| 60 FPS, depth 1 | 55.67 / 52.00 | 55.00 / 55.67 | 55.00 / 55.33 | 0 / 1 | 37.78 / 41.25 / 47.33 / 51.84 |
| 60 FPS, depth 2 | 55.33 / 57.00 | 52.67 / 53.67 | 52.67 / 53.00 | 0 / 1 | 35.58 / 31.58 / 48.97 / 55.33 |

Latency values average the two run statistics. All 16 steady runs
completed on `NPU.0`. All 32 retained frame pairs matched their
sequential ESPCN references. Accepted and completed markers were
in order, and the presenter checked every consumed, unexpired
marker against its upscaled patch pattern.

| Source and queue | Python output copy p95 (ms) | Native mailbox copy p95 (ms) | DXGI capacity wait p95 (ms) | Texture upload call p95 (ms) | Present call p95 (ms) | Present-return interval p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 30 FPS, depth 1 | 0.40 | 0.41 | 0.001 | 0.64 | 0.36 | 48.16 |
| 30 FPS, depth 2 | 0.38 | 0.39 | 0.001 | 0.60 | 0.36 | 53.33 |
| 60 FPS, depth 1 | 0.38 | 0.36 | 0.001 | 0.64 | 16.15 | 24.05 |
| 60 FPS, depth 2 | 0.36 | 0.36 | 4.21 | 0.67 | 16.58 | 28.18 |

At 60 FPS pacing, the p95 time inside the Present call was close
to one refresh interval even with the non-wait flag. The isolated
process and latest-frame mailbox kept that delay off the NPU
retirement path. Source-marker losses varied across the two repeats,
so the rate differences cannot isolate the cost of presentation.

In the steady windows, system RAM usage was 9.97–10.29 GiB, CPU use
was 0–20.6%, and package power was 19.1–34.0 W. The observed
capture, presenter, and NPU process engine counters reached 2.78%,
4.97%, and 51.87% respectively. These are busiest matched engine
counters for the named processes. The compositor can account
for additional GPU work. Native presenter peak working sets
were 71.8–73.1 MiB. The steady window ACPI samples were
57.05–74.05 °C.

During the simulated 350 ms presenter pause, capture and NPU
processing continued. The NPU completed 99 outputs. Sixteen
unread outputs were replaced, and the presenter submitted the
remaining 83 in order after resuming. It observed one client
resize while keeping the 1280 × 720 back buffer. A mock NPU
request held ownership through a timeout and cancellation,
then released the slot after delayed terminal confirmation.
A mock presenter that exceeded its shutdown wait was stopped
independently. A driver that never returns a terminal state
can leave an NPU process quarantined. The experiment has no
verified device-level recovery for that case.

The controlled output-window close test returned status 130,
destroyed the presenter window, and stopped the capture child.
The sample run staged one GPU back-buffer copy before its
successful Present call. Readback bytes matched the native BGR
input plus opaque alpha, and the saved 1280 × 720 sample matched
the sequential ESPCN output byte for byte. Sample readback was
disabled in the steady measurements.
[Validation index and raw results](../results/desktop_presentation/validation_20261211T194607.466701Z.json) ·
[Verified GPU output sample](../results/desktop_presentation/live_presentation_20261211T194525.598940Z_745c0e/output-sample.bmp)

## Selected external-window prototype

The validation harness launched the animated fixture as a separate
process and selected its HWND. The capture worker treated it as an
ordinary external window. The fixture's marker checks ran separately
on the saved test images. Native presentation preserved the capture
sequence IDs and verified the sampled back buffer before comparing
it with the sequential ESPCN result.

| WGC input | NPU depth | DXGI output | Captured / accepted / processed / completed | Total submissions | In-window output-ready / submissions per second | Dequeue-to-submission p95 |
|---|---:|---|---:|---:|---:|---:|
| 640 × 360 | 1 | 1280 × 720 | 89 / 89 / 89 / 89 | 89 | 29.33 / 29.33 | 31.63 ms |
| 481 × 271 | 2 | 962 × 542 | 151 / 151 / 151 / 151 | 150 | 50.00 / 49.67 | 16.48 ms |
| 640 × 360, chooser and output resize | 1 | 1280 × 720 | 89 / 89 / 89 / 89 | 89 | 29.67 / 29.67 | 32.24 ms |

These are short functional runs at different source sizes and
fixture pacing rates. They establish support for the two shapes,
including odd input dimensions and padded BMP rows. Shape and
pacing vary along with request depth. The odd-size run lost
one output before submission. Capture sequence IDs count frames
received by the application. Source submissions, content uniqueness,
physical display rate, and input-to-photon latency are unavailable.

Resizing the external fixture caused the native worker to stop
before reading a changed-size frame. It reported the new WGC
size of 838 × 475 after delivering 12 frames at the original
size. The first harness check incorrectly assumed Win32 resize
coordinates were physical pixels. The repeat checked the
reported size against a new WGC probe and passed. Source close,
presenter close, SIGINT, mismatched resolution, and an invalid
HWND each exercised a separate stop or rejection path. The
original fixture presentation command completed after the
integration changes.

The interactive-path test ran the window enumeration and number
selection against the separately launched fixture. It verified the
owner PID, rejected the presenter as a source, observed its status
caption, and resized its client area. The back buffer stayed
1280 × 720. Interrupted runs retain independent capture and
presentation records, while live completion statistics are
unavailable once that measurement is aborted.

The initial fixture start was blocked at 86.05 °C. A thermal-only
reading later reported 88.05 °C. Capture validation resumed only
after the zone returned below the 75 °C gate. The 95 °C abort
threshold and fail-closed temperature, passive limit, and
throttle checks were preserved.
[Raw runs and validation index](../results/external_window_validation/validation_20261211T201742.962501Z.json) ·
[Verified odd-size output sample](../results/external_window_validation/external_window_20261211T201207.649219Z_b93f2c/output-sample.bmp)

## Limits of interpretation

Treat the figures as specific to the recorded device, plugin, shape, queue
depth, and run conditions. The stress and parallel benchmarks use different
throughput accounting, and the parallel benchmark also supplies a request-count
compilation hint. Use standalone and concurrent values from the same parallel
result to estimate contention. Scenario order is fixed, so the comparison
cannot separate concurrent load from changes over the course of the run.
Telemetry reports package-level power and the available ACPI zone temperature.
It does not identify per-device power or die temperatures. The one-second
sampler can miss short spikes, and driver counter coverage varies by machine.
Copy behavior within the device plugins, gaming frame times, and visual
quality remain unmeasured.

## Continuous validation

The [first matrix case](../results/continuous/stability_20261212T045951.326508Z/10s_640_q1/attempt.json)
requested 640x360 at depth 1 for ten seconds. The [native preflight](../results/continuous/stability_20261212T045951.326508Z/10s_640_q1/window_capture_20261212T045952.573Z_2700.json)
returned thermal_unavailable (4). No WGC session started. Zero elapsed
measurement time means throughput, pacing, latency, drops, utilization,
memory growth, power and temperature are unavailable. No longer test
or alternate depth or resolution passed qualification. Earlier short
measurements remain historical.

For a completed matrix compare capture_sequence_fps, processing_fps and
dxgi_submissions_per_second separately. Check both drop breakdowns,
dequeue_to_present_return and present_return_interval p50/p95/p99 in
presentation.json. Compare mailbox delay in the first and last 120
accepted frames, working set deltas and native working set samples.
Inspect system CPU and package power, process engine readings and ACPI
zones. Process engine counters exclude other processes and may be absent.
Repeat from a comparable cooled state before treating growth as a leak.
Check for remaining native_window_capture and native_window_present
processes after each run. Missing or unsafe telemetry invalidates the trial.

### December 12 PDH diagnosis and qualification

The unchanged Release capture code returned five valid readings in each
of the [restricted](../results/continuous/restricted/window_capture_20261212T051711.496Z_23536.json)
and [normal](../results/continuous/local/window_capture_20261212T051727.223Z_18156.json)
contexts. The [instrumented query](../results/continuous/local/window_capture_20261212T051918.898Z_8396.json)
reported one zone `\_TZ.TZ01`. Open, all seven adds, prime, collect,
thermal array reads and item status returned 0. Array sizing returned
0x800007d2 (PDH_MORE_DATA). The [concurrent native check](../results/continuous/restricted/window_capture_20261212T051956.966Z_12104.json)
and [Get-Counter](../results/continuous/restricted/crosscheck_20261212T051952.557248Z.json)
both saw 3442 then 3422 tenths K (71.05 then 69.05 C) with slightly
different poll times. The [Python guard](../results/continuous/restricted/guard_20261212T051952.557248Z.json)
then saw five valid 69.05 C samples. WMI returned access denied
(0x80041003). Get-Counter uses the same provider. No independent
temperature measurement was available. The old PDH outage did not recur.

The [first run](../results/continuous/stability_20261212T052043.325574Z)
completed three cases and held the next start at 77.05 C. After cooling,
the [remaining cases](../results/continuous/stability_20261212T052318.697549Z)
started with the held configuration. The interval between cases was at
least 25 seconds. The fixture targeted 60 Hz in a separate process.
Each completed case used windowed DXGI, NPU.0 and the pinned ESPCN.
Each row represents one run. Case names encode seconds, input width
(640x360 or 960x540) and queue depth.

| Case | WGC IDs/s | Ready/s | DXGI/s | Input drops | Output drops | Mean ms | Latency p50/95/99 ms | Return interval p50/95/99 ms | First queue ms | Last queue ms |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|
| 10s_640_q1 | 46.3 | 46.2 | 46.1 | 0 | 0 | 27.39 | 25.9/38.5/40.6 | 17.9/34.2/49.7 | 1.71 | 0.94 |
| 10s_640_q2 | 51.5 | 51.3 | 51.3 | 1 | 0 | 26.79 | 25.8/37.8/40.0 | 17.1/32.0/38.8 | 0.65 | 0.77 |
| 10s_960_q1 | 45.3 | 25.7 | 25.7 | 195 | 0 | 69.93 | 67.8/88.6/97.7 | 37.9/46.5/52.3 | 11.4 | 13.42 |
| 10s_960_q2 | 42.0 | 39.6 | 29.5 | 22 | 101 | 83.39 | 83.1/102.0/108.2 | 33.3/40.0/49.1 | 5.21 | 4.87 |
| 30s_640_q1 | 47.63 | 47.57 | 47.53 | 1 | 0 | 26.72 | 25.6/38.1/40.4 | 17.7/33.5/48.1 | 1.36 | 1.98 |
| 30s_640_q2 | 48.33 | 48.3 | 48.27 | 0 | 0 | 26.19 | 25.6/29.8/39.3 | 17.5/33.5/37.5 | 0.77 | 0.66 |
| 30s_960_q1 | 43.43 | 25.87 | 25.83 | 526 | 0 | 70.63 | 69.8/88.7/94.1 | 38.5/42.4/47.2 | 11.85 | 12.35 |

Latency spans dequeue through successful Present return. Rates exclude
drain while drop totals include shutdown. The first and last 120 accepted
frames show no sustained queue buildup in these short runs. Each completed
960-wide case expired one input. No submitted-path acquisition expired.
At 960 depth 2, 83 output overwrites and 18 busy-writer drops explain
the lost submissions. A faster ready rate did not ensure lower latency.
All seven runs balanced ownership and ordering. Frames 1 and 30 by
completion order matched separate synchronous requests exactly in all
seven runs. Neither distinct visual content nor physical scanout was measured.

| Case | Python delta MiB | CPU % | Capture GPU % | Presenter GPU % | NPU % | Package W | Peak C |
|---|---:|---:|---:|---:|---:|---:|---:|
| 10s_640_q1 | 11.6 | 14.39 | 2.11 | 3.73 | 35.03 | 28.32 | 65.05 |
| 10s_640_q2 | 11.7 | 16.82 | 2.29 | 4.16 | 38.84 | 29.29 | 72.05 |
| 10s_960_q1 | 24.2 | 14.93 | 2.42 | 2.58 | 48.6 | 31.12 | 67.05 |
| 10s_960_q2 | 24.3 | 22.53 | 2.38 | 2.92 | 76.14 | 36.28 | 67.05 |
| 30s_640_q1 | 16.9 | 15.12 | 2.21 | 4.26 | 39.77 | 29.94 | 87.05 |
| 30s_640_q2 | 15.6 | 15.79 | 2.21 | 4.26 | 40.2 | 30.18 | 90.05 |
| 30s_960_q1 | 28.5 | 15.9 | 2.21 | 2.92 | 51.79 | 30.11 | 92.05 |

Means use available samples. CPU is system-wide. GPU and NPU report
busiest matched process engines. Python GPU was unavailable. Power and
Python working-set change cover the wrapper sampling period including
capture startup. Peak is the maximum of native capture and wrapper
telemetry. The capture working set rose 43.4–46.0 MiB including graphics
initialization. Presenter peak was 72.1–88.4 MiB. Python retained timing
histories were still filling. These durations cannot establish a memory
plateau or exclude leaks.

**Thermal stop.** The [30-second 960x540 depth-2 attempt](../results/continuous/stability_20261212T052318.697549Z/30s_960_q2/external_window_20261212T052736.496762Z_9d82c0/metrics.json)
started with two Python readings of 64.05 C. Native capture recorded
1020 frames in 24.186 s and the presenter recorded 718 submissions
before shutdown. Both readers observed 97.05 C. The final native sample
was 3702 tenths K, 370 K coarse, passive limit 100%, throttle reasons 0.
The 95 C stop applies independently. This partial run is excluded above.
No 60-second cases, unbounded preview, borderless, focus, minimize,
resize or user-interruption trials followed. Gaming qualification failed.

## Color and pacing revalidation

### Synthetic CPU tests

The [first comparison](../results/color_cpu_20261212T055557.573072Z.json)
rejected 32-row color strips. Their mean was 21.75 ms versus 16.21 ms
for the original. The [selected comparison](../results/color_cpu_20261212T055623.881226Z.json)
used a seeded 960x540 BGR image, synthetic float32 luma and 1920x1080
output. Each row has 12 measured samples. The native test warmed each
call before timing and excluded allocation, Python transfer and checking.
The Python test alternated execution order after one warm-up round,
excluding preprocessing. With 12 samples the nearest-rank p95 is the maximum.

| Operation | Mean ms | p50 ms | p95 ms |
|---|---:|---:|---:|
| Original vector loop /Od | 15.96 | 15.69 | 18.00 |
| Same loop /O2 | 2.03 | 1.47 | 3.57 |
| SSSE3 /O2 | 0.69 | 0.57 | 1.24 |
| Original optimized postprocess | 15.26 | 15.25 | 16.09 |
| LUT, merge and saturating add | 12.71 | 12.70 | 13.47 |

Original stage means were 1.24 ms for cubic resize, 0.44 for quantization,
2.76 for division, 4.30 for channel mixing, 3.55 for the transform and
3.16 for saturation. These independent timings need not sum to the
end-to-end mean. BGR and BGRA buffers total 14,515,200 bytes in each
native variant. The existing color workspace uses 78,796,800 bytes per
slot excluding the source, plus one shared 1024-byte table in the new
path. These are buffer sizes, not process memory measurements. All
conversion variants matched OpenCV including lengths 1 through 20 pixels.
The selected color output matched every reference byte. Keeping BGR IPC
avoids a third more transfer bytes for BGRA and a new GPU path.
No GPU conversion speed comparison was performed.

### Controlled live trials

The [depth-2 campaign](../results/pacing/stability_20261212T055900.035864Z)
used the external 60 Hz fixture, pinned ESPCN, NPU.0, x64 Release
presenter and a minimum 25 s cooldown. All six ten-second cases passed.
Cases identify duration, input width (640x360 or 960x540), depth and
requested cap. Cap 0 means initially uncapped. The reduced column counts
admissions under the latched 15/s policy. Five runs changed rate after
8.18–8.73 s of unchanged readings including warm-up. Each case ran once.

| Case | WGC/s | Ready/s | DXGI/s | Input drops | Output drops | Reduced | Dequeue to Present return ms | Return interval ms |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 10s_640_q2_cap0 | 49.9 | 49.7 | 49.7 | 1 | 0 | 0 | 20.77/18.46/41.52/42.15 | 20.06/16.77/33.38/49.70 |
| 10s_640_q2_cap30 | 48.8 | 21.4 | 21.4 | 274 | 0 | 56 | 38.47/39.59/57.76/58.99 | 46.61/38.50/78.51/81.50 |
| 10s_640_q2_cap45 | 45.1 | 25.4 | 25.4 | 197 | 0 | 54 | 34.67/34.50/53.33/56.19 | 39.24/33.22/79.37/81.95 |
| 10s_960_q2_cap0 | 42.4 | 28.9 | 28.9 | 134 | 0 | 54 | 57.92/56.28/78.66/87.50 | 34.43/24.45/77.67/84.27 |
| 10s_960_q2_cap30 | 45.6 | 19.2 | 19.2 | 263 | 0 | 55 | 54.40/51.42/78.49/87.66 | 51.90/46.96/76.46/84.08 |
| 10s_960_q2_cap45 | 43.2 | 19.8 | 19.8 | 233 | 0 | 55 | 56.69/54.31/80.85/85.82 | 50.26/47.77/80.61/86.64 |

Latency cells here and below give mean/p50/p95/p99. In-window rates
exclude drain. Input drops include replacement while waiting for the next
admission. Output drops count completed inference that never reached a
successful Present return. All 1,648 completed outputs including drain
were submitted. Two retained frames per run matched the original
postprocessor and the separate blocking NPU reference byte for byte.
The presenter reported SSSE3. No physical refresh or display latency
was measured.

| Case | Conversion ms | Postprocess ms | Python delta MiB | CPU % | Capture GPU % | Presenter GPU % | NPU % | Package W | Peak C |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 10s_640_q2_cap0 | 0.43/0.39/0.64/0.78 | 4.48/4.46/5.02/5.29 | 11.69 | 10.75 | 2.1 | 2.21 | 34.92 | 24.85 | 72.05 |
| 10s_640_q2_cap30 | 0.48/0.46/0.64/0.74 | 5.21/5.06/6.77/7.56 | 11.6 | 13.95 | 2.04 | 1.71 | 27.57 | 23.49 | 76.05 |
| 10s_640_q2_cap45 | 0.43/0.38/0.65/0.71 | 4.92/4.89/5.80/6.57 | 11.95 | 8.01 | 1.92 | 1.44 | 29.55 | 19.86 | 70.05 |
| 10s_960_q2_cap0 | 1.18/1.16/1.64/1.93 | 10.94/10.97/12.99/14.30 | 24.58 | 17.33 | 2.11 | 3.33 | 60.69 | 28.52 | 64.05 |
| 10s_960_q2_cap30 | 0.85/0.79/1.13/1.52 | 9.67/9.58/10.67/11.46 | 24.12 | 12.26 | 2.2 | 1.65 | 39.34 | 24.37 | 72.05 |
| 10s_960_q2_cap45 | 0.87/0.85/1.07/1.27 | 10.23/10.12/11.80/12.80 | 23.8 | 9.47 | 2.14 | 1.87 | 41.7 | 23.28 | 72.05 |

Resource columns use the same scopes as the December 12 matrix.
Temperatures are observed ACPI values only. The old 960-wide uncapped
depth-2 ten-second run averaged 18.01 ms conversion, 13.17 ms postprocess,
39.6 ready/s and 29.5 submissions/s. This run averaged 1.18 and 10.94 ms
and 28.9/s for both rates. Output losses fell from 101 to zero while
input drops increased from 22 to 134. Processing fewer frames contributed
to that change. There is no demonstrated submission-rate improvement.
At 640 uncapped, mean dequeue-to-return improved from 26.79 to 20.77 ms
but p95 rose from 37.8 to 41.5 ms. Different WGC rates, background load
and thermal reductions preclude attributing all changes to code or cap.

The [first 30 s case](../results/pacing/stability_20261212T055900.035864Z/30s_640_q2_cap30/external_window_20261212T060355.219817Z_a791de/metrics.json)
at 640x360 with cap 30 stopped after 16.171 s of native measurement.
Temperature changed from 63.05 to 70.05 C and then stayed there across
16 consecutive wrapper samples as package power varied from 14.17 to
26.19 W. The first poll beyond eight seconds unchanged reduced admissions.
At 15 seconds unchanged the guard returned exit 4 for uncertain freshness.
The fixture recorded 766 captured sequences, 411 replacements and one
unread input. All 354 accepted frames completed and were submitted,
including 84 admitted under reduction. No native children remained.
This was a protective stop below the emergency threshold. No remaining
30 s or 60 s tests ran. Long-session thermal stability is unverified.

## Practical 720p preflight

The [first gate](../results/practical/stability_20261212T072413.636971Z/10s_640_q1_cap30/attempt.json)
failed because the HWiNFO SM2 mapping was absent. After the user enabled
sharing, [discovery](../results/practical/discovery_20261212T072506Z.json)
found 419 readings in HWiNFO64 8.60-6120. Across 14 cores the average
was 74.64 C. Core Max reached 81 C and CPU Package reported 78 and
91 C. Four performance cores and Package/Ring reported throttling.
No fan RPM channel was present.

In a [passive comparison](../results/practical/idle_20261212T072526.609305Z.json),
12 wrapper samples contained six different HWiNFO poll timestamps, two
seconds apart. The core mean ranged from 58.07 to 68.43 C while ACPI
remained at 75.05 C. Two publications indicated throttling. These
observations show why an unchanged ACPI value cannot date a sample.

After cooldown the [720p safety sample](../results/practical/stability_20261212T072613.541994Z/10s_640_q1_cap30/cooldown.json)
reported **74.36 C mean core temperature**, 97 C Core Max, 95 and 96 C
CPU Package, and active throttling. ACPI reported 79.05 C, throttle
reasons 0 and passive limit 100%. The valid measurements were unsafe.
The [attempt](../results/practical/stability_20261212T072613.541994Z/10s_640_q1_cap30/attempt.json)
exited 4 before the first 640x360, cap 30, depth 1 fixture launch.
The first power counter value has no benchmark interval. There are no
new throughput, latency, drop, resource trend, correctness, focus or
presentation results. Neither 720p nor 1080p was qualified. No cause
for the pre-existing thermal event was established.

### 720p at 30 FPS and depth 1

On December 12 at 10:35:22 UTC the existing `validate_stability.cooled`
gate checked only the [requested configuration](../results/practical/720p_q1_cap30_20261212T103522.459965Z/idle.json).
The [first passive sample](../results/practical/720p_q1_cap30_20261212T103522.459965Z/cooldown.json)
reported a 14-core mean of 89.93 C, Core Max of 101 C, CPU Package
readings of 101 and 92 C, and active HWiNFO thermal throttling. ACPI
reported 96.05 C with no throttle reason and a 100% passive limit.
Fan RPM was unavailable. HWiNFO was readable, but the safety stop
prevented confirmation of a second publication. The system was under
no NeuroBridge workload. A single poll cannot establish system idleness
or sustained power and utilization.

The guard stopped immediately. No fixture, inference, 10/30/60-second
trials or retries ran. Performance, output equivalence, focus, borderless
presentation, memory stability and live shutdown remain unverified for
this attempt. No capture or presenter process remained. All 30 software
tests passed with `python -m unittest discover -s experiments/tests`.

## ESPCN tensor ownership preflight, 2026-12-17

The [first attempt](../results/native_runtime/ownership_20261217T185053.082403Z.json)
stopped before Q1 A0 compilation. HWiNFO SM2 was unavailable (WinError 2).
ACPI reported 72.05 °C with invalid combined safety status.
On the [requested repeat](../results/native_runtime/ownership_20261217T185413.198524Z.json)
HWiNFO responded and reported thermal throttling. This stopped admission despite
62.29 °C core average, 71 °C core max, 67 °C package and 73.05 °C ACPI.
Neither arm produced device timings, reference comparisons or resource deltas.
Idle CPU and power fields cannot be interpreted as workload measurements.
Retain A0. See the [experiment design](../research/EXPERIMENTS_AND_BENCHMARKS.md#tensor-ownership-experiment).

### Adaptive scheduling and thermal guard

The [single passive check](../results/native_runtime/color_timing_20261217T192109.291319Z.json)
via `python -B research/experiments/color_memory.py` stopped before timing.
Mean across 14 cores was 76 C, P-core 9 and package peaked at 98 C,
P-core 11 read 92 C and ACPI read 78.05 C. Five current flags asserted
(P-cores 8–11 and package/ring). Four E-core flags were maximum-only.
One publication cannot establish duration. Fan, GPU and NPU activity were
unavailable. The raw zero power counter is unverified. No live comparison,
color timing, power savings or hardware performance conclusion followed.

[Simulation](../results/native_runtime/scheduling_20261218T064630.970985Z.json)
and [one-second replay](../results/native_runtime/windows_20261218T064820.437907Z.json)
use the same 18 s synthetic trace. All admissions completed in order within
the window. Age starts at simulated source arrival. Latency starts at admission.
Misses count ready ages over 50 ms. Useful means consumed within 50 ms.
Unused includes late, overwritten or unconsumed ready outputs.

| Policy | Accepted | Ready/s | Useful/s | Misses | Unused | Mean slots | Age p95 ms | Changes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 | 631 | 35.06 | 33.22 | 32 | 33 | 0.54 | 57 | 0 |
| Q2 | 726 | 40.33 | 36.78 | 63 | 64 | 0.73 | 60 | 0 |
| Adaptive | 559 | 31.06 | 28.56 | 42 | 45 | 0.55 | 60 | 9 |
| Early Q1 | 416 | 23.11 | 21.44 | 30 | 30 | 0.39 | 57 | 0 |
| Early Q2 | 469 | 26.06 | 22.83 | 58 | 58 | 0.52 | 57 | 0 |
| Early adaptive | 297 | 16.50 | 14.39 | 38 | 38 | 0.33 | 57 | 6 |

All p95 processing latencies were 57 ms. Every case recovered its first
fresh consumption after 24 ms. Adaptive reached 60/s again at 16.37 s,
while early adaptive ended at 30/s. Changes stayed at least one second
apart. Keep fixed scheduling as control. Lower waste versus Q2 came at
lower useful throughput and no p95 benefit.

Release capture rebuilt with `cmake --build build --config Release --target native_window_capture`.
Software regressions passed with `python -B -m unittest discover -s experiments/tests`
(37) and `python -B -m unittest discover -s research/experiments` (17).
The six replay summaries matched exactly. Live quality and stability remain unverified.

### Phase 29 — NPU remote host memory

The [first preflight](../results/native_runtime/remote_host_20261218T065920.577526Z.json)
stopped before A0 Q1. HWiNFO SM2 returned WinError 2. ACPI 62.05 C alone
cannot satisfy safety requirements. No NPU compilation, remote allocation,
latency, throughput or workload resource measurements were obtained.

A [user-requested check after HWiNFO startup](../results/native_runtime/remote_host_20261218T070304.951907Z.json)
still returned SM2 WinError 2. The ACPI zone reached 95.05 C, independently
triggering the emergency stop before A0 Q1. Core temperatures and current
throttling were unavailable. No workload started.

[Software checks](../results/native_runtime/remote_host_software_20261218T070030.973803Z.json)
verified the pinned model hash and static FP32 ports without compilation.
Six focused tests used simulated requests and context with real host
tensors. They cover changing inputs, wrong outputs, mixed-device rejection,
aliasing, alignment, Q1/Q2 reuse and interrupted cleanup. Regression runs
passed 23 research and 37 experiment tests via
`python -B -m unittest discover -s research/experiments` and
`python -B -m unittest discover -s experiments/tests`.
Keep A0. Device correctness, staging and performance remain unresolved.
[Commands and measurement boundaries](../research/EXPERIMENTS_AND_BENCHMARKS.md#phase-29--three-ownership-modes).

### Cross-adapter heap feasibility

[Historical resource-handle import](../results/native_interop_20261211T141230.777173Z.json)
succeeded on GPU but NPU zeMemAllocHost returned
`ZE_RESULT_ERROR_INVALID_ARGUMENT` (0x78000004). This does not identify
the cause or establish whether the heap variant works.

[Software result](../results/native_runtime/cross_adapter_20261218T081918.416328Z.json)
passed with OpenVINO 2026.5.1, MSVC 19.52 and Windows SDK 10.0.26100.0
in Release. Windows driver inventory reported Intel Arc 32.0.101.9261
and AI Boost 32.0.100.5600. The self-test exercised eight changing host
patterns, stale and corrupt values, invalid sizes, flags, offset and alignment,
and NT handle cleanup after simulated failure. Python regression discovery
passed 37 tests in experiments/tests and 27 in research/experiments.

The [previous safety stop](../results/native_runtime/remote_host_20261218T070304.951907Z.json)
recorded 95.05 C ACPI and unavailable HWiNFO. No new preflight or device
work was performed. Adapter matching, heap creation, both imports, device
visibility and timing remain unverified. A1 omits explicit intermediate
application copies by design. Physical zero-copy remains unproven.
Keep staged A0. No ESPCN or live integration was attempted.
[Build and protocol](../research/EXPERIMENTS_AND_BENCHMARKS.md#shared-heap-feasibility-protocol).

### ESPCN clamp before pixel shuffle

Historical [Q2 live data](../results/pacing/stability_20261212T055900.035864Z)
showed mean / p95 submission-to-callback latency of 9.55 / 11.07 ms
at 640×360 (498 frames) and 30.76 / 38.49 ms at 960×540 (290).
The latter session changed admission rate. These are context only.

[Offline report](../results/native_runtime/espcn_clamp_20261218T083820.068845Z.json)
and [reproduction](../research/EXPERIMENTS_AND_BENCHMARKS.md#espcn-clamp-experiment).

| Static input | Output | Dense convolution MACs, both | Logical FP32 outputs of conv 1 / 2 / 3, bytes | Control / candidate IR bytes |
|---|---|---:|---|---:|
| 640×360 | 1280×720 | 4,880,793,600 | 58,982,400 / 29,491,200 / 3,686,400 | 111,912 / 110,131 |
| 960×540 | 1920×1080 | 10,981,785,600 | 132,710,400 / 66,355,200 / 8,294,400 | 112,040 / 110,251 |

Per low-resolution pixel, 5×5 (1→64), 3×3 (64→32) and 3×3 (32→4)
cost 1,600 + 18,432 + 1,152 MACs, including padded positions.
The middle layer accounts for 87.0%. Bias adds cover 100 channels and
Tanh covers the first 96. DepthToSpace permutes four channels into one.
Logical sizes exclude tiling, fusion and allocator overhead. The candidate
reduces imported nodes from 48 to 45 including two scalar constants.
Each IR retains 85,136 trained FP32 bytes. The ONNX source is 86,884 bytes.
The roughly 1.6% smaller IR does not imply faster execution.

All 2,995,200 static tail values matched exactly. Both IRs also passed the
same four moving 32×20 HUD frames with saturated colors, thin lines and
text. Against original reconstruction, SSIM was 1, PSNR infinite (JSON
null for zero MSE), and there were zero BGR or temporal delta mismatches.
Against the synthetic 64×40 high-resolution targets both scored
13.18–13.54 dB and SSIM 0.716–0.743. Fine alternating lines are lost
during area downsampling. This small stress fixture cannot predict
general image quality. Corrupted outputs and swapped subpixels were detected.

The [prior failed gate](../results/native_runtime/cross_adapter_20261218T082438.234369Z.json)
reported HWiNFO SM2 unavailable. No new preflight or device work ran.
NPU correctness, compile time, working set, throughput and latency changes
remain unmeasured. Keep the original model. Regression commands
`python -B -m unittest discover -s research/experiments` and
`python -B -m unittest discover -s experiments/tests` passed 31 and 37 tests.

## Passive SM2 follow-up

After HWiNFO startup, automatic review blocked the combined qualification
command before execution. A [single read-only observation](../results/native_runtime/hwinfo_observation_20261218T101355.920393Z.json)
returned a core mean of 90.43 C, Core Max and CPU Package of 102 C and
current throttling. This exceeds the 95 C emergency threshold. The timestamp
records transcription of the returned fields. No sustained duration can
be inferred. Neither RGB24 nor Direct BGR ran.

## Phase 35 latency replay

[Offline replay](../results/native_runtime/latency_replay_20261218T115438.442175Z.json)
of six completed 10-second Q2 external fixture recordings. The original
metrics and native submissions are unchanged. Parentheses give the requested
cap, with 0 uncapped. Successful return intervals use consecutive in-window
timestamps. The last three columns count intervals meeting the exact budgets
of approximately 33.33, 22.22 and 16.67 ms.

| Input width (cap) | Submissions/s | Intervals | 30 | 45 | 60 |
|---|---:|---:|---:|---:|---:|
| 640 (0) | 49.7 | 496 | 471 | 396 | 160 |
| 640 (30) | 21.4 | 213 | 30 | 0 | 0 |
| 640 (45) | 25.4 | 253 | 134 | 24 | 0 |
| 960 (0) | 28.9 | 288 | 206 | 57 | 0 |
| 960 (30) | 19.2 | 191 | 2 | 0 | 0 |
| 960 (45) | 19.8 | 197 | 27 | 6 | 0 |

The [640 cap-30 case](../results/pacing/stability_20261212T055900.035864Z/10s_640_q2_cap30/external_window_20261212T055926.512721Z_b230fd/metrics.json)
recorded 488 readbacks, 274 pre-admission drops including one expired
frame, 214 submissions and no presenter drops. It had 56 reduced admissions.
Representative elapsed times in milliseconds follow. Legacy aggregates use
nearest-rank p50. Only the last row has raw timestamps sufficient to derive
a median (38.503 ms) and maximum.

| Stage | n | Mean | p50 | p95 | p99 | Max |
|---|---:|---:|---:|---:|---:|---:|
| Staging Map | 488 | 0.744 | 0.716 | 1.186 | 1.699 | — |
| BGRA to RGB | 488 | 0.622 | 0.578 | 1.126 | 1.411 | — |
| Input mailbox wait | 214 | 11.119 | 12.144 | 29.477 | 30.697 | — |
| Preprocessing | 214 | 1.410 | 1.406 | 2.240 | 2.489 | — |
| Submit to callback | 214 | 16.765 | 16.791 | 18.031 | 19.812 | — |
| Ordered retirement | 214 | 0.110 | 0.104 | 0.173 | 0.218 | — |
| Postprocessing | 214 | 5.205 | 5.055 | 6.768 | 7.564 | — |
| Output-ready to Present return | 214 | 2.154 | 2.076 | 2.645 | 3.136 | — |
| Dequeue to Present return | 214 | 38.466 | 39.592 | 57.764 | 58.991 | — |
| Return spacing | 213 | 46.612 | 38.503 | 78.514 | 81.497 | 82.753 |

Request latency had the largest mean among the individual processing
stages. Mailbox waiting had a longer p95. Cross-frame overlap and missing
paired dequeue timestamps prevent attribution of individual long frames,
reconstruction of latency compliance or inference of physical display FPS.
Older native stage summaries can include drain submissions. Five cases
had reduced admissions. None qualifies for a new adoption decision.

The software checks used synthetic clocks and archived measurements only.
Release capture, presentation and capture_color_test built successfully.
Both [regression suites](../research/OPTIMIZATION_SUMMARY.md#software-regression-procedure)
passed, 51 live/offline tests and 32 research tests. No live performance
or instrumentation overhead was measured.

## Phase 36 virtual admission

[Machine-readable simulation](../results/native_runtime/deadline_20261218T120714.436252Z.json) at
reference 4b0ab05. The [audit](ARCHITECTURE.md#phase-36-admission-audit)
defines the production contract. No device or thermal workload ran.
The four-second synthetic runs use integer nanoseconds and a single
latest input, FIFO completion and one replaceable output. The source
publishes at floor(i × 10^9 / Hz), starting at time zero. Dequeue is
assumed 2 ms before publication. Inputs are 30/45/60/90/120 Hz, depths
1/2 and caps 15/30/45/60 or zero. No Phase 35 percentile is used to
invent an event. The [archived rates](#phase-35-latency-replay) include
five cases with reduced admissions and cannot isolate pacing.

### Policies

A uses the last actual acquisition plus the rounded-up period. B uses
the first acquisition of each cap segment as origin. After admission at
offset t it schedules grid index floor(t × r / 10^9) + 1 directly, with
a ceiling division to nanoseconds. No expired tick is replayed.
This follows the missed-tick idea in Intel OpenVINO snapshot O,
`src/plugins/intel_npu/tools/protopipe/src/simulation/dummy_source.cpp`,
lines 44–64. Both variants use the same event and millisecond wait model.

- Strict B takes the later of the grid deadline and A's eligibility.
  The next grid tick is at most one rounded-up period from now. Thus the
  minimum spacing dominates and strict B is algebraically equivalent to A.
- Recovery B allows at most 20% shortening, retaining strict 15/s spacing.
  It can correct phase at the cost of the original contract. After cap
  changes all modes enforce the new spacing from the last actual admission
  before reanchoring. Uncapped operation discards accumulated pacing debt.

### Inputs and denominators

The stable model spends 2 ms on input processing, 16 ms on independent
request service, 5 ms on ordered postprocessing, 0.5 ms on presenter
acquisition and 2 ms to return. Five single-scenario variations exercise
9/27/12/40/7 ms request service indexed by source ID modulo five plus
18 ms delayed callbacks every seventh ID, presenter stall from 1 to 1.6 s,
24 ms postprocessing, cyclic wait lateness of 0/0.6/2/4 ms, or batched
triples 0.5 ms apart with dropped IDs and a 350 ms gap. The separate
reduced suite applies 15/s over [1,3) seconds, then restores the initial
cap. It omits unchanged 15/s cases. This virtual recovery is independent
of the live thermal latch.

Arrays are nearest-rank p50/p95/p99 in ms. Residence runs from publication
to acquisition. Age runs from dequeue to simulated submission return.
Useful counts in-window returns aged at most 50 ms per second. Deadline
misses are older returns. Replacements, input expiry, overwritten output
and output expiry are separate. Phase error sums within-segment elapsed
time minus the ideal span for the admission count, including gaps and
stalls. Skipped ticks count crossed grid opportunities at admissions.
Occupancy is the time integral of owned slots from request start through
retirement divided by duration. Inference slot utilization divides summed
service time by duration times depth. It cannot measure NPU utilization.
Presenter blocking counts wait time while otherwise eligible until output
acknowledgement or wake. Recovery measures time from presenter resumption
to the first useful return from a fresh dequeue. Timer dispatch, real GPU
contention, driver queues and mutex races are unmeasured.

### Outcomes

Equal-weight case averages below use per-case p95 values. Violations are
total intervals shorter than the production minimum under the effective cap.

| Suite | Policy | Useful/s | Residence p95 ms | Age p95 ms | Misses | Violations |
|---|---|---:|---:|---:|---:|---:|
| 300 constant | A or strict B | 23.965 | 12.864 | 48.573 | 4,804 | 0 |
| 300 constant | Recovery B | 24.606 | 11.304 | 47.005 | 4,610 | 5,340 |
| 40 reduced | A or strict B | 26.294 | 13.261 | 40.831 | 52 | 0 |
| 40 reduced | Recovery B | 26.713 | 12.103 | 39.628 | 0 | 530 |

At stable 60 Hz, cap 30 and Q2, A admitted 118 frames and returned 117.
Admission intervals were 34.00/34.33/34.33 ms, residence 8.00/15.67/16.33
and age 35.50/43.17/43.83. Recovery B returned 120 with 79 spacing
violations. Across constant cases 4,073 shortfalls exceeded one nanosecond,
the largest reaching 6.667 ms. Useful rate fell in 11 cases. In reduced
runs 412 shortfalls exceeded one nanosecond outside the strict 15/s segment.

A separate always-ready 45/s clock advanced 162,000 intervals with a fixed
250 µs offset after each due time, without millisecond waits. A and strict
B slipped 40.500126 s over one nominal hour. Recovery B slipped 250 µs
but incurred 126,000 one-nanosecond violations from fractional periods.
This isolates arithmetic drift from overload.

**Decision:** retain A. All 340 strict comparisons matched. Recovery B fails
the spacing contract. No runtime flag or production change is justified.
The software suites passed 51 and 37 tests. Native code was unchanged.

## Phase 37 expired wait comparison

[Virtual results](../results/native_runtime/admission_waits_20261218T121431.658868Z.json)
reuse the [Phase 36 model](#phase-36-virtual-admission) and production
wait decision. Each group has 126 paired four-second cases at 30/60/120 Hz,
caps 0/30/45, depths 1/2 and all seven scenarios. A uniform assumed
decision cost of 0, 5 or 50 microseconds follows each failed attempt,
including non-pacing blocks. These are sensitivity inputs. Shared periodic
clocks can align within a nanosecond and exaggerate crossings. No occurrence
probability is inferred. Forced tests separately exercise the one-nanosecond
boundary and mock timeout or event return. An expired fallback counts a
potentially avoidable request even if genuine blocking would follow.

| Gap µs / mode | Fallbacks | Requested / actual fallback ms | All waits ms | Retries | Useful/s | Wakes/s | Attempts/s | Misses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 both | 0 | 0 / 0 | 366106 | 0 | 26.260 | 130.76 | 161.29 | 1882 |
| 5 control | 1156 | 11560 / 9819 | 367246 | 0 | 25.302 | 128.72 | 158.82 | 2160 |
| 5 retry | 0 | 0 / 0 | 365736 | 350 | 26.292 | 130.74 | 161.96 | 1871 |
| 50 control | 1164 | 11640 / 9822 | 364333 | 0 | 25.224 | 128.82 | 158.93 | 2196 |
| 50 retry | 0 | 0 / 0 | 362755 | 364 | 26.228 | 130.74 | 162.00 | 1903 |

Counts and times are totals. Rates and these p50/p95/p99 triplets in ms
are equal-weight case averages. Attempts/s is a CPU activity proxy only.
Wakeups include immediate signals. After a different admission, later
event sequences can diverge. Retry and fallback totals need not match.

| Gap µs / mode | Mailbox residence | Software age |
|---|---|---|
| 0 both | 4.51 / 12.00 / 12.50 | 36.30 / 46.59 / 47.83 |
| 5 control | 5.07 / 11.95 / 12.31 | 36.80 / 46.33 / 47.37 |
| 5 retry | 4.25 / 11.87 / 12.43 | 36.11 / 46.46 / 47.65 |
| 50 control | 5.22 / 11.92 / 12.37 | 36.95 / 46.38 / 47.53 |
| 50 retry | 4.33 / 11.85 / 12.46 | 36.18 / 46.46 / 47.70 |

All 378 pairs had zero spacing violations. The synthetic median and useful
rate justify retaining an opt-in experiment. Slightly higher age tails and
wake counts, plus unknown incidence, rule out changing the default.
No live gain was measured.

## Phase 38 color fusion

[Untimed validation](../results/native_runtime/fused_20261218T123023.115516Z.json)
and the [guarded attempt](../results/native_runtime/fused_20261218T123040.427859Z.json)
produced identical validation records. Each covered 14 inputs per size.
Both 1280×720 and 1920×1080 outputs were contiguous BGR8. Every paired
SHA-256 matched. Changed pixels, changed channels, maximum and mean absolute
error were zero throughout. The harness detected one corrupted channel,
checked independent backing arrays, retained input pixels, chroma and
model output, and matched preprocessing. Tests also compare a separate
sequential postprocessor on changing inputs and rounding boundaries.

Fixtures include black, white, saturated bars, gradient, checkerboard,
alternating luma extremes, text and edges, two seeded random frames,
half-code neighbors and five resized archived inputs. Luma is synthetic,
including grayscale-derived planes for archived images. No inference ran.
Exact agreement applies to these fixtures and this OpenCV dispatch.

The CPU timing gate stopped before warm-up. HWiNFO SM2 was unavailable
(WinError 2) and ACPI measured 84.05 C above the 75 C start gate. CPU
temperature was unavailable. Neither size has timing samples for either
path. Median and p95 remain unavailable. No retry. The [structural
estimates](../research/MEMORY_TRAFFIC.md) justify further study only.

## Phase 39 integrated verification

[Host-only record](../results/native_runtime/integrated_color_20261218T124148.337012Z.json).
At each size and depth, 14 changing Phase 38 inputs passed through the live
allocator and admission/retirement functions with mocked device completion.
All 56 paired BGR8 hashes matched the frozen reference, with zero differing
pixels. Q2 completed in reverse notification order and retired FIFO. The
test checked disjoint slots, stable pixel pointers and preserved input
and luma hashes. No archived real ESPCN NPU luma tensors were found.

| Input | Control workspace/slot | Fused workspace/slot | Fused Q1 including source | Fused Q2 including sources |
|---|---:|---:|---:|---:|
| 640x360 | 35,020,800 | 20,275,200 | 20,966,400 | 41,932,800 |
| 960x540 | 78,796,800 | 45,619,200 | 47,174,400 | 94,348,800 |

Allocated storage bytes exclude shared mappings, validation scratch and
driver storage. No device throughput, timing or process memory benefit
was measured.

## Phase 40 controlled A/B qualification

**BLOCKED before A.** The [readiness record](../results/native_runtime/qualification_40_20261218T124904.588470Z.json)
at 4c5ba0e contains the three x64 Release file hashes. AVX2 and FMA3
were available, the DLL export loaded and the ESPCN digest matched
provenance. OpenVINO discovered Intel AI Boost. No model was compiled.

The first passive sample reported ACPI 66.05 C. HWiNFO SM2 was unavailable
(WinError 2), leaving CPU temperature and current throttling unknown.
The earlier monitoring policy blocked this attempt. Passive system CPU was 40% and
the probe working set was 114,769,920 bytes. Raw zero package power
was unverified. These readings describe the probe alone.

Neither arm ran. Useful submissions, postprocessing distributions,
software age, mailbox residence, request latency, pacing, drops, CPU,
working set under load, live pixel equality and percentage changes are
unavailable. Keep original RGB24 and OpenCV reconstruction.
