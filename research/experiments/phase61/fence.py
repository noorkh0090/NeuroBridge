"""Recheck Phase 60's J/M pair with random launch offsets."""
from datetime import UTC, datetime
from pathlib import Path
import random
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase60"))
import suite60 as base
import compare60


def directory():
    root=base.ROOT/f"results/phase61_{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name,flush=True)
    return root


def run(root):
    base.run(root,[(60,False),(60,True)],"JMMJJM","fence",random.Random(610))
    compare60.summarize(root,"fence")


if __name__=="__main__":
    run(directory())
