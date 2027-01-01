"""Materialize verified upstream files only in a private, ignored build directory."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import urllib.parse
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = ROOT / "build/v67"
DEST = ROOT / "build/valar80c"
REV = "b863090801b4a2d0e405b6c7ca2c980de610d547"


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        if not response.url.startswith("https://"):
            raise ValueError("Expected HTTPS")
        return response.read()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def safe(name):
    p = PurePosixPath(name)
    if not p.parts or p.is_absolute() or ".." in p.parts or ":" in name or "\\" in name:
        raise ValueError(name)
    return p


def materialize():
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = DEST/"upstream.json"
    tree = (manifest.read_bytes() if manifest.exists() else
            fetch(f"https://api.github.com/repos/GameTechDev/VALAR/git/trees/{REV}?recursive=1"))
    obj = json.loads(tree)
    if obj["sha"] != REV or obj["truncated"]:
        raise ValueError("Incorrect VALAR revision")
    if not manifest.exists():
        manifest.write_bytes(tree)
    entries = obj["tree"]
    for e in entries:
        if e["type"] != "blob":
            continue
        rel = safe(e["path"])
        target = DEST/"source"/rel
        if target.is_file() and blob(target.read_bytes()) == e["sha"]:
            continue
        cached = CACHE/rel
        data = cached.read_bytes() if cached.is_file() else b""
        if blob(data) != e["sha"]:
            print("Fetching upstream",rel,flush=True)
            url = "https://raw.githubusercontent.com/GameTechDev/VALAR/"+REV+"/"
            data = fetch(url + urllib.parse.quote(str(rel)))
        if blob(data) != e["sha"]:
            raise ValueError("Invalid Git blob: "+str(rel))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for name, spec in json.loads((HERE/"packages.json").read_text()).items():
        slug = name.lower()+".nupkg"
        file = CACHE/slug
        if not file.exists():
            file = DEST/slug
        if not file.exists():
            data = fetch(spec["url"])
            if hashlib.sha256(data).hexdigest()!=spec["sha256"]:
                raise ValueError("Download mismatch: "+name)
            file.write_bytes(data)
        if hashlib.sha256(file.read_bytes()).hexdigest()!=spec["sha256"]:
            raise ValueError("Package mismatch: "+name)
        package = DEST/"source/Packages"/(name+"."+spec["url"].split("/")[-2])
        with zipfile.ZipFile(file) as z:
            for f in z.namelist():
                safe(f)
            z.extractall(package)
    (DEST/"prepared").write_text(REV)


if __name__ == "__main__":
    materialize()
