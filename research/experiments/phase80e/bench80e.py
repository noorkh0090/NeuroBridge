"""Opt-in VALAR trials. Never pace the source to simulate GPU load."""
import argparse
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase80d"))
import bench80d as prior

RATES={"intact":0,"fullrate":1,"half":4,"coarse":5,"mixed":6}
WIDTHS=(1280,1536,1600,1920)
STAGES={
    "screen":("intact","fullrate","mixed","coarse","half"),
    "short":("intact","fullrate","mixed","coarse"),
    "native":("intact",),
    "pair":("half","coarse","mixed","fullrate","intact"),
    "display":("coarse",)*4,
    "control":("mixed",),
    "light":("intact",),
    "easu":("mixed",),
    **{arm:(arm,) for arm in RATES},
}


def trials(stage,width,target):
    if width not in WIDTHS or target not in (30,45,60):
        raise ValueError("Unsupported scene or target")
    if stage=="native" and width!=1920:
        raise ValueError("Native requires width 1920")
    if stage=="easu" and width==1920:
        raise ValueError("EASU requires a reduced scene")
    for i,arm in enumerate(STAGES[stage]):
        c=next(prior.cases("rates"))
        flag=stage=="display"
        c.update(stage=stage,index=i,width=width,arm=arm,adaptive=True,controller_version=2,
                 rate=RATES[arm],fused=arm!="intact",target=target if stage=="control" else 0,
                 level=0 if stage=="light" else 2,shadow=2048 if stage=="light" else 4096,
                 mode=0 if width==1920 else 3 if stage=="easu" else 2,
                 sync=int(flag and i in (2,3)),limit=int(flag and i in (1,3)),
                 count=96 if stage in ("short","light") else 192)
        yield c


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["build",*STAGES])
    parser.add_argument("width",type=int,choices=WIDTHS,nargs="?",default=1280)
    parser.add_argument("fps",type=int,choices=[30,45,60],nargs="?",default=60)
    args=parser.parse_args()
    prior.campaign(args.stage,trials(args.stage,args.width,args.fps))
