"""Guarded focused screens. Only source73 windows created by launcher78."""
import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase78a"))
import launcher78 as fixture
from metrics import compact


def cases(stage):
    if stage in ("profile","screen"):
        return [("D",stage=="screen",False,41952,720)]
    if stage=="gpu900":
        return [("sharp",False,False,30000,900),("sharp",False,True,30000,900)]
    series=[("sharp",False),("D",False),("D",True)]
    if stage=="confirm":
        return [(name,split,True,30000,720) for name,split in series]
    return [(name,split,smooth,30000,720) for smooth in (False,True)
            for name,split in (series[::-1] if smooth else series)]


def trial(stage,host,b,check):
    mode,split,smooth,rate,height=cases(stage)[b["mode"]]
    b.update(mode=mode,size=(height*16//9,height),rate=rate,seconds=4 if stage=="confirm" else 2,
             split=split,smooth=smooth)
    fixture.trial("79b",host,b,check)


def report(path,data):
    compact(path,data)
    print("Trace saved in",path.name,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("profile","screen","matched","gpu900","confirm"))
    stage=parser.parse_args().stage
    fixture.suite78.control.base.campaign(stage,[[(i,True)] for i in range(len(cases(stage)))],
                                          trial,report,"79b")
