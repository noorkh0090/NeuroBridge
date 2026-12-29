# Phase 78A integration review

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
