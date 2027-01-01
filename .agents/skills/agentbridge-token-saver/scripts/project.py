"""Read trusted local benchmark reports. Embedded by Rust, uses Python 3.11+."""
import json
import math
from pathlib import Path
import sys
import tomllib


def lookup(data, path):
    for key in path.split("."):
        data = data[key]
    return data


def number(data, path):
    data = lookup(data, path)
    if type(data) not in (float, int) or not math.isfinite(data):
        raise ValueError(f"Expected a finite number at {path}")
    return data


def load_report(path, profiles):
    with path.open(encoding="utf-8-sig") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ValueError("Expected a report object")
    for name, profile in profiles.items():
        if profile["marker"] not in data:
            continue
        if data.get("status", "completed") != "completed":
            raise ValueError(f"Incomplete report {path}")
        values = {k: number(data, v) for k, v in profile["fields"].items()}
        if not values:
            raise ValueError("Empty metric profile")
        conditions = {k: lookup(data, k) for k in profile.get("match", [])}
        return name, values, conditions
    raise ValueError(f"No matching profile for {path.name}")


def run(args):
    if not args or args[0] not in ("analyze", "compare"):
        raise ValueError("Use project analyze [FILE] or project compare [BEFORE AFTER]")
    count = 1 if args[0] == "analyze" else 2
    with open("agentbridge.toml", "rb") as config:
        cfg = tomllib.load(config)
    if cfg["version"] != 1:
        raise ValueError("Unsupported agentbridge.toml version")
    base = Path.cwd().resolve()
    root = (base / cfg["results"]).resolve(strict=True)
    root.relative_to(base)
    if not root.is_dir() or root == base:
        raise ValueError("Use a results subdirectory")
    if len(args) > 1:
        paths = [Path(p).resolve(strict=True) for p in args[1:]]
    else:
        candidates = set()
        for pattern in cfg["patterns"]:
            if ".." in Path(pattern).parts or Path(pattern).is_absolute():
                raise ValueError("Unsafe pattern")
            for item in root.glob(pattern):
                path = item.resolve(strict=True)
                path.relative_to(root)
                if path.is_file():
                    candidates.add(path)
        # Timestamped parent folders may contain untimestamped metrics.json.
        paths = sorted(candidates, key=lambda p: (p.stat().st_mtime_ns, str(p)))[-count:]
        print("Selection by local modification time. Verify the displayed paths.")
    if len(paths) != count or len(set(paths)) != count:
        raise ValueError(f"Need {count} distinct report(s)")
    reports = []
    for path in paths:
        path.relative_to(root)
        if path.suffix.lower() != ".json" or not path.is_file():
            raise ValueError("Expected a JSON report under results")
        print(path.relative_to(base))
        reports.append(load_report(path, cfg["profiles"]))
        name, values, _ = reports[-1]
        print(name, json.dumps(values, allow_nan=False))
    if count == 2:
        name, before, conditions = reports[0]
        other, after, current = reports[1]
        if name != other or conditions != current or any(v is None for v in conditions.values()):
            raise ValueError("Different profiles or missing/mismatched conditions. Select matched runs.")
        delta = {k: after[k] - before[k] for k in before}
        print("Second minus first", json.dumps(delta, allow_nan=False))
        print("Check workload, hardware, duration and units in both originals.")


if __name__ == "__main__":
    try:
        run(sys.argv[1:])
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RuntimeError) as error:
        sys.exit(f"Project report error: {error}")
