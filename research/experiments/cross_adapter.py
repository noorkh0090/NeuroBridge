"""Guarded native cross-adapter comparison. Default mode never opens a device."""
import argparse
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
from time import sleep

from tensor_ownership import ROOT, gate, live, ov


def run_native(exe, mode, record, check):
    env = os.environ.copy()
    env["PATH"] = str(Path(ov.__file__).parent / "libs") + os.pathsep + env["PATH"]
    # Only the parent handles Ctrl+C. EOF stops the child at its next boundary.
    with subprocess.Popen([str(exe.resolve()), "--heap-" + mode], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                          env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) as child:
        try:
            for line in child.stdout:
                if line.strip() == "ready":
                    if mode == "self-test":
                        raise RuntimeError("Unexpected hardware admission")
                    check()
                    child.stdin.write("go\n")
                    child.stdin.flush()
                else:
                    record["native"] = json.loads(line)
        finally:
            child.stdin.close()
            # Do not terminate a process inside synchronous inference.
            child.stdout.read()
            record["exit_code"] = child.wait()
    native = record.get("native", {})
    expected = {"self-test": "software", "staged": "A0", "shared": "A1"}[mode]
    if (record["exit_code"] or native.get("status") != "passed" or native.get("mode") != expected
            or native.get("verified_device_patterns") != (0 if mode == "self-test" else 8)):
        raise RuntimeError(native.get("error", "Native result missing or incomplete"))


def compare(exe, cases):
    for mode in ("staged", "shared"):
        if cases:
            sleep(25)
        case = dict(mode=mode, passive=[], launched=False)
        cases.append(case)
        with live.Guard({}, sample_cpu=True) as guard:
            gate(guard, case["passive"])

            def authorize():
                guard.check()
                if monitor.error:
                    raise RuntimeError("Thermal sampler failed") from monitor.error

            try:
                with guard.capture() as monitor:
                    monitor.begin(live.perf_counter_ns(), 2**63 - 1)
                    authorize()
                    case["launched"] = True
                    run_native(exe, mode, case, authorize)
                    authorize()
                case["postflight"] = guard.read()
                authorize()
            finally:
                case["failure_sample"] = guard.failure_sample
                case["samples"] = list(monitor.samples)
            case["thermal_screen"] = guard.screen(case["samples"])
            if case["thermal_screen"] == "affected":
                raise RuntimeError("Thermal headroom lost. Exclude this trial and stop.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path, default=ROOT / "build/heap/Release/native_interop_probe.exe")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--hardware", action="store_true", help="Require fresh passive gates before A0 and A1")
    group.add_argument("--blocked-by", type=Path, help="Reference an existing failed gate without polling")
    args = parser.parse_args()
    now = datetime.now(UTC)
    path = ROOT / f"results/native_runtime/cross_adapter_{now:%Y%m%dT%H%M%S.%fZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = dict(utc=now.isoformat(), software={}, cases=[], physical_zero_copy="unverified",
                  hardware="not requested", decision="retain staged control")
    try:
        run_native(args.exe, "self-test", report["software"], None)
        if args.blocked_by:
            prior = json.loads(args.blocked_by.read_text(encoding="utf8"))
            if prior["status"] != "passive_stop":
                raise ValueError("Expected a prior passive stop")
            report.update(hardware="blocked", prior_gate=args.blocked_by.name, reason=prior["error"])
        elif args.hardware:
            report["hardware"] = "incomplete"
            compare(args.exe, report["cases"])
            report["hardware"] = "passed"
    except (Exception, KeyboardInterrupt) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with path.open("x", encoding="utf8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
        print(path.name, report["hardware"], report.get("error", ""))
    return int("error" in report)


if __name__ == "__main__":
    raise SystemExit(main())
