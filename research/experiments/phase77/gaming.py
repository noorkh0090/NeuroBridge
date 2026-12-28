"""User-selected, external GPU trial. Never start a game or persist window identity."""
from contextlib import ExitStack
import ctypes as ct
from ctypes import wintypes as wt
from datetime import UTC, datetime
import json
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


def choose(rows,answer):
    if not answer.isascii() or not answer.isdecimal() or not 1<=int(answer)<=len(rows):
        raise ValueError("Enter a listed window number.")
    return rows[int(answer)-1]


def output(size,monitor,mode):
    if mode=="native":
        return size
    if size not in launch.SIZES or mode not in POLICY:
        raise ValueError("Select a supported client such as 1280x720 or use Native.")
    target=nb.output_size(size,monitor)
    if any(x<=y for x,y in zip(target,size)):
        raise ValueError("No enlargement available. Select Native.")
    return target


def validate(row):
    hwnd,pid,_,size=row
    if not size or windows.identity(hwnd)!=pid or nb.client_size(hwnd)!=size:
        raise ValueError("Window changed. Restore it and refresh the list.")


def run(row,mode,seconds=0,stats=False,dll=None):
    validate(row)
    hwnd,pid,_,size=row
    target=output(size,nb.client_size(hwnd,monitor=True),mode)
    native=mode=="native"
    if not native and dll is None:
        dll=runtime.build()
    validate(row)
    timed=seconds>0
    print(f"{mode} | client {nb.dims(size)} | output {nb.dims(target)} | Ctrl+Alt+F10 or Ctrl+C")
    print("Focus the selected window within 12 seconds. Alt+Tab ends the session.")
    result=dict(mode=mode,client=size,output=target,requested_s=seconds,complete=False,
                source_present_events=None,display_fps=None)
    with ExitStack() as stack:
        guard=stack.enter_context(Guard({},sample_cpu=True))
        passive_gate(guard,[])
        pm=None
        if timed or (native and stats):
            try:
                session=stack.enter_context(Observer())
                session.track(pid)
                pm=session
            except (OSError,RuntimeError,ValueError,IndexError) as ex:
                print("PresentMon unavailable:",ex)
        def count_events(start,stop):
            nonlocal pm
            try:
                # Process-wide observations only. Late events can still be missing.
                return sum(start<=event[1]/runtime.FREQ.value<stop for event in pm.read(pid))
            except (OSError,RuntimeError) as ex:
                print("Source events unavailable:",ex)
                pm=None
                return 0
        if native:
            if not user.RegisterHotKey(None,77,0x4003,0x79):
                raise RuntimeError("Ctrl+Alt+F10 is in use.")
            stack.callback(user.UnregisterHotKey,None,77)
        # Ask while the launcher still has focus. Windows can decline the request.
        user.SetForegroundWindow(wt.HWND(hwnd))

        def observe(thread):
            if not native:
                g=(ct.c_int*6)()
                dll.geometry77.restype=None
                dll.geometry77(g)
                result["wgc"]=list(g[:2])
                result["crop"]=list(g[2:])
                print(f"WGC {nb.dims(g[:2])} | crop {tuple(g[2:])} | GPU | two slots")
            deadline=time.monotonic()+12
            begin=None
            previous=0
            counter=(ct.c_double*2)()
            seen=0
            samples=[]
            msg=wt.MSG()
            while not thread or thread.is_alive():
                now=time.monotonic()
                guard.check()
                if native:
                    if user.PeekMessageW(ct.byref(msg),None,0x312,0x312,1):
                        break
                    try:
                        validate(row)
                    except ValueError:
                        print("Source closed, minimized or resized.")
                        break
                if user.GetForegroundWindow()==hwnd:
                    if begin is None:
                        begin=now
                        qpc_start=time.perf_counter()
                elif begin is not None:
                    break
                elif now>deadline:
                    raise RuntimeError("Source never received focus.")
                elapsed=now-begin if begin is not None else 0
                if now-previous>=1 or (timed and elapsed>=seconds):
                    sample=guard.read()
                    guard.check()
                    previous=now
                    if begin is not None:
                        if timed:
                            samples.append({k:sample.get(k) for k in ("system_cpu_utilization_percent",
                                "process_working_set_bytes","package_power_watts","thermal_zone_max_celsius")})
                        if pm:
                            seen+=count_events(qpc_start,qpc_start+seconds if timed else float("inf"))
                        if native and stats and elapsed>=1:
                            print("Source Present events/s:",round(seen/elapsed,1) if seen and pm else "unavailable")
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
                result["source_present_events"]=(seen or None) if pm else None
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
            launch.session(dll,hwnd,pid,size,target,"S","monitor" if stats or timed else "play",
                           POLICY[mode],2,observe)
            if "wgc" not in result:
                raise RuntimeError("Preview closed during startup. Restore and reselect the window.")
        guard.check()
    return result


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
            mode={"1":"native","2":"pass","3":"sharp"}.get(input(
                "1 Native observation | 2 Experimental DXGI stretch | 3 Experimental GPU Sharp [1]: ").strip() or "1")
            if mode is None:
                raise ValueError("Choose 1, 2 or 3.")
            output(row[3],nb.client_size(row[0],monitor=True),mode)
            how=input("Enter play | S play with counters | T 10-second sample: ").strip().lower()
            if how not in ("","s","t"):
                raise ValueError("Choose Enter, S or T.")
            result=run(row,mode,10 if how=="t" else 0,how=="s")
            if how=="t":
                path=runtime.ROOT/datetime.now(UTC).strftime("results/gaming_%Y%m%dT%H%M%S.%fZ.json")
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(result,indent=2,allow_nan=False))
                print(path.name,"complete" if result["complete"] else "interrupted")
            print("Session ended. Source events:",result["source_present_events"] or "unavailable",
                  "| preview submissions:",result.get("submissions","unavailable"))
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
