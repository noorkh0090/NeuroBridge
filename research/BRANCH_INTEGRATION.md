# Branch integration

## Alpha review

Proposed **v0.1.0-alpha**, pending review. No tag. Phase 78B tip 3953006 contained main 893217b, 83 commits ahead and none behind, including identical public animated banner and diagrams. Its 1,220 tracked files represented 269,864,967 logical bytes including 249,240,140 under results. Retain the evidence and keep it out of future runtime packages. No tracked executable, DLL, ZIP, object file or external source tree was required. The two reviewed AMD headers and MIT notice live beside easu.hlsl. Older optional research scripts have drive defaults. GPU gameplay requires neither these roots nor downloaded source projects.

**Validation scope.** Clean checkout of tracked files into a new ignored build subtree with the existing Python 3.11.9 environment, OpenVINO 2026.5.1 and installed MSVC/SDK. No reused CMake tree. Release capture, presenter, SIMD, source73, both runtime63 variants and scaler78 built. To reproduce on a clean checkout with that environment, run the following from the root.

```powershell
.\nb.cmd help
.\nb.cmd build
.\nb.cmd check
.\nb.cmd gaming
.\nb.cmd play
$py = '.\.venv\Scripts\python.exe'
& $py -B -c "import sys; sys.path.insert(0,'research/experiments/phase73'); import suite73; suite73.build()"
& $py -B -c "import sys; sys.path.insert(0,'research/experiments/phase63'); import launch; launch.build(True); print([launch.graph(m).outputs for m in 'ACDH'])"
& $py -B research/experiments/phase78a/scalers.py --build-only
& $py -B -m unittest discover -s research -p test_refs.py
```

Gaming refresh and exit and legacy invalid-selection rejection exercised the menus without launching games. 242 offline tests across 26 suites passed including five recovery tests. A retained R1 ZIP restored into a temporary root with matching tree hash. Upstream transport was mocked. Clean-machine installation, actual device recovery, physical hotkey, long play and general gaming advantage remain unverified. Review the historical evidence volume and license scope before merging. Recommend review now and a manual alpha after sign-off. Keep main protected and use `feature/matched-game-trials` next.

### Neural compatibility boundary

[Legacy runtime](PHASE_63_GAMING_RUNTIME.md) uses phase63/launch.py, runtime.cpp, platform.cpp and weights.json. GPU Sharp uses sharp.hlsl. The four FP16 graphs were constructed offline from tracked weights. Compact A, multi-task C and residual D use [1,4,90,160] inputs and outputs with phase61/guide.hlsl. Hybrid H uses phase57/fractional.py and phase58/hybrid.hlsl, [1,4,360,640] to [1,9,360,640]. All require 720p to 1080p, explicit OpenVINO NPU and compatible shared heaps. Build success does not qualify inference. No external model download or prior compiled blob is necessary.

Both variants share WGC geometry, client crop, callback teardown, device matching and GPU resources. Legacy play uses a remembered choice, one slot, host fence waits around copy and packing, asynchronous inference and ordered drain. The gaming build defines NB_QUEUE73 and selects two-slot GPU dependencies, latest leases, presentation preferences, FSR and lifecycle recreation. Never route a neural profile through this ring by changing its policy number. A future unified menu should first dispatch explicitly to unchanged sessions, invalidate stale mode preferences and validate shapes. Before sharing resources, retain same-frame inputs through terminal callbacks, test shutdown with an unavailable cancellation API and verify exact identity under resize. Keep the GPU session independent of inference. See X17 in the [backlog](RESEARCH_BACKLOG.md).

## Phase 78A integration review

## History and scope

Fetch and compare tips before review with `git fetch origin`, `git branch -avv`, `git merge-base HEAD origin/main` and `git log --left-right --oneline origin/main...HEAD`. The initial tracked worktree was clean. GitHub had no matching PR at discovery.

| Branch at entry | Local and remote | Unique history |
|---|---|---|
| main | Local `c5ea6da`, remote `893217b` | Local main was the merge base. One remote-only identity and documentation commit. |
| research/native-runtime | Both `98892c1` | 59 commits after the base, all ancestors of the active branch. The local phase61-baseline tag points here. No unique work remains to integrate separately. |
| research/phase62-neural-models | Both `7d5b7cb` | 79 ahead, one behind remote main, including 20 additional commits after native-runtime. |

Merge `c83def5` brought origin/main into research, retaining both parents. Only README conflicted. Keep the public banner, generator, diagrams and evidence navigation, and restore the research launcher and measured limitations. Verify `git diff --exit-code origin/main HEAD -- docs/assets tools/branding`. No direct main updates, branch deletions, tag changes or history edits.

The public ESPCN and external-window launchers are distinct from research `gaming` and the owned-source suites. No automatic NPU selection in gaming. Phase 78A extends [evidence](PHASE78A_EXTERNAL.md), without promoting the experimental interval change, EASU or a neural backend. Prior experiments deliberately keep independently reproducible implementations. The evolving shared runtime needs review of both NB_QUEUE73 and legacy builds.

## Hygiene and verification

At entry, `git ls-tree -rl` gave 425 files / 157,580,213 logical bytes on public main versus 1,165 / 267,271,691 on research. Results account for 247,281,550 research bytes. The largest file is an earlier 24,986,710-byte GPU AVI. Three 23,569,186-byte NPU AVI paths reference the same Git blob (`4868bd9c`). Deleting those would break per-run evidence and would not shrink existing history. No verified disposable tracked build/cache tree was found. Keep evidence, ignore local IDE, bytecode, CMake presets and build outputs. Avoid adding future duplicate videos when one referenced artifact and per-run hashes suffice. No external project tree, runtime binary, model download or new dependency is included.

Two old CMake caches named a removed VS Community installation. `nb.build_tree` now configures a side tree when the cached MSBuild is gone and keeps the expected Release output path. Existing valid caches are reused. The queue and scaler research targets use the existing toolchain discovery. Tested with MSVC 19.52, x64 Build Tools and SDK 10.0.26100, Python 3.11.9 and OpenVINO 2026.5.1. The optional EASU experiment needs the two pinned local MIT headers. Build and test from the repository root:

```powershell
.\nb.cmd build
.\nb.cmd check
.\nb.cmd help
.\nb.cmd list
$py = '.\.venv\Scripts\python.exe'
& $py -B -c "import sys; sys.path.insert(0,'research/experiments/phase63'); import launch; launch.build(True)"
& $py -B -m unittest discover -s experiments/tests
Get-ChildItem -Directory research/experiments/phase* | Where-Object {
    Test-Path "$($_.FullName)/test*.py"
} | ForEach-Object {
    & $py -B -m unittest discover -s $_.FullName
    if ($LASTEXITCODE) { throw "Regression in $($_.Name)" }
}
```

Release capture, presentation, fused SIMD, legacy runtime, queue-enabled runtime, owned renderer and scaler built. Pinned-model and SIMD check, help, list and gaming refresh/exit worked. 230 offline tests across 25 suites passed including affected reruns after cache recovery. The [handoff](TEST_HANDOFF.md) records incomplete launcher checks and the independent safety stop. No live game validation or general compatibility claim.

## Merge decision and future branches

**Draft for review.** Review the large historical evidence delta separately from runtime changes. Confirm the clean Windows setup, foreground/crop behavior and pending lifecycle tests before approving. Keep `main` stable and public. Use short-lived branches from updated main for scoped fixes, and isolated research branches for changes with uncertain cost, safety or image quality. Continue on this research branch until consolidation is approved. Require PR review and evidence for changes to defaults. Archive completed experiments through the research index, compact traces and reproduction commands. Tag only verified milestones. No additional permanent integration branch is needed.
