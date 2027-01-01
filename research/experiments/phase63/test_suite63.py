import gzip
import json
import unittest
from unittest.mock import patch
import numpy as np

import launch
import bench63


class RuntimeTests(unittest.TestCase):
    def test_levels_and_sizes(self):
        for size in launch.SIZES:
            out=launch.nb.output_size(size,(2560,1440))
            self.assertLessEqual(out[0],1920)
            self.assertLessEqual(out[1],1080)
            for i,level in enumerate(launch.LEVELS):
                self.assertEqual(launch.configuration(size,out,"S",level)[4],i)
            if size!=(1280,720):
                with self.assertRaises(ValueError):
                    launch.configuration(size,out,"A","play")
        with self.assertRaises(ValueError):
            launch.configuration((1280,720),(1920,1080),"S","monitor",0)

    def test_models(self):
        for mode in "ACDH":
            graph=launch.graph(mode)
            self.assertEqual(list(graph.output().shape),[1,9,360,640] if mode=="H" else [1,4,90,160])
        self.assertEqual(launch.paths("S")[1],b"")

    def test_silent_abi(self):
        class Fake:
            def state63(self,v): return 0
            def start63(self,h,p,c,shader,path,trace,summary):
                self.args=c[4],trace
            def stop63(self): self.closed=True
        for i,level in enumerate(("play","monitor")):
            dll=Fake()
            with patch.object(launch.np,"zeros",side_effect=AssertionError("trace allocated")):
                data=launch.session(dll,1,2,(1280,720),(1920,1080),"S",level)
            self.assertTrue(dll.closed)
            self.assertEqual(dll.args,(i,None))
            self.assertNotIn("rows",data)
            if i==0:
                self.assertEqual(data,{})

    def test_variable_rates_and_pairs(self):
        first,second,a,b=bench63.schedule()
        self.assertEqual(first,second[::-1])
        self.assertEqual(a,b[::-1])
        self.assertEqual(set(x[2] for x in a),{0,1,2,3})
        self.assertEqual(set(x[3] for x in a),{1,2})

    def test_captured_evidence(self):
        root=launch.ROOT/"results/phase63_20261221T102708.986150Z"
        with gzip.open(root/"raw.json.gz") as f:
            data=json.load(f)
        blocks=data["cases"][0]["blocks"]
        self.assertEqual(data["status"],"stopped")
        for b in blocks:
            if "metrics" not in b:
                continue
            m=bench63.analyze(b)
            if b["level"] in ("play","monitor"):
                self.assertNotIn("rows",b)
                self.assertNotIn("unique",m)
            elif b["level"]=="async":
                self.assertEqual(b["lost"],0)
                self.assertEqual(m["duplicates"],0)
                self.assertTrue(all(r[3]==0 for r in b["rows"] if r[8]>=3))
        bad=next(b for b in blocks if b["level"]=="async")
        bad["rows"].reverse()
        with self.assertRaises(ValueError):
            bench63.analyze(bad)


if __name__=="__main__":
    unittest.main()
