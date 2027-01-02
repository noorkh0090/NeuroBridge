# 80F — VALAR rendering presets and neural feasibility

**January 2, 2027.** Confirmed useful GPU work reduction in an integrated
Intel sample. No GPU + NPU win or commercial game claim. No gameplay default
changed. Keep dynamic quality experimental.

## Record and policy

[Later lifecycle evidence](../results/phase80d_20270102T073538.489401Z/summary.json)
supersedes the 80E hold. Re-reduction confirmed 64/64 hybrid results consumed,
62 positive events, two discarded, five size notifications including initialization,
focus lost and recovered, two generation changes, 68.05 °C maximum ACPI.
No repeat. [80E](PHASE_80E.md) remains valid for the earlier 720p pair
(+12.86/+9.52% versus full VRS, mean +11.21%, GPU span −10%, PS −22.3%).
SSIM .99618 for 2×2 and .99750 for 2×1. Do not pool with the new instrumentation.

[Passive policy](../docs/ENGINEERING_WORKFLOW.md#experiment-gates) supersedes
earlier thermal gate instructions for all application paths. No thermal waits,
cancellation, admission control or sensor requirements. No hardware changes.
[Session samples](../results/phase80f_20270102T074914.895822Z/observations.json)
include setup and drain. 199 periodic readings, ACPI zone TZ01, throttle
reasons 0, passive limit 100%. CPU core, package and CPU throttling unknown.
95 °C or a current alert remains an analysis flag. First native intact, full
and mixed reached 97.05 °C ACPI. Final controller session reached 96.05 °C.
Keep these affected timings separate. Other sessions have incomplete coverage.
No temperature-based causal attribution or efficiency conclusion.

## What ran

[80D prerequisites](PHASE_80D.md#reproduce), same pinned Intel VALAR b8630908
ModelViewer, Core Ultra 5 125H, Arc, 1080p60 desktop, 4096 sun shadow, very high
SSAO, bloom, DoF, hero and HUD. Same rail, 32 warm, 192 measured, 128 excluded
including four snapshot poses and drain. 35 cases, 6,720 matched Presents,
6,718 positive, two discards, zero unknown. Interval zero allows tearing.
Submissions and events cannot establish complete refreshes or input latency.

Initial interval-zero screens, in execution order. Entries are submissions/s
and mean GPU span ms. All full-rate controls matched intact RGB10 exactly.

| Scene | Intact | 1×1 | Mixed | 2×2 | 2×1 |
|---|---:|---:|---:|---:|---:|
| [1080](../results/phase80e_20270102T074404.150013Z/summary.json) |62.06 / 15.929*|88.50 / 11.217*|95.69 / 10.375*|94.11 / 10.526|94.11 / 10.549|
| [900](../results/phase80e_20270102T074528.435470Z/summary.json) |107.16 / 9.234|118.82 / 8.339|118.04 / 8.377|126.46 / 7.829|114.55 / 8.636|
| [720](../results/phase80e_20270102T074613.293723Z/summary.json) |151.85 / 6.496|152.51 / 6.475|155.43 / 6.343|162.90 / 6.053|151.99 / 6.486|

Starred cases were affected. The 62.06 outlier had p99 intervals 27.99 ms.
Use the [reverse confirmation](../results/phase80e_20270102T074737.653654Z/summary.json)
for direct comparison with intact 1080 at 91.53/s, 10.833 ms. Selected
images reproduced exactly across orders. The following gains include all
work and use observed rates. The endpoints are short blocks, not confidence bounds.

| Scene / rate | Full → selected /s | GPU ms | Gain vs full | vs intact 1080 | Mean / p95 event age ms | Return p95/p99 ms |
|---|---:|---:|---:|---:|---:|---:|
|1080 mixed|92.52 → 97.66|10.161|5.56%|6.70%|11.47 / 12.26|11.08 / 11.41|
|900 2×2|119.42 → 125.94|7.846|5.46%|37.59%|8.99 / 9.64|8.62 / 8.87|
|720 2×2|153.18 → 155.03|6.350|1.20%|69.37%|7.40 / 7.97|6.95 / 7.99|

The 720 full control had 7.30 ms mean age and 7.35 ms p99 interval.
720 savings varied substantially despite repeatable invocation reductions.
The 900 mixed screen lost 0.66% versus full. No universal mixed advantage.

**Work attribution.** 8×8 Tier 2 image, same direct queue UAV → shading-rate
source, override for opaque environment, then unbind/reset before hero,
transparency and UI. Three query segments reconcile with total scene PS.
Reverse opaque invocations 2,535,589 → 1,860,912 at 1080, 1,827,148 →
1,244,299 at 900 and 1,228,952 → 857,723 at 720. Total PS saved
19.9/23.7/22.3%. Post-opaque counts remained 188713/137172/93514.
Pose 1 mixed tile counts (1×1, 1×2, 2×1, 2×2) were 17948/3215/2958/8279,
12916/2163/1912/5609 and 8417/1362/1257/3364. Cut and 900 partial row stayed
full. Snapshots are not all-frame distributions. Reverse SSAO preparation
including classifier cost .388/.273/.181 ms vs .374/.263/.170 full.
These deltas include variance, not a standalone classifier measurement.

**Quality.** Against same-size full, mixed SSIM .99782/.99808/.99841
versus selective 2×2 .99454/.99549/.99618. Mixed adjacent luma error
change .385/.360/.318 vs .697/.638/.594. 1080 2×2 failed pose 20
(39.75 dB below 40). 900 and 720 coarse SSIM versus native .94661 and
.88965. Title retained. [900 crops](../results/phase80e_20270102T074528.435470Z/crops.png)
and [720 crops](../results/phase80e_20270102T074613.293723Z/crops.png)
show native, intact, full, mixed, coarse, half. Four poses and two adjacent
differences do not qualify long-motion stability. [Assets](PHASE_80C.md).

## Presentation and budget feedback

[Queue trials](../results/phase80e_20270102T074914.895822Z/summary.json).
Each cell gives original → maximum latency one. Age includes admission.

| Mode | Submit/s | Mean age ms | p95 age ms | Mean admission ms | p99 interval ms |
|---|---:|---:|---:|---:|---:|
|1080 mixed unsynced|101.43 → 90.61|10.99 → 12.25|11.71 → 13.10|0 → 1.28|10.80 → 12.68|
|1080 mixed sync|60.01 → 59.99|55.75 → 23.00|56.27 → 23.61|0 → 6.44|17.77 → 18.15|
|900 coarse unsynced|130.31 → 121.04|8.56 → 9.25|9.09 → 9.84|0 → 1.03|8.95 → 9.16|
|900 coarse sync|59.99 → 60.00|58.02 → 25.28|58.49 → 25.77|0 → 8.70|17.88 → 17.97|

Previously outstanding work averaged one → zero. Waitable sync cut mean
age 58.75/56.44% with slightly worse interval tails. Keep original unsynced.
GPU timestamp spans include queue bubbles, especially the scene-to-UI gap.

[Original feedback](../results/phase80e_20270102T074834.496943Z/summary.json)
stayed full for all 576 measured frames at 30/45/60 targets, 91.09/94.07/92.10
submissions/s. No frame cap. Replaying original synchronized queue traces
uncovered two false downgrades each. Requiring actual synchronized period
pressure (>102% of budget) fixed these stable traces. [First live sync](../results/phase80e_20270102T075348.671871Z/summary.json)
also encountered genuine slow starts and later misses, choosing full/mixed/coarse
for 2/32/158 frames. Revision 2 excludes warm-up, caps automatic reductions
at mixed for 1080 and untested 864, and permits recovery on sustained scene
headroom under refresh stalls. [Live revision 2](../results/phase80e_20270102T122951.327962Z/summary.json)
selected full/mixed for 54/138 with one transition, 59.39/s, 44.95 ms mean
age. Affected, no speed claim. Fixed scene resources throughout. Recovery,
32-update dwell, jitter resistance and all target transitions tested separately
in CPU checks. No live recovery proof. Explicit 1080 coarse remains diagnostic.

## Four-filter ceiling

![Difficult regions in the seven paths listed below](../results/phase80f_20270102T074914.895822Z/filters.png)

[Oracle scores](../results/phase80f_20270102T074914.895822Z/oracle.json).
Four held-out rail positions, disjoint from gain calibration. Columns in image
order. Temporal MAE over poses 0→1 and 1→2. Edge MAE uses reference Canny
pixels, texture MAE uses high absolute Laplacian. Foliage and diagonal fabric
still lose fine structure. Old EASU rail used 64 measured frames vs 192,
same modulo-32 poses. Its corresponding 720 host differs by ≤.00027 mean
RGB8 codes from the new host. Gain rail host matched exactly.

| Filter | SSIM | RGB dB | Edge MAE | Texture MAE | Temporal |
|---|---:|---:|---:|---:|---:|
|Native|1|exact|0|0|0|
|900 host|.94999|30.28|11.31|14.51|4.37|
|720 host|.89184|26.91|14.24|18.49|6.39|
|720 EASU|.89244|27.05|14.00|18.04|6.32|
|720 learned gain|.89115|26.93|14.19|18.62|6.36|
|Oracle with blur|.89427|27.17|13.77|17.72|6.27|
|Oracle with EASU|.89506|27.15|13.87|17.42|6.28|

[Solver](experiments/phase80f/oracle80f.py) enumerates all nonempty faces
of the convex simplex, fitting the current native RGB reference independently
per 12×12 output tile. Host, horizontal and vertical high boost, plus Gaussian
or actual EASU. First four rows of tiles untouched. Exact continuous RGB SSE
ceiling before rounding for these display-space banks only, not an SSIM
optimum or upper bound on pre-resolve temporal reconstruction. Both oracles
depend on native pixels. EASU bank would need both responses.

**Reject training this head.** Best observed SSIM closes 5.5% of the gap.
Even perfect depth-conditioned weights would be limited by this bank.
80D depth features to four FP16 logits at 160×90 would move 115,200 B
each way per frame, 13.82 MB/s logical at 60. Earlier head had about
3.1 ms mean terminal slack at composition and 0/384 hits before shading.
New execution time and physical traffic unknown. Preserve GPU fallback and
same-frame ownership. No neural execution in 80F. Next test an offline
pre-resolve temporal ceiling with jittered samples, validated motion and
disocclusion rejection before proposing an NPU. It must beat host 900
quality per unit of full-frame cost.

## Proposed host presets and reproduction

- Native Optimized — 1080 mixed, no scaling, waitable sync for 60 Hz.
- Ultra Quality — 900 host mixed for detail. No measured speed edge over full 900.
- Balanced — 900 host selective 2×2, waitable sync for 60 Hz. Best lower-cost compromise.
- Performance — 720 host selective 2×2, original unsynced. Quality and pacing tradeoffs.
- Adaptive — native first, retired-frame feedback, experimental. 864 is an optional
  internal scale. No game resolution menu dependency. Waitable feedback needs validation.

Only the first and third have direct synchronized queue tests. Shortest route is
an authorized D3D12 forward renderer with early depth, compatible lens, opaque
draw isolation and its own DXGI chain. External capture cannot change past shading.

~~~powershell
.\nb.cmd research80e screen 1920
.\nb.cmd research80e screen 1600
.\nb.cmd research80e screen 1280
.\nb.cmd research80f confirm
.\nb.cmd research80f budget
.\nb.cmd research80f queues
.\nb.cmd research80f refresh
~~~

Run individually on the owned fixture. Latest code uses revision 2 for budget
and refresh. Retain original measurements. Raw traces stay under build/phase80e_*.
Use the [80E reducer](PHASE_80E.md#validation-and-next-safe-run) per printed
directory, passing native screen/0 only for unsynchronized matched comparisons.
For the existing local archive run this from a fresh destination:

~~~powershell
.\.venv\Scripts\python.exe -B research/experiments/phase80f/oracle80f.py build/phase80e_20270102T074404.150013Z/0 build/phase80e_20270102T074528.435470Z/0 build/phase80e_20270102T074613.293723Z/0 build/phase80c_20270101T162035.997415Z/3 build/phase80d_20270101T192152.548139Z/3 build/oracle-review
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase80f
~~~

Release builds passed for native capture, presentation, fused color, runtime63,
source60 and VALAR. 342 Python tests across 30 groups passed, plus check80e
native CPU checks. No commercial games, production promotion or automatic merge.
