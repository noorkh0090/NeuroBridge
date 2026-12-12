"""No live desktop or device work."""
from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
live = import_module("08_live_upscaling")


class PacingTests(unittest.TestCase):
    def test_output_acknowledgement_checked_under_mutex(self):
        presenter = live.Presenter.__new__(live.Presenter)
        presenter.lock = 1
        with patch.object(live, "wait_one", return_value=0) as wait, patch.object(live, "release_mutex") as unlock:
            presenter.mapping = live.struct.pack("<QQ", 8, 7)
            self.assertFalse(presenter.available())
            presenter.mapping = live.struct.pack("<QQ", 8, 8)
            self.assertTrue(presenter.available())
            wait.return_value = 258
            self.assertFalse(presenter.available())
            self.assertEqual(unlock.call_count, 2)

    def test_color_matches_reference(self):
        rng = np.random.default_rng(44)
        for shape in ((16, 16, 3), (51, 87, 3), (90, 160, 3)):
            b = live.image.OptimizedBuffers(rng.integers(256, size=shape, dtype=np.uint8))
            b.output_tensor.data[:] = rng.random(b.output_tensor.shape, dtype=np.float32)
            b.preprocess()
            b.postprocess()
            expected = b.pixels.copy()
            b.preprocess()
            live.live_postprocess(b)
            np.testing.assert_array_equal(expected, b.pixels)
        np.testing.assert_array_equal(live.NORMALIZED_LUMA, np.arange(256, dtype=np.float32) / np.float32(255))

    def test_caps_gate_before_read_and_never_catch_up(self):
        for cap in (30, 45, 15):
            source, presenter = Mock(), Mock()
            pipeline = live.Pipeline([], source, 0, presenter, size=(16, 16))
            period = (10**9 + cap - 1) // cap
            now = 100 * period
            pipeline.last_admission = 0
            source.read.return_value = (1, 0, now, now, now + period, now, 0, False)
            with patch.object(live, "perf_counter_ns", return_value=now) as clock:
                presenter.available.return_value = False
                self.assertFalse(pipeline.accept(cap))
                source.read.assert_not_called()
                presenter.available.return_value = True
                self.assertTrue(pipeline.accept(cap))
                clock.return_value += period - 1
                self.assertFalse(pipeline.accept(cap))
                self.assertEqual(source.read.call_count, 1)
                self.assertEqual(pipeline.delay_ms(0), 0)
                clock.return_value += 1
                self.assertEqual(pipeline.delay_ms(cap), 0)

    def test_stable_temperature_alone_does_not_reduce_or_stop(self):
        policy = live.ThermalPolicy()
        self.assertIsNone(policy.observe(65, 0))
        self.assertIsNone(policy.observe(65, 8_000_000_000))
        self.assertIsNone(policy.observe(65, 60_000_000_000))
        self.assertIsNone(policy.reduction)

    def test_temperature_changes_reset_plateau_but_keep_reduction(self):
        policy = live.ThermalPolicy()
        self.assertIsNone(policy.observe(75, 0))
        self.assertIsNone(policy.reduction)
        self.assertIsNone(policy.observe(76, 7_000_000_000))
        self.assertIsNone(policy.observe(67, 16_000_000_000))
        self.assertEqual(policy.reduction["cap"], 15)
        self.assertIn("warning", policy.observe(85, 17_000_000_000))

    def test_unsupported_cancel_still_waits(self):
        request = Mock()
        request.cancel.side_effect = RuntimeError("Cancellation unsupported")
        request.wait_for.side_effect = [False, True]
        slot = live.offline.Slot(object(), request, in_flight=True)
        result = {}
        live.settle_cancelled([slot], result)
        self.assertEqual(request.wait_for.call_count, 2)
        self.assertFalse(slot.in_flight)
        self.assertTrue(result["inference_shutdown"][0]["terminal_confirmed"])
