# External gaming

## Quick start

1. Open the game yourself in a **1280x720** or **1600x900** SDR window on a 1080p screen.
2. Run `.\nb.cmd gaming`, pick its number (R refreshes), then **3 Sharp** or **4 AMD EASU**.
3. Press **Enter twice** for Low Latency and continuous play. Focus the game within 12 seconds. **Ctrl+Alt+F10** exits. Terminal Ctrl+C also stops the session.

**Silksong** - Try 720p Sharp first. Compare EASU for thin edges and text.
**Elden Ring** - Try 720p EASU with a controller. Try 900p only with GPU headroom.
These are starting points for manual trials. Neither game is qualified. Respect capture restrictions and stop on blocked or black output.

- **1 Native** leaves the source alone. **2 Stretch** uses DXGI. **5 EASU + RCAS** adds mild sharpening.
- Presentation **1** uses interval zero. **2 Smooth** requests interval one and can increase delay. Both use standard HWND. Append D for experimental DirectComposition or F for unredirected HWND. If unavailable, restart with 1 or 2 alone. No automatic hardware retry.
- Alt+Tab or minimize suspends continuous GPU play. Return to the same window to resume. Supported resize changes recreate capture. If the game replaces its window, reselect it. Borderless requires a capturable client below monitor size. Output preserves aspect ratio and is capped at the monitor or 1080p. Exclusive fullscreen and HDR are unverified. Clicks pass through without absolute pointer remapping.
- **S** adds counters. **T** saves a ten-second sample under `results/gaming_*.json`. Keep focus and compare Native with your scaler on the same route, allowing 25 seconds between runs. Process Present calls and preview submissions do not measure game display FPS. Stop on any emergency. See [fixture results](../research/TEST_HANDOFF.md).

Continuous play and optional counters need no temperature sensors or cooldown.
Timed trials retain the research safeguards. A desktop-sized borderless client
may already be at the output ceiling. The capture size includes any decorations.
Internal render size is unknown. Choose Native or use a smaller window.

## Experimental neural preview (feature branch)

For a **1280x720 client and 1920x1080 output**, run `.\nb.cmd gaming` and
select **6 Compact**, **7 Multi-task**, **8 Residual** or **9 Hybrid**.
For a manual scheduling comparison, use **8** for the existing Residual
path or **8R** for [experimental copy-aware admission](../research/PHASE_79B.md).
Keep the same presentation preference and source rate. Choose 3 for Sharp.
Use standard HWND (no suffix). 900p remains GPU-only.

These choices need an available OpenVINO NPU and matching assets. Standard
HWND only. Choose **2 Smooth** for an initial test. Enter starts continuous
play, **T** requests a guarded ten-second sample. Inspect neural_positive,
positive and matched in the saved summary. Missing display evidence is unknown.
The NPU must compile and execute. Late or unavailable per-frame detail uses
GPU Sharp and can account for the entire run. The legacy reference remains
`.\nb.cmd play`. For regular play keep options 3-5.
See [measured limitations](../research/PHASE_79A.md).

## Earlier experimental Elden Ring trial

1. On a 1920×1080 display, start the game yourself in **Windowed, 1280×720**. Use a controller or relative mouse input. Leave hardware protections enabled.
2. From the repository root run `.\nb.cmd play`. Choose the game by number and **1 GPU Sharp**. Confirm the client size. Return focus to the game if Windows keeps the terminal active.
3. **Ctrl+Alt+F10** closes processing. Minimize, close or resize the source to stop. Ctrl+C works from the terminal.

Use `.\nb.cmd monitor` for two-second dequeue and submission rates. For an optional comparison select **2 Compact NPU** on the same scene. Enter recalls the last backend. Use a short first trial only after emergency conditions clear. Stop for stalls, lost focus or incorrect output. The click-through preview keeps the original desktop pointer coordinates. It cannot remap an absolute mouse cursor to the scaled UI.

The Windows project venv, OpenVINO GPU plugin, CMake, x64 MSVC and Windows SDK are required. The first invocation builds Release. No game plugin, injection or prior benchmark pass. Protected capture, exclusive fullscreen, game support and performance are unverified. See [Phase 63](../research/PHASE_63_GAMING_RUNTIME.md) for the interrupted measurements. `.\nb.cmd research63` runs only the owned renderer.

## Historical Silksong manual comparison

## First manual trial

The following qualification procedure concerns the legacy launcher. No game starts automatically.
Keep all watchdogs and protections enabled. Stop on emergency, failed monitoring,
lost focus, stalls or incorrect output. Allow 25 seconds between cases.

### Controlled qualification

Run `.\nb.cmd build` and `.\nb.cmd check`. On a display larger than 1280x720,
after current safety checks pass, run the owned source in one PowerShell terminal:

~~~powershell
.\build\Release\native_window_capture.exe --fixture-source --width 1280 --height 720 --fps 60 --seconds 45
~~~

In a second terminal run `.\nb.cmd`. Choose **NeuroBridge capture test**,
Spatial, 30, 10 seconds and Y. Verify the crop, moving markers, aspect,
foreground input, no recursion and clean child exit. Inspect metrics.json and
the native record for nonzero useful submissions, no staging or readbacks,
sensible drops and no watchdog failure. In a separate cooled trial verify
Ctrl+Alt+F10 exits. Do not proceed if any check fails.

Before any Detail game trial repeat controlled qualification with a fresh
fixture using `--seconds 90` on the source and `.\nb.cmd benchmark` in the
second terminal. Require both cases to complete with matching geometry,
NPU-only execution for Detail, exact verification and no emergency.
Watch moving text and edges for halos and flicker. Respect the same cooldown.

### Manual Silksong

Only after qualification, manually open an allowed windowed offline scene.
Compare the same route and settings in native 1080p, unscaled 1280x720
and 1280x720 Spatial. For bypass select 1 or simply leave NeuroBridge off.
For Spatial use `.\nb.cmd`, select the actual source, then 2, 30, 10 and Y.
Use a controller. Reverse order on a second pass. Record game frame times
with an existing permitted counter, perceived input response, image quality
and matched energy where available. Log HT disabled as user-reported.
NeuroBridge submissions are not game FPS. Exit on any capture restriction.

<details>
<summary>Historical Elden Ring research protocol, superseded for game use</summary>

**Status — no-go.** The [passive check for 640x360 to 1280x720 at 30 FPS,
depth 1](BENCHMARKS.md#720p-at-30-fps-and-depth-1) detected throttling and
101 C Core Max before capture. Defer even a short monitored trial. No current cap or
queue depth is qualified. Assess 720p independently with the
[practical suite](USAGE.md#practical-qualification). A safe pass at 720p
does not require a 1080p pass. The earlier [pacing revalidation](BENCHMARKS.md#color-and-pacing-revalidation)
completed six ten-second trials without output loss. The first 30-second
trial stopped under the former equal-value rule. A plateau alone
cannot establish whether firmware refreshed a reading. Neither cap qualifies for gaming. The earlier [controlled run](BENCHMARKS.md#continuous-validation)
reached 97.05 C with no game running. Seven cases completed. The remaining
matrix and interactive lifecycle checks are unqualified. Do not proceed
with the manual comparison under these conditions. Complete the controlled
[stability matrix and lifecycle checks](USAGE.md#continuous-operation)
first. Stop if any stage fails, required thermal counters are unavailable,
or capture is disallowed. This protocol launches nothing.

## Historical first manual trial

Offline checks on the launcher passed 62 experiment tests and 42 research
tests. Both larger sizes passed offline shape and Q1 color equivalence checks. Release capture, presenter and both color targets built. Compile-time
checks covered 16:9, wide and negative-origin monitor rectangles. Tests used
mock windows and exit statuses, checked unsupported sizes before inference,
and exercised existing child shutdown and request lifetime tests. No actual
foreground, hotkey, game, display or live NPU behavior was verified.

~~~powershell
python -B -m unittest discover -s experiments/tests
python -B -m unittest discover -s research/experiments
~~~

**Deferred.** The [last passive observation](BENCHMARKS.md#phase-43-sensor-identity)
reached 102 C. No game was opened. First resolve the emergency, pass the
controlled checks above and verify this launcher with the external fixture,
including visible output, hotkey, focus, aspect ratio and clean shutdown.
If the watchdog fails or an emergency occurs, stop.

Elden Ring is a candidate only. [Bandai Namco's PC graphics notes](https://www.bandainamcoent.com/news/elden-ring-patch-notes-v1-09)
do not establish the required client sizes or capture compatibility.
Use the game's own offline and windowed options if available. A compatible
borderless source must meet the same size rule. Exclusive fullscreen is
outside this mode. Keep game protections enabled. Do not force a size,
modify game files or work around blocked capture.

After [building and listing windows](USAGE.md#external-game-mode), confirm
the actual title and select 640x360 if offered. Replace the example title
below with the complete listed text. The command attaches to an already
running window. It does not start the game.

~~~powershell
python -B experiments/08_live_upscaling.py --window-title "ELDEN RING" --input-resolution 640x360 --output-resolution 1280x720 --processing-cap 30 --queue-depth 1 --seconds 10 --stats
~~~

The capture worker crops borders and title bars automatically. Stop if
the client size is unsupported or the crop cannot be verified.
960x540 to 1920x1080 requires separate qualification. Start with both
experimental flags off. Use a controller and keep the game foreground.
If Windows refuses the focus request, select the game with Alt+Tab.
Expect a centered 16:9 preview on its initial monitor. Other desktop
content can remain visible outside the preview. Clicks pass to underlying
windows without coordinate conversion. Avoid pointer input outside the
source. Stop with Ctrl+Alt+F10 or Ctrl+C on a blank or frozen picture,
input loss, recursion or distortion. Check child exit and the saved
metrics before any longer comparison.

## Prepare one reproducible scene

1. Use the same laptop, AC supply, display, refresh rate and existing
   power configuration throughout. Record game build, driver, OpenVINO,
   commit, graphics preset, ray tracing, synchronization and frame cap.
   Keep background work constant. Do not change drivers or global settings.
2. Manually start the game offline using its supported menu options.
   Keep protections intact. Use a windowed mode compatible with WGC.
   Never inject code, hook rendering, force unsupported sizes or bypass a
   blank or blocked capture. Keep unrelated windows out of the test.
3. Pick a cleared route from the Church of Elleh grace. Set the same
   in-game time, wait for comparable weather, and face the same landmark.
   Use a controller. Stand still for 10 seconds, pan for 20, walk out
   for 15 and retrace for 15. Discard trials interrupted by combat,
   loading or weather changes. Warm the scene before recording.
4. Apply the [thermal gates](USAGE.md#practical-qualification) to every arm.
   Stop on emergencies, failed required readings or instability.
   Keep 25 seconds between trials. Record optional telemetry where permitted
   and group affected or incomplete measurements separately.

## Compare the same view

| Arm | Render and display setup | Question |
|---|---|---|
| A | Native panel resolution with NeuroBridge closed | Native quality and performance |
| B | Reduced resolution in an unscaled window with NeuroBridge closed | Rendering headroom |
| C | Same reduced render size with an existing conventional non-AI scaler at the target size | Cost and quality of ordinary scaling |
| D1 | Same reduced source, ESPCN x2, depth 1 | Cost of one in-flight request |
| D2 | Repeat D1 at depth 2 | Throughput versus queue delay |

For a 1920x1080 target, prefer 960x540 input if available. A 640x360
input produces 1280x720 and belongs in a separate comparison. Use only
sizes actually exposed by the game. Record WGC content and client sizes,
including any borders. If C is available only through another display
mode, record that confound. If unavailable, mark C missing. Never call
an unmatched client size a native-resolution comparison.

Use the same visible target area for C and D. If the game obscures the
preview or loses focus, stop and record the failure. Do not judge quality
from a partially occluded preview. Disable no protections. For the older
resizable preview comparison below, record it as a separate mode. Select
only the game from the numbered list and confirm the displayed size.
For timed D runs use the command below, changing depth to 2 for D2.

~~~powershell
python experiments/08_live_upscaling.py --capture-exe build/Release/native_window_capture.exe --presenter-exe build/Release/native_window_present.exe --select-window --queue-depth 1 --seconds 60
~~~

Start the route when output begins. The software measurement starts
before the first visible preview, so record start uncertainty. Return
focus to the source manually if needed. Run three rounds, reversing the
order in round two and rotating the starting arm in round three.
Keep the timestamped JSON files separate. Do not enable image samples.

## Record and decide

Record run ID, arm, actual sizes, source FPS and frame-time p95/p99
from the same permitted monitor, system CPU, GPU/NPU engine scope,
memory trend, package watts, temperature peak and throttling. For D
also record WGC sequences/s, output-ready FPS, DXGI submissions/s,
both drop counts, present interval p95/p99 and dequeue-to-submit p95.
Mark missing measurements unavailable. Physical FPS and input-to-photon
delay require independent instrumentation. Check HUD text, fine foliage,
shimmer in motion, camera response, focus and stale frames.

Compare B against A for rendering headroom and D against B for overhead.
Compare D against C at matched size for image benefit and pacing.
Report medians and ranges across rounds. Reject gaming readiness on
thermal stops, persistent stalls, lost input, accumulating delay, orphaned
workers or failed correctness checks. Higher submission rates alone do
not establish smoother gameplay.

</details>
