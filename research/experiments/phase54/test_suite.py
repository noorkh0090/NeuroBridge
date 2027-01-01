import unittest

import numpy as np

import suite


class RenderTests(unittest.TestCase):
    def test_minimum_exact_mask_and_partial_row(self):
        a = np.zeros((1080, 1920, 4), np.uint8)
        off = a.copy()
        off[:, :, 3] = 255
        off[-1, -1, 1] = 1
        off[15, 15, 0] = 60
        low = a.copy()
        low[15, 15, 2] = 1
        mask = suite.oracle(a, low, off)
        self.assertEqual(mask.shape, (68, 120))
        self.assertEqual(mask[0, 0], 16)
        self.assertEqual(mask[-1, -1], 4)
        self.assertEqual(suite.samples(mask), 16*256 + 4*128)
        self.assertEqual(suite.samples(np.full_like(mask, 16)), suite.PIXELS*16)

    def test_corrupt_and_temporal(self):
        a = np.zeros((16, 16, 4), np.uint8)
        ref, prior = suite.quality(a, a, None)
        self.assertEqual(ref["ssim"], 1)
        wrong, _ = suite.quality(a, a+80, prior)
        self.assertLess(wrong["ssim"], 0.1)
        self.assertEqual(wrong["temporal_mae"], 80)

    def test_replay(self):
        case = dict(blocks=[])
        counter = iter(range(1000))
        class Fake:
            def memory54(self):
                return 123
        def draw(mode, scene, frame, mask):
            return [frame]*7 + [next(counter)]
        suite.sweep(draw, {(i, j): None for i in range(6) for j in range(8)}, case, Fake(), True)
        self.assertEqual(len(case["blocks"]), 36)
        self.assertEqual(case["blocks"][0]["mode"], "F")
        self.assertEqual(case["blocks"][0]["samples"][0][-1], 2)
        self.assertEqual(suite.compare([case]*6)["pan"]["pooled"]["A"]["gpu_ms"]["n"], 48)
        screen = suite.decision([case]*6)
        self.assertEqual(screen["decision"], "reject")
        self.assertEqual(screen["pooled"]["A"]["interval_ms"]["n"], 210)
        with self.assertRaises(ValueError):
            suite.summarize([[1]*8]*2, 2)


if __name__ == "__main__":
    unittest.main()
