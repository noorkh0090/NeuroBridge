"""One independent owned process at a time. Reuse the 80A safety supervisor."""
import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"phase80a"))
from run import Owner, base, PRESETS
from present import Observer, FIELDS


class Display(Observer):
    fields = dict(FIELDS, DROPPED_FRAMES="B")


def build():
    path = base.native_tools.configure(HERE, base.ROOT/"build/research80b",
                                      Path(base.launch.ov.__file__).parent/"cmake")
    subprocess.run(["cmake", "--build", path, "--config", "Release", "--parallel", "1"], check=True)
    exe = path/"Release/render80b.exe"
    subprocess.run([exe, HERE.parent], check=True)
    return exe


def plan(stage):
    sizes = [1600, 1920, 1280, 1536]
    if stage in ("sync", "confirm"):
        sizes.reverse()
    if stage == "queue":
        sizes = [1920, 1536, 1536, 1920]
    if stage == "sync1":
        sizes = [1920, 1536]
    if stage == "paired":
        sizes = [1536, 1920, 1920, 1536]
    if stage == "probe":
        sizes = [1536, 1536]
    for i, w in enumerate(sizes):
        yield dict(sequence=i, width=w, preset=PRESETS[w], stage=stage,
                   light=int(stage=="light"), sync=int(stage in ("sync","sync1","paired")),
                   latency=int(stage=="sync1" or (stage in ("queue","paired") and i<2)), warm=36,
                   observer=stage!="probe" or i==1,
                   tail=0 if stage=="probe" and i==1 else 60,
                   frames=180 if stage in ("confirm","queue","paired") else 90,
                   qpc_hz=base.FREQ.value, complete=False)


def trial(exe, folder, owner, case, check):
    args = [exe, HERE.parent, folder]+[str(case[k]) for k in
            ("width","light","sync","latency","frames","tail")]
    check()
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as p:
        owner.process = p
        timeout = threading.Timer(30, p.kill)
        timeout.start()
        try:
            def send(code):
                check()
                p.stdin.write(code)
                p.stdin.flush()

            send("G")
            line = p.stdout.readline().split()
            if len(line)!=2 or line[0]!="ready":
                raise RuntimeError("Renderer initialization failed")
            case["present_flags"] = int(line[1])
            with (Display() if case["observer"] else nullcontext()) as pm:
                if pm:
                    pm.track(p.pid)
                case["events"] = []
                case["polls"] = []
                def consume():
                    check()
                    batch = pm.read(p.pid) if pm else []
                    case["events"].extend(batch)
                    case["polls"].append([time.perf_counter_ns(),len(batch)])
                    if len(case["events"])>1024:
                        raise RuntimeError("Unbounded event stream")
                # Establish tracking before the first draw and consume while the
                # swap chain is alive. Never stall an individual measured frame.
                time.sleep(.3)
                send("R")
                finished = []
                reader = threading.Thread(target=lambda: finished.append(p.stdout.readline()))
                reader.start()
                try:
                    while reader.is_alive():
                        reader.join(.1)
                        if case["tail"]:
                            consume()
                        else:
                            check()
                    memory, cpu = finished[0].split()
                    case.update(working_set_bytes=int(memory), renderer_cpu_ms=float(cpu))
                    if not case["tail"]:
                        # Recreate 80A's single read, then test for late arrivals.
                        time.sleep(1.6)
                        consume()
                        case["first_read"] = len(case["events"])
                    for _ in range(32):
                        time.sleep(.1)
                        consume()
                        if case["tail"] and (not pm or len(case["events"]) >= case["warm"]+case["frames"]+10):
                            break
                finally:
                    if reader.is_alive():
                        p.kill()
                        reader.join()
            send("Q")
            case["raster"] = [list(map(int,p.stdout.readline().split())) for _ in range(4)]
            if p.wait(timeout=5) or any(len(r)!=2 for r in case["raster"]):
                raise RuntimeError("Raster replay failed")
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


def campaign(stage):
    if stage in ("audit", "flip"):
        from audit import diagnose
        return diagnose(stage == "flip")
    exe = build()
    if stage=="build":
        return
    root = base.ROOT/"build"/datetime.now(timezone.utc).strftime("phase80b_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root.name, flush=True)
    try:
        collect(exe, root, stage)
    finally:
        if any(root.glob("*/raw.json")):
            from analysis80b import report
            report(root)


def collect(exe, root, stage):
    owner = Owner()
    for c in plan(stage):
        folder = root/str(c["sequence"])
        folder.mkdir()
        try:
            time.sleep(25)
            with base.monitor72.monitor(owner,c) as check:
                display = c["display"]
                if not display or display["primary_wh"]!=[1920,1080] or display["refresh_hz"]!=60:
                    raise RuntimeError("Expected 1080p60 desktop")
                trial(exe,folder,owner,c,check)
            c["complete"] = True
            print(stage,c["width"],c["coverage"],len(c["events"]),c["raster"][0],flush=True)
        except BaseException as exc:
            c["error"] = repr(exc)
            raise
        finally:
            (folder/"raw.json").write_text(json.dumps(c,allow_nan=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["build","screen","light","sync","sync1","paired",
                                         "queue","confirm","probe","audit","flip"])
    campaign(parser.parse_args().stage)
