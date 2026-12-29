"""Exercise gaming.run with a child that we created. Never accept an arbitrary HWND."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
import subprocess
import threading
import time

import suite78
import gaming

user = ct.WinDLL("user32")
user.GetForegroundWindow.restype = user.FindWindowW.restype = wt.HWND
ACTIONS = {"resize": 1, "minimize": 2, "focus": 3, "close": 4, "exit": 5}
STAGES = {"timed": ("native", "pass", "sharp"), "lifecycle": tuple(ACTIONS)}


def owner(hwnd):
    pid = wt.DWORD()
    tid = user.GetWindowThreadProcessId(wt.HWND(hwnd), ct.byref(pid))
    return pid.value, tid


def preview():
    hwnd = user.FindWindowW("NeuroBridgeESPCNOutput", "NeuroBridge")
    return hwnd if hwnd and owner(hwnd)[0] == os.getpid() else None


def exercise(key, child, hwnd, block, stop):
    # Only operate on this test's own visible preview and the matching child.
    deadline = time.monotonic()+13
    while time.monotonic()<deadline and not stop.wait(.05):
        out = preview()
        if not out or not user.IsWindowVisible(wt.HWND(out)):
            continue
        if stop.wait(.45):
            return
        block.update(focus_preserved=user.GetForegroundWindow()==hwnd,
                     visible_output=gaming.nb.client_size(out))
        if not block["focus_preserved"] or child.poll() is not None or owner(hwnd)[0]!=child.pid:
            return
        if key=="exit":
            # Deliver the same thread message as the registered shortcut. No key synthesis.
            ok = user.PostThreadMessageW(owner(out)[1],0x312,63,0)
        elif key=="close":
            ok = user.PostMessageW(wt.HWND(hwnd),16,0,0)
        else:
            ok = user.PostMessageW(wt.HWND(hwnd),0x8000+78,ACTIONS[key],0)
        if ok:
            block["sent"] = time.monotonic()
        return


def verify(block, hwnd, key):
    if not block.get("focus_preserved") or tuple(block.get("visible_output",()))!=(1920,1080):
        raise RuntimeError("Source focus or preview geometry not confirmed")
    if "sent" not in block:
        raise RuntimeError("Source action not sent")
    block["stop_ms"] = (time.monotonic()-block.pop("sent"))*1000
    if block["stop_ms"]>2000:
        raise RuntimeError("Slow preview shutdown")
    if key=="resize":
        changed = gaming.nb.client_size(hwnd)==(1024,576)
    elif key=="minimize":
        changed = user.IsIconic(wt.HWND(hwnd))
    elif key=="focus":
        other = user.GetForegroundWindow()
        changed = other and other!=hwnd and owner(other)[0]==owner(hwnd)[0]
    elif key=="close":
        changed = not user.IsWindow(wt.HWND(hwnd))
    else:
        changed = user.IsWindow(wt.HWND(hwnd)) and user.GetForegroundWindow()==hwnd
    if not changed:
        raise RuntimeError("Expected owned window transition missing")
    block["transition_verified"] = True


def trial(stage, host, b, check):
    key = b["mode"]
    timed = key not in ACTIONS
    mode = key if timed else "sharp"
    style = "decorated" if key in ("sharp","focus") else "borderless"
    b.update(action=key, style=style)
    print("Owned launcher:", key, style, flush=True)
    command = [gaming.launch.BUILD/"Release/source73.exe", gaming.runtime.SHADER,
               "1280", "0", "0", "41952", "0", style]
    check()
    with subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as child:
        host.process = child
        timeout = threading.Timer(17, child.kill)
        timeout.start()
        stop = threading.Event()
        action = None
        hwnd = None
        try:
            line = child.stdout.readline()
            if not line:
                raise RuntimeError(child.stderr.read().strip() or "Source startup failed")
            hwnd = int(line)
            choices = [(h,p,"",gaming.nb.client_size(h)) for h,p,_ in gaming.windows.visible_windows()
                       if (h,p)==(hwnd,child.pid)]
            if len(choices)!=1 or choices[0][-1]!=(1280,720):
                raise RuntimeError("Owned window discovery failed")
            b["discovered"] = True
            if not timed:
                action = threading.Thread(target=exercise,args=(key,child,hwnd,b,stop))
                action.start()
            b["focused_at_selection"]=user.GetForegroundWindow()==hwnd
            begin=time.monotonic()
            try:
                result = gaming.run(gaming.choose(choices,"1"),mode,2 if timed else 0,False,host.dll)
            finally:
                b.update(session_s=time.monotonic()-begin,
                         child_alive=child.poll() is None,final_client=gaming.nb.client_size(hwnd))
            b.update(result)
            if timed and not b["complete"]:
                raise RuntimeError("Timed pass interrupted")
            if not timed:
                action.join(1)
                verify(b,hwnd,key)
            if mode!="native":
                x,y,w,h = b["crop"]
                sw,sh = b["wgc"]
                if (w,h)!=(1280,720) or min(x,y)<0 or x+w>sw or y+h>sh:
                    raise RuntimeError("Client crop outside WGC surface")
                if (sw,sh)==(w,h) and style=="decorated":
                    raise RuntimeError("Fixture did not exercise decorations")
            if preview() or host.dll.state63((ct.c_double*2)()):
                raise RuntimeError("Preview or worker survived session")
            b["preview_released"] = True
        finally:
            stop.set()
            if action:
                action.join()
            try:
                if hwnd and child.poll() is None and owner(hwnd)[0]==child.pid:
                    user.PostMessageW(wt.HWND(hwnd),16,0,0)
                _,error = child.communicate(timeout=4)
            finally:
                timeout.cancel()
                if child.poll() is None:
                    child.kill()
                host.process = None
        if child.returncode:
            raise RuntimeError(error.strip() or "Fixture failed")
        b["child_exited"] = True
    check()


def report(path,data):
    rows=[b for group in data["rounds"] for b in group["blocks"]]
    (path/"launcher.json").write_text(json.dumps(dict(stage=data["stage"],
        complete=data["complete"], trials=rows, error=data.get("error")),indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=(*STAGES,*ACTIONS,"sharp"))
    stage = parser.parse_args().stage
    suite78.control.base.campaign(stage,[[(m,m not in ACTIONS)] for m in STAGES.get(stage,(stage,))],
                                  trial,report,"78a_launcher")
