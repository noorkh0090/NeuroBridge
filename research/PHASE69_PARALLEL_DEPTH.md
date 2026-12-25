# Phase 69 — Parallel depth encoder and adaptive GPU offloading

**Blocked before hardware execution. Keep GPU rendering unchanged.** The [Phase 68](PHASE68_NEURAL_OFFLOADING.md) Release rebuild failed during CMake configuration. The cached VS 18 Community instance was missing, with no MSBuild or SDK D3D12 header at the expected locations. See [build evidence](../results/phase69_20261225T165619.798680Z/build_blocker.json). No installation, device trial, training or game launch. No new GPU or NPU times, overlap, energy, deadline success, output quality or saved work measured.

## What the old data can tell us

The [720 verified Add chains](../results/phase68_20261225T123048.414883Z/links.json) remain valid transport controls. They say nothing about encoder inference. The December 25 Bistro process exited 2170. Its host log ended normally but the probe retained only a header and one untagged frame. The previous source could reset the probe, leave the final mode enabled and recreate a truncating stream on another tick. That explains a possible loss mechanism. The Windows exception cause remains unconfirmed.

The new closure path clears the mode, latches terminal state, drains the actual outstanding request, then destroys it before callback storage. Timeout retains the owners until process termination. No plugin teardown from a static Probe destructor. Require a fresh directory, clean exit, explicit stop marker, ordered host tags and full timed probe coverage. Save compressed numeric traces even on child failure. A clean run is still required to confirm the fix.

Recomputed [600 timed records](../results/phase69_20261225T165619.798680Z/unqualified_samples.json) and [20 retained image comparisons](../results/phase69_20261225T165619.798680Z/unqualified_review.json) from that interrupted run. **Unqualified historical data**, ms, 120 frames and four diagnostic images per setting.

| ASSAO / blur passes | Frame mean | p50 | p95 | p99 | ASSAO mean | PSNR dB | Temporal MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Medium / 1 (native) | 20.006 | 20.120 | 21.248 | 22.371 | 1.578 | identical | 0 |
| Low / 1 | 19.577 | 19.690 | 21.034 | 21.599 | 1.154 | 48.09 | .374 |
| Low / 0 | 19.659 | 19.603 | 21.863 | 22.388 | 1.006 | 48.27 | .370 |
| Medium / 0 | 19.977 | 19.980 | 21.695 | 22.646 | 1.462 | 51.05 | .292 |
| High / 1 | 20.456 | 20.543 | 22.142 | 22.743 | 2.089 | 55.18 | .199 |

Low with one blur led both mean and p95 in this archive. SSIM .99576, edge MAE .570. Paired native minus Low p95 ranged from −.171 to +1.469 ms, with two reversals. Removing Low's blur reduced mean ASSAO by .148 ms while frame p95 increased .829 ms. The entire Low far blur averaged .654 ms. Even a free mask can only remove part of these passes. These means cannot bound p95. No qualified winner or 1 ms gain.

## Experiment and decision

* The isolated Intel Bistro copy runs at 1080p with the Phase 66 timer and two camera segments. Six forward/reverse rounds, eight stable warm-up frames per block, 20 timed frames, then a separate four-image pass. The fastest passing Phase 68 mean control supplies the parent preset. Re-rank all passing Phase 69 GPU controls independently by mean and p95. Include all four ASSAO levels with zero/one blur, static omission of the extra far Gaussian pair, and GPU tile rejection. The tile shader reuses the existing zero-CoC return only when every lane agrees. Group barriers and extra samples may cost more than divergent work. [XeGTAO](https://github.com/GameTechDev/XeGTAO) depth prefilter and edge-aware denoise are relevant, but its source is absent locally. ASSAO already prepares depth, normals and selective mips. No new pyramid or claim of testing XeGTAO.
* [Encoder](experiments/phase69/encoder.hlsl) samples nine depths per 8×8 tile after Z. A relative depth range above 2% marks low AO confidence. Samples beyond the current far focus mark far support. Dilate each plane with 3×3 max pooling. The GPU fuses both steps using a shared halo. The NPU performs only pooling using the same binary FP16 features, no learned parameters. Reuse [Phase 55](PHASE_55_SHARED_MEMORY.md) heap import and [56](PHASE_56_GPU_RESIDENT_PIPELINE.md) queue helpers. Each 1×2×135×240 tensor is 129,600 logical bytes. GPU reads back its mask pair. NPU consumes a shared GPU input and writes host-visible output. Physical traffic and plugin copies are unknown.
* [Two lanes](experiments/phase69/encoder.cpp) each retain depth, commands, descriptor, GPU fence, heap, request, worker and host output. Same direct queue after a tracked depth transition and flush. Only workers wait on producer fences and request completion. The render thread checks the current sequence and tag once before ASSAO and again before DoF. Busy lanes, missed checks and stale completions cannot enable an approximation. Fatal errors invalidate the run. No history. Output becomes reusable only after worker completion and retirement. Shadow preserves both effects. Fused GPU and hybrid use identical frame-level decisions. Below 25% uncertain coverage, skip the configured AO blur. Below 50% far support, omit the last two far dispatches, preserving ping-pong parity. These are unvalidated quality hypotheses. No effect is deleted. The ordinary GPU path remains the fallback.
* [Reducer](experiments/phase69/report69.py) separates GPU producer and copy-scope timestamps, CPU transition/flush, submission, worker fence delay, submit-to-terminal request and readiness. Readiness starts after flush. Neither host waits nor shadow minus parent isolate bandwidth or device execution. No calibrated overlap or reliable energy. Report admission losses, per-head fallback, dispatch omissions, paired p95 and full-frame distributions. Reject incomplete or mismatched traces. Diagnostic readbacks check every output against an independent scalar neighborhood and require changing maps. Require observed actions to appear in diagnostics. Four images are a screen, insufficient for general quality. Phase 65 gates are luma PSNR ≥40 dB, block SSIM ≥.99, edge MAE ≤2, adjacent error change ≤1. Require actual changed work and ≥1 ms lower pooled and each round's p95 against the strongest passing GPU p95. No credit for shadow or hypothetical savings.
* [Offline results](../results/phase69_20261225T165619.798680Z/status.json) cover two CS 5.1 encoder compilations, patch application to six sample files and six changing synthetic OpenVINO Model.evaluate inputs. Zero discrepancies against NumPy, six deliberately corrupted outputs detected. No compiled C++ DLL, tile shader execution, NPU device validation or runtime race qualification. Phase 67 now locates MSBuild only on a build request so archived tests can run independently.

## Reproduce

Windows, project Python, CMake, [Visual Studio](https://visualstudio.microsoft.com/downloads/) 18 with v145 C++ tools and [Windows SDK](https://developer.microsoft.com/windows/downloads/windows-sdk/), existing Intel VRS-DoF tree per [Phase 66](PHASE66_REALISTIC_RASTER.md). Keep UI idle. Run from repository root.

```powershell
.\.venv\Scripts\python.exe -B research/experiments/phase69/suite69.py --offline
foreach ($n in 55,56,65,66,67,68,69) { .\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase$n }
.\.venv\Scripts\python.exe -B research/experiments/phase69/suite69.py
```

For the historical reduction append `--archive-app build/b66_2h752q65/Build` to the offline command only where the retained original logs and PNGs exist. The complete command builds sequentially, cools for 25 seconds before each guarded replay and stops on failure. Phase 69 follows successful Phase 68 qualification only. No link matrix repeat.

**Next decision.** Test the static far-pair reduction plus best ASSAO first as a combined GPU control before considering training. If that quality-passing opportunity is already below 1 ms p95, prioritize a larger replaceable pass. The CPU decision before lighting may arrive too early for even a tiny asynchronous graph. A named depth resource, projection, lens state, frame ID, queue ownership and explicit effect controls must be supplied by an authorized renderer or middleware. [Phase 64](PHASE64_TECHNOLOGY_AUDIT.md) found no universal external contract. GITS can inspect authorized traces. OptiScaler-style upscaler inputs do not confer control of earlier AO and DoF dispatches. Driver-supported VRS, shared heaps and fences require application activation. External window capture cannot retroactively remove those draws. No production changes.
