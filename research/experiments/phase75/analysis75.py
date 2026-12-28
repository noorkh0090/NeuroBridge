"""Same-ID QPC and PresentMon comparisons. Missing events stay unknown."""
import numpy as np
from analysis73 import join, stats


def observed(block,hz):
    a,z = block["bounds"]
    source = {i:s for i,s in enumerate(block["source"],1) if a<=s[3]<z}
    submits = {i:r for i,r in enumerate(block["rows"]) if r[8]==1}
    measured = {i:r for i,r in submits.items() if a<=r[7]<z}
    if not source or not measured:
        raise ValueError("Empty frame interval")
    cohort = {i:r for i,r in submits.items() if r[2] in source}
    accepted = [i for i,r in enumerate(block["rows"]) if a<=r[1]<z and r[8] in (1,2)]
    waits = block["capacity_ms"]
    extra = block["detail"]
    if len(waits)!=len(block["rows"]) or (block["mode"]!="pass" and not block["detail"][0][5]):
        raise ValueError("Missing trace or failed replay")
    out = dict(capacity=stats(waits[i] for i in accepted),accepted=len(accepted),
               submission_jitter_ms=float(np.std(np.diff([r[7] for r in measured.values()])))
               if len(measured)>1 else None,display=None)
    if not block["observer"]:
        return out
    src, preview = block["events"]
    sm = join({i:s[2:4] for i,s in source.items()},src,hz)
    pm = join({i:r[6:8] for i,r in submits.items()},preview,hz)
    matched = {i:pm[i] for i in measured if i in pm}
    positive = {i:e[1]*1000/hz+e[5] for i,e in pm.items() if e[5] is not None and e[5]>0}
    ids = {measured[i][2] for i in measured if i in positive}
    times = [positive[i] for i in measured if i in positive]
    cohort_ids = {cohort[i][2] for i in cohort if i in positive}
    intervals = np.diff(times)
    # Count events by their own clock too. Require all host calls that could
    # feed this window back to session start to have a matched record.
    prior = {i for i,r in submits.items() if r[6]<z}
    window = {submits[i][2] for i,t in positive.items() if a<=t<z}
    if any(t<0 for t in intervals):
        raise ValueError("Reversed preview display order")
    full = len(matched)==len(measured)
    d = out["display"] = dict(source_matches=len(sm),matched=len(matched),full=full,
        chains=[len(set(e[0] for e in stream)) for stream in (src,preview)],
        unordered=[sum(x[1]>=y[1] for x,y in zip(stream,stream[1:])) for stream in (src,preview)],
        event_window_per_s=1000*len(window)/(z-a) if prior<=pm.keys() else None,
        missing=len(measured)-len(matched), positive=len(times), distinct=len(ids),
        no_positive=len(matched)-len(times), positive_fraction=len(times)/len(measured) if full else None,
        distinct_per_s=1000*len(ids)/(z-a) if full else None,
        useful_fraction=len(cohort_ids)/len(source) if full and cohort.keys()<=pm.keys() else None,
        display_age=stats(t-block["source"][int(measured[i][2])-1][0]
                          for i,t in positive.items() if i in measured),
        display_interval=stats(intervals),
        jitter_ms=float(np.std(intervals)) if len(intervals) else None)
    # Same submission cohort. Include costs of busy submissions in the numerator.
    work = [x[j] for r,x in zip(block["rows"],extra,strict=True)
            if r[8] in (1,2) and a<=r[7]<z for j in (6,7,8,9)]
    d["event_window_observed_ids"] = len(window)
    d["unmatched_prior_calls"] = len(prior-pm.keys())
    d["unmatched_calls"] = []
    for i,r in measured.items():
        if i in matched:
            continue
        inside = [e for e in preview if r[6]<=e[1]*1000/hz<=r[7]]
        offsets = [e[1]*1000/hz+e[6]-r[7] for e in inside if e[6] is not None]
        d["unmatched_calls"].append(dict(marker=r[2],bracketed=len(inside),return_errors_ms=offsets))
    d["gpu_intervals_ms_per_positive_id"] = sum(work)/len(ids) if full and ids and min(work)>=0 else None
    def end(e,k):
        return e[1]*1000/hz+e[k]
    links = [(source[r[2]],sm[r[2]],r) for r in cohort.values() if r[2] in sm]
    d["return_to_render"] = stats(end(e,4)-s[3] for s,e,r in links if e[4] is not None and e[4]>=0)
    d["render_to_callback"] = stats(r[0]-end(e,4) for s,e,r in links if e[4] is not None and e[4]>=0)
    d["source_display_to_callback"] = stats(r[0]-end(e,5) for s,e,r in links if e[5] is not None and e[5]>0)
    return out
