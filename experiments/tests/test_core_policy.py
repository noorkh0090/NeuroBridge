"""Deterministic current vs peak flags and per-core continuity."""
from struct import pack_into
import unittest
from unittest.mock import patch

from test_hwinfo import publication, hwinfo


class CorePolicy(unittest.TestCase):
    def setUp(self):
        self.reader = hwinfo.Reader()

    def sample(self, second, a=60, b=60, flag=0, peak=0, poll=None, ambiguous=False):
        data = bytearray(publication(100 + (second if poll is None else poll), throttle=flag))
        for index, value in enumerate((a, b)):
            pack_into("<d", data, 312 + index * 316 + 284, value)
        pack_into("<d", data, 312 + 4 * 316 + 300, peak)
        if ambiguous:
            data = data.replace(b"Core Thermal", b"Last Thermal")
        with patch.object(hwinfo, "snapshot", return_value=data), patch.object(hwinfo, "time", return_value=100+second):
            return self.reader.read(second * 10**9)

    def test_boundaries(self):
        self.assertNotIn("cpu_indicator", self.sample(0, 84, 84.99))
        self.assertEqual(self.sample(0, 84, 85)["cpu_indicator"], "high temperature")
        self.assertEqual(self.sample(1, 85, 85)["cpu_indicator"], "core average")
        self.assertEqual(self.sample(2, 95)["cpu_indicator"], "emergency")

    def test_sustained_and_duplicate(self):
        for t in range(10):
            self.assertEqual(self.sample(t, 90)["cpu_indicator"], "high temperature")
        repeat = self.sample(10, 90, poll=9)
        self.assertEqual(list(repeat["core_90_seconds"].values()), [9])
        self.assertEqual(self.sample(10, 90)["cpu_indicator"], "sustained core")

    def test_switch_and_recovery(self):
        for t in range(15):
            row = self.sample(t, 90 if t < 7 else 60, 90 if t >= 7 else 60)
            self.assertEqual(row["cpu_indicator"], "high temperature")
        self.assertEqual(list(row["core_90_seconds"].values()), [7])
        self.assertFalse(self.sample(15)["core_90_seconds"])

    def test_invalid_or_gap_breaks_continuity(self):
        self.sample(0, 90)
        with self.assertRaises(ValueError):
            self.sample(1, 90, flag=2)
        self.assertEqual(list(self.sample(2, 90)["core_90_seconds"].values()), [0])
        with self.assertRaises(ValueError):
            self.sample(6, 90)
        self.assertFalse(self.reader.hot)

    def test_current_and_peak(self):
        row = self.sample(0, peak=1)
        self.assertTrue(row["throttle_flags"][0]["historical_max"])
        self.assertNotIn("cpu_indicator", row)
        self.assertEqual(self.sample(1, flag=1)["cpu_indicator"], "current throttling")

    def test_ambiguous(self):
        row = self.sample(0, flag=1, ambiguous=True)
        self.assertFalse(row["thermal_throttling"])
        self.assertIn("ambiguous", row["cpu_indicator"])
