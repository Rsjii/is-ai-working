import json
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
        for name in ("situations", "incidents", "fixes", "profiles"):
            shutil.copytree(ROOT / name, self.root / name)
        for name in ("README.md", "TESTS.md", "STATS.md", "index.json"):
            shutil.copy(ROOT / name, self.root)

    def test_repo_is_valid_and_current(self):
        self.assertEqual(b.build(check=True), [])

    def test_bad_incident_is_named(self):
        (self.root / "incidents" / "bad.md").write_text(
            "---\ntitle: X\nevidence: rumour\nfamily: chaos\ntests: IAW-9999\nsource: http://x\n---\n", encoding="utf-8")
        errors = "\n".join(b.build(self.root))
        for part in ("bad.md: missing 'date'", "evidence must be one of", "family must be one of", "no test IAW-9999",
                     "source must be an https link", "missing section"):
            self.assertIn(part, errors)

    def test_a_new_test_needs_a_rebuild_and_shows_up_everywhere(self):
        src = self.root / "situations" / "agents" / "duplicate-action" / "delivered-twice.toml"
        copy = src.with_name("delivered-twice-copy.toml")
        copy.write_text(src.read_text(encoding="utf-8").replace("delivered-twice\"", "delivered-twice-copy\"")
                        .replace('code = "IAW-0002"', 'code = "IAW-0999"'), encoding="utf-8")
        self.assertTrue(any("out of date" in e for e in b.build(self.root, check=True)))
        self.assertEqual(b.build(self.root), [])
        self.assertIn("IAW-0999", (self.root / "TESTS.md").read_text(encoding="utf-8"))
        self.assertIn("IAW-0999", [t["code"] for t in json.loads((self.root / "index.json").read_text(encoding="utf-8"))])
        self.assertNotIn("IAW-0999", (self.root / "README.md").read_text(encoding="utf-8"))  # numbers only, no list

    def test_a_taken_code_is_refused(self):
        src = self.root / "situations" / "agents" / "duplicate-action" / "delivered-twice.toml"
        src.with_name("dup.toml").write_text(src.read_text(encoding="utf-8").replace("delivered-twice\"", "dup\""),
                                             encoding="utf-8")
        self.assertTrue(any("already used" in e for e in b.build(self.root)))


if __name__ == "__main__":
    unittest.main()
