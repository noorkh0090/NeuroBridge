"""Offline event/ownership contracts. No render, ETW or sensor calls."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from analysis80b import classify, compare, event_metrics, pacing, timings
from audit import audit


def sample():
    # Ticks in ms. Pre-admission wait precedes graphics recording.
    t = np.array([[i*20+x for x in (0,4,5,6,7,9)] +
                  [0,i+1]+[i*20+x for x in (8,10,11,12,13)] for i in range(5)])
    c = dict(qpc_hz=1000, warm=1, frames=3, tail=1, width=1536, polls=[], samples=[],
             raster=[[2672, 900]]*4, renderer_cpu_ms=1, coverage="insufficient_coverage",
             working_set_bytes=1024,
             events=[[44, i*20+7, 8, 2, 6, 7, 2, 0] for i in range(5)])
    return c,t


class Correlation(unittest.TestCase):
    def test_legacy_suffix_vs_rejected_event(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            t = np.arange(132)*10
            np.savetxt(path/"timing.txt", np.column_stack([t,t+1,t+2]))
            events = [[1,int(ts)+1,8,0,2,3,1] for ts in t[:120]]
            del events[24]
            events[25][6] = 5
            case = dict(events=events,qpc_hz=1000,complete=True,width=1920,stage="light")
            (path/"raw.json").write_text(json.dumps(case))
            r = audit(path/"raw.json")
            self.assertEqual((r["missing_tail"],r["missing_inside"],r["rejected"]),(12,[24],[26]))

    def test_missing_observer_not_zero_fps(self):
        c,t = sample()
        c["events"].clear()
        r = event_metrics(c,t,None)
        self.assertIsNone(r["display_event_hz"])
        self.assertEqual(r["unknown"],3)

    def test_window_and_wait(self):
        c,t = sample()
        r = timings(c,[1000,0,0,100,100],t)
        self.assertEqual((r["positive"],r["matched"],r["display_event_hz"]),(3,3,50))
        self.assertEqual(r["pre_wait_age_ms"]["mean"],14)
        self.assertEqual(r["admitted_age_ms"]["mean"],10)
        self.assertEqual(r["gpu_end_to_event_ms"]["mean"],1)
        self.assertEqual(r["execute_to_gpu_ms"]["mean"],2)
        self.assertIsNone(timings(c,[1000,0,0,100,103],t)["execute_to_gpu_ms"])

    def test_sdk_order_and_gaps(self):
        c,t = sample()
        c["events"].reverse()
        self.assertEqual(event_metrics(c,t,None)["positive"],3)
        del c["events"][2]
        r = event_metrics(c,t,None)
        self.assertEqual((r["positive"],r["unknown"],r["discarded"]),(2,1,0))
        self.assertIsNone(r["display_event_hz"])

    def test_explicit_flags_only(self):
        c,t = sample()
        e = c["events"][1]
        e[5] = None
        self.assertEqual(classify(e),"unknown")
        e[7] = 1
        self.assertEqual(classify(e),"discarded")
        self.assertEqual(event_metrics(c,t,None)["classified_pct"],100)
        e[5] = 8
        self.assertEqual(classify(e),"unknown")
        e[3],e[7] = 3,0
        r = event_metrics(c,t,None)
        self.assertEqual((r["positive"],r["repeated"]),(2,1))
        self.assertIsNone(r["display_event_hz"])

    def test_duplicate_or_wrong_duration_never_joined(self):
        c,t = sample()
        c["events"].append(c["events"][2])
        c["events"][1][6] = 0
        self.assertEqual(event_metrics(c,t,None)["unknown"],2)

    def test_swap_chain_and_identity(self):
        c,t = sample()
        c["events"][1][0] += 1
        with self.assertRaises(ValueError):
            event_metrics(c,t,None)
        for column,value in ((7,2),(6,3),(9,1),(5,0)):
            c,t = sample()
            t[2,column] = value
            with self.assertRaises(ValueError):
                timings(c,[1000,0,0,100,100],t)

    def test_equal_timestamps_and_percentiles(self):
        c,t = sample()
        c["events"][1][5] += 20
        r = event_metrics(c,t,None)
        self.assertEqual((r["positive"],r["distinct_times"]),(3,2))
        self.assertIsNone(r["display_cadence"]["slowest_one_pct_hz"])
        self.assertEqual(pacing(range(101))["slowest_one_pct_hz"],1000)
        self.assertIsNone(pacing([]))

    def test_hud(self):
        a = np.zeros((56,160,4),np.uint8)
        b = a.copy()
        b[51,159,0] = 1
        with self.assertRaises(ValueError):
            compare(a,b,None)

    def test_same_luma_chroma_error(self):
        a = np.zeros((56,160,4),np.uint8)
        b = a.copy()
        b[52:, :, 2] = 2
        metrics, error = compare(a,b,None)
        self.assertFalse(np.any(error))
        self.assertGreater(metrics["rgb_mae"][2],0)
        self.assertIsNotNone(metrics["psnr_rgb_db"])


if __name__ == "__main__":
    unittest.main()
