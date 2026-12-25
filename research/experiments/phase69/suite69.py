"""Sequential build and guarded replay, reusing the verified Phase 68 link matrix."""
import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import sleep

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase68"))
import suite68
import sample69
import offline
import report69
from suite68 import ROOT, sample, replay


def save(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")


def archive():
    old=ROOT/"results/phase68_20261225T123048.414883Z"
    links=json.loads((old/"links.json").read_text())
    runs=[r for case in links["rows"] for r in case["runs"]]
    if not links["complete"] or sum(r["verified"] for r in runs)!=720:
        raise ValueError("Missing verified links")
    partial=json.loads((old/"unqualified.json").read_text())
    return dict(source=old.name,chains=720,status=partial["status"],exit=partial["exit"],
                historical_only={k:{key:v[key] for key in ("WholeFrame","quality")}
                                 for k,v in partial["results"].items() if k in sample.MODES[:5]})


def review_old(app,root):
    """Only for the interrupted Dec 25 run. Never feed these numbers to the selector."""
    modes=sample.MODES[:5]
    rows=report69.timings(app,sample.MODES)
    reduced=report69.reduce_modes(app,modes,rows)
    old=archive()["historical_only"]
    selected={}
    for k,name in enumerate(modes):
        if reduced[name]["WholeFrame"]!=old[name]["WholeFrame"]:
            raise ValueError("Not the December 25 archive")
        for p in range(6):
            for i in range(20):
                tag=10000*p+100*k+i
                selected[tag]=rows[tag]
    save(root/"unqualified_samples.json",selected)
    save(root/"unqualified_review.json",reduced)


def main(offline_only=False,archive_app=None):
    root=ROOT/datetime.now(UTC).strftime("results/phase69_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root,flush=True)
    info=dict(archive=archive(),offline=offline.check(),qualified=False,stage="offline")
    try:
        if archive_app:
            review_old(archive_app,root)
        if offline_only:
            return
        info["stage"]="build68"
        dll=suite68.build_probe()
        app=sample69.prepare.build(instrumenter=sample.instrument,jobs=1)
        shutil.copy2(dll,app)
        shutil.copy2(HERE.parent/"phase68/probe.hlsl",app)
        info["stage"]="qualification68"
        first=root/"qualification68"
        first.mkdir()
        sleep(25)
        replay(first,app)
        control=json.loads((first/"bistro.json").read_text())
        if not control["complete"]:
            raise ValueError("Incomplete Phase 68")
        best=sample.MODES.index(control["best_ao"])
        info["stage"]="build69"
        subprocess.run(["cmake","--build",dll.parents[1],"--config","Release","--parallel","1",
                        "--target","encoder69"],check=True)
        app=sample69.prepare.build(instrumenter=lambda:sample69.instrument(best),jobs=1)
        shutil.copy2(dll.with_name("encoder69.dll"),app)
        shutil.copy2(HERE/"encoder.hlsl",app)
        info["stage"]="qualification69"
        sleep(25)
        replay(root,app,lambda path:report69.summarize(path,best),timeout=300)
        result=json.loads((root/"bistro.json").read_text())
        info.update(qualified=result["hybrid_screen_pass"],stage="complete")
    except subprocess.CalledProcessError as exc:
        info["failure"]=dict(tool=Path(exc.cmd[0]).name,returncode=exc.returncode)
        raise
    finally:
        save(root/"status.json",info)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("--archive-app",type=Path,help="Optional retained December 25 Build directory")
    args=parser.parse_args()
    main(args.offline,args.archive_app)
