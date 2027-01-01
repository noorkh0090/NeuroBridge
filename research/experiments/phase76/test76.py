import copy
import gzip
import json
import unittest

import suite76 as suite


def load(stamp):
    path = suite.prior.prev.base.ROOT / ("results/phase76_20261228T"+stamp+"Z/raw.json.gz")
    with gzip.open(path,"rt") as f:
        return json.load(f)


class QueueTests(unittest.TestCase):
    def test_schedule(self):
        for rate in suite.RATES:
            groups = suite.schedule("confirm",rate)
            self.assertEqual(len(groups),6)
            for a,b in zip(groups[::2],groups[1::2]):
                self.assertEqual(a,b[::-1])
                self.assertEqual([m for m,on in a if on],["control",f"S{rate}",f"X{rate}"])
        with self.assertRaises(ValueError):
            suite.schedule("confirm",100)

    def test_calibration(self):
        d = load("093020.546666")
        report = suite.analyze(d)
        self.assertEqual(report["reference_fps"],43.25)
        for row in report["blocks"]:
            m = row["metrics"]
            self.assertEqual(row["queue"],0)
            self.assertLessEqual(m["fence_lower"]["mean"],m["fence_upper"]["mean"])
            if row["arm"]=="off":
                self.assertIsNone(m["display"])
                self.assertNotIn("return_backlog",m)

    def test_bad_watermark(self):
        d = load("093020.546666")
        b = d["rounds"][0]["blocks"][0]
        b["source"][8][11] = 10.
        with self.assertRaises(ValueError):
            suite.source_metrics(b,d["qpc_hz"])

    def test_abort_not_calibration(self):
        d = load("092853.345265")
        self.assertFalse(d["complete"])
        self.assertNotIn("reference_fps",suite.analyze(d))

    def test_strict_match(self):
        d = load("093020.546666")
        b = d["rounds"][0]["blocks"][0]
        events = b["events"][0]
        events.extend(copy.deepcopy(events))
        self.assertIsNone(suite.source_metrics(b,d["qpc_hz"])["return_backlog"])

    def test_timer_and_paths(self):
        d = load("093220.201403")
        for case in d["rounds"]:
            for b in case["blocks"]:
                arm = b["arm"]
                expected = round(432.5*int(arm[1:])) if arm!="control" else 0
                self.assertEqual(b["source_mhz"],expected if arm.startswith("S") else 0)
                self.assertEqual(b["preview_mhz"],expected if arm.startswith("X") else 0)
                self.assertEqual((b["queue"],b["depth"],b["pool"]),(0,2,4))
                self.assertEqual(any(b["capacity_ms"]),arm.startswith("X"))
                self.assertTrue(b["detail"][0][5])
                self.assertEqual(b["lost"],0)
                if arm.startswith("S"):
                    period = 1e6/expected
                    for x,y in zip(b["source"],b["source"][1:]):
                        self.assertGreater(y[10],x[1])
                        self.assertLessEqual(y[0],y[1])
                        self.assertAlmostEqual((y[10]-x[10])/period,
                                               round((y[10]-x[10])/period),places=5)

    def test_pre_wait_age(self):
        d = load("093220.201403")
        b = d["rounds"][0]["blocks"][1]
        original = suite.observed(b,d["qpc_hz"])["display"]["display_age"]
        for row in b["source"]:
            row[0] -= 5
        changed = suite.observed(b,d["qpc_hz"])["display"]["display_age"]
        self.assertAlmostEqual(changed["mean"]-original["mean"],5)

    def test_confirmed_join_denominators(self):
        report = suite.analyze(load("093418.515143"))
        self.assertEqual(len(report["blocks"]),18)
        for row in report["blocks"]:
            m = row["metrics"]
            self.assertTrue(m["exact_replay"])
            self.assertEqual(m["display"]["matched"],m["operations"])
        summary = report["summary"]
        self.assertEqual(summary["control"]["return_backlog"]["n"],5)
        self.assertIsNone(summary["S97"]["return_backlog"]["paired_delta"][1])
        self.assertEqual(summary["control"]["age_mean"]["n"],6)
