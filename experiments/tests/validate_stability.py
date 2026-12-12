"""Controlled progressive validation. Stop at the first failure or thermal hold."""
import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import sys
from time import sleep

from validate_external_window import live


def cooled(directory: Path) -> bool:
    """Wait at idle for headroom before the independent native start gates."""
    samples = []
    with live.Guard({}, require_cpu=True) as guard:
        guard.prime()
        try:
            for _ in range(180):
                row = guard.read()
                samples.append(dict(qpc_ns=live.perf_counter_ns(), **row))
                guard.check()
                if row["safety_max_c"] >= 85:
                    raise RuntimeError("Thermal warning during cooldown. Stop qualification.")
                if (len(samples) >= 3 and all(s["safety_max_c"] <= 72 for s in samples[-3:])
                        and row["hwinfo_poll_unix_s"] > samples[-3]["hwinfo_poll_unix_s"]):
                    return True
                sleep(1)
            return False
        finally:
            (directory / "cooldown.json").write_text(json.dumps(samples, indent=2) + "\n")


def run(build: Path, root: Path, completed=(), pacing=False, practical=None) -> int:
    directory = root / datetime.now(UTC).strftime("stability_%Y%m%dT%H%M%S.%fZ")
    directory.mkdir(parents=True)
    command = [sys.executable, str(Path(__file__).with_name("validate_external_window.py")),
               "--capture", str(build / "native_window_capture.exe"),
               "--presenter", str(build / "native_window_present.exe")]
    if not __debug__:
        raise RuntimeError("Validation requires enabled assertions.")
    widths = {720: (640,), 1080: (960,), None: (640, 960)}
    for seconds in (10, 30, 60):
        for width in widths[practical]:
            cases = ((2, 30), (2, 45), (2, 0)) if pacing else ((1, 0), (2, 0))
            if practical:
                cases = ((1, 30), (2, 30), (1, 45), (2, 45))
            for depth, cap in cases:
                if (seconds, width, depth) in completed:
                    continue
                case = directory / (f"{seconds}s_{width}_q{depth}" + (f"_cap{cap}" if pacing or practical else ""))
                case.mkdir()
                try:
                    ready = cooled(case)
                except (RuntimeError, OSError) as error:
                    record = dict(utc=datetime.now(UTC).isoformat(), status="thermal_stop", error=str(error),
                                  stage="cooldown", workload_started=False, exit_code=4)
                    (case / "attempt.json").write_text(json.dumps(record, indent=2) + "\n")
                    print(f"Stopped at {case}: {error}")
                    return 4
                if not ready:
                    print(f"Still above cooldown target at {case}.")
                    return 3
                started = datetime.now(UTC).isoformat()
                code = subprocess.call(command + ["sustained", "--output-dir", str(case),
                                                  "--duration", str(seconds), "--width", str(width),
                                                  "--depth", str(depth), "--processing-cap", str(cap)]
                                       + (["--borderless"] if practical else []))
                record = dict(started_utc=started, requested_seconds=seconds, queue_depth=depth,
                              input_wh=[width, width * 9 // 16], exit_code=code,
                              source="controlled external fixture", target_fps=60, processing_cap=cap)
                if not code:
                    metrics, = case.glob("external_window_*/metrics.json")
                    data = json.loads(metrics.read_text())
                    record.update(working_set_delta_bytes=data["python_resource_usage"]["working_set_delta_bytes"],
                                  queue_first_ms=data["queue_first_ms"], queue_last_ms=data["queue_last_ms"],
                                  stale=data["drop_breakdown"]["expired"],
                                  present_expired=data["presentation"]["drop_breakdown"]["expired"])
                (case / "attempt.json").write_text(json.dumps(record, indent=2) + "\n")
                if code:
                    print(f"Stopped at {case} with exit code {code}.")
                    return code
                sleep(25)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("build/Release"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/continuous"))
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument("--pacing", action="store_true", help="Compare caps at depth two.")
    suite.add_argument("--practical", type=int, choices=(720, 1080), help="Qualify one borderless output height.")
    args = parser.parse_args()
    sys.exit(run(args.build, args.output_dir, pacing=args.pacing, practical=args.practical))
