"""Short owned replay. PresentMon events are scoped to a time interval, never joined by ordinal."""
from collections import Counter
from datetime import datetime, timezone
import json
import sys
import time
import subprocess
from game import HERE, command, config
from prepare81b import REV, ROOT

sys.path.insert(0,str(HERE.parent/"phase81a"))
from capture81 import host
from analysis80b import classify, quality, np, cv2
from replay81 import quantiles, save


def cases():
    return [config("original"),config("native"),config("optimized",vrs=True),
            config("quality","linear"),config("quality","fsr"),config("quality","fsr",vrs=True),
            config("balanced","fsr"),config("quality","fsr2"),config("quality","fsr",queue=True,vrs=True),
            config("original")]


def observe(folder, c, owner, check):
    args, env = command(c["settings"],c["borderless"],folder/"game",c["frames"])
    with host.Display() as pm, (folder/"game.log").open("wb") as log:
        check()
        proc = owner.process = subprocess.Popen(args,env=env,stdout=log,stderr=log)
        try:
            pm.track(proc.pid)
            end = time.monotonic()+70
            c.update(events=[],clock=[])
            while proc.poll() is None:
                check()
                if time.monotonic()>end or len(c["events"])>1500:
                    raise TimeoutError("Godot watchdog")
                before = time.perf_counter_ns()
                wall = time.time_ns()
                after = time.perf_counter_ns()
                c["clock"].append([before,wall,after])
                c["events"].extend(pm.read(proc.pid))
                time.sleep(.05)
            if proc.returncode:
                raise RuntimeError(f"Game stopped {proc.returncode:#x}. Inspect {folder/'game.log'}")
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            owner.process = None
            c["exit_code"] = proc.returncode
    if b"ERROR:" in (folder/"game.log").read_bytes():
        raise RuntimeError("Godot diagnostic, see game.log")


def events(c, window):
    # Fit wall/QPC offset only over short calls. Millisecond game wall-clock resolution.
    offsets = [(w-(a+b)/2)*1e-9 for a,w,b in c["clock"] if b-a<100000]
    if not offsets or np.ptp(offsets)>.002:
        return {"unavailable":"unstable clock"}
    offset = float(np.median(offsets))
    start,end = window[0,1]-offset,window[-1,1]-offset
    ticks = window[:,0]/1e6
    if np.ptp(window[:,1]-ticks)>.003:
        return {"unavailable":"wall clock step"}
    rows = [e for e in c["events"] if start <= e[1]/c["qpc_hz"] < end]
    if not rows or len({e[0] for e in rows})!=1 or any(a[1]>=b[1] for a,b in zip(rows,rows[1:])):
        return {"unavailable":"no unique ordered swap chain","observed":len(rows)}
    counts = Counter(map(classify,rows))
    positive = [e[5] for e in rows if classify(e)=="positive"]
    return dict(observed=len(rows),classification=dict(counts),
                positive_per_s=len(positive)/(end-start) if len(rows)==len(window)-1 else None,
                present_to_event_ms=quantiles(positive) if positive else None,
                boundary_uncertainty_ms=round(1+np.ptp(offsets)*1000,3))


def reduce(folder,c,ref):
    report = json.loads((folder/"game.json").read_bytes())
    rows = np.asarray(report.pop("samples"))
    n = c["frames"]
    window = rows[48:49+n]
    dt = np.diff(window[:,0])/1000
    if len(dt)!=n or min(dt)<=0 or np.any(window[:,2:4]<=0) or not np.isfinite(rows).all():
        raise ValueError("Missing or invalid timing")
    if c["settings"]["preset"]!="adaptive" and len(report["profiles"])!=1:
        raise ValueError("Unexpected resize")
    if c["borderless"] and any(p[3:5]!=[1920,1080] for p in report["profiles"]):
        raise ValueError("Requires 1080p output")
    readings = [s["values"] for s in c["samples"]]
    ram = [s["renderer_working_set_bytes"] for s in readings if s.get("renderer_working_set_bytes")]
    out = dict(**report,settings=c["settings"],frames=n,engine_fps=1000/float(dt.mean()),
               frame_ms=quantiles(dt),jitter_ms=float(dt.std()),viewport_cpu_ms=quantiles(window[:-1,2]),
               viewport_gpu_ms=quantiles(window[:-1,3]),events=events(c,window),
               sampled_peak_mib=max(ram)/2**20 if ram else None,telemetry=c["coverage"],
               acpi_session_max_c=max((s["thermal_zone_max_celsius"] for s in readings
                     if s.get("thermal_zone_max_celsius") is not None),default=None))
    img = cv2.imread(str(folder/"game.png"))
    if img is None or img.std()<2:
        raise ValueError("Invalid game frame")
    if ref:
        reference = np.asarray(json.loads((ref/"game.json").read_bytes())["samples"])
        distance = np.linalg.norm(reference[:,4:]-rows[:,4:],axis=1)
        out["max_position_delta"] = float(distance.max())
        if out["max_position_delta"]<.001:
            rgb = lambda x: cv2.cvtColor(x,cv2.COLOR_BGR2RGB)
            a,b = rgb(cv2.imread(str(ref/"game.png"))),rgb(img)
            out["snapshot"] = quality(a,b,None)[0]
            out["snapshot"]["psnr_db"] = float(cv2.PSNR(a,b)) if np.any(a!=b) else None
    return out


def screen(a):
    stamp = datetime.now(timezone.utc).strftime("phase81b_game_%Y%m%dT%H%M%S.%fZ")
    session = ROOT/"build"/stamp
    session.mkdir()
    print(session.name,flush=True)
    if a.preset=="confirm":
        queue = [config("original"),config("balanced","fsr"),config("balanced","linear"),
                 config("quality","linear"),config("original")]
    elif a.preset=="screen":
        queue = cases()
    else:
        queue = [config(a.preset,a.scaler,a.queue,a.vrs)]
    compact = dict(source=REV,engine="4.4.1-stable",warm=48,tail=28,vsync=False,rows=[])
    for i, opts in enumerate(queue):
        folder = session/str(i)
        folder.mkdir()
        c = dict(settings=opts,frames=240 if a.preset=="confirm" else 144,
                 borderless=not a.windowed,qpc_hz=host.base.FREQ.value)
        owner = host.Owner()
        try:
            with host.base.monitor72.monitor(owner,c) as check:
                observe(folder,c,owner,check)
            row = reduce(folder,c,session/"0" if i else None)
            compact["rows"].append(row)
            print(i,opts,round(row["engine_fps"],2),row["events"].get("classification"),
                  row.get("max_position_delta"),flush=True)
        except BaseException as exc:
            c["error"] = repr(exc)
            raise
        finally:
            save(folder/"raw.json",c)
    save(ROOT/"results"/stamp/"game.json",compact)
