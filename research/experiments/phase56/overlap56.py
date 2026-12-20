"""Two image surfaces, one or two in-flight NPU requests, independent output ticks."""
import ctypes as ct
from time import sleep, process_time

import numpy as np

from common56 import Row, check, distribution

MODE = 7


def snapshot(dll):
    image = np.empty((1080,1920,4),np.uint8)
    check(dll.snapshot56(MODE, image.ctypes.data, None, None, None))
    return image


def verify_pair(dll):
    # Separate blocking host controls, then produce both source surfaces before reading either.
    references = []
    frames = [(2, 1), (4, 2)]
    for i, (scene, frame) in enumerate(frames):
        row = Row()
        check(dll.produce56(6,i,scene,frame,0,ct.c_double(1e30),row))
        check(dll.compose56(6,i,0,ct.c_double(0),row))
        references.append(snapshot(dll))
    if np.array_equal(*references):
        raise RuntimeError("Changing-frame control is not distinct")
    rows = [Row(), Row()]
    for i, (scene, frame) in enumerate(frames):
        check(dll.produce56(MODE,i,scene,frame,i+1,ct.c_double(1e30),rows[i]))
    if dll.compose56(MODE,1,1,ct.c_double(0),rows[0]) != b"Wrong frame owner":
        raise RuntimeError("Wrong owner was not rejected")
    for i in range(2):
        check(dll.compose56(MODE,i,i+1,ct.c_double(0),rows[i]))
        if not np.array_equal(references[i], snapshot(dll)):
            raise RuntimeError("Overlapping images differ from staged references")


def run(dll, authorize, depth, sequence, metrics, count):
    period = 1000/120
    rows = [Row() for _ in range(count)]
    owners = [-1]*count
    pending = {}
    starts = np.zeros(count)
    host = np.zeros(count)
    deadlines = np.zeros(count)
    ids = []
    skipped = 0
    origin = dll.clock56()
    cpu = process_time()
    for tick in range(count+2):
        authorize()
        due = origin+tick*period
        sleep(max(0, (due-dll.clock56())/1000))
        begin = dll.clock56()
        f = tick-2
        if f >= 0:
            slot = owners[f]
            check(dll.compose56(MODE,f,slot,ct.c_double(deadlines[f]),rows[f]))
            if rows[f][7]:
                del pending[slot]
            host[f] += dll.clock56()-begin-rows[f][12]
        if tick >= count:
            continue
        for slot, owner in list(pending.items()):
            if owner <= f:
                check(dll.reap56(slot,owner,0,rows[owner]))
                if rows[owner][7]:
                    del pending[slot]
        # No catch-up renders. If a whole source period elapsed, take the latest scene.
        starts[tick] = dll.clock56()
        missed = max(0,int((starts[tick]-due)//period))
        skipped += missed
        origin += missed*period
        deadlines[tick] = origin+(tick+2)*period
        slot = next((s for s in range(1,depth+1) if s not in pending),-1)
        ids.append(tick+skipped)
        scene, frame = sequence[ids[-1]%len(sequence)]
        row = rows[tick]
        check(dll.produce56(MODE,tick,scene,frame,slot,ct.c_double(deadlines[tick]-period),row))
        if row[5]:
            owners[tick] = slot
            pending[slot] = tick
        host[tick] += dll.clock56()-starts[tick]-row[3]
    elapsed = dll.clock56()-starts[0]
    cpu_ms = (process_time()-cpu)*1000
    for slot, owner in pending.items():
        check(dll.reap56(slot,owner,1,rows[owner]))
    spans = [(r[5],r[7]) for r in rows if r[5]]
    applied = [ids[i] for i,r in enumerate(rows) if r[9]]
    if any(r[9] and r[7]>deadlines[i] for i,r in enumerate(rows)):
        raise RuntimeError("Expired frame used")
    busy = [any(a<r[0]<b for a,b in spans) for r in rows]
    return dict(depth=depth, frames=count, source_ids=ids, skipped_ticks=skipped,
                inferred=len(spans), applied=len(applied), applied_ids=applied,
                no_admission=count-len(spans), expired=len(spans)-len(applied),
                overlapping_requests=sum(a<prev for (_,prev),(a,_) in zip(spans,spans[1:])),
                render_during_npu=sum(busy),
                render_pending_ms=distribution([r[1] for r,v in zip(rows,busy) if v]) if any(busy) else None,
                fallback_pct=100*(count-len(applied))/count if depth else None,
                useful_neural_s=1000*len(applied)/elapsed,
                elapsed_ms=elapsed, process_cpu_ms=cpu_ms, cpu_frame_ms=distribution(host),
                working_set=dll.memory56(),ms=metrics([list(r) for r in rows]))


def compare(dll, case, authorize, sequence, metrics):
    verify_pair(dll)
    case.update(pair_exact=True, wrong_owner_rejected=True, source_hz=120, budget_ms=1000/60)
    for depth in (0,1,2,2,1,0):
        run(dll,authorize,depth,sequence,metrics,6)
        case["blocks"].append(run(dll,authorize,depth,sequence,metrics,48))
