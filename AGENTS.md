# NeuroBridge — Agent Instructions

## 1. Project Mission
NeuroBridge is an experimental heterogeneous computing project for practical
AI acceleration across CPU, GPU, and NPU, initially targeting real-time frame
interpolation and super-resolution without requiring native game integration.
Success means measurable user benefit, not merely high NPU utilization.
All performance and interoperability claims must be validated experimentally.

## 2. Target Environment
- Windows 11; HP 15-fd1043ne; Intel Core Ultra 5 125H (Meteor Lake).
- Integrated Intel Arc GPU (7 Xe cores); Intel AI Boost NPU (11 TOPS).
- 16 GB DDR5 dual-channel shared system memory.
- Initial environment: Python 3.14.7 and OpenVINO 2026.5.1.
- CPU, GPU, and NPU discovery has succeeded; inference is not yet validated.
- Verify the active interpreter, installed packages, and device properties locally.
- Python is for experiments; introduce C++ only when the assigned task needs it.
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
- Do not modify BIOS, registry, drivers, power limits, firmware, or system settings.
- Do not bypass hardware protections, thermal limits, or anti-cheat mechanisms.
- Prefer external capture and offline games for initial graphics experiments.
- Do not inject into game processes unless explicitly authorized and appropriate.
- Make stress tests bounded, configurable, and interruptible with Ctrl+C.
- Release resources and stop workers cleanly on interruption or failure.
- Do not install system-wide software, request elevation, or expose secrets.
- Never delete user files or overwrite existing benchmark results without permission.

## 8. Verification and Documentation
- Run focused syntax checks and lightweight tests for changed code.
- When hardware is available, run a small real-device smoke test if safe.
- Validate outputs, shapes, and numerical sanity where relevant.
- Do not run prolonged stress tests or launch games automatically without permission.
- Record exact commands, actual outcomes, and tests that could not be executed.
- Prefer official Intel, OpenVINO, Microsoft, and upstream project documentation.
- Cite relevant technical sources in documentation; distinguish facts from hypotheses.
- Update only the documentation needed to run and understand the current task.

## 9. Git and Repository Hygiene
- Check repository status before editing; do not discard unrelated changes.
- Do not commit, push, switch branches, or rewrite history without permission.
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
