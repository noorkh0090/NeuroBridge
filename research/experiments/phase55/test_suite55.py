import unittest
from unittest.mock import Mock, patch
import numpy as np
import suite55 as s


class Tests(unittest.TestCase):
    def test_payloads(self):
        self.assertEqual([h*w*2 for h,w in s.SIZES.values()],
                         [65536, 8192, 131072, 460800, 1843200, 5529600, 12441600])

    def test_batch_metrics(self):
        data = np.zeros((3, 13))
        data[:, 10] = [35, 10, 12]
        data[:, 11] = [35, 11, 16]
        summary = s.summarize("GNG", data, 40)
        self.assertEqual(summary["completed"], 3)
        self.assertEqual(summary["superseded"], 1)
        self.assertEqual(summary["above_33ms_service"], 1)
        self.assertAlmostEqual(summary["chain_occupancy"], 57/40)
        self.assertIn("NG_handoff", summary["ms"])
        self.assertEqual(summary["ms"]["chain"][1:], [12, 35, 35])

    def test_pairs(self):
        dll = Mock()
        dll.bind55.return_value = None
        case = dict(test="tensor64", complete=True)

        def fake_batch(dll, count, base):
            data = np.zeros((count, 13))
            data[:, 10] = 1 if dll.bind55.call_args.args[1] else 2
            return data, 30, 0

        with patch.object(s, "batch", fake_batch):
            s.compare(dll, case, lambda: None)
        report = dict(cases=[case])
        self.assertEqual(s.analyze(report)["tensor64"]["GNG3"]["paired_savings_ms"], [1, 1])
        case["blocks"].pop()
        with self.assertRaises(ValueError):
            s.analyze(report)
        case["complete"] = False
        self.assertEqual(s.analyze(report), {})

    def test_stop_before_binding(self):
        dll = Mock()
        with self.assertRaises(KeyboardInterrupt):
            s.compare(dll, {}, Mock(side_effect=KeyboardInterrupt))
        dll.bind55.assert_not_called()


if __name__ == "__main__":
    unittest.main()
