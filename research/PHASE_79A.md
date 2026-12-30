# Phase 79A - deadline-bound NPU gaming

The Alpha review remains at f138e62. On the feature branch, [gaming](../docs/GAMING_TESTS.md)
adds experimental 720p to 1080p neural preview on standard HWND. Keep the GPU
choices as controls. Legacy play retains its serial preview.

## Execution contract

- [launch.py](experiments/phase63/launch.py) serializes the tracked weights. Compact,
  Multi-task and Residual use FP16 NCHW [1,4,90,160] both ways (115,200 bytes
  each). Hybrid uses [1,4,360,640] to [1,9,360,640] (1,843,200 to 4,147,200 bytes).
  Two sets of separate shared input/output heaps retain the Phase 57 strides,
  OpenVINO NPU context and execution-device check. These are logical sizes.
- [Ring](experiments/phase74/ring.inl) takes the newest WGC lease, GPU-waits the
  D3D11 copy fence and records pack and compose on separate allocators. The
  [side lane](experiments/phase79a/lane.inl) holds one ticket to the next fixed
  120 Hz (Low Latency) or 60 Hz (Smooth) clock edge. This adds up to one tick
  of intentional scheduling delay plus wake jitter. It does not pace the source.
  If pack finishes before the edge, submit asynchronously. Only an identical
  serial with a successful callback and confirmed terminal request can contribute.
  Sharp uses the same texture otherwise. No CPU/GPU inference substitution.
- A late request retains its tensors. Its next slot visit can still show Sharp.
  GPU retirement gates texture and allocator reuse. A watchdog stops admissions
  on errors. Draining the NPU can delay shutdown if the driver hangs. No forced
  cancellation or premature tensor release. Interactive play uses no thermal guard.
- Guarded fixtures use an owned child and a nonactivating preview. Foreground
  consent is tested separately. Neither the child entry nor measurement tools
  are used for ordinary continuous play. Windows denied focus in the
  [first trial](../results/phase79a_20261230T055616.684792Z/launcher.json).
  [Diagnostic failure](../results/phase79a_20261230T055825.294904Z/failure.json)
  revealed missing replay query storage, now allocated and checked.

## Reading the evidence

Run from the project environment with a 1080p60 desktop and no games.
Each group uses one two-second window with a 25-second cooldown before it.

    python -B research/experiments/phase78a/launcher78.py neural
    python -B research/experiments/phase78a/launcher78.py smooth79

The first series used checkpoint 07de547 and includes cold requests. The
follow-up warms both requests before WGC, compares Smooth at a lower *source*
rate and stores one GPU input/output pair for byte comparison against
synchronous reconstruction at shutdown. Those two copies are included in
the fixture's cost if a learned draw occurs. No images are saved. The two
series cannot establish the isolated effect of warm-up, rate or sync interval.

Raw attempts are documented in [contribution79](experiments/phase77/contribution79.py).
Admission serials identify accepted textures, not game render IDs. The cohort
uses Present entry in the timed window. A submitted neural frame counts as a
positive contribution only for an unambiguous PresentMon join with positive
UntilDisplayed. Unmatched events are unknown. A replay checks the pipeline,
not perceived quality. WGC callback to display event excludes source rendering
and upstream capture delay. This is neither physical display latency nor a
paired native latency delta. Pack-to-submit includes host wake and queue delays.
It cannot isolate GPU execution. Unused requests count started requests without
a successful learned submission in that cohort. Cold starts, boundary losses
and one short pass per case limit generalization.

## Results

A/C/D/H denote Compact, Multi-task, Residual and Hybrid. Times are ms.
Source/s is process Present rate only when bracketed and unambiguous.
Positive/s is the observed lower bound for the preview. Memory is peak
sampled host working set (same Python process across tests). Missing or
inapplicable metrics use a dash. Pack is mean dependency-enqueue to request
submit on admitted requests only. Fallback counts submitted Sharp frames,
including tickets whose input never became eligible for neural dispatch.

### Low Latency, 41.952 Hz requested

[Trials](../results/phase79a_20261230T055952.373749Z/launcher.json) and [raw](../results/phase79a_20261230T055952.373749Z/raw.json.gz).

| Mode | Source/s | Joined/submitted | Positive/s | Neural/positive | Calls/unused | Fallback | Request | Pack | Age mean/p95 | Interval p95 | MiB | Replay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A | - | 83/85 | 34.0 | 0/68 | 0/0 | 85 | - | - | 32.67/48.18 | 50.0 | 224.22 | Sharp |
| C | 42.0 | 82/83 | 35.5 | 0/71 | 0/0 | 83 | - | - | 32.6/48.14 | 50.01 | 263.17 | Sharp |
| D | 38.5 | 76/77 | 33.0 | 0/66 | 1/1 | 77 | 74.6 | 1.6 | 30.04/31.62 | 50.0 | 273.53 | Sharp |
| H | 38.0 | 75/76 | 32.0 | 0/64 | 0/0 | 76 | - | - | 34.12/48.09 | 50.01 | 289.35 | Sharp |
| sharp | 38.5 | 76/77 | 35.5 | - | 0/0 | - | - | - | 29.12/31.77 | 49.54 | 226.66 | exact |
| easu | - | 82/83 | 36.0 | - | 0/0 | - | - | - | 33.43/48.3 | 50.0 | 224.43 | exact |
| rcas | - | 82/83 | 34.0 | - | 0/0 | - | - | - | 32.77/48.08 | 49.99 | 225.15 | exact |
| legacy-A | 42.0 | 44/46 | 20.0 | 40/40 | 46/0 | 0 | 2.28 | - | 61.97/86.6 | 83.34 | 232.93 | - |
| legacy-C | - | 47/49 | 22.5 | 45/45 | 49/0 | 0 | 4.79 | - | 64.53/81.22 | 66.63 | 222.31 | - |
| legacy-D | - | 49/50 | 23.5 | 47/47 | 50/0 | 0 | 2.72 | - | 62.9/81.59 | 50.37 | 217.24 | - |
| legacy-H | - | 53/55 | 25.5 | 51/51 | 55/0 | 0 | 4.94 | - | 56.44/81.7 | 50.16 | 228.66 | - |

### Smooth, 30 Hz requested

[Trials](../results/phase79a_20261230T060614.540629Z/launcher.json) and [raw](../results/phase79a_20261230T060614.540629Z/raw.json.gz).

| Mode | Source/s | Joined/submitted | Positive/s | Neural/positive | Calls/unused | Fallback | Request | Pack | Age mean/p95 | Interval p95 | MiB | Replay |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A | - | 43/60 | 20.5 | 14/41 | 22/1 | 39 | 2.14 | 1.17 | 34.73/48.89 | 33.73 | 243.33 | neural |
| C | - | 59/60 | 28.5 | 2/57 | 3/1 | 58 | 2.66 | 6.21 | 30.98/31.8 | 33.75 | 245.93 | neural |
| D | - | 59/59 | 28.0 | 46/56 | 48/1 | 12 | 2.23 | 0.98 | 32.15/32.64 | 50.0 | 247.08 | neural |
| H | 30.0 | 59/60 | 28.5 | 4/57 | 6/1 | 55 | 3.87 | 2.72 | 31.63/31.75 | 33.66 | 274.32 | neural |
| sharp | 30.0 | 59/61 | 28.5 | - | 0/0 | - | - | - | 30.47/31.62 | 33.81 | 221.14 | exact |

## Decision

Keep neural modes experimental. No net performance win. Under the faster
source the serial legacy paths did real neural work but yielded 20-25.5
positive events/s. The new lane used Sharp on all 321 submissions. Only
one inference began (74.6 ms). The decision point generally arrived before
pack readiness was observed. This does not isolate physical GPU time from
host scheduling. Native observation counted 76 process events in two seconds
without a reliable rate bracket. Do not infer a native FPS delta.

Under Smooth, all four neural samples replayed byte-exactly. Residual had
46/56 positive events with learned detail, 28 observed events/s vs Sharp's
28.5, +1.68 ms mean callback-to-display age and about 26 MiB more sampled
working set. Compact had only 43 joins out of 60 submissions. Timing phase
and missing observations make rankings unreliable. No matched energy result
or controlled game benefit. Thermal comparison coverage was insufficient.
An explicit deadline is preferable to serial inference, but a fixed clock
can miss nearly every opportunity. Before additional models, isolate the
dependency-to-pack completion interval from CPU wake delay under matched
source load and check whether waiting for the next tick buys useful detail.

## QuickSRNet boundary

[Registry R39](EXTERNAL_REFERENCES.md) and [N01](RESEARCH_BACKLOG.md) remain
the source for the proposed QuickSRNet 1.5x contract. Both optional D: roots
were unavailable during this session. The local OpenVINO DX12 remote tensor
tests under NPU&&GPU remain reference material. No compatible weights were
verified. A future licensed static RGB [1,3,720,1280] to [1,3,1080,1920]
adapter would need separate packing, output shader and stride validation.
At FP16 that is 5,529,600 input and 12,441,600 output bytes per slot. Check
unshuffle 2, shuffle 3, DCR channel order, clipping, quantization calibration
and NPU compiler partitioning before any integration. No operator failure
or hardware support has been established for this export. Preserve the same
bounded ticket and same-frame fallback. First require useful GPU work removed
against EASU including contention, rather than just successful execution.
