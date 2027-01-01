import unittest
from unittest.mock import patch
import numpy as np

import models62 as nn
from precision62 import mixed
import suite62 as suite


class NeuralTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank=nn.fit()

    def test_teacher_split_and_compatibility(self):
        self.assertFalse(set(nn.TRAIN)&set(nn.VALID))
        for k,v in zip(nn.model.fit(),self.bank["A"]):
            np.testing.assert_array_equal(k,v[:,:,0,0])
        self.assertEqual(set(self.bank),set("ABCDE"))

    def test_shared_layout(self):
        for layers in self.bank.values():
            net=nn.graph(layers)
            for port in (net.input(),net.output()):
                self.assertEqual(list(port.shape),[1,4,90,160])
                self.assertEqual(port.element_type,nn.ov.Type.f16)
            self.assertTrue(np.isfinite(nn.stats(layers)["validation_mae"]).all())

    def test_wrong_input_and_current_frame(self):
        a,_=nn.samples(6300)
        b,_=nn.samples(6301)
        for weights in self.bank.values():
            expected=nn.forward(a,weights)
            self.assertGreater(float(abs(expected-nn.forward(b,weights)).max()),.025)
            np.testing.assert_array_equal(expected,nn.forward(a,weights))

    def test_optional_precision(self):
        self.assertEqual(sum(n.get_type_name()=="FakeQuantize" for n in
                             mixed(self.bank["B"]).get_ops()),2)

    def test_scheduling(self):
        for mode,code in (("Q","Q"),("W","W"),("tight","O")):
            case=dict(tier="heavy",blocks=[])
            def block(dll,b,auth,capture):
                b["metrics"]={}
                self.assertEqual(b["source_rate"],0)
                self.assertEqual(b["mode"],"O")
                times=(suite.ct.c_double*6)()
                def check_call(hwnd,pid,c,r,t):
                    self.assertEqual(chr(c),code)
                    self.assertEqual(times[2],int(mode=="tight"))
                    times[5]=1
                dll.capture62=check_call
                capture(1,2,0,0,suite.ct.addressof(times))
            with patch.object(suite.base,"block",block),patch.object(suite,"select"):
                suite.trial(type("Dummy",(),{})(),case,mode,suite.random.Random(2),None,dict(compiles=[]))


if __name__=="__main__":
    unittest.main()
