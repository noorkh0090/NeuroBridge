"""Guarded, bounded replay of the isolated Intel Bistro sample."""
from datetime import datetime, UTC
import json
import os
import subprocess
import sys
from time import monotonic
from prepare import build, ROOT, HERE

sys.path.insert(0,str(HERE.parent/"phase55"))
from suite55 import watchdog


class Child:
    process = None

    def cancel55(self):
        p = self.process
        if p is not None and p.poll() is None:
            p.terminate()


def run(app):
    root = ROOT / datetime.now(UTC).strftime("results/phase66_%Y%m%dT%H%M%S.%fZ")
    root.mkdir()
    print(root, flush=True)
    case = {"status":"preflight"}
    names = ["host66.txt","gpu66.txt"]
    child = Child()
    try:
        with watchdog(child,case) as check:
            case["status"]="Bistro"
            check()
            p = child.process = subprocess.Popen([app/"VRS-DoF.exe"],cwd=app,
                                                 env=dict(os.environ,NB66="1"))
            end = monotonic()+100
            try:
                while p.poll() is None:
                    check()
                    if monotonic()>end:
                        raise TimeoutError("Bistro exceeded 100 s")
                    try:
                        p.wait(.1)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                child.cancel55()
                p.wait(5)
                case["exit"]=p.returncode
            if p.returncode or "Present failed" in (app/"log.txt").read_text(errors="replace") or not (
                    app/"host66.txt").read_text().strip().endswith("done"):
                raise RuntimeError("Incomplete Bistro replay")
        case["status"]="completed"
    except (Exception,KeyboardInterrupt) as err:
        case.update(error=str(err) or type(err).__name__)
        raise
    finally:
        (root/"guard.json").write_text(json.dumps(case)+"\n")
        for name in names:
            if (app/name).exists():
                (root/name).write_bytes((app/name).read_bytes())
    from report import summarize
    sys.path.insert(0,str(HERE.parent/"phase65"))
    summary = summarize(root,app)
    (root/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-only", action="store_true")
    args=parser.parse_args()
    app=build()
    if not args.build_only:
        run(app)
