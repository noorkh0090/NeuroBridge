# Phase 77 — External presentation cost and game trial preparation

**Keep native as the default.** On the owned distributed-light scene, rendering
at 720p and reconstructing at 1080p yielded more distinct OS display events than
native 1080p. At the same 720p input the external path was slower and older.
No game, neural inference or production mode change was involved.

## Matched endpoint comparison

[Confirmation](../results/phase77_20261228T164544.095066Z/comparison.json) ·
[raw QPC, GPU timestamps, fence watermarks and PresentMon events](../results/phase77_20261228T164544.095066Z/raw.json.gz)
· [latency definitions](LATENCY_BOUNDARIES.md)

Windows 11, integrated Arc, 1080p60. Original source flip queue, Present(0,0),
same deterministic per-frame camera sequence and 25-sample shader at both sizes.
The number of scene steps per second depends on throughput. Native is a visible
window at the specified client size. All four visibility samples per native
block hit its HWND at (500,300). This spot check cannot prove every pixel was
unobscured. Sharp uses four WGC surfaces, two GPU-dependent flights and three
preview buffers. One second settling, three measured seconds, 400 ms tail,
deferred observer drain. Two reversed orders per rate across four guarded groups,
25 seconds before each group. Free and S97 were compared in separate groups.

Equal-weight block averages, including averages of block quantiles. FPS columns
count source returns or distinct successful preview submissions in their own
windows. Positive/s follows distinct IDs originating in the source-return
window through drain, divided by three seconds. OS event age starts **before**
source pacing. Jitter is the standard deviation of successive positive event
intervals. All times in ms. A dash indicates an inapplicable measurement.

| Source and output | Source/s | Preview/s | Positive/s | Positive IDs/source | Age mean / p50 / p95 / p99 | Jitter |
|---|---:|---:|---:|---:|---|---:|
| Native 1080 |20.00|—|20.00|120/120|202.37 / 199.59 / 224.59 / 224.93|7.08|
| Native 720 |44.17|—|44.17|265/265|42.08 / 41.19 / 54.02 / 59.68|8.00|
| Sharp 720 → 1080 |43.17|42.50|35.50|213/259|159.46 / 160.51 / 177.72 / 179.98|11.04|
| Native 720 S97 |42.00|—|42.00|252/252|55.75 / 55.42 / 66.03 / 70.93|8.28|
| Sharp 720 → 1080 S97 |42.17|41.83|35.83|215/253|100.19 / 97.30 / 140.59 / 143.06|12.19|

Matched 1,144/1,144 endpoint calls by unique API entry bracket, duration and
chain. Count only positive UNTIL_DISPLAYED on the first confirmed event per
marker. Free Sharp had four unused source IDs and 42 submitted IDs without
positive timing. S97 had one unused and 37 without positive timing. Three
superseded dequeues and one busy Present in free, one superseded and no busy
Present in S97. No repeats in submission windows. No physical scanout or input
measurement. The source and preview cohorts need not have identical boundaries.

**Increment over native 720** was +120.20 and +114.56 ms free (mean +117.38)
and +33.43 and +55.46 ms S97 (mean +44.45). These are differences of paired
conditional means across runs, including queue and composition changes.
Selection bias remains because missing IDs have no age. Free Sharp cost 1.00
source return/s on average. At S97 the +0.17/s difference is within one frame
per block. Limiting Sharp cut mean age but cost 1.00 source return/s versus free
Sharp. It also raised native 720 age. No universal 97% recommendation.

**Different resolution decision.** Free Sharp yielded 35.5 versus 20 positive
IDs/s for native 1080, with higher jitter and less source detail. Native 1080
varied from 18.67 to 21.33/s. This is a rendering-resolution trade, not a
quality-matched win. All 32 measured Sharp blocks across completed stages
passed last-frame byte equality against blocking GPU replay and marker checks.
This checks scheduling correctness. It cannot establish equivalence to native
1080. [Phase 62 held-out images](PHASE_62_NEURAL_MODELS.md) also show substantial
scene dependence. No independent final DXGI stretch pixel capture was made.

## Attribution

| Arm | Source GPU | Present call | Outstanding | Return → render estimate | Return → WGC | Retirement wait | Preview return → positive event |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native 1080 |50.81|50.00|3.00|142.92|—|—|—|
| Native 720 |22.50|22.19|1.00|11.05|—|—|—|
| Sharp |22.73|22.73|3.00|69.47|92.73|12.54|43.94|
| Native 720 S97 |22.05|0.78|1.19|22.90|—|—|—|
| Sharp S97 |22.45|0.23|1.51|26.48|43.75|6.93|32.95|

Source D3D11 query duration includes draw and copy. PM render estimates use
matched source calls only, **235/259** free and **252/253** capped on Sharp.
The linked completion-to-callback observations averaged 22.98 and 17.30 ms,
respectively. One source stream contained two chains outside the strict join.
These partial estimates are diagnostic. Independent pre-Present fence samples
bound mean free Sharp completion roughly 46.49–69.75 ms after return. Native
720 had one outstanding signal here, whereas [Phase 76](PHASE76_UPSTREAM_PACING.md)
also saw three natively. The queue state varies. This evidence cannot assign
the change solely to WGC, compositor policy, the driver, clocks or bandwidth.

Free / S97 mean accepted GPU copy was 0.146 / 0.138, Sharp dispatch
0.224 / 0.205, output copy 0.220 / 0.207. Callback to dequeue was 0.358 /
0.087. Preview Present calls took 0.214 / 0.193. Retirement can overlap
capture and earlier GPU work. Dependency enqueue is a host timestamp.
Do not add these intervals. Marker and observer overhead remain in both
instrumented external arms. The old **6.22 ms** was dequeue through successful
Present return on a GDI Hybrid workload. Replaying the archive reproduces it.
The same boundary here measured **0.735 / 0.671 ms**. Dequeue through positive
display event was **44.67 / 33.61 ms**. Different workloads and asynchronous
completion prevent any historical speedup or regression claim.

| Arm | System CPU % | Harness / source WS MB | Available GB | PDH package W |
|---|---:|---:|---:|---:|
| Native 1080 |7.74|107 / 95|4.51|37.84|
| Native 720 |6.87|107 / 85|4.49|36.82|
| Sharp |5.44|231 / 86|4.40|36.15|
| Native 720 S97 |4.04|133 / 84|4.61|32.83|
| Sharp S97 |9.57|232 / 85|4.47|36.51|

Sparse system samples, decimal units. No isolation of background load, memory
bandwidth or reliable energy attribution. Confirmation had 72 valid monitored
samples, maximum ACPI zone 82.05 °C. HWiNFO SM2 unavailable, diagnostic coverage
insufficient for CPU temperature, throttle-free or energy claims. Emergency
monitoring remained active. No earlier holds were used as gates.

## Isolation screens and limitations

- [Initial cost attempt](../results/phase77_20261228T095407.888957Z/comparison.json)
  stopped at capture-only CreateForWindow, HRESULT 0x80070057. Cause unresolved.
  No automatic retry. [Phase 76 calibration](../results/phase76_20261228T093020.546666Z/comparison.json)
  previously measured 42.5/44 versus native 46/46 source returns/s with marked
  capture. No fresh capture-only incremental display age is available.
- [Early paced run](../results/phase77_20261228T095547.267008Z/comparison.json)
  and morning screens had empty PM streams. The later launcher check produced
  events, motivating the independent longer confirmation above. No merging.
- [Free DXGI screen](../results/phase77_20261228T095948.834849Z/comparison.json)
  and [paced screen](../results/phase77_20261228T100403.342834Z/comparison.json)
  use four alternating 2 s blocks per arm. Map [flip statistics](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-flip-model)
  by PresentCount to recorded IDs. Use [SyncQPCTime](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_frame_statistics)
  only for matching refresh counts, valid ordering and distinct IDs. Each poll
  observes only a latest update. Unobserved IDs are unknown. In confirmation,
  native 720 sampled 33.33/s versus 44.17/s via PM. Do not mix the two endpoints.

| DXGI screen | Source/s | Preview/s | Sampled/s | Coverage | Sampled age mean / p50 / p95 / p99 |
|---|---:|---:|---:|---:|---|
| Native 1080 |20.88|—|20.88|100%|189.70 / 185.49 / 203.28 / 203.80|
| Native 720 |46.13|—|33.50|72.6%|39.95 / 37.99 / 50.81 / 53.12|
| Stretch |42.13|42.13|26.63|63.2%|137.15 / 135.55 / 158.32 / 162.32|
| Sharp |42.38|42.63|27.50|64.9%|136.78 / 134.29 / 157.57 / 160.27|
| Native 720 S97 |41.88|—|36.75|87.7%|54.69 / 54.69 / 64.85 / 71.18|
| Sharp S97 |41.75|41.63|31.50|75.4%|94.47 / 92.25 / 120.03 / 126.77|

**Optimization decision.** Implemented the minimal two-flight stretch control
using the shared cropped BGRA texture and a 720p back buffer stretched by DXGI.
It removes Sharp and the full-sized output copy, retaining a 720p copy.
It incurred +97.20 ms sampled age over native 720 versus +96.83 for Sharp.
No evidence justifies promoting it or another shader rewrite. The large costs
lie around queueing and presentation. Prior preview waiting and external pacing
also failed to reliably remove upstream backlog. Preserve B and rollback by
selecting Native. Neither the high measured age nor GPU queue residency proves
idle time available for extra neural work.

## Changing load

[Four alternating rounds](../results/phase77_20261228T100714.993602Z/comparison.json)
· [raw](../results/phase77_20261228T100714.993602Z/raw.json.gz). Sharp throughout.
After warm-up a renderer message switches geometry from 4 samples (600 ms)
to 25 (1,400 ms) and back to 4 (600 ms), then returns to 25. The 2.7 s
measurement includes message delivery and edges. Segment diagnostics use the
actual draw tag. The timer skips expired periods. The fixed reference is the
archived 43.25/s calibration. S97 uses 41.952/s. At each eighth frame adaptive
checks a six-frame-old GPU query without flushing and the latest fence count.
It targets 97% of inverse duration within 20–60 Hz, reducing when at least two
are outstanding with 1.2 Hz margin and increasing by at most 8 Hz when shallow
with 3 Hz margin. All waiting included. No game process control.

| Policy | Source/s | Preview/s | Sampled DXGI/s | Coverage | Sample age mean / p95 / p99 | Unused IDs/block | Heavy outstanding |
|---|---:|---:|---:|---:|---|---:|---:|
| Free |122.69|49.72|40.28|32.8%|75.68 / 148.39 / 155.39|196.75|3.00|
| Fixed |43.52|42.50|35.00|80.4%|80.26 / 126.52 / 134.89|3.75|2.39|
| S97 |41.85|41.39|34.44|82.3%|69.15 / 101.12 / 109.86|2.25|1.71|
| Adaptive |45.46|44.63|38.33|84.3%|73.31 / 130.95 / 142.62|1.00|2.16|

The light segments cost about 4 ms of GPU time versus 23.2–23.3 heavy.
Frame-weighting favors free running during cheap work. Fixed, S97 and adaptive
reduced overall source returns by about 65%, 66% and 63% respectively. Adaptive
entered heavy at ≥55 Hz and reached three outstanding frames in every round.
It changed cap 2–3 times during heavy. Four successive returns with ≤1 pending
took 747–1,044 ms in three rounds and never occurred in the fourth. After
load fell, four shallow returns took 76–103 ms and reaching 55 Hz took
414–493 ms. S97 had better tails. **Reject autonomous adaptation** for now.
The fence is a useful retrospective queue indicator but unavailable in arbitrary
games. Test a user-selected sustainable in-game cap against uncapped on each
route. A generic preview limiter cannot enforce source pacing.

## Neural decision

Among the 255 free and 252 capped successful source-cohort submissions in
confirmation, none reached dequeue within 16.67 ms of draw start. Only 0 and
63 respectively reached it within 33.33 ms (source column 1 to preview column
1 matched by marker). Even this diagnostic excludes pacing. True usable time
before the next latch is unknown. The 720p BGRA input is 3,686,400 logical
bytes and the 1080p RGBA output 8,294,400. The GPU input and output copies
each measured below 0.23 ms on average. Those costs cannot be assigned to a
neural transfer. [Shared buffers](PHASE_55_SHARED_MEMORY.md) showed mixed results
at small sizes. No physical traffic or bandwidth headroom measurement.

| External proposal | Work potentially removed and inputs | Synchronization and risk | Cheapest decision |
|---|---|---|---|
| Same-frame compact reconstruction | GPU packs 160×90 features, NPU writes filter weights, 115,200 bytes each way. Replaces a learned GPU head only. | Two shared resources per slot, fence then callback then same-ID selection. Sharp still needs reconstruction. [Phase 61](PHASE_61_COMPACT_GUIDANCE.md) NPU cost 2.33 ms over equivalent GPU. | Reject against Sharp unless new held-out quality clearly justifies the expense. |
| Dense neural replacement | Captured luminance in, 4,147,200 bytes out. Could replace a costly GPU neural pass where one is actually required. | Retain textures until both queues finish. Misses waste shared bandwidth. No matching expensive pass in today's base. | Compare equivalent GPU and NPU reconstructions under replay before any live integration. |
| Sparse scene-level mode advice | Occasional low-resolution edge and motion summaries, tiny mode decision. Could skip processing in visually insensitive intervals. | Independent bounded lane. Expire advice on cut or focus loss. Never hold the current frame or reuse another image. Risk of visible toggles and extra work. | First score a cheap GPU rule and offline perfect selection against Sharp. Reject if even ideal selection cannot improve display tails or energy at matched quality. |

**Next** measure the native/Sharp crossover manually. If no user-visible
gain, retain native. Of the neural options only sparse advisory processing
merits further screening, conditional on measurable removable work beyond
today's cheap shader. No model work yet. Any future lane needs independent
retained inputs, finite capacity and unconditional current-frame GPU progress.
[Phase 72](PHASE72_CONTROLLED_VALIDATION.md) depth remains paused.

## Manual trial

1. Open Silksong yourself, then later Elden Ring if capture is permitted.
   Use windowed or capturable borderless, the same repeatable route, 1080p60
   desktop and unchanged quality settings. Avoid recording or other playback.
2. From the repository root run **`.\nb.cmd gaming`**. R refreshes. Choose the
   game by number. Try 1 Native at 1080p, then 1 Native with a 1280×720 client,
   then 3 Sharp at 720p. 2 DXGI stretch is optional and unqualified. Repeat
   in reverse order if safe. Leave 25 s between timed cases. Keep the same cap
   within each comparison. Only use a game's own limiter if available.
3. Choose T for a ten-second observation. Give the source focus within 12 s.
   Compare responsiveness, camera motion, text, edge shimmer and input.
   Enter runs continuously without benchmark traces or result writes. S gives
   counters. Ctrl+Alt+F10 exits. Ctrl+C works from the console. Switching away,
   minimizing, resizing or closing ends preview. Reselect after changes.
4. Check `results/gaming_*.json` for completed T samples. Source events cover
   the selected process and may miss deferred events. A rate requires an ordered
   single-chain sample bracketing the window. A bounded post-session drain
   collects late records. This cannot establish game rendering FPS or displayed
   FPS. Preview counters are session counts, without benchmark markers.

No injection or game launch. WGC uses one selected HWND and validated client
crop. Native skips capture. Stretch keeps the client texture size. Sharp
dispatches at the aspect-preserving output capped at the smaller of the
monitor and 1080p. External client sizes are 1024×576, 1280×720, 1360×768,
1366×768 and 1600×900 if enlargement is possible. No exclusive fullscreen
claim. The click-through preview does not remap absolute pointer coordinates.
Prefer controller or relative mouse. Stop on input trouble, protected content,
emergency or watchdog failure. Do not disable protections.

## Reproduction and validation

From the repository root, with the existing project environment, CMake,
MSVC/SDK, OpenVINO and Intel PresentMon service. Use an interactive desktop.
Choose **one** owned-source stage per invocation. Ctrl+C interrupts. A stopped
case is retained and must not be automatically repeated.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B research/experiments/phase77/history.py
foreach ($i in 60,62,63,72,73,74,75,76,77) {
    & $py -B -m unittest discover -s research/experiments/phase$i
}
& $py -B research/experiments/phase77/suite77.py confirm
```

[Suite](experiments/phase77/suite77.py) stages are cost, paced, endpoints,
paced_flips, transition and confirm. Each result directory contains raw.json.gz
and comparison.json. Offline `analyze <directory>` regenerates comparison.json
on a **copy**. Source fields appended to Phase 76 are SyncRefreshCount, load
tag and cap in millihertz. Preview flip rows store last submitted count, status,
PresentCount, PresentRefreshCount, SyncRefreshCount and SyncQPCTime ticks.
The Release target queue73_release built serially. **66 tests passed** across
the nine suites. Existing commands and production defaults are unchanged.

[Launcher](experiments/phase77/gaming.py) uses the same two-flight dependencies
and final retirement without marker reads, GPU timing queries or blocking replay
in gameplay. [Smoke harness](experiments/phase77/smoke77.py) with no arguments
completed [Native then stopped at stretch focus](../results/phase78_20261228T164408.756460Z/smoke.json).
The launcher now requests focus before preview startup. No stretch retry.
The outstanding [Sharp-only test](../results/phase78_20261228T164906.701497Z/smoke.json)
used `& $py -B research/experiments/phase77/smoke77.py sharp`. Correct 1280×720
crop, 1920×1080 target and 85 submissions in two seconds. Only 13 process
events arrived during that sample. The subsequent bounded observer drain and
ambiguity checks passed offline tests only. Window listing, refresh and exit
worked on the interactive desktop. No renderer remained running. Live game
compatibility, sustained play, pointer behavior, real focus changes and hotkey
handling still need manual validation.
