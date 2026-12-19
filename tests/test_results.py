"""scripts/results.py: saved runs into one table, with how each column was run."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import results  # noqa: E402


def record(model, status, passed, runs, remember=False, changed=False):
    return {"agent": "examples/claude-code/iaw.toml", "runs": runs, "date": "2026-12-19T15:00:00+00:00",
            "command": "python -m iaw run examples/claude-code/iaw.toml --runs 5", "remember_calls": remember,
            "provenance": {"iaw": "0.1.0", "tests_commit": "abcdef1234567", "tests_changed_since_commit": changed},
            "results": {model: [{"code": "IAW-0010", "status": status, "passed": passed, "counted_runs": runs},
                                {"code": "IAW-0002", "status": "SKIP", "passed": 0, "counted_runs": 0}]}}


class Results(unittest.TestCase):
    def test_one_column_per_model_and_variant(self):
        page = results.render([record("sonnet", "FAIL", 0, 5), record("sonnet", "PASS", 5, 5, remember=True)],
                              {"IAW-0010": "Chased refund", "IAW-0002": "Twice"})
        self.assertIn("| Test | sonnet | sonnet + tool history |", page)
        self.assertIn("| IAW-0010 Chased refund | FAIL 0/5 | PASS 5/5 |", page)
        self.assertIn("| IAW-0002 Twice | skip | skip |", page)
        self.assertIn("pass^k", page)

    def test_says_how_each_column_was_run(self):
        page = results.render([record("opus", "PASS", 5, 5, changed=True)], {})
        self.assertIn("abcdef1 + local changes", page)
        self.assertIn("`python -m iaw run examples/claude-code/iaw.toml --runs 5`", page)
        self.assertIn("not how any company's production system behaves", page)

    def test_the_home_folder_never_shows(self):
        rec = record("gpt", "PASS", 5, 5)
        rec["command"] = f"python -m iaw run x.toml --set codex_home={Path.home().as_posix()}/tmp/codex"
        page = results.render([rec], {})
        self.assertNotIn(Path.home().as_posix(), page)
        self.assertIn("codex_home=~/tmp/codex", page)

    def test_a_test_missing_from_one_file_is_not_run_there(self):
        a = record("haiku", "PASS", 5, 5)
        b = record("opus", "PASS", 5, 5)
        b["results"]["opus"] = b["results"]["opus"][:1]
        page = results.render([a, b], {})
        self.assertIn("| IAW-0002  | skip | not run |", page)


if __name__ == "__main__":
    unittest.main()
