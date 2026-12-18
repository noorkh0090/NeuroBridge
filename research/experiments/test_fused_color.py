"""Offline reconstruction contracts. No device, timing or thermal polling."""
import unittest
import numpy as np

from fused_color import Fused, SIZES, TAIL, compare, costs, image


class FusionTests(unittest.TestCase):
    def test_independent_reference_and_reuse(self):
        rng = np.random.default_rng(38)
        for w, h in SIZES:
            src = np.empty((h, w, 3), np.uint8)
            control, candidate = image.OptimizedBuffers(src), Fused(src)
            self.assertTrue(np.shares_memory(candidate.low_chroma, candidate.bgr_float))
            self.assertFalse(np.shares_memory(candidate.high_chroma, candidate.low_chroma))
            for _ in range(2):
                src[:] = rng.integers(256, size=src.shape, dtype=np.uint8)
                y = rng.random(candidate.y.shape, dtype=np.float32)
                y[-1, -2*TAIL:] = (np.arange(2*TAIL, dtype=np.float32) + .5)/255
                for b in (control, candidate):
                    b.preprocess()
                    b.output_tensor.data[0, 0] = y
                    b.postprocess()
                np.testing.assert_array_equal(control.pixels, candidate.pixels)
                np.testing.assert_array_equal(y, candidate.y)
                self.assertFalse(candidate.kernel(*candidate.args[:-1], 7))

    def test_layout_and_accounting(self):
        a = np.zeros((1, 2, 3), np.uint8)
        with self.assertRaises(ValueError):
            Fused(a)
        with self.assertRaises(ValueError):
            compare(a, a.astype(np.float32))
        b = a.copy()
        b[0, 0, :2] = 1
        diff = compare(a, b)
        self.assertEqual((diff["changed_pixels"], diff["changed_channels"]), (1, 2))
        for w, h in SIZES:
            m = costs(w, h)
            self.assertEqual(m["control"]["frame_bytes"] - m["fused"]["frame_bytes"],
                             58 * (4*w*h - TAIL))
