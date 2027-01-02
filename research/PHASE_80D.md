# Phase 80D — Early neural work inside VALAR

**Current policy and lifecycle** [80F](PHASE_80F.md) supersedes historical thermal waits and confirms worker shutdown.

**Follow-up, January 2.** The [later guarded rates run](../results/phase80d_20270101T195548.039652Z/summary.json)
completed all four 720p controls. Full-rate matched exactly. Selective 2×2
reduced total PS invocations 22.27% and improved submissions 12.86% versus
full-rate. See [80E](PHASE_80E.md) for reverse order and limits. The earlier
guard stop below remains part of the record.

**2027-01-01 · Retain the host scaler.** Explicit NPU execution and same-frame
consumption are verified on this replay. Faster rendering, improved visual quality
and energy savings are unproven. The host owns the scene, HUD and only swap chain.
This requires renderer cooperation. No effect on gaming, play or 80A–C defaults.

## Reproduce

Use the [80C setup](PHASE_80C.md#reproduce), Core Ultra 5 125H, Arc
32.0.101.9261, Windows 11 build 26300, 1080p60 SDR, OpenVINO 2026.5.1
and Intel AI Boost. [Build](experiments/phase80d/build80d.py) stages a private
copy of [Intel VALAR b8630908](https://github.com/GameTechDev/VALAR/tree/b863090801b4a2d0e405b6c7ca2c980de610d547).
It verifies upstream blobs, reuses the pinned packages and applies [anchored edits](experiments/phase80d/adapter.py).
Preserve the upstream Microsoft and GameTechDev MIT notices. Neither optional D: root
was available. No replacement download of the reference collection is needed.

~~~powershell
.\nb.cmd research80d build
.\nb.cmd research80d fusion
.\nb.cmd research80d fusion-ba
.\nb.cmd research80d visible
~~~

These are individual guarded commands for a later safe session. Stop at any failure.
Use Ctrl+C to cancel. The existing supervisor waits 25 seconds before each case,
checks current emergencies and keeps a process watchdog. Do not run the viewer directly.
Other stages are `stock` (80C executable), `screen` / `reverse` (A–D), `probe`
(NPU without consumption), `compare` / `paired` (standalone features), `life`
and optional calibration `fit`. Use `rates` or `rates-ba` for VRS. Raw evidence stays in
`build/phase80d_<UTC>`. Use the printed directory names in place of placeholders.
Each report writes to a new destination. Use the stock reference only for matched
192-frame unsynchronized image comparisons.

~~~powershell
$dir = 'research/experiments/phase80d'
.\.venv\Scripts\python.exe -B "$dir/reduce80d.py" build\<fusion> build\<stock>\1
.\.venv\Scripts\python.exe -B "$dir/reduce80d.py" build\<fusion-ba> build\<stock>\1
.\.venv\Scripts\python.exe -B "$dir/compare80d.py" pairs build\<fusion> build\<fusion-ba> results\<fusion-ba>\paired.json
.\.venv\Scripts\python.exe -B "$dir/compare80d.py" crops build\<stock> build\<fusion> results\<fusion>\crops.png
.\.venv\Scripts\python.exe -B "$dir/fit80d.py" build\<fit>
.\.venv\Scripts\python.exe -B -m unittest discover -s $dir
~~~

## What actually overlaps

[ModelViewer::RenderScene](https://github.com/GameTechDev/VALAR/blob/b863090801b4a2d0e405b6c7ca2c980de610d547/ModelViewer/ModelViewer.cpp)
records work well ahead of the direct queue. The inherited `gfxContext.Finish(true)`
after the scene makes the final CPU selection unusually late. No new inference
wait or presentation queue. A pipelined engine without the host fence may offer
less time. Measured 720p fused hybrid forward pass means below are GPU timestamps
including possible bubbles. Intervals overlap the worker and must not be summed with it.

| Candidate | Earliest access and cost | Useful deadline |
|---|---|---|
| Reverse Z | D32_FLOAT 1280×720, 0.528 ms depth span. Transition DSV to compute SRV. Standalone 8×8 reduction or reuse SSAO group memory before R16_UNORM storage. | SSAO already recorded at wake. Target post or final scaling. |
| Linear depth / geometric edges | SSAO with export 0.546 ms. Shadow 0.567 ms follows. FP16 min, max and max absolute within-quad dx/dy. | Direct GPU can use it for shading. NPU missed opaque selection. |
| Normals and materials | Forward material evaluation, no separate normal or ID image. Additional MRT and packing would cost bandwidth. | Too late for the same opaque pass. |
| Color and camera velocity | R11G11B10_FLOAT and packed R32_UINT after opaque, sky and transparency. Combined color through velocity 2.318 ms. Need HDR-aware features and another handoff. | Temporal resolve 0.606 ms and particles/DoF 0.533 ms follow. GPU spans do not prove CPU slack. |
| History, jitter and exposure | RGBA16F temporal history, camera state and fixed exposure. Would require reprojection, cut, visibility and generation checks. | No unvalidated reuse. Final post (0.471 ms) leaves little before composite (0.245 ms). |

[79B](PHASE_79B.md) residual weights expect color features. [This small head](experiments/phase80d/model.hpp)
uses depth only. A fixed bank of twelve piecewise-linear features and a fitted
1×1 readout predict one local sharpening gain. [Ridge fit](experiments/phase80d/fit80d.py)
used four excluded views on a [separate rail](../results/phase80d_20270101T190645.208765Z/summary.json)
(x −570…−415 versus test −880…−725), actual filter responses, native luma
and no HUD rows. Same scene, limited generalization. GPU and NPU use the same
[frozen weights](experiments/phase80d/gain.json). Five color taps, bilinear gain,
display conversion and native UI blend stay on the GPU.

- [Lane](experiments/phase80d/lane.cpp) reuses [55](PHASE_55_SHARED_MEMORY.md)
  shared D3D12 heap handles and the OpenVINO ZeroContext pattern in Intel NPU
  `remote_tensor_tests/dx12_remote_run.cpp`. Two persistent requests. FP16 NCHW
  [1,4,90,160] → [1,1,90,160], 115,200 B in and 28,800 B out per request,
  8.64 MB/s logical payload at 60 Hz. Physical copies and DRAM traffic unknown.
- UAV barrier, nonblocking list flush, queue signal and event-driven worker.
  Only the worker waits for terminal status and callback before publishing.
  The render thread uses an acquire check for the same frame and generation.
  Otherwise it immediately uses the host. Both terminal ownership and the host
  graphics fence must retire before reuse. Focus and resize advance generation.
  A worker fault ends the private benchmark process rather than freeing live storage.
- The [fused version](experiments/phase80d/Fused80.hlsli) reads the existing
  SSAO depth cache, saving one dispatch and 921,600 explicit depth loads
  (3,686,400 logical bytes) versus standalone extraction. No saving versus
  plain host rendering. The four FP16 feature maps matched bitwise between
  separate and fused paths. No full-frame readback during measured frames.
- [Shadow probe](../results/phase80d_20270101T191013.866535Z/summary.json)
  completed 64 requests with zero consumption by design. [Lifecycle](../results/phase80d_20270101T191805.804738Z/summary.json)
  exercised resize, minimize and focus restoration. 59 positive and 5 explicitly
  discarded events. These are excluded from performance comparisons.

## Measurements

PBR Sponza and hero, fixed camera rail, 4096 shadow, SSAO, temporal resolve,
DoF and bloom. Each performance case excludes 32 warm-up frames and measures
192 frames over six 32-pose traversals. Interval 0 unless marked. CPU times use
QPC and paired GPU clock calibration. All displayed ages below start before admission.
These rates include tearing and are submissions per second, never physical refreshes.

| [Original 80C controls](../results/phase80d_20270101T185330.282342Z/summary.json) | Submissions/s | Mean GPU ms | Positive / measured |
|---|---:|---:|---:|
| Native 1080 |93.22|10.647|192/192|
| Host 900 |119.86|8.260|192/192|
| Host 864 |125.54|7.863|192/192|
| Host 720 |150.72|6.542|0/192|

The first 720 sample had one 13-event warm-up batch. All 192 measured events
remain unknown. Extended the excluded suffix from 48 to 128 frames, with
104 synchronized after the four snapshots. No change to measured Present
arguments or [strict matching](experiments/phase80b/analysis80b.py). Batched
delivery is consistent with truncation, not proof of its cause. Excluding
calibration there were 5,883 positive, 5 discarded and 192 unknown across
6,080 measured calls. All five 192-frame hybrid cases consumed same-frame
results on **960/960 positive events**. No in-window fallback. One subsequent
diagnostic frame (227 in paired) expired and matched stock 720 exactly.

| 720p, forward / reverse | Submissions/s | Mean GPU ms |
|---|---:|---:|
| A instrumented intact |148.32 / 157.23|6.636 / 6.270|
| B split |159.35 / 157.38|6.184 / 6.273|
| C split + pack |154.01 / 151.63|6.397 / 6.504|
| D plus signal |156.05 / 156.70|6.313 / 6.296|
| Separate producer, host |156.10 / 157.46|6.310 / 6.253|
| Same weights on GPU |155.23 / 157.36|6.340 / 6.258|
| E hybrid |129.80 / 156.58|7.628 / 6.341|
| Fitted constant on GPU |156.89 / 163.99|6.285 / 6.004|
| Fused block, host |157.75 / 144.26|6.249 / 6.827|
| Fused, signal only |156.71 / 157.33|6.291 / 6.270|
| Fused, same GPU weights |149.06 / 159.56|6.619 / 6.182|
| Fused hybrid |153.74 / 152.62|6.449 / 6.502|

[Screen](../results/phase80d_20270101T190054.235604Z/summary.json) ·
[reverse](../results/phase80d_20270101T192820.046461Z/summary.json) ·
[handoff pairs](../results/phase80d_20270101T192820.046461Z/paired.json).
B flush median 0.031/0.030 ms. C pack mean 0.143/0.147 ms, D signal and
event registration median 0.010/0.009 ms. D versus A by two-run medians
+2.36%, reverse alone −0.34%. No measured >3% median scheduling loss.
Variability prevents claiming that extra synchronization makes rendering faster.

[Separate](../results/phase80d_20270101T191115.685694Z/summary.json) ·
[paired](../results/phase80d_20270101T191552.339544Z/summary.json) ·
[variation](../results/phase80d_20270101T191552.339544Z/paired.json).
Hybrid GPU time averaged 9.73 ms on the first rail versus 6.55 reversed.
Even the next five rails stayed at 6.99–7.48 versus 6.14–6.62 ms.
Depth, shadow, color, temporal and post spans all increased. Handoff to wake
averaged 0.693 vs 0.264 ms, request to callback 1.444 vs 1.212 ms.
P95 return interval reached 10.57 vs 7.17 ms. All deadlines still passed.
Two orders cannot isolate package power, clocks, scheduling or memory interference.

[Fusion](../results/phase80d_20270101T192152.548139Z/summary.json) ·
[BA](../results/phase80d_20270101T192416.553071Z/summary.json) ·
[paired rails](../results/phase80d_20270101T192416.553071Z/paired.json).
Hybrid versus same-weight GPU changed sign (+3.14%, −4.35%).
The host also varied by 13.49 submissions/s. Its slow reverse run makes the
hybrid median look favorable (+1.44% vs host, −0.73% vs learned GPU).
No repeatable win. Mean hybrid CPU cost 0.98/1.71 ms per frame versus host
0.65/1.06. End working set about 1,336/1,334 MiB versus 1,331/1,326.
One in-window counter sample per hybrid block, busiest process NPU engine
10.82/9.32%, GPU 69.85/62.75%. Too sparse for energy attribution.
Hybrid return jitter 0.32/0.36 ms versus host 0.23/0.48. No extra queued
frame observed. Fused hybrid P95 pre-wait age 7.80/8.14 ms.

| Fused hybrid interval, ms | Forward p50 / p95 / p99 | Reverse p50 / p95 / p99 |
|---|---|---|
| End of SSAO + export to worker |0.230 / 0.632 / 0.657|0.438 / 1.730 / 1.951|
| Worker to scaler decision |4.252 / 4.612 / 4.757|4.248 / 4.836 / 4.951|
| Start call to callback |1.177 / 1.312 / 1.416|1.182 / 1.425 / 1.501|
| Terminal to decision |3.065 / 3.385 / 3.442|3.066 / 3.429 / 3.702|
| Request interval inside scene |1.152 / 1.273 / 1.370|1.159 / 1.380 / 1.462|

Intel AI Boost reported NPU.0. In 377/384 fused requests the interval from
async return to callback was entirely inside the remaining GPU scene span.
278 crossed at least one measured GPU pass boundary with a clock drift margin.
This verifies parallel in-flight work with real NPU output. No cycle-level NPU
timestamps. Wake includes event scheduling. No isolated physical transfer time.

[60 Hz interval 1, maximum latency 1](../results/phase80d_20270101T192632.010418Z/summary.json)
gave 59.99 submissions/s and 192/192 positive events each. Host, fused GPU
and hybrid mean pre-wait ages were 25.81, 25.44 and 26.32 ms. Hybrid
included 9.72 ms admission and its p99 return interval was 18.76 ms versus
18.37 host. A display event does not establish physical input latency.

## Quality and work displaced

![Native, 900 host, 720 host, 720 learned GPU and 720 hybrid](../results/phase80d_20270101T192152.548139Z/crops.png)

Left to right as labeled above. Four excluded positions, RGB8 PSNR, luma SSIM
and two adjacent luma-error changes against native. All 413 saturated title
pixels retained. Fine bellows and leaves still lose contrast. See
[80C asset credits](PHASE_80C.md) for AntiqueCamera and Sponza.

| Path | dB | SSIM | Temporal MAE |
|---|---:|---:|---:|
| Host 900 |30.276|.94999|4.366|
| Host 864 |29.665|.94106|4.738|
| Host 720 |26.914|.89184|6.392|
| Fixed fitted coefficient |26.924|.89140|6.375|
| Learned GPU or hybrid 720 |26.933|.89115|6.361|

GPU and NPU guided samples differed by at most one RGB8 code in the
fused forward block. Independent NumPy FP16 prediction max error 0.000489
or less there. This small PSNR change fails to close the 900p gap. A short
pan cannot bound shimmer in real play.

**Shading deadline failed.** Host 720 direct queue color through velocity
cost about 2.29 ms, SSAO 0.44, temporal 0.60, particles and DoF 0.51,
post 0.46 and composition 0.18. VRS controls only a subset of color.
The CPU had already recorded the shading and DoF decision markers before
every fused neural completion. Submission itself trailed the shading marker
by 1.38/1.44 ms on average. Even the optimistic GPU shadow-end deadline
had 0/384 terminal results ready, late by 0.90/1.30 ms on average.
The CPU post and scaling decisions were reachable. Offloading gain evaluation
left all scene draws and five taps intact. About 1.66M PS invocations remained.
No measurable original GPU work removed.

**VRS path at the first attempt.** Confirmed D3D12 OPTIONS6 Tier 2, 8×8. The
[previous VALAR controls](PHASE67_ADVANCED_RASTER.md#sponza-tier-2) lost
detail with uniform 2×2. Instead use the existing SSAO linear-depth cache
and R8_UINT shading-rate image, require typed stores and apply only during
opaque environment draws. Revert before hero, sky, transparency and UI.
Full-rate map, then 2×2 or 2×1 only when the whole depth range lies beyond
a three-pixel defocus radius and spans <.003 normalized depth. Conditional on
the current DoF lens and high preset. This avoids the NPU deadline entirely.
FP16 replay predicts 6,309–7,672 eligible tiles of 14,400. This estimates
coverage, **not** saved work. Depth cannot guarantee material detail.

[Guard stop](../results/phase80d_20270101T194634.533722Z/summary.json)
occurred during the intact control before any usable events. ACPI zone
98.05 °C, CPU core/package unavailable. Offline summary generation overlapped
part of the launch window, so this failed case cannot serve as a clean baseline.
No automatic retry. Earlier completed cases peaked at 81.05 °C ACPI and
reported insufficient optional telemetry. No thermal cause assigned.

**Original decision, superseded by [80E](PHASE_80E.md).** Keep GPU-only and 80C controls. The next test was the isolated
`rates` screen with no concurrent reduction. Require exact full-rate control,
[65](PHASE65_RASTER_FEASIBILITY.md#quality-and-motion) quality criteria adapted
to the VALAR title, fewer measured invocations and repeatable full-frame savings.
For future neural work only consider replacing an expensive late pass or an
earlier renderer-supplied signal. No prior-frame guess or waiting for inference.

Release build and 231 offline tests passed across the 80C scope plus 22 tests
in [80D](experiments/phase80d/test80d.py). Timing and lifecycle evidence predates
the final shutdown race fix and Tier 2 adapter. Both compiled, pending fresh
hardware validation. Preserve [72](PHASE72_CONTROLLED_VALIDATION.md) and
[79B](PHASE_79B.md) as distinct workloads.
