"""Read-only inventory and explicit, content-locked ZIP recovery. Python 3.11+."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
ROOTS = {"intel": Path("D:/Intel Projects"), "refs": Path("D:/NeuroBridge References"),
         "local": HERE.parent / "NPU&&GPU"}
LIMIT = 4 * 1024**3


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def safe(name):
    parts = name.split("/")
    if any(p in ("", ".", "..") or p.rstrip(". ") != p or
           re.search(r'[\\:*?"<>|\x00-\x1f]', p) or PureWindowsPath(p).is_reserved()
           for p in parts):
        raise ValueError(f"Unsafe path {name!r}")
    return parts


def child(root, name):
    for part in safe(name):
        root = root / part
        if root.is_symlink() or (root.exists() and
                getattr(root.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"Link or reparse point: {part}")
    return root


def tree(path):
    files = {}
    for folder, dirs, names in os.walk(path, onerror=raise_error):
        for name in dirs + names:
            child(Path(folder), name)
        for name in names:
            p = Path(folder) / name
            files[p.relative_to(path).as_posix()] = digest(p)
    manifest = "".join(k + "\0" + files[k] + "\n" for k in sorted(files))
    return hashlib.sha256(manifest.encode()).hexdigest()


def raise_error(error):
    raise error


def status(root, entry, full=False):
    if not root.is_dir():
        return "root unavailable"
    folder = child(root, entry["destination"])
    if not folder.exists():
        return "missing"
    if not folder.is_dir():
        return "invalid destination"
    for name, expected in entry["key_files"].items():
        p = child(folder, name)
        if not p.is_file():
            return "incomplete"
        if digest(p) != expected:
            return "key changed"
    if full:
        archive = entry.get("archive")
        if archive:
            p = child(root, archive)
            if p.exists() and digest(p) != entry["archive_sha256"]:
                return "archive changed"
        return "verified" if tree(folder) == entry["tree_sha256"] else "tree changed"
    return "key OK"


def unpack(path, stage, entry):
    with zipfile.ZipFile(path) as z:
        if len(z.filelist) > 100000 or sum(i.file_size for i in z.filelist) > LIMIT:
            raise ValueError("Archive exceeds limits")
        plan = {}
        seen = set()
        wrapper = None
        for info in z.infolist():
            parts = safe(info.orig_filename.removesuffix("/"))
            if "/" in entry["destination"]:
                wrapper = wrapper or parts[0]
                if parts.pop(0) != wrapper:
                    raise ValueError("Multiple archive roots")
            kind = stat.S_IFMT(info.external_attr >> 16)
            # R11 Windows ZIP extraction stores a link target as ordinary text.
            # Never follow or create links, even for an approved inert member.
            if kind == stat.S_IFLNK and "/".join(parts) in entry.get("plain_link_files", ()):
                kind = stat.S_IFREG
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or info.flag_bits & 1:
                raise ValueError("Link, special or encrypted member")
            key = "/".join(parts).casefold()
            if key in seen or (not key and not info.is_dir()):
                raise ValueError("Invalid or duplicate member")
            seen.add(key)
            if not info.is_dir():
                plan[info] = stage.joinpath(*parts)
        for info, target in plan.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    if tree(stage) != entry["tree_sha256"]:
        raise ValueError("Content differs from locked snapshot")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected upstream redirect")


def restore(root, entry, dry=False):
    state = status(root, entry)
    if state != "missing":
        return state
    if entry.get("archive_matches") is False:
        return "manual recovery required"
    dest = child(root, entry["destination"])
    archive = child(root, entry["archive"]) if entry.get("archive") else None
    if archive and archive.is_file() and archive.suffix == ".zip":
        if digest(archive) != entry["archive_sha256"]:
            raise ValueError("Local archive checksum mismatch")
        url = None
    else:
        url = entry.get("restore_url")
        if not url:
            return "manual recovery required"
        expected = f"https://codeload.github.com/{entry['repository']}/zip/{entry['commit']}"
        if url != expected or not re.fullmatch(r"[\w.-]+/[\w.-]+", entry["repository"]) or not re.fullmatch("[0-9a-f]{40}", entry["commit"]):
            raise ValueError("Invalid upstream pin")
    if dry:
        return f"would restore from {url or archive.name}"
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage = Path(temp) / "tree"
        stage.mkdir()
        if url:
            archive = stage.parent / "download.zip"
            opener = urllib.request.build_opener(NoRedirect())
            with opener.open(url, timeout=30) as src, archive.open("xb") as dst:
                while chunk := src.read(1024**2):
                    if dst.tell() + len(chunk) > LIMIT:
                        raise ValueError("Download exceeds limit")
                    dst.write(chunk)
        unpack(archive, stage, entry)
        child(root, entry["destination"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            raise FileExistsError("Destination appeared during restore")
        stage.rename(dest)  # Windows rename refuses an existing destination.
    return "restored"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "status", "verify", "missing", "restore"))
    parser.add_argument("id", nargs="?", type=str.upper)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    entries = json.loads((HERE / "references.lock.json").read_text(encoding="utf-8"))["projects"]
    if args.id:
        entries = [e for e in entries if e["id"] == args.id]
        if not entries:
            parser.error("Unknown reference ID")
    failures = 0
    for e in entries:
        key = e["root"]
        root = Path(os.environ.get("NB_REFS_" + key.upper(), ROOTS[key]))
        try:
            result = (restore(root, e, args.dry_run) if args.action == "restore"
                      else status(root, e, args.action == "verify"))
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, EOFError) as ex:
            result = str(ex)
        if result == "root unavailable":
            result += f" ({root}, connect drive or set NB_REFS_{key.upper()})"
        ok = result in ("key OK", "verified", "restored") or result.startswith("would restore")
        failures += int(not ok)
        if args.action != "missing" or not ok:
            print(e["id"], e["name"], result, e["revision_status"] if args.action == "list" else "", flush=True)
    print(len(entries), "checked,", failures, "need attention")
    return int(bool(failures) and args.action in ("verify", "restore"))


if __name__ == "__main__":
    raise SystemExit(main())
