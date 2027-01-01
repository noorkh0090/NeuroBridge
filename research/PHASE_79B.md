# Phase 79B - Residual admission

Keep Sharp and EASU as the practical GPU controls. 8R is a user-selected
experiment. No model, weights, system settings or game configuration changed.

## Why inference was often idle

Replaying the 79A records gave 0/269 positive neural events across the four
fast-source cases and 46/56 for Smooth Residual. The former used cold requests
at 41.952 Hz and the latter warmed requests at 30 Hz. These aren't a clean
pacing comparison. Residual's median capture callback to dependency enqueue
was 0.26 ms and its median remaining fast-source ticket was 5.19 ms. No CPU
color pipeline or host tensor copy sits on this path.

- [Profile](../results/phase79b_20270101T073902.688356Z/summary.json) measured
  77 presentations. In-window median enqueue-to-pack was 26.14 ms against
  6.21 ms to deadline. The actual D3D11 copy and pack typically cost around
  0.15 ms each. Across all 79 captured tickets the median GPU gap from pack
  end to composition start was about 0.02 ms. Late selection at composition
  alone would rarely fit the observed 2.19 ms mean submit-to-callback.
- [Separate compute](../results/phase79b_20270101T074147.007592Z/summary.json)
  moved pack off the direct queue but still queued work before copy completion.
  Only 9/77 packed tickets had a completed copy at decision (all-ticket diagnostic).
  [A temporary +1 capture-device priority](../results/phase79b_20270101T074305.190421Z/summary.json)
  left 9/75. No convincing benefit. Both intermediate variants are archived
  diagnostics. No priority change remains.
- The split candidate now arms a D3D11 fence event, retaining the current
  WGC texture. A preallocated compute list packs only after the copy and
  while the existing absolute deadline leaves enough time. A bounded
  moving average of terminal request durations (20% newest, initial 2.23 ms)
  also gates NPU admission. No extra deadline or queue slot. An early
  callback can submit early at interval zero. A likely miss submits current
  Sharp without waiting for inference. Smooth retains interval one.
- Both queues wait on the same copy fence before reading the simultaneous
  access texture. Recycle only after both GPU fences. Each NPU request owns
  its heaps until terminal confirmation. Serial equality, callback time
  and a nonblocking terminal check gate use. Requests and GPU timestamps
  do not measure physical transfer bandwidth. A late driver can still delay
  shutdown. The base path has no NPU completion dependency.

## Matched evidence

Owned borderless source, 1280x720 to 1920x1080, 30 Hz on a 60 Hz monitor.
All six rows sustained 30 source submissions/s. The [two-second screen](../results/phase79b_20270101T074427.419690Z/summary.json)
ran Sharp, 8, 8R in Low Latency and reversed the order in Smooth. The
[four-second confirmation](../results/phase79b_20270101T074835.210618Z/summary.json)
reversed Smooth again. The table uses the latter for Smooth. The short
8R Smooth run had 55/61 neural submissions but only two ETW joins, so its
display rate and neural contribution are unavailable.

| Mode | Submitted / joined | Positive/s | Neural / positive | Sharp fallback | Age mean / p50 / p95 / p99 ms | Interval p95 ms |
|---|---:|---:|---:|---:|---|---:|
| Low Sharp | 61/59 | 28.50 | ? | ? | 15.09 / 15.16 / 15.72 / 15.81 | 33.78 |
| Low 8 | 60/59 | 28.00 | 2/56 | 96.7% | 31.04 / 31.41 / 31.87 / 32.50 | 33.63 |
| Low 8R | 60/59 | 28.50 | 1/57 | 98.3% | 30.55 / 31.29 / 32.01 / 32.13 | 33.41 |
| Smooth Sharp | 120/120 | 29.25 | ? | ? | 19.77 / 15.13 / 31.14 / 31.77 | 50.38 |
| Smooth 8 | 121/120 | 29.50 | 1/118 | 99.2% | 29.76 / 30.03 / 30.64 / 30.79 | 33.44 |
| Smooth 8R | 120/120 | 29.50 | 110/118 | 8.3% | 31.29 / 31.80 / 32.36 / 32.41 | 33.74 |

Age runs from WGC callback to the positive PresentMon display event. Joins
require one swap chain and a unique host Present interval. Rates count
observed positive events for successful submissions in the window. Unmatched
calls remain unknown. IDs identify capture leases, so duplicate source content
is possible. Physical scanout, source-input latency and visual uniqueness
are unavailable. Fallback uses all submitted leases as denominator.

- Low 8R avoided 58/60 feature dispatches. Copy fences were still incomplete
  for 58 tickets at decision in **both** neural modes. One 8R pack missed the
  remaining budget. Only one request ran vs two before, none expired. Mean
  callback-to-Present return fell from 6.37 to 4.27 ms, still above Sharp's
  1.06 ms. Reject this as a Low Latency neural solution.
- Smooth 8R issued 119 packs, 111 NPU requests and 110 learned submissions.
  One request expired, eight packs missed admission and one copy was late.
  Mean GPU copy / pack / compose took 0.143 / 0.839 / 0.192 ms. Mean dependency
  enqueue to request was 0.932 ms, request to callback 2.216 ms. These overlap
  GPU work. Median dependency to GPU pack start moved from 21.01 to 0.66 ms,
  but time to composition start rose from 21.12 to 24.73 ms. A separate
  queue did not clear the downstream backlog. Mean age rose 1.53 ms vs 8
  and 11.52 ms vs Sharp. The 0.25 event/s margin over Sharp is one event.
- Scheduling phase is a confounder. Smooth median ticket budget differed
  (3.49 vs 5.09 ms) despite matched settings. Source GPU means were
  21.86 / 24.24 / 22.14 ms for Sharp / 8 / 8R. The 30 Hz cap hides spare
  rendering capacity. 79A's earlier 46/56 shows substantial run variation.
  One usable confirmation cannot assign the difference to the scheduler alone.
- Smooth system CPU averaged 4.5 / 14.1 / 9.5%, preview process busiest
  GPU engine 2.8 / 2.3 / 5.9%, NPU 0 / 0.11 / 3.24%, working set about
  219 / 250 / 251 MiB. Short guarded samples had insufficient thermal
  coverage for qualification. No energy or efficiency win established.
- Same-input exact replay against blocking reconstruction passed in all
  sampled runs with NPU execution verified. Smooth 8R switched between Sharp
  and neural 12 times across positive events. This indicates potential
  flicker, not measured temporal quality. Pixel replay verifies one retained
  frame per case. Cross-clock calibration offset changed by under 0.2 ms.
  Tiny negative enqueue deltas can occur because the host logs after Signal.
- [900p GPU control](../results/phase79b_20270101T074731.619191Z/summary.json)
  delivered 28.5 / 29 source submissions/s and 43 positive Low events in 2 s.
  Only four Smooth calls joined. The 160x90 map, 8x8 feature cells and 1.5x
  reconstruction require 720p. A 900p neural comparison would change the
  model's sampling contract.

## Reproduce and decide

Use the project virtual environment (Python 3.11.9, OpenVINO 2026.5.1).
The guarded harness builds Release, launches only the owned fixture, observes
PresentMon and retains local raw.json.gz beside each portable summary.

```powershell
python -B research/experiments/phase79b/qualify.py matched
python -B research/experiments/phase79b/qualify.py confirm
python -B research/experiments/phase79b/qualify.py gpu900
python -B -m unittest discover -s research/experiments/phase79b
```

Use profile or screen for a 41.952 Hz Low check of 8 or current 8R.
The archived intermediate split and priority screens predate copy gating.
The optional [manual comparison](../docs/GAMING_TESTS.md) preserves modes
1?9 and adds 8R. Keep GPU defaults. No commercial game was launched.

The local OpenVINO sources under NPU&&GPU confirmed the asynchronous request
API in src/inference/src/cpp/infer_request.cpp and shared heap binding in
src/plugins/intel_npu/tests/functional/behavior/remote_tensor_tests/dx12_remote_run.cpp.
The two D: reference roots were inaccessible. See [G11 and X17](RESEARCH_BACKLOG.md)
for unused capture references. Test feature extraction directly from a
shader-readable WGC lease where supported, before the full preview copy.
Retain the lease to GPU completion and randomize the start phase. Require
same-frame correctness and a display-age benefit over Sharp before adoption.
