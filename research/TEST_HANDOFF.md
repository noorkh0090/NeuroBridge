# Controlled Bistro qualification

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
