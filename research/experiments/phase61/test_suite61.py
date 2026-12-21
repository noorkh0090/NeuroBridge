"""Software-only checks. No capture windows or compiled inference."""
from unittest import TestCase, main
from unittest.mock import patch
import numpy as np

import suite61 as suite
from suite61 import model
from report61 import summarize


def frame():
    src=[[t-2,t-1,t,t+1,.5,i,0,i,i,t] for i,t in enumerate((0,33,66,100,133))]
    r=[34,35,36,37,38,39,.2,2,40,41,42,43,.3,.4,44,45,1,1]
    return dict(mode="O",hz=30,pressure=False,bounds=[30,125],source=src,
                rows=[r],cpu_ms=2.5)


class TimingTests(TestCase):
    def test_marker_alignment_and_traffic(self):
        b=frame()
        item=summarize([b],[])
        self.assertEqual(item["counts"]["useful"],1)
        self.assertEqual(item["counts"]["paints"],3)
        self.assertEqual(item["ms"]["source_submit_to_present"][0],12)
        self.assertEqual(item["ms"]["event_to_ready"][0],10)
        self.assertEqual(item["ms"]["present"][0],1)
        self.assertEqual(item["shared_logical_bytes"],dict(input=115200,output=115200))
        self.assertIsNone(item["runs"][0]["package_j_per_useful"])
        self.assertEqual(item["runs"][0]["missed_source_ticks"],0)
        b["mode"]="J"
        self.assertEqual(summarize([b],[])["shared_logical_bytes"]["output"],4147200)

    def test_invalid_completion_or_marker(self):
        for column,value in ((10,50),(7,-1),(0,28)):
            b=frame()
            b["rows"][0][column]=value
            with self.assertRaises(ValueError):
                summarize([b],[])

    def test_no_followup_after_stop(self):
        with patch.object(suite.fence,"directory"), patch.object(suite.fence,"run"), \
             patch.object(suite,"reduce_log"), patch.object(suite,"sleep") as delay, \
             patch.object(suite,"run",side_effect=RuntimeError("Emergency")) as run:
            with self.assertRaisesRegex(RuntimeError,"Emergency"):
                suite.main()
            delay.assert_called_once_with(25)
            run.assert_called_once()

    def test_matrix(self):
        cases=[(hz,load) for tag,hz,load,order,d in suite.plans() if tag=="matrix"]
        self.assertEqual(set(cases),{(hz,load) for hz in (30,45,60) for load in (False,True)})
        for tag,hz,load,order,d in [*suite.plans(),*suite.confirmation()]:
            self.assertLess((d+350)*hz/1000,256)
            if tag=="matrix":
                self.assertEqual(order,order[::-1])
                self.assertEqual(set(m for m,*_ in order),set("BFJNOP"))


class GuidanceTests(TestCase):
    def test_directional_features(self):
        image=np.zeros((8,16,3),np.uint8)
        image[:,1:8:2]=255
        image[1::2,8:]=255
        np.testing.assert_array_equal(model.features(image),[[[1,0,1,1],[0,1,1,1]]])

    def test_fp16_shape_and_fit(self):
        w=model.fit()
        self.assertEqual(sum(x.size for x in w),64)
        graph=model.network(w)
        for port in (graph.input(),graph.output()):
            self.assertEqual(list(port.shape),[1,4,90,160])
            self.assertEqual(port.element_type,suite.ov.Type.f16)
        low,_=model.training_pair(8800)
        old=low.copy()
        result=model.reference(low,w)
        self.assertEqual(result.shape,(216,384,3))
        np.testing.assert_array_equal(low,old)
        self.assertFalse(np.array_equal(result,model.reference(255-low,w)))
        np.testing.assert_array_equal(result,model.reference(low,w))


if __name__=="__main__":
    main()
