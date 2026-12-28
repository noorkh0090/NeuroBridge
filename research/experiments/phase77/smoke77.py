"""Bounded gaming launcher validation against the owned source only."""
import ctypes as ct
import json
import subprocess
import sys
import threading

import suite77
import gaming


def smoke(stage, owner, block, check):
    check()
    command = [gaming.launch.BUILD/"Release/source73.exe", gaming.runtime.SHADER,
               "1280", "0", "0", "41952"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as child:
        owner.process = child
        hwnd = None
        timeout = threading.Timer(18, child.kill)
        timeout.start()
        try:
            hwnd = int(child.stdout.readline())
            row = (hwnd, child.pid, "", (1280,720))
            block.update(gaming.run(row, block["mode"], 2, False, owner.dll))
            if not block["complete"]:
                raise RuntimeError("Interrupted sample")
            if block["mode"] != "native" and block.get("crop") != [0,0,1280,720]:
                raise RuntimeError("Unexpected test window geometry")
        finally:
            try:
                if hwnd and child.poll() is None:
                    ct.windll.user32.PostMessageW(ct.c_void_p(hwnd),16,0,0)
                _, error = child.communicate(timeout=4)
            finally:
                timeout.cancel()
                owner.process = None
                if child.poll() is None:
                    child.kill()
        if child.returncode:
            raise RuntimeError(error.strip() or "Renderer exited abnormally")
    check()


def report(path, data):
    (path/"smoke.json").write_text(json.dumps(dict(complete=data["complete"],
        trials=[b for r in data["rounds"] for b in r["blocks"]], error=data.get("error")),indent=2))


if __name__ == "__main__":
    modes=sys.argv[1:] or ["native","pass","sharp"]
    if len(modes)!=len(set(modes)) or not set(modes)<=set(gaming.POLICY)|{"native"}:
        raise SystemExit("Expected unique modes from native, pass, sharp")
    suite77.base.campaign("launcher", [[(m, True) for m in modes]],
                          smoke, report, 78)
