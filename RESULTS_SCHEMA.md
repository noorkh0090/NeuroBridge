# Saved report profiles

The version 1 [configuration](agentbridge.toml) maps nested JSON keys to display labels. Paths are relative to the checkout and must resolve under results/. Raw measurements remain unchanged.

| Profile | Required data | Comparison checks |
| --- | --- | --- |
| parallel | NPU requests/s in npu_only and gpu_and_npu, plus concurrent NPU p95 latency in ms | Workload, input shape, precision, requests, measurement window and performance hint |
| window | session.useful_fps and session.capture_fps in frames/s | session.display_wh |

The [parallel sample](results/parallel_benchmark_20261211T091601.716253Z_c2131e3f.json) uses scenarios → scenario name → devices → NPU. Window support requires a session object in external_window_*/metrics.json. Other layouts need a separate profile. Missing or nonfinite numbers, failed status and mismatched comparison fields stop analysis. Absence of status alone does not prove success.

Deltas are second minus first. Check mode, source resolution, drivers, duration, queues, power settings, background load and completion in both originals. Summary values are reported directly, never re-averaged across runs.
