"""Same originating source-return cohort, independent of PresentMon joins."""
import statistics
from analysis73 import stats


def flip_endpoint(b,hz):
    a,z = b["bounds"]
    src = {i:r for i,r in enumerate(b["source"],1) if a<=r[3]<z}
    if not src or hz<=0:
        raise ValueError("Empty cohort or invalid clock")
    if "preview_flips" in b:
        calls = [(f,r[2],r[6]) for f,r in zip(b["preview_flips"],b["rows"],strict=True) if r[8]==1]
    else:
        calls = [([r[5],r[6],r[7],r[8],r[13],r[9]],i,r[2])
                 for i,r in enumerate(b["source"],1)]
    by_id = {}
    events = {}
    for f,marker,entry in calls:
        ident,status,last,refresh,sync,tick=f
        if not ident or ident in by_id:
            raise ValueError("Invalid swap ID")
        by_id[ident]=(marker,entry)
        if status or not last or not refresh or not sync or not tick or last not in by_id:
            continue
        if last in events:
            continue
        events[last]=(refresh,sync,tick*1000/hz)
    scales = [(t-p)/(s-q) for (_,q,p),(_,s,t) in zip(list(events.values()),list(events.values())[1:]) if s>q and t>p]
    period=statistics.median(scales) if scales else None
    ids={}
    bad=0
    for ident,(refresh,sync,t) in events.items():
        marker,entry=by_id[ident]
        if marker not in src or marker in ids:
            continue
        if refresh!=sync:
            bad+=1
            continue
        if t<entry or (ids and t<=next(reversed(ids.values()))):
            bad+=1
            continue
        ids[marker]=t
    times=list(ids.values())
    gaps=[y-x for x,y in zip(times,times[1:])]
    return dict(n=len(ids),samples=len(events),invalid=bad,period=period,
                distinct_s=len(ids)*1000/(z-a),coverage=len(ids)/len(src),
                age=stats(t-src[i][0] for i,t in ids.items()),unobserved=len(src)-len(ids),
                intervals=stats(gaps),jitter=statistics.pstdev(gaps) if len(gaps)>1 else None)


def transition_metrics(block):
    a,z=block["bounds"]
    rows=[(r,i-r[11]) for i,r in enumerate(block["source"],1) if a<=r[1]<z]
    output={}
    for index,name in enumerate(("light","heavy","recovery"),1):
        part=[(r,n) for r,n in rows if r[14]==index]
        if not part:
            raise ValueError("Missing workload segment")
        first=part[0][0][1]
        # Time to the first four consecutive returns at <=1 outstanding.
        stable=next((part[i+3][0][3]-first for i in range(len(part)-3)
                     if all(n<=1 for _,n in part[i:i+4])),None)
        output[name]=dict(frames=len(part),peak_outstanding=max(n for r,n in part),
            outstanding=stats(n for r,n in part),four_shallow_ms=stable,
            cap_changes=sum(x[0][15]!=y[0][15] for x,y in zip(part,part[1:])),
            cap_hz=stats(r[15]/1000 for r,n in part if r[15]),
            first_55_ms=next((r[1]-first for r,n in part if r[15]>=55000),None),
            gpu_ms=stats(r[4] for r,n in part if r[4]>=0))
    return output
