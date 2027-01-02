"""Export only passive sensor fields, leaving raw ETW and local paths private."""
import json
from pathlib import Path
import sys


def observations(folder):
    fields=("acpi_zone_c","safety_valid","core_average_c","cpu_package_c",
            "throttle_reasons","passive_limit_percent","thermal_throttling",
            "critical_temperature","thermal_state","telemetry_error")
    for file in sorted(folder.glob("*/raw.json")):
        c=json.loads(file.read_text())
        if not c.get("complete"):
            raise ValueError("Only completed sessions can be aggregated here")
        def extract(sample):
            return {k:sample.get(k) for k in fields}
        yield dict(index=c["index"],stage=c["stage"],arm=c["arm"],width=c["width"],
                   budget_revision=c.get("controller_version") if c["target"] else None,
                   coverage=c["coverage"],baseline=extract(c["passive"][0]),
                   session=[dict(offset_s=round(s["offset_seconds"],3),**extract(s["values"]))
                            for s in c["samples"]],after=extract(c["post"]))


if __name__=="__main__":
    dest,*sessions=map(Path,sys.argv[1:])
    data={p.name:list(observations(p)) for p in sessions}
    if not data or not all(data.values()):
        raise ValueError("Missing session")
    with dest.open("x") as f:
        json.dump(data,f,allow_nan=False,separators=(",",":"))
        f.write("\n")
