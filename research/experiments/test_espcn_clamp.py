"""Static and software checks only. Never compile a device model."""
import unittest
from unittest.mock import patch

import numpy as np

import espcn_clamp as exp


class ClampTests(unittest.TestCase):
    def test_reloaded_artifacts(self):
        core = exp.ov.Core()
        with patch.object(exp.ov.Core, "compile_model", side_effect=AssertionError):
            for w, h in exp.SIZES:
                row, _ = exp.inspect_case(core, w, h, False)
                self.assertEqual(row["parameter_bytes"], 21284 * 4)
                self.assertEqual(row["tail"]["elements"], 4*w*h)
                self.assertTrue(row["tail"]["negative_detected"])
                for graph in row["folded_graphs"]:
                    self.assertEqual(graph["convolution_macs"], 21184*w*h)
                for frame in row["motion_32x20"]:
                    self.assertEqual(frame["vs_original"]["ssim"], 1)
                    self.assertGreater(frame["clipped"], 0)

    def test_reject_changed_contract(self):
        model = exp.original(exp.ov.Core(), 32, 20)
        minimum = model.get_result().input_value(0).get_node()
        minimum.input(0).replace_source_output(exp.op.constant(np.float32(.9)).output(0))
        with self.assertRaisesRegex(ValueError, "bound"):
            exp.candidate(model)

    def test_detect_subpixel_swap(self):
        base = exp.original(exp.ov.Core(), 32, 20)
        _, a = exp.split(base)
        _, b = exp.split(exp.candidate(base))
        x = np.zeros((1, 4, 20, 32), np.float32)
        x[:, 1] = 1
        with self.assertRaisesRegex(ValueError, "mismatch"):
            exp.equal(exp.evaluate(a, x), exp.evaluate(b, x[:, [0, 2, 1, 3]]))

    def test_wrong_model_stops_before_read(self):
        with patch.object(exp, "PIN", "wrong"):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                exp.original(None, 32, 20)
