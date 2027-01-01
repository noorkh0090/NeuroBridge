"""Deterministic scheduling model. No capture, device, sleep or wall-time benchmark."""
from collections import deque
from datetime import UTC, datetime
from itertools import product
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def simulate(rate, cap, depth, scenario, early, stop_ms=2000, reason="closed"):
    # 18,000 ticks/s gives integral source and admission periods for all cases.
    period, spacing = 18000 // rate, 18000 // cap
    service = 18 * (52 if scenario == "slow" else 14)
    pending = deque()
    accepted, completed, ages = [], [], []
    received = released = skipped = published = replaced = expired = 0
    next_allowed = 0
    mailbox = None
    demand = False
    peak = 0
    for tick in range(stop_ms * 18):
        stalled = scenario == "stall" and 9000 <= tick < 16200
        while pending and pending[0][0] <= tick and not stalled:
            completed.append(pending.popleft()[1])
        ready = not stalled and len(pending) < depth and tick >= next_allowed
        if ready and mailbox is None:
            demand = True
        if tick % period == 0:
            received += 1
            if early and not demand:
                skipped += 1
            else:
                replaced += int(mailbox is not None)
                mailbox = (received, tick)
                published += 1
                demand = False
            released += 1
        if ready and mailbox is not None:
            marker, source_tick = mailbox
            mailbox = None
            demand = False
            if tick - source_tick > 900:
                expired += 1
                continue
            accepted.append(marker)
            ages.append(tick - source_tick)
            pending.append((tick + service, marker))
            peak = max(peak, len(pending))
            next_allowed = tick + spacing
    # Close or interrupt stops input. Retire already accepted work in order.
    drain = len(pending)
    while pending:
        completed.append(pending.popleft()[1])
    return dict(received=received, released=released, rejected_before_readback=skipped,
                read_back=published, converted=published, published=published,
                overwritten=replaced, expired=expired, unread=int(mailbox is not None),
                accepted=len(accepted), processed=len(completed), submitted=len(completed),
                peak_slots=peak, drained=drain, stop=reason, markers=completed,
                max_age_ticks=max(ages, default=None))


def matrix():
    for rate, cap, depth, scenario in product((30, 60, 120), (30, 45, 60), (1, 2),
                                               ("normal", "slow", "stall")):
        args = rate, cap, depth, scenario
        yield dict(rate=rate, cap=cap, depth=depth, scenario=scenario,
                   control=simulate(*args, False), early=simulate(*args, True))


if __name__ == "__main__":
    now = datetime.now(UTC)
    cases = list(matrix())
    totals = {mode: {key: sum(c[mode][key] for c in cases)
                     for key in ("received", "read_back", "rejected_before_readback", "accepted")}
              for mode in ("control", "early")}
    path = ROOT / f"results/native_runtime/admission_sim_{now:%Y%m%dT%H%M%S.%fZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as stream:
        json.dump(dict(utc=now.isoformat(), simulation_only=True, ticks_per_second=18000,
                       duration_ms=2000, normal_ms=14, slow_ms=52, stall_ms=[500, 900],
                       totals=totals, cases=cases), stream, indent=2)
    print(path.name, totals)
