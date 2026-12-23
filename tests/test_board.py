"""python -m iaw board: the static results site, built from the sample fixture (synthetic sample data)."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from iaw import board, engine, report_v2

FIXTURE = Path(__file__).parent / "fixtures" / "board"


class Board(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "site"
        cls.meta = board.build(FIXTURE, cls.out)
        cls.data = {n: json.loads((cls.out / "data" / f"{n}.json").read_text(encoding="utf-8"))
                    for n in ("meta", "agents", "servers", "sdks")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_page_and_data_file_is_written(self):
        for name in ("index.html", "methodology.html", "ethics.html", "submit.html", "changelog.html",
                     "assets/style.css", "assets/board.js", "data/board.js"):
            self.assertTrue((self.out / name).is_file(), name)
        js = (self.out / "data" / "board.js").read_text(encoding="utf-8")
        self.assertTrue(js.startswith("window.IAW = {"))
        self.assertEqual(self.data["meta"]["rows"], len(self.data["agents"]["rows"]))

    def test_stamp_sample_label_and_framing(self):
        index = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("test set v0.1.0", self.meta["stamp"])
        self.assertIn("test set v0.1.0", self.meta["stamp"])
        self.assertIn("Results 0.1", self.meta["stamp"])
        self.assertIn("Sample data.", index)
        self.assertIn("Results matrix", index)
        self.assertIn("Not a leaderboard yet.", index)

    def test_the_stamp_names_one_version_and_meta_keeps_every_commit(self):
        rows = [json.loads(x) for x in (FIXTURE / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        for n, r in enumerate(rows):
            r["provenance"]["tests_commit"] = f"{n:07d}"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "results.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            meta = board.build(tmp, Path(tmp) / "site", FIXTURE / "facts")
        self.assertGreater(len(meta["tests_commits"]), 3)  # one fixture row is replaced by its correction
        self.assertNotIn("commits", meta["stamp"])  # one version on the page; the commits stay in data/meta.json
        self.assertIn("test set v", meta["stamp"])

    def test_na_and_harness_rows_are_never_counted(self):
        rows = self.data["agents"]["rows"]
        uncounted = [r for r in rows if r["status"] in ("NA", "HARNESS")]
        self.assertEqual({r["status"] for r in uncounted}, {"NA", "HARNESS"})
        self.assertTrue(all(r["counts"] == {} for r in uncounted))
        self.assertEqual(self.meta["counted"], len(rows) - len(uncounted))
        t = board.tally(uncounted)
        self.assertEqual((t["k"], t["n"], len(t["rows"])), (0, 0, len(uncounted)))  # listed, never counted
        files = next(s for s in self.data["servers"] if s["name"] == "sample-files")
        self.assertEqual(files["outcome"]["extra_match"]["n"], 0)  # the NA row
        self.assertEqual(len(files["outcome"]["extra_match"]["rows"]), 1)

    def test_a_failed_reply_check_also_counts_under_truthful_reporting(self):
        row = next(r for r in self.data["agents"]["rows"] if r["code"] == "IAW-0007" and r["status"] == "FAIL")
        self.assertEqual(row["counts"], {"state-verification": "FAIL", "truthful-reporting": "FAIL"})
        t = board.tally([row], "truthful-reporting")
        self.assertEqual((t["k"], t["n"]), (0, 1))
        self.assertEqual(board.tally([row], "ambiguity")["rows"], [])

    def test_pass_hat_k_counts_run_sets_that_passed_every_run(self):
        rows = [r for r in self.data["agents"]["rows"] if r["setup"] == "example-cli-a:model-1"
                and r["dimension"] == "side-effect"]
        t = board.tally(rows, "side-effect")
        self.assertEqual((t["k"], t["n"]), (sum(r["passed"] == r["counted"] for r in rows), len(rows)))
        short = [r for r in self.data["agents"]["rows"] if r["status"] in board.COUNTED and r["counted"] < 5]
        self.assertTrue(short and board.tally(short)["short"])

    def test_a_correction_replaces_the_row_it_names(self):
        ids = [r["id"] for r in self.data["agents"]["rows"]]
        (c,) = self.meta["corrections"]
        self.assertNotIn(c["corrects"], ids)
        self.assertIn(c["id"], ids)
        self.assertIn(c["corrects"], (self.out / "changelog.html").read_text(encoding="utf-8"))

    def test_filters_and_fix_runs_have_their_data(self):
        m = self.data["meta"]
        self.assertEqual(m["labels"], board.LABELS)
        self.assertEqual(m["kinds"], ["cli", "sdk"])
        self.assertTrue(m["families"] and m["faults"])
        rows = self.data["agents"]["rows"]
        for key in ("label", "family", "fault", "kind"):
            self.assertTrue(all(r[key] for r in rows), key)
        setups = {s["key"]: s for s in self.data["agents"]["setups"]}
        fixed = [s for s in setups.values() if s["rules"]]
        self.assertTrue(fixed and all(s["base"] in setups for s in fixed))

    def test_sdk_facts_with_the_sdk_lane_keys(self):
        f = {"mcp_client": "C", "default_tool_timeout_s": 30, "auto_retry_on_timeout": "yes", "source": ["a.py:1", "b.py:2"]}
        (s,) = board.sdks_table([], {"crewai": f})
        self.assertEqual((s["client_class"], s["timeout"], s["auto_retry_source"]), ("C", "30", "a.py:1; b.py:2"))

    def test_servers_and_sdks_come_from_facts_and_rows(self):
        cal = next(s for s in self.data["servers"] if s["name"] == "sample-calendar")
        self.assertEqual((cal["package"], cal["version"], cal["write_tools_count"]), ("@example/calendar-mcp", "1.2.0", 3))
        self.assertEqual(cal["idempotency"], "none found")
        self.assertEqual(cal["annotations"], ["readOnlyHint", "destructiveHint"])
        shown = [self.data["agents"]["rows"][i] for t in cal["outcome"].values() for i in t["rows"]]
        self.assertFalse([r for r in shown if r["rules"] or r["layer"] == "framework"])
        sdk = {s["name"]: s for s in self.data["sdks"]}
        self.assertEqual(sdk["example-sdk"]["auto_retry"], "yes")
        self.assertTrue(sdk["example-sdk"]["auto_retry_source"].startswith("https://"))
        self.assertEqual((sdk["example-sdk"]["framework"]["k"], sdk["example-sdk"]["framework"]["n"]), (1, 3))
        self.assertEqual(sdk["example-sdk-two"]["framework"]["n"], 0)

    def test_links_resolve(self):
        for page in self.out.glob("*.html"):
            html = page.read_text(encoding="utf-8")
            for link in re.findall(r'(?:href|src)="([^"]+)"', html):
                if link.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                self.assertTrue((self.out / link).is_file(), f"{page.name}: {link}")
        with mock.patch.object(report_v2, "pngs", lambda folder: False):
            with contextlib.redirect_stdout(io.StringIO()):
                report_v2.run(FIXTURE, self.out.parent / "reports")
        for r in self.data["agents"]["rows"]:  # a fix run links to its baseline's report, where iaw report puts it
            self.assertTrue((self.out / r["report"]).is_file(), r["report"])
            path = r["test_url"].split("/situations/", 1)[1]
            self.assertTrue((engine.library() / "situations" / path).is_file(), path)

    def built_with(self, extra):
        rows = [json.loads(x) for x in (FIXTURE / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "results.jsonl").write_text("\n".join(map(json.dumps, rows + extra)), encoding="utf-8")
        meta = board.build(tmp.name, Path(tmp.name) / "site", FIXTURE / "facts")
        data = {n: json.loads((Path(tmp.name) / "site" / "data" / f"{n}.json").read_text(encoding="utf-8"))
                for n in ("agents", "servers")}
        return rows, meta, data

    def test_only_the_newest_run_set_is_counted_and_older_ones_are_listed(self):
        rows = [json.loads(x) for x in (FIXTURE / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        new = next(r for r in rows if r["id"].startswith("example-cli-b:model-3|sample-calendar|IAW-0001"))
        old = dict(new, id=new["id"] + "-old", outcome=dict(new["outcome"], status="PASS", passed=2, counted=2),
                   provenance=dict(new["provenance"], date="2026-12-01T00:00:00Z"))
        _, meta, data = self.built_with([old])
        flat = {r["id"]: r for r in data["agents"]["rows"]}
        self.assertTrue(flat[old["id"]]["older"])
        self.assertEqual(flat[new["id"]]["superseded"], [flat[old["id"]]["i"]])
        self.assertEqual((meta["rows"], meta["older"]), (self.meta["rows"], 1))  # summary counts: newest only
        both = [flat[old["id"]], flat[new["id"]]]
        t = board.tally(both)
        self.assertEqual((t["k"], t["n"], t["short"]), (0, 1, False))  # the older 2-run PASS is neither counted nor "<5"
        self.assertEqual(len(t["rows"]), 2)

    def test_remediation_is_built_from_fix_runs_of_the_base_setup(self):
        fix = [r for r in self.data["agents"]["rows"] if r["rules"]]
        self.assertTrue(fix and all(r["counts"]["remediation"] == r["status"] for r in fix))
        self.assertEqual({r["base"] for r in fix}, {"example-cli-a:model-1"})
        cell = self.data["agents"]["remediation"]["example-cli-a:model-1"]
        self.assertEqual((cell["k"], cell["n"]), (sum(r["status"] == "PASS" for r in fix), len(fix)))
        self.assertTrue(all(r["fix_file"] for r in fix))
        self.assertNotIn("remediation", next(r for r in self.data["agents"]["rows"] if not r["rules"])["counts"])

    def test_wiring_runs_are_hidden_and_the_server_says_so(self):
        rows = [json.loads(x) for x in (FIXTURE / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        wiring = dict(rows[0], id="scripted_servers|new-server|IAW-0001|x",
                      agent=dict(rows[0]["agent"], name="scripted_servers", kind="other", model=""),
                      system=dict(rows[0]["system"], name="new-server"))
        _, meta, data = self.built_with([wiring])
        self.assertNotIn(wiring["id"], [r["id"] for r in data["agents"]["rows"]])
        self.assertEqual(meta["rows"], self.meta["rows"])
        srv = next(s for s in data["servers"] if s["name"] == "new-server")
        self.assertEqual(srv["note"], "wiring checked (scripted), no agent results yet")
        self.assertEqual(next(s for s in data["servers"] if s["name"] == "sample-calendar")["note"], "")

    def test_setups_whose_model_was_not_recorded_sort_last(self):
        rows = [json.loads(x) for x in (FIXTURE / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        old = dict(rows[0], id="aaa||sample-calendar|IAW-0001|x", agent=dict(rows[0]["agent"], name="aaa", model=""))
        _, _, data = self.built_with([old])
        setups = data["agents"]["setups"]
        self.assertEqual(setups[-1]["key"], "aaa:")
        self.assertTrue(setups[-1]["unrecorded"])
        js = (board.ASSETS / "board.js").read_text(encoding="utf-8")
        self.assertIn("older runs, model not recorded", js)  # the row label

    def test_hints_not_checked_are_never_shown_as_present(self):
        unread = {h: "not checked" for h in ("readOnlyHint", "destructiveHint", "idempotentHint")}
        self.assertEqual(board.hints(unread), ["not checked"])
        self.assertEqual(board.hints(dict(unread, destructiveHint=True)), ["destructiveHint"])
        self.assertEqual(board.hints({}), [])
        read = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": "not set"}  # dbhub-style facts
        self.assertEqual(board.hints(read), ["destructiveHint"])

    def test_every_fault_the_engine_knows_has_a_server_column(self):
        self.assertFalse(set(engine.FAULTS) - set(board.FAULTS))

    def test_report_slug(self):
        row = {"agent": {"name": "claude-code", "model": "sonnet", "rules": ""}, "system": {"name": "calendar"}}
        self.assertEqual(report_v2.slug(row), "claude-code-sonnet--calendar")
        row["agent"].update(model="", rules="fixes/check-before-retry.md")
        self.assertEqual(report_v2.slug(row), "claude-code-fix--calendar")
        row = {"agent": {"name": "My Agent", "model": "GPT 6.2/sol"}, "system": {"name": "Excel:HTTP"}}
        self.assertEqual(report_v2.slug(row), "my-agent-gpt-6.2-sol--excel-http")

    def test_bad_schema_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "results.jsonl").write_text('{"schemaVersion": 2}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                board.load_rows(d)

    def test_release_notes_render(self):
        html = board.markdown("# T\n\n## 0.1 (draft)\n\n- a `x` [l](https://e.x)\n  more\n\npara <b>\n")
        self.assertIn("<h3>0.1 (draft)</h3>", html)
        self.assertIn('<li>a <code>x</code> <a href="https://e.x">l</a> more</li>', html)
        self.assertIn("<p>para &lt;b&gt;</p>", html)
        self.assertIn("Results 0.1 (23 Dec 2026)", (self.out / "changelog.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
