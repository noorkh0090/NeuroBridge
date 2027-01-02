"""Bounded replay only. Reuse 80C's watchdog, telemetry and presentation observer."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase80c"))
import suite80c as host
from upstream80c import ROOT, REV

ARMS=("intact","split","pack","signal","shadow","hybrid","gpu","fixed","fullrate","coarse","half","mixed")
STAGES={"screen":ARMS[:4], "reverse":ARMS[:4][::-1],
        "probe":("shadow",), "compare":("intact","gpu","hybrid","fixed"),
        "paired":("fixed","hybrid","gpu","intact"), "life":("hybrid",),
        "fusion":("intact","signal","gpu","hybrid"),
        "fusion-ba":("hybrid","gpu","signal","intact"),
        "visible":("intact","hybrid","gpu"),
        "rates":("intact","fullrate","coarse","half"),
        "rates-ba":("half","coarse","fullrate","intact")}


def cases(stage):
    if stage == "stock":
        for i,w in enumerate((1280,1920,1600,1536)):
            yield dict(next(host.cases("confirm")), stage=stage, index=i, width=w,
                       mode=0 if w==1920 else 2, arm="original", valar=REV)
    elif stage=="fit":
        for i,(w,arm) in enumerate(((1920,"intact"),(1280,"pack"))):
            yield dict(next(host.cases("confirm")),stage=stage,index=i,width=w,
                       mode=0 if w==1920 else 2,arm=arm,valar=REV,tail=128,count=32)
    else:
        for i,arm in enumerate(STAGES[stage]):
            replay="visible" if stage=="visible" else "confirm"
            rate={"fullrate":1,"half":4,"coarse":5}.get(arm,0)
            yield dict(next(host.cases(replay)),stage=stage,index=i,width=1280,
                       mode=2,arm=arm,valar=REV,tail=128,
                       rate=rate, fused=bool(rate) or ((stage.startswith("fusion") or stage=="visible") and arm!="intact"),
                       life=int(stage=="life"), count=64 if stage in ("probe","life") else 192)


def campaign(stage, experiments=None):
    runtime={}
    if stage=="stock":
        host.build()
    else:
        import build80d
        runtime=build80d.build()
    if stage=="build":
        return
    prefix="phase80e_" if experiments is not None else "phase80d_"
    session=ROOT/"build"/(prefix+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ"))
    session.mkdir()
    print(session.name,flush=True)
    owner=host.Owner()
    for c in (cases(stage) if experiments is None else experiments):
        folder=session/str(c["index"])
        folder.mkdir()
        try:
            time.sleep(25)
            with host.base.monitor72.monitor(owner,c) as check:
                d=c["display"]
                if not d or d["primary_wh"]!=[1920,1080] or d["refresh_hz"]!=60:
                    raise RuntimeError("Requires a 1080p60 desktop")
                if runtime:
                    runtime["extra"]["NB_ADAPT"]=str(int(c.get("adaptive",False)))
                    runtime["extra"]["NB_TARGET"]=str(c.get("target",0))
                    runtime["extra"]["NB_RATE"]=str(c.get("rate",0))
                    runtime["extra"]["NB_FUSE"]=str(int(c.get("fused", False)))
                    runtime["extra"]["NB_ARM"]=str(ARMS.index(c["arm"]))
                    runtime["extra"]["NB_CAL"]=str(int(stage=="fit"))
                host.run(folder,c,check,owner,**runtime)
            c["complete"]=True
            print(stage,c["arm"],c["width"],c["coverage"],len(c["events"]),flush=True)
        except BaseException as exc:
            c["error"]=repr(exc)
            raise
        finally:
            (folder/"raw.json").write_text(json.dumps(c,allow_nan=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["stock","build","fit",*STAGES])
    campaign(parser.parse_args().stage)
