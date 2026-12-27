import gzip
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import os

import suite72
import samples
from monitor72 import engines
from compare import compare_profiles, contrast


class Checks(unittest.TestCase):
    def test_no_counter_is_not_idle(self):
        rows=[("pid_2_luid_g_engtype_3d",20),("pid_3_luid_g_engtype_3d",30),
              ("pid_3_luid_g_engtype_videodecode",0),("pid_2_luid_n_engtype_compute_0",60)]
        v=engines(rows,{"GPU":"_luid_g_","NPU":"_luid_n_"},2)
        self.assertEqual((v["gpu_3d"],v["renderer_gpu"],v["renderer_npu"]),(30,20,60))
        self.assertEqual(v["gpu_videodecode"],0)
        self.assertIsNone(v["gpu_compute"])
        self.assertTrue(all(x is None for x in engines(rows,{},None).values()))

    def test_paired(self):
        def row(t,n=6):
            return dict(rounds=[dict(p95=t)]*n,WholeFrame=dict(p95=t,mean=t),variance_ms2=1)
        self.assertEqual(contrast(row(2),row(3))["round_p95_ms"],[1]*6)
        with self.assertRaises(ValueError):
            contrast(row(2,4),row(3,4))

    def test_profile_identity(self):
        isolated=dict(profile="isolated",builds={},comparisons={})
        with self.assertRaises(ValueError):
            compare_profiles(isolated,isolated)
        case=dict(display={"refresh_hz":60},arms={},session={"gpu_videodecode":dict(n=1,peak=0)})
        isolated.update(builds={"lighting":1},comparisons={"lighting":case})
        playing=dict(case,session={"gpu_videodecode":dict(n=1,peak=8)})
        b=dict(isolated,profile="background",builds={"lighting":2},comparisons={"lighting":playing})
        self.assertEqual(compare_profiles(isolated,b),{})
        b["builds"]["lighting"]=1
        self.assertIn("lighting",compare_profiles(isolated,b))
        isolated["comparisons"]["lighting"]=playing
        self.assertEqual(compare_profiles(isolated,b),{})

    def test_no_expired_reuse(self):
        lines=["NPU.0 4","d 200 5 1 1 0 0 0.1","d 200 5 2 1 0 0 2","x 200 5 0.1 8"]
        parse=suite72.report69.parse
        self.assertTrue(parse(lines,{200},2)[2][200]["result"]["expired"])
        for bad in [lines[:-1],lines+lines[-1:],lines[:-1]+["x 200 1 0.1 8"],
                    lines[:2]+["d 200 5 2 1 1 2 2",lines[-1]]]:
            with self.assertRaises(ValueError):
                parse(bad,{200},2)
        with self.assertRaises(ValueError):
            parse(lines,{200})

    def test_lighting_expansion(self):
        src=Path(os.getenv("NB_INTEL","D:/Intel Projects"))/"VRS-DoF-master/VRS-DoF-master/Source"
        if not src.exists():
            self.skipTest("Intel sample unavailable")
        with TemporaryDirectory() as tmp, patch.object(samples.prepare,"SRC",Path(tmp)):
            for f in samples.lighting.FILES:
                dst=Path(tmp)/f
                dst.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(src/f,dst)
            samples.instrument()
            self.assertEqual(len(samples.LIGHTS),11)
            cpp=(Path(tmp)/samples.lighting.FILES[0]).read_text(encoding="latin1")
            self.assertIn("mode71=k==10?0:k",cpp)
            self.assertIn("pass%2?10-j:j",cpp)
            self.assertEqual(samples.lighting.MODES[-1],"repeat")

    def test_measured_expiry_margins(self):
        path=samples.ROOT/"results/phase72_20261227T115219.413506Z/async_depth/encoder69.txt.gz"
        with gzip.open(path,"rt") as f:
            gaps=suite72.worker_gaps(f.read().splitlines())
        self.assertEqual(gaps["hybrid"]["late"],120)
        self.assertGreater(gaps["hybrid"]["minimum_ms"],13)
        self.assertEqual(gaps["shadow"]["n"],113)
