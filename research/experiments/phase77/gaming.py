"""User-selected, external GPU trial. Never start a game or persist window identity."""
from contextlib import ExitStack
import ctypes as ct
from ctypes import wintypes as wt
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase73"))
import suite73 as runtime
from present import Observer
from thermal_guard import Guard, passive_gate

launch=runtime.launch
nb=launch.nb
windows=launch.windows
user=ct.windll.user32
user.GetForegroundWindow.restype=wt.HWND
POLICY={"sharp":88,"pass":89}
SCALERS=("sharp","pass","easu","rcas")
NEURAL={"6":"A","7":"C","8":"D","9":"H"}


def available(size,monitor):
    if size!=(1280,720) or nb.output_size(size,monitor)!=(1920,1080):
        return {}
    try:
        if not any(d.split(".")[0]=="NPU" for d in launch.ov.Core().available_devices):
            return {}
        weights=json.loads((launch.HERE/"weights.json").read_text())
    except (OSError,ValueError,RuntimeError):
        return {}
    return {k:m for k,m in NEURAL.items() if m in weights and
            (launch.HERE.parent/("phase58/hybrid.hlsl" if m=="H" else "phase61/guide.hlsl")).is_file()}


BACKENDS=("HWND","DirectComposition","Flip HWND")


def profile(mode,backend,smooth):
    if mode in NEURAL.values():
        if backend!="HWND":
            raise ValueError("Neural preview requires standard HWND. Choose 1 or 2.")
        return 256+4*int(smooth)
    if mode not in SCALERS or backend not in BACKENDS:
        raise ValueError("Unknown scaler or presentation backend.")
    if not smooth and backend=="HWND" and mode in POLICY:
        return POLICY[mode]
    return 256+8*BACKENDS.index(backend)+4*int(smooth)+SCALERS.index(mode)


def preference(answer):
    choice=answer.strip().lower() or "1"
    if choice not in ("1","2","1d","2d","1f","2f"):
        raise ValueError("Choose 1 or 2, optionally followed by D or F.")
    return BACKENDS[{"":0,"d":1,"f":2}[choice[1:]]],choice[0]=="2"


class SourceEvents:
    """Bounded process observation. Only count events in the focused QPC window."""
    def __init__(self):
        self.first=None
        self.last=None
        self.chain=None
        self.ambiguous=False
        self.count=0
        self.positive=0

    def add(self,events,hz,start,end):
        for event in events:
            t=event[1]/hz
            if self.last is not None and t<=self.last:
                self.ambiguous=True
            if self.first is None:
                self.first=t
            self.last=t
            if start<=t<end:
                if self.chain is not None and self.chain!=event[0]:
                    self.ambiguous=True
                self.chain=event[0]
                self.count+=1
                self.positive+=int(event[5] is not None and event[5]>0)

    def summary(self,start,end):
        bracketed=bool(self.count and self.first<=start and self.last>=end)
        return dict(source_present_events=self.count or None,
                    positive_source_events=self.positive if self.count else None,
                    bracketed=bracketed,ambiguous=self.ambiguous,
                    observed_process_presents_s=self.count/(end-start)
                    if bracketed and not self.ambiguous else None)


def choose(rows,answer):
    if not answer.isascii() or not answer.isdecimal() or not 1<=int(answer)<=len(rows):
        raise ValueError("Enter a listed window number.")
    return rows[int(answer)-1]


def output(size,monitor,mode):
    if mode=="native":
        return size
    if mode in NEURAL.values():
        if size!=(1280,720) or nb.output_size(size,monitor)!=(1920,1080):
            raise ValueError("Neural play requires a 1280x720 client and 1080p display.")
        return (1920,1080)
    if size not in launch.SIZES or mode not in SCALERS:
        raise ValueError("Select a supported client such as 1280x720 or use Native.")
    target=nb.output_size(size,monitor)
    if any(x<=y for x,y in zip(target,size)):
        raise ValueError("No enlargement available. Select Native.")
    return target


def validate(row):
    hwnd,pid,_,size=row
    if not size or windows.identity(hwnd)!=pid or nb.client_size(hwnd)!=size:
        raise ValueError("Window changed. Restore it and refresh the list.")


def reserve_exit(stack):
    if not user.RegisterHotKey(None,77,0x4003,0x79):
        raise RuntimeError("Ctrl+Alt+F10 is in use.")
    stack.callback(user.UnregisterHotKey,None,77)


def focus_source(row,guard,stack,timeout=12):
    """Request focus once, before creating the topmost preview. Windows may decline."""
    hwnd=row[0]
    if user.GetForegroundWindow()==hwnd:
        return
    reserve_exit(stack)
    user.SetForegroundWindow(wt.HWND(hwnd))
    deadline=time.monotonic()+timeout
    next_sample=0
    msg=wt.MSG()
    while user.GetForegroundWindow()!=hwnd:
        validate(row)
        now=time.monotonic()
        if user.PeekMessageW(ct.byref(msg),None,0x312,0x312,1):
            raise KeyboardInterrupt
        if now>=deadline:
            raise RuntimeError("Windows did not give the source focus. Select it with Alt+Tab during startup.")
        if guard is not None:
            guard.check()
        if guard is not None and now>=next_sample:
            guard.read()
            guard.check()
            next_sample=now+1
        time.sleep(.05)


def run(row,mode,seconds=0,stats=False,dll=None,*,backend="HWND",smooth=False,recover=False,resumed=False,verify=False,qualification=False,legacy=False,fixture=None,split=False):
    validate(row)
    hwnd,pid,_,size=row
    target=output(size,nb.client_size(hwnd,monitor=True),mode)
    native=mode=="native"
    if not native and dll is None:
        dll=gaming_dll()
    validate(row)
    timed=seconds>0
    if fixture is not None and not (qualification and timed and fixture.pid==pid and fixture.poll() is None):
        raise ValueError("Only timed child fixtures may run without focus.")
    policy=None if native else profile(mode,backend,smooth)
    if split:
        if mode!="D" or legacy:
            raise ValueError("Split scheduling is only available for modern Residual.")
        policy+=512
    if verify and policy==88:
        policy=256
    neural=mode in NEURAL.values()
    if legacy:
        if not (neural and timed and qualification):
            raise ValueError("Legacy comparison requires timed neural qualification.")
        policy=2
    preference_name="Smooth" if smooth else "Low Latency"
    method="Native" if native else f"GPU {mode.upper()} | {backend} | {preference_name}"
    if split:
        print("79B experimental compute queue with deadline admission")
    if neural:
        method=f"{launch.MODES[mode]} | {backend} | {preference_name} | experimental"
        print("NPU required. Late results use GPU Sharp." if not legacy else "Legacy blocking preview.")
        if not legacy:
            print("Experimental 60 Hz clock." if smooth else "Experimental 120 Hz clock. May fall back on every frame.")
    print(f"{method} | client {nb.dims(size)} | output {nb.dims(target)} | Ctrl+Alt+F10 or Ctrl+C")
    if not resumed and fixture is None:
        print("Focus the selected window within 12 seconds.")
    if mode=="rcas":
        print("AMD FSR 1 EASU with mild RCAS sharpening.")
    result=dict(mode=mode,client=size,output=target,requested_s=seconds,complete=False,
                backend=None if native else backend, preference=None if native else preference_name,
                source_present_events=None,display_fps=None)
    with ExitStack() as stack:
        guard=None
        if timed or qualification or verify:
            luids={}
            if fixture is not None:
                core=launch.ov.Core()
                for device in ("GPU","NPU"):
                    try:
                        luids[device]=core.get_property(device,"DEVICE_LUID")
                    except (ValueError,RuntimeError):
                        luids[device]=None
            guard=stack.enter_context(Guard(luids,sample_cpu=True))
            passive_gate(guard,[])
        pm=None
        preview=[]
        if timed or (native and stats):
            try:
                session=stack.enter_context(Observer())
                session.track(pid)
                if timed and not native:
                    session.track(os.getpid())
                pm=session
            except (OSError,RuntimeError,ValueError,IndexError) as ex:
                print("PresentMon unavailable:",ex)
        events=SourceEvents()
        qpc_start=None
        def sample_events():
            nonlocal pm
            try:
                if timed and not native:
                    preview.extend(pm.read(os.getpid()))
                events.add(pm.read(pid),runtime.FREQ.value,qpc_start,
                           qpc_start+seconds if timed else float("inf"))
            except (OSError,RuntimeError) as ex:
                print("Source events unavailable:",ex)
                pm=None
        # The presentation worker registers its own thread hotkey after handoff.
        with ExitStack() as waiting:
            if not resumed and fixture is None:
                focus_source(row,guard,waiting)
            validate(row)
        if native:
            reserve_exit(stack)

        def observe(thread):
            nonlocal qpc_start
            if not native:
                if neural:
                    result["execution_device"]="NPU"
                    print("NPU device verified. Contribution depends on deadlines.")
                g=(ct.c_int*6)()
                dll.geometry77.restype=None
                dll.geometry77(g)
                result["wgc"]=list(g[:2])
                result["crop"]=list(g[2:])
                print(f"WGC {nb.dims(g[:2])} | crop {tuple(g[2:])} | {1 if legacy else 2} slots")
            begin=None
            previous=0
            counter=(ct.c_double*2)()
            samples=[]
            msg=wt.MSG()
            while not thread or thread.is_alive():
                now=time.monotonic()
                if guard is not None:
                    guard.check()
                if native:
                    if user.PeekMessageW(ct.byref(msg),None,0x312,0x312,1):
                        break
                    try:
                        validate(row)
                    except ValueError:
                        print("Source closed, minimized or resized.")
                        break
                if fixture is None and not recover and user.GetForegroundWindow()!=hwnd:
                    break
                if begin is None:
                    begin=now
                    tick=ct.c_longlong()
                    ct.windll.kernel32.QueryPerformanceCounter(ct.byref(tick))
                    qpc_start=tick.value/runtime.FREQ.value
                elapsed=now-begin
                if now-previous>=1 or (timed and elapsed>=seconds):
                    if guard is not None:
                        sample=guard.read()
                        guard.check()
                    previous=now
                    if begin is not None:
                        if timed:
                            samples.append({k:sample.get(k) for k in ("system_cpu_utilization_percent",
                                "process_working_set_bytes","package_power_watts","thermal_zone_max_celsius",
                                "acpi_zone_c","thermal_state","throttle_reasons","passive_limit_percent",
                                "gpu_process_busiest_engine_percent","npu_process_busiest_engine_percent")})
                        if pm:
                            sample_events()
                        if native and stats and elapsed>=1:
                            print("Observed source events:",events.count if events.count and pm else "unavailable")
                        if not native and (stats or timed):
                            dll.state63(counter)
                            if stats and elapsed>=1:
                                print(f"{counter[1]/elapsed:.1f} submissions/s")
                if timed and elapsed>=seconds:
                    result["complete"]=True
                    break
                if thread:
                    thread.join(min(.15,max(.001,seconds-elapsed)) if timed else .5)
                else:
                    time.sleep(min(.15,max(.001,seconds-elapsed)) if timed else .25)
            result["elapsed_s"]=time.monotonic()-begin if begin is not None else None
            if timed:
                result["samples"]=samples
            if not native and (stats or timed):
                dll.state63(counter)
                result.update(dequeues=int(counter[0]),submissions=int(counter[1]))
                if result["complete"] and not counter[1]:
                    result["complete"]=False
                    raise RuntimeError("No preview submissions. Check capture support.")

        if native:
            observe(None)
        else:
            launch.session(dll,hwnd,pid,size,target,mode if neural else "S","monitor" if stats or timed else "play",
                           policy,1 if legacy else 2,observe,verify=verify,interactive=guard is None,fixture=fixture is not None)
            if timed:
                data=((ct.c_double*11)*2048)()
                n=dll.read79(data)
                result["attempts"]=[list(data[i]) for i in range(n)]
                if fixture is not None and not legacy:
                    stages=((ct.c_double*12)*512)()
                    dll.stages79b.restype=None
                    dll.stages79b(stages)
                    result["stages79b"]=[list(stages[i]) for i in range(n)]
                if neural and not legacy and n:
                    learned=any(data[i][9] for i in range(n)) if fixture else data[n-1][9]
                    result["replay"]="neural" if learned else "Sharp"
            if verify:
                result["exact_replay"]=True
            if recover:
                result["pause"]=dll.reason78()
            elif "wgc" not in result:
                raise RuntimeError("Preview closed during startup. Restore and reselect the window.")
        if guard is not None:
            guard.check()
        if timed and pm and qpc_start is not None:
            end=qpc_start+seconds
            # Drain after preview teardown, outside the timed window.
            guard.read()
            guard.check()
            for i in range(10):
                if not pm or not result["complete"] or (events.last is not None and events.last>=end and (native or i>=5)):
                    break
                time.sleep(.2)
                guard.check()
                if i%5==4:
                    guard.read()
                    guard.check()
                sample_events()
            if pm:
                result.update(events.summary(qpc_start,end))
        if timed and not native and qpc_start is not None:
            from contribution79 import summarize
            result.update(preview_events=preview, qpc_hz=runtime.FREQ.value, start_ms=qpc_start*1000)
            result["summary"]=summarize(result)
    return result


def gaming_dll():
    """Use the keyed Release tree without invoking MSBuild on every session."""
    path=runtime.native_tools.configure(runtime.HERE,runtime.ROOT/"build/research73",
        Path(launch.ov.__file__).parent/"cmake",locate_only=True)
    binary=path/"Release/runtime63.dll"
    if binary.exists():
        root=runtime.ROOT/"experiments/native/cpp"
        sources=[root]+[HERE.parent/f"phase{i}" for i in (55,56,57,58,63,73,74)]
        sources.extend([HERE.parent/"phase79a",HERE.parent/"phase79b"])
        if all(f.stat().st_mtime_ns<=binary.stat().st_mtime_ns for d in sources
               for f in d.iterdir() if f.suffix in (".cpp",".hpp",".inl",".h") or f.name=="CMakeLists.txt"):
            launch.BUILD=path
            return launch.build()
    return runtime.build()


def await_source(row):
    """No capture, renderer or ETW while suspended. Never steal focus back."""
    hwnd,pid,_,_=row
    print("Paused. Restore the same window to continue or press Ctrl+Alt+F10.")
    with ExitStack() as stack:
        reserve_exit(stack)
        msg=wt.MSG()
        previous=None
        while True:
            if user.PeekMessageW(ct.byref(msg),None,0x312,0x312,1):
                raise KeyboardInterrupt
            current=wt.DWORD()
            if not windows.get_pid(hwnd,ct.byref(current)) or current.value!=pid:
                return None
            active=windows.visible(hwnd) and not windows.iconic(hwnd) and user.GetForegroundWindow()==hwnd
            size=nb.client_size(hwnd) if active else None
            if size and previous==size:
                return hwnd,pid,"",size
            previous=size
            # No cross-process hooks. Wake for the hotkey or a bounded focus check.
            if user.MsgWaitForMultipleObjectsEx(0,None,150 if size else 400,0x80,4)==-1:
                raise ct.WinError()


def play(row,mode,stats=False,dll=None,backend="HWND",smooth=False,qualification=False,split=False):
    if dll is None:
        dll=gaming_dll()
    resumes=0
    while True:
        result=run(row,mode,stats=stats,dll=dll,backend=backend,smooth=smooth,
                   recover=True,resumed=resumes>0,qualification=qualification,split=split)
        result["resumes"]=resumes
        if not result["pause"]:
            return result
        # The worker has drained both fences, closed WGC and released its hotkey.
        row=await_source(row)
        if row is None:
            return result
        resumes+=1


def explain_size(row):
    hwnd,pid,_,size=row
    monitor=nb.client_size(hwnd,monitor=True)
    if all(a>b for a,b in zip(nb.output_size(size,monitor),size)):
        return
    capture="unavailable"
    try:
        client,wgc,_=windows.source_geometry(nb.RELEASE/"native_window_capture.exe",hwnd,pid)
        if client!=size:
            raise ValueError("Client changed. Refresh the list.")
        capture=nb.dims(wgc)
    except (OSError,RuntimeError,subprocess.TimeoutExpired) as ex:
        print("Capture query unavailable. Run nb build.",ex)
    print(f"Client {nb.dims(size)} | WGC {capture} | monitor {nb.dims(monitor)}")
    print("Internal render resolution is unavailable. Borderless may already expose desktop pixels.")
    print("No external enlargement possible. Choose Native or switch to a 1280x720 or 1600x900 window.")


def main():
    while True:
        rows=nb.listing(windows)
        answer=input("Window number, R refresh, Enter exit: ").strip()
        if not answer:
            return
        if answer.lower()=="r":
            continue
        try:
            row=choose(rows,answer)
            validate(row)
            explain_size(row)
            options={"1":"native","2":"pass","3":"sharp","4":"easu","5":"rcas"}
            extra=available(row[3],nb.client_size(row[0],monitor=True))
            options.update(extra)
            print("1 Native | 2 Stretch | 3 GPU Sharp | 4 AMD FSR EASU | 5 EASU + RCAS")
            if extra:
                print("Experimental | "+" | ".join(f"{key} {launch.MODES[m]}" for key,m in extra.items()))
            else:
                print("Neural unavailable. Requires Intel NPU, model assets and 720p to 1080p.")
            if "8" in extra:
                print("8R Residual with experimental deadline admission")
            selection=input("Mode [3]: ").strip().upper() or "3"
            split=selection=="8R" and "8" in extra
            mode=options.get("8" if split else selection)
            if mode is None:
                raise ValueError("Choose a listed mode.")
            backend,smooth=("HWND",False)
            if mode!="native":
                backend,smooth=preference(input(
                    "1 Low Latency | 2 Smooth [1] | experimental: append D for DirectComposition or F for Flip HWND: "))
            output(row[3],nb.client_size(row[0],monitor=True),mode)
            how=input("Enter play | S play with counters | T 10-second sample: ").strip().lower()
            if how not in ("","s","t"):
                raise ValueError("Choose Enter, S or T.")
            try:
                if split:
                    result=(run(row,mode,10,backend=backend,smooth=smooth,split=True) if how=="t"
                            else play(row,mode,how=="s",backend=backend,smooth=smooth,split=True))
                elif mode!="native" and how!="t":
                    result=play(row,mode,how=="s",backend=backend,smooth=smooth)
                else:
                    result=run(row,mode,10 if how=="t" else 0,how=="s",backend=backend,smooth=smooth)
            except (RuntimeError,OSError) as ex:
                print(f"{backend} stopped: {ex}")
                if backend!="HWND":
                    print("For unsupported presentation, select 1 or 2 without a suffix for standard HWND.")
                print("On device loss, close the session and restart after recovery.")
                raise
            if how=="t":
                path=runtime.ROOT/datetime.now(UTC).strftime("results/gaming_%Y%m%dT%H%M%S.%fZ.json")
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(result,indent=2,allow_nan=False))
                if result.get("summary"):
                    print("Matched display events and neural contributions:",result["summary"]["positive"],
                          result["summary"]["neural_positive"])
                print(path.name,"complete" if result["complete"] else "interrupted")
                rate=result.get("observed_process_presents_s")
                print("Observed process Present calls/s:",round(rate,2) if rate else "unavailable")
            if how:
                print("Session ended. Source events:",result["source_present_events"] or "unavailable",
                      "| preview submissions:",result.get("submissions","unavailable"))
            else:
                print("Session ended.")
            return
        except ValueError as ex:
            print(ex)


if __name__=="__main__":
    try:
        main()
    except (KeyboardInterrupt,EOFError):
        print("Cancelled.")
    except (OSError,RuntimeError,subprocess.CalledProcessError) as ex:
        sys.exit(f"Session stopped: {ex}. Check the source window, Release build and watchdog.")
