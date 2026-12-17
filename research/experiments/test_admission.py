"""Exercise Win32 IPC and scheduling without opening a capture session."""
from contextlib import ExitStack
from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np
from admission_simulation import matrix, simulate

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))
live = import_module("08_live_upscaling")


class AdmissionTests(unittest.TestCase):
    def test_matrix(self):
        cases = list(matrix())
        self.assertEqual(len(cases), 54)
        for case in cases:
            for mode in ("control", "early"):
                r = case[mode]
                self.assertEqual(r["received"], r["released"])
                self.assertEqual(r["received"], r["read_back"] + r["rejected_before_readback"])
                self.assertEqual(r["published"], r["accepted"] + r["expired"] + r["unread"] + r["overwritten"])
                self.assertEqual(r["submitted"], r["accepted"])
                self.assertEqual(r["processed"], r["accepted"])
                self.assertLessEqual(r["peak_slots"], case["depth"])
                self.assertLessEqual(r["max_age_ticks"], 900)
                self.assertEqual(r["markers"], sorted(set(r["markers"])))
                self.assertGreater(r["markers"][-1], case["rate"] * 1.9)
            self.assertLessEqual(case["early"]["read_back"], case["control"]["read_back"])
            self.assertEqual(case["early"]["overwritten"], 0)

    def test_latest_and_no_catchup(self):
        for early in (False, True):
            r = simulate(120, 30, 1, "normal", early)
            self.assertEqual(r["markers"], list(range(1, 241, 4)))
        for reason in ("closed", "interrupted"):
            r = simulate(120, 60, 2, "slow", True, 26, reason)
            self.assertEqual(r["drained"], 2)
            self.assertEqual(r["markers"], [1, 3])
            self.assertEqual(r["received"], r["released"])

    def test_mailbox_protocol_and_rearm(self):
        for early in (False, True):
            with ExitStack() as stack:
                m = live.Mailbox(stack, (16, 16), True, early)
                self.assertEqual(len(m.mapping), 56 + 16 * 16 * 3)
                dest = np.empty_like(m.rgb)
                self.assertIsNone(m.read(dest))
                if early:
                    self.assertEqual(live.wait_one(m.demand, 0), 0)
                    self.assertTrue(live.reset_event(m.demand))
                else:
                    self.assertIsNone(m.demand)
                m.rgb[:] = [11, 22, 33]
                live.HEADER.pack_into(m.mapping, 0, 1, 0, 9, 0, 1., 1., 3.)
                with patch.object(live, "perf_counter_ns", return_value=1_001_000_000):
                    self.assertEqual(m.read(dest)[0], 9)
                self.assertTrue((dest == [33, 22, 11]).all())
                self.assertFalse(m.requested)
                self.assertIsNone(m.read(dest))
                if early:
                    self.assertEqual(live.wait_one(m.demand, 0), 0)
                    live.HEADER.pack_into(m.mapping, 0, 2, 1, 10, 0, 1., 1., 3.)
                    with patch.object(live, "perf_counter_ns", return_value=2_000_000_000):
                        self.assertTrue(m.read(dest)[-1])
                    self.assertEqual(live.wait_one(m.demand, 0), 258)

    def test_consumer_capacity_and_cap(self):
        with ExitStack() as stack:
            m = live.Mailbox(stack, (16, 16), True, True)
            slot = Mock()
            p = live.Pipeline([slot], m, 1, size=(16, 16))
            p.free.clear()
            self.assertFalse(p.accept(30))
            self.assertFalse(m.requested)
            p.free.append(slot)
            p.last_admission = 0
            with patch.object(live, "perf_counter_ns", return_value=1):
                self.assertFalse(p.accept(30))
                self.assertFalse(m.requested)
            with patch.object(live, "perf_counter_ns", return_value=40_000_000):
                self.assertFalse(p.accept(30))
                self.assertTrue(m.requested)
            p.stop_notifications()

    def test_stop_with_outstanding_grant(self):
        for closed in (True, False):
            with ExitStack() as stack:
                m = live.Mailbox(stack, (16, 16), True, True)
                m.request_frame(True)
                child = Mock()
                child.poll.return_value = 0 if closed else None
                live.stop_capture_child(child, m.stop)
                if closed:
                    child.wait.assert_not_called()
                else:
                    self.assertEqual(live.wait_one(m.stop, 0), 0)
                    child.wait.assert_called_once_with(timeout=2)
                child.terminate.assert_not_called()
            self.assertTrue(m.mapping.closed)
            self.assertFalse(hasattr(m, "rgb"))


if __name__ == "__main__":
    unittest.main()
