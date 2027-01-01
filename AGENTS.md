# NeuroBridge — Agent Instructions

## 1. Project Mission
GPU + NPU must deliver a better gaming experience than GPU alone.
Compare against native bypass and the strongest practical GPU-only alternative under
matched conditions. Measure responsiveness, frame pacing, quality and energy per useful
frame. Identify rendering work removed or replaced and include transfer and contention
costs. Utilization alone is not success. Prefer GPU alone when the NPU adds no net value.
Deploy independently through capturable game windows. Require no source changes,
game plugins, injection, process modification, game-specific support, built-in
DLSS/FSR/XeSS, engine motion vectors or depth. Use owned renderers for experiments
only. Research alternatives within this external deployment boundary.
Preserve current runtime contracts unless explicitly changing them within scope.
The current game launcher caps output at the smaller of the monitor and 1920x1080
and treats fixed 2x ESPCN as legacy research. Declare processing sizes and method.
All performance and interoperability claims must be validated experimentally.

## 2. Target Environment
- Windows 11; HP 15-fd1043ne; Intel Core Ultra 5 125H (Meteor Lake).
- Integrated Intel Arc GPU (7 Xe cores); Intel AI Boost NPU (11 TOPS).
- 16 GB DDR5 dual-channel shared system memory.
- Initial environment: Python 3.14.7 and OpenVINO 2026.5.1.
- Historical inference results are in docs/BENCHMARKS.md. Verify current capabilities
  for the specific workload when authorized and safe.
- Choose languages, frameworks and runtimes by demonstrated value. No migration is required.
- Do not assume specific power limits, driver capabilities, or API support.

## 3. Task Scope and Context Discipline
- Treat the current user request as the boundary of the task.
- Complete only explicitly requested tasks; do not implement future phases.
- Inspect relevant existing files before editing; avoid unrelated repository scans.
- Preserve existing working code and user changes.
- Prefer small, reviewable diffs over broad refactors.
- Do not create speculative abstractions, scaffolding, or placeholder features.
- Ask for clarification only when a consequential decision cannot be resolved safely.
- Do not duplicate project plans, research notes, or large logs in this file.
- Keep this file concise and under 200 lines; change it only when requested.

## 4. Engineering Standards
- Write clear, simple, modular code with descriptive identifiers.
- Keep functions focused and dependencies minimal.
- Use type hints and concise comments where they improve understanding.
- Prefer documented, stable APIs over undocumented workarounds.
- Verify API signatures against the installed version or official documentation.
- Handle expected errors explicitly and provide actionable messages.
- Avoid silent exceptions, fake implementations, and unnecessary complexity.
- Use portable paths and configurable parameters; avoid machine-specific paths.
- Use English for source code, comments, CLI messages, and repository documentation.
- Use the project interpreter via `python -m pip`; verify environment isolation.
- Do not add dependencies or download large models unless required by the task.

## 5. Hardware and Performance Rules
- Before optimizing, check what hardware, drivers, the OS and the engine already
  do automatically. Distinguish capability, driver availability, application
  activation and observed execution. Prioritize unused capabilities or measured
  incremental gains. Avoid duplicating optimized functionality without evidence.
- Consult [the backlog](research/RESEARCH_BACKLOG.md) and
  [external registry](research/EXTERNAL_REFERENCES.md) before building equivalents.
  Update affected idea IDs with evidence when implemented, rejected or deferred.
  Use `nb.cmd refs` for optional snapshots. Inspect existing solutions and reuse proven components
  when their contracts, deployment costs and licenses fit. Keep technology choices open.
- Preserve successful baselines. Separate blocked attempts from measured failures.
  Judge hybrid changes by end-to-end gaming benefit against the optimized GPU-only path.
- For renderer ablations, verify the targeted work is active and repeat the intact
  control. Treat deleted effects as diagnostics until a quality-matched replacement
  demonstrates full-frame savings including synchronization and fallback.
- Follow [the engineering workflow](docs/ENGINEERING_WORKFLOW.md) for experiments.
  Inspect existing code and measurements, search relevant Intel sources, isolate
  a measurable bottleneck and select the simplest justified approach.
- Preserve an independent control. Change one variable, verify correctness and
  ownership, then compare matched runs when safe. Reject regressions and record limits.
- Select only relevant repository skills under `.agents/skills/`. Treat downloaded
  sources under `NPU&&GPU/` as read-only evidence. Never run their automation or publish them.
- Explicitly select the requested inference device for device-specific tests.
- Never silently substitute CPU, GPU, AUTO, or HETERO for an NPU-only test.
- Verify compilation and real inference; device discovery alone is insufficient.
- Treat supported operators, precisions, and tensor layouts as device-dependent.
- Minimize copies, allocations, synchronization, and unnecessary CPU work.
- Prefer bounded queues, reusable buffers, and asynchronous inference when justified.
- Keep the 16 GB shared memory constraint in mind; avoid unbounded allocations.
- Treat GPU/NPU zero-copy interoperability as an unverified hypothesis until measured.
- Account for shared memory bandwidth, package power, and thermal contention.
- Do not trade correctness for throughput or claim generated FPS equals native FPS.
- Do not assume an optimization helps; compare it against a measured baseline.

## 6. Benchmark Integrity
- Establish a baseline before changing performance-related behavior.
- Keep workload, settings, resolution, duration, and test conditions comparable.
- Separate warm-up, compilation, initialization, and steady-state measurements.
- Use a monotonic high-resolution clock for elapsed-time measurements.
- Synchronize asynchronous work correctly before recording completion times.
- Report throughput and latency separately; define what each measurement includes.
- Record device, model configuration, precision, versions, and test parameters.
- Report relevant latency percentiles and sample counts where applicable.
- Repeat measurements when practical; disclose variability and limitations.
- Distinguish measured values, derived values, estimates, and design targets.
- Never fabricate benchmark data or claim tests passed without executing them.
- Label synthetic workloads as synthetic; do not generalize them to game performance.
- Save structured results with timestamps; preserve original measurements.
- If hardware or telemetry is unavailable, report it as unavailable, not zero.

## 7. Safety and System Boundaries
- Follow the [emergency and measurement policy](docs/ENGINEERING_WORKFLOW.md#experiment-gates).
  Ordinary interactive play (gaming, play and continuous selected-window modes)
  never requires sensors, thermal polling, temperature stops, FPS limits or cooldowns.
  Preserve cancellation, device errors and OS/hardware protections. For automated
  research, timed benchmarks and qualification keep cooldowns, ACPI watchdogs, critical stops and cancellation. Retain buffers through terminal confirmation.
  Keep HWiNFO optional. Do not restore historical startup or warning thresholds, thermal FPS limits
  or throttle-based correctness failures. Report completed measurements even with throttling
  or missing optional sensors. Prior holds never decide a new run. Check current emergencies.
- Do not modify BIOS, registry, drivers, power limits, firmware, or system settings.
- Do not bypass hardware protections, thermal limits, or anti-cheat mechanisms.
- Prefer controlled scenes in an owned renderer or authorized offline test environments.
- Do not inject into or modify game processes.
- Make stress tests bounded, configurable, and interruptible with Ctrl+C.
- Release resources and stop workers cleanly on interruption or failure.
- Do not install system-wide software, request elevation, or expose secrets.
- Never delete user files or overwrite existing benchmark results without permission.

## 8. Verification and Documentation
- Run focused syntax checks and lightweight tests for changed code.
- Run a small hardware smoke test only when relevant, in scope and safe.
- Validate outputs, shapes, and numerical sanity where relevant.
- Do not run prolonged stress tests or launch games automatically without permission.
- Record exact commands, actual outcomes, and tests that could not be executed.
- Prefer official Intel, OpenVINO, Microsoft, and upstream project documentation.
- Cite relevant technical sources in documentation; distinguish facts from hypotheses.
- Update only the documentation needed to run and understand the current task.

## 9. Git and Repository Hygiene
- Check repository status before editing; do not discard unrelated changes.
- For user-requested development phases, after completion and validation, inspect
  git status and git diff. Stage only relevant project changes and review the staged diff.
  Exclude credentials, private data, build artifacts and unrelated local files.
  Commit descriptively and push the active research or feature branch to its matching
  origin branch unless directed otherwise. Never force push or push directly to main.
  Integrate through reviewed PRs. See [branch strategy](research/BRANCH_INTEGRATION.md).
  Verify the remote branch SHA equals local HEAD and report the pushed hash and
  GitHub URL. Report the exact reason for any failure. Do not claim an unverified push.
- Do not switch branches or rewrite history without permission.
- Keep virtual environments, caches, large models, binaries, and raw benchmark logs
  out of version control unless explicitly selected for publication.
- Preserve existing repository conventions; add directories only when needed.

## 10. Definition of Done
Before finishing a task, provide a concise report containing:
- What was implemented and which files changed.
- Exact commands to run the implementation.
- Actual validation results and any failed or unexecuted tests.
- Known limitations, assumptions, and blockers.
- Stop after the requested scope; do not start the next phase automatically.

## Tool selection for Codex
Use [$agentbridge-token-saver](.agents/skills/agentbridge-token-saver/SKILL.md)
by default for NeuroBridge work without waiting for an explicit invocation.
Keep required checks intact. Load supporting references only as needed.
Do not run setup checks, benchmarks or configuration scans unless requested.

- For routine Git summaries use `rtk git status` and `rtk git diff` when RTK is
  available. Use raw Git for exact paths, complete patch review and before staging.
- Use PROJECT_MAP.md for navigation and targeted searches for callers. Check
  SESSION_STATE.md against HEAD when resuming. Read only relevant sections first.
- For saved NeuroBridge measurements use AgentBridge via `.\nb.cmd analyze FILE`
  or `.\nb.cmd compare BEFORE AFTER` with explicit matched paths. Inspect original
  JSON for missing metrics, unexpected results or unsupported layouts.
- Preserve build and test commands, full local logs and original exit codes.
  Preview long UTF-8 logs with `& "$HOME\.agentbridge\bin\agentbridge.exe" log PATH`.
  Inspect raw failures and skipped diagnostics before deciding. Run required tests.
- For other large non-sensitive reads prefer Context Mode MCP ctx_execute or
  ctx_batch_execute with a specific question. Keep private data local.
- Choose one route per operation. Never feed one summary into another. If a tool
  is missing, fails or omits needed evidence, use the original source directly.
  Never require these tools to run a build, game or test.
