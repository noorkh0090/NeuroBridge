"""No device compilation. Validate CS 5.1 bytecode, input patch anchors and graph math."""
import ctypes as ct
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

import numpy as np
import openvino as ov
from openvino import opset1

import sample69

HERE=Path(__file__).resolve().parent


def compile_shader(fused):
    # Use the Windows compiler the renderer calls. No device or driver creation.
    ptr=ct.c_void_p
    compile_file=ct.WinDLL("d3dcompiler_47").D3DCompileFromFile
    compile_file.argtypes=[ct.c_wchar_p,ptr,ptr,ct.c_char_p,ct.c_char_p,ct.c_uint,ct.c_uint,
                           ct.POINTER(ptr),ct.POINTER(ptr)]
    macros=(ct.c_char_p*4)(b"FUSED",b"1" if fused else b"0",None,None)
    blob,err=ptr(),ptr()
    def method(obj,index,returns):
        table=ct.cast(obj,ct.POINTER(ct.POINTER(ptr)))[0]
        return ct.WINFUNCTYPE(returns,ptr)(table[index])(obj)
    try:
        hr=compile_file(str(HERE/"encoder.hlsl"),macros,None,b"encode",b"cs_5_1",1<<15,0,
                        ct.byref(blob),ct.byref(err))
        if hr<0:
            raise ValueError(ct.string_at(method(err,3,ptr)).decode() if err else hr)
        return method(blob,4,ct.c_size_t)
    finally:
        for obj in (blob,err):
            if obj:
                method(obj,2,ct.c_uint)


def check_patches():
    src=Path(os.environ.get("NB_INTEL","D:/Intel Projects"))/"VRS-DoF-master/VRS-DoF-master/Source"
    files=["Project/VRS-DoF.cpp","Rendering/DirectX/vaRenderDeviceContextDX12.cpp",
           "Rendering/DirectX/vaGPUTimerDX12.cpp","Rendering/Effects/vaDepthOfField.cpp",
           "Rendering/Effects/vaDepthOfField.h","Rendering/Shaders/vaDepthOfField.hlsl",
           "Rendering/Effects/vaASSAOLite.cpp"]
    if not src.is_dir():
        return None
    with tempfile.TemporaryDirectory() as tmp, patch.object(sample69.prepare,"SRC",Path(tmp)):
        for name in files:
            dest=Path(tmp)/name
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(src/name,dest)
        sample69.instrument(2)
        return len(files)


def graph_check():
    shape=(1,2,135,240)
    x=opset1.parameter(shape,np.float16)
    node=opset1.max_pool(x,[1,1],[1,1],[1,1],[3,3])
    model=ov.Model([node],[x])
    rng=np.random.default_rng(69)
    output=ov.Tensor(ov.Type.f16,shape)
    records=[]
    for i in range(6):
        a=(rng.random(shape)<.01*(i+1)).astype(np.float16)
        a[0,i%2,0,-1]=1
        if not model.evaluate([output],[ov.Tensor(a)]):
            raise ValueError("Graph evaluation failed")
        expected=np.lib.stride_tricks.sliding_window_view(
            np.pad(a,((0,0),(0,0),(1,1),(1,1))),(3,3),axis=(2,3)).max(axis=(-1,-2))
        actual=output.data
        errors=int(np.count_nonzero(actual!=expected))
        corrupt=actual.copy()
        corrupt[0,1,-1,0]=1-corrupt[0,1,-1,0]
        detected=int(np.count_nonzero(corrupt!=expected))
        if errors or detected!=1:
            raise ValueError("Incorrect map")
        records.append(dict(mismatches=errors,negative_detected=detected,
                            active=actual.astype(np.int32).sum(axis=(2,3))[0].tolist()))
    return dict(openvino=ov.__version__,method="Model.evaluate on synthetic binary inputs",
                shape=shape,bytes_per_map_pair=output.byte_size,frames=records)


def check():
    return dict(graph=graph_check(),patched_files=check_patches(),
                cs51_bytes={k:compile_shader(k=="fused") for k in ("producer","fused")})
