"""Pure CPU record validation and schedule tests."""
import unittest
from unittest.mock import patch

import bench80d
import reduce80d as d
import numpy as np


class PipelineTests(unittest.TestCase):
    def test_control(self):
        a=list(bench80d.cases("screen"))
        self.assertEqual([r["arm"] for r in a],["intact","split","pack","signal"])
        self.assertEqual([r["arm"] for r in bench80d.cases("reverse")],[r["arm"] for r in reversed(a)])
        self.assertTrue(all(r["width"]==1280 and r["mode"]==2 and r["sync"]==0 for r in a))
        self.assertEqual({r["width"] for r in bench80d.cases("stock")},{1920,1600,1536,1280})

    def setUp(self):
        self.c=dict(list(bench80d.cases("screen"))[3],qpc_hz=1000,count=3,warm=0,tail=0,
                    events=[[1,40,8,0,None,6,1,0]])
        self.t=np.array([[0,1,2,32,38,40,41,1,1,50,3,4,24,29,39,40] for _ in range(3)])
        self.r=np.array([[1,1,1,4,5,6,10,0,0,0,11,7,8,9,34,39,1,0,
                          3,5,6,12,15,27,33,35,37] for _ in range(3)])
        for i in range(3):
            self.t[i,:7]+=i*100
            self.t[i,10:]+=i*100
            self.r[i,[0,16]]=i+1
            self.r[i,2]=1+i%2
            self.r[i,[3,4,5,6,10,11,12,13,14,15]]+=i*100
            self.r[i,18:]+=i*100

    def reduce(self):
        with patch.object(d,"read",side_effect=[([3,2,8,1],self.r),([1000,0,0,300,300],self.t)]):
            return d.timeline(d.Path(),self.c)

    def test_boundaries(self):
        result=self.reduce()
        self.assertEqual(result["host_ms"]["worker_to_shading"]["mean"],-2)
        self.assertEqual(result["host_ms"]["worker_to_scaler"]["mean"],29)
        self.assertEqual(result["hits"],3)
        self.assertEqual(result["positive_consumed"],0)

    def test_wrong_frame(self):
        self.r[1,16]=1
        with self.assertRaises(ValueError):
            self.reduce()

    def test_unfinished(self):
        self.r[1,10]=145
        with self.assertRaises(ValueError):
            self.reduce()

    def test_generation(self):
        self.r[1,1]=2
        with self.assertRaises(ValueError):
            self.reduce()

    def test_negative_pass(self):
        self.r[0,21]=1
        with self.assertRaises(ValueError):
            self.reduce()

    def test_early_reuse(self):
        self.r[0,10]=233
        self.r[0,16]=0
        with self.assertRaises(ValueError):
            self.reduce()

    def test_ambiguous_display(self):
        self.c["events"]*=2
        self.assertFalse(d.positive_ids(self.c,self.t))
