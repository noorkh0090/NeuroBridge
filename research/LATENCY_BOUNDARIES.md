# Latency boundaries

Use monotonic QPC. Compare like cohorts and count missing IDs.

| Name | Start → end | Interpretation |
|---|---|---|
| Historical dequeue interval | Consumer dequeue → successful preview Present return | Includes intervening host work and waits. Queued GPU work can finish later. |
| Return backlog | Source Present return → estimated render completion | Intel PresentMon render-present timing relative to matched API entry. Check outstanding fences independently. |
| Capture delivery | Estimated completion → WGC callback | Includes scheduling. Cannot isolate DWM or capture API cost. |
| Host age | Before source pacing → preview Present return | Includes intentional waits. Excludes later presentation. |
| Display-event age | Before source pacing → positive OS display event for that ID | Same start for native and external. Never physical input-to-photon. |
| Incremental age | Paired difference of mean display-event ages, same source resolution and pacing | Whole-system effect including interference and selection. Neither a per-frame copy time nor a difference across resolutions. |

## Reproducing the 6.22 ms

Run `.\.venv\Scripts\python.exe -B research/experiments/phase77/history.py` on the [swap archive](../results/phase59_20261220T181657.200435Z/swap.json). [Phase 59](PHASE_59_FRAME_DELIVERY.md) used a 60 Hz GDI paint source, 4 ms WGC interval, Q1 Hybrid NPU and three flip buffers. [delivery.cpp](experiments/phase59/delivery.cpp) records dequeue in field 1 and nonblocking Present return in 15. [suite59.py](experiments/phase59/suite59.py) filters successful status 1 on field 16 for paint IDs returned inside each 1.5 s window, allowing drain.

Pooled mean/p95/p99 are 6.2193 / 7.3444 / 8.7061 ms across 267 successful calls, including five repeat IDs. Eight of 270 paints have no useful submission. Missing paints contribute no latency. No source draw, WGC delivery, inbox residence before dequeue, later presentation or panel measurement. The swap test had no concurrent heavy renderer and no reliable saturation figure. Buffer-count sensitivity was real within that experiment. A regression cannot be inferred from the later distributed-light renderer's display age. Historical analysis reproduced offline. Live Hybrid rerun excluded to keep inference disabled.
