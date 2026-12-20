import unittest

import cv2
import numpy as np
import fractional as fit
import suite57 as suite


class Tests(unittest.TestCase):
    def test_polyphase_equivalence(self):
        # Independent sliding convolution on packed planes vs direct pixel differences.
        y = np.random.default_rng(57).random((18,32),dtype=np.float32)
        x = y.reshape(9,2,16,2).transpose(0,2,1,3).reshape(9,16,4)
        patches = np.lib.stride_tricks.sliding_window_view(x,(3,3),axis=(0,1))
        bank = np.einsum("hwcij,kcij->hwk",patches,fit.kernels().astype(np.float32))
        actual = np.maximum(0,bank-.008)
        expected = fit.features(y)[1:-1,1:-1]
        np.testing.assert_allclose(actual,expected,atol=2e-7)
        self.assertGreater(np.abs(actual-expected[:,:,::-1]).max(),.1)

    def test_holdout_and_flat_field(self):
        self.assertFalse(set(fit.TRAIN)&set(fit.TEST))
        w = fit.fit()
        self.assertEqual(w.shape,(9,16))
        self.assertTrue(np.isfinite(w).all())
        network = fit.network(w)
        self.assertEqual(tuple(network.output().shape),(1,9,360,640))
        self.assertEqual(tuple(network.input().shape),(1,4,360,640))
        reference = fit.reference(np.full((16,32,4),90,np.uint8),w)
        self.assertEqual(reference.shape,(24,48,3))
        self.assertTrue((reference==90).all())

    def test_timing(self):
        rows = [[1,1,1,0,.1,15,16,20],[1,1,1,0,.1,8,9,12]]
        data = suite.summarize(rows,False,.04)
        self.assertEqual(data["wall_budget_misses"],1)
        self.assertEqual(data["neural_on_time_s"],25)
        self.assertEqual(data["completions_s"],50)
        rows[0][0] = np.nan
        with self.assertRaises(RuntimeError):
            suite.summarize(rows,False,.04)

    def test_sharp_edge_corruption(self):
        clean = np.zeros((1080,1920,4),np.uint8)
        clean[:,900:] = 250
        damaged = cv2.GaussianBlur(clean,(9,9),2)
        original,delta = suite.quality(clean,clean,None)
        self.assertEqual(original["gradient_mae"],0)
        bad,_ = suite.quality(clean,damaged,delta)
        self.assertGreater(bad["gradient_mae"],0)
        self.assertGreater(bad["temporal_mae"],0)


if __name__=="__main__":
    unittest.main()
