import unittest
from unittest.mock import patch

from suite60 import metrics, ORDER
from compare60 import aggregate
import suite60


def fixture(mode):
    rows=[]
    for i in range(6):
        t=10+16*i
        rows.append([t-2,t-1,t-.2,t,.8,i,0,i,100+i,200+i])
    return dict(source=rows,mode=mode,bounds=[26,90],cpu_ms=4,rows=[])


class IsolationTests(unittest.TestCase):
    def test_failed_matrix_stops_followup(self):
        with patch.object(suite60,"run",side_effect=RuntimeError("Emergency")), \
             patch.object(suite60.Path,"mkdir"), patch.object(suite60,"optimize") as followup:
            with self.assertRaisesRegex(RuntimeError,"Emergency"):
                suite60.main()
            followup.assert_not_called()

    def test_launcher_cooldown(self):
        calls=[]
        with patch.object(suite60.Path,"mkdir"), \
             patch.object(suite60,"run",lambda root,conditions,order,tag:calls.append(tag)), \
             patch("compare60.summarize",lambda root,tag:calls.append("summary")), \
             patch.object(suite60,"sleep",calls.append):
            suite60.main()
        self.assertEqual(calls,["matrix","summary",25,"fence","summary"])

    def test_callback_during_source_present(self):
        b=fixture("C")
        b["rows"]=[[25.9,26,27,28,29,0,0,2,0,0,0,0,0,0,0,0,0,1]]
        b.update(hz=60,pressure=False)
        result=aggregate([b])
        self.assertEqual(result["counts"]["event_before_return"],1)
        self.assertEqual(result["ms"]["source_submit_to_event"][0],.1)
        b["rows"][0][0]=25
        with self.assertRaises(ValueError):
            aggregate([b])

    def test_gpu_fence_is_not_zero_cost_copy(self):
        b=fixture("M")
        b.update(hz=60,pressure=False,replay_equal=True)
        b["rows"]=[[26,27,28,29,0,30,.1,2,31,32,33,34,.3,.2,35,36,1,1]]
        result=aggregate([b])
        self.assertNotIn("copy_and_wait",result["ms"])
        self.assertEqual(result["ms"]["source_submit_to_present"][0],10.2)
        b["replay_equal"]=False
        with self.assertRaises(ValueError):
            aggregate([b])

    def test_source_window(self):
        b=fixture("A")
        b["source"][1][4]=-1
        b["source"][2][6]=-1
        m=metrics(b)
        self.assertEqual((m["paints"],m["dxgi_valid"],m["gpu"][0]),(4,3,.8))
        self.assertNotIn("captured",m)

    def test_separate_compute(self):
        b=fixture("G")
        b["compute"]=[[10,11,12],[30,34,35],[90,99,100]]
        m=metrics(b)
        self.assertEqual((m["requests"],m["request"][0]),(1,4))
        self.assertNotIn("useful",m)

    def test_reject_missing_capture(self):
        with self.assertRaises(ValueError):
            metrics(fixture("C"))

    def test_matched_order(self):
        self.assertEqual(sorted(ORDER),list("ABCDEFGHIJKL"))

    def test_no_credit_for_unpresented_frames(self):
        b=fixture("L")
        for i in (2,3,4,5):
            t=b["source"][i-1][3]
            b["rows"].append([t+1,t+2,t+3,t+4,t+5,t+6,.1,i,t+7,t+8,t+9,t+10,.3,0,t+11,0,0,1])
        m=metrics(b)
        self.assertEqual((m["useful"],m["requests"],m["to_ready"][0]),(0,4,9))
        self.assertIsNone(m["swap_copy"])
        self.assertIsNone(m["present"])

    def test_bad_marker(self):
        b=fixture("F")
        b["rows"]=[[0]*7+[-1]+[0]*10]
        with self.assertRaises(ValueError):
            metrics(b)


if __name__=="__main__":
    unittest.main()
