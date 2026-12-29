# Decisive experiments after Phase 64

[Phase 78A](PHASE78A_EXTERNAL.md) prioritizes isolating preview composition.
Keep Sharp as the control. Resolve the outstanding [launcher checks](TEST_HANDOFF.md)
before manual gaming. No current-frame depth work is scheduled.

[Phase 76 upstream pacing](PHASE76_UPSTREAM_PACING.md) separates pre-draw source
control from external-only preview limits. See the [handoff](TEST_HANDOFF.md).

[Phase 75 preview pacing](PHASE75_DISPLAY_PACING.md) compares measured OS display
events against the same-session Phase 74 controls. See the [handoff](TEST_HANDOFF.md).

[Phase 74 Sharp isolation](PHASE74_BACKPRESSURE.md) supersedes the queue screen for
external scheduling decisions. Keep current-frame depth offload paused.

**[Phase 72](PHASE72_CONTROLLED_VALIDATION.md)** completed the isolated Bistro matrix.
Use low ASSAO without blur plus reduced far blur and tile rejection as the measured
GPU control. Stop depth offload work. Current-frame results missed both decisions.
Punctual lighting has lab headroom but needs renderer inputs. Prioritize the external
queue experiment below for deployment. Keep the background comparison separate.

**[Phase 71 evidence](PHASE71_LIGHTING.md).** The Phase 68 renderer replay completed.
Keep low unblurred ASSAO as the provisional GPU control. A CPU package emergency
interrupted the larger matrix. Resume only with a fresh safe check. Measure the
punctual and cube-shadow ablations before proposing a replacement. Hold off on
coarse clustered masks for these broad lights. The external queue study below
remains the deployment-relevant alternative.

Planning only. No workload was run in Phase 64. See the [audit](PHASE64_TECHNOLOGY_AUDIT.md), [alternatives](ARCHITECTURE_REASSESSMENT.md) and [experiment gates](../docs/ENGINEERING_WORKFLOW.md). No game, interceptor or additional installation is authorized by this document.

## 1. Partially measured — locate the upstream queue

[Phase 73](PHASE73_UPSTREAM_QUEUE.md) stopped on an emergency before Sharp
latency 1. Keep the first-pass measurements separate. The playback observer
control had thin ETW coverage and variable decoder load. Establish a clean
observer comparison and repeat the split screen before confirmation. Include
the pre-render wait when interpreting latency. Keep Phase 72 depth work paused.

**Question.** Does reducing outstanding source Presents move the roughly 81 ms between source Present return and callback under pressure? The user cannot impose this change on arbitrary games. This is a diagnostic intervention in the owned source only.

1. Preserve the Phase 62 distributed-light sequence, sample count, 720p client, 1080p preview, adapter, display refresh, window placement, output presentation policy and source Present arguments. Record driver, OS, HAGS, VRR and observed presentation mode without modifying system settings. Keep native 1080p and 720p no-capture controls. Verify the actual source GPU duration and renderer FPS every block.
2. Establish observer cost first. Pair observer off/on for native 720p and Sharp play. Use an available authorized PresentMon ETW collector externally, recording version, process and swap-chain addresses, QPC units, frame type, displayed/discarded status, presentation mode and lost events. No elevation. If unavailable, keep source-only and marked measurements distinct and leave displayed outcomes unknown. Do not change play instrumentation. Reject a collector that changes paired frame time beyond control variation.
3. Use identical waitable source chains with queue limits three and one. Wait for a render opportunity before starting each new source frame. Keep a separate original non-waitable reference because the flag itself can change behavior. Compare source only, WGC latest-frame drain, then Sharp with the same preview. No NPU in this first cut. Hold preview depth fixed. Use a later independent preview-depth sweep only if justified.
4. Match forward/reverse pairs, randomize starting phase, exclude compilation and settling, bound each observation, allow drain and at least 25 s between cases. Begin with one short screen. Stop on emergency, failed safety, cancellation, device loss or execution failure. Do not retry automatically. Seek at least three complete alternating pairs only when safe. Report each pair and variation. No pooled winner from a truncated order.
5. Keep an independent marked research cohort to match image IDs. Separate source draw, GPU timestamp span, Present entry/return, observed GPU completion when supported, compositor display event, WGC callback/dequeue, accepted copy completion and preview return. Use common-clock calibration and validate IDs and ordering. Match ETW to processes and chains before inferring anything. ETW alone cannot prove pixel identity across swap chains. Never infer physical input latency. Track missing source IDs, skipped frames, lost diagnostic markers and trace loss separately.
6. Report useful unique frame rate, source and preview pacing including p50/p95/p99 with counts, successful-frame age and coverage, incomplete cases, GPU clock and package energy per useful frame where credible. Compare matched native quality and source rate. An older-frame filter can improve reported latency merely by dropping more frames.

**Decision.** Prefer a queue explanation only if reducing depth repeatedly lowers pre-callback age beyond same-setting spread and corresponding queue or completion evidence moves with it. A smaller age achieved by starving the renderer is a tradeoff. If callback still trails completion, compare WGC pool two versus four in drain-only operation. If already late in drain-only and no supported source-independent control fixes it, suspend continuous external reconstruction. If drain is prompt and preview reintroduces lag, isolate accepted-copy fencing, then swap-chain occupancy. Only after fixing delivery revisit Q2 and the nonblocking adviser. A result requiring source cooperation is not a product fix.

## 2. Optional future work — calibration-only quality selector

Use independent matched clips and held-out scenes. Before training, check whether settings chosen by a blinded observer improve the rendering/quality frontier over manual presets and cheap GPU rules. Reject if no such headroom exists. Charge capture, feature extraction and inference to calibration, then measure playback with the scaler closed. Require incremental benefit over identical GPU inference, including run-to-run variability and energy.

## 3. Raster opportunity ceiling, separate lab track

[Phase 70](PHASE70_OFFLOAD_SCREEN.md) extends the [depth screen](PHASE69_PARALLEL_DEPTH.md) with combined GPU controls. Build tools are restored. The passive emergency check stopped qualification before launch. If the paired hybrid misses the 1 ms p95 gate, retire AO/DoF tuning and isolate lighting cost inside the owned renderer before considering any new model.

[Phase 66](PHASE66_REALISTIC_RASTER.md) found more headroom on Bistro with
material-aware Tier 1. Next compare against a quality-matched material and
DoF control, verify pass deletion and measure a same-renderer oracle before
training. The external queue study remains pending.

**Prioritized and tested in [Phase 65](PHASE65_RASTER_FEASIBILITY.md).** The two
1080p scenes missed both gates. Keep training on hold. Before any further VRS
integration, profile an authorized pixel-bound raster pass with an established
GPU-only baseline. Repeat deletion first and stop if the recoverable p95 is
below 1 ms. The external queue experiment remains pending.

Use an authorized raster sample with an expensive pixel pass. Measure native, pass deletion, full-rate image overhead, fixed coarse rates, GPU-only VALAR LP, and offline oracle. Count pixel shader invocations and GPU pass timestamps separately. Check text, disocclusion, motion and temporal stability. Preserve the Phase 54 rejection gate of at least 1 ms p95 opportunity from deletion and at least 1 ms over the best quality-matched GPU heuristic for the oracle before considering NPU training. Report paired per-run differences. Include guidance availability, transfers and missed deadlines in any later comparison. Reject an architecture with no authorized deployment route even if the lab win is real.
