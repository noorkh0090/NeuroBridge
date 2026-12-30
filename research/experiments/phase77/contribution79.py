"""Summarize bounded monitor traces after GPU/NPU retirement."""
from analysis73 import join, stats

# frame, callback, dependency queued, inference submit, inference callback,
# preview deadline, Present entry, return, success, neural, dependency to submit
def summarize(result):
    rows=result["attempts"]
    if len(rows)>=2048 or any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
        raise ValueError("Incomplete or unordered preview trace")
    start=result["start_ms"]
    duration=result["requested_s"]
    rows=[r for r in rows if start<=r[6]<start+duration*1000]
    neural=result["mode"] in "ACDH" and len(result["mode"])==1
    for r in rows:
        if not 0<r[1]<=r[6]<=r[7] or (r[9] and
                (not neural or not r[1]<=r[3]<=r[4]<=r[6] or (r[5] and r[4]>r[5]))):
            raise ValueError("Unexpected neural signature or timing")
    submitted={r[0]:r for r in rows if r[8]}
    events=join({k:r[6:8] for k,r in submitted.items()},result["preview_events"],result["qpc_hz"])
    shown={k:e[1]*1000/result["qpc_hz"]+e[5] for k,e in events.items() if e[5] and e[5]>0}
    times=sorted(shown.values())
    used=sum(int(r[9]) for r in submitted.values())
    calls=sum(r[3]>0 for r in rows)
    matched=sum(int(submitted[k][9]) for k in shown)
    return dict(attempts=len(rows),submitted=len(submitted),matched=len(events),
                positive=len(shown) if events else None,
                positive_per_s=len(shown)/duration if events else None,
                neural_positive=matched if events and neural else None,
                neural_fraction=matched/len(shown) if shown and neural else None,
                neural_submitted=used,sharp_fallback=len(submitted)-used if neural else None,
                requests=calls,unused_requests=calls-used,
                deadline_misses=sum(bool(r[5] and not r[9]) for r in rows),
                request_ms=stats(r[4]-r[3] for r in rows if r[3] and r[4]),
                pack_to_submit_ms=stats(r[10] for r in rows if r[2] and r[3]),
                callback_to_present_ms=stats(r[7]-r[1] for r in submitted.values()),
                callback_to_display_event_ms=stats(t-submitted[k][1] for k,t in shown.items()),
                interval_ms=stats(b-a for a,b in zip(times,times[1:])))
