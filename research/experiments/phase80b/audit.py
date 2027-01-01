"""Audit existing D3D11 joins. Optional single unchanged D3D11 light case."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from analysis80b import join, np, stats


def audit(path):
    c = json.loads(path.read_text())
    if not c.get("complete") or not c.get("events"):
        return None
    times = np.loadtxt(path.parent/"timing.txt")
    spans = {i: r[1:3] for i,r in enumerate(times)}
    events = c["events"]
    hz = c["qpc_hz"]
    hits = join(spans,events,hz)
    # Count events already in the QPC bracket, even if strict API duration failed.
    bracketed = {i for i,(a,b) in spans.items() if any(a<=e[1]*1000/hz<=b for e in events)}
    eligible = set(range(12,132))
    shown = [i for i,e in hits.items() if i in eligible and e[5] and e[5]>0]
    last = max(bracketed, default=11)
    return dict(session=path.parents[1].name, width=c["width"], stage=c["stage"],
                received=len(events), joined=len(eligible & hits.keys()),
                missing_tail=max(0,131-last), missing_inside=sorted(eligible.difference(bracketed) & set(range(last))),
                rejected=sorted(eligible.intersection(bracketed).difference(hits)),
                chains=len({e[0] for e in events}), batches=c.get("batches"),
                first_read_joined=len(eligible & join(spans,events[:c["batches"][0]],hz).keys())
                                  if "batches" in c else None,
                host_record_ms=stats(times[i,1]-times[i,0] for i in shown),
                host_present_ms=stats(times[i,2]-times[i,1] for i in shown),
                render_present_ms=stats(hits[i][4] for i in shown if hits[i][4] is not None),
                after_render_ms=stats(hits[i][5]-hits[i][4] for i in shown if hits[i][4] is not None),
                begin_to_positive_ms=stats(hits[i][1]*1000/hz+hits[i][5]-times[i,0] for i in shown))


def diagnose(tearing=False):
    import run
    from present import Observer

    class Drain(Observer):
        def read(self,pid):
            rows = super().read(pid)
            c["batches"] = [len(rows)]
            for _ in range(30):
                time.sleep(.1)
                check()
                more = super().read(pid)
                rows.extend(more)
                c["batches"].append(len(more))
            return rows

    exe = run.build()
    owner = run.Owner()
    name = datetime.now(timezone.utc).strftime("phase80b_audit_%Y%m%dT%H%M%S.%fZ")
    path = run.base.ROOT/"build"/name/"1920"
    path.mkdir(parents=True)
    c = dict(stage="flip" if tearing else "late_read", diagnose_tearing=tearing,
             width=1920,light=1,sync=0,qpc_hz=run.base.FREQ.value,complete=False)
    try:
        time.sleep(25)
        with run.base.monitor72.monitor(owner,c) as check:
            d = c["display"]
            if not d or d["primary_wh"]!=[1920,1080] or d["refresh_hz"]!=60:
                raise RuntimeError("Expected 1080p60 desktop")
            run.trial(exe,path,owner,c,check,Drain)
            if not c.get("events"):
                raise RuntimeError(c.get("observer_error","No observer events"))
        c["complete"] = True
    finally:
        (path/"raw.json").write_text(json.dumps(c,allow_nan=False))
    report(path.parent)


def report(folder):
    files = [*sorted(folder.parent.glob("phase80a_*/*/raw.json")),folder/"1920/raw.json"]
    records = [v for f in files if (v:=audit(f))]
    output = folder.parents[1]/"results"/folder.name
    output.mkdir()
    (output/"audit.json").write_text(json.dumps(records,indent=2,allow_nan=False)+"\n")
    print(output.name,records[-1]["batches"], records[-1]["joined"])
