"""CPU-only regression checks. No display, device queries or inference."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import audit80e
import bench80e as bench
import reduce80e as e
from reduce80e import np


class PolicyTests(TestCase):
    def test_orders(self):
        for width in bench.WIDTHS:
            a=list(bench.trials("screen",width,60))
            b=list(bench.trials("pair",width,60))
            self.assertEqual([c["rate"] for c in a],[0,1,6,5,4])
            for x,y in zip(a,reversed(b),strict=True):
                self.assertEqual(dict(x,index=y["index"],stage="pair"),y)
                self.assertEqual(x["mode"],0 if width==1920 else 2)
                self.assertEqual(x["target"],0)
                self.assertLessEqual(x["warm"]+x["tail"]+x["count"],512)
        self.assertEqual(bench.prior.STAGES["rates"][::-1],bench.prior.STAGES["rates-ba"])

    def test_options(self):
        for fps in (30,45,60):
            c=next(bench.trials("control",1600,fps))
            self.assertEqual((c["rate"],c["target"]),(6,fps))
        self.assertEqual([(c["sync"],c["limit"]) for c in bench.trials("display",1536,45)],
                         [(0,0),(0,1),(1,0),(1,1)])
        self.assertEqual(next(bench.trials("easu",1280,60))["mode"],3)
        for bad in [("native",1280,60),("easu",1920,60),("short",960,45),("control",1280,44)]:
            with self.assertRaises(ValueError):
                next(bench.trials(*bad))

    def test_mixed(self):
        x=np.array([[[.01,.011,0,0],[.05,.051,.0001,.0003],[.05,.051,.0003,.0001],
                     [.1,.101,0,0],[.03,.031,.0011,0],[.03,.0329,0,0]]])
        self.assertEqual(audit80e.mixed(x,False).tolist(),[[5,4,1,0,0,0]])
        self.assertFalse(audit80e.mixed(x,True).any())

    def test_partial_row_and_bounds(self):
        for width,cols,rows in [(1280,160,90),(1536,192,108),(1600,200,113),(1920,240,135)]:
            x=np.zeros((4,rows,cols),np.uint8)
            x[1:,0,:3]=[1,4,5]
            stats=e.histogram(x.tobytes(),width,6,[6]*4)
            self.assertEqual(stats[2],{"1x1":cols*rows-3,"1x2":1,"2x1":1,"2x2":1})
            with self.assertRaises(ValueError):
                e.histogram(x.tobytes()[:-1],width,6,[6]*4)
        x=np.zeros((4,113,200),np.uint8)
        x[3,-1,0]=4
        with self.assertRaisesRegex(ValueError,"Partial"):
            e.histogram(x.tobytes(),1600,4,[4]*4)

    def test_corruption_and_cut(self):
        x=np.zeros((4,90,160),np.uint8)
        for frame,code,rate,choice in [(0,1,6,6),(1,3,6,6),(1,4,1,0),(3,1,4,4),(1,5,6,4)]:
            x.fill(0)
            x[frame,0,0]=code
            with self.assertRaises(ValueError):
                e.histogram(x.tobytes(),1280,rate,[choice]*4)

    def test_retirement_and_only_measured_invocations(self):
        c=dict(next(bench.trials("intact",1280,60)),complete=True)
        n=c["count"]+c["warm"]+c["tail"]
        a=np.zeros((n,7),np.int64)
        t=np.zeros((n,16),np.int64)
        u=np.zeros((n,28),np.int64)
        a[:,1]=t[:,9]=10
        a[:32,1]=t[:32,9]=100
        a[:,3:5]=[10,20]
        u[:,21]=21
        def measure():
            with patch.object(e.d,"case_result",return_value={}),patch.object(e.d,"read",
                    side_effect=[([160,90,0],a),([1000],t),([],u)]):
                return e.measures(Path("."),c)
        self.assertEqual(measure()["ps_segments"]["opaque"]["mean"],10)
        for column,bad in [(6,1),(6,-1),(1,11),(3,22),(5,5)]:
            saved=a[0,column]
            a[0,column]=bad
            with self.assertRaises(ValueError):
                measure()
            a[0,column]=saved

    def test_matching(self):
        c=dict(next(bench.trials("intact",1280,60)),complete=True,display={})
        self.assertTrue(e.matched(c,dict(c,width=1920,mode=0)))
        for k,v in dict(display=None,complete=False,limit=1,sync=1,level=1,count=64).items():
            self.assertFalse(e.matched(c,dict(c,**{k:v})))
