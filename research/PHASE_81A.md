# 81A — Can captured history buy back the 720p quality loss?

**Decision, 2027-01-02.** Keep the GPU controls. Reject training the compact
blend gate for the 50% target. The strongest tested selector used the target
itself, four extra samples and a second, temporally filtered host signal.
A separate experiment removed that last dependency. No neural pixels entered
the live renderer. All timings below have passive `affected` labels.

**Checks.** Release VALAR and probe81 built with the existing VS v145
toolchain. Upstream shader and C++ warnings remain. 355 tests passed
across 31 unittest groups including 13 new tests. All four hardware
summaries matched their raw logs. A final replay check reproduced all
selector scores on frames 40–44 and the cut at 60.

## Reproduce

Start at the repo root with the [80C prerequisites](PHASE_80C.md#reproduce).
The [80F passive policy](PHASE_80F.md) supersedes old gates. The probe requires
the C++ OpenVINO SDK from the project environment and the two Intel devices.
Allow the private VALAR build, 8.29 GB for planes plus 5 GiB headroom.
Use the newly printed dataset directory in the following commands.

~~~powershell
.\nb.cmd research81a capture
$d = 'build\phase81a_20270102T130115.416141Z'
.\nb.cmd research81a verify $d
.\nb.cmd research81a evaluate $d
.\nb.cmd research81a ablate $d
.\nb.cmd research81a probe $d
.\nb.cmd research81a detail $d
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase81a
~~~

Capture includes a Release build. `research81a build` prepares it alone.
Only capture opens the authorized viewer. Keep the SDR 1080p60 desktop unchanged.
Ctrl+C cancels and Escape aborts the viewer. The capture and graph children
have 50 and 55 second timeouts respectively. Retain partial folders after errors.
The three offline commands consume the same local dataset in order and use
exclusive output files. Never replace a recorded run. No model downloads.

## What changed

[Capture](experiments/phase81a/capture81.py) uses the existing [Intel VALAR revision](https://github.com/GameTechDev/VALAR/tree/b863090801b4a2d0e405b6c7ca2c980de610d547)
and 80C shader, observer and host integration. It redirects the 80D private
cache preparation to build/valar81a. The original 80C–F paths and gaming
defaults remain unchanged. Scene, lighting, level 2, 4096 shadow, SSAO,
particles, DoF, bloom, fixed exposure 2 and the 1/60 simulation step match.
The host's jittered TAA precedes DoF and final scaling. The fifth arm keeps
jitter and bypasses ResolveImage, giving a single-frame source without TAA.
See [dataset contract, source map and model design](experiments/phase81a/README.md).

Capture produced 64 matched samples per arm (320 records, 8,287,027,200
plane bytes). The first attempt stopped at frame 96, code 123. Inspection
of PixelBuffer::GetBaseFormat showed R16_TYPELESS storage with a R16_UNORM
view. After correcting that check, all five arms drained. The [manifest](../results/phase81a_20270102T130115.416141Z/manifest.json)
records SHA-256, the 55 non-cut transitions, timings and plane layouts.
[Camera rows](../results/phase81a_20270102T130115.416141Z/camera.csv) agree in all arms.
All 720 pre-TAA, motion and linear-depth planes match bit for bit across
host, EASU and single. No lost white title pixels in the four composited
controls (at least 413 per frame). The offline reconstructions exclude UI.

**Motion verified.** The mean of per-frame median component errors was
0.01877 source pixels against an independent camera transform. Mean frame
p99 was 0.258 px. Saturation tails are outside the validation range.
Normalized mean depth discrepancy, clipped at .01 per sample, was .000184
with jitter compensation, .000230 without it, .000333 with flipped jitter
and .002866 reversing motion. No evidence for object vectors or moving
mesh robustness. All 320 timed Presents were classified positive, distinct
from the separate readback replay. These events do not count full refreshes.

## Held-out comparison

Five trajectories, eight frames each, including resets. Equal frame weight.
All trajectories share Sponza. Keep the other two development tracks and
one validation track separate. This is a view split with possible repeated
materials, without a second-scene test. [Full metrics](../results/phase81a_20270102T130115.416141Z/quality.json)
and [strict ablation](../results/phase81a_20270102T130115.416141Z/ablation.json) include all eight tracks.
SSIM uses the existing non-overlapping 8×8 luma windows below row 47.
Signed recovery is 100 × (SSIM − host720) / (host900 − host720).
The 80F rail has different samples and is excluded from this denominator.

| 1080 output | SSIM | Recovery % | RGB PSNR dB | Y MAE | Edge MAE | Motion error | Reveal MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native reference | 1 | — | identical | 0 | 0 | 0 | 0 |
| 900 host | .95440 | 100 | 31.01 | 3.65 | 12.41 | 2.04 | 7.90 |
| 720 host | .89959 | 0 | 27.32 | 6.60 | 16.02 | 2.43 | 11.93 |
| 720 EASU | .90025 | 1.20 | 27.45 | 6.55 | 15.76 | 2.40 | 11.77 |
| Single frame bicubic | .89647 | −5.69 | 27.26 | 6.68 | 16.56 | 3.09 | 12.75 |
| Causal accumulation | .89818 | −2.58 | 27.38 | 6.63 | 15.91 | 2.50 | 12.93 |
| Target-assisted host + 4 | .93159 | 58.39 | 29.52 | 4.87 | 9.44 | 1.72 | 9.71 |

Reference-assisted experiments minimize RGB squared error along a segment
per pixel and retain the best valid choice. Each segment connects the
anchor to one current or reprojected sample. This is a conditional estimate,
with no general bound on learned fusion or SSIM. The host anchor is a
second replay containing TAA. The **raw** experiment has no host input
and uses the current single-frame reconstruction as its anchor.

| Prior samples available | Raw SSIM / recovery % | With host SSIM / recovery % |
|---:|---:|---:|
| 0 | .89647 / −5.69 | .91499 / 28.10 |
| 1 | .91451 / 27.22 | .92474 / 45.88 |
| 2 | .91988 / 37.03 | .92865 / 53.03 |
| 4 | .92347 / 43.57 | .93159 / 58.39 |

Thus 30.29 recovery points of the host-assisted result come from allowing
additional history beyond its zero-extra-frame selector. Neither four-frame
test reached 75%. On a cut the raw selector has just the current sample.

| Test rail | 720 | 900 | Causal | Raw four % | Host-assisted four % |
|---|---:|---:|---:|---:|---:|
| Static | .88535 | .94671 | .88413 | 43.8 | 60.2 |
| Strafe | .89610 | .95338 | .89589 | 45.8 | 59.5 |
| Turn | .89224 | .94956 | .89051 | 50.2 | 65.7 |
| Forward | .90265 | .95666 | .89882 | 47.2 | 61.9 |
| Cut | .92160 | .96567 | .92153 | 27.3 | 40.5 |

The causal path reduced motion-compensated error versus the single frame.
It remained worse than host 720. Absolute luma errors above 20 on depth
mismatches rose from 14.78% to 16.69%. This measures ghosting risk and
also includes depth edges and ordinary reconstruction errors. Directional
contrast restoration gave .89815 SSIM and 13.21 reveal MAE. Reject it.
Laplacian energy fell to .471 of native versus .538 for 720 host. The
foliage and thin column details look softer. Bright near-white points
vary during the lateral move. Short clips cannot establish freedom from
trails or flicker. Examine [motion 37](../results/phase81a_20270102T130115.416141Z/crop37.png),
[motion 38](../results/phase81a_20270102T130115.416141Z/crop38.png), [turn](../results/phase81a_20270102T130115.416141Z/crop44.png)
and [forward](../results/phase81a_20270102T130115.416141Z/crop53.png). Each strip shows native, 900 host,
720 host, EASU, causal and host-assisted oracle in that order.

![Static detail](../results/phase81a_20270102T130115.416141Z/crop30.png)

[Diagnostics](../results/phase81a_20270102T130115.416141Z/diagnostics.png) show velocity direction and
magnitude, linear depth, warped prior and 4× luma change above confidence,
depth disagreement, 4× causal error and native. Generated from the owned
VALAR run, Sponza and AntiqueCamera as credited in [80C](PHASE_80C.md#adapter).

## Hardware feasibility

OpenVINO 2026.5.1, Arc GPU.0 and Intel AI Boost NPU.0. Synthetic weights
only. One process per graph, four warm-ups per arm then 64 alternating
trials each. Each trial changes the value of a spatially constant input.
The GPU adds one before and after inference. Both devices import D3D12
heaps. All 816 trials passed the interior and padded-edge check (maximum
absolute error .01172, tolerance .012). This checks changing values and
synchronization, not channel order or physical zero-copy. No model trained.

| Graph and raw summary | NPU compile ms | NPU callback p50 / p95 / p99 ms | GPU callback p50 ms | GPU p50 concurrent ms | G→N→G / G→G→G p50 ms |
|---|---:|---:|---:|---:|---:|
| [160×90](../results/phase81a_20270102T130115.416141Z/probe_20270102T130856.146477Z_160.json) | 451 | .687 / .785 / 1.407 | .193 | .203 | 1.043 / .508 |
| [320×180](../results/phase81a_20270102T130115.416141Z/probe_20270102T130856.146477Z_320.json) | 182 | 1.181 / 1.563 / 1.748 | .436 | .463 | 1.830 / .927 |
| [640×360](../results/phase81a_20270102T130115.416141Z/probe_20270102T130856.146477Z_640.json) | 314 | 3.257 / 3.632 / 4.044 | 1.262 | 1.302 | 4.364 / 2.240 |
| [Nine outputs](../results/phase81a_20270102T130115.416141Z/probe_20270102T131218.187359Z_detail.json) | 278 | 4.159 / 4.568 / 6.942 | .862 | .877 | 6.789 / 3.441 |

No measured advantage. Concurrent means both requests read a completed,
immutable input, with distinct outputs. The readback checks the NPU side
in this arm. This is a contention screen, without the scene renderer.
The tables include host and driver time. Round trips include the GPU
test operations and drains, exclude pattern generation and correctness
checks. The GPU control uses GPU-private output. Throughput in JSON is
reciprocal mean serial service time. The first NPU-arm round trip reached
143.3 ms at 640, excluded from steady state. ACPI zone maxima were
96.05–99.05 °C. CPU core, package and throttle indicators were unavailable.
The passive labels preclude a clean sustained-performance ranking.

## Deadline and decision

The host records camera velocity and TAA back to back in one list.
No independent same-frame interval exists before TAA in this contract.
The no-TAA arm's median GPU interval from velocity to composite was
1.757 ms. The calibrated GPU-to-CPU interval to start of composition was
1.049 ms (p95 1.388), before accounting for extraction, signaling and
deadline margin. Post-DoF SDR used by replay arrives even later. The 720
host's corresponding medians were 3.425 and 2.231 ms with TAA still active.
These are timing envelopes. No split, ready fence or same-frame hit rate
was measured. Do not borrow 80D depth slack or subtract overlapping stages.

Even target-fitted scalar blending between host and causal output recovered
only 11.47%, 16.11% and 20.40% at the three grids, 29.12% per pixel.
The nine-output version already exceeds the no-TAA envelope in isolation.
**Reject training these heads.** Keep geometry and warp on GPU. The cheapest
next test is a pre-DoF HDR residual oracle on these same planes with a
finite output basis, independent motion and disocclusion masks. Require
a raw-only held-out gain, then time extraction and an equivalent GPU
implementation before any NPU deployment. No real-game or energy win shown.
