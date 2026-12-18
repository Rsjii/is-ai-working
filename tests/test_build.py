import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build as b  # noqa: E402


class Build(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        for name in ("cases", "parts", "problems"):
            shutil.copytree(ROOT / name, self.root / name)
        shutil.copy(ROOT / "README.md", self.root)

    def test_repo_is_valid_and_current(self):
        self.assertEqual(b.build(check=True), [])

    def test_bad_case_is_named(self):
        (self.root / "cases" / "bad.md").write_text("---\ntitle: X\nverdict: Great\nsource: http://x\n---\n", encoding="utf-8")
        errors = "\n".join(b.build(self.root))
        for part in ("bad.md: missing 'company'", "verdict must be one of", "source must be an https link", "missing section"):
            self.assertIn(part, errors)

    def test_new_case_needs_a_rebuild(self):
        src = next(p for p in (self.root / "cases").glob("*.md") if not p.name.startswith("_"))
        shutil.copy(src, self.root / "cases" / "zz-copy.md")
        self.assertTrue(any("out of date" in e for e in b.build(self.root, check=True)))
        self.assertEqual(b.build(self.root), [])
        self.assertIn("zz-copy.md", (self.root / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
