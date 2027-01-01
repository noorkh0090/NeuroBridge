"""Guarded Phase 80A fixture. No capture, gameplay sessions or injection."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase73"))
import suite73 as base
from report80 import report
from present import Observer

PRESETS = {1920: "Native", 1600: "Ultra Quality", 1536: "Quality", 1280: "Balanced"}


def schedule(stage):
    screen = [(w, 0, 0) for w in (1600, 1920, 1280, 1536)]
    if stage == "screen":
        return screen
    if stage == "confirm":
        return screen[::-1]
    if stage == "light":
        return [(w, 1, 0) for w in (1280, 1920, 1600)]
    if stage == "sync":
        return [(w, 0, 1) for w in (1920, 1600, 1280)]
    raise ValueError(stage)


def build():
    path = base.native_tools.configure(HERE, base.ROOT / "build/research80a",
                                      Path(base.launch.ov.__file__).parent / "cmake")
    subprocess.run(["cmake", "--build", path, "--config", "Release", "--parallel", "1"], check=True)
    exe = path / "Release/render80.exe"
    subprocess.run([exe, "--check", HERE.parent], check=True)
    return exe


class Owner:
    process = None

    def cancel55(self):
        child = self.process
        if child and child.poll() is None:
            child.terminate()


def trial(exe, folder, owner, case, check, observer_factory=Observer):
    width = case["width"]
    args = [exe, HERE.parent, str(width), str(case["light"]), str(case["sync"]), folder]
    if case.get("diagnose_tearing"):
        args.append("--diagnose-tearing")
    check()
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as p:
        owner.process = p
        timeout = threading.Timer(25, p.kill)
        timeout.start()
        try:
            def allow(code):
                check()
                p.stdin.write(code)
                p.stdin.flush()

            allow("G")
            if p.stdout.readline().strip() != "ready":
                raise RuntimeError("Renderer startup failed")
            with ExitStack() as stack:
                case["events"] = []
                try:
                    pm = stack.enter_context(observer_factory())
                    pm.track(p.pid)
                except (OSError, RuntimeError, ValueError, IndexError) as exc:
                    case["observer_error"] = str(exc)
                    pm = None
                allow("R")
                memory, cpu = p.stdout.readline().split()
                case["working_set_bytes"] = int(memory)
                case["renderer_cpu_ms"] = float(cpu)
                if pm is not None:
                    time.sleep(1.6)
                    check()
                    try:
                        case["events"] = pm.read(p.pid)
                    except RuntimeError as exc:
                        case["observer_error"] = str(exc)
            allow("Q")
            case["invocations"] = [int(p.stdout.readline()) for _ in range(4)]
            if p.wait(timeout=4):
                raise RuntimeError("Renderer failed")
            check()
        finally:
            timeout.cancel()
            if p.poll() is None:
                p.kill()
            p.wait()
            owner.process = None
            case["stderr"] = p.stderr.read()
            if case["stderr"]:
                print(case["stderr"], file=sys.stderr)


def main(stage):
    exe = build()
    if stage == "build":
        return
    root = base.ROOT / "build" / datetime.now(timezone.utc).strftime("phase80a_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root.name, flush=True)
    destination = base.ROOT / "results" / root.name
    destination.mkdir()
    try:
        collect(exe, root, stage)
    finally:
        if any(root.glob("*/raw.json")):
            report(root, destination)


def collect(exe, root, stage):
    owner = Owner()
    for index, (width, light, sync) in enumerate(schedule(stage)):
        folder = root / str(width)
        folder.mkdir()
        case = dict(stage=stage, sequence=index, width=width, light=light, sync=sync, preset=PRESETS[width],
                    qpc_hz=base.FREQ.value, complete=False)
        try:
            time.sleep(25)
            with base.monitor72.monitor(owner, case) as check:
                d = case["display"]
                if not d or d["primary_wh"] != [1920,1080] or d["refresh_hz"] != 60:
                    raise RuntimeError("Requires the matched 1080p60 desktop")
                trial(exe, folder, owner, case, check)
            case["complete"] = True
            print(stage, width, case["coverage"], len(case["events"]), "events", flush=True)
        except BaseException as exc:
            case["error"] = repr(exc)
            raise
        finally:
            (folder / "raw.json").write_text(json.dumps(case, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["build", "screen", "confirm", "light", "sync"])
    main(parser.parse_args().stage)
