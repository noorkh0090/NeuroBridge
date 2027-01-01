# Phase 80C — Intel VALAR ModelViewer integration

**Experimental, 2027-01-01.** This port requires a cooperating application. No game
modification, capture, secondary presenter or neural inference. Gameplay defaults
and the original 80A/B controls are intact.

## Reproduce

Windows 11 build 26300, Intel Arc 32.0.101.9261, project venv, VS C++ v145
(MSBuild 18.13.2), SDK 10.0.26100 with DXC, Intel PresentMon service and SDK
as in [80B](PHASE_80B.md). Use a 1080p60 SDR desktop. Work in the repo root.

~~~powershell
.\nb.cmd research80c build
.\nb.cmd research80c screen
# Substitute the printed screen session folder for <screen>.
.\nb.cmd research80c scale build\<screen>\0
.\nb.cmd research80c confirm
.\nb.cmd research80c reverse
.\nb.cmd research80c visible
.\nb.cmd research80c latency
.\nb.cmd research80c queue
.\nb.cmd research80c life
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase80c
~~~

Each stage builds incrementally and stands alone. Optional `light`, `medium`
and `shadow` compare native against 864p EASU at other settings.
Ctrl+C cancels. Esc aborts the viewer. Keep the window unobstructed. The 80B
supervisor checks current emergencies, samples at one second and waits 25 seconds
before each case. Stop on failure. Do not run the EXE directly. Raw
QPC, GPU ticks, PresentMon records and four samples stay under build.
[Reducer](experiments/phase80c/reduce80c.py) writes summaries under results.
Offline `crops.py build\<screen> build\<scale> comparison.png` creates the contact sheet.

## Adapter

The two optional D: roots were unavailable. R14 in the [lock](references.lock.json)
and the Phase 67 VALAR cache were sufficient with verified upstream files.
[VALAR](https://github.com/GameTechDev/VALAR/tree/b863090801b4a2d0e405b6c7ca2c980de610d547)
already has MiniEngine, a moving camera, PBR Sponza, depth, sun shadows, SSAO,
postprocessing and native UI. The heavier [Bistro port](PHASE72_CONTROLLED_VALIDATION.md)
is an offscreen pass harness without this intact native display control.
[Setup](experiments/phase80c/upstream80c.py) stages VALAR in ignored
build/valar80c from matching local Git blobs or pinned GitHub sources.
Allow about 1 GB for sources on a cold checkout plus build space.
[Four pinned NuGet files](experiments/phase80c/packages.json) use SHA-256.
[Checked edits](experiments/phase80c/patch.py) apply only to this private copy.
Keep upstream MIT notices (GameTechDev 2022 and Microsoft 2013–2015).
Retain the [AMD license](experiments/phase78a/AMD-FSR-LICENSE.txt).
No third-party scene files or executables are committed.

- ModelViewer::Update follows a deterministic 32-pose rail with a wrap.
  Keep sun, geometry, materials, hero and features matched. Common changes
  include fixed exposure, VRS off, no variable debug labels and a static
  title via the native TextContext. The glTF loader expects external image
  URIs. Unpack embedded GLB PNGs byte-for-byte for all corrected cases.
- Display::SetNativeResolution controls the original buffers. ModelViewer::RenderScene
  checks actual scene color/depth, viewport and scissor before drawing.
  The native arm uses the original CompositeSDRPS and no provider call.
  Identity exercises the provider with the same shader. Both include common
  measurement and replay edits. The built-in ScaleAndCompositeSDRPS uses
  center weight 1.4 and four diagonal samples at −0.1. No temporal upscaler
  in this pinned path. Keep the original TemporalEffects call.
- [Resolve](experiments/phase80c/resolve.hpp) borrows the direct command list,
  PSOs and single-sample textures. Resize initializes dimensions and preserves
  increasing IDs. PreparePresentSDR binds SRVs t0/t1, clamp sampler, barriers,
  viewport, RTV and the full-screen triangle. [EASU](experiments/phase80c/EasuPS.hlsl)
  adapts 80B spatial math to a pixel shader, taking square roots of saturated
  linear samples and squaring the result before the host display transform.
  Composite premultiplied UI at output resolution into R10G10B10A2.
  No intermediate output copy. The engine retains ownership through fences,
  resize and final idle. No readback by reconstruction. The original
  RenderScene Finish(true) and statistics readback remain common costs.
- The only swap chain stays in Display::Present. Direct-queue query spans
  include scheduling gaps and host stalls, especially under sync. Scene ends
  before Finish(true), composite covers scaling plus UI, total runs from
  Scene Update through composite. Never sum overlapping CPU times. Previous
  in-flight counts unfinished pre-Present queue signals after admission.
  Process CPU includes worker time. Working set is a final sample including
  31.64 MiB of diagnostic image storage.


## Screening and image checks

Each row has 32 warm-up, 64 measured and 48 excluded tail frames. Values are
successful Present calls per second and mean direct-queue span in ms. These
early unsynchronized measured windows have **no matched events**. The observer
returned only early rows. Do not infer discard counts or displayed throughput.

| Workload | Native | EASU 864p |
|---|---:|---:|
| [Light](../results/phase80c_20270101T162454.449299Z/summary.json) 2K shadow, no SSAO/bloom/DoF |123.47 / 8.024|160.83 / 6.133|
| [Medium](../results/phase80c_20270101T162349.757023Z/summary.json) 4K, Very High SSAO, bloom |101.08 / 9.809|127.09 / 7.779|
| [Primary](../results/phase80c_20270101T161818.963991Z/summary.json) add DoF |92.36 / 10.717|123.66 / 7.998|
| [Shadow](../results/phase80c_20270101T161930.223490Z/summary.json) primary with 8192² sun map |81.67 / 12.167|102.05 / 9.720|

**PARTIALLY VERIFIED** resolution sensitivity. Original scene PS invocations
fell from 3.370M to 2.275M at 864p and 1.662M at 720p. Shadow cost persists.
The heaviest native case stayed well above 25–50/s. No delay loop or padding.
The prior Bistro 20.849 ms frame cannot establish VALAR performance.

[Primary scale sweep](../results/phase80c_20270101T162035.997415Z/summary.json).
Four RGB10 snapshots after measurement at poses 0, 1, 2, 20. Means of
8-bit RGB PSNR, 8×8 luma SSIM, absolute RGB error and two consecutive
luma-error deltas. CPU-side comparisons exclude ignored swap-chain alpha.

| Scene | Method | Submit/s | Composite ms | PSNR dB | SSIM | MAE | Temporal |
|---|---|---:|---:|---:|---:|---:|---:|
|1080p|Identity|95.56|0.208|exact|1|0|0|
|900p|Host|120.00|0.200|30.28|0.9500|4.00|4.37|
|900p|EASU|116.76|0.565|30.63|0.9511|3.93|4.25|
|864p|Host|128.49|0.195|29.67|0.9411|4.54|4.74|
|864p|EASU|123.66|0.573|29.99|0.9422|4.46|4.62|
|720p|Host|165.38|0.186|26.91|0.8918|7.06|6.39|
|720p|EASU|145.51|0.641|27.05|0.8924|7.01|6.32|

![Native, 900 EASU, 864 EASU, 864 host, 720 EASU](../results/phase80c_20270101T162035.997415Z/crops.png)

From left, native, 900p
EASU, 864p EASU, 864p host and 720p EASU. All 413 saturated white title
pixels survived each matched sample. The camera bellows and hanging foliage
lose fine contrast, especially at 720p. Little separates the two 864p
filters visually. Defocus hides some loss. Light 864p SSIM was only 0.8763.
A short pan cannot qualify long-term shimmer or independently moving objects.
Crops from VALAR [AntiqueCamera](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/AntiqueCamera)
(UX3D, Maximillan Kamps, CC0 with separate logo notice)
and Sponza (Frank Meinl/Crytek, Marko Dabrovic,
Morgan McGuire and Alexandre Pestana, upstream ModelViewer/Sponza/pbr/copyright.txt).

## Where a neural lane could fit

**UNVERIFIED.** In 720p EASU the median direct-queue span from depth to
opaque color was 3.41 ms. From color before temporal resolve to composition
it was 2.09 ms. After the scene only 0.92 ms remained, including engine
synchronization, post and UI. Those are separate GPU boundaries. A CPU
selection before recording the draw needs a result sooner. No measurement
here proves that a mid-list marker is externally available.

1. A residual model needing final SDR color has very little independent
   work left. Earlier [79B](PHASE_79B.md) mean request latency was 2.19 ms
   on a different path. Blocking for that to replace even the entire 0.64 ms
   720p composite would be unjustified. The native UI blend is still mandatory.
2. Edge/detail or filter weights from pre-temporal color would need a
   validated conversion from linear HDR, history alignment and exposure.
   The present residual model does not establish that contract. Final-color
   texture recovery after scaling adds work.
3. Earliest plausible producer is the depth prepass. First time a split
   list, pack and signal there, without a model. Compare against this intact
   renderer. [72](PHASE72_CONTROLLED_VALIDATION.md) already missed depth
   deadlines in another host. Proceed only if the actual completion window
   survives splitting. Depth alone lacks texture detail.

For a future experiment pass borrowed depth, velocity, jitter and exposure
through Frame. Use persistent independent slots and requests with a ready
fence for each pack. Two logical FP16 4×90×160 tensors total 230,400 B
per attempt, 13.824 MB/s at 60 attempts/s before texture access or physical
copies. Shared heaps require per-device import and correctness checks.
Retain through terminal completion and final GPU retirement. Select a ready
result only at the same frame ID and generation before the native overlay.
Otherwise draw the host path immediately. Transfer, fence, deadline hit
rate and contention are unmeasured here. Require quality near 900p at
720p cost against the host filter before considering adoption.

## Deployment limits

| Route | Cooperation and cost | Practical limit |
|---|---|---|
| D3D12 host or engine extension | Moderate per renderer, borrow SRV, RTV, barriers, pre-UI hook | Can remove original shading work only if host sets scene dimensions |
| Authorized upscaler provider or OptiScaler-compatible adapter | High initial effort, reusable within matching provider contracts | Requires licensed integration, correct jitter, exposure, resource states and HUD timing. No generic access or verified drop-in support |
| Game resolution control | User-selectable when exposed, low cost | Can reduce scene cost, may still output desktop pixels with baked-in UI |
| Existing external gaming mode | No scene integration, capturable windows | Can scale available pixels only. WGC and second presentation costs remain |


## Confirmation and display

[First block](../results/phase80c_20270101T181659.767581Z/summary.json)
then [reverse](../results/phase80c_20270101T182346.151360Z/summary.json).
192 measured calls per arm. Same primary replay, flags 512 at interval 0.
A synchronized suffix in the last 24 excluded frames helps event drainage
but does not guarantee coverage. New throughput commands include that suffix.
In-window strict QPC brackets, duration, unique event, single chain and
monotonic PresentCount follow 80B. Only rate complete windows. The software
age starts before waitable admission and ends at the SDK event.

| Arm | Submit/s | GPU span ms | Return intervals p50/p95/p99 ms | 1% low /s | Event/s | Age ms |
|---|---|---|---|---:|---:|---:|
| EASU 864 |103.07|9.512|9.05 / 12.51 / 26.03|37.38|103.14|11.01|
| Host 864 |127.88|7.715|7.74 / 8.42 / 9.61|92.91|127.91|8.67|
| Native |95.21|10.426|10.40 / 11.19 / 12.00|82.08|95.19|11.59|
| Identity |93.16|10.646|10.67 / 11.38 / 11.69|85.12|93.17|11.87|
| Identity |91.57|10.834|10.87 / 11.79 / 12.22|81.78|91.58|12.05|
| Native |95.29|10.408|10.39 / 11.23 / 11.64|83.23|95.29|11.52|
| Host 864 |126.48|7.812|7.79 / 8.65 / 9.34|105.32|126.55|8.76|
| EASU 864 |123.07|8.036|8.07 / 8.64 / 9.37|104.63|unknown|unknown|

**VERIFIED** host integration, real scene reduction and identity output.
**REJECTED** as a speed upgrade over host sharpening. EASU gained 8.3%
and 29.1% over native compared with 34.3% and 32.7% for the host. The
15% target did not hold consistently. The first EASU window included
5.25% sampled system video decode and worse tails. Cause unknown.
Identity lost 2.1% and 3.9% in these blocks despite a 3.5% gain in the
short screen. Compose recording took 0.074/0.073 ms versus native
0.074/0.087 ms. Most of the longer GPU span difference precedes resolve.
No isolated proof of negligible overhead. Long block process CPU ranged
0.33–1.63 ms/frame, working set 1410–1531 MiB and sparse system 3D samples
averaged 81–90%. Resolution sensitivity, high engine activity and GPU
spans near the submission interval support GPU pressure. Existing synchronous
scene retirement and background load preclude a pure GPU attribution.
The return 1% low uses two intervals per block, a weak tail estimate.

[Sync 1, maximum latency one](../results/phase80c_20270101T181906.930233Z/summary.json)
classified 192/192 positives. Native 59.98, host 60.00, EASU 60.00 events/s,
mean ages 22.46, 24.28 and 24.18 ms. Prefer native here. Tearing-mode events
above 60/s cannot demonstrate more than 60 full refreshes/s. Neither mode
measures input-to-photon latency.

[Short queue](../results/phase80c_20270101T182041.696362Z/summary.json)
had only 64/256 classified. [Lifecycle](../results/phase80c_20270101T182307.664060Z/summary.json)
passed windowed 1600×900, minimized, restored and borderless 1080p, with
focus loss and recovery and five resize counts including initialization.
No literal system Alt+Tab, monitor crossing or exclusive fullscreen test.
[Initial screen](../results/phase80c_20270101T161417.031372Z/summary.json)
and [early queue](../results/phase80c_20270101T161605.091488Z/summary.json)
are diagnostics only. The hero lacked textures, variable UI was present and
the shadow and DoF settings differed. Do not pool these.


### Longer queue comparison

[Queue block](../results/phase80c_20270101T182553.878073Z/summary.json)
plus the last reverse arm, 864p EASU. The original swap-chain configuration
uses no admission gate. The alternative requests DXGI max latency one and
waits before frame setup. All ages include that wait.

| Sync / limit | Submit/s | Positive / measured | Mean wait ms | Age mean / p95 / p99 ms | Return jitter ms |
|---|---:|---:|---:|---|---:|
|0 / original|123.07|192 unknown|0|unknown|0.29|
|0 / 1|113.05|192 / 192|1.22|10.02 / 10.49 / 11.69|0.38|
|1 / original|60.01|192 / 192|0|57.11 / 58.02 / 58.24|0.67|
|1 / 1|59.99|192 / 192|8.11|24.64 / 25.24 / 25.47|0.57|

**VERIFIED for this replay** synchronized mean age fell 56.8% with unchanged
event cadence. Interval zero lost 8.1% submission throughput versus reverse.
Its event-age comparison remains unresolved. Do not force the waitable
configuration for throughput. Long blocks classified 1,920/2,112 measured
presents. Across all 39 cases including diagnostics 2,329/3,904 were
classified positive, 1,575 unknown, no explicit drops or tagged repeats.
No missing call is counted as discarded.

Release MSBuild and DXC passed. All 209 offline tests passed with the
[80B test scope](PHASE_80B.md#validation-and-integration-decision) and 13 new
tests for order, timing, partial events, identity, assets and pixels. ACPI
zone maximum 84.05 °C overall. Optional CPU temperatures, throttling and
package energy lack reliable coverage. The CLI's insufficient_coverage
label describes optional sensors, independently of presentation coverage.
No production promotion. An isolated integration review is justified.
A demanding-game performance claim and GPU+NPU advantage remain unverified.
