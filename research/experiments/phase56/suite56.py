"""Phase 56 offscreen replay. The native DLL owns pixel resources and device work."""
import ctypes as ct
from datetime import datetime, UTC
from importlib import import_module
import json
from pathlib import Path
import sys
from time import process_time, sleep

import cv2
import numpy as np
import overlap56
from common56 import ROOT, MODEL, Row, build, check, distribution, ov, watchdog

live = import_module("08_live_upscaling")
PERIOD = 1000/60
MODES = "ABCDEFG"
SLOTS = {"D": (1,), "E": (1, 2), "G": (0,)}
# Fixed camera, thin edges, scrolling, fast foreground, hard cut, new view.
SEQUENCE = [(0, 0), (3, 0), (2, 0), (2, 1), (2, 2), (2, 3),
            (4, 0), (4, 1), (4, 2), (4, 3), (1, 0), (3, 0)]
STAMP = ct.c_double


class Host:
    def __init__(self):
        self.image = np.empty((720, 1280, 4), np.uint8)
        self.b = live.Detail(np.empty((360, 640, 3), np.uint8))
        core = ov.Core()
        model = core.read_model(MODEL)
        model.reshape({0: [1, 1, 360, 640]})
        self.req, self.devices, self.compile_ms = live.image.setup_request(core, model, "NPU", self.b)

    def process(self, dll, row):
        check(dll.host56(0, self.image.ctypes.data, row))
        cv2.cvtColor(self.image, cv2.COLOR_RGBA2BGR, dst=self.b.image)
        self.b.preprocess()
        row[5] = dll.clock56()
        self.req.infer()
        row[7] = row[8] = dll.clock56()
        row[9] = 1
        self.b.postprocess()
        cv2.cvtColor(self.b.pixels, cv2.COLOR_BGR2RGBA, dst=self.image)
        check(dll.host56(1, self.image.ctypes.data, row))


def scores(ref, image, previous):
    a, b = [cv2.cvtColor(x, cv2.COLOR_RGBA2GRAY).astype(np.float32) for x in (ref, image)]
    delta = b-a

    def avg(x):
        return cv2.resize(x, (240, 135), interpolation=cv2.INTER_AREA)

    x, y = avg(a), avg(b)
    score = ((2*x*y+6.5025)*(2*(avg(a*b)-x*y)+58.5225) /
             ((x*x+y*y+6.5025)*(avg(a*a)+avg(b*b)-x*x-y*y+58.5225)))
    mse = float(np.mean(delta*delta))
    return dict(ssim=float(score.mean()), psnr_db=float(10*np.log10(65025/mse)) if mse else None,
                temporal_mae=float(np.mean(abs(previous-delta))) if previous is not None else None), delta


def metrics(rows):
    start, render, extract, wait, gpu_end, submit, returned, callback, compose, used, detail, scale, wait2, end = np.array(rows).T
    admitted = submit > 0
    applied = used == 1
    if (np.any(admitted & (callback < submit)) or np.any(applied & ~admitted)
            or np.any(np.diff(end) <= 0) or np.any(end < start)):
        raise ValueError("Invalid terminal timestamp or frame order")
    fields = dict(gpu=render+extract+detail+scale, render=render, extract_or_download=extract[admitted],
                  detail_or_upload=detail[applied], resolve=scale, gpu_fence=wait+wait2,
                  npu=(callback-submit)[admitted], npu_submit=(returned-submit)[returned>0],
                  input_handoff=(submit-gpu_end)[admitted], ready_to_compose=(compose-callback)[applied],
                  output_host=(end-compose-wait2)[applied], software=end-start, pacing=np.diff(end))
    return {k: distribution(v) if len(v) else None for k,v in fields.items()}


def synchronous(dll, host, mode, frame, row):
    idx = SLOTS.get(mode, (-1,))[frame % len(SLOTS.get(mode, (-1,)))]
    scene, pos = SEQUENCE[frame % len(SEQUENCE)]
    m = MODES.index(mode)
    check(dll.produce56(m, frame, scene, pos, idx, STAMP(1e30), row))
    if mode == "C":
        host.process(dll, row)
    else:
        check(dll.compose56(m, frame, idx, STAMP(0), row))
        if idx >= 0:
            row[8] = row[7]  # Blocking validation has no presentation hold.


def verify(dll, host, folder, record, authorize):
    results = record["quality"] = []
    history = {}
    source = np.empty_like(host.image)
    enhanced = np.empty_like(source)
    y = np.empty((720,1280), np.float32)
    for mode in MODES:
        authorize()
        synchronous(dll, host, mode, 0, Row())
    for f, (scene, pos) in enumerate(SEQUENCE):
        images = {}
        for mode in "ABFCGDE":
            authorize()
            row = Row()
            synchronous(dll, host, mode, f, row)
            frame = np.empty((1080,1920,4), np.uint8)
            extra = [source.ctypes.data, enhanced.ctypes.data, y.ctypes.data] if mode=="G" else [None]*3
            check(dll.snapshot56(MODES.index(mode), frame.ctypes.data, *extra))
            images[mode] = frame
            if mode == "A":
                if frame[:,:,0].max() == 0:
                    raise ValueError("Empty render")
                continue
            quality, history[mode] = scores(images["A"], frame, history.get(mode))
            entry = dict(frame=f, scene=scene, method=mode, blocking_ms=row[13]-row[0], **quality)
            if mode == "G":
                live.image.validate_luma(y)
                expected = live.detail_reference(cv2.cvtColor(source, cv2.COLOR_RGBA2BGR), y)
                diff = cv2.absdiff(expected, cv2.cvtColor(enhanced, cv2.COLOR_RGBA2BGR))
                entry.update(color_max=int(diff.max()), color_mae=float(diff.mean()),
                             host_max=int(cv2.norm(images["C"], frame, cv2.NORM_INF)))
                if diff.max()>1 or diff.mean()>.02 or entry["host_max"]>2:
                    raise ValueError(f"Color mismatch {entry}")
            if mode in "DE":
                entry["changed"] = int(np.any(images["G"]!=frame,axis=2).sum())
                if entry["changed"]:
                    raise ValueError(f"Shared visibility failure {entry}")
            results.append(entry)
        if f in (3, 8):
            for mode in "ABDCF":
                if not cv2.imwrite(str(folder/f"{f}_{mode}.png"), cv2.cvtColor(images[mode],cv2.COLOR_RGBA2BGR),
                                   [cv2.IMWRITE_PNG_COMPRESSION, 6]):
                    raise OSError("Image save failed")
    if not any(q.get("host_max") is not None for q in results):
        raise ValueError("No host verification")


def replay(dll, host, mode, authorize, count):
    m = MODES.index(mode)
    pool = SLOTS.get(mode, ())
    pending = {}
    rows = [Row() for _ in range(count)]
    starts = np.empty(count)
    finishes = np.empty(count)
    pauses = np.zeros(count)
    overlaps = 0
    skipped = 0
    cpu = process_time()
    origin = dll.clock56()

    def reap(drain=False):
        for index, frame in list(pending.items()):
            check(dll.reap56(index, frame, drain, rows[frame]))
            if rows[frame][7]:
                del pending[index]

    for f, row in enumerate(rows):
        authorize()
        due = origin+f*PERIOD
        # Drop missed source opportunities and re-anchor without a catch-up burst.
        if dll.clock56() >= due+PERIOD:
            missed = int((dll.clock56()-due)//PERIOD)
            skipped += missed
            origin += missed*PERIOD
            due += missed*PERIOD
        sleep(max(0, (due-dll.clock56())/1000))
        reap()
        slot = next((i for i in pool if i not in pending), -1)
        cutoff = due+PERIOD
        starts[f] = dll.clock56()
        if cutoff-starts[f] < PERIOD/2:
            slot = -1
        scene, pos = SEQUENCE[f % len(SEQUENCE)]
        check(dll.produce56(m, f, scene, pos, slot, STAMP(cutoff), row))
        if mode == "C":
            host.process(dll, row)
        else:
            if pool:
                if row[5] and any(not rows[j][7] for j in pending.values()):
                    overlaps += 1
                # A fixed output tick, never a mandatory wait for inference.
                pause = dll.clock56()
                sleep(max(0,(cutoff-pause)/1000))
                pauses[f] = dll.clock56()-pause
            check(dll.compose56(m, f, slot, STAMP(cutoff), row))
            if row[5] and not row[7]:
                pending[slot] = f
        finishes[f] = dll.clock56()
    end = dll.clock56()
    cpu_ms = 1000*(process_time()-cpu)
    reap(True)
    used = sum(int(r[9]) for r in rows)
    submitted = sum(r[5]>0 for r in rows)
    elapsed = max(end-starts[0], (count+skipped)*PERIOD)
    return dict(mode=mode, frames=count, inferred=submitted, applied=used, expired=submitted-used,
                no_admission=count-submitted if pool else None, skipped_ticks=skipped,
                overlap_candidates=overlaps, elapsed_ms=elapsed, useful_neural_s=1000*used/elapsed,
                fallback_pct=100*(count-used)/count if pool else None,
                cpu_frame_ms=distribution(finishes-starts-pauses-np.array([r[3]+r[12] for r in rows])),
                process_cpu_ms=cpu_ms, working_set=dll.memory56(), ms=metrics([list(r) for r in rows]),
                applied_ids=[i for i,r in enumerate(rows) if r[9]])

def main():
    now = datetime.now(UTC)
    folder = ROOT/f"results/phase56_{now:%Y%m%dT%H%M%S.%fZ}"
    folder.mkdir()
    print(folder.name, flush=True)
    report = dict(utc=now.isoformat(), python=sys.version.split()[0], openvino=ov.__version__,
                  stats=["mean","p50","p95","p99"], status="build", energy_per_useful_frame=None,
                  sequence=SEQUENCE, period_ms=PERIOD, cases=[])
    dll = None

    def save():
        (folder/"report.json").write_text(json.dumps(report, indent=1, allow_nan=False)+"\n")

    try:
        dll, report["sha256"] = build()
        for stage in ("verify", "forward", "reverse", "overlap"):
            if report["cases"]:
                sleep(25)
            case = dict(stage=stage, blocks=[])
            report["cases"].append(case)
            report["status"] = "gate"
            print(stage, flush=True)
            with watchdog(dll, case) as authorize:
                report["status"] = stage
                if stage=="verify":
                    ms = STAMP()
                    check(dll.init56(bytes(str(MODEL),"utf8"),ct.byref(ms)))
                    report.update(compile_ms=ms.value, device=dll.device56().decode(), gpu_luid_match=True)
                    authorize()
                    host = Host()
                    report.update(host_devices=host.devices,host_compile_ms=host.compile_ms)
                    verify(dll, host, folder, report, authorize)
                elif stage == "overlap":
                    overlap56.compare(dll, case, authorize, SEQUENCE, metrics)
                else:
                    for mode in (MODES if stage=="forward" else MODES[::-1]):
                        replay(dll,host,mode,authorize,3)
                        block = replay(dll,host,mode,authorize,36)
                        case["blocks"].append(block)
                        print(mode, block["applied"], flush=True)
            case["complete"] = True
            save()
        report["status"] = "completed"
        return 0
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=report["status"],status="stopped",error=str(exc) or type(exc).__name__)
        print(report["error"],file=sys.stderr)
        return 1
    finally:
        if dll:
            dll.close56()
        save()


if __name__=="__main__":
    sys.exit(main())
