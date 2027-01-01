"""Optional admission policy. All event times are monotonic nanoseconds."""
from collections import deque

BUDGET = 50_000_000
WINDOW = 500_000_000


def wait_timeout(pacing, delay, recheck, retried):
    """None means one trip through the checked outer loop, never a zero-time wait."""
    if pacing and not delay and recheck and not retried:
        return None
    return delay or 10


class Adaptive:
    def __init__(self, ceiling=60):
        self.ceiling = ceiling
        self.cap, self.depth = min(30, ceiling), 1
        self.start = self.last_marker = self.last_dequeue = None
        self.source = self.inference = self.service = None
        self.useful = self.misses = self.rejected = 0
        self.blocked_since = None
        self.long_wait = False
        self.direction = self.streak = self.changes = 0
        self.transitions = deque(maxlen=64)

    def frame(self, marker, dequeue, now):
        if self.last_dequeue is not None:
            dt = dequeue - self.last_dequeue
            if 0 < dt <= WINDOW:
                fps = min(240, (marker - self.last_marker) * 1e9 / dt)
                self.source = fps if self.source is None else .8 * self.source + .2 * fps
            elif dt > WINDOW:
                self.source = None
        self.last_marker, self.last_dequeue = marker, dequeue
        # Permit fresh recovery probes even after a long outlier.
        if now - dequeue + min(self.service or 0, 40_000_000) > BUDGET:
            self.rejected += 1
            return False
        return True

    def complete(self, inference, service, age):
        self.inference = inference if self.inference is None else .8*self.inference + .2*inference
        self.service = service if self.service is None else .8*self.service + .2*service
        self.misses += int(age > BUDGET)

    def check(self, now, blocked, useful):
        """Called on admission opportunities, including busy presenter polls."""
        if blocked:
            if self.blocked_since is None:
                self.blocked_since = now
            self.long_wait |= now - self.blocked_since >= BUDGET
        else:
            self.blocked_since = None
        if self.start is None:
            self.start, self.useful = now, useful
        if now - self.start < WINDOW:
            return
        output = (useful - self.useful) * 1e9 / (now - self.start)
        pressure = self.long_wait or self.misses >= 2
        period = 1e9 / self.cap
        rate = self.source or 0
        delay = self.inference or 0
        target = (self.cap, self.depth)
        if pressure or (output and rate and rate < self.cap - 8):
            target = (max(15, self.cap - 15), 1)
        elif self.depth == 2 and delay < .55 * period:
            target = (self.cap, 1)
        elif output and delay < .95 * BUDGET and rate >= .9 * self.cap:
            if self.depth == 1 and delay > .85 * period:
                target = (self.cap, 2)
            elif output >= .75 * self.cap and rate >= self.cap + 9:
                target = (min(self.ceiling, self.cap + 15), self.depth)
        # Two consecutive votes for the same change. Never replay elapsed windows.
        self.streak = self.streak + 1 if target == self.direction else 1
        self.direction = target
        if target != (self.cap, self.depth) and self.streak >= 2:
            self.cap, self.depth = target
            self.changes += 1
            self.transitions.append(dict(ns=now, cap=self.cap, depth=self.depth,
                                         source_fps=rate or None, useful_fps=output, pressure=pressure))
            self.streak = 0
        self.start, self.useful = now, useful
        self.long_wait = False
        self.misses = 0

    def report(self):
        return dict(cap=self.cap, depth=self.depth, changes=self.changes,
                    forecast_rejections=self.rejected, last_transitions=list(self.transitions))
