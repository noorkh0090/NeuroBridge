# Temporal recording and feasibility contract

See [results, commands and decision](../../PHASE_81A.md). This isolated
adapter needs a cooperating VALAR build. Desktop capture cannot expose
these inputs. No frame generation or runtime NPU change.

## Alignment and ownership

[Session extension](capture.inc) and [host anchors](capture81.py) patch
only the private copy. Use [pinned VALAR](https://github.com/GameTechDev/VALAR/tree/b863090801b4a2d0e405b6c7ca2c980de610d547).
W × H means the active render size. Each viewer owns its device, direct
queue, render textures and swap chain. The readback buffer is 48 MiB,
reused only after the graphics context finishes. Warm 32 frames, time
frames 32–95 without plane copies, then capture the matching poses at
96–159. The second pass includes an explicit GPU wait, mapping and disk
writes. Its frames are ineligible for timing. No elapsed-time animation.
Each tap uses host transitions to COPY_SOURCE and a COPY_DEST readback
allocation. Subsequent consumers use the same tracker. Preserve existing
scene Finish(true), native HUD, observer drain and exit permits.

| Stage in VALAR | Format and meaning | Boundary |
|---|---|---|
| Core/Camera.cpp Update, ModelViewer::Update | View, projection, VP, previous VP × inverse current VP in MiniEngine notation. CSV row vectors, left multiplication. Reverse Z, near 1, far 10000 | Previous VP is preceding row within each valid history |
| Core/TemporalEffects.cpp Update | Eight Halton viewport offsets in source pixels, top left, positive down, no projection jitter | Known before raster. Cuts clear both history buffers |
| Core/BufferManager.cpp, SSAO::Render | Scene D32_FLOAT, normalized linear distance R16_UNORM over R16_TYPELESS, W × H ping-pong | After depth preparation. Previous plane from previous frame |
| ModelViewer::RenderScene and Core/MotionBlur.cpp GenerateCameraVelocityBuffer | Opaque, sky and transparent combined R11G11B10_FLOAT linear HDR. R32_UINT velocity packed 10/10/12 | Immediately before ResolveImage, GPU mark 2. No independent reactive channel or object velocities |
| TemporalEffects::ApplyTemporalAA and SharpenImage | Two RGBA16F histories with premultiplied confidence, then R11G11B10_FLOAT resolved scene | Read previous SRV and write current UAV. Capture resolved scene before particles and DoF. Histories remain host-owned |
| GameCore.cpp and PostEffects::Render | Fixed exposure, post-FX linear display color R11G11B10_FLOAT | Mark 3 ends scene before post. Capture unscaled SDR only in bypass arm |
| Core/Display.cpp PreparePresentSDR | Display R10G10B10A2_UNORM, sRGB, ignore alpha. Overlay RGBA8 at 1920×1080 | Marks 4–5 enclose composite. Last possible decision precedes recording. No physical-display inference |

The bare files are little endian, one planes.bin per arm. See
`capture81.planes` for order and [manifest](../../../results/phase81a_20270102T130115.416141Z/manifest.json)
for dimensions, bytes per element, SHA-256 and frame strides by file size / 64.
Pitch is ceil(width × bytes / 256) × 256. All offsets are 512-byte aligned.
The final metadata.txt column is the record stride. All other columns
match [camera.csv](../../../results/phase81a_20270102T130115.416141Z/camera.csv). Local ticks.txt
retains QPC, calibration and six GPU marks per frame. Raw JSON includes
PresentMon matching, exit and optional sensors. Captured timing and pose
identity are distinct. No training access to the native planes or UI.

[Replay](replay81.py) verifies camera products, IDs, jitter phases and
cross-arm depth, color and vector equality. Invert PixelPacking_Velocity.hlsli
with half exponents and scale 32768 for XY and 128 for Z. Shader
CameraVelocityCS.hlsl uses pixel centers and current-to-previous displacement,
excluding viewport offset. Add previous minus current jitter to sample
previous raw depth. The optical axis test uses a known row-vector translation.
The recorded validation projects every ninth pixel, compares velocities below
250 pixels per component and rejects p99 component errors above 1.6 px or
.00025 normalized depth. Reject a reversal or an uncorrected jitter control
beating correct alignment. Never bridge cuts or generation changes.

## Reconstruction, labels and training gate

The [causal baseline](temporal81.py) consumes **only** the 720 single
clip. It decodes tone-mapped source samples into display space. It aligns
a target pixel center to the known cycle mean and projects nearest-surface
depth directly to up to four earlier views in the same static scene. This
avoids accumulating quantized motion deltas. Reject out-of-bounds,
behind-camera and depth errors above max(.0003, .018 × projected depth).
Once rejected, deeper history is ineligible. Clip bicubic color to 3×3
current bounds. Weight samples by phase distance and luma clipping error.
Normalize with the current sample and apply bounded local sharpening.
Reset on gap, invalid motion, cut, size or generation change. Invalid
motion cannot seed the next history. This is an offline CPU feasibility
implementation with unmeasured runtime cost. SDR after DoF lacks the
information available to a pre-resolve HDR implementation.

For the oracle, project RGB target onto each candidate segment with
clamped least-squares weight. Cell versions fit one shared coefficient
by box-reducing numerator and denominator separately. Never feed targets
to the causal path. [Ablation](ablation81.py) also tests contrast across
the dominant Sobel axis. Temporal MAE is the change in signed luma error.
Motion error warps that error into the current view and excludes invalid
pixels. Canny edges, bright thin top-hat features, high-pass texture,
dark and highlight masks and Laplacian energy are proxies, without
material IDs or exact reflection, blur or disocclusion labels.
Exclude 48 top rows. Summaries average only frames containing each mask.

**If revisited** use fit tracks 0–1, validation 2 and tests 3–7, reset at
each eight-frame boundary and sample 60. Never split adjacent samples,
carry hidden state across rails, or tune on these now-reported tests. Add
a second independent scene before training. Use a new untouched final test.
Only 16 fit frames exist. No independent dynamic-object dataset or Torch
installation in this environment. No training run, curves or learned weights.

A reproducible proposed learner uses NCHW FP16 with eight causal features.
Box-reduce normalized current Y, local Y range, nearest linear Z, signed
XY velocity divided by 256, previous warped Y, absolute photometric error
and visibility fraction. Reset unavailable values to zero. Keep warp,
depth decisions, chroma and final blending on GPU. Use deterministic seed
81, normalize from fit only, train a clipped confidence against masked
Charbonnier RGB error plus 0.1 × motion-aligned change in signed luma
error (range 0–1, epsilon .001). Validate by trajectory, with edge and
reveal errors alongside signed SSIM recovery. Native frames supply loss
only. This contract would require alignment between pre-DoF features and
post-DoF targets, with explicit control for the host's separate TAA.

## Fixed graph alternatives

[Timing executable](probe81.cpp) has no bias or trained weights. The
scalar design runs 1×1 8→16, ReLU, padded 3×3 16→16, ReLU, 1×1 16→1.
The separate detail design runs 1×1 8→16, ReLU, 1×1 16→9. The GPU could
place a 3×3 luma residual for every 640×360 cell. No pixel shuffle in
the timed graph. Parameters below equal nominal MAC per cell. Count two
FLOPs per MAC, exclude activation, padding savings and GPU work.
Sizes are decimal MB of logical FP16 input + output at the stated grid.

| Option | Grid and channels | Weights / MMAC | MB | Input, deadline and tradeoff |
|---|---|---:|---:|---|
| Confidence | 160×90, 8→1 | 2448 / 35.25 | .2592 | Late color to composite. Tested scalar ceiling weak. Removes no pass |
| Blend weights | 320×180, 8→4 | 2496 / 143.77 | 1.3824 | Per-history logits after motion. GPU still gathers four taps. Untimed |
| Residual | 640×360, 8→9 pointwise | 272 / 62.67 | 7.8336 | Late color. Measured transfer-heavy, could avoid native shading only at quality parity |
| Motion-aware fusion | 320×180, 16→4 | 2624 / 151.14 | 2.304 | Add eight warped features. Untimed, cannot remove warp |
| Recurrent | 320×180, 16→9 | 2704 / 155.75 | 2.88 | Eight prior features plus current, eight updated plus gate. Untimed serial dependency, double-buffer state |
| Hybrid GPU kernels | 640×360, 8→1 | 2448 / 564.02 | 4.1472 | GPU spatial taps and NPU gating. Measured, too late |
| Early geometry-only | 320×180, 8→1 | 2448 / 141.00 | 1.0368 | Depth prepass to composite. No current texture features. Potential overlap only, test against GPU depth heuristics |

Unless marked pointwise, vary the stem and output counts on the scalar
trunk. At 60 Hz the scalar endpoints imply 15.55, 62.21 and 248.83 MB/s,
the residual 470.02 MB/s. Each 16-channel activation plane adds 32 bytes
per cell if materialized. These are estimates, without driver copies or
measured DDR traffic. The [binding](probe81.py) uses the existing
OpenVINO runtime, matching Intel LUID, offset-zero cross-adapter heaps,
tight strides and persistent async requests. Terminal waits isolate
latency. In runtime require distinct retained input/output slots, a GPU
producer fence, confirmed terminal completion and matching generation
and frame ID before consuming. Fall through to GPU on deadline. Recycle
only after final GPU use. No CPU fallback. FP16 endpoints verified on
two graphs only. Internal precision, INT8 calibration, layer fusion,
and physical sharing without copies remain unproven.

## Reference checks

- MiniEngine and VALAR Core/Shaders/TemporalBlendCS.hlsl ApplyTemporalBlend
  separate depth jitter from history motion. Compare [FSR2 rectification](https://github.com/GPUOpen-Effects/FidelityFX-FSR2/blob/master/src/ffx-fsr2-api/shaders/ffx_fsr2_accumulate.h)
  and [FSR3 mask guidance](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-upscaler/).
  Our local deviation test cannot replace engine transparency metadata.
- Local XeSS SDK 3.0.2 doc/xess_sr_developer_guide_english.md and
  [Streamline DLSS](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS.md)
  describe input conventions. Neither establishes access to proprietary weights.
- DirectMLSuperResolution.cpp RecordDispatch and AI-Upscaling-With-NPU
  bsrgan_helper.py are spatial references. RIFE IFNet.forward and IFRNet
  models/IFRNet.py warp two endpoints for interpolation. No future endpoint
  is available here. Compare [BasicVSR propagation](https://arxiv.org/abs/2012.02181)
  and [mobile neural supersampling](https://roy-zzz08.github.io/publication/yang-mnss-2023/yang-mnss-2023.pdf).
- OpenVINO 2026.5.1 zero_infer_request.cpp copy_tensor_with_optional_shape_view,
  npu_compiler VPU::ConvolutionOp::backInferTileInfo and VPUNN
  vpu_performance_model.h HWPerformanceModel separate potential copies,
  tiling and theoretical estimates from observed execution. Reused local
  Phase 55 heap and 80D request patterns. No external scripts or weights.
