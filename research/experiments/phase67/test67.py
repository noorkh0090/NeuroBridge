"""Offline checks, including negative controls for row pitch and temporal identity."""
import tempfile
import unittest
import json
import gzip
import suite67
import numpy as np
from reduce67 import check_map, select, RED, BLUE, analyze


class Validation(unittest.TestCase):
    def test_failed_exit_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=suite67.Path(tmp)
            (root/"guard.json").write_text('{"complete":false,"exit":3221225477}')
            with self.assertRaisesRegex(ValueError,"exit"):
                analyze(root,root)

    def test_archived_rounds(self):
        for stamp,name in [("175419","bistro"),("175855","sponza"),("180039","oracle"),
                           ("180528","advanced"),("180906","light")]:
            root=next(suite67.ROOT.glob(f"results/phase67_20261222T{stamp}.*/{name}"))
            self.assertTrue(json.loads((root/"guard.json").read_text())["complete"])
            rows=json.loads((root/"summary.json").read_text())
            b=name in ("bistro","advanced")
            f=root/("gpu66.txt.gz" if b else "trace67.txt.gz")
            trace={int(s.split()[0]):float(s.split()[-1]) for s in
                   gzip.decompress(f.read_bytes()).decode().splitlines() if " WholeFrame " in s}
            for j,row in enumerate(rows.values()):
                samples=[]
                for p in range(6):
                    block=p*len(rows)+(len(rows)-1-j if p%2 else j)
                    samples.extend([trace[p*10000+j*100+t] for t in range(20)] if b else
                                   [trace[32*block+t] for t in range(8,32)])
                self.assertAlmostEqual(np.mean(samples),row["gpu_ms"]["mean"])
                self.assertEqual(np.percentile(samples,95,method="inverted_cdf"),row["gpu_ms"]["p95"])
            if name=="advanced":
                for native,combined in zip(rows["native"]["primitives_vs_ps"],rows["combined"]["primitives_vs_ps"]):
                    self.assertEqual(native[0],combined[0])
                    self.assertGreater(native[2],combined[2])

    def test_tile_priority_and_boundaries(self):
        a=np.zeros((1080,1920,3),np.uint8)
        b=a.copy()
        b[7,7,1]=5
        b[8,8,0]=4
        r=select(a,[(1,a),(5,b)])
        self.assertEqual(r[0,0],1)
        self.assertEqual(r[1,1],5)
        self.assertFalse(r[:,240:].any())

    def test_map_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=suite67.Path(tmp)
            maps=np.zeros((32,135,256),np.uint8)
            maps[16,:,:240]=5
            maps[:,:,240:]=255
            maps.tofile(root/"oracle.bin")
            data=np.array([62,256,240,135],"<u4").tobytes()+maps[16].tobytes()[:-16]
            for k in (4,10,11):
                (root/f"q{k}_16.map").write_bytes(data)
            self.assertEqual(check_map(root,4,16),{"5":32400})
            self.assertEqual(check_map(root,10,16),{"5":32400})
            with self.assertRaises(ValueError):
                check_map(root,11,16)

    def test_packed_white(self):
        self.assertEqual(RED[15<<6],255)
        self.assertEqual(BLUE[15<<5],255)
        self.assertEqual(RED[0],0)


if __name__=="__main__":
    unittest.main()
