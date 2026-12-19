"""update: unpack only the library from an archive, refuse unsafe entries, keep the old copy on a bad archive."""
import io
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine, update  # noqa: E402


def archive(extra=()):
    """The repo's library folders as a GitHub-style .tar.gz (one top folder), plus extra (name, bytes) entries."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for folder in update.KEEP + ("iaw",):
            for path in sorted((ROOT / folder).rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    tar.add(path, arcname=f"is-ai-working-main/{path.relative_to(ROOT).as_posix()}")
        for name, data in extra:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Update(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def write(self, data):
        path = self.dir / "lib.tar.gz"
        path.write_bytes(data)
        return str(path)

    def test_unpacks_the_library_and_nothing_else(self):
        dest = self.dir / "library"
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(update.run(self.write(archive()), dest), 0)
        self.assertEqual(len(engine.load_situations(dest / "situations")), len(engine.load_situations()))
        self.assertTrue((dest / "profiles" / "quick.toml").is_file())
        self.assertFalse((dest / "iaw").exists())  # the engine comes from pip, never from the archive

    def test_refuses_an_entry_that_leaves_the_folder(self):
        bad = archive([("is-ai-working-main/situations/../../evil.txt", b"x")])
        with self.assertRaises(SystemExit) as e:
            update.extract(bad, self.dir / "out")
        self.assertIn("unsafe", str(e.exception))
        self.assertFalse((self.dir / "evil.txt").exists())

    def test_a_bad_archive_leaves_the_old_copy(self):
        dest = self.dir / "library"
        dest.mkdir()
        (dest / "keep.txt").write_text("old", encoding="utf-8")
        broken = archive([("is-ai-working-main/situations/agents/duplicate-action/broken.toml", b'id = "x"\n')])
        with self.assertRaises(SystemExit):
            update.run(self.write(broken), dest)
        self.assertEqual((dest / "keep.txt").read_text(encoding="utf-8"), "old")

    def test_library_prefers_iaw_library_then_the_clone(self):
        with mock.patch.dict(os.environ, {"IAW_LIBRARY": str(ROOT)}):
            self.assertEqual(engine.library(), ROOT)
        with mock.patch.dict(os.environ, {"IAW_LIBRARY": str(self.dir)}):  # no situations/ there: falls back
            self.assertEqual(engine.library(), ROOT)

    def test_plain_http_is_refused(self):
        with self.assertRaises(SystemExit):
            update.fetch("http://example.com/lib.tar.gz")


if __name__ == "__main__":
    unittest.main()
