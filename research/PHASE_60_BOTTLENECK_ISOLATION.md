# Phase 60 — External rendering and bottleneck isolation

## Reproduction

Run `.\nb.cmd research60` from the repository root with the existing Windows venv, interactive desktop, MSVC x64 and SDK. It builds Release, launches only the owned source and preview, and runs bounded sweeps with 25 seconds between cases and the existing emergency watchdog. Ctrl+C stops between native calls. The matrix ran via the launcher. The follow-up was run separately after the matrix informed its design. The launcher now sequences both. See [source](experiments/phase60/source.cpp), [measurement harness](experiments/phase60/suite60.py), [paired analysis](experiments/phase60/compare60.py) and [results](../results/phase60_20261221T045521.774964Z/).

The independent D3D11 process uses a three-buffer flip-discard chain. It replays layered procedural geometry, windows, masonry, moving branches, railings, moving occluders, a small bitmap HUD, rapid cuts and a 16-tap depth-based shading pass. A 15-frame scene cycle steps through four views. A shader writes the 16-bit source ID and complement after shading. No game, plugin or engine surface is involved. The source exports its timing log **after** capture. The only runtime inputs to the scaler are the owned HWND, PID for selection verification and captured pixels. Geometry, depth and textures stay private. GPU timestamps bracket source shading, marker and final copy. They can include queue scheduling gaps and do not count scanout. A separate full-speed [Phase 58](PHASE_58_EXTERNAL_GPU_CONTENTION.md) shadow queue supplies compute pressure in the loaded condition. It is a competing renderer, not an increase to measured source scene complexity.

**Design.** Two opposite orders per condition, 2.4 seconds measured per block after 250 ms settling, with 100 ms drain. Cases use 60 Hz, loaded 60 Hz, 30 Hz and 45 Hz. Source creation, shader compilation and NPU setup excluded. The timer skips missed releases. Fixed 4 ms WGC minimum interval and three output buffers from [Phase 59](PHASE_59_FRAME_DELIVERY.md). Source FPS counts in-window source Present returns. Unique delivery counts distinct source IDs from that cohort reaching a successful preview submission through drain. It is not a physical display count. Even C reads a diagnostic 1,536-byte ID strip with a copy fence per observation, mapped in bulk after measurement. No full image readback during measurement. All capture modes retain the same tracing tax.

* A and B render at 1920×1080 and 1280×720 without capture. B is the source baseline for C–M.
* C drains WGC. D adds the full BGRA shared-texture copy. E adds the luma pack into a preallocated NPU-compatible allocation without inference.
* K adds GPU Sharp to D without preview. F adds swap copy and nonblocking presentation to K. Sharp and both neural methods reconstruct directly at 1920×1080.
* G runs the same fractional NPU model on prebound independent FP16 tensors, changing a sample each tick. No WGC or explicit shared handoff. Runtime-internal copies cannot be excluded.
* H adds to E a 1×1 4→9 projection, the same output size and GPU residual consumption as L, without presentation. 8.29M nominal MACs. This is a lower-compute **chain**, not a bare bandwidth measurement or an image-quality candidate.
* L uses the [Phase 57](PHASE_57_NEURAL_WORKLOAD.md) full fractional head without preview. I adds preview. J uses the retained game-oriented hybrid. Q1, explicit NPU.0, LATENCY hint, packed FP16 1×4×360×640 in and 1×9×360×640 out. [Phase 55](PHASE_55_SHARED_MEMORY.md) shared heaps and [Phase 56](PHASE_56_GPU_RESIDENT_PIPELINE.md) completion rules. 5,990,400 logical shared bytes per request, distinct from measured DRAM transactions. Two shared-access boundaries, no physical zero-copy claim.


## Source performance and interference

[Paired summary](../results/phase60_20261221T045521.774964Z/matrix_comparison.json) and [per-block summary](../results/phase60_20261221T045521.774964Z/matrix.json). MSVC 19.52, OpenVINO 2026.5.1, Intel GPU, NPU.0. 96 completed blocks. Entries below give source GPU timestamp means for the two orders independently in ms. Source rates are combined returns/s. Worker rate is separate independent shadow frames/s. CPU is mean parent process CPU ms per unloaded block including warm-up, drain and monitoring, excluding source process. Coarse CPU accounting is unsuitable for attributing single waits.

| Path | 60 Hz GPU times | Rate | Loaded GPU times | Rate | Worker/s | CPU ms |
|---|---|---:|---|---:|---:|---:|
| A 1080p | .912 / .785 | 59.79 | .907 / .878 | 59.17 | 993 | 16 |
| B 720p | .533 / .404 | 59.79 | .643 / .431 | 59.58 | 965 | 39 |
| C WGC | .437 / .424 | 59.79 | .486 / 7.188 | 59.79 | 864 | 141 |
| D transfer | .875 / .564 | 60 | .457 / 4.643 | 59.79 | 1019 | 133 |
| E pack | .478 / .846 | 60 | .492 / 2.333 | 59.17 | 951 | 180 |
| F Sharp | .387 / .499 | 60 | .550 / .429 | 60 | 983 | 219 |
| G independent NPU | .464 / .388 | 60 | .500 / .556 | 59.58 | 981 | 180 |
| H minimal shared | .607 / .525 | 60 | .564 / 3.143 | 60 | 881 | 328 |
| I learned | .525 / .525 | 60 | .628 / .489 | 60 | 946 | 289 |
| J hybrid | .606 / .527 | 60 | .487 / .450 | 60 | 880 | 297 |
| K Sharp offscreen | .465 / .574 | 60 | .418 / .492 | 59.79 | 988 | 195 |
| L learned offscreen | .561 / .540 | 60 | .512 / .505 | 60 | 956 | 234 |

* **Capture.** No resolved unloaded source slowdown B→C (.469 to .430 ms pooled). Under pressure the second C block spiked to 7.188 ms, with pooled p95 14.529 ms, while the first was .486 ms. Unique captured paints fell from 274/287 to 247/287. This is substantial variability, not a fixed 3.31 ms tax. D and H also had order-sensitive stalls. The C marker-only copy including CPU fence wait averaged .517 ms unloaded. Full D averaged .725 ms (+.208). Under pressure C and D averaged .794 and .756 ms, so no stable incremental copy estimate.
* **Compute alone.** B and G each returned 286 frames under pressure. Pooled renderer GPU times .536 and .528 ms, independent request 3.802 ms (3.547 unloaded). No repeatable source penalty isolated from NPU compute alone. Small differences do not establish spare capacity.
* **Shared path.** E took 1.431 ms through pack and fence. H took 5.131 ms through projection and GPU reconstruction (+3.70). L took 5.750 ms (+.619 vs H). The H request alone cost 2.502 ms vs 2.915 for L. A nominally small projection still incurs most of the request latency. This includes dispatch, execution, synchronization and callback. No exact partition into memory traffic and compute is possible. The graph and access pattern differ from G.
* **Presentation.** On Sharp the final copy took .208 GPU ms and Present .350 host ms. K to F increased the average dequeue-to-endpoint time by .758 ms. L to I increased it by .396 ms (.202 GPU copy, .349 host Present). Other stages varied too. A visible output changes compositor scheduling and occlusion of the source, so these are whole-block contrasts. Source Present in loaded B averaged 15.87 ms versus .24 ms in F. Source GPU timing and unique delivery reveal costs hidden by the rate cap.
* **Contention limits.** Loaded 60 Hz observed up to 88.81% busiest GPU engine and 18.38% busiest NPU engine in the harness process only. These do not include the child GPU counters. First sweep engine counters unavailable. Package samples for loaded J averaged 39.5 and 35.2 W by order, B 35.5 and 33.3 W. Only a few PDH samples per block, no aligned energy integral. No reliable GPU clock, CPU scheduling trace or DRAM counters. No causal attribution to bandwidth, driver throttling, clocks or power sharing. Worker throughput varied even in bypass. Neither pipeline demonstrated an advantage over native gaming.

## Delivery

Mean / p95 in ms from consumer dequeue to successful preview Present return, then mean from **source Present entry** through that return. All latency distributions pool observations, not percentiles. Duplicates are counted separately from unique IDs. A cohort can include one extra return on a window edge.

| Rate | Sharp F | Learned I | Hybrid J |
|---|---|---|---|
| 30 | 144/144 · 2.25 / 2.77 · 19.05 | 144/144 · 7.15 / 8.16 · 17.29 | 144/144 · 7.01 / 7.87 · 13.67 |
| 45 | 217/217 · 2.30 / 2.75 · 14.95 | 215/216 · 6.63 / 7.77 · 19.43 | 216/216 · 6.63 / 7.70 · 20.58 |
| 60 | 287/288 · 2.30 / 3.02 · 14.30 | 284/288 · 6.15 / 7.35 · 11.98 | 286/288 · 6.43 / 8.02 · 15.74 |
| Loaded 60 | 276/288 · 2.23 / 2.76 · 17.55 | 288/288 · 6.33 / 7.70 · 23.54 | 283/288 · 6.58 / 7.84 · 13.51 |

Best individual dequeue latency was 1.245 ms on Sharp. A practical mean floor observed here is about 2.2 ms **after dequeue**. The source-to-callback leg was larger and phase-sensitive (loaded F/I/J means 15.30/17.19/6.91 ms). No application inbox growth beyond one observed item. At unloaded 60 Hz J took .714 ms for copy and wait, .130 GPU pack, 3.064 request, 1.384 retirement-to-ready including .307 GPU reconstruction and .202 swap copy, then .391 host Present. Intervals overlap. I delivered all loaded IDs but had the largest mean source age. Favor neither on count alone.

DXGI GetFrameStatistics was sampled on the source. Nonzero present IDs and refresh counters were observed, but counts sometimes froze, repeated or returned zero. In one unloaded F block the last sampled source PresentCount was only 7 near 170 submitted frames. No validated per-ID preview scanout or physical latency. Frame callbacks sometimes precede source Present return. Legacy paint-to-event fields in per-block JSON are signed offsets, not latencies. Use the paired report's source-submit metrics.

## Optimization, stop and decision

M replaces J's CPU event wait on the D3D11 copy with a shared D3D11 fence and D3D12 queue Wait before pack. Retain the WGC frame through the pack fence and check producer completion. Keep the mandatory producer-to-NPU and inference-to-consumer waits. No new pass, image format or model change. A final retained-image replay compares the exact output outside the measurement window. Copy completion cannot be timed independently in M.

**Blocked.** The matrix completed with maximum observed ACPI 91.05 C. A separate follow-up completed its first J block, then stopped during M at ACPI 95.05 C. HWiNFO unavailable. This is a zone reading, not a measured CPU core temperature. No retry. No completed candidate, no confirmed replay equality or speedup. The interrupted source log survives, incomplete WGC rows unavailable. See [stop trace](../results/phase60_20261221T045521.774964Z/fence.json.gz). Do not promote M.

**Not ready for a game.** Lowering the source resolution saved only about .38 GPU ms in this lightweight replay. Sharp already spends .216 GPU ms on reconstruction plus .208 on the swap copy. J also requires pack, a larger GPU resolve and a separate NPU request. Phase 59 found weaker image quality than Sharp. There is no support for adding this dense head by default. No new reference quality score was measured here.

First aim to reduce source-to-capture phase delay and measure reliable compositor timing with Sharp. A future neural candidate would need a real rendering saving at matched quality or a clearly visible quality gain within deadline. Test a compact **current-frame** learned filter selector, e.g. a 160×90 map of four FP16 kernel weights (115,200 output bytes vs 4,147,200). Extract compact local edge features on GPU and fuse bounded interpolation with reconstruction. Require an identical GPU-only control, preserved HUD/temporal quality, lower total GPU work and matched renderer tails. The H result warns that shrinking MACs alone will not suffice. This is a hypothesis only.

## Trace and checks

[Raw matrix](../results/phase60_20261221T045521.774964Z/matrix.json.gz) and stop trace are gzip JSON. Source rows give due, start, Present entry/return, GPU ms (−1 unavailable), last present count, DXGI status, present count, refresh count and sync QPC ticks. One-based row number is the ID. Scaling rows use the Phase 59 layout. Zero fields for absent stages are placeholders. G records submit, callback and terminal wait return. Summary arrays are mean, median, p95, p99. Only complete measurements enter paired comparisons.

Both 59 and 60 Release libraries and the new renderer built. 38 offline tests passed. Recompute from saved results without hardware:

```powershell
.venv\Scripts\python.exe -B research/experiments/phase60/compare60.py results/phase60_20261221T045521.774964Z
foreach ($n in 60,59,58,57,56,55,54) {
    $file = if ($n -eq 54) { 'test_suite.py' } else { "test_suite$n.py" }
    .venv\Scripts\python.exe -B "research/experiments/phase$n/$file"
}
```
