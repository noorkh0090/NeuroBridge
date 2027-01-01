# Engineering audit

## Phase 41 thermal policy

Earlier audit entries describe historical rules. The shared guard and native capture
now validate the ACPI emergency monitor once before work. No temperature-based
admission cap remains. The stability validator preserves correctness status for
affected and incomplete screens. Research launchers retain measured samples
without raising solely on those labels. Rebuild native capture to remove the old
binary policy. See [current rules](ENGINEERING_WORKFLOW.md#experiment-gates).
Optional SM2 loss leaves a blind spot for CPU emergencies that ACPI does not reflect.
Software fixtures cover missing and stale SM2, partial coverage, emergency flags,
historical maxima, cancellation, fixed pacing and result classification.

Software-only verification from the repository root passed with 57 experiment
tests and 41 research tests. No hardware trial was run.

~~~powershell
cmake --build build --config Release --target native_window_capture
python -B -m unittest discover -s experiments/tests
python -B -m unittest discover -s research/experiments
~~~

### Phase 41 changed files

| Directory | Files |
| --- | --- |
| `.agents/skills/neurobridge-benchmark` | `SKILL.md` |
| `.agents/skills/neurobridge-profile` | `SKILL.md` |
| `.` | `AGENTS.md`, `README.md` |
| `docs` | `ARCHITECTURE.md`, `BENCHMARKS.md`, `CODE_AUDIT.md`, `ENGINEERING_WORKFLOW.md`, `GAMING_TESTS.md`, `USAGE.md` |
| `experiments` | `08_live_upscaling.py`, `hwinfo.py`, `thermal_guard.py` |
| `experiments/native/cpp` | `window_capture.cpp` |
| `experiments/tests` | `benchmark_color.py`, `test_continuous.py`, `test_core_policy.py`, `test_hwinfo.py`, `test_pacing.py`, `validate_external_window.py`, `validate_stability.py` |
| `research` | `EXPERIMENTS_AND_BENCHMARKS.md`, `OPTIMIZATION_SUMMARY.md`, `PROPOSED_ROADMAP.md` |
| `research/experiments` | `color_memory.py`, `cross_adapter.py`, `espcn_clamp.py`, `fused_color.py`, `tensor_ownership.py`, `test_tensor_ownership.py` |

## Early admission review

Readback used to precede all capacity checks. The opt-in path separates
surface arrival from readback so the external source watchdog still observes
activity during backpressure. Resize and closure checks remain independent
of demand. Received counts cover dequeued surfaces in the measurement window.
Rejected plus mapped must equal received on successful runs. Fixture duplicates
and invalid markers can separate conversions from publications. Accepted,
processed and submitted counts include drain. Unavailable presentation is null.

Release capture built successfully. Five [focused tests](../research/experiments/test_admission.py)
passed with `python -B research/experiments/test_admission.py`, including actual
Win32 event and mapping operations with simulated publication. All 30 tests
from `python -B -m unittest discover -s experiments/tests` and six from
`python -B research/experiments/test_tensor_ownership.py` passed. Closure,
interruption and slot draining were modeled. Actual WGC surface lifetime,
cross-process timing and display behavior still require a safe live run.

## Scope and sequence

The first pass reviewed the Python experiments from hardware detection
through live presentation, the native inference and interoperability
benchmarks, WGC and DXGI components, CMake targets, test code, and the
published benchmark descriptions. The review followed request and
buffer ownership, capture and output mailbox transitions, clock
boundaries, thermal decisions, and child-process shutdown. The fixes
and regression checks below preceded external-window implementation.

## Confirmed defects and regressions

| Finding | Focused fix | Regression |
|---|---|---|
| Live request retirement applied the timeout to the consumer's current clock even when the callback had already completed on time. Waiting behind FIFO retirement could therefore misclassify a finished request as hung. | Use the recorded completion time after confirming runtime readiness. Keep a deadline for requests without a completed callback. | Simulated on-time completion retired long after its deadline, and a genuinely late completion. |
| The offline async consumer inspected producer errors before joining the producer. An error raised during cancellation could be lost. | Inspect producer errors after joining and draining, with the original consumer exception still propagated when it fails first. | An injected decoder blocks until stop and then raises. Its error reaches the caller. |
| The live wrapper's capture-only mode had no stop event. A Python-side safety or cancellation decision had to wait for the standalone native duration to elapse. | Supply a named stop event even without a frame mailbox. Native capture checks it during preflight and capture. The wrapper signals first and bounds its wait before terminating the isolated capture process. | Mock child verifies signal-before-wait ordering. The Release capture-only smoke exercised the new interface. |
| An optional GPU sample could land on a marker for which the wrapper retained no sequential reference. That was reported as a pixel mismatch even when no comparison had been made. | Keep the dimension and GPU readback checks. Report the same-marker comparison as unavailable when its reference is missing. A real hash mismatch remains an error. | Tests cover both a missing marker and a divergent hash. |

## Validation before external capture

- The two existing unit tests passed before edits. After the fixes,
  `python -m unittest discover -s experiments/tests` passed six tests,
  and `python -m compileall -q experiments` succeeded.
- MSVC built both Release Windows targets with Windows SDK 10.0.26100.0.
  The two-second capture-only regression completed with 60 captured
  frames. [Regression result](../results/code_audit/live_upscaling_20261211T195753.681611Z_c4b068/metrics.json)
- The pinned ESPCN bytes and the BT.601 implementation were preserved.
  Experiment 06 remains a standalone, synchronous reference. Live
  reference checks rerun retained inputs synchronously in sequence.

## Limits and deferred work

- The IPC mailboxes are single-producer, single-consumer and use a
  mutex plus an acknowledgement sequence. Each reader copies into
  private storage before acknowledgement. The native presenter has
  an isolated process lifetime, while unresolved NPU ownership stays
  in-process until a terminal state is established. There is no
  proven recovery for a device driver that never returns from its API.
- Fixture capture uses paint markers to detect repeated or missed
  source submissions. WGC surface timestamps have previously led
  dequeue on this machine. They remain diagnostic. DXGI success
  measures submission at the API, with physical display timing
  unavailable.
- The synthetic benchmarks have distinct measurement boundaries.
  Experiment 02 includes drain in elapsed time. Experiment 03 and the
  native parallel benchmark count only in-window completions. Existing
  results preserve those definitions.
- Multiple paths deliberately contain separate model loading, color
  validation, or GPU staging code so historical and sequential results
  can be reproduced. The review identified no measured justification
  for consolidating them in this change. The existing Windows-only
  experiments still need matching SDK/runtime tooling, a local graphics
  session, and driver-provided telemetry. Earlier experiments expose
  different thermal coverage. The live path requires valid temperature,
  passive-limit and throttle readings before it starts.

## Prototype follow-up

After the audit checkpoint, external capture added explicit selection,
static shape validation, and a stop on WGC content-size changes.
The final unit suite passed ten tests. The new tests cover the
selector's explicit choice, rejection of the output and desktop
shell, external timestamp rules, workspace limits, and odd-size
ESPCN reshaping before device compilation.

The hardware harness used a separately launched fixture for the
selected-window tests. It validated sequence ownership, sequential
pixel equivalence, and native readback at two sizes. It also verified
source and output resizing, closure, interruption, and reject paths.
The first resize assertion exposed DPI virtualization in the test
harness. It now compares the stop report with WGC's physical content
size. Thermal holds and the original resize attempt are retained with
the test results. Frame uniqueness and source-to-display latency
remain unavailable on uninstrumented windows.
[Validation index](../results/external_window_validation/validation_20261211T201742.962501Z.json)

## Continuous operation review

The previous native timing and presentation paths failed after 2048
samples. At 60 samples/s this capacity lasts about 34 seconds. Live Python
histories and native sensor records grew with duration. Capped storage and
separate totals now avoid both failure modes. Source identity and visibility
are rechecked during capture. A stalled stream stops instead of retaining
a frozen preview indefinitely. The controlled harness now preserves a
preflight exit code 4 instead of masking it with a cleanup exception.

Both Release targets built. Ten baseline tests passed before edits.
Four additional tests cover 24,576 simulated admissions including one
stale frame, submission history rollover, argument limits and fail-closed
sensor handling. Experiment 06 and the pinned model remain unchanged.
The controlled external preflight failed before capture. No native fixture
or presenter remained after the failed attempt. Runtime focus, cancellation,
minimization, leak behavior, repeated resize and close, and sustained
GPU/NPU correctness still require an interactive machine with valid PDH
readings. Borderless mode does not provide exclusive fullscreen or input
forwarding. The unresolved driver cancellation limitation still applies.

## PDH and stability follow-up

Compared 9dad573 with a6bd16d and the original 15dd038 capture query.
The native query construction, counter names, initial collection, formatted
array retrieval and preflight checks were unchanged. All four failed
records in 9dad573 have memory readings but no CPU, power or thermal data.
The code discarded PDH error codes. A null array, failed registration and
failed collection were indistinguishable. The failure occurred in the
fixture before the live Python worker started. Rebuilt original code
succeeded in both execution contexts. Current counter registration,
permissions and immediate post-prime sampling work. The specific historical
Windows failure cannot be recovered from those JSON files.

- Persist PDH statuses and thermal instances in native results. Reject
  partial thermal arrays, disappearing zones and late polling even when
  the next poll succeeds. Previously filtering could hide the same invalid
  zone across all arrays. The live guard now checks freshness during waits
  too. Other experiments retain their existing optional-counter filtering.
- Restore 25 seconds between cases. A start hold during qualification
  prompted an additional idle check for headroom. No threshold was raised.
- The Release build emitted C4530 for both native tools. Enable MSVC
  /EHsc on these two targets for C++ stack unwinding during exceptions.
  NPU buffers still remain owned until request retirement or confirmed
  cancellation. The child wait and terminate paths remain bounded.
- Confirmed capped stage histories, fixed slot and mailbox ownership and
  separate cumulative counters. Explicit JSON scope distinguishes rolling
  latency and resource windows from session totals. The fixture harness
  checks child exit and repeats retained frames with fresh buffers and a
  separate blocking request on the same compiled NPU model. This shares
  the validated color implementation and cannot detect common model errors.

See [qualification evidence](BENCHMARKS.md#continuous-validation) for
counter diagnostics, thermal holds and measured limits.

The Release rebuild completed without C4530. Python 3.14.7 passed
`python -m compileall -q experiments` and all 17 tests under
`python -m unittest discover -s experiments/tests`. Added regressions
cover partial arrays, zone loss, stale polls and cooldown followed by
a stop. During the real thermal abort the Intel NPU plugin rejected
cancellation. The in-flight request reached a confirmed terminal state
before release. No capture or presenter process remained on either
post-stop check. Recovery from an indefinitely blocked driver remains
unverified. The continuous lifecycle and focus probes were not run after
the abort.

## Presenter and thermal review after 993547c

The local CMake cache had an empty CMAKE_CXX_FLAGS_RELEASE. The prior
Release CL.command.1.tlog contained /EHsc but no optimization switch.
The old object retained out-of-line byte-vector indexing symbols.
The new presenter compile log includes /O2 and dumpbin /disasm shows
PSHUFB. The measured comparison uses explicit /Od as a proxy for the
previous default. The CMake change is scoped to the presenter and
separate test targets. Shared headers keep the timed loops and presenter
in sync. The build used MSVC x64, with a run-time SSSE3 capability check.

In the previous ten-second 960x540 depth-2 case, 101 of 398 completed
outputs never reached Present. The mailbox replaced 83 and 18 publish
attempts found it busy. The converter alone averaged 18.01 ms.
A capped admission now requires an acknowledged output and an elapsed
minimum interval. This limits work upstream without waiting on the mutex
or queuing extra frames. It cannot guarantee presentation of a frame.

The old thermal abort followed native runs of 9, 17 and 1 readings at
64.05, 82.05 and 97.05 C. The 30 s 640-wide runs also showed long
plateaus followed by jumps. Poll times progressed while power varied.
This is consistent with cached or coarsely refreshed telemetry. Neither
the refresh cadence nor the underlying die-temperature history is known.
The guard therefore reduces work on a prolonged plateau even below the
start gate. It checks again before submission and during retirement.
A stop never recycles unresolved buffers. Cancellation remains best
effort and a permanently blocked plugin can still delay shutdown.

Regression coverage includes exact luma and BGR comparisons, capped
admission before input consumption, no catch-up after a stall, thermal
reduction and stop, and terminal waiting after unsupported cancellation.
See [CPU and live results](BENCHMARKS.md#color-and-pacing-revalidation).

## CPU sensor and freshness correction

The historical plateau rule above conflated temperature equality with
publisher failure. The live NPU path now checks SM2 publication time
and the independent monotonic polling watchdog. Temperature equality
alone causes neither reduction nor shutdown. Maximum temperatures and
throttle flags override lower averages. The observed SM2 layout includes
two low-power E-cores and two CPU Package channels. Tests cover both,
incomplete publications, clock stalls, valid repeats, optional fan loss,
high ACPI or CPU readings, throttle flags and a blocked fixture launch.
The established terminal-wait logic remains unchanged.

All 30 tests passed with `python -m unittest discover -s experiments/tests`.
`python -m compileall -q experiments` succeeded. The [practical gate](BENCHMARKS.md#practical-720p-preflight)
stopped before any new device work. No native capture or presenter
process remained. Live shutdown, borderless focus, output equivalence,
stale frames and memory growth still need safe hardware validation.

## Integration audit through 81d039c

The [phase 24–31 review](../research/OPTIMIZATION_SUMMARY.md) lists the evidence,
candidate boundaries and exact regression commands. This review supersedes
older operational advice. Historical measurements keep their original meaning.

- The refactor admitted starts below 95 C even with active throttling and
  permitted missing CPU coverage. The [blocked color case](../results/native_runtime/color_timing_20261217T192109.291319Z.json)
  illustrates the blind spot. ACPI was 78.05 C while a CPU core and package
  reached 98 C. An average or a thermal zone can conceal a hot core.
- Windows 07 and supervised NPU and research paths share one guard. Require
  SM2 CPU coverage, a progressing publisher and healthy ACPI. Fail on PDH
  initialization errors, invalid or duplicate zone names, changed coverage,
  polling gaps, active or unresolved throttling and passive limiting.
  Historical SM2 maxima alone remain diagnostic. Fan data remains optional.
  Native capture independently enforces ACPI thresholds with compile-time
  boundary checks. It cannot verify CPU health by itself.
- Restored three cool start readings, the 75 C gate, live 15/s reduction,
  85 C stop and 95 C emergency. The live launcher now returns 4 on an
  emergency instead of reporting generic failure. Native start holds return
  3. Both stop progression. The new single-arm screen checks candidate
  identity and rejects missing, affected or insufficient coverage.
- A rejected research submission could previously leave a phantom pending
  request. Mark ownership in flight after successful submission with Ctrl+C
  deferred. Check the sampler before submission. Live shutdown retains slots
  until terminal confirmation even when cancellation is unsupported.
  A permanently blocked runtime call can still delay cleanup indefinitely.
  Blocking compilation, synchronous inference and native driver calls cannot
  be preempted by a Python poll. No recovery guarantee is implied.
- The controlled reference uses separate synchronous storage after drain.
  It detects processing differences on sampled inputs. An error common to
  both paths before that boundary needs the independent padded-row packing
  tests. Software tests cannot verify WGC delivery, driver coherency, sensor
  update cadence or hardware cancellation.

The two suites passed 44 and 32 tests. They include synthetic telemetry,
publication progress, emergency exit classification, cooldown and screen
stops, rejected submission, held requests, IPC and pixel checks. Six Release
targets and the host-only heap self-test passed. No hardware qualification
or gaming readiness follows.

## Monitoring simplification and source check

The base diagnostics and safety guard previously fetched the high-precision
PDH array twice per sample. Both now use the same strict array. Ordinary
telemetry retains its existing filtering. One CPU maximum feeds both the
diagnostic label and the emergency check. Current recognized throttle flags
and unresolved metadata give different stop reasons. A historical maximum
alone leaves the fixed cap intact. The independent native watchdog and
pre-launch checks protect different processes and remain in place.

The local [Win32_TemperatureProbe](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-temperatureprobe)
query returned zero instances. No LibreHardwareMonitor or OpenHardwareMonitor
WMI namespace was present. The bundled Level Zero SDK 1.37.0
`include/level_zero/zes_api.h` sensor enumeration at lines 7856-7867
does not establish individual CPU core or CPU throttling coverage.
Retain read-only SM2 for CPU monitoring. ACPI alone cannot qualify a run.

Both [regression commands](../research/OPTIMIZATION_SUMMARY.md#software-regression-procedure)
passed (46 and 32 tests). New checks cover a single strict array fetch,
historical-only throttling without rate changes, absent optional diagnostics,
collection failure and a CPU emergency with missing zone data. The
[controlled screen](BENCHMARKS.md#720p-rgb24-qualification) stopped before launch.
