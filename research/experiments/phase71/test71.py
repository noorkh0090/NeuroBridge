import gzip
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import suite71
import lighting
import clusters
import numpy as np
import sample


class Tests(unittest.TestCase):
    def test_absent_light_is_not_a_gain(self):
        modes=lighting.MODES
        tags=[p*10000+k*100+i for p in range(7) for k in range(len(modes))
              for i in range(4 if p==6 else 20)]
        rows={tag:dict(WholeFrame=2,Forward=1) for tag in tags}
        results={m:dict(quality=dict(mse=1)) for m in modes}
        with TemporaryDirectory() as tmp, patch.object(suite71,"timings",return_value=rows), \
                patch.object(suite71,"reduce_modes",return_value=results):
            host=Path(tmp)/"host66.txt"
            host.write_text("".join(f"t {tag} 1 0 14 8 1 0\n" for tag in tags))
            data=suite71.summarize(Path(tmp))["results"]
            self.assertNotIn("native_minus_arm",data["no_directional"])
            self.assertEqual(data["no_cube_shadow"]["frames_with_resource"],120)
            host.write_text(host.read_text().replace("t 100 1 0 14","t 100 1 0 13"))
            with self.assertRaisesRegex(ValueError,"Unmatched"):
                suite71.summarize(Path(tmp))

    def test_qualified_timestamps_and_blocked_followup(self):
        root=suite71.ROOT/"results/phase71_20261225T175057.222974Z"
        control=root/"qualification68"
        saved=json.loads((control/"bistro.json").read_text())
        self.assertTrue(saved["complete"])
        with TemporaryDirectory() as tmp:
            for file in ("host66.txt","gpu66.txt"):
                (Path(tmp)/file).write_bytes(gzip.decompress((control/(file+".gz")).read_bytes()))
            rows=suite71.timings(Path(tmp),sample.MODES)
        for k,name in enumerate(sample.MODES):
            for label in ("Forward","WholeFrame"):
                delta=suite71.contrasts(rows,k)[label]
                expected=saved["results"]["native"][label]["p95"]-saved["results"][name][label]["p95"]
                self.assertAlmostEqual(delta["pooled_p95_ms"],expected)
        stopped=json.loads((root/"bistro.json").read_text())
        self.assertFalse(stopped["complete"])
        self.assertNotIn("results",stopped)
        stop=stopped["failure"]
        self.assertTrue(stop["fresh_publication"])
        self.assertEqual(stop["safety_max_c"],max(stop["package_readings_c"]))
        self.assertGreater(stop["safety_max_c"],stop["thermal_zone_max_celsius"])

    def test_nonblocking_snapshot(self):
        mask=bytes(18432)
        key=(3,5,7)
        self.assertIs(clusters.select((key,9,mask),key,9),mask)
        for invalid in (None,(key,10,mask),(key,0,mask[:-1]),(key,0,bytearray(mask)),
                        ((2,5,7),0,mask),((3,6,7),0,mask),((3,5,8),0,mask)):
            self.assertIsNone(clusters.select(invalid,key,9))

    def test_emissive_and_high_bit(self):
        corners=clusters.cells()
        lights=np.array([[0,0,0,0,0,-1,1,.3,1.5]]*31+[[0,0,0,0,0,1,50,.1,2.5]])
        words=np.frombuffer(clusters.encode(corners,lights),dtype='<u4')
        self.assertEqual(words.size,32*18*8)
        self.assertTrue(np.all(words & (1<<31)))
        self.assertTrue(words[16+9*32]&1)
        self.assertEqual(words[-1],1<<31)
        self.assertEqual(clusters.missing(words,corners,lights[[0]]),0)
        with self.assertRaises(ValueError):
            clusters.encode(corners,np.vstack([lights,lights[:1]]))

    def test_signed_paired_delta(self):
        rows={p*10000+k*100+i:dict(Forward=10+p-k,WholeFrame=20+p+k)
              for p in range(6) for k in (0,1) for i in range(20)}
        delta=suite71.contrasts(rows,1)
        self.assertEqual(delta["Forward"]["paired_mean_ms"],[1]*6)
        self.assertEqual(delta["WholeFrame"]["pooled_p95_ms"],-1)
        del rows[101]
        with self.assertRaises(KeyError):
            suite71.contrasts(rows,1)

    def test_opaque_only_and_conflict(self):
        src=Path(os.getenv("NB_INTEL","D:/Intel Projects"))/"VRS-DoF-master/VRS-DoF-master/Source"
        if not src.is_dir():
            self.skipTest("No Intel VRS-DoF tree")
        with TemporaryDirectory() as tmp, patch.object(lighting.prepare,"SRC",Path(tmp)):
            for conflict in (False,True):
                for f in lighting.FILES:
                    dst=Path(tmp)/f
                    dst.parent.mkdir(exist_ok=True,parents=True)
                    shutil.copyfile(src/f,dst)
                if conflict:
                    (dst.parent/"extra.hlsl").write_text("float a=g_Global.SinTime1Pi;")
                    with self.assertRaisesRegex(ValueError,"Conflicting"):
                        lighting.instrument()
                else:
                    lighting.instrument()
                    cpp=(Path(tmp)/lighting.FILES[0]).read_text(encoding="latin1")
                    self.assertIn("mode71=k==8?0:k",cpp)
                    self.assertIn("opaque71=-1; m_lighting->SetAOMap",cpp)
                    self.assertIn("opaque71=mode71",cpp)
