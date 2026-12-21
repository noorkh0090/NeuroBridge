# Phase 62 — Neural guidance under rendering pressure

**Do not promote a candidate or start game trials.** The 720p renderer delivered 43.9 source Presents/s with 22.21 ms source GPU time. The external path submitted at most 17 distinct frames in any 1.8 s distributed-light block. Even discarded frames incurred a synchronous diagnostic copy. Solve that measurement problem before increasing model complexity.

## Reproduce

Baseline `98892c15eec9dfaa24ef87cd8611770d14b6835a`, local tag `phase61-baseline`, isolated branch `research/phase62-neural-models`. Run `.\nb.cmd research62` from the root on an interactive Windows desktop with the existing venv, SDK, MSVC and OpenVINO. No game or runtime setting changes. The [runner](experiments/phase62/suite62.py) builds Release, fits the heads, verifies devices, captures only its independent child HWND and writes a new timestamped directory. Ctrl+C takes effect at Python boundaries. Existing native and Python watchdogs apply with 25 seconds between cases.

Development used the command for [verification and the first 68 blocks](../results/phase62_20261221T054537.112562Z/), then added the [distributed-light comparison](../results/phase62_20261221T055141.479563Z/) after checking actual GPU costs. That separate follow-up used the same runner with `run(("distributed",))` after cooldown. Both are now sequenced in one command. **Partial hardware evidence.** After 12 more blocks the source reported `Source emergency` during the reverse C block. The parent recorded `Window closed`. Source checks require a valid safe ACPI sample. The failing value was not exported. Parent zone samples peaked at 92.05 °C in that case. No retry or threshold change. No claim of complete qualification.

## Rendering and measurements

The [courtyard](experiments/phase62/courtyard.hlsl) traces fluted columns, capitals, beams and patterned stone, normal-based lighting and shadow rays with foreground vegetation, a fast occluder, moving camera, cuts and the Phase 60 HUD. Light keeps the earlier layered scene. Medium uses one sample with nominal 60 Hz pacing. Heavy uses four subpixel samples with no limiter. Both 720p and 1080p still approached 60 Hz at four samples (4.21 and 8.38 ms GPU). The first 720p block spent 16.33 ms inside source Present. This control was presentation-limited. The follow-up uses 25 stratified subpixel and area-light samples for edge coverage and penumbrae. This is an expensive supersampling reference, without idle loops or artificial waits. Both free-running configurations use the same D3D11 source and unpaced Present. They represent synthetic rendering costs, not game predictions.

Forward and reverse runs with seeded random launch offsets, 250 ms settling, 1.8 s measured, 100 ms drain. Phase 61 WGC interval 4 ms, pool four, three preview buffers. Same scene sequence by frame index, different start phase and frame count per run. Source GPU timestamps include scheduling gaps. Ratio of summed source GPU durations to window duration was .97 at 720p and 1.01 at 1080p in the distributed control. Whole-frame boundary effects can exceed one. The 2.22× time ratio for 2.25× pixels and nearly continuous GPU work support a GPU bottleneck.

### Unpaced distributed-light first pass only

Unique submissions count matching source IDs through drain. Times in ms start at source Present entry. Callback is WGC arrival. Total ends at nonblocking preview Present return. Percentiles condition on successful submissions. No scanout inference. Small samples preclude stable tails or 1% lows.

| Path | Source FPS | GPU ms | Unique/source | Callback | Request | Total mean / p50 / p95 |
|---|---:|---:|---:|---:|---:|---:|
| Native 1080 |20.6|49.21|—/37|—|—|—|
| Native 720 |43.9|22.21|—/79|—|—|—|
| Sharp |44.4|22.28|0/80|116.2|—|—|
| Steep |43.3|22.13|7/78|63.1|—|112 / 101 / 155|
| GPU A |42.2|22.30|11/76|62.4|—|105 / 104 / 115|
| NPU A |42.2|22.60|5/76|62.8|2.31|126 / 128 / 142|
| NPU B |43.3|22.31|8/78|60.6|2.39|136 / 129 / 174|
| NPU C |42.8|21.94|5/77|63.2|2.37|143 / 142 / 189|
| NPU D |42.2|22.12|17/76|54.0|1.96|74 / 63 / 130|
| NPU E |43.3|21.89|8/78|60.8|2.27|132 / 125 / 209|

D reversed to 10/72 and 149.94 ms, E to 4/78 and 120.69 ms. Reject any apparent D win. Sharp saw 69 of 80, superseded 52 and expired 17. The [capture loop](experiments/phase59/delivery.cpp) still copies the marker and waits on the D3D11 fence for each rejected surface. Dropped-frame marker plus wait averaged **19.38–25.11 ms** across the first pass, longer than the 16.67 ms admission age limit. This can keep the consumer behind. It does not establish why the compositor delivered late. No full-image CPU readback in timed capture. Source submission through callback can include source queue depth and rendering. No evidence isolating bandwidth or power as the cause.

### Lower-pressure controls

Pooled successful total mean ms, then unique/source across two blocks. No stage combinations were promoted.

| Path | Light | Medium | Four samples |
|---|---|---|---|
| Native 1080 / 720 FPS |58.9 / 59.2|59.4 / 59.4|59.2 / 59.4|
| Sharp |9.85 191/205|11.64 199/205|13.79 161/207|
| Steep |11.02 192/209|11.52 196/204|14.00 182/200|
| GPU A |11.56 191/202|10.95 193/206|14.50 196/216|
| A |12.87 191/203|13.06 185/210|17.61 174/198|
| B |12.70 197/203|14.31 197/209|15.83 206/216|
| C |13.01 196/205|14.22 202/205|16.06 198/207|
| D |13.51 191/205|13.38 196/205|16.40 191/207|
| E |11.75 186/206|12.51 195/207|16.17 200/216|

Separate four-sample A screen, mean / p95 ms and delivery. Q1 16.67 / 22.79 and 190/217, independent Q2 15.54 / 16.78 and 210/216, preview queue limit one 15.48 / 19.50 and 210/216, GPU fence 15.86 / 21.86 and 200/216. Both fence replays matched exactly. [Bindings](experiments/phase62/guide62.cpp) retain separate compiled requests, shared FP16 heap views and texture lanes through ordered retirement. Q2 and queue limiting were tested separately. No joint or saturated scheduling claim.

Each raw.json.gz holds original timestamps, ID traces, sample telemetry and compile records. comparison.json lists per-block mean/p50/p95/p99 arrays, source intervals over 33.33 ms, inverse mean worst 1% interval for at least 100 intervals (still noisy), CPU process time including setup around capture, peak sampled working set and approximate package joules per useful submission. Raw hz=60 is the reference cadence, source_rate=0 denotes free-running. Parent memory reached 638 MB in the first distributed pass. Optional telemetry coverage was insufficient for energy ranking. Very short CPU measurements are quantized. Performance arrays exclude failed blocks and mark incomplete cases.

## Model and quality findings

[Models](experiments/phase62/models62.py) share Phase 61's GPU feature packing, four FP16 planes at 160×90, 115,200 bytes each direction and fused GPU coordinate interpolation. These are logical sizes. No physical zero-copy claim. A retains its original ridge readout. B adds fixed 3×3 context, center and contrast channels. C learns shared auxiliary projections for X/Y detail, smoothing, steep edges, teacher confidence and peak contrast, then a joint filter head in one graph. Contrast is a HUD proxy, without text labels. D learns a residual on A's filter scores, algebraically folded into B's readout. It cannot synthesize missing RGB texture. E distills axis preferences to a three-filter basis excluding diagonal steepening.

B–E fit closed-form ridge heads using rasterized polygons 6200–6215, teacher targets from four reference filter errors. Validation 6300–6303, separate tests below. No random model or long training. Forward MAC estimates include stored zeros. Intermediate bytes sum FP16 hidden outputs before compiler fusion. MAC/B divides by logical I/O only. Isolated latency means use eight warm requests on one grove feature tensor per explicit GPU.0 and NPU.0. Different from shared live request times. Only A has a full GPU shader counterpart.

| Model | Parameters | MMAC | MAC/B | Hidden bytes | GPU / NPU ms | GPU / NPU compile ms |
|---|---:|---:|---:|---:|---:|---:|
| A |64|.92|4|230400|.073 / .535|1815 / 113|
| B |1856|26.73|116|921600|.131 / .657|1006 / 77|
| C |1928|27.76|120.5|1094400|.148 / .925|1026 / 76|
| D |1856|26.73|116|921600|.130 / .635|66 / 92|
| E |64|.92|4|230400|.066 / .631|46 / 99|

Compile order and caching uncontrolled. Maximum FP16 score error against independent NumPy was .001221. [Mixed PTQ](experiments/phase62/precision62.py) quantized B's context layer only. Both advertise INT8. GPU runtime reported u8 context and f16 outer convolutions, NPU omitted per-op precision. Error .0078125 and means about .22 / .71 ms. No speedup or proof of native NPU INT8. QAT would require retraining with quantized activations and aligned held-out validation. Defer until the FP16 architecture wins.

Three changing frames per scene. Mean grayscale PSNR / block SSIM / temporal error MAE, same Phase 61 definitions. Lossless frame-1 crops at 3× nearest magnification in the first folder. Grove is procedural, canyon and Chelsea use [permitted references](../artifacts/espcn_x2/quality/sources.json).

| Path | Grove | Canyon | Chelsea |
|---|---|---|---|
| Sharp |26.243/.9252/4.949|21.514/.7581/21.982|34.073/.9320/4.597|
| Steep |26.067/.9236/4.800|21.647/.7705/21.561|34.097/.9338/4.583|
| A GPU and NPU |26.250/.9252/4.962|21.491/.7566/22.045|34.072/.9319/4.597|
| B |26.253/.9252/4.963|21.478/.7556/22.082|34.067/.9318/4.598|
| C |26.253/.9252/4.963|21.477/.7555/22.086|34.066/.9318/4.599|
| D |26.253/.9252/4.963|21.477/.7556/22.085|34.067/.9318/4.599|
| E |26.261/.9253/4.972|21.478/.7552/22.089|34.055/.9315/4.605|

C HUD/wire/foliage MAE 5.579/3.927/2.586 versus Sharp 5.569/3.908/2.578. No convincing gain. The compact interface loses edge phase. **Next** test a bounded marker-copy ring with deferred fence retirement against the blocking trace, holding the renderer fixed. Only after recovery consider learning subpixel edge phase from directional samples with separately supervised text masks. Do not increase neural latency merely to hit 3–5 ms.

Software verification ran 49 tests including previous paths.

```powershell
foreach($n in 62,61,60,59,58,57,56,55,54){$file=if ($n -eq 54){'test_suite.py'}else{"test_suite$n.py"}; .venv\Scripts\python.exe -B "research/experiments/phase$n/$file"; if ($LASTEXITCODE){exit 1}}
```
