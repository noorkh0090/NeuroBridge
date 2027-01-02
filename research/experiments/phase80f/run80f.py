"""Focused confirmation in reverse order using the existing VALAR runner."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"phase80e"))
import bench80e as e


def cases(stage):
    if stage=="confirm":
        sequence=[(1280,"coarse"),(1280,"fullrate"),(1600,"coarse"),(1600,"fullrate"),
                  (1920,"mixed"),(1920,"fullrate"),(1920,"intact")]
        for i,(w,arm) in enumerate(sequence):
            yield dict(next(e.trials(arm,w,60)),index=i,stage=stage)
    elif stage=="budget":
        for i,target in enumerate((30,45,60)):
            yield dict(next(e.trials("control",1920,target)),index=i,stage=stage)
    elif stage=="refresh":
        yield dict(next(e.trials("control",1920,60)),stage=stage,sync=1)
    elif stage=="queues":
        for i,(w,arm) in enumerate(((1920,"mixed"),(1600,"coarse"))):
            for j,(sync,limit) in enumerate(((0,0),(0,1),(1,0),(1,1))):
                yield dict(next(e.trials(arm,w,60)),index=i*4+j,stage=stage,sync=sync,limit=limit)
    else:
        raise ValueError("Unknown stage")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("confirm","budget","queues","refresh"))
    args=parser.parse_args()
    e.prior.campaign(args.stage,cases(args.stage))
