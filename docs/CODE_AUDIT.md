# Engineering audit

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
