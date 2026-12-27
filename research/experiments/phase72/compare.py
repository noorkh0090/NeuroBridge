"""Descriptive matched contrasts only. Never pool across background conditions."""
import json
from statistics import mean


def contrast(a,b):
    # Positive means slower with b. Pair by round, never subtract nested scopes.
    pairs=[y["p95"]-x["p95"] for x,y in zip(a["rounds"],b["rounds"],strict=True)]
    if len(pairs)!=6:
        raise ValueError("Need three complete pairs")
    return dict(mean_ms=b["WholeFrame"]["mean"]-a["WholeFrame"]["mean"],
                p95_ms=b["WholeFrame"]["p95"]-a["WholeFrame"]["p95"],
                round_p95_ms=pairs,variance_ms2=b["variance_ms2"]-a["variance_ms2"])


def summary(case):
    samples=[s["values"] for s in case["samples"]]
    fields=["system_cpu_utilization_percent","renderer_working_set_bytes","available_ram_bytes",
            "gpu_clock_mhz","hwinfo_package_watts","package_power_watts","thermal_zone_max_celsius"]
    def summarize(xs):
        valid=[x for x in xs if x is not None]
        return dict(n=len(valid),mean=mean(valid),peak=max(valid)) if valid else None
    keys={k for s in samples for k in s["busiest_instance_percent"]}
    return {**{f:summarize([s.get(f) for s in samples]) for f in fields},
            **{f:summarize([s["busiest_instance_percent"].get(f) for s in samples]) for f in sorted(keys)}}


def describe(path,mode):
    case=json.loads((path/mode/"bistro.json").read_text())
    if not case["complete"]:
        raise ValueError("Cannot compare incomplete arm")
    arms=case["results"]
    ref="low_raw" if mode=="async_depth" else "native"
    rows={}
    for name,r in arms.items():
        request=r.get("request",r.get("costs",{}).get("request_ms"))
        rows[name]=dict(frame=r["WholeFrame"],variance_ms2=r["variance_ms2"],vs_control=contrast(arms[ref],r),
                        request_mean_ms=request["mean"] if request else None,
                        deadline_hits=r.get("deadline_hits"),eligible=r["quality"]["eligible"])
    return dict(control=ref,session=summary(case),display=case["display"],arms=rows)


def condition(profile,case):
    # Evidence for the declaration, never proof of stream count or identity.
    activity=case["session"].get("gpu_videodecode")
    if not activity or not activity["n"]:
        return "decode_unavailable"
    if profile=="isolated":
        return "decode_observed" if activity["peak"]>0 else "quiet_samples"
    return "decode_observed" if activity["peak"]>0 else "no_decode_observed"


def compare_profiles(isolated,background):
    if (isolated["profile"],background["profile"])!=("isolated","background"):
        raise ValueError("Wrong profiles")
    result={}
    for mode,b in background["comparisons"].items():
        a=isolated["comparisons"].get(mode)
        if (not a or not b["display"] or a["display"]!=b["display"]
                or condition("isolated",a)!="quiet_samples" or condition("background",b)!="decode_observed"
                or not isolated["builds"].get(mode)
                or isolated["builds"][mode]!=background["builds"][mode]):
            continue
        changes=result[mode]={}
        for name,right in b["arms"].items():
            left=a["arms"][name]
            def diff(key):
                return right[key]-left[key] if right[key] is not None and left[key] is not None else None
            changes[name]=dict(frame_ms={k:right["frame"][k]-left["frame"][k] for k in ("mean","p50","p95","p99")},
                 relative_p95_ms=right["vs_control"]["p95_ms"]-left["vs_control"]["p95_ms"],
                 variance_ms2=right["variance_ms2"]-left["variance_ms2"],
                 request_mean_ms=diff("request_mean_ms"),
                 hits={k:v-left["deadline_hits"][k] for k,v in (right["deadline_hits"] or {}).items()})
    return result


def match(out,record):
    # The follow-up can be recorded separately without overwriting an earlier session.
    changes={}
    for path in sorted(out.parent.glob("phase72_*/session.json"),reverse=True):
        if path.parent>=out:
            continue
        baseline=json.loads(path.read_text())
        if baseline["profile"]!="isolated" or baseline["stage"]!="complete" or baseline["offline"]:
            continue
        for mode,delta in compare_profiles(baseline,record).items():
            changes.setdefault(mode,dict(isolated=path.parent.name,delta=delta))
        if changes.keys()==record["comparisons"].keys():
            break
    return changes
