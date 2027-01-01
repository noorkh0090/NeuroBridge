"""Deterministic host timestamps only. No capture, presenter or NPU."""
from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from latency_report import archived, breakdown, budgets, stats
live = import_module("08_live_upscaling")


def event(marker, start, end, **extra):
    return dict(marker=marker, start_qpc_s=start, return_qpc_s=end, in_window=True, **extra)


class TimingTests(unittest.TestCase):
    def test_real_pipeline_with_reversed_callbacks(self):
        slots = [live.offline.Slot(Mock(), Mock()) for _ in range(2)]
        for slot in slots:
            slot.buffers.image = np.zeros((2, 2, 3), np.uint8)
            slot.buffers.pixels = np.zeros((4, 4, 3), np.uint8)
        source = Mock()
        source.read.side_effect = [(m, 0, d, d+1, 100, d+2, 1, False) for m, d in [(2, 1), (4, 10)]]
        pipe = live.Pipeline(slots, source, 2, size=(2, 2))
        with (patch.object(live, "perf_counter_ns", side_effect=[5, 6, 8, 14, 15, 17, 30, 32, 34, 35]),
              patch.object(live.offline, "perf_counter_ns", side_effect=[7, 16]),
              patch.object(live, "wait_request", side_effect=[29, 19]),
              patch.object(live, "live_postprocess")):
            self.assertTrue(pipe.accept())
            self.assertTrue(pipe.accept())
            self.assertFalse(pipe.accept())
            for slot in slots:
                slot.completion.ready.set()
            pipe.retire(drain=True)
        self.assertEqual(list(pipe.completed), [2, 4])
        self.assertEqual(list(pipe.samples["ordered_retirement_wait"]), [1e-6, 15e-6])
        self.assertEqual([s[8] for s in pipe.retained_trace()], [29, 19])
        data = dict(queue_depth=2, frame_trace_ns=pipe.retained_trace(),
                    dropped_before_accept=1, drop_breakdown={"expired": 1},
                    presentation=dict(submitted_in_window=1, unique_submission_fps=1,
                                      dropped=1, drop_breakdown={"expired": 0}))
        report = breakdown(data, {}, dict(submissions=[event(4, 0.015, 0.020)]))
        self.assertEqual(report["full_at_submit"], 1)
        self.assertEqual(report["occupied_slots_after_submit"]["mean"], 1.5)
        self.assertEqual(report["stage_ms"]["start_async_host"]["max"], 1e-6)
        self.assertEqual(report["matched_processing_rows"], 1)
        self.assertEqual(report["stale_input"], 1)
        self.assertEqual(report["dropped_after_processing"], 1)
        self.assertAlmostEqual(report["stage_ms"]["in_window_dequeue_to_present_return"]["mean"], 19.99999)
        self.assertEqual(report["software_latency_budgets"]["60"]["within"], 0)

    def test_empty_missing_warmup_and_drain(self):
        self.assertIsNone(breakdown({}, {}, {})["software_latency_budgets"])
        events = [dict(marker=1, in_window=False), event(2, 1, 1.01),
                  event(3, None, None), event(4, 2, 2.01, dequeue_qpc_s=2),
                  dict(marker=5, in_window=False)]
        r = breakdown({}, {}, dict(submissions=events))
        self.assertEqual(r["retained_in_window"], 3)
        self.assertEqual(r["missing_latency_pairs"], 2)
        self.assertIsNone(r["submission_interval_budgets"])
        self.assertEqual(r["software_latency_budgets"]["60"]["samples"], 1)
        self.assertIsNone(r["display_latency_ms"])

    def test_invalid_and_exact_boundaries(self):
        for seq in [[event(1, 2, 1)], [event(1, 1, 2)]*2, [event(1, 1, 2, dequeue_qpc_s=3)]]:
            with self.assertRaises(ValueError):
                breakdown({}, {}, dict(submissions=seq))
        for bad in [-1, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                breakdown({}, {}, dict(submissions=[event(1, 1, bad)]))
            with self.assertRaises(ValueError):
                stats([bad])
        self.assertEqual(stats([1, 3])["median"], 2)
        self.assertEqual(stats([1, 3])["p50"], 1)
        for fps in (30, 45, 60):
            edge = 10**9 // fps
            self.assertEqual(budgets([edge, edge+1])[str(fps)]["within"], 1)

    def test_ring_and_clock_identity(self):
        pipe = live.Pipeline([Mock()], Mock(), 1, size=(2, 2))
        pipe.finished = live.HISTORY + 1
        pipe.trace.fill(1)
        pipe.trace[0, 0] = pipe.finished
        pipe.trace[1:, 0] = np.arange(2, pipe.finished)
        rows = pipe.retained_trace()
        self.assertEqual([r[0] for r in rows], list(range(2, pipe.finished+1)))
        with self.assertRaisesRegex(ValueError, "missing"):
            breakdown(dict(frame_trace_ns=rows, queue_depth=1), {},
                      dict(submissions=[event(pipe.finished+1, 2, 3)]))
        with self.assertRaisesRegex(ValueError, "clocks"):
            breakdown(dict(frame_trace_ns=rows, queue_depth=1), {},
                      dict(submissions=[event(2, 2, 3, dequeue_qpc_s=1)]))

    def test_archived_aggregate_is_not_a_latency_trace(self):
        root = Path(__file__).resolve().parents[2] / "results/pacing/stability_20261212T055900.035864Z"
        path, = (root / "10s_640_q2_cap30").glob("*/metrics.json")
        r = archived(path)
        self.assertEqual(r["retained_in_window"], 214)
        self.assertEqual(r["submission_interval_budgets"]["30"]["within"], 30)
        self.assertEqual(r["stage_ms"]["in_window_return_interval"]["samples"], 213)
        self.assertIsNone(r["software_latency_budgets"])
        self.assertIsNone(r["occupied_slots_after_submit"])
