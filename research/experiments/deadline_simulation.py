"""Phase 36. Integer virtual time only, no runtime, sensors, sleeping or devices."""
from collections import deque
from datetime import UTC, datetime
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))
from adaptive import BUDGET, wait_timeout
from latency_report import stats

NS, MS = 10**9, 10**6
END = 4 * NS
MODES = ("relative", "strict_grid", "recover_grid")
SCENES = ("stable", "variable", "presenter", "slow_post", "oversleep", "gaps_bursts", "reduced")


def ceil_div(n, d):
    return (n + d - 1) // d


class Pacer:
    """Grid anchored on first acquisition in each cap segment. No tick backlog."""
    def __init__(self, mode):
        if mode not in MODES:
            raise ValueError("Unknown policy")
        self.mode = mode
        self.max_shortfall = self.over_one_ns = 0
        self.cap = self.last = self.origin = None
        self.due = self.tick = self.count = 0
        self.slip = self.violations = self.skipped = 0

    def configure(self, cap):
        if self.cap == cap:
            return
        self.cap, self.origin = cap, None
        self.count = self.tick = 0
        self.period = ceil_div(NS, cap) if cap else 0
        self.due = self.last + self.period if cap and self.last is not None else 0

    def delay_ms(self, now):
        return max(0, min(10, ceil_div(self.due - now, MS)))

    def admit(self, now):
        if now < self.due or (self.last is not None and now < self.last):
            raise ValueError("Admission before eligibility")
        last, self.last = self.last, now
        if not self.cap:
            return
        if last is not None and now - last < self.period:
            self.violations += 1
            shortfall = last + self.period - now
            self.max_shortfall = max(self.max_shortfall, shortfall)
            self.over_one_ns += int(shortfall > 1)
        if self.origin is None:
            self.origin = now
        else:
            # Cumulative offset from the ideal nth admission, including lost opportunities.
            self.slip += now - last - (ceil_div(self.count * NS, self.cap)
                                       - ceil_div((self.count - 1) * NS, self.cap))
        self.count += 1
        current = (now - self.origin) * self.cap // NS
        self.skipped += max(0, current - self.tick)
        self.tick = current + 1
        grid = self.origin + ceil_div(self.tick * NS, self.cap)
        if self.mode == "relative":
            self.due = now + self.period
        elif self.mode == "strict_grid":
            self.due = max(grid, now + self.period)
        else:
            # Research-only relaxation. Never relax the reduced 15/s ceiling.
            floor = self.period if self.cap == 15 else ceil_div(4 * NS, 5 * self.cap)
            self.due = max(grid, now + floor)


def arrivals(hz, scene):
    for i in range(4 * hz):
        t = i * NS // hz
        if scene == "gaps_bursts":
            if NS <= t < NS + 350 * MS or i % 11 == 5:
                continue
            # A batch of up to three sequential publications, 0.5 ms apart.
            t = (i // 3) * 3 * NS // hz + i % 3 * (MS // 2)
        yield t, i + 1


def percentiles(values):
    result = stats(values)
    return [round(result[k] / MS, 6) for k in ("p50", "p95", "p99")] if result else None


def simulate(hz, cap, depth, scene, mode, *, probe=None):
    clock = Pacer(mode)
    source = arrivals(hz, scene)
    upcoming = next(source, None)
    queue = deque()
    pending = output = None
    now = last_id = peak = 0
    received = replaced = expired = accepted = retired = overwritten = stale_output = 0
    blocked = checks = occupied = busy = useful = missed = 0
    intervals, residence, ages = [], [], []
    recovery = None
    stall_end = 1600 * MS
    service_free = 0
    wake = retried = False

    def advance(target):
        # External producers run even while the consumer is processing.
        nonlocal now, pending, upcoming, received, replaced, output, service_free, wake
        nonlocal useful, missed, recovery, stale_output
        if any(now < callback <= target for callback, *_ in queue):
            wake = True
        now = target
        while upcoming and upcoming[0] <= now:
            received += 1
            replaced += int(pending is not None)
            pending, upcoming = upcoming, next(source, None)
            wake = True
        if output and output[0] <= now:
            ack, born, ready = output
            output = None
            if ack - ready > 100 * MS or ack - born > 250 * MS:
                stale_output += 1
                return
            service_free = ack + 2 * MS
            if service_free < END:
                age = service_free - born
                ages.append(age)
                missed += int(age > BUDGET)
                useful += int(age <= BUDGET)
                if scene == "presenter" and recovery is None and born >= stall_end and age <= BUDGET:
                    recovery = (service_free - stall_end) / MS

    advance(0)
    while now < END or queue:
        if queue and (queue[0][0] <= now or now >= END):
            callback, born, submitted = queue.popleft()
            advance(max(now, callback) + (24 if scene == "slow_post" else 5) * MS)
            occupied += max(0, min(now, END) - submitted)
            retired += 1
            if now < END:
                overwritten += int(output is not None)
                ack = max(service_free, now) + MS // 2
                if scene == "presenter" and NS <= ack < stall_end:
                    ack = stall_end
                output = ack, born, now
            continue
        effective = 15 if scene == "reduced" and NS <= now < 3*NS else cap
        clock.configure(effective)
        if probe is not None:
            probe["attempts"] += 1
        eligible = len(queue) < depth and now >= clock.due
        denied = eligible and effective and output is not None
        if eligible and not denied and pending:
            retried = False
            published, marker = pending
            pending = None
            born = published - 2 * MS
            if now - born > BUDGET:
                expired += 1
                continue
            assert marker > last_id
            last_id = marker
            if clock.last is not None:
                intervals.append(now - clock.last)
            clock.admit(now)
            accepted += 1
            residence.append(now - published)
            advance(now + 2 * MS)
            cost = (9, 27, 12, 40, 7)[marker % 5] if scene == "variable" else 16
            delay = 18 if scene == "variable" and marker % 7 == 0 else 0
            busy += max(0, min(END, now + cost * MS) - now)
            queue.append((now + (cost + delay) * MS, born, now))
            peak = max(peak, len(queue))
            continue

        # An auto-reset signal can coalesce. Output acknowledgement does not signal input.
        pacing = len(queue) < depth and now < clock.due
        if probe is not None:
            advance(min(END, now + probe["gap_ns"]))
            if now >= END:
                continue
        delay = clock.delay_ms(now)
        requested = wait_timeout(pacing, delay, probe and probe["enabled"], retried)
        retried = requested is None
        if retried:
            probe["retries"] += 1
            continue
        expired_wait = pacing and not delay
        if probe is not None:
            probe["wakeups"] += 1
            probe["fallbacks"] += int(expired_wait)
        if wake:
            wake = False
            continue
        timeout = now + requested * MS
        signal = min((cb for cb, *_ in queue if cb > now), default=END)
        if upcoming:
            signal = min(signal, upcoming[0])
        target = min(timeout, signal)
        if scene == "oversleep":
            target += (0, 600_000, 2*MS, 4*MS)[checks % 4]
        checks += 1
        target = min(target, END)
        if probe is not None:
            probe["wait_ns"] += target - now
            if expired_wait:
                probe["fallback_ns"] += target - now
        if denied and output:
            blocked += min(target, output[0]) - now
        advance(target)
        wake = False

    assert accepted == retired and peak <= depth
    assert received == accepted + replaced + expired + int(pending is not None)
    return dict(accepted=accepted, submitted=len(ages), useful_fps=useful/4,
                interval_ms=percentiles(intervals), residence_ms=percentiles(residence),
                age_ms=percentiles(ages), deadline_misses=missed, skipped_ticks=clock.skipped if cap else None,
                accumulated_phase_error_ms=clock.slip/MS if cap or scene == "reduced" else None,
                replaced=replaced, stale=expired, output_overwrites=overwritten, stale_output=stale_output,
                shortfalls_over_1ns=clock.over_one_ns, max_shortfall_ns=clock.max_shortfall,
                inference_slot_utilization=round(busy/(END*depth), 6),
                presenter_blocked_ms=blocked/MS, occupancy=round(occupied/END, 6),
                peak_slots=peak, violations=clock.violations, recovery_ms=recovery)


def drift(mode, cap):
    """One nominal hour, always ready, 250 us late on every virtual wake."""
    clock = Pacer(mode)
    clock.configure(cap)
    clock.admit(0)
    for _ in range(3600 * cap):
        clock.admit(clock.due + 250_000)
    return dict(mode=mode, cap=cap, intervals=3600*cap, phase_error_ns=clock.slip,
                skipped_ticks=clock.skipped, violations=clock.violations,
                max_shortfall_ns=clock.max_shortfall, shortfalls_over_1ns=clock.over_one_ns)


def matrix():
    for scene, hz, cap, depth in product(SCENES, (30, 45, 60, 90, 120), (15, 30, 45, 60, 0), (1, 2)):
        if scene == "reduced" and cap == 15:
            continue
        rows = {mode: simulate(hz, cap, depth, scene, mode) for mode in MODES}
        yield dict(scene=scene, hz=hz, cap=cap, depth=depth, **rows)


if __name__ == "__main__":
    stamp = datetime.now(UTC)
    report = dict(utc=stamp.isoformat(), synthetic=True, duration_ns=END, useful_age_ns=BUDGET,
                  reference="4b0ab056f55c286056a379dfbcce2316bafa1e41",
                  assumptions="docs/BENCHMARKS.md#phase-36-virtual-admission",
                  cap_zero="uncapped", reduced_cap=15, drift_wake_lateness_ns=250000,
                  percentiles=["p50", "p95", "p99"], reduced_window_ns=[NS, 3*NS],
                  drift=[drift(mode, 45) for mode in MODES], constant=[], reduced=[])
    for case in matrix():
        report["reduced" if case["scene"] == "reduced" else "constant"].append(case)
    path = ROOT / f"results/native_runtime/deadline_{stamp:%Y%m%dT%H%M%S.%fZ}.json"
    with path.open("x", encoding="utf8") as stream:
        json.dump(report, stream, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
    print(path.name)
