import unittest
from unittest.mock import patch

import numpy as np
from pressure import window
from suite59 import analyze, main
from quality59 import limit


class DeliveryTests(unittest.TestCase):
    def test_command_order(self):
        import suite59
        import quality59
        events=[]
        with patch.object(suite59.pressure,"directory",return_value="root"), \
             patch.object(suite59.pressure,"main",lambda p:events.append("pressure")), \
             patch.object(suite59.pressure,"confirmation",lambda p:events.append("confirm")), \
             patch.object(suite59,"sleep",events.append), \
             patch.object(suite59,"delivery",lambda p,kind="base":events.append(kind)), \
             patch.object(quality59,"compare",lambda p:events.append("quality")):
            main()
        self.assertEqual(events,["pressure",25,"confirm",25,"base",25,True,25,"swap","quality"])

    def setUp(self):
        self.paints=[[i-2,i-1,i-.5,i] for i in range(10,80,10)]
        self.block=dict(mode="hybrid",bounds=[20,70],rows=[])

    def frame(self,i,status):
        r=[0.]*18
        r[7]=i
        r[0]=i*10+1
        r[1]=r[0]+.5
        r[15]=r[0]+5
        r[16]=status
        self.block["rows"].append(r)

    def test_account(self):
        for i,status in [(1,1),(2,1),(2,1),(3,3),(4,4),(6,2),(7,1)]:
            self.frame(i,status)
        a=analyze(self.block,self.paints)
        self.assertEqual(a["missing"],[5])
        self.assertEqual((a["paint_ids"],a["captured"],a["useful"]),([2,6],4,1))
        self.assertEqual((a["submissions"],a["duplicates"],a["superseded"],a["expired"],a["busy"]),(2,1,1,1,1))
        self.assertEqual(a["paint_age"][0],6)

    def test_corrupt(self):
        self.frame(2,1)
        self.frame(-1,1)
        with self.assertRaises(ValueError):
            analyze(self.block,self.paints)

    def test_reversal(self):
        self.frame(3,1)
        self.frame(2,1)
        with self.assertRaises(ValueError):
            analyze(self.block,self.paints)

    def test_bypass(self):
        self.block["mode"]="bypass"
        self.assertNotIn("captured",analyze(self.block,self.paints))

    def test_window_boundaries(self):
        a=window(np.array([[0,2,1],[2,4,1],[4,6,1],[6,8,1]]),1,8)
        self.assertEqual((a["frames"],a["queue_duty_pct"],a["low1"]),(3,50,None))
        with self.assertRaises(ValueError):
            window(np.empty((0,3)),0,100)

    def test_edge_guard(self):
        a=np.zeros((8,8,4),np.uint8)
        a[:,:4]=255
        np.testing.assert_array_equal(a,limit(a,255-a))


if __name__=="__main__":
    unittest.main()
