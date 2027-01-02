"""Patch a second private copy of the pinned VALAR checkout. Never edit 80C binaries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase80c"))
import compile80c as prev
import upstream80c as pin
from suite80c import base

DEST = pin.ROOT/"build/valar80d"
APP = DEST/"source"
EXE = APP/prev.EXE.relative_to(prev.APP)


def prepare(dest=DEST):
    # Start from the upstream blobs, including unmodified versions of 80C edits.
    app=dest/"source"
    marker=dest/"prepared"
    if marker.exists() and marker.read_text()==pin.REV:
        return
    prev.build()
    tree=json.loads((pin.DEST/"upstream.json").read_bytes())
    if tree["sha"]!=pin.REV or tree["truncated"]:
        raise ValueError("Unknown VALAR source")
    for entry in tree["tree"]:
        if entry["type"]!="blob":
            continue
        rel=pin.safe(entry["path"])
        src=pin.DEST/"original"/rel
        if not src.exists():
            src=prev.APP/rel
        if pin.blob(src.read_bytes())!=entry["sha"]:
            raise ValueError("Mismatched cached source: "+str(rel))
        (app/rel).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,app/rel)
    shutil.copytree(prev.APP/"Packages",app/"Packages",dirs_exist_ok=True)
    marker.write_text(pin.REV)


def put(path, data):
    if not path.exists() or path.read_bytes()!=data:
        path.write_bytes(data)


def fused_shader(name, defines):
    path=APP/"Core/Shaders/AoPrepareDepthBuffers1CS.hlsl"
    template=path.read_text()
    tag="[RootSignature(SSAO_RootSig)]"
    if template.count(tag)!=1 or template.count("groupshared float g_CacheW[256];")!=1:
        raise ValueError("Unknown VALAR depth kernel")
    source=template.replace(tag,'#include "Fused80.hlsli"')
    source=source.rstrip().removesuffix("}")+"    exportDepth(Gid.xy, GTid.xy);\n}\n"
    if "RATE" in defines:
        source=source.replace("float ZMagic;","float ZMagic; uint NbRate; uint NbCut;")
    path=DEST/(name+".hlsl")
    put(path,("".join("#define "+item+"\n" for item in defines)+source).encode())
    shader(name,"cs_6_2",path)


def shader(name, profile, path=None):
    dxc=sorted(Path(os.environ["ProgramFiles(x86)"]).glob("Windows Kits/10/bin/*/x64/dxc.exe"))[-1]
    tmp=DEST/(name+".tmp")
    subprocess.run([dxc,"-I",APP/"Core/Shaders","-I",DEST,"-I",HERE,"-T",profile,"-HV","2018","-E","main",
                    "-O3","-Vn",name,"-Fh",tmp,path or HERE/(name+".hlsl")],check=True)
    put(APP/"Core"/(name+".h"),tmp.read_bytes())


def weights():
    model=json.loads((HERE/"gain.json").read_text())
    lines=[]
    for key in ("stem","bias","head"):
        data=model[key]
        if key=="stem":
            data=[k for row in data for k in row]
        lines.append(f'static const float {key}80[{len(data)}]={{'+
                     ','.join(f'{v}f' for v in data)+'};')
    lines.append(f'static const float fixed80={model["fixed"]}f;')
    put(DEST/"weights80.h",("\n".join(lines)+"\n").encode())


def build():
    prepare()
    weights()
    root=Path(base.launch.ov.__file__).parent
    dll=base.native_tools.configure(HERE,DEST/"lane",root/"cmake")
    subprocess.run(["cmake","--build",dll,"--config","Release","--parallel","1"],check=True)
    fused_shader("Fused80",[])
    fused_shader("Local80",["GPU_ONLY"])
    fused_shader("Rate80",["RATE","RATE_ONLY"])
    shader("Depth80","cs_6_2")
    shader("Gpu80","cs_6_2")
    shader("Learned80","ps_6_2")
    shader("Fixed80","ps_6_2")
    shader("Calibrate80","ps_6_2")
    for header in ("early.hpp","timing.hpp","adaptive.hpp","budget.hpp"):
        put(APP/"Core"/header,(HERE/header).read_bytes())
    from adapter import extend
    prev.build(DEST,lambda app:extend(app,dll/"Release"))
    return dict(app=APP,exe=EXE,extra={"PATH":os.pathsep.join(
        (str(dll/"Release"),str(root/"libs"),os.environ["PATH"]))})


if __name__=="__main__":
    build()
