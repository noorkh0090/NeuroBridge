# Phase 58 — External 720p to 1080p under GPU contention

Run `.\nb.cmd research58` on the Windows test host from the repository root. Requires the project venv, Visual Studio x64, CMake and an interactive desktop. Builds the isolated Release DLL and the existing fixture as a separate executable. The preview briefly covers the desktop. No game is launched. Ctrl+C stops between native calls. The four cases use the existing emergency watchdog with 25 s between cases. Compilation, fitting, frame snapshots and three warm-up frames are outside measured blocks.

## Why revisit the result?

[53](PHASE_53_ARCHITECTURE_REVIEW.md) distinguished displaced work from extra processing. [54](PHASE_54_RENDER_SAVINGS.md) screened out AO and engine-controlled shading is outside the external mission. [55](PHASE_55_SHARED_MEMORY.md) established cross-device visibility. [56](PHASE_56_GPU_RESIDENT_PIPELINE.md) showed overlapping requests can meet a deadline. [57](PHASE_57_NEURAL_WORKLOAD.md) found a 0.835 vs 2.497 ms serial advantage for the GPU with identical weights. That does not answer what happens to another queue trying to render concurrently. An external scaler can only reduce original shading if the user actually lowers the game render resolution. It still adds capture, processing and presentation.

## Measurement contract

* [Native code](experiments/phase58/contention.cpp) runs an independent C++ worker with its own D3D12 direct queue, surfaces, timestamp heap and clock. No feedback from the scaler or shared command lists. Compute uses the Phase 57 moving 64-sample soft shadow. The bandwidth-oriented replay renders the layered scene at 1080p then runs horizontal and vertical five-tap full-frame filtering. These are synthetic pressure proxies. Neither measures isolated DRAM bandwidth or reproduces a particular game.
* Target duty uses the last timestamp duration divided by the target fraction less elapsed wall time, then a high-resolution waitable timer. At 100% there is no deliberate delay. A fence and CPU resubmission still bound delivery. Two standalone 55 ms windows per level measure source throughput. Queue duty is summed GPU timestamp intervals divided by wall span for complete renderer frames only. GPU timestamps can include preemption. This is distinct from the sampled busiest engine counter. No sum of engine percentages.
* The same [12-frame sequence](experiments/phase56/suite56.py) runs twice per block in forward then reverse **method** order, 48 measured frames per cell. A and B render natively without scaling. C–H replay identical 720p content and produce 1080p. The foreground renders independently of the background worker. It does not consume that worker's frames. Compare interference at unlocked throughput cautiously because faster methods issue more work per second. Only the separate 60 Hz probes offer matched demand.
* Q1 retires immediately. Q2 keeps two source textures, separate shared heaps, requests and callbacks. A second producer overlaps the oldest inference, then retirement waits in ID order before recycling. The final surface is serialized. This can raise throughput and also increase age. A request is never applied to another frame. The 60 Hz probe skips expired ticks and uses Q1 with absolute deadlines. A missed completion counts against the fixed denominator, with no fallback credit. No live adaptive policy is enabled. An external controller could skip inference and use Sharp for the **current** frame if predicted readiness exceeds the next deadline. Only test that if the incremental quality justifies it.
* The external prototype takes only the owned child HWND and PID. WGC uses two surfaces, drains the newer available frame and rejects size or format changes. A same-adapter D3D11 copy writes a D3D12 shared BGRA render-target texture, then a D3D11 fence confirms ownership. D3D12 reads it for FP16 luma packing and again for composition after explicit NPU completion. Phase 55 shared heaps carry the four input and nine output planes. The final RGBA texture copies to a flip swap chain before Present. GPU copies and host waits remain. No CPU image round trip in the measured loop. First and last outputs alone are read back for marker checks. Preview and capture are separate windows. No inference about physical zero-copy, input-to-photon latency or displayed FPS.

Offline checks passed, 21 across the five suites:

```powershell
foreach ($n in 58,57,56,55,54) {
    $file = if ($n -eq 54) { 'test_suite.py' } else { "test_suite$n.py" }
    .venv\Scripts\python.exe -B "research/experiments/phase$n/$file"
}
```

## Results on the Core Ultra 5 125H

[Raw capture, telemetry, renderer and reconstruction traces](../results/phase58_20261220T180047.640306Z/report.json) · [comparison](../results/phase58_20261220T180047.640306Z/comparison.json). Windows, MSVC 19.52, OpenVINO 2026.5.1, NPU.0. All times below in ms. No game, injected code, external engine data or production runtime changes.

Mean foreground wall time including replay render, from start through confirmed completion. Averages across both orders. Duty is measured on the independent queue **alone**. The 90 and 100 targets nearly coincide because of submission overhead. Combined busiest process GPU engine samples peaked at 95.76% compute and 94.75% memory, NPU at 26.26% and 24.76%. These are sweep samples, not per-mode occupancy. There was no calibrated standalone 90% load. Idle means no added worker.

| Worker / target | Duty % | A 1080 | B 720 | C Linear | D Sharp | E GPU fit | F NPU Q1 | G NPU Q2 | H Game Q1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Idle | – | .897 | .551 | .736 | .774 | .994 | 3.321 | 3.054 | 2.551 |
| Compute 25 | 23.4 | .958 | .694 | .861 | .872 | 1.140 | 3.644 | 3.272 | 2.776 |
| 50 | 44.3 | 1.256 | .733 | .983 | .998 | 1.384 | 2.529 | 3.464 | 2.622 |
| 75 | 59.2 | 1.359 | 1.172 | 1.290 | 1.269 | 1.419 | 2.869 | 4.882 | 2.734 |
| 90 | 73.5 | 1.374 | 1.094 | 1.264 | 1.248 | 1.407 | 3.414 | 4.766 | 3.302 |
| Max | 74.6 | 1.340 | 1.072 | 1.293 | 1.334 | 1.459 | 3.475 | 4.770 | 3.263 |
| Memory 25 | 23.3 | 1.030 | .605 | .947 | .803 | .984 | 3.083 | 3.116 | 2.691 |
| 50 | 40.4 | 1.208 | .683 | 1.110 | 1.088 | 1.403 | 3.777 | 4.037 | 2.965 |
| 75 | 59.1 | 1.260 | .967 | 1.143 | 1.187 | 1.350 | 2.594 | 4.501 | 2.598 |
| 90 | 72.0 | 1.260 | 1.003 | 1.249 | 1.246 | 1.378 | 3.343 | 4.626 | 3.367 |
| Max | 74.1 | 1.283 | 1.005 | 1.185 | 1.157 | 1.345 | 3.358 | 4.608 | 3.315 |

At maximum compute, E/F/G/H delivered 679/286/409/305 completed replays/s. Their wall p50/p95/p99 (mean of two block quantiles) were 1.429/1.670/1.846, 3.360/4.095/4.386, 4.823/5.159/5.423 and 3.203/3.502/3.795. GPU intervals including rendering were .546/.601/.646/.587. F/G/H request times were 1.360/1.428/1.329. At maximum memory, E/F/G/H delivered 733/300/425/301 per second and GPU intervals .574/.623/.682/.614. No unpaced frame took over 16.67 ms. Q2 improved neural throughput over Q1 while adding age under high pressure. No equal-weight crossover in mean latency or throughput.

### Does the other renderer benefit?

At max compute it ran alone at 1096 frames/s (.680 GPU mean), at max memory 1281 (.578). With unlimited foreground work, compute fell to 677 with E and 894 with F. This comparison is confounded by different foreground rates. Inspect the fixed-demand probes instead. Each E/F/H method met **24/24** scheduled deadlines at each of idle, maximum compute and maximum memory. Across the first 11 periods of each 12-tick replay:

| Independent renderer | E GPU, two orders | F NPU, two orders | H hybrid, two orders |
|---|---|---|---|
| Compute frames/s | 961, 1043 | 1067, 1067 | 1059, 1088 |
| Memory frames/s | 1252, 1156 | 1134, 1236 | 1246, 1239 |

The compute signal (+6.4% F vs E on average) deserves scrutiny. The memory result reversed with order. These short samples cannot establish a repeatable rendering benefit. GPU timestamp cost did not shrink. Queue spacing while waiting for the NPU could explain part of the result. No physical display or game FPS follows from these rates.

### Quality

H uses the same FP16 graph and 144 learned head parameters. It fits eight seeded point-sampled scenes of slanted vector shapes at two grids against a Sharp base, rather than area-reduced photos against bilinear. CPU fitting uses OpenCV interpolated sampling. A fused shader adds the luma residual to Sharp RGB, capped at ±.04 instead of ±.125. No chroma inference, no image above 1080p. These changes are evaluated together. The held-out 12 frames include unrelated moving geometry, foliage, HUD and disocclusion. A single point sample cannot resolve subpixel visibility. No temporal history is supplied.

| Mean | PSNR dB | SSIM | Temporal MAE | Gradient error | HUD MAE | RGB MAE |
|---|---:|---:|---:|---:|---:|---:|
| Linear | 29.56 | .9518 | 1.67 | 12.65 | 25.11 | 2.38 |
| Sharp | **29.65** | **.9530** | **1.63** | **12.30** | **23.71** | **2.27** |
| Photo direct | 28.93 | .9401 | 2.20 | 15.91 | 28.48 | 3.02 |
| Game hybrid | 29.61 | .9528 | 1.66 | 12.40 | 26.05 | 2.36 |

See [Phase 57](PHASE_57_NEURAL_WORKLOAD.md) for luma metrics. HUD covers the top-left 420×72. The old/shared Q1 and Q2 outputs matched byte for byte. Direct differed by at most one code. On [foliage](../results/phase58_20261220T180047.640306Z/3_native1080.png), [photo fit](../results/phase58_20261220T180047.640306Z/3_shared1.png), [hybrid](../results/phase58_20261220T180047.640306Z/3_hybrid.png) and [Sharp](../results/phase58_20261220T180047.640306Z/3_sharp.png) had 9.81%, 2.95% and 2.10% of grayscale pixels beyond the native 3×3 local range by more than three codes (OpenCV grayscale PNG decode, dilation/erosion). This flags potential ringing and misalignment together. The new fit reduces photo-model errors but does not beat Sharp. Reject the extra neural work for these scenes.

### External smoke test and limits

64 frames, discard first three and final verification frame. Marker and complement decoded as 9 then 89. This validates changing output, not every frame's identity. 60 measured dequeue-to-Present returns averaged **7.615**, p50 **6.719**, p95 **14.827**, p99 **31.532**. Copy submission .225, D3D11 wait .523, pack GPU .121, request 3.073, composition GPU .372, swap copy GPU .200, Present host .433. Boundaries overlap host waits. Capture before dequeue and physical display remain unknown. Capture and submission intervals gave **47.93 and 48.93/s** respectively over their own spans. Submission interval p95 was **33.45**. 58/60 were timely after dequeue, but the 60 Hz source was not serviced at 95% of its requested rate. The strongest observed external limitation is uneven frame delivery plus request and synchronization tails. This single unloaded fixture run cannot attribute the gaps to WGC alone. No external pressure comparison yet.

Process CPU times include the worker and are too coarsely quantized for precise per-frame attribution. ACPI-only samples peaked at 75.05 C, no core-temperature claim. PDH package samples covered multiple methods, with insufficient telemetry coverage for per-frame energy. No reliable power advantage established.

Raw columns (monotonic ms or durations): renderer start/end/GPU, block start/render GPU/pack or scaler GPU/fence wait/submit/callback/composition GPU/end. Non-neural submit/callback fields are unused. Paced rows prepend sequence ID and target. External rows contain dequeue/copy issued/pack GPU/copy confirmed/submit/callback/composition GPU/swap copy GPU/pre-Present/return. Summary arrays use mean, median, p95, p99.

Development failures excluded from comparisons: an uncleared stop flag disabled subsequent load levels in the first campaign. The corrected worker resets it and the runner checks actual overlap. D3D11 opening a shared texture without render-target capability failed with 0x80070057. Closing WGC before revoking its event caused a native abort during teardown. Revocation now precedes closure. The final Release campaign completed with no fixture left running.

**Phase 59 recommendation:** keep external independence. Measure native bypass, WGC drain only, GPU-only Sharp and identical-weight GPU/NPU on the same paced moving window with an independent loaded renderer. Record every source paint ID and interval, missed paints, copy fences, NPU callback, output deadlines and Present. Use longer alternating pairs to test the compute signal. Reject if native pacing or quality regresses. Do not proceed to live games on this evidence.
