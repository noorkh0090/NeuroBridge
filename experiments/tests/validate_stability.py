"""Controlled progressive validation. Stop at the first failure or thermal hold."""
import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import sys
from time import sleep


def run(build: Path, root: Path) -> int:
    directory = root / datetime.now(UTC).strftime("stability_%Y%m%dT%H%M%S.%fZ")
    directory.mkdir(parents=True)
    command = [sys.executable, str(Path(__file__).with_name("validate_external_window.py")),
               "--capture", str(build / "native_window_capture.exe"),
               "--presenter", str(build / "native_window_present.exe")]
    if not __debug__:
        raise RuntimeError("Validation requires enabled assertions.")
    for seconds in (10, 30, 60):
        for width in (640, 960):
            for depth in (1, 2):
                case = directory / f"{seconds}s_{width}_q{depth}"
                case.mkdir()
                started = datetime.now(UTC).isoformat()
                code = subprocess.call(command + ["sustained", "--output-dir", str(case),
                                                  "--duration", str(seconds), "--width", str(width),
                                                  "--depth", str(depth)])
                record = dict(started_utc=started, requested_seconds=seconds, queue_depth=depth,
                              input_wh=[width, width * 9 // 16], exit_code=code,
                              source="controlled external fixture", target_fps=60)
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
                sleep(15)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("build/Release"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/continuous"))
    args = parser.parse_args()
    sys.exit(run(args.build, args.output_dir))
