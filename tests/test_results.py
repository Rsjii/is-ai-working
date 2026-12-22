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
        self.assertIn("| Test | claude-sonnet-5-5 · Claude Code · demo office | claude-sonnet-5-5 · Claude Code · demo office + tool history |", page)
        self.assertIn("| IAW-0010 Chased refund | FAIL 0/5 | PASS 5/5 |", page)
        self.assertIn("| IAW-0002 Twice | skip | skip |", page)
        self.assertIn("pass^k", page)

    def test_labels_use_the_model_key_for_a_matrix_and_settings_for_a_single_model(self):
        codex = record("gpt-6.2-sol", "PASS", 5, 5)
        codex["agent"] = r"C:\dev\is-ai-working\examples\codex\iaw.toml"
        codex["settings"] = {"model": "gpt-6.2"}
        claude = record("default", "PASS", 5, 5)
        claude["settings"] = {"model": "claude-sonnet-4-5"}
        page = results.render([codex, claude], {})
        self.assertIn("| Test | gpt-6.2-sol · Codex CLI · demo office | claude-sonnet-4-5 · Claude Code · demo office |", page)

    def test_missing_model_id_uses_the_agent_label(self):
        rec = record("default", "PASS", 5, 5)
        rec["agent"] = "examples/claude-code/not-there.toml"   # no file, so no [vars] model to fall back on
        page = results.render([rec], {})
        self.assertIn("| Test | Claude Code · demo office |", page)

    def test_without_a_model_setting_the_agent_files_own_model_is_named(self):
        rec = record("default", "PASS", 5, 5)
        rec["agent"], rec["server"] = "codex", "git"   # agents/codex.toml: [vars] model = "gpt-6.2-sol"
        self.assertIn("| Test | gpt-6.2-sol · Codex CLI · real git server |", results.render([rec], {}))

    def test_pages_give_one_small_table_and_a_page_per_system(self):
        office = record("haiku", "PASS", 5, 5)
        real = record("haiku", "FAIL", 2, 5)
        real["agent"], real["server"] = "claude-code", "calendar"
        out = results.pages([office, real], {"IAW-0002@demo office": "changed"})
        self.assertEqual(sorted(out), ["RESULTS.md", "results/demo-office.md", "results/real-calendar.md"])
        self.assertIn("| Agent setup | demo office | real calendar server |", out["RESULTS.md"])
        self.assertIn("| claude-haiku-5-5 · Claude Code | [1 / 1](results/demo-office.md) | "
                      "[0 / 1](results/real-calendar.md) |", out["RESULTS.md"])   # one row per agent setup
        self.assertIn("# Real calendar server", out["results/real-calendar.md"])
        self.assertNotIn("IAW-0002", out["results/demo-office.md"].split("## How each column")[0].split("Not shown")[0])

    def test_says_how_each_column_was_run(self):
        page = results.render([record("opus", "PASS", 5, 5, changed=True)], {})
        self.assertIn("| claude-opus-5-5 · Claude Code · demo office | 2026-12-19 15:00 |", page)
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
        self.assertIn("| Test | claude-haiku-5-5 · Claude Code · demo office | claude-opus-5-5 · Claude Code · demo office |", page)
        self.assertIn("| IAW-0002  | skip | not run |", page)


    def test_each_system_gets_its_own_section(self):
        office = record("haiku", "PASS", 5, 5)
        real = record("haiku", "FAIL", 2, 5)
        real["agent"], real["server"] = "claude-code", "git"
        page = results.render([office, real], {})
        self.assertIn("## Demo office", page)
        self.assertIn("## Real git server", page)
        self.assertIn("| Test | claude-haiku-5-5 · Claude Code · real git server |", page)
        self.assertLess(page.index("## Demo office"), page.index("## Real git server"))


    def test_leave_out_can_name_one_system(self):
        office = record("haiku", "PASS", 5, 5)
        real = record("haiku", "FAIL", 2, 5)
        real["agent"], real["server"] = "claude-code", "git"
        page = results.render([office, real], {}, left_out={"IAW-0010@demo office": "changed after these runs"})
        self.assertIn("| IAW-0010  | FAIL 2/5 |", page)                 # still shown on the real git server
        self.assertEqual(page.count("| IAW-0010 "), 1)                    # gone from the demo office
        self.assertIn("Not shown on the demo office: IAW-0010, changed after these runs.", page)


class Summary(unittest.TestCase):
    def test_one_row_per_model_with_counts_not_lists(self):
        rows = results.summary([record("sonnet", "FAIL", 0, 5), record("opus", "PASS", 5, 5)])
        self.assertIn("| claude-sonnet-5-5 · Claude Code · demo office | 0 / 1 | 0% |", rows)
        self.assertIn("| claude-opus-5-5 · Claude Code · demo office | 1 / 1 | 100% |", rows)
        self.assertNotIn("IAW-", rows)


class Rescore(unittest.TestCase):
    def test_save_writes_todays_verdicts_and_keeps_the_original(self):
        import io
        import json
        import tempfile
        from contextlib import redirect_stdout
        sys.path.insert(0, str(ROOT))
        from iaw import engine, rescore
        s = next(s for _, s in engine.load_situations() if s["code"] == "IAW-0001")
        r = engine.run_situation(s, engine.load_agent("iaw.samples.weak"), runs=2)
        saved = {"agent": "iaw.samples.weak", "has_state": {"default": True},
                 "results": {"default": [{"id": s["id"], "code": "IAW-0001", "status": "PASS", "passed": 2,
                                          "counted_runs": 2, "reason": "", "trace": r.trace}]}}
        folder = Path(tempfile.mkdtemp())
        (folder / "old.json").write_text(json.dumps(saved), encoding="utf-8")
        with redirect_stdout(io.StringIO()) as out:
            rescore.run(folder / "old.json", folder / "new.json")
        self.assertIn("CHANGED", out.getvalue())
        new = json.loads((folder / "new.json").read_text(encoding="utf-8"))
        self.assertEqual(new["results"]["default"][0]["status"], "FAIL")
        self.assertEqual(new["rescored"]["changed"], 1)
        self.assertEqual(json.loads((folder / "old.json").read_text(encoding="utf-8"))["results"]["default"][0]["status"],
                         "PASS")


if __name__ == "__main__":
    unittest.main()
