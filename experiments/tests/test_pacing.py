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
    def test_thermal_ceiling_includes_uncapped(self):
        guard = live.Guard.__new__(live.Guard)
        guard.affected = False
        self.assertEqual(guard.admission_cap(0), 0)
        guard.affected = True
        self.assertEqual([guard.admission_cap(c) for c in (0, 10, 30, 45, 60)], [15, 10, 15, 15, 15])

    def test_adaptive_shrink_keeps_inflight_slot_and_rejects_old_input(self):
        source = Mock()
        slots = [Mock(), Mock()]
        pipeline = live.Pipeline(slots, source, 2, None, size=(16, 16))
        pipeline.scheduler = live.Adaptive()
        pipeline.active.append((pipeline.free.popleft(), 1, 0, 0, 0, 0))
        self.assertFalse(pipeline.accept(30))
        source.read.assert_not_called()
        pipeline.scheduler.depth = 2
        pipeline.scheduler.complete(30_000_000, 35_000_000, 35_000_000)
        source.read.return_value = (2, 0, 1, 2, 100_000_000, 20_000_000, 0, False)
        with patch.object(live, "perf_counter_ns", return_value=20_000_000):
            self.assertTrue(pipeline.accept(30))
        self.assertEqual(pipeline.stale, 1)
        self.assertIs(pipeline.active[0][0], slots[0])
        self.assertIs(pipeline.free[0], slots[1])
        slots[1].buffers.preprocess.assert_not_called()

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

    @patch("thermal_guard.sleep")
    def test_acpi_only_gate_boundary(self, sleep):
        guard = Mock()
        guard.read.return_value = {"safety_max_c": 75}
        live.passive_gate(guard, [])
        self.assertEqual(guard.read.call_count, 3)
        guard.read.return_value = {"safety_max_c": 75.01}
        with self.assertRaisesRegex(RuntimeError, "start requires"):
            live.passive_gate(guard, [])

    @patch("thermal_guard.sleep")
    def test_gate_rejects_stalled_active_publisher(self, sleep):
        guard = Mock()
        guard.read.return_value = {"safety_max_c": 60, "hwinfo_poll_unix_s": 100}
        with self.assertRaisesRegex(RuntimeError, "stalled"):
            live.passive_gate(guard, [])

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
