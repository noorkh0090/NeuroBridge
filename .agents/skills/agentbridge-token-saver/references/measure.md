# Local measurements

Resolve scripts relative to this skill, leaving the working directory at the target project. Use Python 3.11+ and trusted paths. Run only the operation needed.

- python scripts/audit.py --source FILE_OR_SESSION_DIR --project PROJECT --limit 3 --turns 3
  Scope to the requested account and project. Use --json for local processing. Report largest turns, repeated reads, tool output and warnings. Missing ephemeral logs cannot be reconstructed. Never dump the transcripts.
- python scripts/project.py analyze REPORT.json
- python scripts/project.py compare BEFORE.json AFTER.json
  Use a trusted agentbridge.toml defining results, patterns, profiles, marker, match and fields. Prefer explicit reports. If unavailable, extract only validated numeric fields locally and check timestamps and run conditions.
- python scripts/benchmark.py --project PROJECT --tokens
  Optionally append --binary TRUSTED_CLI or --mcp-server TRUSTED_STDIO_ENTRY. This runs real local tools on synthetic fixtures and may read a matching archive. Requires Git. Only run when those tools and paths are trusted. Optional tokenizer needs a local o200k_base cache. Never install dependencies to manufacture a result.
- python scripts/preview.py LOG
  Preview selected lines and size without uploading a file. Raw output remains at LOG. A preview cannot certify success.

For the native CLI use a trusted agentbridge executable or the known Windows installation at ~/.agentbridge/bin/agentbridge.exe. Subcommands include map, status, changes, find TERM, log PATH, analyze PATH FIELD, thermal PATH FIELD, compare BEFORE AFTER FIELD and project compare BEFORE AFTER. Without it use local search, CSV or JSON parsing and focused ranges.

For RTK use rtk gain only as its own aggregate. For Context Mode check the relevant profile's MCP registration and a synthetic successful call. Check hook configuration and actual execution separately. Configuration, a request and a successful execution are distinct states. Record cache hits and tool events only when observed.

Count input plus output once. Cached input is part of input and reasoning is part of output. Derive uncached input only when both counts are present and consistent. Check provider totals for mismatches. Avoid counting cumulative snapshots or the same events across multiple sources. Keep quota, cost, bytes, tokenizer estimates and observed tokens separate.

Compare identical inputs on each route independently. Calculate percentage reduction as 100 × (original − processed) / original for a positive baseline. Include overhead, regressions and missing evidence. Never attribute cache hits to the skill or sum overlapping reductions. A smaller preview that drops material evidence fails the comparison.
