# Gaming integration handoff

## Phase 81B - playable GPU control

Run `.\nb.cmd play platformer quality` for a pinned Godot demo with
900p linear scaling at 1080p. See [measurements and commands](PHASE_81B.md).
Confirm motion and real focus transitions manually. The rate attachment
is diagnostic only. No live NPU path here. Keep the 81A planes and
81B fit/proof folders under build. Three learned coefficients lost to
fixed detail. Eligible NPU maps were two frames old in replay. Before
more training, test whether phase-aware features beat the fixed filter.

## Phase 81A - temporal evidence

[Reproduction, results and decision](PHASE_81A.md). The 64-pose VALAR
capture and two synthetic graphs ran. Passive ACPI labels were affected.
On held-out views the raw four-history selector recovered 43.57% with
target access. Adding the host TAA anchor raised this to 58.39%. The
causal baseline regressed. Keep GPU defaults. No training or live neural
integration. Test a pre-DoF residual basis on saved HDR planes before any
new capture. Keep depth and UI handling separate from the gaming path.

## Phase 80F - VALAR presets

[Current results and reproduction](PHASE_80F.md). Passive-only thermal policy supersedes
all older cooldowns, thermal gates and thermal retries below. Keep execution timeouts
and cancellation. 80D lifecycle subsequently passed. 80E screens now complete.
For this host prefer 1080 mixed or 900 selective 2?2 and latency one only with sync.
No production promotion. Avoid native 2?2 and training the four-filter head.
The temporal investigation continued in 81A. Retain the existing GPU fallback.

## Phase 80E - historical VALAR shading

[Results and commands](PHASE_80E.md#validation-and-next-safe-run). The later
80D rates and reverse sessions completed. Do not repeat them to recover data.
Selective 2×2 passed the 720p sample screen. GPU mean 5.984 vs 6.652 ms for 1×1.
Mixed policy and budget feedback passed build and offline checks only.
The earlier lifecycle attempt stopped at 96.05 °C ACPI with exit 104. No automatic retry.
Later lifecycle and scene-size checks are recorded in 80F.

## Phase 80D - VALAR early depth

[Commands and evidence](PHASE_80D.md). Fusion, reverse and visible completed.
Keep host scaling. A learned gain reached composition but missed opaque shading.
The first Tier 2 attempt stopped at 98.05 °C ACPI. See 80E for later evidence.

## Phase 80C - independent D3D12 host

[VALAR commands, timings and limits](PHASE_80C.md). Use `nb.cmd research80c screen`
for the guarded replay. Compare `reverse` and `queue` for longer timing.
Keep the host scaler as the reduced-resolution speed control. Preserve native
when refresh-bound. No NPU, commercial-game or generic window speedup established.

## Phase 80B - raster and display

[Commands and measured limits](PHASE_80B.md). Native when refresh-bound, 864p
for loaded GPU research. Count synchronized events separately from tearing.
Keep gameplay and neural options unchanged. No automatic game integration.

## Phase 80A - owned renderer

[Build, evidence and manual qualification](PHASE_80A.md). After the initial passive stop,
14 cases completed. 864p gained 49.1% in loaded submission rate. Light work
favored native. Recover missing PresentMon joins before inferring display
gains. GPU-only fixture, optional thermal coverage insufficient. Keep 8R unchanged.

## Phase 79B - experimental scheduler

[Evidence and commands](PHASE_79B.md). 8R is opt-in. Compare with 8 and
3 at matched rates. Check joined event coverage first. Full traces remain
local. Inspect copy readiness before considering changes to inference.

## Phase 79A - feature branch

See [neural gaming](PHASE_79A.md) for guarded fixture commands, clock
semantics, results and limitations. Phase 78D remains isolated in PR #1.
Keep GPU gaming as the default. No demonstrated neural advantage. Live
game validation and uninterrupted lifecycle qualification remain open.

## 78D - interactive policy and Alpha

Ordinary continuous gameplay no longer starts application thermal monitoring.
Automated fixtures explicitly request qualification. Release builds of both
runtime variants, nb build/check and 127 focused tests passed (experiments/tests,
phase63, phase77, phase78a and test_refs). The [guarded cycle](../results/phase78b_launcher_20261230T054741.784792Z/launcher.json)
resumed twice but lost foreground before completing resize and exit. The
[isolated resize](../results/phase78a_launcher_20261230T055114.372620Z/launcher.json)
verified stop and release, not reactivation. Reproduce via
`python -B research/experiments/phase78a/launcher78.py cycle` or `resize` with
an uninterrupted foreground desktop. Require continuous recovery confirmation
before release. See [play instructions](../docs/GAMING_TESTS.md).


[Alpha review](BRANCH_INTEGRATION.md#alpha-review) ? [Recovery](EXTERNAL_REFERENCES.md#portable-recovery) ? [Backlog](RESEARCH_BACKLOG.md)

Use `.\nb.cmd gaming` for the GPU baseline. The user reported excellent Elden Ring image quality, good responsiveness and good frame rates with EASU Low Latency and EASU + RCAS Smooth. Minor stutter also occurred without NeuroBridge. This is subjective feedback without a matched frame trace. Silksong remains unqualified on this path. A borderless window can expose desktop size even with lower internal rendering resolution.

Next suggested branch after integration is `feature/matched-game-trials` for C13 and C14. Validate true client and capture sizes, compare native with EASU on a repeatable user-driven route, and distinguish source events from preview events. Require full joins and retain interrupted evidence. No automated games. Keep the watchdog and cooldown. Check [the latest measured limitations](#presentation-decision) before proposing neural work.

## Phase 78B gaming handoff

[Launch and exit](../docs/GAMING_TESTS.md#quick-start) with `.\nb.cmd gaming`. Keep **standard HWND, Low Latency**. Sharp is the default GPU scaler. Native is the bypass control. No NPU request runs. Manual testing is appropriate with a controller and an allowed capturable SDR window. Neither game nor exclusive fullscreen has been qualified.

## Presentation decision

Two short reversed Sharp pairs per comparison, free-running owned 720p source, 1080p60 desktop, 1 s warm-up, 3 s cohort, 25 s cooldown. Equal-weight block means. Age spans source scheduling to the first matched positive OS display event for each distinct ID. P95 is the average of block p95s. The measurements cannot establish physical display or input latency.

| Matched arm | Source/s | Outstanding | Return to WGC ms | Positive IDs/s | Age ms | P95 ms |
|---|---:|---:|---:|---:|---:|---:|
| [Standard HWND](../results/phase78b_20261229T072354.364064Z/comparison.json) |44.00|3|91.26|41.67|166.57|176.47|
| DirectComposition |43.50|3|91.96|39.17|168.27|180.47|
| [Standard HWND](../results/phase78b_20261229T072619.631689Z/comparison.json) |44.00|3|91.17|39.33|166.71|177.56|
| Unredirected HWND |43.83|3|91.10|40.67|166.66|176.57|

All eight blocks passed final-frame Sharp replay, focus and hit-test samples, and complete source and preview joins. Source mode stayed composed flip. DirectComposition lost 2 and 3 positive IDs/s. Unredirected HWND changed by -1.67 and +4.33/s. Neither recovered the upstream queue. Keep both opt-in. This comparison holds the shader constant and does not estimate a gaming speedup from FSR.

[PreviewSurface](experiments/phase63/presentation.hpp) uses three buffers and a single D3D12 direct queue. The [composition chain](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgifactory2-createswapchainforcomposition) uses flip sequential, stretch, ignored alpha and one committed visual. The other paths use flip discard. Both experiments request no redirection bitmap. The existing [layered and transparent window](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features) retains cross-process click-through. No pointer hooks or focus stealing on resume.

Gameplay takes the newest WGC lease after retiring the next of two slots. The D3D11 cropped copy signals a shared fence waited on the GPU. The allocator and capture lease survive through D3D12 completion. A busy nonblocking Present gets no retry or accumulating FIFO. The next opportunity uses fresh input. Any future independent lane needs its own retained input and same-ID result, with no wait on the base queue.

The [AMD headers and license](experiments/phase78a/AMD-FSR-LICENSE.txt) correspond to R29. Keep both original headers beside [easu.hlsl](experiments/phase78a/easu.hlsl). SM5.1 uses display-coded SDR BGRA8 input, RGBA8 UNORM output, actual input/output dimensions and guarded 16x16 tiles. Optional RCAS uses two stops below maximum, clamped neighbors and a reused GPU scratch image. No external reference path is required.

## Owned-window checks

- [Initial discovery failure](../results/phase78b_launcher_20261229T072859.509171Z/launcher.json) preceded capture. A separate Win32 geometry check observed a resizable decorated client changing from 1280x720 to 654x945 after message processing. A fixed decorated test frame preserved size. No desktop settings were changed.
- [Integrated checks](../results/phase78b_launcher_20261229T073047.852540Z/launcher.json) submitted 84 EASU previews from 1280x720 cropped at (1,38) in 1282x759, and 57 EASU + RCAS previews from borderless 1600x900 via Smooth DirectComposition. Both 2.016 s checks produced nonuniform opaque 1080p output with byte-exact replay of the final dispatch after drain. This is a resource and repeatability check. Different modes and sizes preclude a speed comparison.
- Continuous Sharp restored capture three times on minimize, focus switch and client resize, then released on the exit message. Continuous sessions have no timed completion flag. The resize action stretches the fixture's original swap chain to exercise resource recreation. The separate 900p run draws at 900p. [Source close](../results/phase78b_launcher_20261229T073248.557334Z/launcher.json) released in 156 ms. [Decorated Sharp](../results/phase78b_launcher_20261229T073507.260458Z/launcher.json) submitted 86 previews in 2.015 s after the final callback cleanup change.
- Still manual or unverified: physical hotkey, pointer targeting, long sessions, device removal and monitor changes. On device loss stop and restart after recovery. No automatic backend retry. A game that destroys its source window requires reselection.

Reproduce from the root with the existing x64 MSVC, Windows SDK, CMake and project environment. Commands below select individual checks. Hardware commands require the owned 1080p60 desktop. Review each and stop on error or emergency.

```powershell
$py = '.\.venv\Scripts\python.exe'
$d = 'research/experiments/phase78a'
& $py -B -m unittest discover -s $d
& $py -B "$d/scalers.py" --build-only
& $py -B "$d/suite78.py" dcomp
& $py -B "$d/suite78.py" flip
& $py -B "$d/launcher78.py" integrated
& $py -B "$d/launcher78.py" close
& $py -B "$d/launcher78.py" sharp
```

## Historical Phase 78A handoff

[Controlled comparisons](PHASE78A_EXTERNAL.md) · [Source audit](PHASE78A_TECHNOLOGY.md) · [Manual test instructions](../docs/GAMING_TESTS.md#quick-start)

**No game qualification yet.** The [two-second fixture checks](../results/phase78a_launcher_20261229T065544.287429Z/launcher.json)
completed Native and Stretch. Native had 84 bracketed process events. Stretch cropped
1280×720 at (0,0), queued 85 previews in 2.016 s and released the window and worker.
Its 84 process events lacked enclosing samples. Do not infer game FPS.
Decorated Sharp stopped during foreground acquisition with “Window changed”.
The exact reason the selection became invalid is unknown. The fixture now completes
its client layout before showing and records startup focus and final client size.
The [next independent lifecycle preflight](../results/phase78a_launcher_20261229T065805.264924Z/launcher.json)
stopped before a block at 97.05 °C ACPI. CPU package and core readings were unavailable.
No retry. Preserve the 95 °C emergency rule and current watchdog. No games were started.

For a **new, safe, operator-initiated** check use the idle primary 1080p60 desktop.
Review each result and stop on error. These commands build automatically and do not start games.

```powershell
$test = 'research/experiments/phase78a/launcher78.py'
& .\.venv\Scripts\python.exe -B $test sharp
& .\.venv\Scripts\python.exe -B $test lifecycle
```

Require actual decorated crop, matching window identity, nonzero timed output and
clean release. Check `transition_verified`, `child_exited` and `preview_released`
for resize, minimize, foreground switch, close and exit. The lifecycle test posts
the exit message to our own worker. Check the physical shortcut manually.
Only then proceed to the short [manual comparisons](../docs/GAMING_TESTS.md).

## Historical Phase 77 handoff

[Evidence and controls](PHASE77_END_TO_END.md) · [Manual trial](PHASE77_END_TO_END.md#manual-trial)

Run `.\nb.cmd gaming` in an interactive desktop. Start with Native and then Sharp
on the same 720p route. T selects ten seconds. Check focus, controls, HUD and
stutter. Keep 25 s between trials. Stop on an error or emergency. No automatic retries.
Sharp passed a two-second fixture launch. Stretch did not acquire focus in its
launcher check. Neither game is qualified. Leave inference off. Preserve native
1080p as the quality reference. A capped run requires a user-selectable game limiter.
The 41.952 Hz owned-source result is not a universal game cap.

Review `results/phase77_20261228T164544.095066Z/comparison.json` first. Compare
`paired` within each source_mhz group. Older DXGI samples are incomplete.
Process event counts in gaming mode have no frame marker or display-latency claim.

## Phase 76 source queue handoff

[Results and limits](PHASE76_UPSTREAM_PACING.md). Research only, no inference.
Use the owned renderer, primary 1080p60, idle desktop, existing PresentMon SDK
and service. No recording or playback. Ctrl+C cancels. Assess the current
watchdog each time. Stop on error or emergency and do not auto-retry.
From repository root, run offline tests and then independent guarded stages.

```powershell
$py = '.\.venv\Scripts\python.exe'
$suite = 'research/experiments/phase76/suite76.py'
& $py -B -m unittest discover -s research/experiments/phase76
& $py -B $suite calibrate
$ref = 'results/phase76_20261228T093020.546666Z'
& $py -B $suite screen --archive $ref
& $py -B $suite confirm --archive $ref --pct 97
```

The example reference reproduces the archived targets. For fresh calibration
set $ref to the completed calibrate output folder before the screen. Review
the screen before choosing the most useful percentage for confirmation.
The optional baseline stage adds the unmarked diagnostic and remains unverified
after the guard fix. Do not substitute an incomplete run. For offline reanalysis
use analyze --archive on a copy of a result directory. It writes comparison.json.
Check per-metric sample counts, exact replay, unique markers, source and preview
join coverage, paired deltas and source rate loss together.

# Phase 75 display pacing handoff

[Decision and evidence](PHASE75_DISPLAY_PACING.md). Owned 720p source, primary
1080p60, idle desktop, no recording or video. Use the existing shared PresentMon
service and SDK. Keep prior archives. Run separate guarded stages in order,
inspect coverage before ranking, stop on emergency or execution error and
never auto-retry. Ctrl+C cancels. Each group includes its own cooldown.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase75
.\.venv\Scripts\python.exe -B research/experiments/phase75/suite75.py observer
.\.venv\Scripts\python.exe -B research/experiments/phase75/suite75.py screen
.\.venv\Scripts\python.exe -B research/experiments/phase75/suite75.py pairs
```

Use poolB instead of pairs for the selected B comparison of WGC depths 4
and 2. No sweep of the rejected preview policies. For offline analysis on a copy of an
archive, use analyze followed by the directory containing raw.json.gz.
This rewrites comparison.json there. The arm field identifies the preview
policy. mode identifies the underlying Phase 74 path. Check batches, all
matched denominators, markers, aggregate sample counts and paired_delta
before interpreting improvements. Each delta contrasts the named arm with
B, or the depth-4 control for pool experiments.

# Phase 74 Sharp isolation handoff

[Findings and limitations](PHASE74_BACKPRESSURE.md). Use an idle primary 1080p60
desktop without video, recording or Skydive. The existing PresentMon service
and SDK are needed. No elevation. Only the owned window runs. Run in order for
a new supervised campaign, inspecting coverage, markers and status after each
stage. Stop on errors or emergency. Do not automatically repeat an aborted case.
Ctrl+C stops the runner. No inference.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase74
.\.venv\Scripts\python.exe -B research/experiments/phase74/suite74.py check
.\.venv\Scripts\python.exe -B research/experiments/phase74/suite74.py isolate
.\.venv\Scripts\python.exe -B research/experiments/phase74/suite74.py pairs
```

Each command after tests builds sequentially and creates its own results/phase74_UTC.
Check the complete flag before interpreting comparisons. Read detail_fields for
the per-dequeue trace layout. Timing columns are milliseconds, negative GPU
durations indicate unavailable data. Only row zero stores the session replay flag.
Do not combine the earlier Phase 73 evidence with these results.

# External source queue handoff

The [Phase 73 screen](PHASE73_UPSTREAM_QUEUE.md) stopped at a 96.05 °C
ACPI zone reading. No automatic retry. Keep the desktop idle, no playback,
recording or Skydive, primary 1920×1080 at 60 Hz. The existing PresentMon
service and SDK are required for observed arms. No admin rights or installation.

From the root, inspect the saved comparison or run offline tests first.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s research/experiments/phase73
```

For a new supervised campaign with a fresh passing watchdog only, run
`.\.venv\Scripts\python.exe -B research/experiments/phase73/suite73.py screen`.
Check each complete block, marker loss, decoder activity and matched source
and preview event counts. If the screen, monitoring and coverage pass, run
the same command with `confirm` instead of `screen` for three alternating
pairs. Keep prior partial data separate. Ctrl+C cancels. The harness launches
only its own fixture. No inference or production mode changes.

## Controlled Bistro qualification

From the repository root, keep the UI idle, the primary display at 1920×1080
60 Hz, and recording and Skydive off. Selecting a profile declares the prepared
condition. Never automate personal browser sessions. Run isolated first with
no intentional video. For background, manually start two YouTube videos and
keep both playing during the full sequence. Record any pause, occlusion-related
suspension or external load. Confirm decoder activity in the session counters.
An open tab or decoder activity alone cannot prove two continuing streams.

```powershell
.\.venv\Scripts\python.exe -B research/experiments/phase72/suite72.py --profile isolated
.\.venv\Scripts\python.exe -B research/experiments/phase72/suite72.py --profile background
.\.venv\Scripts\python.exe -B research/experiments/phase72/suite72.py --offline
```

The [Phase 72 report](PHASE72_CONTROLLED_VALIDATION.md) links the completed isolated
records. The background command is pending on the same builds. The expiry
follow-up had decoder activity and is excluded from isolated comparisons. Check the
session's completed list, telemetry and matched profile deltas before comparing.
Ctrl+C cancels. Do not retry a stopped case automatically.

## Optional visual review of Intel Bistro

No Skydive session is needed for [the timing suite](PHASE66_REALISTIC_RASTER.md). Keep visual inspection tools closed for measurements.

1. From the checkout root run `.venv\Scripts\python.exe -B research/experiments/phase66/suite66.py --build-only`. Use the printed isolated directory. This machine's clean build produced `build\b66_s1akamx4\Build\VRS-DoF.exe`. Do not use the earlier diagnostic build in b66.
2. For supervised visual inspection use a PowerShell session without NB66 set, enter that Build directory and run `.\VRS-DoF.exe`. This standalone original UI does not run the Python watchdog. Use the guarded suite for workloads. For a passive Skydive review just open the [comparison sheet](../results/phase66_20261222T125554.257606Z/crops.png) instead.
3. Expect the Bistro street and **Sample settings** on the left. F1 toggles the UI. Verify Intel Arc, DirectX12, 1920×1080 client, Vsync off, DoF on, original high shading complexity and gradient filter off. Stop if the application restores the wrong size. Select None, static rates or Tier1_DoF_Driven. Set maximum rate 4×2, transition offset −0.25 / 0.05 / 0.25 and the same camera. Use **Show VRS visualization** separately from image scoring.
4. Inspect window grilles, awnings, wet pavement, signs, material seams and changes of focus. Watch for misplaced coarse shading as silhouettes cross the focal plane. Compare full-size frames before judging text.
5. **Scripted tests** contains **Run quality analysis**, **Run perf analysis**, **Optimize material horiz/vert VRS preference** and **Optimize material VRSRateOffsets**. These original long procedures differ from the bounded suite. Do not launch them during this review. They write reports under `Build\AutoBench\<timestamp>` or change working materials. **STOP SCRIPT** cancels the original script. Close via Alt+F4.
6. Automated output includes `Build\q0_0.png` through `q7_2.png`, host66.txt, gpu66.txt and log.txt. Compact data goes to a new `results/phase66_<UTC>/`. Ctrl+C interrupts the supervised run. Only inspect owned sample frames.
