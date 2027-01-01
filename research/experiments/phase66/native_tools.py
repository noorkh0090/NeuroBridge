"""Read-only discovery for the private D3D12 sample and its OpenVINO DLLs."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import winreg


def roots():
    pf=Path(os.environ["ProgramFiles(x86)"])
    locator=Path(shutil.which("vswhere.exe") or pf/"Microsoft Visual Studio/Installer/vswhere.exe")
    vs=[]
    if locator.is_file():
        out=subprocess.check_output([locator,"-products","*","-requires","Microsoft.Component.MSBuild",
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64","-property","installationPath","-utf8"],
            encoding="utf-8-sig")
        vs.extend(Path(line) for line in out.splitlines() if line)
    if os.getenv("VSINSTALLDIR"):
        vs.append(Path(os.environ["VSINSTALLDIR"]))
    ms=shutil.which("MSBuild.exe")
    if ms:
        vs.extend(p for p in Path(ms).parents if (p/"VC/Tools/MSVC").is_dir())
    for parent in (Path(os.environ["ProgramFiles"]),pf):
        vs.extend((parent/"Microsoft Visual Studio").glob("*/*"))
    kits=[pf/"Windows Kits/10"]
    if os.getenv("WindowsSdkDir"):
        kits.insert(0,Path(os.environ["WindowsSdkDir"]))
    for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows Kits\Installed Roots",
                                0,winreg.KEY_READ|view) as key:
                kits.insert(0,Path(winreg.QueryValueEx(key,"KitsRoot10")[0]))
        except FileNotFoundError:
            continue
    return locator.is_file(),list(dict.fromkeys(vs)),list(dict.fromkeys(kits))


def discover():
    found,vs,kits=roots()
    tools=[]
    for root in vs:
        ms=root/"MSBuild/Current/Bin/MSBuild.exe"
        for major,toolset in [(18,"v145"),(17,"v143")]:
            targets=root/f"MSBuild/Microsoft/VC/v{major}0/Platforms/x64/PlatformToolsets/{toolset}"
            if ms.is_file() and targets.is_dir() and any(root.glob("VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe")):
                tools.append((major,root,toolset,ms))
    versions=[]
    for root in kits:
        for header in root.glob("Include/10.*/um/d3d12.h"):
            v=header.parents[1].name
            required=[f"Include/{v}/um/Windows.h",f"Include/{v}/ucrt/stdio.h",f"Lib/{v}/ucrt/x64/ucrt.lib",
                      f"bin/{v}/x64/rc.exe",*(f"Lib/{v}/um/x64/{x}.lib" for x in ("d3d12","dxgi","d3dcompiler"))]
            if all((root/f).is_file() for f in required):
                versions.append(v)
    best=max(tools,key=lambda t:t[0],default=None)
    sdk=max(versions,key=lambda s:tuple(map(int,s.split("."))),default=None)
    evidence=dict(vswhere=found,msbuild=any((r/"MSBuild/Current/Bin/MSBuild.exe").is_file() for r in vs),
                  compiler=any(any(r.glob("VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe")) for r in vs),
                  toolset=best[2] if best else None,sdk=sdk,cmake=bool(shutil.which("cmake")))
    return evidence,best


def require():
    evidence,tools=discover()
    if not tools or not evidence["sdk"] or not evidence["cmake"]:
        raise FileNotFoundError(f"Need MSBuild, x64 MSVC, Windows SDK and CMake. Found {evidence}")
    return (*tools,evidence["sdk"])


def configure(source,build,ov,*,locate_only=False):
    major,root,toolset,_,sdk=require()
    generator={18:"Visual Studio 18 2026",17:"Visual Studio 17 2022"}[major]
    # Preserve previous caches and binaries. Key by installation, SDK and source paths.
    key=hashlib.sha256(str((root,source,ov,sdk,toolset)).encode()).hexdigest()[:12]
    target=build.with_name(build.name+"-"+key)
    if locate_only:
        return target
    subprocess.run(["cmake","-S",source,"-B",target,"-G",generator,"-T",toolset,"-A","x64",
                    f"-DCMAKE_GENERATOR_INSTANCE={root}",f"-DCMAKE_SYSTEM_VERSION={sdk}",
                    f"-DOpenVINO_DIR={ov}"],check=True)
    return target
