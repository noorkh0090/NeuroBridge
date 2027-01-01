"""Synthetic scheduling trace only. No desktop, device or sensor access."""
from collections import deque
from datetime import UTC, datetime
import json
from math import ceil
from pathlib import Path
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))
from adaptive import Adaptive, BUDGET

# End ms, source Hz, independent request time ms, presenter stalled
TRACE = [(2000, 30, 8, False), (5500, 60, 9, False), (8000, 120, 23, False),
         (10000, 120, 55, False), (12000, 60, 14, True), (13000, 0, 10, False),
         (18000, 60, 10, False)]
MS = 1_000_000


def distribution(values):
    ordered = sorted(values)
    return dict(mean=fmean(values), **{f"p{p}": ordered[ceil(len(values)*p/100)-1] for p in (50, 95, 99)})


def simulate(mode, early, windows=None):
    policy = Adaptive() if mode == "adaptive" else None
    queue = deque()
    pending = output = last = None
    demand = False
    source = skipped = accepted = delivered = misses = useful = 0
    ages, latencies, occupancy, recovery, completed = [], [], [], [], []
    start = 0
    end = TRACE[-1][0]
    ready_counts = [0] * (end // 1000)
    useful_counts = [0] * len(ready_counts)
    for until, rate, cost, stall in TRACE:
        for t in range(start, until):
            now = t * MS
            while queue and queue[0][0] <= t:
                _, marker, born, admitted, inference = queue.popleft()
                completed.append(marker)
                ready_counts[t//1000] += 1
                ages.append(t - born)
                latencies.append(t - admitted)
                misses += (t - born)*MS > BUDGET
                if policy:
                    policy.complete(inference*MS, (t-admitted)*MS, (t-born)*MS)
                output = born
            if output is not None and not stall and t % 16 == 0:
                delivered += 1
                if (t-output)*MS <= BUDGET:
                    useful += 1
                    useful_counts[t//1000] += 1
                    if output >= 13000:
                        recovery.append(t-13000)
                output = None
            if rate and (t-start)*rate//1000 != (t-start-1)*rate//1000:
                source += 1
                if early and not demand:
                    skipped += 1
                else:
                    pending = (source, t)
                    demand = False
            cap, depth = (policy.cap, policy.depth) if policy else (60, int(mode[-1]))
            allowed = len(queue) < depth and (last is None or (t-last)*cap >= 1000)
            if allowed and policy:
                policy.check(now, output is not None, delivered)
                allowed = len(queue) < policy.depth and (last is None or (t-last)*policy.cap >= 1000)
            if allowed and output is None:
                if pending is None:
                    demand = True
                else:
                    marker, born = pending
                    pending = None
                    if (t-born)*MS <= BUDGET and (not policy or policy.frame(marker, born*MS, now)):
                        queue.append((t+cost+2, marker, born, t, cost))
                        last = t
                        accepted += 1
            else:
                demand = False
            occupancy.append(len(queue))
        start = until
    in_window = len(completed)
    while queue:
        ready, marker, born, admitted, _ = queue.popleft()
        completed.append(marker)
        latencies.append(ready-admitted)
        ages.append(ready-born)
        misses += (ready-born)*MS > BUDGET
    assert completed == sorted(set(completed)) and len(completed) == accepted
    if windows is not None:
        windows.append(dict(mode=mode, early=early, ready=ready_counts, useful=useful_counts,
                            ready_fps=distribution(ready_counts), useful_fps=distribution(useful_counts)))
    return dict(mode=mode, early=early, received=source, skipped_readbacks=skipped,
                accepted=accepted, completed=len(completed), drained=accepted-in_window,
                deadline_misses=misses, output_ready_fps=in_window*1000/end,
                consumed=delivered, useful=useful, useful_fps=useful*1000/end,
                unused_in_window=in_window-useful, age_ms=distribution(ages),
                latency_ms=distribution(latencies), occupancy=distribution(occupancy),
                peak=max(occupancy), first_recovered_ms=recovery[0] if recovery else None,
                recovery_useful_fps=len(recovery)/5, scheduler=policy.report() if policy else None)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--windows-only", action="store_true", help="Save just the per-second replay supplement.")
    args = parser.parse_args()
    now = datetime.now(UTC)
    windows = []
    cases = [simulate(mode, early, windows) for early in (False, True) for mode in ("q1", "q2", "adaptive")]
    path = ROOT / f"results/native_runtime/scheduling_{now:%Y%m%dT%H%M%S.%fZ}.json"
    if args.windows_only:
        path = path.with_name(path.name.replace("scheduling_", "windows_"))
    with path.open("x", encoding="utf8") as stream:
        json.dump(dict(utc=now.isoformat(), synthetic=True, tick_ms=1, deadline_ms=BUDGET/MS,
                       presenter_period_ms=16, fixed_cap=60, trace=TRACE, one_second_windows=windows,
                       cases=[] if args.windows_only else cases), stream, indent=2)
    print(path.name)
