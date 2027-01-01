# Phase 78A · The cost of covering the source

[Technology comparison](PHASE78A_TECHNOLOGY.md) · [Registry](EXTERNAL_REFERENCES.md#phase-78a-local-snapshots) · [Handoff](TEST_HANDOFF.md) · [Integration review](BRANCH_INTEGRATION.md)

**Decision.** Retain Phase 77 GPU Sharp at interval zero as the external control. Native bypass remains the responsiveness reference. Interval one recovered positive OS events in all six free-running pairs, but added age, especially when paced. No evidence here establishes a net game or NPU advantage. No neural requests or commercial games ran.

## What changed the source queue?

On this 1080p60 Intel laptop, capturing alone left approximately one outstanding frame. Even a **stationary** fullscreen preview coincided with three. To isolate this we kept the same WGC input, copy, Sharp dispatch, output copy, slot fences and resource retirement in an owned 720p flip-model application. Only the external preview changed. Hidden created the same chain without showing or presenting it. Held submitted one warm-up image approximately one second before measurement and never refreshed it. Live presented throughout. The first two are intentionally unusable diagnostics.

[Cover trace and summary](../results/phase78a_20261228T174902.354726Z/) · two orders, H–held–live and reverse. Values are means of 3 s blocks. Durations in ms.

| Preview | Source/s | Source GPU | Outstanding | Backlog by block | Return → callback | Sharp / output copy | Source modes |
|---|---:|---:|---:|---|---:|---|---|
| Hidden | 43.33 | 22.31 | 1.05 | 13.22 / 11.32 | 34.98 | 0.21 / 0.21 | 8 |
| Held | 43.17 | 22.67 | 3.00 | 70.87 / partial | 92.12 | 0.20 / 0.20 | 4 |
| Live | 43.67 | 22.40 | 3.00 | partial / 68.29 | 90.31 | 0.20 / 0.21 | 4 |

Outstanding is the independently sampled source fence deficit immediately after Present. Backlog is the PresentMon render completion estimate minus source return. Only 131/133 held and 128/131 live source events matched in the two partial blocks. Mode 8 denotes hardware-composed independent flip and mode 4 composed flip. All six final retained inputs replayed exactly. A click-through window can pass a hit test yet still cover pixels. We sampled visibility, foreground and geometry four times per block. These observations do not prove physical occlusion or continuous scanout of the held image.

**Strong evidence** against shader time, WGC alone or a continuing stream of preview Presents being necessary for this backlog. **Moderate evidence** that covering the source changes composition eligibility and source backpressure. The experiment jointly changes window visibility and first presentation. It does not distinguish independent-flip demotion, overlay plane assignment and occlusion policy. Even native 1080p had three frames outstanding in mode 8. The mode label cannot predict depth on its own.

## Matched display measurements

[Initial screen](../results/phase78a_20261228T173014.383568Z/) excluded from comparisons. A DPI-virtualized caller saw 1536×864 at 125%. The subsequent [visibility controls](../results/phase78a_20261228T173308.324124Z/) measured the actual preview client at 1920×1080 under thread-local per-monitor DPI awareness. [Free-running confirmation](../results/phase78a_20261228T174147.183898Z/) used six alternating Sharp/sync pairs. [Paced screen](../results/phase78a_20261228T173820.236613Z/) used two reversed triads at Phase 77's 41.952 Hz source target, fixed across arms.

All arms use the owned distributed workload, original source swap chain, same scene progression by frame ID, 1 s warm-up, 3 s window, matched start offsets per pair, separate watchdogs, at least 25 s cooldown, PresentMon and source fence tracking. The preview uses four WGC surfaces, a 4 ms requested minimum interval, two reusable slots and three flip-discard buffers. Only policy 90 changes preview `Present(0, DO_NOT_WAIT)` to `Present(1, DO_NOT_WAIT)`. Policy 78 restores the original. Policies 91/92 isolate the hidden/held controls. All three new policies are blocked from Play.

Mean of block statistics, including the percentiles. The source cohort is selected at source Present return and followed through drain. Count at most one positive display event per marked source ID. Only complete endpoint joins contribute. Native and capture-only count source events. Preview arms count output events. Age starts before the source pacing wait, ends at the matched OS event and includes intervening waits. Jitter is the population standard deviation of successive distinct-event intervals. These are neither game FPS nor physical input latency.

| Series / arm | Source/s | GPU ms | Events/s | Coverage | Mean / p50 / p95 / p99 age ms | Jitter ms |
|---|---:|---:|---:|---:|---|---:|
| Visibility · native 1080 | 20.83 | 48.13 | 20.83 | 100% | 192.06 / 191.41 / 199.89 / 208.29 | 6.03 |
| Visibility · native 720 | 44.83 | 22.17 | 44.83 | 100% | 41.70 / 41.36 / 50.85 / 52.83 | 7.82 |
| Visibility · capture only | 44.33 | 21.97 | 44.33 | 100% | 43.19 / 43.19 / 52.07 / 56.10 | 7.98 |
| Visibility · Sharp | 43.67 | 22.41 | 31.50 | 72.1% | 153.08 / 151.85 / 172.63 / 183.28 | 13.37 |
| Six pairs · Sharp | 43.50 | 22.56 | 35.11 | 80.8% | 157.21 / 159.26 / 173.62 / 177.75 | 11.71 |
| Six pairs · sync | 43.44 | 22.58 | 39.44 | 90.8% | 164.15 / 164.60 / 178.18 / 187.20 | 10.92 |
| Paced · native 720 | 41.83 | 21.95 | 41.83 | 100% | 55.80 / 55.29 / 65.65 / 68.94 | 8.27 |
| Paced · Sharp | 42.00 | 22.45 | 35.50 | 84.5% | 90.34 / 82.99 / 132.35 / 144.30 | 12.07 |
| Paced · sync | 41.83 | 22.54 | 40.83 | 97.6% | 109.65 / 107.80 / 158.94 / 166.35 | 10.51 |

Free-running visibility pairs put Sharp **111.38 ms** above native 720p and capture alone **1.49 ms** above native. The first Sharp source stream matched 104/132 source events, so we withhold its render-backlog comparison. The preview endpoint was fully joined. Paced incremental age was **34.55 ms** for Sharp and **53.85 ms** for sync. The two-arm free-running confirmation had no interleaved native arm. Do not subtract another campaign's native values from it.

| Series / arm | Source IDs / joined submits / positive IDs | No positive time | Superseded at dequeue | System CPU % | Host WS MiB | Package signal W | Preview GPU ms per positive |
|---|---|---:|---:|---:|---:|---:|---:|
| Free Sharp | 783 / 762 / 632 | 130 | 18 | 3.68 | 223.1 | 34.93 | 0.707 |
| Free sync | 782 / 738 / 710 | 28 | 42 | 5.60 | 223.8 | 36.37 | 0.609 |
| Paced Sharp | 252 / 251 / 213 | 38 | 0 | 3.34 | 217.7 | 34.03 | 0.672 |
| Paced sync | 251 / 250 / 245 | 5 | 1 | 3.81 | 215.6 | 34.61 | 0.748 |

All 1,500 confirmation calls matched. The 158 without positive timing were mode 3 with null `UNTIL_DISPLAYED`. Positive cases were mode 8. The same signature occurred in the [Phase 77 archive](../results/phase77_20261228T164544.095066Z/) (428 positive, 79 without). Count the latter as unconfirmed, not proven physical drops. Superseded counts use dequeue time, a different window. No busy returns in confirmation. GPU work sums measured marker, copy, dispatch and output-copy query spans for cohort attempts divided by distinct positives per block. It excludes composition and source work. Host WS is the observer/preview process. CPU is system-wide. Optional sensor coverage was insufficient throughout. Package readings are indicative only, with no defensible energy or throttling attribution.

**Sensitivity.** In free pair 4 (zero-based), Sharp lost foreground and the sampled hit point on all four checks. The raw six pairs remain intact. Excluding both arms of that pair yields **34.60 → 39.40 events/s**, 79.0 → 90.9% coverage, 43.80 → 43.33 source/s, 161.09 → 164.68 ms mean, 176.95 → 178.84 ms p95 and 11.80 → 10.77 ms jitter. System CPU rose from 3.13% to 6.28%. Paired gains ranged from 1.67 to 6.67 events/s, age changes from −2.28 to +12.93 ms. All six pairs yielded +4.33 events/s, +6.94 ms mean and +4.56 ms p95. Source changes ranged from −3.33 to +2.00/s. Observer and background activity were not isolated from that variation.

The confirmation backlog was 68.57 → 68.65 ms, three outstanding in both arms. Return to callback was 89.33 → 91.23 ms. Dequeue to successful preview return was 0.702 → 0.697 ms, the boundary comparable to the historical 6.22 ms. Preview return to positive event averaged 45.47 → 48.95 ms. These cohorts differ and intervals overlap. Do not add them. Sync improved useful coverage but did not recover upstream latency or consistently preserve CPU cost. Reject default adoption. Every Sharp block passed end-of-block byte replay and marker checks. Replay checks one retained frame against the same shader after drain. It cannot establish every displayed pixel or perceptual equivalence to native 1080p.

## Isolated AMD FSR 1 comparison

[GPU timestamps, image metrics and crops](../results/phase78a_scaler_20261229T065441.786348Z/) · [shader interface](PHASE78A_TECHNOLOGY.md#spatial-reconstruction). Same RGBA8 1080p destination, alternating AB/BA (48 pairs per size), three untimed draws per filter at each scene start. D3D12 queries include shader dispatch and resource barriers. Upload, compilation, readback, evaluation, capture and presentation are outside. Each dispatch is fenced for isolation. This is a short compute screen without renderer pressure.

| Input / filter | GPU mean / p50 / p95 / p99 ms | PSNR dB | Block SSIM | Temporal error MAE | HUD MAE |
|---|---|---:|---:|---:|---:|
| 720 Sharp | 0.202 / 0.198 / 0.248 / 0.256 | 27.30 | .8721 | 10.49 | 5.52 |
| 720 EASU | 0.665 / 0.624 / 0.903 / 1.425 | 27.69 | .8873 | 9.75 | 5.31 |
| 900 Sharp | 0.188 / 0.188 / 0.233 / 0.244 | 30.21 | .9204 | 8.37 | 2.08 |
| 900 EASU | 0.610 / 0.554 / 0.914 / 0.947 | 31.20 | .9356 | 7.48 | 1.46 |

Four changing frames each of Phase 61 grove, canyon and Chelsea. Grove at 720p uses independent rasterizations. Photos are tiled shifted crops. All 900p inputs use area decimation. Compare filters within each size. These are luma scores with Phase 56 block SSIM and frame-to-frame residual change, without motion compensation. HUD is the grove crop only. Alpha, uniform color and repeat hashes passed. EASU improved aggregate scores but lost 0.09 dB on the 720p grove. Its extra 0.46/0.42 ms needs a live cost check. Retain Sharp for low cost and EASU as the stronger tested aggregate quality reference. No RCAS or neural processing.

## Reproduction and limits

Use an interactive idle 1080p60 desktop, the existing PresentMon service/SDK, project interpreter and Release toolchain. [Launcher evidence and blockers](TEST_HANDOFF.md). Commands below are separate research stages. Inspect each before continuing, stop on emergency or failure, never automatically retry. No extra downloads.

```powershell
$py = '.\.venv\Scripts\python.exe'
$d = 'research/experiments/phase78a'
& $py -B -m unittest discover -s $d
& $py -B "$d/suite78.py" focused results/phase78a_20261228T174147.183898Z
# Replace focused with replay to see all blocks. Hardware stages below.
& $py -B "$d/suite78.py" screen
& $py -B "$d/suite78.py" visibility
& $py -B "$d/suite78.py" pairs
& $py -B "$d/suite78.py" paced
& $py -B "$d/suite78.py" cover
& $py -B "$d/scalers.py" --headers 'D:\NeuroBridge References\FidelityFX-FSR-master\FidelityFX-FSR-master\ffx-fsr'
```

**Next decisive test.** Compare the same full-size image in a DirectComposition visual and the existing layered HWND, holding interval, shader, size, visibility, capture and focus constant. Include a visible but unpresented window diagnostic to separate the first flip from coverage. Require lower paired source fence deficit and positive-event age with equivalent source throughput, useful coverage and input behavior. Stop if the source stays composed with three frames outstanding. No game process changes. Keep any future NPU lane outside the base dependency chain with retained, same-ID inputs and a deadline. Only consider replacing a measured expensive quality pass after the preview stops dominating responsiveness.
