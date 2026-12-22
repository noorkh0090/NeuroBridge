import json
from pathlib import Path
import unittest
from report import summarize


class ReplayTest(unittest.TestCase):
    def test_archived_timing(self):
        root = Path(__file__).resolve().parents[3]/"results/phase66_20261222T125554.257606Z"
        expected = json.loads((root/"summary.json").read_text())
        actual = summarize(root)
        self.assertEqual(len(actual),8)
        for key,data in actual.items():
            self.assertEqual(len(data["run_means"]),6)
            for field,value in data.items():
                self.assertEqual(value,expected[key][field])
        self.assertGreater(expected["conservative"]["quality"]["ssim"],
                           expected["4x4"]["quality"]["ssim"])
