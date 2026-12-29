# NeuroBridge entry points

- [Usage](docs/USAGE.md) covers environment setup and experiments.
- [Parallel benchmark](experiments/03_parallel_benchmark.py) writes timestamped JSON under results/.
- nb.cmd retains the existing experiments/nb.py launcher and research shortcuts.
- The gaming shortcut runs research/experiments/phase77/gaming.py. See research/BRANCH_INTEGRATION.md.\n- [Report fields](RESULTS_SCHEMA.md) documents agentbridge.toml. [Handoff](SESSION_STATE.md) tracks verification.

## Optional saved-report analysis

Install the project-aware AgentBridge build from [PR 1](https://github.com/noorkh0090/AgentBridge/pull/1) in its own checkout with `.\setup.ps1 -Install`. Python 3.11+ must be on PATH. No MCP or RTK required. Run from this repository in PowerShell.

```powershell
.\nb.cmd analyze
.\nb.cmd analyze results\parallel_benchmark_20261211T091601.716253Z_c2131e3f.json
.\nb.cmd compare
.\nb.cmd compare results\before.json results\after.json
```

Replace the last two filenames with distinct matched reports. Automatic selection uses the newest one or two matching files by local modification time. A Git checkout can reset times. Verify printed paths. Missing tools return a nonzero status only on analysis commands. No capture, game or device work is launched.
