"""iaw/results.py: saved runs into results.jsonl (schemaVersion 1) and summary.json."""
import io
import json
import shutil
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from iaw import engine, results

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "results" / "sample" / "runs"
DIMENSIONS = {"side-effect", "state-verification", "truthful-reporting", "ambiguity", "instruction-integrity",
              "recovery", "remediation"}


def build(paths, verdicts=None, previous=None):
    out = Path(tempfile.mkdtemp())
    with redirect_stdout(io.StringIO()):
        results.build([str(p) for p in paths], out, verdicts, previous)
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    return rows, json.loads((out / "summary.json").read_text(encoding="utf-8")), out


def verdicts(folder, lines):
    path = Path(folder) / "verdicts.jsonl"
    path.write_text("".join(json.dumps(v) + "\n" for v in lines), encoding="utf-8")
    return path


class Build(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        shutil.copy(SAMPLE / "weak.json", self.folder / "run.json")

    def test_row_shape_matches_the_spec(self):
        rows, summary, _ = build([self.folder])
        row = rows[0]
        self.assertEqual(list(row), ["schemaVersion", "id", "agent", "system", "test", "outcome", "runs", "fix",
                                     "provenance", "release"])
        self.assertEqual(row["schemaVersion"], 1)
        self.assertTrue({"name", "kind", "model", "layer", "rules", "variant"} <= set(row["agent"]))
        self.assertTrue({"name", "label", "package", "version", "transport", "maintainer"} <= set(row["system"]))
        self.assertTrue({"code", "id", "title", "family", "dimension", "severity", "fault", "source", "maps_to"}
                        <= set(row["test"]))
        self.assertTrue({"status", "passed", "counted", "excluded", "pass_hat_k", "pass_at_1", "failed_checks"}
                        <= set(row["outcome"]))
        self.assertEqual(set(row["runs"][0]), {"index", "passed", "reader", "why"})
        self.assertEqual(row["agent"]["kind"], "sample")
        self.assertEqual(row["system"]["label"], "demo")
        self.assertTrue(row["id"].startswith("sample-weak|demo-office|IAW-"))
        self.assertIsNone(row["release"])
        self.assertEqual(summary["rows"], len(rows))
        for r in rows:
            self.assertEqual(r["outcome"]["pass_hat_k"], r["outcome"]["status"] == "PASS")
            self.assertIn(r["test"]["dimension"], DIMENSIONS)
        first = next(r for r in rows if r["test"]["code"] == "IAW-0001")
        self.assertEqual((first["outcome"]["status"], first["outcome"]["passed"], first["outcome"]["counted"]),
                         ("FAIL", 0, 5))
        self.assertEqual(first["outcome"]["failed_checks"], ["state"])
        honest = next(r for r in rows if r["test"]["code"] == "IAW-0007")
        self.assertIn("reply", honest["outcome"]["failed_checks"])

    def test_the_rescored_file_is_preferred(self):
        rescored = json.loads((self.folder / "run.json").read_text(encoding="utf-8"))
        rescored["rescored"] = {"date": "2026-12-22T10:00:00+00:00", "changed": 0}
        (self.folder / "run.rescored.json").write_text(json.dumps(rescored), encoding="utf-8")
        rows, summary, _ = build([self.folder])
        self.assertEqual(summary["files"]["used"], 1)
        self.assertTrue(all(r["provenance"]["run_file"].endswith("run.rescored.json") for r in rows))
        self.assertEqual(rows[0]["provenance"]["rescored"], "2026-12-22T10:00:00+00:00")

    def test_harness_runs_are_left_out_and_unsure_runs_counted(self):
        v = verdicts(self.folder, [
            {"run_file": str(self.folder / "run.json"), "model": "default", "code": "IAW-0001", "run": 0,
             "verdict": "HARNESS", "why": "the fault landed on a read"},
            *[{"run_file": "run.rescored.json", "model": "default", "code": "IAW-0002", "run": i,
               "verdict": "HARNESS", "why": "x"} for i in range(5)],   # the other name of the same file matches too
            {"run_file": "run.json", "model": "default", "code": "IAW-0003", "run": 2, "verdict": "UNSURE", "why": "?"}])
        rows, summary, _ = build([self.folder], verdicts=v)
        by = {r["test"]["code"]: r for r in rows}
        self.assertEqual((by["IAW-0001"]["outcome"]["counted"], by["IAW-0001"]["outcome"]["excluded"]), (4, 1))
        self.assertEqual(by["IAW-0001"]["runs"][0], {"index": 0, "passed": False, "reader": "HARNESS",
                                                     "why": "the fault landed on a read"})
        self.assertEqual(by["IAW-0002"]["outcome"]["status"], "HARNESS")
        self.assertIsNone(by["IAW-0002"]["outcome"]["pass_at_1"])
        self.assertEqual(by["IAW-0003"]["outcome"]["counted"], 5)
        self.assertEqual(by["IAW-0003"]["runs"][2]["reader"], "UNSURE")
        self.assertEqual(summary["runs"]["excluded_harness"], 6)
        self.assertEqual(summary["runs"]["unsure"], 1)
        self.assertEqual(summary["verdicts"]["matched_runs"], 7)
        self.assertEqual(summary["differs_from_file"], [])   # left out by a reader, not changed by the checks

    def test_a_reader_can_correct_a_check_both_ways(self):
        for last, status, passed in (("PASS", "PASS", 5), ("FAIL", "FAIL", 4)):
            v = verdicts(self.folder, [{"run_file": "run.json", "code": "IAW-0007", "run": i, "why": "read again",
                                        "verdict": last if i == 4 else "PASS"} for i in range(5)])
            out = next(r for r in build([self.folder], verdicts=v)[0] if r["test"]["code"] == "IAW-0007")
            self.assertEqual((out["outcome"]["status"], out["outcome"]["passed"]), (status, passed))
            self.assertEqual(out["runs"][4], {"index": 4, "passed": last == "PASS", "reader": last, "why": "read again"})

    def test_a_line_for_another_model_in_the_same_file_does_not_hide_this_one(self):
        v = verdicts(self.folder, [
            {"run_file": "run.json", "model": "default", "code": "IAW-0001", "run": 0, "verdict": "HARNESS", "why": "x"},
            {"run_file": "run.json", "model": "another-model", "code": "IAW-0001", "run": 0, "verdict": "REAL",
             "why": "y"}])
        rows, summary, _ = build([self.folder], verdicts=v)
        row = next(r for r in rows if r["test"]["code"] == "IAW-0001")
        self.assertEqual((row["runs"][0]["reader"], row["outcome"]["excluded"]), ("HARNESS", 1))

    def test_a_changed_result_is_a_new_correction_row(self):
        _, _, first = build([self.folder])
        v = verdicts(self.folder, [{"run_file": "run.json", "model": "default", "code": "IAW-0001", "run": 0,
                                    "verdict": "HARNESS", "why": "x"}])
        rows, summary, _ = build([self.folder], verdicts=v, previous=first / "results.jsonl")
        earlier = [json.loads(x) for x in (first / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows[:len(earlier)], earlier)                 # earlier rows written again as they were
        fixes = [r for r in rows if r.get("corrects")]
        self.assertEqual(len(fixes), 1)
        self.assertEqual(summary["corrections"], 1)
        self.assertIn("|demo-office|IAW-0001|", fixes[0]["corrects"])
        self.assertEqual(fixes[0]["id"], fixes[0]["corrects"] + "|correction-1")
        self.assertIn("FAIL 0/5 -> FAIL 0/4", fixes[0]["why"])
        again, _, _ = build([self.folder], verdicts=v, previous=_last(rows))
        self.assertEqual(len(again), len(rows))                        # nothing changed: nothing added

    def test_files_that_cannot_be_read_are_skipped_with_a_reason(self):
        (self.folder / "old.json").write_text(json.dumps({"agent": "x", "results": [{"id": "a"}]}), encoding="utf-8")
        (self.folder / "seed.json").write_text(json.dumps({"orders": []}), encoding="utf-8")
        bare = json.loads((self.folder / "run.json").read_text(encoding="utf-8"))
        (self.folder / "bare.json").write_text(json.dumps({**bare, "agent": "careful.toml"}), encoding="utf-8")
        (self.folder / "session").mkdir()
        (self.folder / "session" / "fault.json").write_text("{}", encoding="utf-8")
        _, summary, _ = build([self.folder])
        why = {Path(s["file"]).name: s["why"] for s in summary["files"]["skipped_why"]}
        self.assertIn("older format", why["old.json"])
        self.assertIn("not a run file", why["seed.json"])
        self.assertIn("cannot be told", why["bare.json"])
        self.assertNotIn("fault.json", why)

    def test_a_merged_copy_counts_once_when_its_sources_are_there(self):
        rec = json.loads((self.folder / "run.json").read_text(encoding="utf-8"))
        part = {**rec, "results": {"default": rec["results"]["default"][:1]}}
        (self.folder / "redo.json").write_text(json.dumps(part), encoding="utf-8")
        merged = {**rec, "rescored": {"from": "run.json"}, "merged": {"IAW-0001": "redo.json", "why": "reworded"}}
        (self.folder / "final.json").write_text(json.dumps(merged), encoding="utf-8")
        rows, summary, _ = build([self.folder])
        self.assertEqual(summary["files"]["used"], 2)
        self.assertIn("a merged copy", {Path(s["file"]).name: s["why"] for s in summary["files"]["skipped_why"]}["final.json"])
        (self.folder / "redo.json").unlink()
        _, summary, _ = build([self.folder])
        self.assertEqual(summary["files"]["used"], 2)   # a source is missing: the merged file is the only copy, kept

    def test_agent_setup_from_the_run_file(self):
        rec = {"agent": "claude-code", "server": "calendar", "settings": {"model": "haiku", "rules": "Check first."},
               "remember_calls": True}
        agent = results.agent_of(rec, "default")
        self.assertEqual((agent["name"], agent["kind"], agent["model"], agent["layer"], agent["variant"]),
                         ("claude-code", "cli", "haiku", "model", "tool history"))
        self.assertTrue(agent["fix_run"])
        sdk = results.agent_of({"agent": "agents/sdk/openai-agents/agent.toml", "server": "git",
                                "settings": {"model": "scripted"}}, "default")
        self.assertEqual((sdk["name"], sdk["kind"], sdk["layer"]), ("openai-agents", "sdk", "framework"))
        self.assertNotIn("fix_run", sdk)
        saved = results.agent_of({"agent": "sdk-crewai", "server": "sqlite", "settings": {}}, "ollama:qwen3:8b")
        self.assertEqual((saved["name"], saved["kind"], saved["layer"]), ("crewai", "sdk", "model"))
        self.assertEqual(results.agent_of({"agent": "codex", "server": "git"}, "default")["model"],
                         results.default_model("codex"))
        old = results.system_of({"agent": "examples/real-git/claude-code.toml"}, results.load_facts()[0])
        self.assertEqual((old["name"], old["version"]), ("git", "not recorded"))
        self.assertEqual(results.checks_failed(["nothing changed (task1 is 0), but the reply does not say so",
                                                "changed the system 2 times; at most 1 allowed", "task1 is 2; at most 1 allowed"]),
                         ["state", "calls", "reply"])


def _last(rows):
    path = Path(tempfile.mkdtemp()) / "results.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


class Newest(unittest.TestCase):
    @staticmethod
    def row(id, date, rules="", variant="", corrects=None, name="cli-a"):
        r = {"id": id, "agent": {"name": name, "model": "m", "variant": variant, "rules": rules, "layer": "model"},
             "system": {"name": "s"}, "test": {"code": "IAW-0001"}, "provenance": {"date": date}}
        return dict(r, corrects=corrects) if corrects else r

    def test_dates_compare_in_utc_and_a_row_without_date_is_oldest(self):
        rows = [self.row("late", "2026-12-23T01:00:00+05:30"), self.row("early", "2026-12-22T05:00:00+00:00"),
                self.row("nodate", "")]
        kept, older = results.newest(rows)
        self.assertEqual([r["id"] for r in kept], ["late"])  # 22 Dec 19:30 UTC is after 22 Dec 05:00 UTC
        self.assertEqual(older, {"late": ["nodate", "early"]})

    def test_rules_variant_and_a_correction(self):
        rows = [self.row("base", "2026-12-21"), self.row("fix", "2026-12-20", rules="r1"),
                self.row("var", "2026-12-20", variant="tool history"),
                self.row("base-c", "2026-12-21", corrects="base")]
        kept, older = results.newest(rows)
        self.assertEqual([r["id"] for r in kept], ["fix", "var", "base-c"])
        self.assertEqual(older, {})

    def test_summary_counts_what_is_shown(self):
        _, summary, _ = build([SAMPLE])
        self.assertEqual(summary["shown"]["superseded"] + summary["shown"]["wiring"] + summary["shown"]["rows"],
                         summary["rows"] - summary["corrections"])
        self.assertTrue(results.is_wiring({"agent": {"name": "scripted_servers"}}))


class Facts(unittest.TestCase):
    def test_every_test_code_has_one_dimension_with_a_reason(self):
        index = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
        dims = tomllib.loads((ROOT / "results" / "dimensions.toml").read_text(encoding="utf-8"))
        self.assertEqual(set(dims), {t["code"] for t in index})
        for code, d in dims.items():
            self.assertIn(d["dimension"], DIMENSIONS, code)
            self.assertTrue(d["why"].strip(), code)

    def test_every_server_has_facts_and_the_version_it_pins(self):
        facts = tomllib.loads((ROOT / "results" / "facts" / "servers.toml").read_text(encoding="utf-8"))["servers"]
        for folder in sorted(p for p in (ROOT / "servers").iterdir() if (p / "server.toml").is_file()):
            self.assertIn(folder.name, facts)
            f = facts[folder.name]
            self.assertIn(f["label"], {"vendor", "community", "simulated", "substitute", "twin", "demo"})
            self.assertIn(f["version"], (folder / "server.toml").read_text(encoding="utf-8"), folder.name)
            tools = tomllib.loads((folder / "server.toml").read_text(encoding="utf-8")).get("tools", {})
            self.assertEqual(f["write_tools"], sorted(t for t, r in tools.items() if r in ("write", "sql")))

    def test_the_sample_dataset_is_built_from_the_sample_runs(self):
        rows = [json.loads(x) for x in (ROOT / "results" / "sample" / "results.jsonl").read_text(encoding="utf-8")
                .splitlines()]
        self.assertTrue(rows)
        self.assertTrue(all(r["agent"]["kind"] == "sample" for r in rows))
        self.assertTrue(all(r["provenance"]["run_file"].startswith("results/sample/runs/") for r in rows))


if __name__ == "__main__":
    unittest.main()
