"""Software checks only. No graphics device or monitoring session needed."""
import unittest

import numpy as np

from suite65 import H, W, X, Y, compare, distribution, oracle, quality


class RasterTests(unittest.TestCase):
    def test_rate_alignment_and_threshold(self):
        a = np.zeros((H,W,4),np.uint8)
        b = a.copy()
        b[7,7,0] = 4
        b[8,8,0] = 5
        b[-1,-1,2] = 255
        mask = oracle(a,b)
        self.assertEqual(mask.shape,(Y,X))
        self.assertEqual(mask.size,32400)
        self.assertEqual(mask[0,0],5)
        self.assertEqual(np.argwhere(mask==0).tolist(),[[1,1],[134,239]])

    def test_corruption_and_temporal_detection(self):
        a = np.zeros((H,W,4),np.uint8)
        a[100:200,100:200] = (230,120,45,255)
        exact, prev = quality(a,a,None)
        self.assertEqual(exact["ssim"],1)
        self.assertEqual(exact["mse"],0)
        b = a.copy()
        b[:52,:160,0] = 255
        b[100:200,100:200] = 0
        q, _ = quality(a,b,prev)
        self.assertEqual(q["hud_changed"],52*160)
        self.assertGreater(q["stable_flicker"],0)
        self.assertLess(q["ssim"],1)
        switched,_ = quality(b,b,prev)
        self.assertEqual(switched["reveal_proxy_mae"],0)

    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):
            compare({"diagnostics":{"native":{}}, "blocks":[]})

    def test_nearest_rank(self):
        d = distribution(range(1,49))
        self.assertEqual((d["p50"],d["p95"],d["p99"]),(24,46,48))


if __name__ == "__main__":
    unittest.main()
