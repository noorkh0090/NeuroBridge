# Phase 80E — Selective shading in VALAR

**Superseded by [80F](PHASE_80F.md).** The later lifecycle run passed. Thermal policy is now passive. The instructions below record the original campaign only.

**2027-01-02 · Partially verified.** Real opaque shading work decreased in both
720p orders. Keep stock rendering as the default. No VRS comparison at a
second resolution or with synchronized presentation completed. No new neural
acceleration claim. This integration requires renderer access.

## Measurements

Rechecked [the original order](../results/phase80d_20270101T195548.039652Z/summary.json)
against local traces and ran [the reverse](../results/phase80d_20270102T071313.449067Z/summary.json)
using the 80D shaders before adding the mixed policy. See
[paired timings](../results/phase80d_20270102T071313.449067Z/paired.json)
and [independent image and work checks](../results/phase80d_20270102T071313.449067Z/crosscheck.json).
Same [80D environment](PHASE_80D.md#reproduce), pinned Intel VALAR b8630908,
Sponza, hero, camera, 4096 sun shadow, SSAO, DoF and bloom. 1280×720 scene,
host scaling to 1080p, original DXGI interval 0. 32 warm, 192 measured and
128 excluded frames including four diagnostic views and a synchronized drain.
Two runs per arm. Each cell lists forward / reverse. Reversing helps expose
order sensitivity but cannot bound long-run variation.

| Policy | Submitted/s | GPU mean ms | GPU p95 ms | PS calls/frame | Color through velocity ms |
|---|---:|---:|---:|---:|---:|
| Intact |146.12 / 148.47|6.748 / 6.649|8.001 / 7.365|1660959 / 1662777|2.383 / 2.282|
| 1×1 map |150.25 / 146.30|6.558 / 6.745|7.268 / 7.399|1661267 / 1660891|2.351 / 2.368|
| Selective 2×1 |161.84 / 151.94|6.084 / 6.494|6.547 / 7.200|1455689 / 1453482|2.190 / 2.298|
| Selective 2×2 |169.57 / 160.23|5.809 / 6.158|6.465 / 6.625|1291227 / 1289716|1.951 / 1.964|

Against 1×1, 2×2 removed 22.27 / 22.35% of queried pixel invocations.
Mean GPU span fell from 6.652 to 5.984 ms (10.0%). Submissions rose
12.86 / 9.52%, or 11.21% comparing two-run means. **10% did not repeat.**
Against intact the gains were 16.1 / 7.9%. 2×1 saved 12.37 / 12.49% of
invocations but only gained 7.71 / 3.86% versus 1×1. Forward intact was
particularly variable. The per-frame query spans scene draws, excluding UI.
Only the opaque environment draw receives a coarse map. Older counters cannot
isolate that draw. SSAO including classification for 2×2 was .477 / .461 ms
versus .488 / .494 for 1×1. Both build a map. The isolated classification
cost is unresolved. Composition was .182 / .191 ms for 2×2.

| Policy | Age mean ms | Age p95 ms | Return interval p95 ms | p99 ms | Jitter ms | CPU ms/frame | Final WS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Intact |7.67 / 7.60|8.83 / 8.33|8.05 / 7.39|8.69 / 7.96|.55 / .36|1.30 / .49|1327 / 1327|
| 1×1 |7.42 / 7.69|7.99 / 8.36|7.26 / 7.44|7.63 / 7.86|.31 / .32|1.22 / .98|1341 / 1332|
| 2×1 |7.13 / 7.44|7.56 / 8.25|6.66 / 7.24|7.13 / 7.98|.24 / .38|.65 / .73|1327 / 1328|
| 2×2 |6.74 / 7.05|7.28 / 7.59|6.43 / 6.71|6.70 / 6.89|.27 / .23|1.22 / 1.30|1332 / 1328|

Age starts before admission and ends at the PresentMon display event.
1,536/1,536 positive, no unknowns or discards. Interval-zero tearing allows
multiple events per 60 Hz refresh. No physical FPS or input latency inference.
Previous in-flight work averaged 0.995–1 frame. Mean Present calls took
.109–.170 ms and admission ≤.001 ms. CPU accounting is coarse. Optional
telemetry coverage was insufficient for energy analysis. Successful ACPI
maxima ranged 65.05–89.05 °C. These are zones, not processor measurements.

## Quality and resolution

![Native, 720 intact, 1×1, selective 2×1 and 2×2](../results/phase80d_20270102T071313.449067Z/crops.png)

Left to right as captioned. [Asset credits](PHASE_80C.md). Four RGB10 images
per configuration matched across orders exactly, as did intact and 1×1.
All 413 white title pixels survived. Mean image scores over poses 0,1,2,20,
temporal absolute error over 0→1 and 1→2. The native image control has a
shorter drain after all images. It is excluded from paired timing.

| Candidate | SSIM / dB vs 1×1 | Edge / temporal MAE vs 1×1 | SSIM / dB vs native | Temporal MAE vs native |
|---|---|---|---|---:|
| 720 host |1 / exact|0 / 0|.89184 / 26.914|6.392|
| 720 2×1 |.99750 / 46.146|.045 / .439|.89072 / 26.818|6.430|
| 720 2×2 |.99618 / 42.737|.066 / .594|.88965 / 26.720|6.464|

Both pass the [80D sample gates](experiments/phase80d/reduce80d.py).
Fine bellows and leaves lose detail mainly at 720p. A later blur can propagate
foreground or background differences even with full-rate hero and alpha draws.
Long motion, specular flicker and general UI preservation remain unqualified.

The [previous stock run](../results/phase80d_20270101T185330.282342Z/summary.json)
measured 1080/900/864/720 at 93.22/119.86/125.54/150.72 submissions/s and
10.65/8.26/7.86/6.54 ms GPU. 900/864 SSIM .950/.941. The combined
720 + 2×2 path itself measured 164.90/s. Different builds and sessions preclude
a paired native gain estimate. At 60 Hz even native had mean headroom here.
Keep native at budget, 900 host for a lower-cost quality preset and 720 2×2
as the fastest tested throughput option. Test VRS before sacrificing resolution
given its smaller sampled quality loss. This ordering still needs a native
VRS comparison. [80C](PHASE_80C.md#longer-queue-comparison) favored max latency
one for sync only. Its 56.8% age reduction cannot be transferred to these runs.

## Implemented, awaiting live validation

- [Adapter](experiments/phase80d/adapter.py) checks OPTIONS6 Tier 2, tile 8
  and R8_UINT UAV stores. 720/864/900/1080 maps are 160×90 / 192×108 /
  200×113 / 240×135. The successful replays checked 160×90. The same direct
  queue transitions the UAV to SHADING_RATE_SOURCE, sets override only around
  the environment kOpaque call, clears the image and resets to 1×1 before
  subsequent draws. [New diagnostics](experiments/phase80d/adaptive.hpp)
  split the scene statistics query before/inside/after this call, bracket
  depth preparation and copy four excluded maps after unbinding. Resolve costs
  apply to E controls too. Check matched intact versus 1×1 to bound added cost.
- [Mixed shader](experiments/phase80d/Fused80.hlsli) reuses VALAR
  Core/Shaders/AoPrepareDepthBuffers1CS.hlsl g_CacheW and DoFCommon.hlsli
  lens parameters. It keeps full rate at the rail cut, partial 900p row,
  focus, depth spread >.0025 or within-quad jump >.001. Else use 2×1 or
  1×2 on the smoother axis and allow 2×2 only with spread <.0015 and
  distance to focal depth >.055. No new pass. Flat-depth texture edges,
  alpha-tested foliage and highlights can still escape this test.
  [Offline replay](experiments/phase80e/audit80e.py) of FP16 hybrid features
  estimates 14,400 full tiles at the cut, then 8,415/1,359/1,256/3,370
  (full/vertical/horizontal/both) at pose 1. No measured map histogram,
  performance or quality for mixed yet.
- [Controller](experiments/phase80d/budget.hpp) uses newest retired GPU
  span and return period only, no waits or resource reallocation. Reset on
  generation change. EWMA 1/8, at least 32 updates per step, eight over
  96% of budget with GPU span over 80% of period for pressure, 24 under
  78% GPU for recovery. Full → mixed → selective 2×2 and back. Budgets
  33.33/22.22/16.67 ms at 30/45/60. These are hypotheses, not FPS caps.
  Long CPU or refresh waits alone cannot downgrade quality. GPU bubbles
  can fool the pressure heuristic. No dynamic resize until target retirement,
  history invalidation, stabilization and transition costs are verified.

## Neural decision and unused techniques

[80D fusion](PHASE_80D.md) FP16 depth features 1×4×90×160 → one channel,
115,200 + 28,800 B per frame, 8.64 MB/s logical at 60. Shared heaps,
producer completion to submit .284/.642 ms, submit to terminal 1.207/1.230 ms.
0/384 before GPU shadow end. CPU had recorded shading and DoF before terminal.
Composition had mean terminal slack 3.09/3.11 ms. No NPU used by rates.
These are the only measured handoff numbers below. Tensor alternatives
are estimates. No proven bandwidth or energy saving.

| Rank and possible replacement | Forward hybrid GPU span ms and deadline | Required data and decision |
|---|---|---|
| 1. Reconstruction allowing lower scene resolution | .245 composite, host .182. Depth ready before shadow and color, consume before resolve draw | Replace gain head with 4 FP16 filter logits per tile (115,200 B each way, 13.82 MB/s at 60). Same depth input, local current-frame GPU taps. First fit an offline oracle versus 900 host on held-out edges and pans. Reject if 720 cannot approach 900. Current learned gain failed. Savings must come from scene cost, not cheaper taps. |
| 2. Future quality preset | Color/velocity 2.318 incl. lighting, shadow .567. Decide before next depth or shadow | Pool to 16 FP16 scene statistics → 3 logits (32 + 6 B). Overlap remaining frame. Compare with the cheap controller first. No neural justification yet. Potentially portable to host scale controls. |
| 3. Post / DoF | Post .471, particles + DoF .533. Early depth can overlap color and temporal until post, too late for DoF recording | Same depth → 28,800 B mask might reject blur tiles. Exposure and highlights need GPU validation. Limited removable work, lens-specific halos. |
| 4. Temporal | .606 after color. Current color and velocity arrive immediately before use | 4 packed FP16 features → one weight as above plus per-pixel validation. No demonstrated independent window. Prior weights need reprojection, occlusion and confidence checks. Ghosting risk. |
| 5. Adaptive shading / visibility | SSAO with export .546, classification embedded. Opaque consumes after shadow | Depth → tile logits as rank 1 plus GPU packing to 14,400 bytes. Deadline already failed. Only earlier camera or geometry features might help. GPU directly reduces invocations. |
| 6. AO | .444 host. Depth first available at prepass, AO immediately follows | Depth → half-res FP16 AO (460,800 B). No slack, no demonstrated cost advantage. |

No training or new scheduling fork justified. Any future test needs two retained
slots, producer and graphics fences, terminal request ownership, same ID and
generation or immediate host fallback. Only slow parameters or validated
reprojected guidance may cross frames. Reject history at cuts, transitions,
rapid motion, invalid visibility/depth, disocclusions, resize or generation changes.
Never carry pixels forward. Replacing draws requires host access.

**Unused references.** Intel VALAR Core/VRS.cpp contrast and VRSDepthCS.hlsli
suggest additional gates but current luma, materials and velocity arrive late.
Test a conservatively dilated edge mask before adding history. VALAR API
ValarLPCS, checkerboard, deferred coarse shading and scale transitions remain
[G05–G08 research](RESEARCH_BACKLOG.md). D: roots were unavailable.
Pinned local Intel source and the existing OpenVINO path sufficed. No vendoring.

## Validation and next safe run

Release ModelViewer, DXC and worker built. 238 Python tests passed in core,
54, 60, 62, 63, 73–77, 78a, 79b, 80a–e. [Native CPU checks](experiments/phase80d/checks.cpp)
passed final-job handoff, pressure, dwell, jitter and recovery. Feeding all
eight recorded sequences (223 intervals each including warm-up) produced
zero changes at 60. Offline replay feeds every interval, not live fence cadence.

[Live lifecycle attempt](../results/phase80d_20270102T071532.121031Z/summary.json)
stopped on ACPI 96.05 °C. Core/package unavailable, zero events. Exit 104
also indicates an output/overlay geometry mismatch. No causal link established.
Added geometry logging for future diagnosis. No retry, live worker shutdown
unverified. No new mixed, controller, light, display or multi-resolution runs.
No production change.

Use [80D prerequisites](PHASE_80D.md#reproduce). Build and software checks:

~~~powershell
.\nb.cmd research80e build
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase80e
$lane = (Get-ChildItem build/valar80d/lane-* -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
cmake --build $lane --config Release --target check80e --parallel 1
& "$lane/Release/check80e.exe"
~~~

Guarded commands below are alternatives, never an automatic sequence.
Use a future safe session, idle desktop, stop on a failed gate or case.
Each case has a 25 s cooldown. First resolve lifecycle before expanding.

~~~powershell
.\nb.cmd research80d life
.\nb.cmd research80d rates
.\nb.cmd research80d rates-ba
.\nb.cmd research80e short 1280
.\nb.cmd research80e native 1920
.\nb.cmd research80e screen 1600
.\nb.cmd research80e pair 1600
.\nb.cmd research80e display 1280
.\nb.cmd research80e control 1536 60
~~~

[Runner](experiments/phase80e/bench80e.py) takes scene width. Short screens
96 frames. Screen/pair use 192 per arm in opposite orders. Display isolates
original and waitable limit one with intervals 0 and 1 on 2×2. Use light
for a reduced-feature intact control or easu for a reduced mixed trial.
Compare like for like. Keep raw data under build. Substitute fresh printed
directories. The native argument is optional for matching 192-frame cases.
The audit requires two opposite 80D rates sessions, stock and a hybrid
feature case. Generate each file once.

~~~powershell
$dir = 'research/experiments/phase80e'
.\.venv\Scripts\python.exe -B "$dir/reduce80e.py" build\<screen> build\<native>\0
.\.venv\Scripts\python.exe -B "$dir/audit80e.py" build\<rates> build\<rates-ba> build\<stock> build\<fusion>\3
~~~
