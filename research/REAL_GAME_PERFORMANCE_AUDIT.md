# Phase 52 — Silksong external presentation audit

**Decision: use Native / Bypass for play today.** The external path adds work
to a game that still renders its original window. It cannot remove that render.
No measured saving against native play offsets the added work yet. A
lower-resolution game could save rendering cost relative to native 1080p,
but this requires a matched comparison. The user observed smoother play
without NeuroBridge, roughly 16% GPU off versus 30% on and about 30% NPU
on. These observations have no synchronized baseline trace. The difference
cannot be assigned to NeuroBridge or converted into a game frame rate.

## Evidence and identification

Read-only analysis at `3e19715`. The [sanitized numerical record](../results/native_runtime/game_audit_20261220T122058.351468Z.json)
contains aggregates only. All times below are UTC. Five standalone
`results/external_window_*` directories were found. Dec 18 14:57:54
failed exact-title selection before measurement. The other four match the
reported client, decorated 1282x759 surface and (1,38) 1280x720 crop.
The two Dec 20 sessions match the user's full configuration and are separate
from all fixture suites. Silksong attribution relies on the user's context.
The runtime omits title and executable identity. It cannot establish which
scene was active or whether both runs contained uninterrupted play.

| ID | Start | Configuration | Seconds | Outcome |
|---|---|---|---:|---|
| L1 | Dec 18 15:41:48 | Legacy Q1 uncapped | 17.991 | interrupted |
| L2 | Dec 18 15:44:13 | Legacy Q2 cap 30 | 19.511 | interrupted |
| A | Dec 20 12:09:16.112559 | Detail Performance Q2 cap 45 | 30 | completed |
| B | Dec 20 12:10:48.425693 | Detail Performance Q2 cap 45 | 30 | completed, latest |

L1/L2 ended with recorded thermal stops. See [prior recovery](../docs/BENCHMARKS.md#silksong-recovery).
They reconstructed 2560x1440 internally. A/B used Phase, overlap demand,
20 ms fresh input, direct BGR, 640x360 prediction input, 1280x720 blend
and 1920x1080 display. All logged NPU.0. Each current run verified two
sampled BGR outputs exactly before DXGI stretch. Both recorded insufficient
telemetry coverage for the thermal screen. No new hardware work took place.

## What reached presentation

Divide native counts and completed totals by capture duration. Processed
includes drain. Useful counts only successful Present returns in the half-open
capture window. Recomputed from presentation.json QPC timestamps, with
strictly increasing IDs. These are application submissions, not scanout,
game renders or input-to-photon measurements.

| ID | Capture/s | Readback/s | Processed/s | Useful/s | In-window / all returns |
|---|---:|---:|---:|---:|---:|
| L1 | 53.97 | 53.97 | 13.73 | 13.67 | 246 / 247 |
| L2 | 44.90 | 44.90 | 18.76 | 18.71 | 365 / 366 |
| A | 58.93 | 42.03 | 38.60 | 38.47 | 1154 / 1155 |
| B | 58.80 | 43.77 | 24.00 | 23.90 | 717 / 718 |

Adjacent in-window return intervals and dequeue-to-return ages in ms.
Percentiles use nearest rank. The original session age includes one extra
return per run. A/B all-return means were 26.47 and 26.99 ms.

| ID | Interval mean / p50 / p95 / p99 | SD / max | Gaps >50 ms | Age mean / p95 / p99 |
|---|---|---|---:|---|
| L1 | 72.50 / 71.45 / 82.15 / 88.17 | 4.87 / 92.34 | 245 | 93.07 / 106.94 / 118.66 |
| L2 | 53.14 / 44.29 / 90.71 / 97.61 | 21.22 / 106.90 | 133 | 93.51 / 113.28 / 129.10 |
| A | 25.94 / 22.07 / 49.31 / 55.90 | 10.73 / 79.59 | 48 | 26.46 / 39.66 / 49.87 |
| B | 41.78 / 21.48 / 47.90 / 51.51 | 451.23 / 12104.52 | 16 | 26.99 / 38.23 / 43.47 |

**High confidence finding.** B has one 12.105 s gap between returns at
13.486 and 25.590 seconds. Between markers 791 and 1504, the trace contains
712 intervening WGC dequeues, 540 readbacks, 172 pacing skips and zero
admitted frames. At least 490 of those reads must be duplicates given only
49 expired and one writer-busy read in the entire session. Per-ID duplicate
labels are absent. NPU process engine samples averaged 1.56% in seconds
[14,25), versus 37.75% in [0,13) and 37.40% in [26,30). This rules out
a continuous queue of accepted requests as the explanation. It does not
distinguish a static scene, pause, repeated WGC content or stale source.
The other 715 intervals averaged 24.91 ms with 47.82 ms p95. Keep the
gap in the overall rate. Neither the gap nor its exclusion estimates native FPS.

Even A had 114 of 1153 intervals at least 42 ms long. At a median arrival
spacing of 16.67 ms, phase selection at 45/s must omit some opportunities.
This can produce uneven motion even with fast inference. The display refresh,
physical repeats and attribution of individual perceived stutters remain unknown.

### Losses and occupancy

| Count | A | B |
|---|---:|---:|
| WGC dequeues | 1768 | 1764 |
| Phase / no demand | 369 / 138 | 388 / 63 |
| Readbacks | 1261 | 1313 |
| Expired / duplicate / writer busy | 103 / 0 / 0 | 49 / 543 / 1 |
| Replaced input / pending | 0 / 0 | 0 / 0 |
| Accepted and completed | 1158 | 720 |
| One / two slots occupied after submission | 1067 / 91 | 646 / 74 |
| Output replaced / successful late return | 3 / 1 | 2 / 1 |

Both had ordered callbacks and zero recorded DXGI busy, expired or occluded
presentation drops. Occupancy is sampled at submission, not time-weighted.
No-demand precedes the prior matched callback 54/42 times respectively.
The remaining 84/21 cannot be joined to a completed preceding readback.
No evidence assigns every missing grant to inference. Legacy L1/L2 read back
971/876 frames, replaced 723/509, admitted 247/367 and completed 247/366.
L1 left one unread. L2 left one request unfinished. Legacy occupancy is unavailable.

### Resource and host timing evidence

Mean host durations in ms. Request spans asynchronous submit to callback.
Map includes API and synchronization time. Separate populations and
overlapping work preclude summing stage averages.

| Stage | L1 | L2 | A | B |
|---|---:|---:|---:|---:|
| Copy submission / staging Map | .012 / 1.15 | .012 / 1.61 | .013 / 1.05 | .016 / 1.18 |
| Mapped pixel packing | 3.26 | 3.18 | 3.69 | 4.20 |
| Input mailbox wait | 8.69 | 7.66 | 1.64 | 1.82 |
| Preprocess / request / postprocess | 7.62 / 41.46 / 21.95 | 6.26 / 41.03 / 23.32 | 1.10 / 11.82 / 2.99 | 1.16 / 11.63 / 3.15 |
| Ordered retirement wait | .14 | 1.24 | .18 | .20 |
| Ready to Present return | 7.81 | 8.74 | 3.22 | 3.08 |
| BGR expansion / upload call / Present call | 2.47 / 2.08 / .72 | 2.16 / 1.86 / .64 | .53 / .59 / .48 | .60 / .62 / .53 |

| ID | System CPU % | Capture / presenter GPU % | Python NPU % | Package W | Peak Python / capture / presenter MB | Peak system GB |
|---|---:|---:|---:|---:|---:|---:|
| L1 | 27.74 | 4.00 / 1.96 | 50.27 | 37.23 | 527 / 77 / 140 | 13.10 |
| L2 | 30.23 | 3.58 / 2.80 | 66.73 | 38.46 | 868 / 67 / 130 | 13.36 |
| A | 23.27 | 2.83 / 2.93 | 39.15 | 25.96 | 277 / 68 / 78 | 14.09 |
| B | 19.00 | 3.02 / 1.58 | 23.26 | 23.55 | 278 / 68 / 79 | 14.06 |

GPU/NPU columns are separate busiest process engine averages. Never sum
them. Python GPU is unavailable. No game or DWM counters were isolated.
Decimal working sets can share pages. Python and system peaks are sampled.
A/B Python growth was 1.60/7.37 MB. Package estimates are system-context
proxies, about 0.669/0.985 J per useful return using matched-window samples.
B includes the gap. Neither measures incremental NeuroBridge energy.

## Controlled comparison, kept separate

The [completed matrix](../results/performance_20261220T115831.968290Z/comparison.json)
used ten-second cases. The earlier incomplete suite recorded just Q2 cap
30 at 28.0/s. Exclude it from matched comparisons.

| Fixture and mode | Paint / WGC per s | Useful/s | Age mean / p95 ms | System CPU % | Package W |
|---|---|---:|---|---:|---:|
| Throughput Q2 30 | 120 / 43.9 | 27.6 | 29.78 / 41.42 | 14.29 | 16.76 |
| Throughput Q2 45 | 120 / 54.2 | 39.4 | 25.29 / 34.79 | 18.89 | 22.32 |
| Throughput Q2 60 | 120 / 44.0 | 37.6 | 26.59 / 38.11 | 13.77 | 17.42 |
| Throughput Q2 open | 120 / 45.6 | 38.7 | 26.88 / 37.26 | 16.53 | 17.86 |
| Practical Spatial 30 | 60 / 42.9 | 29.1 | 1.13 / 5.63 | 6.10 | 11.31 |
| Practical Q1 30 | 60 / 43.7 | 24.3 | 29.56 / 31.76 | 11.49 | 13.79 |
| Practical Q2 30 | 60 / 43.5 | 27.4 | 30.31 / 42.45 | 12.84 | 16.55 |

At cap 45 the fixture read back 40.8/s, processed 39.6/s and averaged
11.26 ms per request. A was near this submission rate. The 60 and open
cases do not isolate an NPU ceiling because delivered WGC rates differ.
Spatial avoids the host bridge and inference, but provides different quality.
The single fixture matrix cannot establish savings in Silksong.

## Where GPU and memory work enter

1. [Capture](../experiments/native/cpp/window_capture.cpp) — `run_capture`
   drains up to two WGC surfaces and checks phase and demand. WGC still
   produces surfaces for rejected frames. `Capture::transfer` crops on GPU.
   Spatial copies directly into the swap chain. Detail immediately maps
   one staging texture after CopySubresourceRegion and serializes host access.
   [pack](../experiments/native/cpp/capture_color.hpp) walks pitched BGRA,
   drops alpha and writes BGR. The measured packing interval includes mapped
   memory access. The source loop alone does not prove scalar machine code.
2. `LiveMailbox::publish` copies into shared memory. In the
   [consumer](../experiments/08_live_upscaling.py), `Mailbox.read` checks
   age and compares exact packed bytes before copying into a slot. By
   then B's 543 duplicates have already paid for staging, packing and input
   publication. Direct BGR already removes a channel swap. `Detail.preprocess`
   reduces on CPU, converts to float and extracts Y. `Pipeline.retire`
   waits for ordered completion. `Detail.postprocess` computes the bounded
   luma residual, expands grayscale to three channels and adds it to BGR.
   `Presenter.publish` copies again. Host attempts averaged .28/.30 ms.
3. [Presenter](../experiments/native/cpp/window_present.cpp) — `Mailbox::read`
   copies to private BGR before acknowledging. `run` expands to BGRA,
   calls UpdateSubresource and Present(1, DO_NOT_WAIT) on a waitable
   flip-discard chain. Capacity waits averaged .22/.45 ms. The 720p
   backbuffer stretches to a 1080p [layered popup](../experiments/native/cpp/output_window.hpp).
   No explicit second application scaling pass was found. DWM, WGC internal
   copies, driver staging and actual GPU execution lack GPU timestamps or
   composition traces. Changes in game presentation mode are plausible,
   unmeasured contributors.
4. One logical 720p BGRA payload is 3.6864 MB and BGR is 2.7648 MB.
   B's staging payload alone represents about 161 MB/s and successful
   uploads about 88 MB/s. These estimates exclude pitch, cache effects,
   IPC copies and GPU-internal traffic. Reusable staging, request buffers
   and presenter vectors are already present. No evidence of full-frame
   allocation per iteration. Copies protect ownership, so simply removing
   a mutex or reusing an in-flight WGC surface is unsafe.

**Confidence.** Extra GPU commands and a readback/upload round trip are
confirmed. GPU time, net GPU delta and native game frame times are unknown.
Holding the same game settings, the external process does not reduce
game draw calls. The additional work and visible output cadence make a
net penalty plausible. No evidence proves a system-wide GPU increase of
14 percentage points caused by this application.

## Ranked decisions

| Rank and intervention | Expected benefit and basis | Complexity, GPU / NPU cost | Traffic and quality risks | Validation before adoption |
|---|---|---|---|---|
| 1. Native bypass when no measured benefit, Spatial for scaling only | Removes optional work. Spatial led the 60 Hz fixture in rate and latency | Low. Bypass avoids app GPU/NPU work. Spatial retains WGC, copy and composition, no NPU | No host pixel round trip. Scaling may soften HUD and contours | Compare native 1080p, native 720p, Spatial and Detail on the same scene. Check focus, perceived response and legibility |
| 2. GPU-resident client and independent direct presentation | Reuse Spatial to keep new frames flowing even when a request misses. A showed 48 gaps over 50 ms | Medium-high. GPU texture copies and optional shader, NPU limited to 15 or 30/s | Bounded GPU texture ring costs 3.69 MB per slot. Mixed enhancement can shimmer | Compare same-ID deadline hits, unenhanced fraction, age tails, pacing and game frame times against Spatial |
| 3. Compact Y input and residual-only return with GPU blend | Targets measured packing, full-color IPC and upload. Preserves trained network | High. GPU reduction and blend plus synchronization may offset savings. NPU shape and cost per request unchanged | 640x360 FP32 Y is .922 MB, signed 720p byte delta .922 MB. Rounding, clipping, crop or phase errors can change pixels | First verify area reduction, BT.601 and bounded +/-6 deltas on edges, saturation and moving sprites. Compare GPU time, bandwidth and energy |
| 4. Earlier duplicate suppression and staging overlap | B wasted work before equality checks. A had no duplicates, limiting generality | Medium. GPU dirty-region test or extra staging slot and fence. NPU already skips duplicates | Additional reads or buffers, possible false skips and older frames | Require exact equality evidence, changed single-pixel HUD tests and bounded age. Reject expensive GPU comparisons |
| 5. Motion-gated correction reuse | Could increase enhancement coverage when prediction is late | High. Motion estimation, validation and GPU warping. Lower request frequency possible | History reads and storage. Ghosting, disocclusion and scene cuts are severe risks | Reject by default. Require scene-cut reset, occlusion masks and measured temporal quality on fast motion |

### Coupling and feasibility

Every new Detail submission requires a completed request for that ID.
The underlying game and monitor can continue rendering or repeating images
without a new Detail result. At cap 45 this path cannot sustain 60 distinct
enhanced submissions/s. For a research target of 60 game renders, 60
submissions and 15-30 enhancements/s, first verify 60 unique usable source
frames actually arrive. Neither 60 Hz fixture paints nor WGC dequeues
guarantee this. Use an owned texture ring with fences, never hold WGC
surfaces across inference. Release a slot only after all users finish.
Present the newest eligible source without waiting beyond its deadline.
Blend only a matching ID once its correction is ready. Discard late results.
If few meet the deadline, a bounded one-frame delay might improve coverage
at the cost of responsiveness. Measure that trade explicitly. Never apply
old corrections blindly to new content. Prefer bypass over visible flicker.

The [interop history](OPTIMIZATION_SUMMARY.md) records failed default
D3D12 resource import (0x78000004). The cross-adapter heap passed software
checks only. NPU remote host allocation and request-owned pointers do not
prove shared GPU visibility. Intel's bundled
`intel_npu/tests/functional/behavior/remote_tensor_tests/remote_run.cpp`
exercises host tensors. It does not prove cross-device import here.
Start with explicit compact transfers and synchronization. Do not repeat
the rejected handle route or assume physical zero-copy.

### First decision experiment, proposed only

Use a repeatable offline route with matched settings, display mode,
scene motion and duration. Counterbalance order, preserve watchdogs and
cooldowns, and label static periods independently. Include game alone at
both resolutions, capture only, Spatial and Detail. Record permitted
game frame-time distributions, WGC delivery, presenter intervals, quality,
power and per-process game, capture, presenter and DWM timing where
available. Separate GPU timestamp queries from CPU calls. Count useful
output under motion and check manual input response. Keep Detail optional
unless net quality or energy benefit survives matched comparisons without
material frame-time or responsiveness regression. No production changes
or new hardware measurements were made for this audit.
