"""Summarize complete arms and AB/BA deltas without imputing missing display events."""
from statistics import mean


def per_block(row):
    m = row["metrics"]
    ev = m.get("display")
    full = ev and ev["full"]
    values = {k:m[k] for k in ("source_fps","unique_per_s","unused","superseded","busy",
                               "accepted","submission_jitter_ms")}
    for k in ("gpu","capacity","copy_boundary","retire_cpu","preview_present","marker_gpu",
              "copy_gpu","sharp_gpu","output_copy_gpu","callback_dequeue","return_callback",
              "prewait_to_end","period"):
        if m.get(k):
            values[k] = m[k]["mean"]
    for k,v in row["resources"].items():
        if v:
            values[k] = v["mean"]
    if full:
        for k in ("distinct_per_s","event_window_per_s","positive_fraction","useful_fraction","jitter_ms",
                  "gpu_intervals_ms_per_positive_id","no_positive"):
            values[k] = ev[k]
        if ev["display_age"]:
            for k in ("mean","p50","p95","p99"):
                values["age_"+k] = ev["display_age"][k]
        if ev["display_interval"]:
            values["interval_p95"] = ev["display_interval"]["p95"]
        if ev["source_matches"]==m["source"]:
            for k in ("return_to_render","render_to_callback","source_display_to_callback"):
                if ev[k]:
                    values[k] = ev[k]["mean"]
    return values


def aggregate(blocks):
    arms = {}
    for row in blocks:
        if not row["metrics"] or "capacity" not in row["metrics"]:
            continue
        key = row["arm"] if row["observer"] else row["arm"]+"_off"
        rounds = arms.setdefault(key,{})
        if row["round"] in rounds:
            # Observer crossover uses two arms in each group, never two identical ones.
            raise ValueError("Duplicate arm")
        rounds[row["round"]] = per_block(row)
    summary = {}
    for arm,rounds in arms.items():
        summary[arm] = {}
        for key in sorted(set().union(*rounds.values())):
            v = [r.get(key) for r in rounds.values() if r.get(key) is not None]
            if v:
                summary[arm][key] = dict(n=len(v),mean=mean(v),low=min(v),high=max(v))
    return summary


def paired(blocks):
    result = {}
    for row in blocks:
        key = row["arm"]
        if key not in result:
            result[key] = {}
        result[key][row["round"]] = per_block(row)
    control = result.get("B",result.get("C",result.get("D")))
    pairs = {}
    for arm,other in result.items():
        if other is control:
            continue
        table = pairs[arm] = {}
        for metric in sorted(set().union(*control.values())):
            deltas = []
            for i in (0,2,4):
                vals = [(control[j].get(metric),other[j].get(metric)) for j in (i,i+1)]
                deltas.append(mean(b-a for a,b in vals) if all(a is not None and b is not None for a,b in vals)
                              else None)
            table[metric] = deltas
    return pairs
