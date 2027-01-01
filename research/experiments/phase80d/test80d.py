"""Pure CPU record validation and schedule tests."""
import unittest
from unittest.mock import patch

import json
import fit80d
import compare80d as comparison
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
        with patch.object(d.Path,"read_text",return_value="Intel AI Boost\nNPU.0\n100"), \
             patch.object(d,"read",side_effect=[([bench80d.ARMS.index(self.c["arm"]),2,8,1],self.r),
                                                ([1000,0,0,300,300],self.t)]):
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

    def hybrid(self):
        self.c["arm"]="hybrid"
        self.r[:,7:11]=np.arange(3)[:,None]*100+[11,12,22,23]
        self.r[:,17]=self.r[:,16]

    def test_miss_and_missing_event(self):
        self.hybrid()
        self.r[2,9:11]=[240,241]
        self.r[2,16:18]=0
        r=self.reduce()
        self.assertEqual((r["consumed"],r["fallback"],r["positive_consumed"]),(2,1,1))
        self.assertEqual((r["deadline_misses"],r["unused"]),(1,1))
        self.assertEqual(r["gpu_boundary_inside_request"],3)
        self.assertEqual(r["enclosed_requests"],2)

    def test_callback_after_selection(self):
        self.hybrid()
        self.r[1,10]=150
        with self.assertRaises(ValueError):
            self.reduce()

    def test_wrong_inference(self):
        self.hybrid()
        self.r[1,17]=1
        with self.assertRaises(ValueError):
            self.reduce()

    def test_retirement(self):
        self.r=np.column_stack([self.r,[0,0,0]])
        with self.assertRaisesRegex(ValueError,"graphics owner"):
            self.reduce()
        self.r[-1,-1]=1
        self.assertTrue(self.reduce()["retirement_trace"])

    def test_fused_timing(self):
        self.hybrid()
        self.c["fused"]=True
        self.r[:,11]=self.r[:,3]-1
        result=self.reduce()
        self.assertIn("ssao_with_features",result["gpu_pass_ms"])
        self.assertNotIn("pack_region",result["gpu_pass_ms"])

    def test_fused_and_visible(self):
        for stage in ("fusion","fusion-ba","visible"):
            for case in bench80d.cases(stage):
                self.assertEqual(bool(case["sync"] and case["limit"]),stage=="visible")
                self.assertEqual(case["fused"],case["arm"]!="intact")
                self.assertLessEqual(case["warm"]+case["count"]+case["tail"],512)

    def test_distinct_replays(self):
        baseline=list(bench80d.cases("compare"))
        paired=list(bench80d.cases("paired"))
        self.assertEqual([(c["arm"],c["width"],c["count"]) for c in baseline],
                         [(c["arm"],c["width"],c["count"]) for c in reversed(paired)])

    def test_guidance_oracle(self):
        model=json.loads((bench80d.HERE/"gain.json").read_text())
        self.assertEqual(model["valar"],bench80d.REV)
        self.assertEqual(model["stem"],fit80d.STEM.tolist())
        self.assertEqual(model["bias"],fit80d.BIAS.tolist())
        x=np.zeros((90,160,4),np.float16)
        y=fit80d.predict(x,model["head"])[...,None]
        self.assertEqual((x.nbytes,y.nbytes),(115200,28800))
        self.assertEqual(fit80d.check_tile(x,y,model),0.)
        y[45,40]=0.
        with self.assertRaises(ValueError):
            fit80d.check_tile(x,y,model)
        x[0,0,0]=1
        with self.assertRaises(ValueError):
            fit80d.features(x)

    def test_tier_requires_runtime_evidence(self):
        self.c.update(arm="coarse",fused=True,rate=5)
        with self.assertRaisesRegex(ValueError,"shading rate"):
            self.reduce()
        for tier,tile,rate in [(1,8,5),(2,16,5),(2,8,4)]:
            with patch.object(d,"read",return_value=([9,tier,tile,1,rate],self.r)):
                with self.assertRaisesRegex(ValueError,"shading rate"):
                    d.timeline(d.Path(),self.c)

    def test_rate_arms(self):
        arms=list(bench80d.cases("rates"))
        self.assertEqual([(a["arm"],a["rate"]) for a in arms],
                         [("intact",0),("fullrate",1),("coarse",5),("half",4)])
        self.assertTrue(all(a["level"]==2 and a["width"]==1280 for a in arms))

    def test_tile_policy(self):
        z=np.array([[.03,.032],[.03,.09],[.092,.093],[.14,.141],[.16,.161],[.16,.17]])
        self.assertEqual(comparison.eligible(z).tolist(),[True,False,False,False,True,False])

    def test_no_credit_when_not_shown(self):
        self.hybrid()
        self.c["events"]=[]
        r=self.reduce()
        self.assertEqual((r["consumed"],r["positive_consumed"]),(3,0))

    def test_screen_rejects_degraded_or_incomplete_samples(self):
        a=[dict(white_title=413,lost_title=0,ssim=.99,edge_mae=2,psnr_db=40,
                temporal_mae=1 if i in (1,2) else None) for i in range(4)]
        self.assertTrue(d.rate_screen(a))
        self.assertFalse(d.rate_screen(a[:3]))
        for field,value in (("lost_title",1),("temporal_mae",None),("ssim",.989),
                            ("edge_mae",2.001),("psnr_db",39.99)):
            self.assertFalse(d.rate_screen(a[:1]+[dict(a[1],**{field:value})]+a[2:]))

    def test_failed_trial(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            p=d.Path(tmp)
            c=dict(next(bench80d.cases("rates")),failure={"thermal_zone_max_celsius":98.05},
                   error="emergency",exit_code=1,events=[])
            (p/"raw.json").write_text(json.dumps(c))
            row=d.case_result(p)
            self.assertEqual(row["failed_acpi_zone_c"],98.05)
            self.assertIsNone(row["cpu_package_c"])
            self.assertNotIn("submitted_hz",row)

    def test_ambiguous_display(self):
        self.c["events"]*=2
        self.assertFalse(d.positive_ids(self.c,self.t))
