"""Replay and negative controls, without any device access."""
import unittest
from adaptive_simulation import Adaptive, MS, simulate


class SchedulerTests(unittest.TestCase):
    def test_accounting_order_and_recovery(self):
        for mode in ("q1", "q2", "adaptive"):
            for early in (True, False):
                windows = []
                row = simulate(mode, early, windows)
                self.assertEqual(sum(windows[0]["ready"]), row["completed"] - row["drained"])
                self.assertEqual(sum(windows[0]["useful"]), row["useful"])
                self.assertEqual(row["accepted"], row["completed"])
                self.assertEqual(row["peak"], 1 if mode == "q1" else 2)
                self.assertEqual(row["skipped_readbacks"] > 0, early)
                self.assertLess(row["first_recovered_ms"], 200)
                self.assertLessEqual(row["useful"], row["consumed"])
                self.assertLessEqual(row["consumed"], row["completed"] - row["drained"])
                if mode == "adaptive":
                    events = row["scheduler"]["last_transitions"]
                    self.assertIn(15, [e["cap"] for e in events])
                    self.assertGreater(events[-1]["cap"], 15)
                    for a, b in zip(events, events[1:]):
                        self.assertGreaterEqual(b["ns"] - a["ns"], 1000*MS)
                        self.assertLessEqual(abs(b["cap"] - a["cap"]), 15)

    def test_prediction_and_probe(self):
        a = Adaptive()
        a.complete(100*MS, 110*MS, 120*MS)
        self.assertFalse(a.frame(1, 0, 11*MS))
        self.assertTrue(a.frame(2, 20*MS, 30*MS))
        self.assertEqual(a.rejected, 1)

    def test_hysteresis_ceiling_and_no_catchup(self):
        a = Adaptive(45)
        a.source = 120
        a.complete(7*MS, 10*MS, 10*MS)
        for t in range(5):
            a.check(t*500*MS, False, 30*t)
            self.assertEqual(a.cap, 30 if t < 2 else 45)
        a.check(3000*MS, True, 120)
        a.check(10000*MS, True, 120)
        self.assertEqual(a.cap, 45)
        a.check(10500*MS, True, 120)
        self.assertEqual(a.cap, 30)
