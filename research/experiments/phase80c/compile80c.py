"""Apply checked integration edits to a disposable copy, never to the reference tree."""
from upstream80c import DEST, REV, materialize
import os
from pathlib import Path
import subprocess

APP = DEST/"source"
EXE = APP/"Build/x64/Release/Output/ModelViewer/ModelViewer.exe"


def edit(name,*changes, dest=DEST):
    file = dest/"source"/name
    original = dest/"original"/name
    if not original.exists():
        original.parent.mkdir(parents=True,exist_ok=True)
        original.write_bytes(file.read_bytes())
    data = original.read_bytes().decode("latin1").replace("\r\n","\n")
    for before,after in changes:
        if data.count(before)!=1:
            raise ValueError(f"{name} expected one {before!r}, got {data.count(before)}")
        data = data.replace(before,after)
    if file.read_bytes()!=data.encode("latin1"):
        file.write_bytes(data.encode("latin1"))


def build(dest=DEST, extend=None):
    from functools import partial
    from patch import integrate
    app = dest/"source"
    stamp = dest/"prepared"
    if not (app/"Packages").is_dir() or not stamp.exists() or stamp.read_text()!=REV:
        if dest!=DEST:
            raise RuntimeError("Prepare the private host tree first")
        materialize()
    vs = Path(os.environ["ProgramFiles(x86)"])/"Microsoft Visual Studio/Installer/vswhere.exe"
    ms = subprocess.check_output([vs,"-latest","-products","*","-requires","Microsoft.Component.MSBuild",
                                  "-find","MSBuild/Current/Bin/MSBuild.exe"],text=True).strip()
    patch = partial(edit,dest=dest)
    patch("PropertySheets/Desktop.props",("<FxCompile>", "<FxCompile><AdditionalOptions>-HV 2018 %(AdditionalOptions)</AdditionalOptions>"))
    integrate(patch,app)
    if extend:
        extend(app)
    subprocess.run([ms,app/"ModelViewer/ModelViewer.sln","/p:Platform=Windows","/p:Configuration=Release",
                    "/p:PlatformToolset=v145","/p:WindowsTargetPlatformVersion=10.0","/v:q","/m:1"],
                   check=True,env=dict(os.environ,_CL_="/WX- /MP4"))
    if not (app/EXE.relative_to(APP)).is_file():
        raise RuntimeError("Missing VALAR executable")


if __name__=="__main__":
    build()
