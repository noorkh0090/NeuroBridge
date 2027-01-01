"""Reuse the three private Release builds across profiles, with clean per-run output."""
import hashlib
from functools import cache
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/f"phase{i}") for i in (69,71)]
import suite69
import suite71
from suite68 import ROOT, sample, build_probe
import sample69
import lighting
import native_tools

prepare=lighting.prepare
LIGHTS=lighting.MODES[:-1]+["no_local","no_distant","repeat"]
CACHE=ROOT/"build/phase72.json"


def instrument():
    lighting.instrument()
    src=prepare.SRC
    prepare.patch(src/lighting.FILES[0],("j<9;j++","j<11;j++"),
                  ("pass%2?8-j:j; mode71=k==8?0:k","pass%2?10-j:j; mode71=k==10?0:k"))
    key="counts71[4]=consts.DistantIBL.Enabled?1:0;"
    prepare.patch(src/lighting.FILES[3],(key,key+"""
        if(opaque71==8) consts.LocalIBL.Enabled=0;
        if(opaque71==9) consts.DistantIBL.Enabled=0;"""))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def expiry():
    # Same low/no-blur parent. Both active arms use hybrid decisions.
    sample69.instrument(2)
    prepare.patch(prepare.SRC/"Project/VRS-DoF.cpp",
                  ("j<35;j++","j<3;j++"),
                  ("int k=pass%2?34-j:j; mode69=k;",
                   "int k=pass%2?2-j:j; mode69=k==0?2:10;"),
                  ("mode69==8?1:0,lens","nb66>=0 && nb66/100%100==2?4:0,lens"))


def build(mode):
    if mode=="expiry":
        return prepare.build(instrumenter=expiry,jobs=1)
    if mode=="lighting":
        return prepare.build(instrumenter=instrument,jobs=1)
    dll=probe()
    if mode=="serial":
        app=prepare.build(instrumenter=sample.instrument,jobs=1)
        shutil.copy2(dll,app)
        shutil.copy2(HERE.parent/"phase68/probe.hlsl",app)
    else:
        subprocess.run(["cmake","--build",dll.parents[1],"--config","Release","--parallel","1",
                        "--target","encoder69"],check=True)
        app=prepare.build(instrumenter=lambda:sample69.instrument(2),jobs=1)
        shutil.copy2(dll.with_name("encoder69.dll"),app)
        shutil.copy2(HERE.parent/"phase69/encoder.hlsl",app)
    return app


probe=cache(build_probe)


def obtain(mode):
    cache=json.loads(CACHE.read_text()) if CACHE.exists() else {}
    files=["VRS-DoF.exe"]+dict(serial=["probe68.dll","probe.hlsl"],
                              async_depth=["encoder69.dll","encoder.hlsl"],lighting=[],expiry=[])[mode]
    entry=cache.get(mode)
    if entry:
        app=ROOT/entry["app"]
        if (app.resolve().is_relative_to((ROOT/"build").resolve()) and
            all((app/f).is_file() and digest(app/f)==entry["hash"][f] for f in files)):
            return app
    app=build(mode)
    cache[mode]=dict(app=str(app.relative_to(ROOT)),hash={f:digest(app/f) for f in files})
    CACHE.write_text(json.dumps(cache))
    return app


def fresh(app):
    target=Path(tempfile.mkdtemp(dir=app.parent,prefix="p72_"))
    for name in ("Media","Shaders"):
        if (app/name).exists():
            shutil.copytree(app/name,target/name)
    for file in app.iterdir():
        if file.suffix.lower() in (".exe",".dll",".hlsl",".camerastate"):
            shutil.copy2(file,target)
    return target


def install_expiry_dll(target):
    suite=suite69.suite68
    build=native_tools.configure(suite.HERE,suite.BUILD,suite.LIB.parent/"cmake")
    subprocess.run(["cmake","--build",build,"--config","Release","--parallel","1",
                    "--target","encoder69"],check=True)
    shutil.copy2(build/"Release/encoder69.dll",target)
    shutil.copy2(HERE.parent/"phase69/encoder.hlsl",target)
    return {f:digest(target/f) for f in ("encoder69.dll","encoder.hlsl")}
