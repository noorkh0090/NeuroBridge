"""Exercise live request shutdown with a simulated request and no device work."""

import sys
import unittest
from subprocess import TimeoutExpired
from importlib import import_module
from pathlib import Path
from threading import Event, Timer
from time import perf_counter_ns
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")


class DelayedRequest:
    def __init__(self):
        self.terminal = Event()
        self.cancellation_requested = Event()

    def wait_for(self, timeout_ms):
        return self.terminal.wait(timeout_ms / 1000)

    def cancel(self):
        self.cancellation_requested.set()


class LiveRequestShutdownTest(unittest.TestCase):
    def test_hold_buffers_until_terminal_after_timeout(self):
        request = DelayedRequest()
        buffers = object()
        slot = live.offline.Slot(buffers, request, submitted_ns=perf_counter_ns(), in_flight=True)
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            live.wait_request(slot, 20_000_000)
        self.assertTrue(slot.in_flight)
        self.assertIs(slot.buffers, buffers)

        observed = []

        def confirm_terminal():
            observed.append((request.cancellation_requested.is_set(), slot.in_flight, slot.buffers is buffers))
            request.terminal.set()

        timer = Timer(0.6, confirm_terminal)
        timer.start()
        result = {}
        try:
            live.settle_cancelled([slot], result)
        finally:
            timer.join()
        self.assertEqual(observed, [(True, True, True)])
        self.assertFalse(slot.in_flight)
        self.assertEqual(result["inference_shutdown"], [
            {"cancel_returned": True, "terminal_confirmed": True, "quarantined": True}
        ])

    def test_unresponsive_presenter_can_be_stopped_independently(self):
        presenter = live.Presenter.__new__(live.Presenter)
        presenter.process = Mock()
        presenter.stop = 1
        presenter.process.poll.return_value = None
        presenter.process.wait.side_effect = [TimeoutExpired("presenter", 2), 1]
        with patch.object(live, "set_event") as signal_stop:
            presenter.close()
        signal_stop.assert_called_once_with(1)
        self.assertEqual([call[0] for call in presenter.process.method_calls],
                         ["poll", "wait", "terminate", "wait"])


if __name__ == "__main__":
    unittest.main()
