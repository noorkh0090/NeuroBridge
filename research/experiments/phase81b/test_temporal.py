import unittest

import numpy as np
from hdr import same_history, apply, band, hdr
from learn import fit, infer
from evaluate import select


class Temporal(unittest.TestCase):
    def test_same_generation_recent_and_ready(self):
        key = (2,(720,1280))
        old = (key,4)
        self.assertTrue(same_history(old,key,5,False))
        for alt,i,cut in [(key,4,False),(key,7,False),(key,6,True),
                          ((3,key[1]),5,False),((2,(900,1600)),5,False)]:
            self.assertFalse(same_history(old,alt,i,cut))

    def test_deadlines_prefer_latest_and_clear_on_cut(self):
        cuts = [True,False,False,False]
        stamps = [0,1,2,3]
        cost = [1,1,2,1]
        self.assertEqual(select(0,cuts,stamps,stamps,cost),0)
        self.assertEqual(select(2,cuts,stamps,stamps,cost),1)
        self.assertEqual(select(3,cuts,stamps,stamps,cost),2)
        cuts[2] = True
        self.assertEqual(select(3,cuts,stamps,stamps,cost),0)
        cuts[2] = False
        cost[1] = 3
        self.assertEqual(select(3,cuts,stamps,stamps,cost),0)

    def test_signed_bound(self):
        base = np.full((8,8,3),128,np.uint8)
        for sign in (-1,1):
            self.assertEqual(int(apply(base,np.full((8,8),sign*90))[0,0,0]),128+sign*24)
        self.assertFalse(band(np.zeros((8,8),np.float32)).any())
        self.assertFalse(hdr(np.zeros((2,2),np.uint32)).any())

    def test_learning_changes_prediction(self):
        x = np.random.default_rng(1).uniform(size=(1024,8)).astype(np.float32)
        examples = np.column_stack([x,x[:,:3]-.5])
        params,loss = fit(examples[:800],examples[800:])
        self.assertLess(min(loss),loss[0])
        self.assertEqual(infer(x,params).shape,(len(x),3))
        self.assertEqual(sum(p.size for p in params),195)
