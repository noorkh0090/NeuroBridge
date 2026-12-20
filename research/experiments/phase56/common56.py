"""Build the isolated D3D12 harness. No device work on import."""
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import openvino as ov

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "phase55"))
from suite55 import check, watchdog, distribution, LIB

BUILD = ROOT / "build/research56"
MODEL = ROOT / "artifacts/espcn_x2/espcn-x2.onnx"
Row = ct.c_double*14


def build():
    pin = json.loads(MODEL.with_name("provenance.json").read_text())["sha256"]
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != pin:
        raise ValueError("ESPCN hash mismatch")
    subprocess.run(["cmake", "-S", HERE, "-B", BUILD, "-A", "x64",
                    f"-DOpenVINO_DIR={LIB.parent / 'cmake'}"], check=True)
    subprocess.run(["cmake", "--build", BUILD, "--config", "Release"], check=True)
    with os.add_dll_directory(str(LIB)):
        dll = ct.CDLL(str(BUILD / "Release/resident56.dll"))
    for name in ("compile56", "init56", "device56", "produce56", "compose56", "reap56", "snapshot56"):
        getattr(dll, name).restype = ct.c_char_p
    dll.host56.restype = ct.c_char_p
    dll.host56.argtypes = [ct.c_int, ct.c_void_p, ct.POINTER(ct.c_double)]
    dll.snapshot56.argtypes = [ct.c_int]+[ct.c_void_p]*4
    dll.memory56.restype = ct.c_size_t
    dll.clock56.restype = ct.c_double
    dll.cancel55.restype = dll.close56.restype = None
    check(dll.compile56(str(HERE / "pipeline.hlsl")))
    return dll, pin
