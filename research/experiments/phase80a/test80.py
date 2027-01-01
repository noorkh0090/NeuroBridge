"""Software-only contract checks. No rendering or device discovery."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import run
import report80 as report


def evidence():
    t = np.zeros((132, 7))
    t[:, 0] = np.arange(132)*10
    t[:, 1] = t[:, 0]+1
    t[:, 2] = t[:, 0]+2
    t[12:, 3:] = [4., 1., .2, .3]
    case = dict(width=1280, renderer_cpu_ms=120., invocations=[report.work(1280)]*4, working_set_bytes=45,
                samples=[], qpc_hz=1000, events=[[1, r[1], 0, 0, 1, 9, 1] for r in t])
    return t, case


class Contracts(unittest.TestCase):
    def test_matched(self):
        self.assertEqual(run.schedule("screen")[::-1], run.schedule("confirm"))
        self.assertEqual(run.schedule("screen")[0], (1600, 0, 0))
        for stage in ("light", "sync", "screen"):
            cases = run.schedule(stage)
            self.assertTrue({1920,1600,1280} <= {c[0] for c in cases})
            self.assertEqual(len({c[1:] for c in cases}), 1)
        self.assertEqual(set(run.PRESETS), {1280,1536,1600,1920})

    def test_dispatch_padding(self):
        for w in run.PRESETS:
            pixels = w*(w*9//16)
            self.assertGreaterEqual(report.work(w), 2*pixels)
            if w < 1920:
                self.assertLess(report.work(w), report.work(1920))
        self.assertEqual(report.work(1600), 2*1600*912+27*5*256+120*68*64)

    def test_boundaries(self):
        t, case = evidence()
        r = report.timings(case, t)
        self.assertEqual(r["positive"], 120)
        self.assertEqual(r["begin_to_positive_ms"]["p95"], 10)
        self.assertAlmostEqual(r["gpu_frame_ms"]["mean"], 5.5)
        self.assertEqual(r["slowest_one_percent_per_s"], 100)
        self.assertIsNone(r["gpu_busiest_pct"])
        case["events"].pop()
        case["events"][-1][5] = 0
        r = report.timings(case, t)
        self.assertEqual((r["matched"], r["positive"]), (119,118))
        self.assertIsNone(r["display_event_per_s"])

    def test_missing_observer(self):
        t, case = evidence()
        case["events"] = []
        r = report.timings(case, t)
        self.assertIsNone(r["positive"])
        self.assertIsNone(r["display_event_per_s"])
        self.assertEqual(r["renderer_cpu_ms_per_frame"], 1.)

    def test_invalid_evidence(self):
        t, case = evidence()
        case["invocations"][1] += 1
        with self.assertRaises(ValueError):
            report.timings(case,t)
        t, case = evidence()
        t[-1,2] = -1.
        with self.assertRaises(ValueError):
            report.timings(case,t)

    def test_comparison(self):
        a = dict(width=1920, stage="screen", light=0, sync=0, display={}, complete=True,
                 scene_ms={"mean": 9}, gpu_frame_ms={"mean": 10}, submitted_per_s=50,
                 display_event_per_s=40)
        b = dict(a, width=1600, scene_ms={"mean": 6}, gpu_frame_ms={"mean": 8},
                 submitted_per_s=60, display_event_per_s=None)
        diff, = report.comparisons([b, a])
        self.assertEqual((diff["scene_ms_saved"], diff["gpu_ms_saved"]), (3, 2))
        self.assertAlmostEqual(diff["submitted_pct_change"], 20)
        self.assertIsNone(diff["display_pct_change"])
        self.assertFalse(report.comparisons([b]))
        with self.assertRaises(ValueError):
            report.comparisons([a, dict(b, sync=1)])

    def test_quality_controls(self):
        ref = np.full((96, 448, 4), [200,20,10,255], dtype=np.uint8)
        metrics, err = report.compare(ref, ref, None)
        self.assertTrue(metrics["identical"])
        img = ref.copy()
        img[72:] = img[72:, :, [2,1,0,3]]
        metrics, _ = report.compare(ref, img, err)
        self.assertGreater(metrics["temporal_mae"], 0)
        self.assertGreater(metrics["rgb_mae"][0], 0)
        img[1,1,0] = 0
        with self.assertRaisesRegex(ValueError,"HUD"):
            report.compare(ref, img, None)

    def test_blocked_start_stops_campaign(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(run.time, "sleep") as delay, \
                patch.object(run.base.monitor72,"monitor",side_effect=RuntimeError("stop")), \
                patch.object(run,"trial") as trial:
            with self.assertRaisesRegex(RuntimeError, "stop"):
                run.collect(None, Path(temp), "screen")
            delay.assert_called_once_with(25)
            trial.assert_not_called()
            self.assertEqual(len(list(Path(temp).glob("*/raw.json"))),1)


if __name__ == "__main__":
    unittest.main()
