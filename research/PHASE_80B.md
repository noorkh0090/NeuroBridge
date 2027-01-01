# Phase 80B — One D3D12 presentation path

**Experimental, 2027-01-01.** The owner must actually render fewer pixels.
A window capture or smaller swap chain cannot impose that contract on another
application. This implementation is an owned renderer control. Gameplay,
8R, external capture, thermal policy and the 80A renderer are unchanged.

## Reproduce

On the project Windows setup, use the existing venv, VS C++/Windows SDK,
CMake, a 1080p60 desktop and the installed Intel PresentMon 2 SDK/service.
No optional research drive is needed. Use separate commands in PowerShell,
reviewing the results before proceeding. Esc exits the active renderer.
Ctrl+C cancels the campaign. Stop on watchdog failure.

```powershell
.\nb.cmd research80b build
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase80b
.\nb.cmd research80b screen
.\nb.cmd research80b confirm
.\nb.cmd research80b light
.\nb.cmd research80b sync
.\nb.cmd research80b queue
.\nb.cmd research80b sync1
.\nb.cmd research80b paired
.\nb.cmd research80b probe
.\nb.cmd research80b audit
.\nb.cmd research80b flip
```

[Host](experiments/phase80b/host.cpp) reuses Phase 65 Lab, camera, textured
meshes and bitmap HUD. Two depth-tested instanced draws cover the courtyard
or railings and swaying cutout grass. The loaded pixel shader evaluates
six lights and area visibility against scene boxes. Light uses one light
and skips the shadow test. Each run follows the same repeating 30 poses,
with a cut halfway. This is a small raster sample, not a commercial engine.
The 80A compute workload and earlier WGC scenes are not matched controls.

[Spatial::record](experiments/phase80b/resolve.hpp) borrows one direct
command list, monotonic identity, scene dimensions, RGBA8 color and
optional depth. The fixed output is 1920×1080. The host checks texture
extents including D32, sets both viewport and scissor, then either draws
directly to the backbuffer or dispatches existing [AMD EASU](experiments/phase78a/easu.hlsl)
on perceptual RGB with real input dimensions and 120×68 groups.
The latter pays for a full output copy from UAV to backbuffer. The 160×52
HUD is drawn last before the sole flip-discard Present. No WGC, NPU or
CPU pixel path in measurement. The single queue orders RT/SRV and UAV/copy
transitions. Each of three allocator/backbuffer slots waits for its own
fence before reset. The fence covers graphics commands, not scanout.
Depth stays depth-write. No velocity, exposure, history or jitter is invented.

## Measured performance

[Screen](../results/phase80b_20270101T153643.420363Z/summary.json) and
[reverse confirmation](../results/phase80b_20270101T153907.427055Z/summary.json)
used 90 and 180 timed frames after 36 warm-ups. All four are interval zero
with tearing allowed. The table uses confirmation values except where labeled.
GPU units are timestamp intervals on the direct queue, including any stalls.

| Internal | Submissions/s screen → confirm | Positive events/s | Scene / EASU / copy / total GPU ms | Event gaps p50 / p95 / p99 ms | Mean age ms | SSIM / PSNR dB |
|---|---:|---:|---:|---:|---:|---:|
| 1080 | 205.6 → 212.8 | 213.2 | 4.615 / — / — / 4.616 | 4.69 / 5.11 / 5.30 | 9.81 | reference |
| 900 | 238.6 → 246.9 | 246.8 | 3.327 / .478 / .185 / 3.995 | 3.99 / 4.70 / 4.82 | 8.58 | .9656 / 34.49 |
| 864 | 264.7 → 265.6 | 265.7 | 3.049 / .480 / .175 / 3.710 | 3.75 / 4.10 / 4.42 | 7.96 | .9630 / 34.21 |
| 720 | 339.0 → 343.4 | 343.5 | 2.211 / .473 / .171 / 2.860 | 2.86 / 3.27 / 3.51 | 6.21 | .9533 / 33.22 |

**VERIFIED** for this workload only. All three clear +15% submission
throughput in both orders. 864p gained 28.7% and 24.8%, with 19.6% lower
confirmation GPU time. Raster replay counted 2,672 input primitives in
every sample. Pose 3 pixel invocations fell from 4,640,460 to 3,003,448
at 864p. The backbuffer stayed native. The 179 confirmation intervals
give only two samples in the slowest 1%, so those JSON numbers are
descriptive only. Renderer process CPU time was .61–1.13 ms/frame
(coarse GetProcessTimes), working sets 68–81 MiB in confirmation.

**REJECTED** as an unconditional optimization. The [light](../results/phase80b_20270101T154106.014215Z/summary.json)
native GPU time was .476 ms versus 1.002 ms at 864p. Resolve and copy
alone cost more than the original light draw. And the [synchronized](../results/phase80b_20270101T154300.194586Z/summary.json)
runs all delivered about 60 positive events/s. Interval-zero events can
cover only part of a refresh. Rates over 60 do not indicate complete
frames seen per second on this panel. No optical or input latency measurement.

**Image checks.** [Pillars](../results/phase80b_20270101T153907.427055Z/detail3.png)
and [railings](../results/phase80b_20270101T153907.427055Z/detail18.png)
show native, 900, 864, 720 left to right. All 16 screen/confirm replay
pairs matched byte for byte. HUD bytes matched native on all four poses.
Grass tips and texture edges lose definition as resolution falls. Mean
absolute change in luma error across 3→4→5 was 2.12 / 2.24 / 2.73 levels
at 900 / 864 / 720. JSON also records RGB errors. Two changes and one
additional pose cannot establish long-term shimmer or color fidelity.
864p is useful under GPU pressure. Prefer native when it already holds
refresh. The quality evidence does not identify a universal optimum.


## Deployment and neural boundary

| Route | Minimum contract and UI | Depth / motion | Synchronization, portability and NPU |
|---|---|---|---|
| Existing game scale setting | Game reduces scene work, keeps native swap chain. Check HUD in that game | Private | Best reach today when exposed. No new copy or public tensor access. |
| Supported upscaler provider | Host picks internal size and calls provider before UI and original Present | Host supplies semantics, jitter and resets | One adapter per integration contract. Borrow resources and return before composition. No implied access from a window. |
| Engine render extension | Owner schedules pre-UI pass, exposes targets and scale policy | Only if explicitly exported | Per engine/version and resource lifetime. Early features possible inside that graph. |
| Native D3D12 | Implemented here. Own RT, depth, command list, presentation and HUD | Depth only | One ordered queue and explicit transitions. GPU-only reuse. Cross-device side lane needs dedicated retained storage. |
| D3D11 | [80A](PHASE_80A.md) controls textures and one chain. Same insertion point | App-defined | Immediate context orders draws. D3D12 bridge adds texture copy, fence and retirement risk. |
| Vulkan | Owner changes attachment sizes and resolves before native UI | Renderer-specific | Explicit image layouts, semaphores and external memory capability checks. No validated NPU import here. |
| Coarse shading / checkerboard | Owner reduces selected samples. Native HUD possible. No inherent dimension change | Rate map or temporal history | Attachment creation, map production or resolve must pay back. Driver support alone cannot select shading work. |
| External WGC | Existing compatible windows. Can only process already exported pixels including HUD | Neither | Capture, transfer and a second presentation. Cannot recreate an internal control or its timing from the outside. |

The supported path for arbitrary games remains their own scale control where
available. Test a provider only with an authorized pre-UI interface. No DLL
replacement, interception or process modification. The [OptiScaler feature
contract](https://github.com/optiscaler/OptiScaler/blob/e7af17efdbce8ad987707efb8076b17437e53d9f/OptiScaler/upscalers/IFeature.h)
separates RenderWidth from output, but this creates no public extension
point in an unmodified game. [XeSS](https://github.com/intel/xess/blob/main/inc/xess/xess_d3d12.h)
describes separate color, velocity, conditional depth and output resources.
[Streamline slEvaluateFeature](https://github.com/NVIDIA-RTX/Streamline/blob/main/include/sl_core_api.h)
expects host frame identity and command context. Those contracts are
design references only. [Microsoft frame buffering](https://github.com/microsoft/DirectX-Graphics-Samples/blob/master/Samples/Desktop/D3D12HelloWorld/src/HelloFrameBuffering/D3D12HelloFrameBuffering.cpp)
informs allocator retirement. The reused [FSR headers](https://github.com/GPUOpen-Effects/FidelityFX-FSR/blob/master/ffx-fsr/ffx_fsr1.h)
retain the [AMD MIT notice](experiments/phase78a/AMD-FSR-LICENSE.txt).
Neither D: reference root was accessible. The local OptiScaler package
was binary/config only. See [unused sources](RESEARCH_BACKLOG.md#internal-rendering-follow-ups)
for further leads. No new upstream code or SDK was redistributed.

**UNVERIFIED neural hypothesis.** Replacing EASU alone buys .48 ms at 864p.
Even eliminating its copy buys only .655 ms combined. [79B](PHASE_79B.md)
measured 2.19 ms submit-to-callback in another workload. Serial replacement
would need at least 1.71 ms hidden before even paying for packing and
synchronization if that cost held. A compact 4×90×160 FP16 map costs
115,200 bytes each way or 13.824 MB/s logical round-trip at 60 Hz.
Full 864p plus 1080p RGBA8 would move 13,602,816 bytes per pair. Neither
estimate measures DRAM traffic. Shared heaps still require ownership fences
([55](PHASE_55_SHARED_MEMORY.md), OpenVINO local
`src/plugins/intel_npu/tests/functional/behavior/remote_tensor_tests/dx12_remote_run.cpp`).
Only reconsider an early compact branch after a real depth/features producer
and before independent lighting work, with a GPU operation it actually
replaces. This forward pass finishes shading before color is available.
There is no demonstrated late slack. A future slot must retain its own
features and result through both completions, require exact frame and
extent identity and choose GPU at recording time on any miss. No queue
wait for inference. Prefer GPU alone today.


## What went missing in 80A

**VERIFIED boundary, PARTIALLY VERIFIED mechanism.**
[Audit of historical raw data and unchanged D3D11 light case](../results/phase80b_audit_20270101T154808.368892Z/audit.json).
Across the 14 completed original cases 392 of 394 missing measured joins
were tails with no SDK row in the call bracket. One internal gap in light
1080p and one rejected native API duration account for the other two.
Single PID/chain, no evidence of a growing QPC offset. Missing rows cannot
be reclassified as discards. The old process already flushed its GPU queries
and stayed alive through the single read. That drain did not ensure ETW delivery.

- Keeping that process alive and polling 30 more times over 3 s after the
  old 1.6 s delay returned **zero** additional rows. The 16 raw events
  (five measured joins) ended in independent flip. Waiting alone did not fix it.
- [Same D3D11 light case with supported tearing flags](../results/phase80b_audit_20270101T155421.229922Z/audit.json)
  returned zero rows on the first read, then 129 together, including 118
  measured joins. Presentation behavior changed too. This identifies
  both asynchronous batch delivery and sensitivity to the presentation
  path, without proving where the legacy trace stopped inside the driver
  or service. Do not compare the rates as an observer optimization.
- [D3D12 probe](../results/phase80b_20270101T154706.685005Z/summary.json):
  269.5 submissions/s observer off versus 262.4 on in one 864p pair.
  The observed arm omitted the post-window workload to test the old
  boundary. Even extended reading left two measured unknowns (88/90).
  No display rate reported there. Short runs and different tails prevent
  isolating observer overhead to a precise percentage.

**80B correction.** Start tracking the owned PID before drawing. Poll
[the frame query](https://github.com/GameTechDev/PresentMon/blob/main/IntelPresentMon/PresentMonMiddleware/FrameMetricsSource.cpp)
during rendering. Keep 60 excluded continuing frames after measurement
and drain while the chain lives. No ETW service changes. The first screen
allowed 1.8 s after rendering. Subsequent runs stop reading once ten extra
rows beyond warm-up and measurement arrive or the 3.2 s bound expires.
[Reduction](experiments/phase80b/analysis80b.py) checks consecutive DXGI
PresentCount, QPC order, slot bounds and GPU stamps. The SDK has no such
count in this query, so event identity still requires the existing Phase 73
unique bracket, consistent API duration/end, chain and unique event start.
The optional SDK byte DROPPED_FRAMES is separate from UNTIL_DISPLAYED.
Count positive delays, explicit discards, SDK repeats and unknowns separately.
Group duplicate display times. A missing field is never evidence of a drop.
The repeat count covers SDK-tagged events only, not panel refreshes.
Event cadence uses distinct timestamps from first to last under complete,
ordered coverage. Submissions divide successful calls by pre-wait start
through last return. Preserve the different endpoints.

The historical 1080p screen's 191.56 ms positive age contained 182.30 ms
from Present start to estimated render completion and 8.98 ms thereafter.
Recording cost .28 ms. The overlapping 48.01 ms host Present wall time
cannot be added. 182.30 ms spans about 3.8 historical GPU frame durations,
consistent with queued work. There was no independent calibrated GPU start
in 80A to apportion it further. Do not subtract D3D12 measurements from this.

## Queue experiment

[Interval zero](../results/phase80b_20270101T154505.175029Z/summary.json)
uses the supported [DXGI waitable chain](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_3/nf-dxgi1_3-idxgiswapchain2-setmaximumframelatency)
at maximum latency one versus the three-buffer default. Both still use
three buffers. The 864p change moved execute-to-first-GPU-stamp from
3.99 to .09 ms but admission from .014 to 3.91 ms. Pre-wait age barely
changed (8.13 → 8.10 ms), submissions fell 262.9 → 234.1/s.
**REJECTED** as a default. Native reversed in this block (179.1 → 190.7/s)
but default GPU duration also rose to 5.28 ms versus 4.62 ms and three
waitable calls were discarded in composed mode. Native control variation
is material. Never infer a universal gain from one queue pair.

[Interval one with latency one](../results/phase80b_20270101T155315.186260Z/summary.json)
cut 864p age from 53.56 to 32.01 ms in the short screen and native
from 54.68 to 32.13 ms, retaining ~60 events/s. Age includes 15.49 and
15.58 ms admission respectively. The DXGI gate precedes command recording.
GPU clock calibration uses the starting QPC anchor and reports end drift.
If absolute drift reaches 1 ms, cross-clock estimates are withheld.
Sub-ms differences are especially uncertain. The GPU finish to event span
includes presentation scheduling. It cannot isolate DWM or panel latency.


**VERIFIED for synchronized operation on this fixture.**
[Longer reversed comparison](../results/phase80b_20270101T155456.921960Z/summary.json),
180 calls each. Age starts before all waits and ends at the SDK display event.

| Input / queue | Events/s | GPU ms | Admission / Present ms | Age mean / p95 / p99 ms | Interval jitter ms |
|---|---:|---:|---:|---:|---:|
| 1080 default | 60.00 | 5.00 | .02 / 16.52 | 53.33 / 54.46 / 57.53 | .125 |
| 1080 max 1 | 60.00 | 4.98 | 15.65 / .70 | 32.17 / 32.64 / 32.84 | .133 |
| 864 default | 59.99 | 3.99 | .02 / 16.48 | 53.68 / 55.03 / 56.40 | .183 |
| 864 max 1 | 60.00 | 4.08 | 15.62 / .71 | 32.14 / 32.69 / 32.87 | .168 |

At 864p outstanding prior GPU submissions at recording fell from 1 to 0,
execute-to-start from 20.98 to .76 ms and GPU-end-to-event from 28.58
to 11.49 ms. These intervals overlap host waits. The improvement comes
from bounding queueing, not faster inference or a new shader. Native saved
21.16 ms too. Prefer interval one with max one for this synchronized
renderer. Keep the original non-waitable path for throughput comparisons.

## Validation and integration decision

- Intel Arc 32.0.101.9261, Windows build 26300, PresentMon API loader
  2.6.1.0. Across the seven regular stages (26 cases), 3,420/3,420
  measured calls were classified, with 3,417 positives, three explicit
  drops, zero tagged repeats and zero unknowns. Observer-off, no-tail and
  old D3D11 diagnostics are separate, including their incomplete results.
  The 60 Hz panel cannot verify a higher rate of fully displayed images.
- ACPI watchdog, 25 s between cases and bounded child lifetime preserved.
  Maximum sampled zone in regular runs 88.05 °C. Optional core and throttle
  coverage insufficient. The 1 Hz system counters had zero to three
  samples in short windows. Package power is unvalidated, no energy
  conclusion. No NPU execution, game launch or changes to user settings.
- Release builds and HLSL compilation passed. Existing 80A X3556 integer
  arithmetic warnings remain. 196 tests passed (core plus phases 54, 60,
  62, 63, 73–77, 78A, 79B, 80A and 80B via unittest discovery). Ten new
  tests cover strict joins, missing/discarded events, duplicate events,
  chronology, HUD and chroma corruption, clock drift and legacy suffixes.
- Keep raw SDK rows, poll batches, GPU ticks and RGBA replays in local
  `build/phase80b_*`. Share summaries and two bounded crops only.
  [Runner](experiments/phase80b/bench.py), [D3D11 audit](experiments/phase80b/audit.py)
  and [tests](experiments/phase80b/test_raster.py) are opt-in. The two
  D3D11 commands each run one light case and also summarize existing
  local 80A traces when available.
- **Ready for review as an isolated experiment only.** No general game
  deployment, real-game improvement or GPU+NPU advantage is verified.
  A future cooperating renderer would need to show missed-refresh
  recovery versus its strongest native paced baseline, with matching UI
  and acceptable moving detail, before making a product change.
