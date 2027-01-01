# Phase 38 memory traffic audit

Reference d8953ef. Follow one external RGB24 frame with one successful
publication, admission, retirement and submission. Let N = W × H input
pixels and M = 4N output pixels. Values below are logical bytes read plus
written. Count one sweep of each named source and destination, even for
interpolation. Exclude table and coefficient reads, cache lines, row padding,
hidden allocations, internal model traffic and OS composition. For a real
session scale each row by its own operation count. Replacements and drops
can consume work without producing a submission.

## Ownership and traffic

Packed host HWC strides are (W × C × s, C × s, s) bytes for C channels
of s bytes each. Use 2W and 2H for high resolution. Single planes have
row stride width × s. FP32 NCHW luma tensors [1,1,H,W] have strides
(4N,4N,4W,4), substituting M and 2W on output. These are application
views. No assertion is made about plugin backing layouts.

| Boundary and source → destination | Bytes | Ownership, synchronization and alternatives |
|---|---:|---|
| [WGC capture](../experiments/native/cpp/window_capture.cpp) BGRA8 → D3D11 staging | 8N | Two pool surfaces, one reusable staging texture. CopySubresourceRegion precedes blocking Map. GPU layout opaque. |
| Staging → native RGB8 | 7N | Read mapped RowPitch × H before Unmap, pack contiguous rows, release surface. Direct BGR has identical payload. |
| RGB8 → input mapping → [Python](../experiments/08_live_upscaling.py) slot BGR8 | 6N + 6N | Single latest publication. Mutex protects copy and acknowledgement. RGB reversal is part of the second copy. Direct BGR still copies to independent storage. |
| [Preprocess](../experiments/05_image_upscaling.py) BGR8 → float BGR → float YCbCr | 15N + 24N | Two slot arrays. Preserve BT.601 range and coefficients. |
| Extract Y and mix CbCr | 8N + 16N | Reads selected channels from interleaved 12-byte pixels. Writes contiguous FP32 tensor and packed two-channel chroma. |
| [A0 inference](../experiments/07_async_upscaling.py) | 4N + 4M | Count one logical input read and output write. Requests bind once. Retain buffers through callback and terminal confirmation before FIFO retirement. Actual copies unknown. |
| Cubic FP32 chroma resize | 8N + 8M | Preallocated, distinct low and high CbCr. Preserve interpolation before reconstruction. |
| Multiply and LUT | 5M + 5M | Output Y → rounded saturated byte → normalized FP32. Removing byte rounding changes the image. |
| Merge and transform | 24M + 24M | FP32 luma and chroma → three-channel YCbCr → float BGR. |
| Add zero with CV_8U destination | 15M | Performs final rounding and saturation into packed BGR8. |
| Output slot → shared BGR8 → [presenter](../experiments/native/cpp/window_present.cpp) private BGR8 | 6M + 6M | Producer and consumer hold the output mutex during each copy. Slot reuse follows publication attempt. Acknowledgement allows replacement while presenter owns its private frame. |
| BGR8 → BGRA8 → back buffer | 7M + 8M | Reusable CPU expansion, then UpdateSubresource. DXGI capacity wait and Present return cannot establish upload completion or physical display. |

The staged paths, mailbox copies, model ports and final upload are required
by current ownership contracts. Removing one requires new synchronization
and compatibility evidence. Integrated RAM does not prove zero-copy.
Fixed host image payload outside slots is 76N + 120 bytes including
3N native capture, 3N and 3M mailbox payloads, 7M presenter arrays,
two 15N validation pairs and 56/64-byte headers. This is 17,510,520 or
39,398,520 bytes. The two reference snapshots each cost 30N copy traffic
once, outside steady-state accounting. Add the 1024-byte shared LUT and
786,432-byte trace ring separately. Texture payload estimates are 8N pool,
4N staging and 8M swap chain before padding. Optional screenshots, Python
objects, runtime allocations and OpenCV internal scratch are excluded.

## Isolated candidate

The control has 24N bytes of low floats, 24M bytes of high floats, 3M pixels
and 20N tensors. High chroma and low chroma occupy disjoint parts of the
future BGR destination. Normalized luma reuses expired low chroma and
byte luma aliases pixels before final conversion. There is no extra
full-image allocation per frame in the explicit control.

[AVX2/FMA reconstruction](experiments/fused_color.cpp) consumes contiguous
luma and resized CbCr directly, gathers the original 256-entry LUT, evaluates
the original matrix in nested FP32 multiply-add order, clamps and packs
BGR directly. The [wrapper shared since Phase 39](../experiments/08_live_upscaling.py) retains the cubic
resize, aliases low chroma over expired low BGR after preprocessing and
uses separate high chroma. A small synthetic transform probe showed
different final float lanes with OpenCV 5.1.0. Preserve the final 16 pixels
through the control operations using expired low YCbCr scratch. The kernel
requires round-to-nearest and finite model-range luma. It consumes 15M
bytes after resize plus 58 × 16 bytes for the tail correction in the
traffic model. No strip resizing, color approximation or new inference
binding. The old scratch-only candidate saved allocation but retained
the 73M passes. Its savings cannot be added to fusion.

| Input / path | Workspace excluding source | Q1 with source | Q2 with sources | Post bytes | Total bytes/frame | GB/s at 30 / 45 / 60 |
|---|---:|---:|---:|---:|---:|---|
| 640 control | 35,020,800 | 35,712,000 | 71,424,000 | 76,492,800 | 126,720,000 | 3.802 / 5.702 / 7.603 |
| 640 fused | 20,275,200 | 20,966,400 | 41,932,800 | 23,040,928 | 73,268,128 | 2.198 / 3.297 / 4.396 |
| 960 control | 78,796,800 | 80,352,000 | 160,704,000 | 172,108,800 | 285,120,000 | 8.554 / 12.830 / 17.107 |
| 960 fused | 45,619,200 | 47,174,400 | 94,348,800 | 51,840,928 | 164,852,128 | 4.946 / 7.418 / 9.891 |

Workspace falls 42.11%. Estimated postprocessing traffic falls about
69.88% and whole-path traffic 42.18%. These figures cannot establish
physical bandwidth, CPU time or useful FPS. Gather cost, OpenCV dispatch,
threading and instruction order remain relevant. See [results](../docs/BENCHMARKS.md#phase-38-color-fusion).
