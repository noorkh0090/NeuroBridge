"""Independent external scaler. Only research63 imports the owned renderer harness."""
import ctypes as ct
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from tempfile import TemporaryDirectory
import time

import numpy as np
import openvino as ov

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BUILD=ROOT/"build/research63"
sys.path[:0]=[str(HERE),str(ROOT/"experiments"),str(HERE.parent/"phase57")]
import nb
import window_selection as windows

MODES={"S":"GPU Sharp","A":"Compact NPU","C":"Multi-task NPU","D":"Residual NPU","H":"Hybrid NPU"}
SIZES=((1024,576),(1280,720),(1360,768),(1366,768),(1600,900),(1920,1080))
LEVELS=("play","monitor","async","blocking")
PREF=BUILD/"last-mode.txt"
_workspace=None


def build(force=False):
    binary=BUILD/"Release/runtime63.dll"
    lib=Path(ov.__file__).parent
    if force or not binary.exists() or any(f.stat().st_mtime>binary.stat().st_mtime
                                           for f in HERE.glob("*.cpp")):
        folder,extra=nb.build_tree(BUILD)
        subprocess.run(["cmake","-S",HERE,"-B",folder,"-A","x64",f"-DOpenVINO_DIR={lib/'cmake'}",*extra],check=True)
        subprocess.run(["cmake","--build",folder,"--config","Release","--parallel","1"],check=True)
    with os.add_dll_directory(str(lib/"libs")):
        dll=ct.CDLL(str(binary))
    dll.start63.restype=ct.c_char_p
    dll.start63.argtypes=[ct.c_void_p,ct.c_uint,ct.c_void_p,ct.c_wchar_p,ct.c_char_p,ct.c_void_p,ct.c_void_p]
    dll.interactive63.restype=ct.c_char_p
    dll.interactive63.argtypes=dll.start63.argtypes
    dll.stop63.restype=None
    dll.clock56.restype=ct.c_double
    return dll


def graph(mode):
    weights=json.loads((HERE/"weights.json").read_text())[mode]
    if mode=="H":
        from fractional import network
        return network(np.asarray(weights,np.float16))
    op=ov.opset13
    x=op.parameter([1,4,90,160],np.float16)
    z=x
    for matrix in weights:
        w=np.array(matrix,np.float16)
        pad=[w.shape[-1]//2]*2
        z=op.relu(op.convolution(z,op.constant(w),[1,1],pad,pad,[1,1]))
    return ov.Model([z],[x])


def paths(mode):
    global _workspace
    if mode=="S":
        return str(HERE/"sharp.hlsl"),b""
    if _workspace is None:
        _workspace=TemporaryDirectory(dir=BUILD)
    path=Path(_workspace.name)/f"{mode}.xml"
    if not path.exists():
        ov.serialize(graph(mode),str(path))
    shader="phase58/hybrid.hlsl" if mode=="H" else "phase61/guide.hlsl"
    return str(HERE.parent/shader),bytes(path)


def configuration(size,out,mode,level,policy=2,depth=1):
    if size not in SIZES or mode not in MODES:
        raise ValueError("Unsupported input or model.")
    if mode!="S" and (size!=(1280,720) or out!=(1920,1080)):
        raise ValueError("NPU models require a 1280x720 client and 1920x1080 output.")
    if policy in (768,772):
        if mode!="D" or depth!=2 or level not in ("play","monitor"):
            raise ValueError("Separate compute queue requires two-slot Residual.")
    elif 256<=policy<280:
        if level not in ("play","monitor") or (mode!="S" and policy%4!=0) or depth!=2:
            raise ValueError("Use two slots and Sharp fallback for neural gaming.")
    elif level in ("play","monitor") and policy!=2 and not (mode=="S" and depth==2 and policy in (88,89)):
        raise ValueError("Timing policies are research-only.")
    return (ct.c_int*9)(*size,*out,LEVELS.index(level),policy,depth,mode!="S",mode=="H")


def session(dll,hwnd,pid,size,out,mode,level,policy=2,depth=1,observe=None,flips=False,verify=False,interactive=False,fixture=False):
    config=configuration(size,out,mode,level,policy,depth)
    if verify:
        if mode!="S" or level!="monitor" or out!=(1920,1080) or not 256<=policy<280 or policy%4==1:
            raise ValueError("Diagnostic replay requires a 1080p GPU scaler.")
        config[8]=78
    elif flips and mode=="S":
        config[8]=77
    shader,net=paths(mode)
    if 256<=policy<280 and policy%4>=2:
        shader=str(HERE.parent/"phase78a/easu.hlsl")
    rows=np.zeros((512,10)) if level in ("async","blocking") else None
    summary=(ct.c_double*2)()
    counts=(ct.c_double*2)()
    errors=[]
    def run():
        try:
            start=dll.interactive63 if interactive else dll.start63
            if fixture:
                if interactive or level!="monitor":
                    raise ValueError("Fixture requires guarded monitor mode")
                start=dll.fixture79
                start.argtypes=dll.start63.argtypes
                start.restype=ct.c_char_p
            err=start(hwnd,pid,config,shader,net,None if rows is None else rows.ctypes.data,summary)
            if err:
                errors.append(RuntimeError(err.decode(errors="replace")))
        except Exception as exc:
            errors.append(exc)
    thread=threading.Thread(target=run)
    thread.start()
    try:
        while thread.is_alive() and not dll.state63(counts):
            thread.join(.025)
        if thread.is_alive():
            if observe:
                observe(thread)
            else:
                previous=time.monotonic()
                last=list(counts)
                while thread.is_alive():
                    thread.join(2)
                    if level=="monitor" and thread.is_alive():
                        dll.state63(counts)
                        t=time.monotonic()
                        print("Dequeues/s %.1f | submissions/s %.1f"%tuple((v-u)/(t-previous) for u,v in zip(last,counts)))
                        previous,last=t,list(counts)
    finally:
        dll.stop63()
        thread.join()
    if errors:
        raise errors[0]
    if rows is not None:
        return dict(rows=rows[:int(summary[0])].tolist(),lost=int(summary[1]))
    if level=="monitor":
        dll.state63(counts)
        return dict(session_dequeues=int(counts[0]),session_submissions=int(counts[1]))
    return {}


def interactive(level):
    rows=nb.listing(windows)
    n=int(input("Window number: "))
    if not 1<=n<=len(rows):
        raise ValueError("Invalid selection")
    hwnd,pid,title,size=rows[n-1]
    if size not in SIZES:
        raise ValueError("Supported client sizes: "+", ".join(map(nb.dims,SIZES)))
    out=nb.output_size(size,nb.client_size(hwnd,monitor=True))
    if out[0]<=size[0] or out[1]<=size[1]:
        print("Native bypass. No enlargement available.")
        return
    choices=list(MODES) if size==(1280,720) and out==(1920,1080) else ["S"]
    last=PREF.read_text().strip() if PREF.exists() else "S"
    if last not in choices:
        last="S"
    mode=last
    if len(choices)>1:
        for i,key in enumerate(choices,1):
            print(i,MODES[key],"(experimental)" if key!="S" else "")
        i=int(input(f"Mode [{choices.index(last)+1}]: ") or choices.index(last)+1)
        if not 1<=i<=len(choices):
            raise ValueError("Invalid mode")
        mode=choices[i-1]
    dll=build()
    if windows.identity(hwnd)!=pid or nb.client_size(hwnd)!=size:
        raise ValueError("Window changed. Select it again.")
    if len(choices)>1:
        PREF.write_text(mode)
    print(f"{title} | {nb.dims(size)} -> {nb.dims(out)} | {MODES[mode]} | {level} | Ctrl+Alt+F10 to exit")
    session(dll,hwnd,pid,size,out,mode,level,interactive=True)


if __name__=="__main__":
    try:
        if sys.argv[1]=="research63":
            from bench63 import main
            main()
        else:
            interactive(sys.argv[1])
    except (EOFError,KeyboardInterrupt):
        sys.exit(130)
    except (RuntimeError,OSError,ValueError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
