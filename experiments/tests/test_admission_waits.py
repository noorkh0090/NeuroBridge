"""Exercise the production loop step with virtual QPC and event results."""
from collections import deque
from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")
DUE = 33_333_334


class WaitTests(unittest.TestCase):
    def setUp(self):
        self.source = Mock(read_block="no_input")
        self.source.read.return_value = None
        self.p = live.Pipeline([], self.source, 0, size=(2, 2))
        self.p.waits = deque(maxlen=8)
        self.p.last_admission = 0
        self.clock = self.enterContext(patch.object(live, "perf_counter_ns", return_value=DUE))
        self.wait = self.enterContext(patch.object(live, "wait_one", return_value=258))

    def step(self, cap=30, enabled=True, early=False):
        self.p.admission_step(cap, lambda: None, early, enabled)

    def crossing(self, enabled=True):
        self.clock.side_effect = iter([DUE-1, DUE, DUE, DUE+10_000_000])
        self.step(enabled=enabled)
        self.clock.side_effect = None

    def test_control_and_candidate(self):
        self.crossing(False)
        self.wait.assert_called_once_with(self.source.ready, 10)
        self.assertEqual(self.p.waits[-1]["elapsed_ns"], 10_000_000)
        self.crossing()
        self.assertEqual(self.wait.call_count, 1)
        self.source.read.return_value = (2, 0, 1, 2, DUE*2, DUE, 0, False)
        self.step()
        self.assertTrue(self.p.waits[-1]["admitted"])
        self.assertEqual(self.p.last_admission, DUE)
        self.source.read.assert_called_once()
        self.step()
        self.assertEqual(self.p.waits[-1]["reason"], "pacing")
        self.source.read.assert_called_once()

    def test_retry_limit_and_cap_change(self):
        self.crossing()
        self.step(15)
        self.assertFalse(self.p.retried)
        self.source.read.assert_not_called()
        self.wait.assert_called_once()
        self.crossing()
        self.crossing()
        self.assertFalse(self.p.retried)
        self.assertEqual(self.wait.call_count, 2)

    def test_full_depth_and_ack(self):
        self.p.depth = 2
        self.p.active.append((Mock(),))
        self.step()
        self.assertEqual(self.p.reason, "full")
        self.p.free.append(Mock())
        self.p.scheduler = live.Adaptive()
        self.step()
        self.assertEqual(self.p.reason, "depth")
        self.p.scheduler = None
        self.p.presenter = Mock(block="unacknowledged")
        self.p.presenter.available.return_value = False
        self.step()
        self.assertEqual(self.p.reason, "unacknowledged")
        self.assertEqual(self.wait.call_count, 3)
        self.source.read.assert_not_called()

    def test_coalesced_wake_stale_then_fresh(self):
        self.wait.return_value = 0
        self.step(0)
        self.assertEqual(self.p.waits[-1]["wake"], "event")
        self.source.read.side_effect = [(2, 0, 1, 2, DUE*2, DUE, 0, True),
                                        (5, 0, 1, 2, DUE*2, DUE, 0, False)]
        self.step(0)
        self.assertEqual(self.p.waits[-1]["next_result"], "stale")
        self.assertEqual(self.p.last_admission, 0)
        self.step(0)
        self.assertEqual(list(self.p.completed), [5])
        self.wait.assert_called_once()

    def test_later_callback_and_shutdown_during_wait(self):
        slots = [live.offline.Slot(Mock(), Mock()) for _ in range(2)]
        pipe = live.Pipeline(slots, self.source, 2, size=(2, 2))
        pipe.free.clear()
        pipe.active.extend((s,) for s in slots)
        pipe.waits = deque(maxlen=8)
        stop = live.Event()
        def signal(*args):
            slots[1].completion.ready.set()
            stop.set()
            return 0
        self.wait.side_effect = signal
        pipe.admission_step(30, lambda: None, False, True)
        self.assertTrue(stop.is_set())
        pipe.retire()
        self.assertEqual(len(pipe.active), 2)
        self.assertEqual(pipe.waits[-1]["next_result"], "loop_exit")
        self.source.read.assert_not_called()

    def test_idle_and_exit(self):
        self.crossing()
        for _ in range(1000):
            self.step()
        self.assertEqual(len(self.p.waits), 8)
        self.assertEqual(self.wait.call_count, 1000)
        self.assertTrue(all(call.args[1] == 10 for call in self.wait.call_args_list))
        self.assertEqual(self.p.waits[-1]["next_result"], "loop_exit")
        self.assertIsNone(self.p.waits[-1]["admitted"])

    def test_pending_early(self):
        self.clock.return_value = DUE-1
        self.step(early=True)
        self.source.request_frame.assert_called_once_with(False)
        self.wait.assert_called_once_with(self.source.ready, 1)
