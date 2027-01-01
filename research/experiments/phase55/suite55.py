"""Phase 55. Guarded Release suite, no game, capture, model download or training."""
from contextlib import contextmanager
import ctypes as ct
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import perf_counter, perf_counter_ns, process_time, sleep

import numpy as np
import openvino as ov

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = ROOT / "build/research55"
LIB = Path(ov.__file__).parent / "libs"
sys.path.insert(0, str(ROOT / "experiments"))
from thermal_guard import Guard, passive_gate
from analysis55 import analyze

SIZES = {"tensor64": (128, 256), "guide8": (64, 64), "features128": (256, 256),
         "y360": (360, 640), "y720": (720, 1280),
         "rgb720": (720, 3840), "rgb1080": (1080, 5760)}
COUNT = 12
SHADER = HERE.parent / "phase54/scene.hlsl"


def check(reason):
    if reason:
        raise RuntimeError(reason.decode(errors="replace"))


def build():
    subprocess.run(["cmake", "-S", HERE, "-B", BUILD, "-A", "x64",
                    f"-DOpenVINO_DIR={LIB.parent / 'cmake'}"], check=True)
    subprocess.run(["cmake", "--build", BUILD, "--config", "Release"], check=True)
    env = dict(os.environ, PATH=str(LIB)+os.pathsep+os.environ["PATH"])
    subprocess.run([BUILD / "Release/probe_control.exe", "--heap-self-test"], env=env, check=True)
    with os.add_dll_directory(str(LIB)):
        dll = ct.CDLL(str(BUILD / "Release/shared55.dll"))
    for name in ("compile54", "start54", "draw54", "init55", "prepare55", "devices55",
                 "bind55", "batch55"):
        getattr(dll, name).restype = ct.c_char_p
    for name in ("stop54", "cancel55", "clear55", "close55"):
        getattr(dll, name).restype = None
    dll.clock55.restype = ct.c_double
    dll.memory54.restype = ct.c_size_t
    check(dll.compile54(str(SHADER)))
    return dll


@contextmanager
def watchdog(dll, case, luids=None, guard_factory=Guard):
    case["passive"] = []
    done = threading.Event()
    with guard_factory(luids or {}, sample_cpu=True) as guard:
        passive_gate(guard, case["passive"])
        with guard.capture() as monitor:
            monitor.begin(perf_counter_ns(), 2**63-1)

            def authorize():
                guard.check()
                if monitor.error:
                    raise RuntimeError("Telemetry failure") from monitor.error

            def supervise():
                while not done.wait(.02):
                    try:
                        authorize()
                    except Exception:
                        dll.cancel55()
                        return

            worker = threading.Thread(target=supervise)
            worker.start()
            try:
                yield authorize
            finally:
                done.set()
                worker.join()
                case["samples"] = monitor.samples
                case["failure"] = guard.failure_sample
                authorize()
        case["post"] = guard.read()
        guard.check()
        case["coverage"] = guard.screen(case["samples"])


def distribution(x):
    return [round(float(v), 5) for v in (np.mean(x), *np.percentile(
        x, [50, 95, 99], method="inverted_cdf"))]


def batch(dll, n, base):
    data = (ct.c_double*(13*n))()
    elapsed = (ct.c_double*2)()
    check(dll.batch55(n, base, data, ct.byref(elapsed)))
    return np.ctypeslib.as_array(data).reshape(n, 13), elapsed[0], elapsed[1]/1000


def summarize(path, data, elapsed):
    # Times relative to batch release. The wait is a subset of request latency.
    n = len(data)
    metrics = dict(queue=data[:, 0], input_copy=data[:, 1], chain=data[:, 10],
                   validation=data[:, 12], release_to_ready=data[:, 11])
    for i, device in enumerate(path):
        stage = "npu" if device == "N" else "gpu_produce" if i == 0 else "gpu_consume"
        metrics[stage] = data[:, 2+i]
        metrics[stage+"_wait"] = data[:, 5+i]
        if i:
            metrics[path[i-1:i+1]+"_handoff"] = data[:, 7+i]
    deadlines = data[:, 11] > 1000/30
    ends = data[:, 11]
    return dict(ms={k: distribution(v) for k, v in metrics.items()}, completed=n,
                above_33ms_service=int((data[:, 10] > 1000/30).sum()),
                above_33ms_batch=int(deadlines.sum()), elapsed_ms=round(elapsed, 5),
                verified_per_s=round(n*1000/elapsed, 3),
                chain_occupancy=round(float(data[:, 10].sum()/elapsed), 4),
                superseded=int((ends > np.minimum.accumulate(ends[::-1])[::-1]).sum()))


def prepare(dll, case, name):
    rows, cols = SIZES[name]
    case.update(name=name, shape=[1, 1, rows, cols], bytes=rows*cols*2,
                heap_per_link=((rows*cols*2+65535)//65536)*65536)
    times = (ct.c_double*2)()
    check(dll.prepare55(rows, cols, times))
    case["compile_gpu_npu_ms"] = list(times)
    case["execution"] = dll.devices55().decode().split(",")


def compare(dll, case, authorize):
    blocks = case["blocks"] = []
    for path, depth in (("GN", 1), ("NG", 1), ("GNG", 1), ("GNG", 2), ("GNG", 3)):
        for repeat, shared in enumerate((False, True, True, False)):
            authorize()
            block = dict(path=path, depth=depth, shared=shared, order=repeat)
            blocks.append(block)
            started = perf_counter()
            check(dll.bind55(path.encode(), shared, depth))
            block["bind_ms"] = (perf_counter()-started)*1000
            batch(dll, 2*depth, 0)
            block["negative_checks"] = 2*depth
            authorize()
            cpu = process_time()
            wall = perf_counter()
            rows, elapsed, _ = batch(dll, COUNT, 11+COUNT*(repeat//2))
            block["cpu_ms"] = round(1000*(process_time()-cpu), 4)
            block["call_ms"] = round(1000*(perf_counter()-wall), 4)
            block["working_set"] = dll.memory54() or None
            block.update(summarize(path, rows, elapsed))


def rendering(dll, case, authorize):
    """Paired full Phase 54 frames with and without a verified NPU-only stream."""
    check(dll.start54())
    check(dll.bind55(b"N", False, 1))
    batch(dll, 2, 0)
    blocks = case["blocks"] = []
    for concurrent in (False, True, True, False, False, True):
        authorize()
        block = dict(concurrent=concurrent)
        blocks.append(block)
        stamps = (ct.c_double*8)()
        stop = threading.Event()
        active = threading.Event()
        errors = []
        spans = []

        def background():
            try:
                for i in range(512):
                    if stop.is_set():
                        break
                    authorize()
                    data, _, before = batch(dll, 4, 1+4*i)
                    spans.extend((before+(row[11]-row[10])/1000, before+row[11]/1000) for row in data)
                    active.set()
            except BaseException as exc:
                errors.append(exc)
                active.set()

        worker = threading.Thread(target=background)
        if concurrent:
            worker.start()
        try:
            if concurrent and not active.wait(5):
                raise RuntimeError("NPU stream startup timeout")
            rows = []
            for i in range(-10, 100):
                authorize()
                if errors:
                    raise errors[0]
                if i == 0:
                    start = dll.clock55()/1000
                    cpu = process_time()
                check(dll.draw54(0, i % 5, i % 8, None, None, stamps))
                if i >= 0:
                    rows.append(list(stamps))
            finish = dll.clock55()/1000
            block["cpu_ms"] = (process_time()-cpu)*1000
        finally:
            stop.set()
            if concurrent:
                worker.join()
        if errors:
            raise errors[0]
        done = [b for a, b in spans if start <= b < finish]
        if concurrent and not done:
            raise RuntimeError("No in-window NPU completions")
        block.update(gpu_ms=distribution(np.array(rows)[:, 0]), wall_ms=distribution(np.array(rows)[:, 6]),
                     pacing_ms=distribution(np.diff(np.array(rows)[:, 7])),
                     gpu_frames=len(rows), elapsed_ms=(finish-start)*1000, npu_completed=len(done),
                     request_fraction=sum(max(0, min(finish, b)-max(start, a)) for a,b in spans)/(finish-start),
                     working_set=dll.memory54() or None)


def main():
    now = datetime.now(UTC)
    root = ROOT / f"results/phase55_{now:%Y%m%dT%H%M%S.%fZ}"
    root.mkdir()
    print(root.name, flush=True)
    report = dict(utc=now.isoformat(), openvino=ov.__version__, python=sys.version.split()[0],
                  stats=["mean", "p50", "p95", "p99"], energy_per_frame=None,
                  model="static dense FP16 Add(1) per device", status="building", cases=[])
    dll = None

    def save():
        (root / "report.json").write_text(json.dumps(report, allow_nan=False)+"\n", encoding="utf8")

    try:
        dll = build()
        for index, name in enumerate(("tensor64", "render", *list(SIZES)[1:])):
            if index:
                sleep(25)
            case = dict(test=name)
            report["cases"].append(case)
            report["status"] = "preflight"
            print(name, flush=True)
            with watchdog(dll, case) as authorize:
                report["status"] = "setup"
                if index == 0:
                    started = perf_counter()
                    check(dll.init55())
                    report.update(init_ms=(perf_counter()-started)*1000, gpu_luid_match=True)
                prepare(dll, case, "rgb720" if name == "render" else name)
                authorize()
                report["status"] = "measuring"
                if name == "render":
                    rendering(dll, case, authorize)
                else:
                    compare(dll, case, authorize)
                dll.clear55()
            case["complete"] = True
            save()
            print(name, "passed", flush=True)
        report["status"] = "completed"
        (root / "comparison.json").write_text(json.dumps(analyze(report), indent=2)+"\n")
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        report.update(stage=report["status"], status="stopped", error=str(exc) or type(exc).__name__)
        print(report["error"], file=sys.stderr)
        return 1
    finally:
        if dll:
            dll.stop54()
            dll.close55()
        save()


if __name__ == "__main__":
    sys.exit(main())
