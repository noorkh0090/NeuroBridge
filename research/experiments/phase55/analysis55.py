"""Derive paired results only from completed cases. All times are milliseconds."""
from statistics import mean


def analyze(report):
    summary = {}
    for case in report["cases"]:
        if not case.get("complete"):
            continue
        blocks = case["blocks"]
        if case["test"] == "render":
            if [b["concurrent"] for b in blocks] != [False, True, True, False, False, True]:
                raise ValueError("Incomplete renderer comparison")
            render = {}
            for flag, key in ((False, "alone"), (True, "joint")):
                group = [b for b in blocks if b["concurrent"] == flag]
                if flag and not all(b["npu_completed"] > 0 for b in group):
                    raise ValueError("No confirmed overlap")
                render[key] = {metric: mean(b[metric][0] for b in group)
                               for metric in ("gpu_ms", "wall_ms", "pacing_ms")}
                render[key]["npu_completed"] = sum(b["npu_completed"] for b in group)
            summary["render"] = render
            continue
        comparisons = summary[case["test"]] = {}
        for path, depth in (("GN", 1), ("NG", 1), ("GNG", 1), ("GNG", 2), ("GNG", 3)):
            group = [b for b in blocks if b["path"] == path and b["depth"] == depth]
            if ([b["shared"] for b in group] != [False, True, True, False] or
                    len({b["completed"] for b in group}) != 1 or
                    not all(b["completed"] and b["negative_checks"] for b in group)):
                raise ValueError("Missing matched observations")
            entry = comparisons[f"{path}{depth}"] = {}
            for shared, key in ((False, "staged"), (True, "shared")):
                pair = [b for b in group if b["shared"] == shared]
                entry[key] = dict(mean_ms=round(mean(b["ms"]["chain"][0] for b in pair), 5),
                                  verified_per_s=round(sum(b["completed"] for b in pair)*1000 /
                                                       sum(b["elapsed_ms"] for b in pair), 2))
            entry["paired_savings_ms"] = [
                round(group[a]["ms"]["chain"][0]-group[b]["ms"]["chain"][0], 5)
                for a,b in ((0,1), (3,2))]
    return summary
