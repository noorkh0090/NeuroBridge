"""Restore Intel's pinned native dependencies from NuGet into a disposable build."""
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET
import hashlib, json, os, shutil, zipfile

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT/"build/v67"
MS = next(Path(os.environ["ProgramFiles"]).glob("Microsoft Visual Studio/18/*/MSBuild/Current/Bin/MSBuild.exe"))


def restore():
    src = Path(os.getenv("NB_INTEL", "D:/Intel Projects"))/"VALAR-main/VALAR-main"
    if not DEST.exists():
        shutil.copytree(src, DEST)
    manifest = {}
    for package in ET.parse(DEST/"ModelViewer/packages.config").getroot():
        name, ver = package.get("id"), package.get("version")
        slug = name.lower()
        url = f"https://api.nuget.org/v3-flatcontainer/{slug}/{ver}/{slug}.{ver}.nupkg"
        with urlopen(url, timeout=35) as resp:
            if not resp.url.startswith("https://api.nuget.org/"):
                raise ValueError(resp.url)
            data = resp.read()
        path = DEST/(slug+".nupkg")
        path.write_bytes(data)
        with zipfile.ZipFile(path) as z:
            meta = ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".nuspec"))))
            if meta.findtext(".//{*}id").lower()!=slug or meta.findtext(".//{*}version")!=ver:
                raise ValueError("Package identity mismatch")
            z.extractall(DEST/"Packages"/(name+"."+ver))
        manifest[name] = dict(url=url,sha256=hashlib.sha256(data).hexdigest())
        print(name,ver,flush=True)
    (DEST/"origins.json").write_text(json.dumps(manifest,indent=2)+"\n")


if __name__=="__main__":
    restore()
