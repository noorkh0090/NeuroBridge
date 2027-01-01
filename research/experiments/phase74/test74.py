import gzip
import json
import unittest

import suite74 as suite


def load(stamp):
    path = suite.base.ROOT / ("results/phase74_20261227T"+stamp+"Z/raw.json.gz")
    with gzip.open(path, "rt") as f:
        return json.load(f)


class IsolationTests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(len(set(suite.POLICY.values())), 6)
        rows = list(suite.schedule("pairs"))
        self.assertEqual(len(rows), 6)
        for a,b in zip(rows[::2], rows[1::2]):
            self.assertEqual(a,b[::-1])
            self.assertEqual(a,[("sharp",True),("ring",True)])
        with self.assertRaises(ValueError):
            list(suite.schedule("unbounded"))

    def test_control(self):
        data = load("130416.143622")
        rows = suite.summarize(data)["blocks"]
        self.assertEqual(rows[1]["metrics"]["source_pm"]["matched"],58)
        self.assertEqual(rows[2]["metrics"]["source_pm"]["matched"],5)
        self.assertNotIn("preview_display_evidence", rows[-1]["metrics"])
        self.assertNotIn("exact_replay", rows[3]["metrics"])

    def test_real_boundaries(self):
        d = load("130755.477101")
        rows = suite.summarize(d)["blocks"]
        m = {b["mode"]:b["metrics"] for b in rows}
        self.assertNotIn("preview_present",m["dispatch"])
        self.assertNotIn("sharp_gpu",m["pass"])
        self.assertNotIn("dequeue_fence",m["ring"])
        for name in ("dispatch","sharp","ring"):
            self.assertTrue(m[name]["exact_replay"])
            self.assertGreater(m[name]["sharp_gpu"]["mean"],0)
            self.assertEqual(m[name]["marker_loss"],0)
        self.assertLessEqual(m["ring"]["preview_display_evidence"]["distinct"],m["ring"]["unique"])
        last = d["rounds"][-1]["blocks"][-1]
        self.assertEqual(last["depth"],2)
        next(r for r in last["rows"] if r[8]==1)[2] = 999999
        with self.assertRaises(ValueError):
            suite.summarize(d)

    def test_unverified_display(self):
        b = load("130755.477101")["rounds"][-1]["blocks"][-1]
        for event in b["events"][1]:
            event[5]=0
        result = suite.display_events(b, 10000000)
        self.assertTrue(result["matched"])
        self.assertEqual(result["distinct"],0)
        self.assertIsNone(result["age"])

    def test_exclude_incomplete(self):
        with self.assertRaises(ValueError):
            suite.compare([])
        d = load("130755.477101")
        d.update(complete=False,stage="pairs")
        self.assertNotIn("paired",suite.summarize(d))
    def test_matched_variation(self):
        d = load("130933.969964")
        result = suite.summarize(d)
        self.assertEqual(len(result["paired"]["unique_per_s"]["delta"]),6)
        self.assertTrue(all(x<0 for x in result["paired"]["source_fps"]["alternating_means"]))
        blocks = result["blocks"]
        blocks[1]["metrics"]["exact_replay"] = False
        with self.assertRaises(ValueError):
            suite.compare(blocks)
        d["rounds"][0]["blocks"][0]["detail"].pop()
        with self.assertRaises(ValueError):
            suite.summarize(d)
