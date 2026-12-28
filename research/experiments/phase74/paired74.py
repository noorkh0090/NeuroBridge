"""Paired host and GPU metrics. No extrapolation of missing ETW events."""
import statistics


def compare(blocks):
    result = {}
    if len(blocks) != 12:
        raise ValueError("Need six matched rounds")
    for i in range(6):
        rows = blocks[2*i:2*i+2]
        if [r["mode"] for r in rows] != ["sharp","ring"][::(-1)**i]:
            raise ValueError("Unmatched order")
        for b in rows:
            m = b["metrics"]
            if (b["round"] != i or not b["observer"] or b["queue"] or not m or
                    not m["exact_replay"] or m["unknown"] or m["marker_loss"] or not m["unique"]):
                raise ValueError("Unqualified pair")
    for key in ("source_fps","unique_per_s","unused","superseded","busy","prewait_to_end",
                "period","gpu","entry_callback","callback_dequeue","copy_boundary","retire_cpu",
                "preview_present","sharp_gpu","output_copy_gpu","copy_gpu"):
        for field in (("mean","p50","p95","p99") if isinstance(blocks[0]["metrics"][key],dict) else ("",)):
            values = [b["metrics"][key] for b in blocks]
            if any(v is None for v in values):
                continue
            a,b = [[v[field] if field else v for row,v in zip(blocks,values) if row["mode"]==mode]
                   for mode in ("sharp","ring")]
            delta = [y-x for x,y in zip(a,b)]
            result[key+"_"+field if field else key] = dict(
                control=statistics.mean(a), ring=statistics.mean(b),
                control_range=[min(a),max(a)], ring_range=[min(b),max(b)],
                delta=delta, alternating_means=[statistics.mean(delta[i:i+2]) for i in (0,2,4)])
    return result
