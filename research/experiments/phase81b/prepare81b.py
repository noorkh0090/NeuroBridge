"""Fetch only the pinned platformer and a portable, checksum-verified Windows runner."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = ROOT/"build/phase81b"
PROJECT = CACHE/"source/3d/platformer"
REV = "52e30044658448149b04e8f69b475eebbfbd8f6e"
NAME = "Godot_v4.4.1-stable_win64.exe"
SHA = ("266978b803f7532edc69bdd5d8c4fdced0ea97aef1224a8879616398a2559e13"
       "5520e186add06b532aa92bdfeecf6ac024634024de4b3abd69f6c34e6d6d0563")
ENGINE = CACHE/NAME


def source(entry):
    key, digest = entry
    path = CACHE/"source"/key
    if not path.resolve().is_relative_to((CACHE/"source").resolve()):
        raise ValueError(key)
    if path.exists():
        data = path.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/godotengine/godot-demo-projects/{REV}/{key}"
        with urlopen(url, timeout=25) as r:
            data = r.read(8 << 20)
    if hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()!=digest:
        raise ValueError(f"Unexpected upstream blob {key}")
    if not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open("xb") as f:
            f.write(data)


def prepare():
    CACHE.mkdir(exist_ok=True,parents=True)
    archive=CACHE/(NAME+".zip")
    if archive.exists():
        blob=archive.read_bytes()
    else:
        url=f"https://github.com/godotengine/godot/releases/download/4.4.1-stable/{NAME}.zip"
        with urlopen(url,timeout=60) as response:
            blob=response.read(80<<20)
    if hashlib.sha512(blob).hexdigest()!=SHA:
        raise ValueError("Unexpected Godot 4.4.1 archive")
    if not archive.exists():
        archive.write_bytes(blob)
    with ZipFile(io.BytesIO(blob)) as z:
        exe=z.read(NAME)
    if ENGINE.exists() and ENGINE.read_bytes()!=exe:
        raise ValueError("Modified portable executable")
    if not ENGINE.exists():
        ENGINE.write_bytes(exe)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(source,json.loads((HERE/"source.json").read_bytes()).items()))
    print("Verified Godot and the upstream Platformer 3D sources")


if __name__=="__main__":
    prepare()
