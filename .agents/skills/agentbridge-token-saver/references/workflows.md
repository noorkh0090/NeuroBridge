# AgentBridge procedures

Select one relevant section. CLI examples below use the trusted AgentBridge executable as a prefix. Use the local equivalents in SKILL.md when missing.

## ab-build
Use the repository build command. Save complete local UTF-8 output in an ignored directory and capture the native exit code immediately. Use log PATH for a preview. Inspect raw failures and preserve the original status. Run the full required checks. Avoid piping filtered output into another filter.

## ab-benchmark
Verify identical hardware, build, workload, units, warm-up and sample windows. Run compare BEFORE AFTER FIELD on each requested numeric field. Record sample counts, mean delta and tail percentiles. Check dropped samples, spikes and variance in raw data. Report mismatched conditions separately. Never infer plan credits from bytes.

## compact-review
1. Identify one symbol or diagnostic. Search locally with git grep or cargo run -- find TERM. Check working tree changes and relevant untracked files.
2. Inspect matching code and dependencies. Broaden the search when uncertain. Avoid rereading unchanged material.
3. Run all relevant checks and capture full logs locally. Keep exit status separately. Use cargo run -- log PATH for a preview. Inspect raw failures and missing evidence before deciding.
4. Report objective, paths and diff, tests and outcome, remaining risks and next action. Exclude credentials and unrelated history.

## ab-documentation
Review changes, untracked files and affected public commands. Verify examples and update only relevant README, usage and PROJECT_MAP sections. Keep AGENTS.md short. Remove obsolete duplicates only after preserving constraints. Check links and git diff --check.

## ab-npu-validation
Find the selected device, compiled execution devices, profiling output, fallback options and run logs. Check for CPU/GPU fallback and unsupported operations. Verify actual device execution on hardware when available. Report unverified if only configuration or build evidence exists.

## ab-session-handoff
Check current branch, HEAD, status, changes and untracked work. Summarize goal, decisions, files, checks with exit codes, unresolved risks and next command. Keep raw logs private. Save locally only if requested and ignored. On resume verify HEAD and new changes before relying on the summary.

## ab-thermal-analysis
Identify sensor, sampling interval and units. Run thermal PATH FIELD for each numeric sensor. Distinguish peaks from sustained intervals using original timestamps and inspect throttle flags separately. Report missing samples and workload differences. Do not infer throttling from temperature alone or modify device settings.

## ab-regression-check
Inspect changes and affected callers. Run required tests on matching fixtures, compare exit codes and full diagnostics against baseline. Use compare BEFORE AFTER FIELD for timings. Flag missing tests, new warnings, omitted failures and environment differences. Do not accept savings that change decisions.

## ab-project-bootstrap
Inspect existing instructions, status, manifests, CI and entry points. Use map as a tracked sample and check relevant untracked files. Create or merge PROJECT_MAP.md with real entry points, build/test commands, generated paths and dependencies. Preserve user instructions. Link the map once in AGENTS.md if missing. Check git ignore before saving local output. Never install packages or change global settings as part of discovery.

## ab-project-navigation
Start with PROJECT_MAP.md, status and changes. Search with find TERM. Check untracked paths and expand omitted matches via git grep -n -F -e TERM. Read callers, tests and relevant ranges. Use explicit rtk git status for routine status if available, or Context Mode for large outputs. Use one filter per command. Check the original whenever evidence is missing.
