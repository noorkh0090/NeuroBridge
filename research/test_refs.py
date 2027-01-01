import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import refs


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        sample = self.root / "example"
        sample.mkdir()
        file = sample / "src"
        file.write_bytes(b"known")
        self.archive = self.root / "repo.zip"
        with zipfile.ZipFile(self.archive, "w") as z:
            z.write(file, "repo/src")
        self.entry = dict(destination="repo/repo", key_files={"src": refs.digest(file)},
                          tree_sha256=refs.tree(sample), archive="repo.zip",
                          archive_sha256=refs.digest(self.archive))

    def test_dry_restore_and_local_edits(self):
        dest = self.root / "repo/repo"
        self.assertIn("would", refs.restore(self.root, self.entry, True))
        self.assertFalse(dest.exists())
        self.assertEqual(refs.restore(self.root, self.entry), "restored")
        self.assertEqual(refs.status(self.root, self.entry, True), "verified")
        (dest/"extra").touch()
        self.assertEqual(refs.status(self.root, self.entry, True), "tree changed")
        (dest/"src").write_text("mine")
        self.assertEqual(refs.restore(self.root, self.entry), "key changed")
        self.assertEqual((dest/"src").read_text(), "mine")
        (dest/"src").unlink()
        self.assertEqual(refs.restore(self.root, self.entry), "incomplete")

    def test_pinned_download(self):
        data = self.archive.read_bytes()
        self.archive.unlink()
        self.entry.update(repository="owner/name", commit="a"*40,
                          restore_url="https://codeload.github.com/owner/name/zip/"+"a"*40)
        with patch("refs.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = BytesIO(data)
            self.assertEqual(refs.restore(self.root, self.entry), "restored")
            opener.return_value.open.assert_called_once_with(self.entry["restore_url"], timeout=30)

    def test_invalid_archive(self):
        self.archive.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            refs.restore(self.root, self.entry)
        for path in ("../bad", "C:/bad", "d\\bad", "x:ads", "/root", "aux.txt", "src"):
            with zipfile.ZipFile(self.archive, "w") as z:
                z.writestr("repo/"+path, b"wrong")
            self.entry["archive_sha256"] = refs.digest(self.archive)
            with self.assertRaises(ValueError):
                refs.restore(self.root, self.entry)
            self.assertFalse((self.root/"repo").exists())

    def test_missing_root_and_unpinned(self):
        self.archive.unlink()
        self.assertEqual(refs.restore(self.root, self.entry), "manual recovery required")
        self.assertEqual(refs.restore(self.root/"absent", self.entry), "root unavailable")

    def test_registry(self):
        rows = json.loads((refs.HERE/"references.lock.json").read_text())["projects"]
        self.assertEqual(len({e["id"] for e in rows}), len(rows))
        for e in rows:
            refs.safe(e["destination"])
            self.assertRegex(e["tree_sha256"], "^[a-f0-9]{64}$")
            if e["restore_url"]:
                self.assertTrue(e["archive_matches"])
                self.assertIn(e["commit"], e["restore_url"])
