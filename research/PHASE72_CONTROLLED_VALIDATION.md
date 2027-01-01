# Phase 72 — Controlled Bistro qualification

**Keep GPU rendering.** Scene depth reached the worker after both CPU decisions in every admitted timed frame. Neither GPU pooling nor NPU pooling changed a single dispatch. The strongest passing static GPU preset beat the hybrid at p95 in all six rounds. No current-frame neural replacement is justified.

## Conditions and evidence

The user confirmed two actively playing YouTube streams during the [December 25 Phase 71 session](PHASE71_LIGHTING.md). Keep those raw records as historical, background video present, uncontrolled. No decoder trace for that session. This annotation does not extend to unrelated runs. The separate controlled background profile was deferred at the user's request. Effects on variance, relative savings, inference duration, contention and deadline success remain unknown. Comparing December 25 with December 27 cannot establish causality.

[Isolated session](../results/phase72_20261227T115219.413506Z/session.json), operator-confirmed with no intentional playback, recording or Skydive. Intel Arc DX12, 1920×1080, primary 60 Hz, same two Bistro camera segments, full shading, Release. Reused Phase 71 binaries for the first two suites and the [720 verified transport chains](../results/phase68_20261225T123048.414883Z/links.json). Built the lighting extension first. No link reruns. The existing depth executable covers 32 unique static settings in one pass plus three dynamic arms. Tested all once to identify the strongest passing reference. No new renderer or game.

Each arm has six alternating rounds of 20 timed frames after stable warm-up, plus four untimed images in two adjacent pairs. Pooled GPU WholeFrame nearest-rank ms, host frame yield and population variance in ms². Traces and per-round distributions are in each case directory. Session contrasts use arm minus control. Individual renderer reports also retain the older savings convention of control minus arm. Neither CPU yield nor GPU timestamps measure physical display time.

| Session | CPU % | Renderer working set GB | Available GB | GPU 3D % | Decode % | Compute / copy % | Renderer NPU % | PDH W | ACPI max °C |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Serial (71 samples) |14.13|3.98|2.59|68.44|0|0 / 0|2.22|32.21|90.05|
| Depth (157) |11.73|4.27|2.43|81.42|0|.043 / 0|.36|32.38|93.05|
| Lighting (61) |17.39|3.94|3.15|60.53|0|0 / 0|unavailable|32.58|91.05|

One-second session averages include loading and diagnostics. Engine columns use the busiest valid PDH instance per type or process on the OpenVINO-mapped adapter. Never sum them. NPU means cover reporting samples only. Decoder zeros are observed samples. Browser state was never inspected. Package power is an uncalibrated PDH estimate. No GPU frequency, HWiNFO package power, CPU temperature or reliable per-arm energy. Insufficient optional CPU coverage on all three runs. ACPI watchdog intact, no recorded emergency, all exited 0 with stop markers.

## Independent load and serialization

[Serial evidence](../results/phase72_20261227T115219.413506Z/serial/bistro.json) includes offscreen depth diagnostics. None removes rendering work.

| Arm | Mean | p50 | p95 | p99 | Host mean | Variance |
|---|---:|---:|---:|---:|---:|---:|
| Native |20.849|20.564|22.797|26.391|21.239|2.653|
| Low unblurred |20.061|20.094|21.803|22.416|20.295|.977|
| Independent NPU.0 |20.534|20.596|21.949|22.282|20.756|.613|
| Extract and pack |23.164|23.048|25.234|26.098|23.282|1.174|
| Shared |25.734|25.724|27.540|28.850|25.846|1.451|
| Staged |25.987|25.908|28.199|29.996|26.106|1.748|

Independent work starts before Z. Request mean 2.193 ms, terminal drain .029 ms. Paired p95 changes −4.621, +.512, +.758, −.281, −.273, +.364 ms. First native round p95 26.391 versus 21.247–22.168 later. No consistent interference or benefit. Host-side concurrency is demonstrated. Calibrated simultaneous device duration is unavailable.

Extraction alone exposed +2.316 ms mean including flush, execution, barriers and wait. Shared exposed +4.886 ms over native, +2.570 over extraction. Its internal means were .228 extraction, .016 packing, 17.141 input fence, 2.143 NPU request, .362 reconstruction and .567 return fence. Extraction-only input fence was 17.369. Earlier queued GPU work dominates the wait. These intervals overlap. The extraction control includes real work, so pure synchronization cost is unidentified. Staging added .253 ms mean versus shared. No physical zero-copy inference.

## Asynchronous depth

[Depth evidence](../results/phase72_20261227T115219.413506Z/async_depth/bistro.json). Parent low ASSAO, no blur. Two independent lanes, 240×135×2 FP16 (129,600 B per edge), analytical 3×3 max pooling. The fused GPU arm uses the equivalent operation and a readback for the same CPU decisions. Shadow observes without applying. Hybrid can omit two far dispatches. The parent already has zero AO blur draws.

| Arm | Mean | p50 | p95 | p99 | Host mean | Variance |
|---|---:|---:|---:|---:|---:|---:|
| Native |20.141|20.182|21.690|22.754|20.338|.917|
| Parent |19.766|19.685|21.990|22.544|20.010|1.456|
| Low unblurred + reduced far + tile |19.034|19.069|21.085|22.206|19.227|1.035|
| GPU fused |19.851|19.895|21.604|22.720|20.141|1.309|
| NPU.0 shadow |19.930|19.824|21.856|22.588|20.188|1.121|
| NPU.0 hybrid |20.107|20.075|21.877|22.628|20.289|.997|

Best GPU had 360 far dispatches and zero AO blur draws versus 600 and 480 native. Tile invocation savings unknown. PSNR 45.93 dB, SSIM .99470, edge MAE .587, temporal MAE .414. Hybrid was .792 ms slower at pooled p95 and .308–2.201 ms slower per round. It passed only with fallback pixels (SSIM .99592, temporal .370). Phase 65 gates require ≥40 dB, SSIM ≥.99, edge ≤2, temporal ≤1. Require ≥1 ms p95 incremental savings pooled and per round over the fastest passing GPU. No claim of general temporal stability from two pairs.

| Arm | Completed / 120 | GPU producer | Worker fence | Request | Result ready | AO / DoF deadline | Changed frames |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fused |120|.204|21.668|—|22.153|.098 / 2.654|0|
| Shadow |113|.263|22.220|2.238|24.816|.071 / 2.430|0|
| Hybrid |120|.264|22.358|2.250|24.962|.076 / 2.408|0|

Seven shadow capacity drops. Every admitted result missed both decisions, 100% fallback, 233 unused NPU requests. No stale consumption or sequence errors. Separate diagnostic frames checked every output bit against independent pooling and changed between inputs. Timed draws matched decisions. No live success-path consumption demonstrated. Mean exposed shadow +.164 and hybrid +.341 ms versus parent are below .5 in this recording only. Round signs vary and useful offload is zero.

[Worker timing reconstruction](../results/phase72_20261227T120412.474232Z/session.json) compares the worker wake after the producer fence (record plus worker wait, same host origin) to the final decision per tag. Hybrid was already late by 13.781 ms minimum and 20.011 mean before inference. Flush call mean .021 ms. The immediate cause is waiting for current Z on a queued direct list while CPU recording continues. Polling harder cannot make Z available. Recording into the original list could avoid an extra submission but defers visibility until execution. A GPU consumer with an explicit same-frame dependency would move the deadline and could stall graphics. No device-side synchronization win established. More lanes do not fix this deadline.

## Expiry follow-up — decoder activity, functional evidence only

[Separate run](../results/phase72_20261227T120613.342128Z/expiry/bistro.json), requested isolated but the decoder was active in all 25 samples (10.51% mean, 12.51% peak). Source and stream count unknown. Exclude from isolated and controlled background performance evidence. CPU 26.95%, working set 3.53 GB, available 1.97 GB, 3D 48.33%, copy and compute zero, renderer NPU 2.70% on 12 valid samples, PDH 34.97 W, ACPI peak 79.05 °C, no SM2. Clean exit.

At the final poll only, publish an atomic expiry flag to the lane. After GPU fence completion the worker may skip a yet-unsubmitted request. If submission already won the race, finish normally. Keep reservations until terminal retirement. Diagnostics always run. No wait on the render thread, old result substitution or cancellation. The two-lane baseline stays available.

| 120 timed frames each | Mean | p50 | p95 | p99 | Requests | Capacity drops | Expired before submit |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low unblurred only |19.836|19.712|21.251|22.639|0|0|0|
| Original hybrid |20.313|20.288|22.165|22.855|111|9|0|
| Expiry |20.254|20.108|21.987|22.994|0|0|120|

No changes to far dispatches, no hits. Both arms passed the image gates with SSIM >.99999 against the GPU parent. Pooled p95 difference .178 ms, three positive and three negative rounds. No repeatable speedup. This avoids wasted requests while still paying production and synchronization costs. Prefer disabling the path altogether for this renderer.

## Lighting and materials

[Lighting traces and image metrics](../results/phase72_20261227T115219.413506Z/lighting/bistro.json). Phase 71 replay with separate local and distant probe switches after counting enabled resources. Forward scope includes opaque draw and sky. All 120 frames had 14 punctual lights, eight cube assignments, both probes and zero directional lights. The directional arm's .000130 MSE is within repeat noise (.000129), so no directional cost can be assigned. The other changes had MSE ≥3.36. These are overlapping diagnostic removals. They cannot be summed or credited as delivered savings.

| Arm | Forward mean | Frame mean | Frame p95 | SSIM | Temporal MAE |
|---|---:|---:|---:|---:|---:|
| Intact |9.152|19.695|22.508|1|0|
| Intact repeat |8.903|19.313|22.106|~1|<.001|
| No punctual |6.284|16.512|17.466|.886|2.182|
| No cube samples |7.667|18.687|22.278|.816|4.512|
| No indirect probes |8.490|18.726|21.308|.430|2.350|
| No local |8.866|19.224|22.136|.996|.094|
| No distant |8.666|18.945|21.875|.447|2.301|
| Neutral non-cutout Filament |8.322|18.542|22.024|.516|4.392|
| Albedo only |5.824|16.520|17.452|.308|6.911|
| Flat |6.327|16.511|17.177|.203|4.571|

Punctual removal cut frame p95 by 3.216–8.107 ms in every round, 5.042 pooled. This includes cube sampling. Removing cube lookups alone cut Forward mean 1.485 ms but frame p95 only .230, below the .402 intact repeat shift. Local probe removal also fell within that shift. Neutral material changes downstream BRDF work and albedo was slower than flat on the frame but faster in Forward. No pure texture-fetch cost isolated. Do not revive geometric clustering on these data.

**Recommendation.** In an owned renderer the strongest opportunity is replacing punctual visibility and shading while preserving moving shadows. Measure a GPU-resident reference first. [Existing renderer and middleware contracts](PHASE69_PARALLEL_DEPTH.md) require light indices, world normals, depth, lens and shadow data or dispatch control. [Driver capabilities](DRIVER_CAPABILITY_MATRIX.md) do not automatically supply them. Ordinary external capture cannot remove prior draws. For the independent product prioritize the [source queue measurement](NEXT_EXPERIMENTS.md) before pursuing more inference. No training or gaming acceleration claim.

## Reproduction

[Operator steps and commands](TEST_HANDOFF.md). Use the existing [Intel VRS-DoF tree](EXTERNAL_REFERENCES.md), project environment and restored Release toolchain. The [runner](experiments/phase72/suite72.py) prepares builds sequentially before timing, uses clean per-run directories, waits 90 s initially and 25 s between cases and preserves each completed case independently. Runtime shader, asset and inference initialization remain outside tagged frames. The initial campaign and later decoder-affected expiry follow-up were separate launches. The default command now includes both. Use `--expiry-only` to reproduce just the follow-up.

The background command records a separate session. For each suite, it matches the most recent completed isolated session with the same binary hashes and primary display mode. Inspect playback continuity before interpreting the background-minus-isolated fields. Missing decoder counters, activity in the isolated samples, absent activity during background playback or a missing match leave the comparison absent. The one-second sampler is too coarse to attribute telemetry to individual subsecond arms. No counter can verify the video count. No browser or recording control is automated.

49 software tests passed with `foreach ($n in 55,56,65,66,67,68,69,70,71,72) { .\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase$n }`. The [classification record](../results/phase72_20261227T120613.342128Z/conditions.json) preserves the distinction between requested and observed loads.
