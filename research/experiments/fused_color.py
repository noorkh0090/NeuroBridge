"""Isolated ESPCN reconstruction. No model compilation or device inference."""
import argparse
from datetime import datetime, UTC
from hashlib import sha256
import json
from time import perf_counter_ns, sleep

import cv2
import numpy as np

from color_memory import ROOT, gate, image, live

SIZES = live.FUSED_SIZES
TAIL = live.TAIL
Fused = live.Fused


def costs(w, h):
    n = w*h
    # One read and one write per logical array boundary. LUT table reads excluded.
    rows = {}
    for name, workspace, post in (("control", 152*n, 332*n), ("fused", 88*n, 100*n + 58*TAIL)):
        total = (27+63+20+108)*n + post
        slot = workspace + 3*n
        rows[name] = dict(workspace=workspace, slot=slot, slots_q2=2*slot,
                          post_bytes=post, frame_bytes=total,
                          bytes_s={str(r): r*total for r in (30,45,60)})
    return rows


def fixtures(w, h):
    rng = np.random.default_rng(38)
    frame = np.zeros((h,w,3), np.uint8)
    y = np.zeros((2*h,2*w), np.float32)
    yield "black", frame, y
    frame.fill(255)
    y.fill(1)
    yield "white", frame, y
    frame[:] = ((np.arange(w)[:,None]*8//w >> np.arange(3)) & 1)*255
    y[:] = np.linspace(0, 1, 2*w, dtype=np.float32)
    yield "saturated_bars", frame, y
    frame[:] = np.linspace(0, 255, w, dtype=np.uint8)[None,:,None]
    frame[:,:,2] = frame[:,::-1,0]
    yield "gradient", frame, y
    frame[:] = ((np.arange(h)[:,None]+np.arange(w))%2*255)[:,:,None]
    y[:,::2], y[:,1::2] = 0, 1
    yield "checker_stripes", frame, y
    cv2.putText(frame, "HUD 38", (25,90), cv2.FONT_HERSHEY_SIMPLEX, 2, (0,255,255), 2)
    cv2.rectangle(y, (20,40), (550,200), 0., -1)
    mask = np.zeros(y.shape, np.uint8)
    cv2.putText(mask, "HUD 38", (50,180), cv2.FONT_HERSHEY_SIMPLEX, 4, 255, 3)
    y[mask != 0] = 1
    yield "hud", frame, y
    for i in range(2):
        frame[:] = rng.integers(256, size=frame.shape, dtype=np.uint8)
        rng.random(out=y, dtype=np.float32)
        yield f"random_{i}", frame, y
    half = (np.arange(255, dtype=np.float32)+.5)/255
    y[:] = np.resize(np.stack([np.nextafter(half,0),half,np.nextafter(half,1)]), y.shape)
    yield "rounding", frame, y
    for path in sorted((ROOT/"artifacts/espcn_x2/quality").glob("*_input.png")):
        cv2.resize(image.read_image(path), (w,h), dst=frame, interpolation=cv2.INTER_CUBIC)
        y[:] = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (2*w,2*h))/np.float32(255)
        yield path.stem, frame, y


def digest(a):
    return sha256(a).hexdigest()


def compare(a, b):
    if a.shape != b.shape or a.dtype != b.dtype or a.dtype != np.uint8:
        raise ValueError("Invalid pixel layout")
    diff = cv2.absdiff(a,b)
    return dict(changed_pixels=int(np.count_nonzero(diff.any(axis=2))),
                changed_channels=int(np.count_nonzero(diff)), max_error=int(diff.max()),
                mean_error=float(diff.mean()), shape=list(a.shape), dtype=str(a.dtype),
                reference=digest(a), candidate=digest(b))


def verify(w,h):
    frame = np.empty((h,w,3), np.uint8)
    a,b = image.OptimizedBuffers(frame), Fused(frame)
    arrays = [frame,b.input_tensor.data,b.y,b.bgr_float,b.low_ycc,b.high_chroma,b.pixels]
    if any(np.shares_memory(x,z) for i,x in enumerate(arrays) for z in arrays[:i]):
        raise ValueError("Unexpected alias")
    memory = costs(w,h)
    if sum(x.nbytes for x in arrays) != memory["fused"]["slot"] or (
            a.memory_bytes()["retained_workspace_including_tensors"] != memory["control"]["workspace"]):
        raise ValueError("Workspace accounting mismatch")
    cases = {}
    for name, src, y in fixtures(w,h):
        np.copyto(frame,src)
        for buf in (a,b):
            buf.preprocess()
            buf.output_tensor.data[0,0] = y
        chroma = digest(b.low_chroma)
        live.live_postprocess(a)
        b.postprocess()
        if (not np.array_equal(frame,src) or not np.array_equal(b.y,y) or digest(b.low_chroma)!=chroma
                or not np.array_equal(a.input_tensor.data,b.input_tensor.data)):
            raise ValueError("Input mutation or preprocessing drift")
        cases[name] = compare(a.pixels,b.pixels)
    b.pixels[0,0,0] ^= 1
    if compare(a.pixels,b.pixels)["changed_channels"] != 1:
        raise ValueError("Failed negative control")
    return dict(input_wh=[w,h], memory=memory, distinct_storage=True, inputs_preserved=True,
                negative_detected=True, cases=cases)


def timing(w,h,record):
    record.update(passive=[], samples=[])
    with live.Guard({}, sample_cpu=True) as guard:
        gate(guard, record["passive"])
        frame = np.full((h,w,3), 127, np.uint8)
        a,b = image.OptimizedBuffers(frame), Fused(frame)
        for buf in (a,b):
            buf.preprocess()
            buf.output_tensor.data.fill(.5)
        times = {"control":[], "fused":[]}
        for i in range(10):
            for name in (reversed(times) if i%2 else times):
                row = guard.read()
                record["samples"].append({"values":row})
                guard.check()
                if guard.affected:
                    raise RuntimeError("Thermal headroom lost")
                start = perf_counter_ns()
                if name == "control":
                    live.live_postprocess(a)
                else:
                    b.postprocess()
                if i >= 2:
                    times[name].append((perf_counter_ns()-start)/1e6)
            if not np.array_equal(a.pixels,b.pixels):
                raise ValueError("Timing fixture mismatch")
        record["after"] = guard.read()
        guard.check()
        record["screen"] = guard.screen(record["samples"])
        record["ms"] = {k:live.stats(v) for k,v in times.items()}
        if record["screen"] != "clear":
            raise RuntimeError("Insufficient clear thermal coverage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    now = datetime.now(UTC)
    report = dict(utc=now.isoformat(), opencv=cv2.__version__, numpy=np.__version__,
                  synthetic_luma=True, validation=[verify(*s) for s in SIZES], timings=[])
    report["exact"] = all(not c["changed_pixels"] for v in report["validation"] for c in v["cases"].values())
    if report["exact"] and args.timing:
        try:
            for size in SIZES:
                if report["timings"]:
                    sleep(25)
                record = dict(input_wh=size)
                report["timings"].append(record)
                timing(*size,record)
        except (RuntimeError,OSError,ValueError) as error:
            report["stop"] = str(error)
    path = ROOT / f"results/native_runtime/fused_{now:%Y%m%dT%H%M%S.%fZ}.json"
    with path.open("x") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
    print(path.name, report["exact"], report.get("stop"))
    raise SystemExit(0 if report["exact"] and "stop" not in report else 1)
