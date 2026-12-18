"""Clock parity, deadline semantics and virtual overload without device calls."""
from importlib import import_module
import unittest
from unittest.mock import Mock, patch

from deadline_simulation import MS, NS, MODES, Pacer, ceil_div, drift, matrix, simulate

live = import_module("08_live_upscaling")


class DeadlineTests(unittest.TestCase):
    def test_production_rounding_and_expiry_between_checks(self):
        pipe = live.Pipeline([], Mock(), 0, size=(2, 2))
        for cap in (0, 15, 30, 45, 60):
            clock = Pacer("relative")
            clock.configure(cap)
            clock.admit(0)
            pipe.last_admission = 0
            for now in (0, max(0, clock.due - 1), clock.due, clock.due + MS):
                with patch.object(live, "perf_counter_ns", return_value=now):
                    self.assertEqual(pipe.delay_ms(cap), clock.delay_ms(now))
        # The loop recomputes delay after accept. An elapsed deadline takes the fallback timeout.
        with patch.object(live, "perf_counter_ns", side_effect=[clock.due - 1, clock.due]):
            self.assertFalse(pipe.accept(60))
            self.assertEqual(pipe.delay_ms(60) or 10, 10)
            pipe.mailbox.read.assert_not_called()

    def test_transition_and_skipping(self):
        for mode in MODES:
            p = Pacer(mode)
            p.configure(60)
            p.admit(0)
            p.admit(NS)
            self.assertEqual(p.skipped, 59)
            self.assertGreater(p.due, NS)
            with self.assertRaises(ValueError):
                p.admit(NS)
            p.configure(15)
            self.assertEqual(p.due, NS + ceil_div(NS, 15))
            p.admit(p.due)
            p.configure(0)
            self.assertEqual(p.delay_ms(p.last), 0)
            p.admit(p.last + 1)
            p.configure(45)
            self.assertEqual(p.due, p.last + ceil_div(NS, 45))

    def test_hour_and_nonintegral_periods(self):
        relative, strict, relaxed = [drift(m, 45) for m in MODES]
        self.assertEqual(relative["phase_error_ns"], 162000 * (ceil_div(NS, 45) + 250000) - 3600 * NS)
        self.assertEqual(strict["phase_error_ns"], relative["phase_error_ns"])
        self.assertEqual(relaxed["phase_error_ns"], 250000)
        self.assertGreater(relaxed["violations"], 0)
        self.assertEqual(relaxed["max_shortfall_ns"], 1)

    def test_matrix_and_bounds(self):
        count = violations = 0
        for case in matrix():
            count += 1
            a, b, relaxed = (case[m] for m in MODES)
            self.assertEqual(a, b)
            self.assertEqual(a["violations"], 0)
            violations += relaxed["shortfalls_over_1ns"]
            if case["cap"] in (0, 15):
                self.assertEqual(a, relaxed)
            for result in (a, b, relaxed):
                self.assertLessEqual(result["peak_slots"], case["depth"])
                self.assertLessEqual(result["occupancy"], case["depth"])
                self.assertLessEqual(result["inference_slot_utilization"], 1)
                self.assertEqual(result["submitted"], result["useful_fps"]*4 + result["deadline_misses"])
                self.assertLessEqual(result["submitted"], result["accepted"])
                if case["scene"] == "presenter":
                    self.assertIsNotNone(result["recovery_ms"])
        self.assertEqual(count, 340)
        self.assertGreater(violations, 0)

    def test_drop_and_backpressure_controls(self):
        blocked = simulate(120, 45, 2, "presenter", "relative")
        self.assertGreater(blocked["presenter_blocked_ms"], 0)
        self.assertGreater(blocked["stale_output"], 0)
        uncapped = simulate(120, 0, 2, "presenter", "relative")
        self.assertEqual(uncapped["presenter_blocked_ms"], 0)
        self.assertGreater(uncapped["output_overwrites"], 0)
        bursts = simulate(30, 15, 1, "gaps_bursts", "relative")
        self.assertGreater(bursts["replaced"], 0)
        self.assertGreater(bursts["stale"], 0)
