import unittest
import numpy as np

from suite58 import game_fit, marker, replay, stats
from analysis58 import renderer, paced_result


class Regression(unittest.TestCase):
    def test_expired_ticks(self):
        self.assertEqual(paced_result({"rows":[]},None)["useful"],0)
        result=paced_result({"rows":[[1,17,21],[2,34,55]],"useful":1},None)
        self.assertEqual(result["useful"],1)
        self.assertAlmostEqual(result["mean_age_ms"],12.5)

    def test_windows(self):
        self.assertIsNone(renderer([[0,2,1]],[(0,1)]))
        x=renderer([[0,2,1],[2,4,1],[4,8,3]],[(0,4)])
        self.assertEqual((x["n"],x["queue_pct"],x["fps"]),(2,50,500))

    def test_marker(self):
        image=np.zeros((86,600,4),np.uint8)
        word=97|((65535^97)<<16)
        for i in range(32):
            image[84,19+18*i,0]=255*((word>>i)&1)
        self.assertEqual(marker(image),97)
        image[84,19,0]=0
        with self.assertRaises(ValueError):
            marker(image)

    def test_depth(self):
        class Mock:
            pending={}
            peak=0
            def clock56(self): return 0
            def start58(self,mode,i,s,p,slot,row):
                if slot in self.pending:
                    raise AssertionError("slot reused")
                self.pending[slot]=i
                self.peak=max(self.peak,len(self.pending))
            def retire58(self,mode,i,slot,row):
                row[7]=self.pending.pop(slot)
        for m,d in ((5,1),(6,2),(7,1)):
            dll=Mock()
            raw,_=replay(dll,m,11,lambda:None)
            self.assertEqual(raw[:,7].tolist(),list(range(11)))
            self.assertEqual((dll.peak,dll.pending),(d,{}))

    def test_scores(self):
        r=np.zeros((3,8))
        r[:,7]=[2,4,18]
        self.assertEqual(stats(r)["late"],1)
        self.assertIsNone(stats(r)["npu"])
        with self.assertRaises(ValueError):
            stats(r[::-1])

    def test_head(self):
        a=game_fit()
        self.assertEqual(a.shape,(9,16))
        self.assertTrue(np.isfinite(a).all() and a.any())
        np.testing.assert_array_equal(a,game_fit())


if __name__=="__main__":
    unittest.main()
