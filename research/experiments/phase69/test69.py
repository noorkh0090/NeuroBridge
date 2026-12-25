import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import suite69
import report69
from offline import graph_check


class Tests(unittest.TestCase):
    def test_changing_inputs_and_corruption(self):
        run=graph_check()
        self.assertEqual(run["bytes_per_map_pair"],129600)
        self.assertEqual(len({tuple(r["active"]) for r in run["frames"]}),6)
        self.assertTrue(all(r["negative_detected"]==1 and not r["mismatches"] for r in run["frames"]))

    def setUp(self):
        self.log=["NPU.0 3","d 1000 1 1 1 0 0 0.15","d 1000 1 2 1 1 2 5",
                  "r 1000 1 0.1 0.02 0.001 1.2 0.1 2 4 0.03 9000 16000"]

    def test_separate_deadlines(self):
        _,_,rows=report69.parse(self.log,{1000})
        self.assertEqual(rows[1000][1][1],0)
        self.assertEqual(rows[1000][2][2],2)

    def test_rejected_traces(self):
        for index,text in [(0,"GPU.0 3"),(1,"d 1000 1 1 1 1 0 3"),
                           (2,"d 1000 2 2 1 1 2 5"),(2,"d 1000 1 2 1 0 2 5"),
                           (2,"d 1000 1 2 1 1 0 5"),(3,self.log[3].replace("1.2","nan"))]:
            lines=self.log.copy()
            lines[index]=text
            with self.subTest(text=text),self.assertRaises(ValueError):
                report69.parse(lines,{1000})
        for trace in (self.log[:-1],self.log+[self.log[-1]],self.log+["d 1001 1 1 0 0 0 0"]):
            with self.assertRaises(ValueError):
                report69.parse(trace,{1000})

    def test_full_lanes_and_late_retirement(self):
        trace=self.log[:3]+["d 1001 2 1 0 0 0 0","d 1001 2 2 0 0 0 0",self.log[3]]
        _,_,rows=report69.parse(trace,{1000,1001})
        self.assertNotIn("result",rows[1001])
        with self.assertRaises(ValueError):
            report69.parse(trace+[self.log[3].replace("1000 1","1001 2")],{1000,1001})

    def test_strongest_eligible_p95(self):
        def trial(mean,p95,passed=True):
            return dict(WholeFrame=dict(mean=mean,p95=p95),quality=dict(eligible=passed),
                        rounds=[dict(p95=p95)]*6,changed_frames=5,screened_actions=True)
        rows={k:trial(18,24) for k in report69.MODES}
        rows.update(shadow=trial(8,9),low=trial(17,26),tile=trial(19,21),
                    high=trial(13,16,False),hybrid=trial(16,20))
        report=report69.compare(rows)
        self.assertEqual(report["best_gpu"],dict(mean="low",p95="tile"))
        self.assertTrue(report["hybrid_screen_pass"])
        rows["hybrid"]["changed_frames"]=0
        self.assertFalse(report69.compare(rows)["hybrid_screen_pass"])
        rows["hybrid"]=trial(15,20.01)
        self.assertFalse(report69.compare(rows)["hybrid_screen_pass"])

    def test_no_old_logs(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"probe68.txt").write_text("old")
            with self.assertRaisesRegex(RuntimeError,"fresh"):
                suite69.replay(path,path)
            self.assertEqual((path/"probe68.txt").read_text(),"old")

    def test_build_patch_anchors(self):
        count=suite69.offline.check_patches()
        if count is None:
            self.skipTest("Intel VRS-DoF sample unavailable")
        self.assertEqual(count,7)

    def test_shader_permutations(self):
        for fused in (False,True):
            self.assertGreater(suite69.offline.compile_shader(fused),0)

    def test_unverified_diagnostic_is_terminal(self):
        trace=["NPU.0 3","d 61000 3 1 0 0 0 0","d 61000 3 2 0 0 0 0"]
        with self.assertRaisesRegex(ValueError,"Missing map"):
            report69.parse(trace,{61000})
