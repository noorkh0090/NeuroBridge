# Phase 61 — External capture and compact filter guidance

**Decision. Keep GPU Sharp as the practical external control.** The smaller network cut logical output by 97.22% and reduced request time. Its GPU implementation still finished sooner than its NPU counterpart. No repeatable net advantage or game qualification. No runtime default changes.

## Reproduction and scope

Run `.\nb.cmd research61` from an interactive Windows desktop with the existing venv, MSVC x64, SDK and OpenVINO. [Launcher](experiments/phase61/suite61.py) builds Release and runs only the [owned flip source](experiments/phase60/source.cpp), preview and optional Phase 58 competing shadow queue. Ctrl+C stops at Python boundaries. The native calls have bounded waits. The Phase 55 guard, source watchdog, 25 s cooldown between cases and emergency cancellation remain active. An error stops subsequent cases.

The two hardware stages were run separately during development. The [fence replay](../results/phase61_20261221T051119.990433Z/) completed. The [guidance campaign](../results/phase61_20261221T051942.139673Z/) stopped at the **passive check before loaded 45 Hz** with an ACPI zone at **95.05 °C**. No retry. HWiNFO was unavailable. Core temperatures and active core throttling are unknown. Completed cases have insufficient optional telemetry coverage. Treat results as short observations with unresolved operating-condition variation. No loaded 45 Hz, either 30 Hz run, longer loaded confirmation or rotated queue confirmation. No commercial game or full uninterrupted launcher run.

An early shader compile failed on inherited coefficient macros. The new shader now includes only shared scene definitions. A subsequent process failed with 0xc0000005 in guide61.dll on reopening capture. The failure site suggested a cached WinRT factory lifetime issue. The capture worker now clears its cache before tearing down a successfully initialized apartment. All 38 measured capture sessions in the new screen and matrix completed without recurrence. Root cause remains provisional. A per-block checkpoint preserves progress within the current case.

## Measurements

The [Phase 60](PHASE_60_BOTTLENECK_ISOLATION.md) 1280×720 source renders separately. Bypass B counts source Presents only. All previews reconstruct 1920×1080. WGC targets only the owned HWND after PID and size checks. Authenticated here means the marker and its complement agree with the post-run source index. No source textures or internal timing feed the scaler.

* Every block starts a new source after a seeded random delay in one nominal source period. Launch jitter varies start phase without controlling actual compositor phase. Warm-up 250 ms, cohort 2.4 s, drain 100 ms. Reverse the six-mode order on repeat. Planned confirmations use 3.5 s. Source Present **returns** select the cohort. Count distinct matching IDs with successful preview Present through drain. All measured blocks had ordered markers and zero duplicate, superseded, expired or busy events. Missing IDs were absent at the capture boundary. No evidence distinguishes upstream compositor selection from WGC loss.
* Times in ms. Start at source Present **entry** because WGC can arrive before it returns (246/268 loaded Sharp). Capture = callback entry before TryGetNextFrame. Surface = consumer obtained and checked texture. Ready = final GPU work and swap copy completed on host. End = nonblocking preview Present return. DXGI source present counts, refresh and SyncQPC samples are retained, potentially for earlier refreshes. No unique preview scanout association or physical latency. WGC SystemRelativeTime never enters the calculation.
* Compressed logs carry raw [Phase 59](PHASE_59_FRAME_DELIVERY.md) 18-column rows, source rows, telemetry and worker traces. [Reducer](experiments/phase61/report61.py) recomputes pooled mean, p50, p95 and p99 from joined timestamps in that order, without crossing runs for pacing. Use `_summary.json` for corrected rate-specific missed ticks (older embedded Phase 59 source_skips assumes 60 Hz). CPU ms count process time around the block, including warm-up, drain, monitoring and same-process pressure, excluding the separate source. Power estimates use available package samples × window / unique count, with source frames for bypass. Sparse sampling and unknown package attribution preclude an efficiency verdict.

### Shared fence, dense Hybrid at 60 Hz

Three alternating CPU/GPU pairs (J M / M J / J M) in each condition. GPU Wait holds the D3D12 queue on the D3D11 signal. Retain WGC frame through pack completion, check the fence before release, and retire the single request before reuse. Last retained input replayed through the CPU boundary produced **byte-exact RGBA in 6/6 GPU blocks**. This samples the final output per block only.

| Pressure | Wait | Unique/source | Source→callback | Surface→request | Dequeue→end | Source→end |
|---|---|---:|---:|---:|---:|---:|
| Off | CPU |411/432|8.90|1.46|6.44|15.37|
| Off | GPU |429/432|7.11|1.16|6.00|13.13|
| On | CPU |426/432|10.45|1.80|6.37|16.89|
| On | GPU |426/433|8.52|1.78|6.46|15.02|

The shorter total mostly occurred **before** the wait. Under pressure the GPU wait saved only 0.02 ms to request and dequeue-to-end increased by 0.085 ms. No general win. Queue wait duration alone is unavailable. CPU fence wait is absent in M, never counted as a zero-duration copy.

### Capture screen, unloaded Sharp at 60 Hz

Free-threaded FrameArrived, bounded four-entry mailbox, event wakeup, three swap buffers. Change one variable per screen, forward then reverse. The [DXGI queue limit](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_3/nf-dxgi1_3-idxgiswapchain2-setmaximumframelatency) is on the preview. It uses the waitable swap-chain flag and limit one without introducing a blocking wait. Source settings stay fixed.

| Setting | Unique/source | Callback | Callback→ready | Ready→end | Total mean / p95 |
|---|---:|---:|---:|---:|---:|
| Four pool frames, 4 ms |288/288|18.52|2.16|0.44|21.11 / 23.53|
| Two pool frames |283/287|6.85|2.08|0.47|9.40 / 11.45|
| 1 ms interval |287/288|12.12|2.08|0.41|14.61 / 18.39|
| Preview queue limit one |284/288|5.46|1.96|0.40|7.82 / 9.23|

The queue screen reached 98.61% delivery and sub-10 ms mean, missing the 5 ms capture target. Identical control settings later averaged **6.96** ms to callback. A causal improvement is unconfirmed. Phase alignment and compositor queuing remain plausible. [DXGI Desktop Duplication](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/desktop-dup-api) supplies desktop pixels and loses the selected-window isolation guarantee under occlusion. Excluded without capturing a monitor.

### Matched matrix

Raw keys B bypass, F Sharp, J dense Hybrid, N compact GPU, O compact NPU, P fixed steep GPU. Control capture settings throughout. Each cell below is unique/source and source-to-end mean in ms. B gives source returns only.

| Path | 60 unloaded | 60 loaded | 45 unloaded |
|---|---:|---:|---:|
| B |286|288|216|
| F |269/289 · 9.23|268/286 · 9.99|209/217 · 13.14|
| J |263/288 · 13.34|277/286 · 13.45|196/217 · 21.88|
| N |266/287 · 10.01|280/285 · 11.21|201/217 · 16.95|
| O |280/286 · 13.05|281/287 · 12.71|198/217 · 19.52|
| P |266/286 · 10.21|280/287 · 9.06|192/217 · 17.09|

Loaded 60 Hz, two blocks per mode. Source GPU and compose use GPU queries. Request is host submission through callback, including driver delay. Worker is the independent competing queue's completed iterations/s. Its measured GPU duty was 72–75%.

| Path | Source GPU | Worker | Capture | Capture→ready | Ready→end | Request | Compose | Total p50 / p95 / p99 | Period p95 | CPU ms/block | Est. package J/frame |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| B |.862|970|—|—|—|—|—|—|—|250|.604|
| F |.690|958|7.57|2.25|.17|—|.190|9.89 / 13.79 / 22.83|31.91|297|.622|
| J |.876|821|6.75|6.50|.20|3.35|.275|13.38 / 16.36 / 18.98|19.78|406|.650|
| N |.767|851|8.34|2.69|.19|—|.444|10.85 / 14.46 / 22.37|18.71|367|.647|
| O |.873|838|7.50|5.02|.19|1.71|.196|12.67 / 14.82 / 17.68|19.38|445|.636|
| P |.752|919|6.58|2.31|.18|—|.192|8.86 / 11.20 / 14.38|18.89|461|.624|

Hybrid's earlier lead reversed. Sharp dropped more frames, which matters when interpreting conditional latency. Compact O reached **97.91%** (N 98.25%). O reduced J capture-to-ready by 1.49 ms but still cost 2.33 ms more than N. Surface acquisition averaged 7.52 ms from source for O, flush to observed copy signal .731 ms, pack GPU .102 ms and callback retirement .017 ms. N and O worker results moved from 890/877 to 812/798 across repeats. J moved from 788 to 854. Variation exceeds O's mean margin over J. No reliable reduction in interference.

## Compact model and held-out quality

[Training](experiments/phase61/model.py) uses 20 disjoint procedural polygon scenes with paired 1.5× rasterizations. Each 8×8 cell samples 16 luma triples. Mean horizontal/vertical differences, peak difference and a constant feed fixed directional hinge features and a fitted ridge readout. Training targets favor the lowest squared error among linear, steep X, steep Y and steep XY interpolation. [Shader](experiments/phase61/guide.hlsl) normalizes four nonnegative scores per tile and blends horizontal/vertical sample coordinates within a single texture reconstruction pass. This approximates a filter mixture and can introduce tile seams. P uses only steep XY. No history or motion reuse.

N uses the same 64 FP16 coefficients in a single 12×12 group per output tile, with a group barrier before sampling. O runs two 1×1 convolutions with ReLU on **NPU.0**, OpenVINO 2026.5.1 (153 ms compile), after GPU feature packing. [Bindings](experiments/phase61/guide.cpp) pair each model with its own shared input/output heaps, strides and request. One current surface per active slot survives until its own completion and reconstruction. GPU-local N has no shared neural payload. No evidence of physical zero-copy.

| NPU logical payload | Input bytes/request | Output bytes/request | Loaded 60 total in / out |
|---|---:|---:|---:|
| J 640×360 FP16, 4→9 |1,843,200|4,147,200|510,566,400 / 1,148,774,400|
| O 160×90 FP16, 4→4 |115,200|115,200|32,371,200 / 32,371,200|

Actual bound byte sizes × completed requests. Input fell 93.75%, output 97.22%. DRAM transfers and internal copies are unknown. Further shrinking the map cannot remove the submission and synchronization boundaries and risks losing more fine detail.

Independent quality runs used 4 changing frames each of a rasterized grove, translated tiled [public-domain canyon and CC0 Chelsea](../artifacts/espcn_x2/quality/sources.json). Crops in the guidance folder use frame index 1. Values are mean grayscale PSNR dB / block SSIM / temporal error MAE (change in signed reconstruction error).

| Path | Grove | Canyon | Chelsea |
|---|---|---|---|
| Sharp |26.269 / .9256 / 4.946|21.524 / .7581 / 21.949|34.117 / .9325 / 4.589|
| Hybrid |26.185 / .9239 / 5.341|21.452 / .7521 / 22.215|34.045 / .9309 / 4.620|
| Compact N and O rounded |26.275 / .9256 / 4.960|21.501 / .7566 / 22.011|34.116 / .9325 / 4.589|
| Steep |26.093 / .9240 / 4.797|21.659 / .7704 / 21.523|34.149 / .9344 / 4.572|

Grove HUD/foliage/wire region MAE increased from 5.518/2.570/3.906 to 5.526/2.578/3.921. No consistent quality advantage. N vs O maximum RGB difference was 1 across 12 images. Independent NumPy/OpenCV prediction on six saved crops differed by at most 1, mean at most .042, versus 14.39–27.44 MAE using the wrong frame. These checks cover synthetic and tiled scenes only.

**Reject adoption.** Next isolate compositor phase with the rotated queue confirmation and compare the strongest single-pass GPU filters at matched delivery before considering more NPU work. Longer runs remain subject to the existing guard.

## Offline validation

Release targets workloads57, external58, external59, external60, guide61 and source60 built. 44 software tests passed, including six new checks of feature orientation, shape, changing frames, timestamp rejection, payload accounting, schedule and emergency sequencing.

```powershell
foreach ($n in 61,60,59,58,57,56,55,54) {
    $file = if ($n -eq 54) { 'test_suite.py' } else { "test_suite$n.py" }
    .venv\Scripts\python.exe -B "research/experiments/phase$n/$file"
    if ($LASTEXITCODE) { throw "Phase $n failed" }
}
.venv\Scripts\python.exe -B research/experiments/phase61/report61.py results/phase61_20261221T051119.990433Z results/phase61_20261221T051942.139673Z
```
