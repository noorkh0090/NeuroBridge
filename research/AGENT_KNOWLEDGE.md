# How OpenVINO organizes engineering work

All paths here refer to [snapshot O](references.md), including the original archive names. These are observations about upstream material. No instructions were activated, scripts run or skills installed.

## Discovery and boundaries

The archive has 15 directories under `.claude/skills/`, each with a `SKILL.md`. The unpacked copy uses `.codex/skills/`. Each entry has a name and a description that routes by symptom or task. Some are short pointers into a maintained engineering guide. Others embed the procedure and defer details to references. The archive's `.agents/skills` link targets `../.claude/skills`. On disk it is a file containing the old target. See also `ov-github-actions-ci/SKILL.md` line 210. Renaming one folder preserves many relative guide links but breaks the old discovery path. Neither a working alias nor automatic Codex activation was established.

A second system in `.github/agents-prototype/` contains 13 role descriptions and 10 skills. The GitHub entry point `.github/copilot-instructions.md` lines 10–13 expects the alias and a particular review delivery format. `.github/workflows/agentic_workflows_check.yml` and the ci-doctor Markdown and lock files address workflow generation. GitHub tokens, remote jobs, packaging, agent delegation, Claude directory conventions and host-specific tool permissions are separate dependencies. Markdown checklists and evidence rules can inform a Codex review manually. Nothing here demonstrates that a Claude installation is necessary to reason about kernels, or that Codex can run the workflows unchanged.

## Who investigates what

| Source in the prototype | Division of work and handoff |
|---|---|
| `enable-operator.agent.md` lines 12–50, `analyze-and-convert.agent.md`, `onnx-expert.agent.md`, `pytorch-expert.agent.md` | Classify a conversion failure before changing a plugin. Distinguish source framework, frontend translation and missing core semantics. The conversion, conversion-issues and verify-conversion skills separate reproduction from comparison. |
| `core-opspec.agent.md`, `frontend.agent.md`, `transformation.agent.md`, `cpu.agent.md`, `gpu.agent.md` | Map spec, translation, graph fusion and device implementation to different owners. Skills cover add-core-op, add-fe-op, add-fusion-transformation, add-cpu-op and add-gpu-op. GPU orchestration lines 16–32 separate build, primitive wiring, reference kernel and tests. |
| `npu.agent.md` lines 36–58, 73 onward | Report compile errors or actual benchmark evidence and explicit skip reasons. Its shared KV-state folding example asks whether applying a pass again preserves shared state. That specific transformer problem has no demonstrated bearing on ESPCN. There is no corresponding add-NPU-kernel skill in this set. |
| `verify-implementation.agent.md` lines 8–20, `package-builder.agent.md`, `deployer.agent.md` | Verification has an independent build, test and inference role. Bootstrap, package production and submit-draft-pr involve side effects and require separate authorization. |

## Engineering playbook

Paths below abbreviate `.claude/skills/<name>/SKILL.md`. Ranges identify the relevant sections. The last column is proposed practice only.

| Skill and evidence | Upstream technique | Application to NeuroBridge |
|---|---|---|
| `ov-debug` 8–23, `ov-debug-matcher-pass` 40–124 | Check build capabilities first. Filter matcher logs by name, use per-pass statistics and locate registration before inspecting a failing pattern. CPU/GPU debug flags require the corresponding build. | First localize a discrepancy to capture, host conversion, graph, plugin or presentation. A retail NPU driver need not expose these logs. |
| `ov-write-transformations`, `ov-transformation-tests` 9–10, `src/common/transformations/docs/writing_tests.md` | Pair rewrites with graph tests. Check expected structure and cases where the rewrite must stay inactive. | For preprocessing fusion, compare intermediate Y values, borders and final BGR against a frozen independent path. Include a wrong-range negative control. |
| `ov-gpu-kernel-design` 3–41 | Select architecture, subgroup width, operand layout and tiles before tuning block IO, registers, barriers, shared local memory and tails. | Start with the pixel layout, stride and edge contract. DPAS matrix tiles have no established advantage for packing BGR. |
| `ov-gpu-kernel-perf` 3–12 | Establish an equivalent baseline, isolate a kernel, inspect register spills and memory traffic with profiling or ISA evidence. | Attribute queue waits separately. Include readback and format conversion in the final comparison even if a GPU kernel wins in isolation. |
| `ov-gpu-kernel-verification` 3–13 | Separate generated source, ISA, binary and output evidence. Use both controls and data that expose mistakes. Require a regression to fail on the broken path. | Compare identical frames, vary row pitch, poison unused slots and detect stale frames. For arithmetic reorderings also inspect rounding at saturation boundaries. |
| `ov-lto-issues` 8–56, `.github/instructions/lto-issues.instructions.md` 7–27 | Inspect production lifetime defects separately from compiler false positives. Scope a justified test suppression to the test target. Android Clang LTO coverage is configuration-specific. | Record MSVC configuration and the active SIMD dispatch. Validate release code with the same checks as the reference. |
| `ov-public-api-review` 31–63, `code-review` 21–45, 150–280 | Identify the affected consumer and break mechanism, seek counterevidence, verify compatibility and tests at the exact reviewed revision. | Review mapping offsets, ownership states, device assertions and handle lifetime on both sides of an IPC or FFI change. |
| `ov-ensure-coding-style` 10–26, `ov-gguf` 36–52, `ov-update-pytorch-version` 17–216 | Scope checks to changed targets, identify format ownership, triage layer failures and revalidate broader consumers. | Reuse the sequencing. GGUF and PyTorch upgrade procedures are outside the pinned IR path. |
| `ov-github-actions-ci` 52–79, 162–197, `ov-agentic-workflows` 22–71, 127–150 | Distinguish source from generated workflow files, constrain tools and outputs, check generated artifacts and read budgets. | A build receipt, a skipped device test and a numerical pass should remain distinguishable in a review. |

## Context management and adoption limits

O `.github/workflows/ci-doctor.md` lines 165–174 caps an investigation at ten source files and 400 lines per file, favoring a small window around the failing symbol. The remediation workflow `.github/workflows/ci-doctor-remediation.md` line 146 uses a separate allowance of roughly 15 files and eight searches across fixes. These are local workflow budgets. `.github/workflows/ci-doctor-mq.md` lines 52–65 routes through Copilot and lists Claude alongside other models. Model routing, repository discovery aliases and skill content are three different portability questions.

`code-review` lines 15 and 43–45 favor a fresh review context and relevant surrounding code. `ov-agentic-workflows` line 65 describes diff-first file/search budgets and explicit stop conditions. The GPU skills route to particular chapters of `src/plugins/intel_gpu/docs/ocl_perf_guide/`. Filtering noisy matcher output and handing off a symptom, version, smallest reproducer, control and unresolved question limits context growth. No universal token allowance or measured token savings were established.

The useful part for this project is the evidence sequence. Preserve a failing case, identify its owner, change one variable, validate independently and retain the counterexample. The upstream contribution policy in `AI_USAGE_POLICY.md` and its CI delivery rules apply to that project. They confer no authority over this repository.
