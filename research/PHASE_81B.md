# Phase 81B — Playable host and temporal residuals

**2027-01-02.** Use the GPU for play. The Godot integration works on this
machine. Reject the tested neural correction for live use. It loses to a
fixed detail filter on held-out quality and to Arc on equal-weight service
time. No neural frames were presented in the game.

## Play and reproduce

From the project root on Windows, with the project venv available, run
`.\nb.cmd play platformer quality` for 900p linear. Use WASD or arrows,
Space to jump, left click to shoot, R to reset, Esc to quit. First use
downloads the pinned project files and a portable Godot build to
`build/phase81b` and imports assets locally. No installer or system change.
Keep this generated workspace private. Use one instance at a time.

~~~powershell
.\nb.cmd play platformer
.\nb.cmd play platformer native
.\nb.cmd play platformer balanced --scaler fsr
.\nb.cmd play platformer 864 --scaler fsr2 --windowed
.\nb.cmd play platformer adaptive
.\nb.cmd play platformer quality --immediate
.\nb.cmd play platformer lifecycle
.\nb.cmd play platformer quality --measure
.\nb.cmd play platformer screen
.\nb.cmd play platformer confirm
~~~

Native, 900p, 720p and optional 864p describe the 1080p target. On smaller
outputs the same ratios apply. The console reports actual sizes. Static
reduced presets default to linear. FSR and FSR2 select Godot's implementations.
Adaptive starts at 900p FSR and uses GPU viewport time with 0.1 EMA, 45
frames dwell, down above 17 ms, up below 11 ms. It is experimental.
`--queue` requests two frames, already the observed minimum and default.
`--immediate` disables vsync and can tear. Play defaults to host vsync.
`--measure` runs a deterministic input sequence and exits. It requires the
existing PresentMon SDK and Python measurement dependencies. VRS diagnostics
require measurement mode. Existing `play` and `gaming` are separate paths.

## Host contract and limitations

[Platformer 3D](https://github.com/godotengine/godot-demo-projects/tree/52e30044658448149b04e8f69b475eebbfbd8f6e/3d/platformer)
has real movement, projectiles, enemies, coins and respawns. The
[downloader](experiments/phase81b/prepare81b.py) checks 125 project blobs
plus the MIT notice against [the inventory](experiments/phase81b/source.json)
and verifies the official [Godot 4.4.1](https://github.com/godotengine/godot/releases/tag/4.4.1-stable)
Windows archive by SHA-512. Upstream content stays outside Git. Preserve
the project license, Godot attribution and any individual asset notices
before redistribution.

[Autoload](experiments/phase81b/integration.gd) sets
[Viewport](https://docs.godotengine.org/en/4.4/classes/class_viewport.html)
3D scale before rendering. A one-shot post-opaque compositor callback
checks [actual buffers](https://docs.godotengine.org/en/4.4/classes/class_renderscenebuffersrd.html)
and defers confirmation to the main thread. Generation checks reject late
resize notifications. The host owns input, native Canvas drawing, swap
chain and Present. World-space Label3D counters scale with the scene.
No WGC, external window, per-frame readback or NPU in play. No port of
VALAR's custom shader or DXGI waitable object. Host controls remove scene
pixels, leaving the original 8192 shadow map and 4× MSAA settings intact.

* D3D12 Forward+ on Intel Arc launched and closed cleanly under normal
  vsync at 1600×900 → 1920×1080. Automated window resize and suspend/resume
  callbacks passed. Actual Alt+Tab, prolonged play, device loss and live
  adaptive pressure transitions remain unqualified. On a large player
  displacement the FSR2 path requests history recreation. Disocclusion
  behavior after a real respawn is unverified.
* Vulkan rendered but exited with 0xc0000005 and wrong target sizes here.
  The graphical import also crashed. Use headless import. It tolerates
  only the specific dummy texture-preview diagnostic recorded on initial
  import. D3D12 warns about unsupported PSO caching. An early dummy-audio
  exit retained audio resources. Stopping emitters before teardown removed
  that diagnostic.
* VRS capability and an attachment were detected. The
  [pinned D3D12 driver](https://github.com/godotengine/godot/blob/49a5bc7b616bd04689a2c89e89bda41f50241464/drivers/d3d12/rendering_device_driver_d3d12.cpp#L5041-L5076)
  transitions the image and sets combiners. Inspection located only a null
  `RSSetShadingRateImage` call at line 5191. Native and 900p snapshots
  were unchanged with the attachment. No PS invocation counts or verified
  shading reduction. The historical `optimized` case is a diagnostic only.
  Do not advertise VRS to players.

## Game evidence

[Screen](../results/phase81b_game_20270102T182744.919673Z/game.json) used
144 intervals after 48 warm frames. Native before and after measured
124.49 and 122.15 engine frames/s, identity 123.47, native attachment
122.45, 900p linear 151.57, 900p FSR 139.28, FSR with attachment 137.02,
720p FSR 172.38, 900p FSR2 83.66, combined attachment and queue 136.27.
Identity matched native pixels. Its −0.82% versus the first control is
inside control variation. FSR2 and the final two cases were flagged
affected (session ACPI zone maximum 96.05 °C, no core inference).
All other game telemetry had insufficient coverage. No energy comparison.
The [first smoke](../results/phase81b_game_20270102T182718.066963Z/game.json)
had no measured-window events. Missing events in the short 720p and
combined runs motivated a longer post-measurement drain.

[Longer comparison](../results/phase81b_game_20270102T183621.938090Z/game.json)
used 240 intervals, 28 tail frames and a 5.5 s observer drain after capture.
The scene runs with a fixed simulation step of 1/60 and no vsync or wall-time
FPS limiter. Scripted positions agreed exactly. The original control uses
stock scene rendering and the same launch, timing and input adapter. It
skips all scaler changes. This isolates rendering policy, not the entire
launcher cost. None of the cases establish a demanding commercial workload.

| Setting | Engine/s | Viewport GPU / CPU ms | Interval p50 / p95 / p99 ms | Positive events | Present to event mean ms | Snapshot SSIM | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 123.31 | 7.48 / .34 | 8.09 / 8.91 / 9.18 | 240 | 13.93 | reference | 1146 |
| 720 FSR | 170.43 | 5.18 / .39 | 5.69 / 6.47 / 7.21 | 240 | 9.54 | .9727 | 1058 |
| 720 linear | 192.31 | 4.62 / .31 | 5.13 / 5.96 / 6.50 | 57 | incomplete | .9882 | 1018 |
| 900 linear | 149.18 | 6.07 / .34 | 6.64 / 7.78 / 8.36 | 240 | 11.10 | .9924 | 1078 |
| Original repeat | 122.08 | 7.58 / .35 | 8.10 / 9.05 / 9.74 | 26 | incomplete | 1 | 1155 |

900 linear gave +21.0% engine throughput and −18.8% viewport GPU time
against the first control. These are gains from existing host scaling.
At 720p FSR interval standard deviation rose to 1.48 ms versus .47 native.
SSIM uses one matched post-window 8×8 luma snapshot. It cannot assess
motion quality. CPU and GPU timings are delayed host viewport samples.
Memory peaks include startup and drain.

[Collector](experiments/phase81b/screen.py) uses the owned PID, calibrated
wall/QPC window, ordered single-chain events and 80B classification. Counts
are observed Present records in the interval. Missing records are unknown,
not confirmed drops. No frame-ID join is available. Even equal counts do
not prove exact identity. Positive OS events can exceed 60/s in immediate
mode. The 60 Hz monitor cannot show that many complete refreshes. Full
frame age, input latency, total submitted count in incomplete traces and
physical display time remain unknown.

## Transfer to other games

| Route | What survives | What still requires cooperation |
|---|---|---|
| Existing graphics options | User scale, pacing and vendor upscalers where offered | Game owns all decisions. No arbitrary neural provider |
| External `gaming` | Capturable color and a separate GPU preview | No upstream resolution, VRS, engine depth or split HUD |
| Approved provider / D3D12 middleware | Tagged color, declared depth, motion, jitter and output, if passed | Earlier scene control, queue changes, native resource retirement and pre-DoF taps depend on host |
| Engine extension | [Unreal temporal interface](https://dev.epicgames.com/documentation/unreal-engine/temporal-upscalers-in-unreal-engine) or [Unity URP passes](https://docs.unity3d.com/6000.0/Documentation/Manual/urp/renderer-features/custom-rendering-pass-workflow-in-urp.html) | Developer/build access, per-engine timing, history and format contracts |
| Source-controlled renderer | Full stage access as in VALAR. Godot script controls fewer stages | Shareable heaps, explicit producer fences and neural lifetime require native integration |

The Intel XeSS SDK 3.0.2 `inc/xess/xess_d3d12.h` execution struct takes
velocity and depth. XeSS-VALAR's `Source/DemoApp.cpp` negotiates input
resolution and jitter. Intel VRS-DoF's `VanillaSample::GetVRSOptionName`
is renderer-side. [OptiScaler FSR2 adapter](https://github.com/optiscaler/OptiScaler/blob/0fc8a637b24482e030e45f4dff3e7c631fdb430e/OptiScaler/upscalers/fsr2/FSR2Feature_Dx12.cpp)
maps provider-supplied motion, depth and jitter. This is a useful contract
for an authorized host. It confers no permission to modify a game.
[Forza Horizon 5](https://support.forza.net/hc/en-us/articles/10944080013843-NVIDIA-DLSS-AMD-FSR-and-DirectX-Ray-Tracing-Improvements-in-Forza-Horizon-5)
documents built-in scaling. No authorized NeuroBridge provider or pre-DoF
access was established there, in [Elden Ring](https://www.bandainamcoent.com/news/elden-ring-patch-notes-version-1-16)
or [Silksong](https://store.steampowered.com/app/1030300/Hollow_Knight_Silksong/).
No commercial game was started or modified.

## Pre-DoF experiment

[81A](PHASE_81A.md) already contains aligned packed HDR scene color before
TAA, post-TAA color before DoF, linear depth, velocity, camera matrices,
jitter and a separate final display plane. Reuse its verified hashes,
fixed exposure 2 and reverse-Z static-scene projection. Compare all arms
after the same bounded analysis curve `sqrt(2L/(1+2L))` with 8-bit rounding,
excluding the upper 48 rows. Target is native 1080p TAA. 720 and 900 TAA
use bicubic enlargement. No native input reaches inference. The captured
final frames cannot re-run DoF, bloom or tone mapping on novel predictions.
This is a pre-effect score, distinct from the earlier SDR 43.57% and
58.39% oracles. There is no established improvement over SDR.

Held-out means cover 40 poses in five tracks. Ratios normalize SSIM
against the 720 → 900 gap. Each oracle uses the target to regress bounded
signed luma corrections (±24) locally. These are optimistic probes, not
guaranteed upper bounds.

| Pre-effect method | SSIM | Recovery % | PSNR dB | Edge MAE | Motion error | Reveal MAE |
|---|---:|---:|---:|---:|---:|---:|
| Spatial | .81259 | −27.14 | 25.47 | 12.52 | 5.69 | 28.34 |
| 720 host | .82906 | 0 | 25.57 | 12.39 | 4.58 | 24.58 |
| 900 host | .88972 | 100 | 27.29 | 9.86 | 3.90 | 19.90 |
| Causal raw | .82475 | −7.09 | 25.85 | 12.02 | 4.50 | 28.87 |
| Fixed causal + .4 band | .83464 | 9.20 | 25.66 | 12.45 | 4.73 | 30.85 |
| Six bases, 640×360 raw oracle | .87046 | 68.25 | 27.35 | 10.03 | 4.37 | 23.77 |
| Same with host anchor oracle | .87268 | 71.91 | 27.07 | 10.29 | 4.42 | 20.76 |
| Predicted, GPU or NPU | .82373 | −8.78 | 25.86 | 11.95 | 4.50 | 27.81 |
| Predicted on host anchor | .82660 | −4.04 | 25.50 | 12.44 | 4.61 | 25.27 |
| Deadline replay with prior coefficients | .82989 | 1.38 | 25.68 | 12.37 | 4.70 | 30.85 |

[Full HDR scores](../results/phase81b_hdr_20270102T181849.567566Z/hdr.json)
include texture, thin bright edges, highlights, temporal residual,
Laplacian detail and reveal errors over 20. At 320×180 the raw band,
second scale, directional and two-history oracles recovered 23.93, 22.50,
35.25 and 37.92%. Direct previous-band reuse reached −5.73 and −6.22%.
The finer oracle exceeded 50% but missed 75%. The [exact three-axis
training targets](../results/phase81b_bound_20270102T183833.354911Z/targets.json)
reached 51.27% raw and 55.76% with independent host fits. The limited
predictor failed to recover those targets. Its texture MAE 19.53, highlight
MAE 7.41, detail ratio .34 and reveal outlier share .45 compare with
19.14, 8.35, .49 and .39 on host 720. Lost texture remains material.

### Trained proof

[Training](experiments/phase81b/learn.py) draws 8192 cells per frame.
Slide and orbit train, reverse validates and frames 24–63 are held out.
No history crosses a cut. The small set shares scene materials. One cell
summarizes a 3×3 output footprint with luma, absolute horizontal, vertical
and isotropic detail, current difference, temporal confidence, speed and
disocclusion. Two 1×1 convolutions 8→16→3 with ReLU predict signed filter
coefficients. Adam optimizes coefficient MSE over 12 epochs, selecting
epoch 11 by validation loss .13026. The pointwise graph has 195 FP16
parameters, 40.55M MACs, logical FP16 NCHW input [1,8,360,640] 3,686,400 B,
output [1,3,360,640] 1,382,400 B and a 7,372,800 B hidden activation.
Two prior maps cost 2,764,800 B plus masks. Compiler traffic is unknown.

[Device result](../results/phase81b_proof_20270102T183240.956666Z/hardware.json)
uses OpenVINO 2026.5.1, matching Arc and AI Boost contexts, two shared
D3D12 heaps and persistent requests. Four warm rounds, then 64 changing
inputs in alternating order. GPU producer adds one to prebiased FP16
inputs. GPU consumer adds one before validation readback. The reducer
undoes the offset and validates 44,236,800 values per arm against NumPy
with .025 tolerance. Maximum errors .00428 GPU and .00113 or less NPU.
These boundaries include staging and explicit terminal waits in the
isolated probe. No physical zero-copy claim.

| Service | Request to callback median ms | Producer median | Consumer median | Complete p50 / p95 / p99 ms |
|---|---:|---:|---:|---:|
| Arc | .593 | .689 | .314 | 1.613 / 2.209 / 2.361 |
| AI Boost | 2.682 | .642 | .355 | 3.716 / 4.838 / 5.254 |
| Both read one input | NPU 3.451, GPU .614 | .694 | .348 | 4.512 / 5.253 / 5.471 |

Concurrent duplicate inference screens contention only. No live renderer
or hybrid energy win was measured. Passive coverage was insufficient.
Do not sum medians. CPU reference preparation alone averaged 52.07 ms.

[Deadline model](../results/phase81b_proof_20270102T183240.956666Z/modeled.json)
applies each separate service trace to calibrated 81A velocity-ready GPU
ticks and the next CPU engine start. This conservative decision precedes
recording, with no same-frame opportunity. One-frame median headroom was
2.446 ms, two-frame 11.319 ms. Of 40 frames the GPU model chose age one
33 times, age two once and fallback six times. NPU chose age two 28 times
and fallback 12 times. These are modeled selections, not actual live hits.
The [replay](../results/phase81b_proof_20270102T183240.956666Z/quality.json)
reprojects coefficients using matrices, packed motion consistency,
depth, visibility, cut, resolution and generation checks. Current fixed
detail covers invalid regions immediately. Mean age-two mask coverage was
59.59%. Two-map alignment and blending averaged 183.94 and 113.71 ms on
the offline CPU evaluator. GPU warp, resource fences, actual display age
and moving-object validity remain unmeasured. No live renderer should wait
for this pass. Next test whether a phase-aware local patch can predict
signed detail better than fixed sharpening at a much smaller payload,
before spending another device run.

### Reproduction

Use the [81A dataset](PHASE_81A.md) and its manifest. Substitute the printed
fit and proof folder names from your own run. Output folders are unique.
Keep binaries, cache, frames and raw logs under build. Release compilation
uses the same CMake, VS, Windows SDK and OpenVINO setup as 81A.

~~~powershell
$p = '.\.venv\Scripts\python.exe'
$b = 'research\experiments\phase81b'
$d = 'build\phase81a_20270102T130115.416141Z'
& $p -B "$b\hdr.py" $d
& $p -B "$b\bound.py" $d
$env:OPENBLAS_NUM_THREADS = '1'
& $p -B "$b\learn.py" $d
& $p -B "$b\proof.py" build\phase81b_fit_20270102T182956.782275Z
& $p -B "$b\evaluate.py" build\phase81b_proof_20270102T183240.956666Z $d
& $p -B -m unittest discover -s $b
~~~

Release probe built. 363 tests passed across 32 isolated discovery
groups including eight new checks. Experimental integration only. Retain
legacy launchers and VALAR controls. No commercial compatibility claim.
