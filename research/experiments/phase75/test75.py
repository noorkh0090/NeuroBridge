import copy
import gzip
import json
import unittest

import suite75 as suite
from analysis75 import observed


def read(stamp):
    root = suite.prev.base.ROOT / ("results/phase75_20261228T"+stamp+"Z")
    with gzip.open(root/"raw.json.gz","rt") as f:
        return json.load(f)


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read("090526.076761")
        cls.blocks = cls.data["rounds"][0]["blocks"]
        cls.hz = cls.data["qpc_hz"]

    def test_selection(self):
        self.assertEqual([b["policy"] for b in self.blocks],[76,78,80,81,82])
        self.assertTrue(all(b["queue"]==0 and b["pool"]==4 for b in self.blocks))
        self.assertEqual([b["depth"] for b in self.blocks],[1,2,2,2,2])
        for b in self.blocks:
            self.assertTrue(b["detail"][0][5])
            self.assertEqual(b["lost"],0)
            self.assertEqual(any(b["capacity_ms"]),b["arm"] in ("C","D"))
            self.assertTrue(all(w==0 for w,r in zip(b["capacity_ms"],b["rows"]) if r[8]==3))

    def test_reversed_pairs(self):
        for stage in ("pairs","poolB","poolC","poolD"):
            rows = suite.schedule(stage)
            self.assertEqual(len(rows),6)
            for a,b in zip(rows[::2],rows[1::2]):
                self.assertEqual(a,b[::-1])
        with self.assertRaises(ValueError):
            suite.schedule("other")

    def test_delayed_events(self):
        b = copy.deepcopy(self.blocks[-1])
        evidence = observed(b,self.hz)["display"]
        self.assertTrue(evidence["full"])
        self.assertEqual(evidence["positive"]+evidence["no_positive"],evidence["matched"])
        self.assertGreater(evidence["matched"],b["batches"][0][1])
        b["events"][1] = b["events"][1][:b["batches"][0][1]]
        partial = observed(b,self.hz)["display"]
        self.assertFalse(partial["full"])
        self.assertIsNone(partial["distinct_per_s"])
        self.assertIsNone(partial["positive_fraction"])
        self.assertIsNone(partial["useful_fraction"])

    def test_invalid_chain(self):
        b = copy.deepcopy(self.blocks[2])
        events = b["events"][1]
        events[len(events)//2][0] += 1
        with self.assertRaises(ValueError):
            observed(b,self.hz)

    def test_unverified_pixels(self):
        b = copy.deepcopy(self.blocks[3])
        b["detail"][0][5] = 0
        with self.assertRaises(ValueError):
            observed(b,self.hz)

    def test_missing_display(self):
        b = copy.deepcopy(self.blocks[1])
        for e in b["events"][1]:
            e[5] = None
        v = observed(b,self.hz)["display"]
        self.assertIsNone(v["display_age"])
        self.assertIsNone(v["gpu_intervals_ms_per_positive_id"])
        self.assertEqual(v["distinct"],0)
        b["observer"] = False
        self.assertIsNone(observed(b,self.hz)["display"])

    def test_strict_host_boundary(self):
        d = read("090635.554359")
        b = d["rounds"][2]["blocks"][-1]
        v = observed(b,d["qpc_hz"])["display"]
        self.assertEqual(v["missing"],1)
        self.assertEqual(v["unmatched_calls"][0]["marker"],87)
        self.assertIsNone(v["distinct_per_s"])

    def test_pool_controls(self):
        d = read("091205.929852")
        for i,c in enumerate(d["rounds"]):
            self.assertEqual([b["pool"] for b in c["blocks"]],[4,2][::(-1)**i])
            for b in c["blocks"]:
                self.assertEqual(b["depth"],2)
                self.assertTrue(observed(b,d["qpc_hz"])["display"]["full"])
                self.assertFalse(any(b["capacity_ms"]))
