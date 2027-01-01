"""CPU-only checks. No process launch, download or ETW collection."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from patch import unpack_hero
import reduce80c as reducer
from suite80c import cases
from upstream80c import blob, safe


class HostTests(unittest.TestCase):
    def test_controls(self):
        configs = list(cases("confirm"))
        self.assertEqual([(c["mode"], c["width"]) for c in configs],
                         [(3,1536),(2,1536),(0,1920),(1,1920)])
        for c in configs:
            self.assertEqual((c["level"], c["sync"], c["limit"], c["shadow"]), (2,0,0,4096))
            self.assertEqual(c["count"] % 32, 0)
            self.assertLessEqual(c["warm"]+c["count"]+c["tail"], 512)

    def test_latency_arms(self):
        arms = list(cases("latency"))
        self.assertEqual({(c["sync"],c["limit"]) for c in arms}, {(0,0),(0,1),(1,0),(1,1)})
        self.assertTrue(all(c["drain"] and c["tail"] >= 48 for c in arms))
        full=[list(cases("reverse"))[-1],*cases("queue")]
        self.assertEqual({(c["sync"],c["limit"]) for c in full}, {(0,0),(0,1),(1,0),(1,1)})
        self.assertTrue(all((c["width"],c["mode"],c["count"])==(1536,3,192) for c in full))

    def test_order(self):
        self.assertEqual([(c["width"],c["mode"]) for c in cases("reverse")],
                         [(c["width"],c["mode"]) for c in cases("confirm")][::-1])

    def test_mismatch(self):
        r, c = cases("screen")
        c["complete"] = r["complete"] = True
        self.assertTrue(reducer.compatible(c,r))
        for k in ("level","sync","limit","shadow","count","life"):
            self.assertFalse(reducer.compatible(dict(c, **{k:c[k]+1}), r), k)
        self.assertFalse(reducer.compatible(c,c))

    def test_lifecycle(self):
        self.assertFalse(reducer.valid_ids([1,2,1,2],False,2))
        self.assertTrue(reducer.valid_ids([1,2,1,2],True,2))
        self.assertFalse(reducer.valid_ids([1,2,1,1],True,2))

    def test_source_identity(self):
        self.assertEqual(blob(b"test\n"), "9daeafb9864cf43055ae93beb0afd6c7d144bfa4")
        for path in ("../path","Core/../file","C:/src","/file",r"x\y"):
            with self.assertRaises(ValueError):
                safe(path)

    def test_embedded_image(self):
        raw = b"\x89PNGexample"
        data = json.dumps(dict(buffers=[{}],images=[dict(bufferView=0)],
                               bufferViews=[dict(byteOffset=4,byteLength=len(raw))])).encode()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"AntiqueCamera.glb").write_bytes(b"glTF"+bytes(8)+struct.pack("<I",len(data))
                                               +b"JSON"+data+bytes(12)+raw)
            unpack_hero(p)
            self.assertEqual((p/"hero0.png").read_bytes(),raw)
            self.assertEqual(json.loads((p/"camera.gltf").read_text())["images"][0]["uri"],"hero0.png")

    def test_pixels(self):
        a=np.zeros((48,240,3),np.uint16)
        a[10,12]=1023
        b=a.copy()
        b[10,12]=0
        b[10,13]=1023
        with patch.object(reducer,"rgb",side_effect=[a,a,a,b,a,a,a,a]):
            rows=reducer.assess(None,None)
        self.assertEqual([r["changed_rgb10_pixels"] for r in rows],[0,2,0,0])
        self.assertEqual(rows[1]["lost_white_title_pixels"],1)
        self.assertGreater(rows[1]["temporal_mae"],0)
        self.assertIsNone(rows[3]["temporal_mae"])

    def test_blank(self):
        with patch.object(reducer,"rgb",return_value=np.zeros((8,8,3),np.uint16)):
            with self.assertRaisesRegex(ValueError,"Blank"):
                reducer.assess(None,None)


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)
        self.c=dict(next(cases("screen")),warm=1,count=2,tail=1,qpc_hz=1000,
                    complete=True,coverage="unavailable",samples=[],polls=[],
                    events=[[1,15,8,0,None,7,1,0],[1,25,8,0,None,None,1,1]])
        self.rows=[[t+i for i in range(7)]+[0,t//10+1,75]+[t+i for i in range(6)]
                   for t in range(0,40,10)]

    def reduce(self):
        (self.path/"raw.json").write_text(json.dumps(self.c))
        np.savetxt(self.path/"ticks.txt", self.rows,fmt="%d",comments="",
                   header="1000 0 0 40 40 512 1000 0 0 0 0")
        return reducer.summary(self.path)

    def test_bounds(self):
        r=self.reduce()
        self.assertEqual((r["positive"],r["discarded"],r["unknown"]), (1,1,0))
        self.assertEqual(r["pre_wait_age_ms"]["mean"],12)
        self.assertEqual(r["gpu_span_ms"]["mean"],5)
        self.assertIsNone(r["gpu_3d_pct"])

    def test_gap(self):
        self.c["events"].pop()
        r=self.reduce()
        self.assertEqual((r["unknown"],r["discarded"]), (1,0))
        self.assertIsNone(r["display_event_hz"])

    def test_mixed_swap_chains(self):
        self.c["events"][1][0]=2
        with self.assertRaises(ValueError):
            self.reduce()

    def test_invalid(self):
        for col in [2,7,8,14]:
            with self.subTest(col=col), self.assertRaises(ValueError):
                self.rows[2][col]+=100
                try:
                    self.reduce()
                finally:
                    self.rows[2][col]-=100
