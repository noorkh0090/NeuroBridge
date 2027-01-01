import gzip
import json
import unittest

import suite73
from analysis73 import analyze, join, paired, summarize

ARCHIVE=suite73.ROOT/"results/phase73_20261227T123918.397710Z/raw.json.gz"


class Tests(unittest.TestCase):
    def test_schedule(self):
        screen=suite73.schedule("screen")
        self.assertTrue(all(mode in ("play","native720") for _,mode,_ in screen[0]))
        rounds=suite73.schedule("confirm")
        groups=list(suite73.groups("confirm"))
        self.assertTrue(all(len(rows)<=6 for _,rows in groups))
        self.assertEqual([row for _,rows in groups for row in rows],[row for rows in rounds for row in rows])
        self.assertEqual(len(rounds),6)
        for a,b in zip(rounds[::2],rounds[1::2]):
            self.assertEqual(a,b[::-1])
            self.assertEqual(len(a),len(set(a)))
            for mode in ("native1080","native720","capture","sharp"):
                self.assertEqual({q for q,m,on in a if on and m==mode},{0,1,3})

    def test_query_join(self):
        spans={1:(10,12),2:(15,16)}
        first=[7,10001,4,0,None,None,1.999]
        second=[7,15001,4,0,2,None,.999]
        self.assertEqual(len(join(spans,[first,second],1000000)),2)
        self.assertEqual(join(spans,[first,first],1000000),{})
        self.assertFalse(join(spans,[first],1000))
        with self.assertRaises(ValueError):
            join(spans,[first,[9]+second[1:]],1000000)

    def test_paired(self):
        blocks=[dict(round=i,mode=m,queue=q,observer=on,metrics=dict(source_fps=q+i+int(on)))
                for i,seq in enumerate(suite73.schedule("confirm")) for q,m,on in seq]
        self.assertEqual(paired(blocks)["sharp_3_to_1"]["source_fps"]["pair_means"],[-2]*3)
        with self.assertRaises(ValueError):
            paired(blocks[:-1])

    def test_partial_screen(self):
        with gzip.open(ARCHIVE,"rt") as stream:
            d=json.load(stream)
        result=summarize(d)
        self.assertNotIn("paired",result)
        self.assertIsNone(result["blocks"][-1]["metrics"])
        self.assertEqual(result["blocks"][9]["metrics"]["unused"],25)
        self.assertEqual(result["blocks"][8]["metrics"]["source_pm"]["matched"],3)
        self.assertIsNone(result["blocks"][2]["metrics"].get("unique"))
        b=d["rounds"][0]["blocks"][8]
        b["rows"][0][2]=100000
        with self.assertRaises(ValueError):
            analyze(b,d["qpc_hz"])

    def test_repeated_and_unknown(self):
        with gzip.open(ARCHIVE,"rt") as stream:
            d=json.load(stream)
        b=d["rounds"][0]["blocks"][6]
        a,z=b["bounds"]
        rows=[r for r in b["rows"] if a<=r[3]<z]
        rows[1][2]=rows[0][2]
        rows[2][2]=0
        out=analyze(b,d["qpc_hz"])
        self.assertEqual((out["repeats"],out["unknown"],out["unique"]),(1,1,35))
