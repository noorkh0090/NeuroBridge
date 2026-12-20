import unittest
from unittest.mock import patch

import numpy as np
import suite56 as suite
import overlap56


class Replay:
    """Virtual clock and delayed callbacks. No OpenVINO devices."""
    def __init__(self, delay):
        self.t = 100.
        self.delay = delay
        self.busy = {}

    def clock56(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds*1000

    def memory56(self):
        return 1000

    def produce56(self, mode, frame, scene, pos, slot, cutoff, row):
        row[0] = self.t
        self.t += .25
        row[4] = self.t
        if slot > 0:
            assert slot not in self.busy
            self.busy[slot] = frame, self.t+self.delay
            row[5] = row[6] = self.t

    def reap56(self, slot, frame, drain, row):
        owner, end = self.busy[slot]
        assert frame == owner
        if drain or self.t >= end:
            del self.busy[slot]
            row[7] = end

    def compose56(self, mode, frame, slot, cutoff, row):
        row[8] = self.t
        if slot > 0:
            self.reap56(slot, frame, False, row)
            row[9] = int(0 < row[7] <= cutoff.value)
        self.t += .25
        row[13] = self.t


class Tests(unittest.TestCase):
    def replay(self, depth, delay):
        clock = Replay(delay)
        with patch.object(overlap56, "sleep", clock.sleep):
            result = overlap56.run(clock, lambda: None, depth, suite.SEQUENCE, suite.metrics, 12)
        self.assertFalse(clock.busy)
        return result

    def test_capacity(self):
        a, b = (self.replay(q, 10) for q in (1,2))
        self.assertEqual(a["no_admission"], 6)
        self.assertEqual(b["applied_ids"], list(range(12)))
        self.assertGreater(b["overlapping_requests"], 0)

    def test_late(self):
        result = self.replay(2, 40)
        self.assertEqual(result["fallback_pct"], 100)
        self.assertEqual(result["expired"], result["inferred"])
        self.assertGreater(result["no_admission"], 0)

    def test_visual_corruption(self):
        frame = np.zeros((1080,1920,4), np.uint8)
        correct, prior = suite.scores(frame, frame, None)
        wrong, _ = suite.scores(frame, frame+128, prior)
        self.assertEqual(correct["ssim"], 1)
        self.assertGreater(wrong["temporal_mae"], 100)
        self.assertLess(wrong["ssim"], .01)

    def test_invalid_terminal(self):
        row = [0.]*14
        row[5] = 10
        with self.assertRaises(ValueError):
            suite.metrics([row])


if __name__ == "__main__":
    unittest.main()
