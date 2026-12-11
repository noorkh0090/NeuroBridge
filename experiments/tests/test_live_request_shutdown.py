"""Exercise live request shutdown with a simulated request and no device work."""

import sys
import hashlib
import unittest
from subprocess import TimeoutExpired
from importlib import import_module
from pathlib import Path
from threading import Event, Timer, current_thread, main_thread
from time import perf_counter_ns
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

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
    def test_ready_before_deadline_can_be_retired_late(self):
        request = DelayedRequest()
        request.terminal.set()
        slot = live.offline.Slot(object(), request, submitted_ns=1, in_flight=True)
        slot.completion.timestamp_ns = 5
        slot.completion.ready.set()
        self.assertEqual(live.wait_request(slot, 10), 5)
        self.assertFalse(slot.in_flight)
        slot.in_flight = True
        slot.completion.timestamp_ns = 15
        with self.assertRaisesRegex(RuntimeError, "after its deadline"):
            live.wait_request(slot, 10)
        self.assertFalse(slot.in_flight)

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

    def test_capture_child_always_receives_stop_before_wait(self):
        child = Mock()
        child.poll.return_value = None
        with patch.object(live, "set_event") as send:
            send.side_effect = lambda _: child.marker()
            live.stop_capture_child(child, 42)
        send.assert_called_once_with(42)
        self.assertEqual([call[0] for call in child.method_calls], ["poll", "marker", "wait"])

    def test_producer_failure_during_stop_reaches_caller(self):
        reading, released = Event(), Event()

        def decode(_):
            reading.set()
            if not released.wait(2):
                raise RuntimeError("test decoder did not stop")
            raise RuntimeError("decoder failed while stopping")

        stop = SimpleNamespace(
            is_set=lambda: current_thread() == main_thread() and reading.is_set(), set=released.set,
        )
        slot = live.offline.Slot(SimpleNamespace(image=np.empty((2, 2, 3), np.uint8)), None)
        with self.assertRaisesRegex(RuntimeError, "failed while stopping"):
            live.offline.process(SimpleNamespace(read=decode), None, [slot], True, stop)

    def test_sample_without_same_marker_reference_is_unavailable(self):
        frame = np.zeros((4, 6, 3), dtype=np.uint8)
        digest = hashlib.sha256(frame).hexdigest()
        with patch.object(live.cv2, "imread", return_value=frame):
            sample = live.verify_output_sample(Path("."), 2, [{"source_marker": 1, "bgr_sha256": digest}], 3, 2)
            self.assertIsNone(sample["matches_sequential"])
            with self.assertRaisesRegex(RuntimeError, "does not match"):
                live.verify_output_sample(Path("."), 2, [{"source_marker": 2, "bgr_sha256": "wrong"}], 3, 2)


if __name__ == "__main__":
    unittest.main()
