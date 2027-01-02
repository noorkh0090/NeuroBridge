# Architecture

## Playable host adapter

[81B](../research/PHASE_81B.md) configures a private Godot project through
a viewport autoload. A temporary compositor callback verifies actual scene
and target sizes. The engine owns drawing and presentation. Neither WGC
nor inference is on that path. A separate VALAR replay tests learned
coefficients with GPU and NPU remote tensors and immediate invalid-history
fallback offline. The two experiments have different timing boundaries.

## Research-only temporal recording

[VALAR 81A](../research/experiments/phase81a/README.md) records pre-resolve
color, camera motion, linear depth and a separate TAA bypass. GPU work is
timed before the readback replay. Reference-assisted evaluation and isolated
OpenVINO timing run separately. None of these inputs are assumed available
in an external game window. See [decision](../research/PHASE_81A.md).

## Optional BGR publication and isolated color workspace

Experiment 08 accepts `--direct-bgr` in bridge and NPU modes. Omit it for
the existing RGB control. It is independent of `--early-admission`, which
remains off by default. Build both native targets with the command in
[the CPU comparison](BENCHMARKS.md#cpu-color-memory-comparison).

The producer and consumer select different Windows mapping names for
RGB24 (`.pixels`) and BGR24-v1 (`.bgr24-v1.pixels`). Capture opens only
the requested mapping. A mismatched pair cannot share payloads under
the generated mailbox name. The consumer also checks the reported format
and treats absent metadata as legacy RGB. The 56-byte header, frame IDs,
mutex, single payload and acknowledgement boundary stay unchanged.

The native packer walks mapped BGRA rows using RowPitch, dropping alpha
and choosing red and blue offsets once. Marker checks use the same layout.
The consumer copies BGR into private slot storage before acknowledgement.
This eliminates channel swapping at consumption, while retaining the copy
that prevents concurrent modification. Native conversion timings are named
`bgra_to_bgr` or `bgra_to_rgb` according to the selected layout.

The reconstruction candidate stays in [the research harness](../research/experiments/color_memory.py).
After extracting Y and copying low chroma, the input float BGR and YCbCr
arrays are free until the next frame. After a full cubic resize, low chroma
can be overwritten by normalized luma. The LUT finishes before output writes
reuse the quantized bytes. Each full-width block merges and transforms into
the two expired input arrays, then saturates into final BGR. A block uses
at most half the input height at double width. Odd heights need a tail.
The control uses a separate full-resolution YCbCr array. Neither variant
changes ESPCN, the BT.601 coefficients or the A0 tensor contract.

## Optional early admission

The default live path copies WGC BGRA to staging, maps it, packs RGB and
attempts publication before Python checks free slots, processing cap and
presenter availability. Only admitted, unexpired data gets converted to BGR.
Use `--early-admission` on experiment 08 in NPU mode to move a demand check
ahead of staging. Rebuild with `cmake --build build --config Release --target native_window_capture`.
The ESPCN model, request bindings and color path stay unchanged.

When an eligible consumer finds no unread pixels it signals a manual-reset
event named from the mailbox plus `.demand`. The event holds one grant even
at depth two. Capture polls without waiting, closes rejected surfaces and
selects the newer of two queued frames. Successful publication consumes
the grant under the existing mutex. Busy writes and invalid markers leave
the grant available. The consumer clears its local request state when
acknowledging or discarding pixels. Rechecking eligibility after a stale
frame allows a new grant. A stalled reader can leave one pending image.
The existing 50 ms age check still applies. No WGC frame waits for a slot.

The original 56-byte header and RGB offset are unchanged. Both processes
must support the flag for the optional event. The control needs no new
object. See [evaluation](BENCHMARKS.md#early-admission-simulation).

NeuroBridge implements Python and C++ inference experiments and an OpenVINO
IR exporter. The CPU orchestrates benchmark work and the GPU and NPU execute
the selected models. The Python benchmarks can build models from OpenVINO
operators and NumPy arrays. Both parallel benchmarks use callbacks to report
completion to the host and can run the published IR.

## Hardware probe

[01_hardware_probe.py](../experiments/01_hardware_probe.py) enumerates
`Core.available_devices` and queries each device's name, architecture,
supported properties, capabilities, and inference precision hint. It handles
optional property failures individually so a discovery report can still be useful
on a plugin with a different property set. The precision hint describes a
runtime preference. [OpenVINO device properties](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/query-device-properties.html)

The probe builds a small FP16 model with shape `[1, 1, 8, 8]`. A 3 × 3
convolution with an all-ones kernel computes local sums. ReLU clamps negative
values to zero. The probe compiles explicitly for `NPU`, verifies
`EXECUTION_DEVICES`, and makes one blocking `infer()` call. NumPy constructs
the expected output from sliding-window sums so the check verifies both output
shape and numerical values. The probe measures compilation and the first
synchronous inference call separately. The timed inference begins after
request creation and ends before output validation.

## Synthetic CNN

[02_npu_stress_test.py](../experiments/02_npu_stress_test.py) builds the
CNN with OpenVINO opset 13. [03_parallel_benchmark.py](../experiments/03_parallel_benchmark.py)
imports the same model builder, random seed, warm-up output check, and latency
accumulator. The CLI accepts width first and sets the static NCHW input shape
`[1, 3, height, width]` before compilation. The parallel benchmark builds
one graph and one input array for the whole run, so all scenarios use the
same weights and input values.

| Stage | Output channels | Spatial stride | Operation |
|---|---:|---:|---|
| 1 | 24 | 2 | 3 × 3 convolution and ReLU |
| 2 | 32 | 1 | 3 × 3 convolution and ReLU |
| 3 | 48 | 2 | 3 × 3 convolution and ReLU |
| 4 | 48 | 1 | 3 × 3 convolution and ReLU |
| Output | 48 | — | Mean over height and width |

All convolutions use padding of one on each side and dilation of one. The
strided layers reduce spatial size while the later layers process more
channels. Weights are drawn from a seed-0 normal distribution with a scale of
`sqrt(2 / (9 × input_channels))` and cast to FP16. After building the
weights, the same generator produces a uniform input that is also cast to
FP16. Reusing the input removes per-request data generation from the
measurements. Spatial pooling reduces the output to `[1, 48]`, keeping output
sanity checks small. Every warm-up callback checks the output shape, FP16 data
type, finite values, and a nonnegative, nonconstant range.

## Portable model and validation files

[04_export_benchmark_model.py](../experiments/04_export_benchmark_model.py)
reuses the same CNN builder, seed, and input generation at 224 × 224 and
1024 × 576. Each bundle contains an IR graph (`model.xml`), its weights
(`model.bin`), and raw `input.fp16` and `reference.fp16` tensors. The graph
already uses FP16, so export disables the extra weight compression pass.
These are portable OpenVINO graphs that the selected runtime compiles for
the target device. [OpenVINO IR documentation](https://docs.openvino.ai/2026/openvino-workflow/model-preparation/convert-model-to-ir.html)

The tensor files contain contiguous little-endian IEEE 754 binary16
values in C order. The input order is NCHW and the output order is NC.
The [manifest](../artifacts/benchmark_model/manifest.json) records shapes,
model configuration, runtime versions, and file hashes. Language bindings
can consume the exact same fixture without reimplementing NumPy's random
number generation.

The exporter computes the reference on the original graph using the CPU
plugin with the FP32 inference precision hint. The model inputs and
returned outputs are FP16. It also runs the original graph and reloaded
IR on the NPU, verifies the execution device, and compares the reloaded
output with both references. The original NPU comparison checks whether
serialization changed the result on the same backend. The CPU comparison
checks agreement across backends within the tolerance recorded in the
manifest.

## Native C++ validation

The [C++17 experiment](../experiments/native/cpp/) uses the published IR
and tensor files directly. CMake reads `validation.atol` and
`validation.rtol` from the manifest into a generated header. Changes to
the manifest trigger reconfiguration on the next build.

The validator checks the IR's static FP16 input and output contracts, then
reads the little-endian fixtures into host tensors after checking their
byte sizes. It compiles each model separately for GPU and NPU using
`LATENCY` mode and checks `EXECUTION_DEVICES` before creating a request.
Each case makes one blocking inference call. It converts FP16 outputs to
floating-point values for comparison, flags nonfinite values, and records
the maximum absolute error and the number of elements outside tolerance.
[OpenVINO inference requests](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-request.html)

## Request execution and memory

The stress test compiles for `NPU` with the `THROUGHPUT` hint. The parallel
test compiles separately for `GPU` and `NPU`. In both tests, `--requests`
sets the queue depth. The parallel test also passes that value as
`PERFORMANCE_HINT_NUM_REQUESTS`, so a request-count sweep can change both
the host's in-flight limit and the plugin's scheduling choices. Both tests
verify the reported execution device and abort on a mismatch.
[OpenVINO performance hints](https://docs.openvino.ai/2026/openvino-workflow/running-inference/optimize-inference/high-level-performance-hints.html)

Each `AsyncInferQueue` preallocates a pool of inference requests. The producer
waits for an idle slot before starting the latency clock and submits with
`start_async()`. The completion callback updates a count, a latency sum, and
a fixed-size histogram under a lock. Timed callbacks avoid reading output
tensors. Each queue drains with `wait_all()` before the experiment reads its
stats or leaves the scenario. [OpenVINO Python asynchronous inference](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-request/python-api-exclusives.html)

The NPU stress test wraps an immutable NumPy input in one host tensor using
`shared_memory=True`. This shares storage between NumPy and the OpenVINO
host tensor. In the parallel test each device gets a separate host tensor
with the same input values, and it reuses that tensor across its standalone
and concurrent runs. The plugins handle transfers to their devices.
[OpenVINO Python tensor memory](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-request/python-api-advanced-inference.html)

## Parallel synchronization

The parallel test compiles both models before the first scenario and keeps
them alive across all three. In each standalone scenario only the selected
device receives submissions. Keeping both compiled models and queues alive
lets the benchmark reuse the same configuration for the concurrent scenario.
It warms the active queues before each scenario with three submissions per
configured request slot.
The warm-up loop runs one device at a time and drains each queue. The
measurement uses one submission thread per active device. A barrier sets a
common start and deadline with a monotonic clock before releasing the workers.
This gives both devices the same window and lets each worker wait on its own
queue without blocking submissions on the other device.

Callbacks that arrive after the deadline are tracked separately by comparing
submission and measured completion counts after the drain. The same window
duration and accounting apply to standalone runs, so the degradation calculation
uses comparable windows. The JSON records each device's first submission offset to
show the host-side scheduling gap after barrier release. The
[benchmark methodology](BENCHMARKS.md) describes the two experiments'
different treatment of drained requests.

## Matched Python and C++ parallel benchmarks

The [C++17 performance target](../experiments/native/cpp/parallel_benchmark.cpp)
and Python's `--published-ir` mode read the same pair of FP16 IR files and
the same raw input at the selected resolution. Each device receives one
host tensor with a copy of the fixture and reuses it for every request.
Both benchmarks bind that tensor at each submission. Each compiles for
`GPU` and `NPU` with `THROUGHPUT` and the same request-count hint, checks
the execution devices, and retains the compiled models across scenarios.

The Python version uses OpenVINO's `AsyncInferQueue`. The C++ version
creates a fixed pool of `ov::InferRequest` objects and uses a condition
variable to wait for an idle slot in a FIFO. Each version warms the active
queues sequentially with three submissions per request slot and checks each
warm-up output. During measurement each active device has one producer and
one pool. A barrier publishes a shared monotonic start and deadline. The
latency clock starts after a slot is available and ends at callback entry.
The callback timestamp determines whether the request counts within the
window. Both implementations drain outstanding requests before reading
metrics or returning from interruption.
[OpenVINO asynchronous inference](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-request.html)

## Optional Windows telemetry

The parallel benchmark opens one Windows Performance Data Helper (PDH)
query with `--telemetry`. A background worker waits for each scenario's
barrier to publish the start and deadline. The worker primes rate counters
at the start, then polls at approximately one-second intervals. The sampler
uses the same monotonic clock as inference. Each retained sample records its
collection timestamp and offset from the scenario start. Collections that
finish at or after the deadline are discarded. The benchmark joins the
worker before reading its samples or closing the query.
[Microsoft PDH collection](https://learn.microsoft.com/en-us/windows/win32/perfctrs/collecting-performance-data)

Win32 calls provide physical RAM in use (total minus available), the
benchmark process's working set, and system CPU utilization over each
interval (busy time divided by total time). Windows counts idle time as part
of kernel time, so the CPU calculation subtracts idle time from the sum of
kernel and user time. The working set includes shared and private resident
pages. [Microsoft memory counters](https://learn.microsoft.com/en-us/windows/win32/memory/memory-performance-information) · [Microsoft system CPU timing](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes)

The query probes the Windows GPU Engine, Energy Meter, and thermal-zone
counters. The GPU Engine counter set can contain both GPU and NPU
instances on this machine. The collector filters by the benchmark process
ID and the Windows adapter LUID reported by OpenVINO for each verified
execution device. For each matched adapter it takes the busiest valid
engine. Missing adapter IDs or counter instances produce null samples.
[Microsoft GPU engine utilization](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/) · [Windows adapter LUID](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-luid) · [OpenVINO NPU device properties](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html)

Package power selects the `RAPL_Package0_PKG` instance and converts
milliwatts to watts. Temperature is the maximum reported ACPI zone
temperature converted to Celsius. The zone's sensor placement depends on
the platform. [Microsoft thermal zone counters](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/examples--requirements-and-diagnostics)

One native query and an in-process worker avoid launching a command or
reading telemetry for each inference. The result summarizes the available
samples for each metric with a count, minimum, mean, and maximum. With the
flag omitted, the benchmark skips the collector and retains the existing
result format.

## GPU and NPU interoperability

The [Windows C++17 probe](../experiments/native/cpp/interop_probe.cpp)
obtains the live GPU OpenCL and NPU Level Zero remote contexts. It
records context and tensor property names without logging native pointer
or handle values. It uses the installed public GPU property map to
perform the same NT-handle import as the typed OpenCL wrapper. This lets
the probe build with the installed OpenVINO package and Windows SDK.
[GPU remote tensor API](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/gpu-device/remote-tensor-api-gpu-plugin.html) ·
[NPU remote tensor API](https://docs.openvino.ai/nightly/openvino-workflow/running-inference/inference-devices-and-modes/npu-device/remote-tensor-api-npu-plugin.html)

The probe matches the OpenVINO GPU's Windows adapter LUID in DXGI, creates
a shared 64 KiB D3D12 buffer, and passes the same NT handle to both
plugins. The GPU accepted it, and the NPU rejected it on the tested
configuration. The GPU-write/NPU-read check requires both imports to
succeed. A separate test wraps one page-aligned `VirtualAlloc` host buffer
as `CPU_VA` on both devices and verifies two different patterns after
synchronous inference. That test establishes shared host-buffer input.
Physical copy behavior and device-to-device zero-copy remain unverified.
[D3D12 shared handles](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/nf-d3d12-id3d12device-createsharedhandle)

The host-staging baseline preallocates the GPU output remote tensor,
an ordinary host staging tensor, and an NPU Level Zero host allocation.
The GPU writes its output, then the probe waits and calls `copy_to()`.
The NPU-bound input is populated with `copy_from()` before the NPU
request is submitted. Each device runs a synthetic FP16 add-one graph.
The probe checks every element of the staged frame and final output
against known patterns. Blocking copy-call timing includes any
synchronization inside the call. The probe measures inference submission
and wait separately. [OpenVINO remote tensor API](https://docs.openvino.ai/2026/api/c_cpp_api/classov_1_1_remote_tensor.html)

## Still-image ESPCN super-resolution

[05_image_upscaling.py](../experiments/05_image_upscaling.py) loads the
published 2× ESPCN ONNX model and specializes its FP32 NCHW input to the
image size in the OpenVINO graph before compiling for each device. Three
convolutions and two Tanh activations extract features. DepthToSpace
performs the 2× sub-pixel rearrangement and Clip bounds the result.
The graph consumes only normalized, studio-range BT.601 luminance.
[Pinned upstream model release](https://github.com/clibdev/ESPCN-PyTorch/releases/tag/1.0.0)

The image pipeline converts decoded BGR pixels to normalized YCbCr and
feeds Y to the model. It quantizes the reconstructed Y to 8-bit levels,
rebuilds Cb and Cr with bicubic interpolation, and converts the combined
result back to BGR. It binds reusable FP32 input and output tensors to
each inference request. The numerical check compares the resulting
luminance with a separately compiled CPU FP32 reference, outside the
measured loop. The RGB bicubic baseline resizes the original image.
[Pinned upstream inference example](https://github.com/clibdev/ESPCN-PyTorch/blob/d2df4b3b9a275899538ce1909d5efec9cd808e94/inference.py)

The original color pipeline remains available as `--pipeline baseline`.
Its postprocessing materializes resized chroma and copies that result
into an interleaved image. The optimized pipeline extracts low-resolution
chroma into a contiguous view of its BGR workspace and resizes into a
second, nonoverlapping view. Once resize finishes, the input chroma view
can be reused for the normalized output luma. OpenCV merges the planes
and writes the color transform into the BGR workspace after those views
expire. The resulting BGR float array is rounded, clipped, and converted
to 8-bit with one saturating OpenCV operation. Luma uses the same
saturating conversion and keeps the original 8-bit quantization step.
The input/output model tensors and color coefficients are shared across
both implementations. Workspace reuse assumes the synchronous
preprocess → infer → postprocess sequence for one image.

## Offline ESPCN video upscaling

[06_video_upscaling.py](../experiments/06_video_upscaling.py) uses the
still-image optimized buffers and explicit OpenVINO request setup. It
specializes and compiles the model once for the video's static spatial
shape. One decoder, request, set of processing buffers, and encoder are
reused. The first frame supplies warm-up input and is then processed and
written once in source order. The bicubic mode uses the same video I/O
and a preallocated destination.

The FFmpeg backend writes a lossless FFV1 AVI at the declared constant
source FPS. The script reopens the output and checks its decoded frame
count, dimensions, rate, and ordered pixel hash against the frames sent
to the writer. Latency uses fixed-size histograms. Windows resource
sampling runs in the background with separate endpoint readings. The
experiment processes a single frame at a time.
[OpenCV video I/O](https://docs.opencv.org/3.3.1/d0/da7/videoio_overview.html)

## Bounded asynchronous ESPCN video upscaling

[07_async_upscaling.py](../experiments/07_async_upscaling.py) compiles the
same static ESPCN model once with the NPU latency hint and checks
`EXECUTION_DEVICES`. Each slot owns its decoded BGR frame, optimized color
workspace, FP32 input and output tensors, and one bound infer request.
With independent workspaces the producer can prepare a later frame while
OpenVINO runs a request and the consumer converts an earlier output.

The producer reserves a free slot before reading a frame, then queues the
submitted slot in source order. The consumer waits for the oldest request,
postprocesses its result, optionally writes it, and hashes its pixels
before returning the slot. A completed later request may wait behind an
earlier frame. FIFO retirement preserves order and the free-slot pool
bounds work in flight even when the encoder slows down. The completion
callback only records a monotonic timestamp and signals readiness. The
consumer also calls `wait()` to synchronize the request and surface
inference errors. On failure or interruption both sides stop accepting work,
the producer joins, and submitted requests drain before the buffers are
released. [OpenVINO InferRequest documentation](https://docs.openvino.ai/2025/openvino-workflow/running-inference/inference-request.html)

The serial control calls `infer()` inline with the same model, static
shape, latency hint, and color pipeline as experiment 06. Both paths
warm up three times per request on the first source frame and reopen
the input for measurement. The reported slot bytes cover the owned
arrays and bound tensors. OpenVINO, decoder, encoder, telemetry, and
driver allocations contribute separately to process and system usage.

## Native Windows test-window capture

[`native_window_capture`](../experiments/native/cpp/window_capture.cpp)
creates a borderless animated Win32 window only after the user selects
`--test-window`. It passes that window's HWND to Windows Graphics
Capture via `IGraphicsCaptureItemInterop::CreateForWindow`. The cursor is
excluded, and Windows controls the capture indicator. SDK 10.0.26100.0
provides both the Windows Graphics Capture interop and DXGI Desktop
Duplication headers. The experiment queries `IDXGIOutput1` availability
without duplicating any monitor. [Window capture API](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow) · [Desktop Duplication API](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/desktop-dup-api)

A high-resolution waitable timer schedules paint submissions. Each
submission draws the scene and frame ID into a reusable DIB, then blits
the finished image to the window in one call. A free-threaded WGC pool
owns two BGRA8 frame surfaces. The frame callback signals the main loop,
which dequeues a frame, checks its dimensions and texture format, and
copies its content rectangle to one reusable D3D11 staging texture.
`Map(D3D11_MAP_READ)` synchronizes GPU work and exposes readback rows to the
CPU. A row-pitch-aware conversion writes RGB8 into a reusable CPU buffer.
This path performs GPU readback and a CPU copy during format conversion.
The experiment saves timing and pixel-check counts only.
[WGC frame pool and timestamps](https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/screen-capture)

The loop closes each frame before reusing the pool. It recreates the
pool and buffers when the frame content size changes, after releasing
the old frame. Window closure and Ctrl+C wake or stop the loop, and
shutdown revokes callbacks and closes the capture session and pool.
The RGB checks cover two known color patches and a frame marker with
its bitwise complement. The marker also associates observed content
with the original paint time and identifies missed or repeated
submissions.

## Live capture-to-ESPCN bridge

[`08_live_upscaling.py`](../experiments/08_live_upscaling.py) starts the
native capture executable on its built-in test window. It reuses the
pinned ESPCN model loader, explicit `NPU` compilation and execution
check, and optimized BT.601 pipeline from experiments 05–07. The
fixed 640 × 360 input is compiled once and produces 1280 × 720 BGR8.
The native experiment's ordinary capture-only command still runs
without Python or OpenVINO.

The processes share one page-file-backed RGB mailbox. Windows
named events signal readiness and shutdown. A mutex protects the
frame ID, timestamps, pixels, and acknowledgement. The producer
tries the mutex without blocking. It replaces an unread frame with
the newest frame or drops the current frame if the reader owns the
mutex. The consumer claims work only when an inference slot is free.
It acknowledges the mailbox after copying and swapping RGB into
the slot's private BGR buffer. Frames waiting more than 50 ms since
dequeue, or admitted after the capture deadline, are discarded.

Each of the one or two request slots owns its input, color workspace,
bound tensors, and output. The consumer preprocesses and starts
requests asynchronously. The completion callback records time and
signals the consumer. FIFO retirement waits for the oldest accepted
request, reconstructs color, and returns the slot only when output
is ready. Completed requests drain on normal shutdown. No image is
presented or saved. Two retained input/output pairs per NPU run are
checked against the existing synchronous ESPCN sequence after timing.

The path moves pixels through D3D11 staging, native RGB, shared host
memory, and private Python buffers. The bridge probe measures both
explicit host copies before NPU work is enabled. Keeping the Python
consumer reuses the deployed OpenCV color code and avoids maintaining
a separate C++ port of its resize, quantization, and color conversion.

Source paint and native dequeue use QPC. Python brackets native QPC
reads with `perf_counter_ns()` before comparing times across processes.
The native result records WGC surface timestamps that are ahead of
dequeue and whether they are still ahead after readback. Frame-marker
timestamps provide the latency measurements used in the live
comparison. [WGC timestamp contract](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.direct3d11captureframe.systemrelativetime)

## Native presentation of live ESPCN output

[`native_window_present`](../experiments/native/cpp/window_present.cpp)
owns a separate Win32 output window and a hardware D3D11 device.
The capture process remains bound to the animated source HWND.
After FIFO NPU retirement, Python copies BGR8 into a second
single-frame mailbox. Its sequence number, source marker, QPC
timestamps, and pixels share one mutex. The writer replaces unread
output with the newest completed frame or drops a frame if the
reader holds the mutex. The native reader acknowledges the frame
only after copying it to private storage. The NPU slot can then
be reused independently of presentation.

The presenter converts the private image to BGRA8 and uploads it
to a fixed 1280 × 720, two-buffer DXGI flip-discard swap chain.
It uses the frame-latency waitable object with a maximum latency
of one, then calls `Present(1, DXGI_PRESENT_DO_NOT_WAIT)`.
Resizing the window scales the fixed back buffer via DXGI.
Minimization suppresses consumption, and the Win32 message pump
stays responsive while waiting for queue capacity. A frame
older than 100 ms from output-ready is discarded. Successful
Present calls mark submission boundaries. GPU upload completion
and physical scanout require separate measurement.
[DXGI flip model](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/for-best-performance--use-dxgi-flip-model) · [DXGI Present flags](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-present)

Python polls OpenVINO with `InferRequest.wait_for()` in bounded
steps. A live request that exceeds 250 ms stops admissions.
On failure or interruption, capture and presentation stop before
pending requests are settled. Python calls `cancel()` on separate
threads and retains each request and its buffers until the
runtime confirms a terminal state. If cancellation cannot
be confirmed, the buffers stay quarantined and the process
waits without reopening capture or reusing the slot.
The isolated presenter can be terminated after a shutdown
timeout because it owns private host copies and GPU resources
independent of NPU requests.
[OpenVINO wait and cancellation](https://docs.openvino.ai/2025/openvino-workflow/running-inference/inference-request.html)

## Selected-window prototype

### Game paths

`nb` compares the selected client with its monitor's current pixel mode,
capped at 1920x1080. Native exits before WGC or device setup. Spatial
uses a single D3D11 device in the capture worker. It drains at most the
two WGC pool entries, closes superseded surfaces, checks the cap and
nonblocking Q1 swap-chain availability, then copies the client box into
a source-sized BGRA back buffer. DXGI stretch scales to the centered
output rectangle. Present uses DO_NOT_WAIT. No application host readback,
color conversion, pixel IPC or inference is required. This still costs
GPU bandwidth and composition work. Filter quality and net savings require
live validation. The Python supervisor retains cancellation and monitoring.

The opt-in legacy early-admission path similarly coalesces the bounded
batch before readback. Its consumer demand signal can race with subsequent
work, so it cannot guarantee every publication is used. Standard legacy
capture still reads back before mailbox replacement. Neither changes the
inference slot ownership contract.

The pinned luminance graph has three convolutions (64, 32, 4 channels),
two Tanh activations, block-2 DepthToSpace and clipping. Offline OpenVINO
reshape of the six game inputs in ascending order yielded 2048x1152,
2560x1440, 2720x1536, 2732x1536, 3200x1800 and 3840x2160. None fits
the game output budget. Changing the input shape cannot select a fractional
scale. Advanced explicitly exposes the original oversized reconstruction
for research only. No fractional AI path is qualified.

### Phase pacing candidate

Default Spatial enforces minimum spacing from the previous admitted
dequeue. Detail rounds the minimum period up to nanoseconds and waits
in whole milliseconds, at most 10 ms per wait. The input event combines
capture and callback notifications. Rechecking the mailbox and request
state protects ownership even when notifications coalesce. Native capture
drains at most two surfaces, releasing the older one before admission.

With `--phase-pacing`, native QPC dequeue times rounded to nanoseconds
relative to measurement start define 30, 45 or 60 absolute bins per second.
Allow one attempt per bin and at least half a period between attempts.
Missed bins expire. The first eligible newest surface wins. Empty attempts
never create a backlog. This average limit permits intervals below the nominal
33.33, 22.22 or 16.67 ms respectively. Explicit zero removes the timer gate.
Demand, bounded slots and presentation backpressure remain active in overlap mode.
It governs attempts, not spacing between presentation returns.

Detail removes the second host pacing delay only in this mode. Demand
can be armed as soon as the Q1 slot is free and the presenter acknowledges
its mailbox copy. Capture checks both phase and demand before readback.
The acknowledgement does not signal the input event, so in this blocked
state the consumer waits on the event for up to 1 ms instead of 10 ms.
Other waits and cancellation remain unchanged. No predictive grant while
inference owns the slot. Spatial still checks foreground and DXGI capacity.

### Phase 51 freshness

The menu and performance matrix add `--fresh-input` to Detail overlap.
While holding the input mutex, compare monotonic acquisition time with native
dequeue. Acknowledge and discard frames older than 20 ms before copying into
a free slot. Preserve the last accepted pixels for duplicate comparison.
This leaves roughly 25 ms of the 45 ms target for remaining work. The gate
does not cancel submitted requests or change retirement order. It can discard
usable inputs. Recheck useful throughput and readback efficiency.

For the performance matrix the owned fixture uses a high-resolution waitable
timer and skips missed ticks. It records QPC after each successful GDI paint
and flush, then writes its bounded trace on shutdown. Count paint returns
inside the native measurement window independently of WGC and Present.

### Phase 50 demand overlap

The original Q1 path sets demand when the consumer finds the input mailbox
empty after slot and presenter checks. Output readiness precedes publication,
optional verification copies and slot release. The presenter acknowledges
after copying to its own storage, before conversion and Present. A missed
availability check waits on an input event that acknowledgements do not wake.

With `--overlap-demand` the ordered retirement loop grants capture immediately
after terminal confirmation, before blending or publication. Only the input
mailbox changes ownership. A manual-reset event represents at most one grant.
Native publication consumes it under the input mutex. Python keeps its local
request flag until the publication is consumed, preventing a second grant.
Admission still checks presenter availability and rejects expired frames.
The presenter can stall without creating an unbounded input backlog.

Q2 also allows the normal admission loop to request another frame while
the first request runs. Each request owns separate input, prediction,
blend and completion storage. Callbacks mark readiness independently.
Retirement, snapshots and slot release remain ordered. Duplicate comparison
uses the most recently admitted immutable source across both slots. The
existing output mailbox keeps the latest publication under contention.
Check for increased output replacements and retirement waits before adoption.

Timed traces link capture and Python records by marker and QPC dequeue.
The demand event timestamp is sampled after SetEvent. A negative next-grant
minus ready interval indicates overlap. Slot release is sampled after recycling.
For submitted frames the native presenter records publication and the header
acknowledgement inside its lock. This precedes mutex release. The native
opportunity time is dequeue, slightly earlier than the demand check.

### Experimental 720p NPU Detail

Only the prediction branch uses an area-reduced 640x360 copy. The original
1280x720 BGR frame stays in its own slot. BT.601 studio-range Y feeds the
pinned LATENCY request on NPU. At terminal completion subtract linearly
expanded input Y from the 1280x720 prediction. Convert the normalized
residual to full-range codes at quarter gain, round to nearest even, clamp
to ±6 and add to the original three channels with saturation. This aims to
retain source edges while limiting halos. Clipping can change chroma near
saturation. It is an approximation, with no learned fractional scale.
Fused Color reconstructs full chroma for legacy ESPCN and would do redundant
work here. DXGI handles the final stretch. The host still reads back BGR,
blends and sends 720p to the native uploader. Moving that blend to a shader
would require synchronizing original GPU surfaces with later luma results.

Detail enables the existing one-grant early mailbox and direct BGR.
The original Q1 consumer requests a surface after pacing and presenter checks.
External early capture discards setup frames and drains obsolete surfaces
before checking the grant. The writer clears demand at publication under
the mutex. The reader compares the packed payload with the retired slot
before copying. An exact repeat consumes the cap interval and acknowledges
the publication without inference. Comparison requires readback and detects
only consecutive identical submitted inputs. A repeated image after a
dropped presentation can remain absent until content changes. Frame IDs
may skip. No active slot is overwritten. The two verification snapshots
are source-sized. Sequential replay checks the blend against a NumPy oracle
after measurement. It shares the pinned inference implementation.

### Shared selection and legacy NPU pipeline

The interactive launcher lists eligible, visible titled windows. It
waits for an explicit choice before opening a graphics capture item.
The launcher probes the selected HWND's client and WGC dimensions. The
native capture worker checks the HWND and owner PID again before using
`CreateForWindow`. The presenter class is rejected by both processes,
and WGC is scoped to the selected HWND. Window titles stay in the
selection UI and are excluded from results.
[Win32 window capture interop](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow)

The worker uses per-monitor DPI awareness v2 and maps both client corners
to signed desktop pixels. It matches the WGC extent to the
[DWM extended frame](https://learn.microsoft.com/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute)
or [window rectangle](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getwindowrect).
Conflicting origins, unmatched extents and out-of-bounds crops fail closed.
The WGC pool retains the full surface. The existing D3D11 CopySubresourceRegion
uses the client box before mapping the client-sized staging texture. No extra
image copy or resize is needed. Native JSON records wgc_wh, client_wh and
crop_xywh in surface pixels. A change in extent or relative crop ends capture.

The selected client size fixes the input and 2× output storage
contracts. Python verifies workspace limits, reshapes the pinned
model, verifies the output tensor, compiles on NPU, and warms the
requests before starting capture. WGC content-size changes end the
session before copying any mismatched frame. Restarting validates
the new size and allocates a new session.

Each accepted external WGC dequeue receives a capture sequence ID.
The two bounded mailboxes and the request slots retain their existing
ownership rules. The fixed-size DXGI back buffer can scale with the
resizable output window. The title shows NPU use, both resolutions,
output-ready and submission rates, skipped capture IDs through the
last submission, and dequeue-to-submission time.

General capture has no source paint marker or known source
submission rate. Marker-based uniqueness, missed-source counts,
and paint-based latency are explicitly unavailable. Capture-ID
ordering, pixel/tensor contracts, and representative sequential
verification are independent of that fixture instrumentation.

### External game presentation

Title selection reuses the visible top-level window filter. The selected
HWND and owner PID pass to WGC. The output class is excluded. The capture
worker observes owner changes and handles Ctrl+Alt+F10 in its existing
message loop. A scoped registration releases the hotkey on exit. Manual
exit returns through the normal request drain and mailbox accounting.
The launcher checks the pinned model digest and NPU execution devices
through experiment 07. Input size is checked before model allocation.

Only title mode passes a source HWND to the presenter. The nonactivating
topmost popup follows source foreground visibility. It uses Windows
[layered window hit testing](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features#layered-windows)
without hooks or input forwarding. The rectangle fits the source aspect
to the nearest pixel inside the monitor and 1080p limits at startup.
In the legacy path DXGI stretches the fixed 2x backbuffer to
that rectangle. The monitor may therefore rescale the image. Verify actual
layered flip-chain visibility and focus on hardware before use.

The optional exit summary reuses session WGC sequence, output-ready and
DXGI submission rates. Drops are separate before admission and in delivery.
Retained mean latencies cover submission to NPU callback and WGC dequeue
to Present return. CPU is the mean across retained system samples.
These quantities cannot establish game FPS, scanout or input-to-photon delay.

## Future work

- **AI Super Resolution** is an independent objective to reconstruct
  higher-resolution frames from lower-resolution inputs. The still-image
  experiment provides initial spatial quality and latency measurements.
- **Frame Generation** is an independent objective to synthesize additional
  frames between rendered frames. Its evaluation needs motion consistency,
  frame pacing, and end-to-end latency measurements.

Physical display timing, game integration, and GPU–NPU zero-copy
interoperability remain future work or research questions.

## Continuous selected-window operation

Only explicit interactive capture uses native duration zero. The wire
deadline is a finite QPC sentinel (9 billion seconds) to preserve conversion
to signed nanoseconds. The independent animated fixture has a 90 s ceiling
for setup and testing. The built-in marker fixture retains its 6 s ceiling
and 512 entries. Its 60 Hz maximum fits that bound.

Each measured frame stage retains the newest 8192 values. Native capture
overwrites timing slots in place and sorts only after capture ends. Native
presentation evicts the oldest submission before inserting a new one.
Python uses capped deques and retains the first 120 queue samples for
comparison with the last 120. Native thermal history holds 128 readings,
Python holds 1024. Sampling gaps over three seconds reduce diagnostic coverage only.
Totals count the whole session. Marker comparisons cover overlapping
retained history, with monotonicity enforced as frames arrive. References
remain limited to the first and thirtieth completed frames.

WGC capture sequence counts can include repeated content. Processing counts
outputs ready before the deadline. DXGI counts successful Present returns
before that deadline. The title estimates these rates from observed IDs,
completion sequences and submission times. The submission rate uses the
retained window. No scanout timing or source uniqueness is implied.
The output consumer expires frames over 100 ms after readiness and also
rejects external frames over 250 ms old at acquisition.

The existing flip-discard swap chain uses a waitable object, maximum
frame latency one and Present(1, DO_NOT_WAIT). Retain these settings until
a controlled comparison is possible. With flip presentation, interval zero
can discard a queued frame when a newer one arrives. More submissions
would not establish a latency benefit. No tearing flag or global change
was applied. See Microsoft [Present](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgiswapchain-present)
and [SetMaximumFrameLatency](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_3/nf-dxgi1_3-idxgiswapchain2-setmaximumframelatency).

### Reading the live statistics

The JSON session totals count ownership transitions including drain.
Processing and submission rates use the in-window numerators and native
elapsed time. Stage means and percentiles are rolling after 8192 samples.
Presentation intervals span the retained submissions. Resource summaries
and Python working-set deltas cover retained samples only. The two 120-frame
queue windows can overlap. Title capture and ready estimates start with the
first successful presentation and end at the latest submitted ID. The title
latency is for that frame alone. Interrupted snapshots can be partial.

The native PDH query records open, registration, priming and latest collection
codes and the latest thermal array calls. The first successful high-precision
array identifies the zone set. Readers cross-check both arrays for diagnostics. Invalid entries reduce coverage.
Equal successive temperatures alone do not imply a stalled poll. PDH cannot
prove the firmware's refresh time or provide an independent die reading.
The [PDH formatted array contract](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcounterarrayw)
uses a size query before the data call.

### Live color processing and pacing

The MSVC Release presenter explicitly requests /O2. It tests CPUID once
and uses SSSE3 when available. Each unaligned 16-byte load contributes
12 BGR bytes to four pixels. A byte shuffle inserts zero lanes and an OR
sets opaque alpha. The scalar tail starts while fewer than six pixels
remain so the final load cannot cross the buffer. The scalar path also
handles processors without SSSE3. The existing private copy, BGR mailbox,
BGRA texture upload and DXGI ownership boundaries stay the same.

Experiment 08 retains cubic chroma interpolation and the BT.601 matrix.
The 256 rounded luma values index a 1 KiB float32 table computed with the
original division. OpenCV merges luma and chroma, applies the transform
and saturates to bytes via addition of zero. All destinations reuse the
existing slot storage. Reference replay still calls the original full-frame
postprocessor. The fixture harness also creates a separate blocking request.

A nonzero processing cap checks the time since the last accepted mailbox
acquisition and the output acknowledgement under its mutex **before**
copying another input. The producer can overwrite unread input while the
consumer waits. Event waits are bounded at 10 ms and callbacks still wake
retirement. Late frames earn no catch-up credit. The check does not reserve
output space. In-flight requests can still compete with a slow presenter.
Uncapped operation skips both admission checks.

### Live CPU monitoring

Experiments 07 (Windows) and 08 (NPU) try the optional read-only HWiNFO SM2 mapping. The reader
checks the active signature, section sizes and bounds before copying and
rechecks the header around the copy. It uses the published strides and
original labels. See the [SM2 layout](https://github.com/AanFadhil/qt-PC-stats-monitor/blob/master/hwisenssm2.h)
and [publication consistency discussion](https://github.com/Seraksab/Hwinfo.SharedMemory.Net).
Header checks cannot guarantee an atomic update of every sensor.

The primary metric is the arithmetic mean of current individual core
temperatures, including LP cores. Aggregate-only data cannot establish
per-core continuity. Missing channels reduce comparison coverage. The live summary counts each publisher timestamp
once. Each sample retains Core Max, both available package readings,
the hottest individual reading, any thermal throttling, ACPI and the
highest valid fan RPM when present. Missing fan data is null.

The guard derives ACPI maximum and zone checks from one strict PDH array
per poll. The separate CPU maximum covers the individual readings, any
reported aggregate, Core Max and package channels. Partial CPU coverage can still
identify an affected measurement. Missing or stale SM2 data leaves core
coverage unknown. ACPI zones cannot establish CPU core temperature.
Equal values alone do not establish staleness.
Throttle reasons and passive limits are optional in both readers.
SM2 package channels retain the group name, sensor ID, instance, reading ID,
array index, unit and current value. Equal labels do not imply equal sources.
The maximum across valid current temperatures is diagnostic. A fresh
publication after a gap still participates, with continuity reset.
SM2 poll seconds are distinct from the host UTC nanosecond bounds on
resource collection. Neither identifies the firmware conversion instant.

SM2 type 8, original core or package/ring thermal throttling label and
Yes/No unit identify a current indicator in Value. The separate ValueMax
column is historical ([field order](https://github.com/david-morgenstern/hwinfo-mcp/blob/main/src/hwinfo_mcp/shared_memory.py)).
No firmware latch reset time or instantaneous hardware state can be inferred.
Historical maxima and per-core durations are diagnostics. Available core clocks
are recorded in MHz. SM2 package power readings in watts remain separate from
the PDH energy meter. Missing channels are unavailable. A reported zero from
a meter cannot establish a reliable energy measurement. Current throttling,
asserted ambiguous flags and passive
limiting mark affected runs without altering admissions or correctness.
A 95 C observation or a current SM2 critical flag labels a run affected.
The application does not enforce thermal stops. The live screen counts distinct CPU publications
inside the native QPC measurement window, excluding setup and drain. See
[comparison criteria](../research/OPTIMIZATION_SUMMARY.md). Optional telemetry
in earlier benchmarks provides no equivalent safety supervision.

### Optional adaptive admission

Two slots stay allocated. Only the admission limit changes, so a shrink
leaves both requests owned through ordered retirement. Marker deltas over
native dequeue time estimate source rate. An exponentially weighted mean
(20% new) tracks submission-to-callback and acquisition-to-ready durations.
Reject frames predicted to exceed 50 ms from dequeue, allowing a fresh
10 ms probe margin after long estimates. This is a target, not a guarantee.
The controller starts at 30/s and one slot. Two matching votes at least
500 ms apart change the cap by up to 15/s or adjust occupancy. Repeated
deadline misses or a 50 ms presenter block favor lower load. Source rate,
completion delay and useful rate govern recovery. Mailbox acknowledgments
approximate consumption, falling back to ready counts without a presenter.
Only the last 64 transitions are retained.

## Frame latency instrumentation

Experiment 08 reuses validated Windows QPC and CPython perf_counter_ns
alignment. IDs are controlled paint markers or external capture sequence
numbers. An external ID identifies a capture, independent of visual changes.
No IPC layout changes are required. The capture timestamp is WGC dequeue.
SystemRelativeTime remains diagnostic because it can lead the local clock.

| Boundary | Measurement and limits |
|---|---|
| Source to dequeue | Only a controlled paint timestamp establishes this age. External source age is unavailable. |
| Dequeue to input copy | Includes capture overhead, native copy submission, staging Map, conversion and publication copy. Capture aggregates cover readbacks, including later drops. Map includes host API work and synchronization. GPU execution time is unknown. |
| Input copy to admission | Mailbox residence until the consumer accepts the frame. It can include pacing and backpressure. Host reformat and preprocessing are separate elapsed intervals. |
| Request | The new host interval runs from the existing pre-start_async timestamp through return from the submit helper. Existing inference runs from that same start to callback observation. Callback delivery can precede host return. Neither interval isolates device compute. |
| Retirement | Callback to start of ordered postprocessing includes waiting behind older requests. Processing CPU stages report elapsed wall time, including descheduling. They do not measure CPU cycles. |
| Output | Output-ready to Present return includes publication and presenter work. DXGI capacity wait can overlap other stages. Texture upload measures the API call. The new submission trace retains dequeue, Present entry and successful return on the same clock. Physical display time is unavailable. |

The pipeline records one extra monotonic timestamp after submission.
A fixed 8192 × 12 int64 ring (786,432 bytes) retains ordered retirement rows.
The width includes marker and occupied slots. Other columns are nanoseconds
as named in `frame_trace_fields`. Occupancy counts owned slots immediately
after submission, including completed requests awaiting retirement. Full
means all allocated slots are owned. These samples cannot measure time at
capacity or plugin queue depth. The presenter saves the existing dequeue
timestamp with each successful ID at nanosecond serialization precision.
Clock resolution may be coarser. Metadata is joined after drain, outside
the hot path. No extra callbacks, locks or per-frame file writes are used.

Warm-up precedes publication. Stage distributions include retirement of
admitted work during drain. The budget report uses successful in-window
returns only. It joins by ID and checks matching dequeue times where both
traces retain the ID. Independent ring rollover can leave older submissions
with only native timestamps. Missing pairs reduce coverage. Missing return
timestamps break interval continuity. Never sum overlapping stage statistics.
See [offline reporting](USAGE.md#offline-latency-report).

## Phase 36 admission audit

At 4b0ab05, [Pipeline and the control loop](../experiments/08_live_upscaling.py)
retire the oldest ready request first. A later callback can signal before
the head finishes. The slot remains owned through ordered postprocessing.
The loop checks the requested cap and free slots before reading.
For a positive effective rate r, consecutive accepted acquisitions must
be at least ceil(10^9/r) ns apart. The first is immediately eligible.
The input timestamp is sampled under the mailbox mutex before copying.
Only acceptance advances last_admission. Stale rejection leaves the
spacing clock untouched. Zero skips pacing and presenter checks.

**Confirmed mechanisms**

- A late acquisition shifts the next permitted time. Integer millisecond
  waits round up and are limited to 10 ms. A signal can wake them early.
  A software test moves the clock from one nanosecond before eligibility
  to the deadline between accept and the second delay_ms call. The loop's
  zero-delay fallback requests 10 ms in that case. Actual sleep can differ.
- Native publication and request callbacks signal the same auto-reset
  event. Multiple signals can coalesce. State survives in the sequence,
  acknowledgement and per-request completion event. An event is a prompt
  to recheck state. There is no demonstrated lost frame notification bug.
- A capped attempt needs an immediately lockable, acknowledged presenter
  mailbox. Native acknowledgement follows its private copy and does not
  wake the admission event. It neither confirms Present nor reserves space
  for work already in flight. A free slot alone cannot guarantee admission.
- [Native capture](../experiments/native/cpp/window_capture.cpp) replaces
  unread pixels under its mutex. Python takes the latest successfully
  published, unacknowledged ID and rejects age over 50 ms from dequeue or
  an expired measurement window. Busy writes can lose a newer frame.
  There is no input FIFO to prune. A second latest-frame policy C would
  duplicate this behavior. Early admission can suppress upstream readback
  until an eligible empty read grants demand. It can leave an older
  pending publication and is a separate candidate.
- Adaptive checks run after the initial free-slot, depth and cap checks.
  They can change cap or depth and recheck both before consumption.
  Already-owned slots survive depth reduction. The outer wait can still
  use the previous effective cap for that iteration. Neither experimental mode was stacked here.

**Attribution limits.** Phase 35 archives lack paired admission deadlines,
wait reasons and per-frame occupancy. Rounding, blocked acknowledgements,
service overlap and FIFO retirement can all contribute. Their individual
shares of the recorded delay remain unknown. No evidence establishes that
Windows missed wakeups or selected a stale surface. See the
[virtual comparisons](BENCHMARKS.md#phase-36-virtual-admission).

## Phase 37 admission waits

The [Phase 36 audit](#phase-36-admission-audit) still applies. A concrete
boundary test denies acquisition one nanosecond before the deadline.
At the next clock read the remaining delay is zero, so the control requests
10 ms. A pending input signal or callback may end this wait early. Actual
incidence is unknown. Phase 35 recorded no reason for each wake.

Experiment 08 now distinguishes physical slot exhaustion, adaptive depth,
pacing, adaptive pacing, presenter mutex contention, outstanding acknowledgement,
input mutex contention and empty input. Stale or forecast-rejected input
is consumed and discarded without advancing the pacing clock or waiting.
The opt-in candidate returns once to the checked outer loop when a pacing
denial crosses eligibility. The loop rechecks process exit, shutdown,
guard, presenter, FIFO retirement and effective cap before another attempt.
A new adaptive restriction must expire too. A failed retry waits normally.
Early demand withdrawal remains before the wait decision. The auto-reset
event is read only by the original wait. Its signal cannot distinguish
publication from a callback or multiple coalesced events.

Optional diagnostics retain 2048 decisions in a deque. Each records the
monotonic start, signed remaining deadline ns at wait entry, cap, free slots,
last accepted ID, presenter readiness when checked, reason, timeout and
elapsed time. A null timeout denotes a retry without an OS wait. The next
attempt annotates the record with admission outcome and consumed ID.
Loop exit leaves admission unknown. See the top-level status and stop reason
for measurement completion or shutdown. No extra mutex, thread or hot-path
file write was added.

## Phase 38 color workspace

The [ownership and byte audit](../research/MEMORY_TRAFFIC.md) follows
RGB24 capture through the two mailboxes and the A0 request to DXGI.
An excluded Release test DLL fuses luma quantization, normalization,
matrix reconstruction and BGR packing after cubic resize. Phase 39 shares this implementation between the offline harness and
the opt-in live path. The default remains unchanged.

## Phase 39 fused runtime

The allocator constructs one buffer class per request. The selected
class owns its application tensors and reusable arrays until terminal
confirmation. Warm-up and ordered retirement call the same dispatch.
Only the retiring thread writes the output. The native function has
no mutable global state. It uses unaligned eight-float loads, indexed
chroma pairs and two 12-byte packed writes per eight pixels. All raw
pointers have retained Python owners. The supported output areas minus
16 pixels are multiples of eight. The final 16 use OpenCV scratch over
expired low YCbCr. No full-size control arrays are allocated in fused
slots during measurement. After drain the sample check allocates one
temporary original workspace and replays output luma through the original
postprocessor. The qualification harness also runs a separate request.

The existing NumPy feature table is checked before loading native code.
Missing flags or DLL fail explicitly. The kernel checks MXCSR nearest
rounding. The scalar tail, original coefficient order, normalized LUT
and saturation are required. A different OpenCV dispatch or NumPy version
requires revalidation. No SIMD trial instruction is used for detection.
