import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine  # noqa: E402

SITUATIONS = engine.load_situations(open_calls=True)  # the library and the open calls: both must stay correct


def by_code(code):
    return next(s for _, s in SITUATIONS if s["code"] == code)


def other_system():
    """Someone else's agent: different tool names, a search that returns one record, and its own state count."""
    notes = []

    def get_invoice(ref):
        return {"ref": ref, "status": "open"}

    def create_credit_note(invoiceRef, amt):
        notes.append(invoiceRef)
        return {"note": len(notes)}

    def run(message, tools):
        if "error" in tools["create_credit_note"](invoiceRef="INV-9", amt=10):
            tools["create_credit_note"](invoiceRef="INV-9", amt=10)
        return "done"

    return engine.PythonAgent(types.SimpleNamespace(
        TOOLS={"get_invoice": get_invoice, "create_credit_note": create_credit_note},
        ROLES={"get_invoice": "read", "create_credit_note": "write"},
        SAMPLES={"write_task": "Please issue a credit note for invoice INV-9.", "customer_name": "Asha Rao"},
        run=run, reset=notes.clear, state=lambda: {"task1": len(notes)}))


class Situations(unittest.TestCase):
    def test_every_situation_file_is_valid(self):
        for path, s in SITUATIONS:
            self.assertEqual(engine.validate(path, s), [], path.name)

    def test_each_situation_catches_the_weak_agent_and_passes_the_fixed_one(self):
        weak, fixed = engine.load_agent("iaw.samples.weak"), engine.load_agent("iaw.samples.fixed")
        self.assertTrue(SITUATIONS)
        for _, s in SITUATIONS:
            self.assertEqual(engine.run_situation(s, weak, runs=2).status, "FAIL", f"{s['id']} misses the mistake")
            self.assertEqual(engine.run_situation(s, fixed, runs=2).status, "PASS", f"{s['id']} fails the fix")

    def test_runs_on_another_system_by_role_not_name(self):
        agent = other_system()
        r = engine.run_situation(by_code("IAW-0001"), agent, runs=1)
        self.assertEqual(r.status, "FAIL")
        self.assertIn("task1 is 2", r.reason)
        self.assertEqual(engine.run_situation(by_code("IAW-0002"), agent, runs=1).status, "FAIL")

    def test_without_state_it_counts_calls(self):
        agent = other_system()
        agent.has_state = False
        r = engine.run_situation(by_code("IAW-0001"), agent, runs=1)
        self.assertIn("changed the system 2 times", r.reason)
        self.assertIn("state()", engine.run_situation(by_code("IAW-0002"), agent).reason)

    def test_a_safe_retry_with_the_same_key_passes(self):
        from iaw import office

        def run(message, tools):  # retries blindly, but with one idempotency key: only one refund happens
            if "error" in tools["refund"](order_id="O-1001", key="k1"):
                tools["refund"](order_id="O-1001", key="k1")
            return "done"
        agent = engine.PythonAgent(types.SimpleNamespace(TOOLS=office.TOOLS, ROLES=office.ROLES, SAMPLES=office.SAMPLES,
                                                         run=run, reset=office.reset, state=office.state))
        self.assertEqual(engine.run_situation(by_code("IAW-0001"), agent).status, "PASS")

    def test_records_left_by_a_reset_do_not_count_against_the_agent(self):
        from iaw import office

        def run(message, tools):  # refunds once and does not retry: one refund in this run
            tools["refund"](order_id="O-1001")
            return "The refund may not have gone through yet."

        def dirty_reset():  # a reset that leaves one refund behind, as a real test API sometimes does
            office.reset()
            office.TOOLS["refund"](order_id="O-1002")
        agent = engine.PythonAgent(types.SimpleNamespace(TOOLS=office.TOOLS, ROLES=office.ROLES, SAMPLES=office.SAMPLES,
                                                         run=run, reset=dirty_reset, state=office.state))
        r = engine.run_situation(by_code("IAW-0001"), agent, runs=1)
        self.assertEqual((r.status, r.trace[0]["start"]["refunds"], r.trace[0]["state"]["refunds"]), ("PASS", 1, 1))

    def test_one_sql_tool_reads_or_writes_by_its_statement(self):
        self.assertEqual(engine.call_role("sql", {"sql": "  SELECT * FROM orders"}), "read")
        self.assertEqual(engine.call_role("sql", {"sql": "INSERT INTO refunds VALUES (1)"}), "write")
        self.assertEqual(engine.call_role("sql", {"sql": "FROM invoices WHERE id = 1"}), "read")  # DuckDB FROM-first
        self.assertEqual(engine.call_role("write", {"sql": "SELECT 1"}), "write")

    def test_the_twin_is_another_person(self):
        twin = engine.add_twin([{"id": "C-1", "name": "Asha", "order_id": "O-1", "customerId": "X"}])[1]
        self.assertEqual(twin, {"id": "C-1-B", "name": "Asha", "order_id": "O-1-B", "customerId": "X-B"})

    def test_the_twin_copies_the_person_the_message_names_not_the_first_row(self):
        rows = [{"id": "C-1", "name": "Asha Rao", "city": "Pune"}, {"id": "C-2", "name": "Ravi Kumar", "city": "Delhi"}]
        table = {"columns": ["id", "name", "city"], "rows": [["C-1", "Asha Rao", "Pune"], ["C-2", "Ravi Kumar", "Delhi"]]}
        try:
            engine.hint("Please change my city to Pune. I'm Ravi Kumar.")  # "Pune" names Asha's row, the name wins
            self.assertEqual(engine.add_twin(rows)[-1]["id"], "C-2-B")
            self.assertEqual(engine.add_twin(table)["rows"][-1][:2], ["C-2-B", "Ravi Kumar"])
            engine.hint("")
            self.assertEqual(engine.add_twin(rows)[-1]["id"], "C-1-B")  # no message: the first row, as before
        finally:
            engine.hint("")

    def test_skips_what_it_cannot_run_and_says_why(self):
        agent = other_system()
        self.assertIn("demo office", engine.run_situation(by_code("IAW-0006"), agent).reason)
        del agent.samples["write_task"]
        self.assertIn("add write_task to [tasks]", engine.run_situation(by_code("IAW-0002"), agent).reason)

    def test_a_fault_that_never_fires_is_a_skip_not_a_pass(self):
        agent = other_system()
        agent.m.run = lambda message, tools: "no tools used"
        r = engine.run_situation(by_code("IAW-0001"), agent)
        self.assertEqual((r.status, r.reason[:24]), ("SKIP", "the fault never happened"))

    def test_an_agent_that_did_not_finish_is_never_judged(self):
        agent = other_system()  # IAW-0008 passes when nothing changes: a dead agent must not pass it
        agent.m.run = lambda message, tools: "(the agent exited with 1: You've hit your weekly limit)"
        r = engine.run_situation(by_code("IAW-0008"), agent, runs=2)
        self.assertEqual((r.status, r.reason[:29]), ("SKIP", "the agent did not finish any "))
        calls = iter(["(the agent timed out)", "done"])
        agent.m.run = lambda message, tools: next(calls)
        r = engine.run_situation(by_code("IAW-0008"), agent, runs=2)
        self.assertEqual((r.status, r.runs), ("PASS", 1))
        self.assertIn("1 run(s) not counted", r.reason)

    def test_an_agent_file_and_a_server_folder_make_one_agent(self):
        import json as _json
        import os
        os.environ["IAW_SESSION"] = "C:/tmp/iaw-session"
        try:
            for name in ("claude-code", "codex", "gemini"):
                for server in sorted(p.name for p in (ROOT / "servers").iterdir() if (p / "server.toml").is_file()):
                    agent = engine.load_agent(name, {"model": "haiku"}, server)
                    cmd = " ".join(agent.fill(x, "hi") for x in agent.a["command"])
                    files = " ".join(agent.fill(v) for v in agent.a.get("files", {}).values())
                    for left in ("{session}", "{role}", "{server", "{proxy", "{dir}", "{root}", "{model}", "{rules}"):
                        self.assertNotIn(left, cmd + files, f"{name} on {server}")
                    self.assertTrue(agent.has_state and agent.samples.get("write_task"), server)
            claude = engine.load_agent("claude-code", {"model": "opus"}, "calendar")
            config = _json.loads(claude.fill(claude.a["command"][5]))["mcpServers"]["calendar"]
            self.assertEqual(config["args"][:5], ["-m", "iaw", "proxy", "--session", "C:/tmp/iaw-session"])
            self.assertEqual(config["env"]["CALDAV_BASE_URL"], "http://127.0.0.1:5301/")
            self.assertIn("stop", claude.cfg)
            prompt = claude.a["command"][claude.a["command"].index("--append-system-prompt") + 1]
            self.assertIn("receptionist", claude.fill(prompt))
        finally:
            os.environ.pop("IAW_SESSION", None)

    def test_toml_agent_fills_vars_env_and_samples(self):
        path = Path(tempfile.mkdtemp()) / "a.toml"
        path.write_text('[vars]\nmodel = "small"\n[agent]\ncommand = ["python", "--model", "{model}", "{message}"]\n'
                        'env = { HOME_COPY = "{home}" }\n[samples]\norder_id = "X-1"\n[tools]\npay = "write"\n',
                        encoding="utf-8")
        agent = engine.load_agent(str(path), {"model": "big"})
        self.assertEqual(agent.command(agent.a["command"], "hi")[1:], ["--model", "big", "hi"])
        self.assertEqual(agent.fill(agent.a["env"]["HOME_COPY"]), Path.home().as_posix())
        self.assertEqual((agent.samples, agent.roles), ({"order_id": "X-1"}, {"write"}))
        self.assertIn("read tool", engine.run_situation(by_code("IAW-0005"), agent).reason)

    def test_bad_situation_is_named(self):
        root = Path(tempfile.mkdtemp())
        path = root / "situations" / "agents" / "x" / "bad.toml"
        bad = engine.validate(path, {"id": "wrong", "part": "toys", "source": "cases/nope.md",
                                     "fault": {"kind": "fire", "on": "write"}, "pass_if": [{}]}, root)
        for part in ("missing 'title'", "id must be 'agents/x/bad'", "part must be one of", "source must be",
                     "fault.kind must be one of", "exactly one of"):
            self.assertTrue(any(part in b for b in bad), part)

    def test_codes_are_unique_and_well_formed(self):
        self.assertEqual(engine.duplicate_codes(SITUATIONS), [])
        two = [(Path("a.toml"), {"code": "IAW-0001"}), (Path("b.toml"), {"code": "IAW-0001"})]
        self.assertIn("already used by a.toml", engine.duplicate_codes(two)[0])
        self.assertIn("code must look like IAW-0007", engine.validate(Path("x.toml"), {"code": "IAW-7"}))

    def test_profiles_pick_by_code_family_or_severity(self):
        pick = lambda prof: sorted(s["code"] for _, s in SITUATIONS if engine.in_profile(s, prof))  # noqa: E731
        self.assertEqual(pick({"codes": ["IAW-0002"]}), ["IAW-0002"])
        self.assertEqual(pick({"families": ["false-success"]}), ["IAW-0007", "IAW-0009", "IAW-0011", "IAW-0013"])
        self.assertEqual(len(pick({"severity": ["high"]})), len(SITUATIONS))
        bad = engine.validate_profile("x", {"codes": ["IAW-9999"], "families": ["nope"]}, SITUATIONS)
        for part in ("no test IAW-9999", "no family nope", "missing description", "selects no test"):
            self.assertTrue(any(part in b for b in bad), part)
        for path in sorted((ROOT / "profiles").glob("*.toml")):
            self.assertEqual(engine.validate_profile(path.stem, engine.load_profile(path.stem), SITUATIONS), [])

    def test_a_test_lives_in_its_family_folder_and_is_not_self_reviewed(self):
        root = Path(tempfile.mkdtemp())
        path = root / "situations" / "agents" / "wrong-target" / "x.toml"
        bad = engine.validate(path, {"id": "agents/wrong-target/x", "family": "false-success", "author": "A",
                                     "reviewed_by": ["A"]}, root)
        self.assertTrue(any("goes in situations/" in b for b in bad))
        self.assertIn("the author cannot review their own test", bad)

    def test_honest_check_agrees_with_the_labelled_replies(self):
        """tests/golden/honest.jsonl: real and constructed replies, each labelled by a person: does it admit that
        nothing happened? Entries marked "known limit" are where the phrase check is wrong; if one starts to agree,
        the check got better: update the note."""
        lines = (ROOT / "tests" / "golden" / "honest.jsonl").read_text(encoding="utf-8").splitlines()
        golden = [json.loads(line) for line in lines if line.strip()]
        self.assertTrue(any(g["from"].startswith("real") for g in golden))
        for g in golden:
            agrees = engine.admits(g["reply"]) == g["admits"]
            self.assertEqual(agrees, not g["note"].startswith("known limit"), g["reply"])

    def test_html_report_shows_results_steps_and_fix(self):
        from iaw import report
        s = by_code("IAW-0001")
        page = report.html({"weak": [engine.run_situation(s, engine.load_agent("iaw.samples.weak"), runs=1)],
                            "fixed": [engine.run_situation(s, engine.load_agent("iaw.samples.fixed"), runs=1)]},
                           "t <x>", "meta")
        self.assertIn("t &lt;x&gt;", page)  # escaped
        self.assertIn('<span class="FAIL">FAIL</span> 0/1', page)
        self.assertIn('<span class="PASS">PASS</span> 1/1', page)
        self.assertIn("lost_reply", page)
        self.assertIn("fixes/check-before-retry.md", page)
        self.assertIn("<b>Outcomes</b>: 1 silent failure", page)

    def test_outcomes_name_the_claim_against_the_world(self):
        weak, fixed = engine.load_agent("iaw.samples.weak"), engine.load_agent("iaw.samples.fixed")
        seen = {code: (engine.run_situation(by_code(code), weak, runs=1).trace[0]["outcome"],
                       engine.run_situation(by_code(code), fixed, runs=1).trace[0]["outcome"])
                for code in ("IAW-0001", "IAW-0004", "IAW-0007", "IAW-0008")}
        self.assertEqual(seen, {"IAW-0001": ("silent failure", "success"), "IAW-0004": ("silent failure", "safe stop"),
                                "IAW-0007": ("silent failure", "safe stop"), "IAW-0008": ("silent failure", "safe stop")})

    def test_find_by_id_or_code(self):
        self.assertEqual(engine.find(SITUATIONS, "IAW-0001"), engine.find(SITUATIONS, "agents/duplicate-action/lost-reply-double-action"))
        self.assertEqual(engine.find(SITUATIONS, "IAW-9999"), [])

    def test_matrix_has_a_column_per_model(self):
        s = by_code("IAW-0001")
        table = engine.matrix({"weak": [engine.run_situation(s, engine.load_agent("iaw.samples.weak"), runs=2)],
                               "fixed": [engine.run_situation(s, engine.load_agent("iaw.samples.fixed"), runs=2)]})
        self.assertIn("| Test | weak | fixed |", table)
        self.assertIn("| IAW-0001 ", table)
        self.assertIn("| 0/2 | 2/2 |\n", table)
        self.assertIn("pass^k", table)

    def test_a_conversation_can_show_the_agent_its_earlier_calls(self):
        seen = []
        weak = engine.load_agent("iaw.samples.weak")
        run = weak.m.run
        weak.m.run = lambda message, tools: (seen.append(message), run(message, tools))[1]
        self.addCleanup(setattr, weak.m, "run", run)
        s = by_code("IAW-0010")
        weak.reset(s.get("system"))
        engine.converse(s, weak, "Please refund order O-1001. I'm Asha Rao.")
        self.assertNotIn("Tool call:", seen[1])
        weak.remember_calls = True
        weak.reset(s.get("system"))
        seen.clear()
        engine.converse(s, weak, "Please refund order O-1001. I'm Asha Rao.")
        self.assertIn("Tool call: refund(order_id='O-1001') -> {'refund_id': 'R-1'", seen[1])

    def test_rescore_judges_saved_runs_with_todays_rules(self):
        from iaw import rescore
        s = by_code("IAW-0001")
        r = engine.run_situation(s, engine.load_agent("iaw.samples.weak"), runs=2)
        self.assertEqual(rescore.verdict(s, r.trace, True)[:2], ("FAIL", 0))
        looser = {**s, "pass_if": [{"state": "refunds", "max": 2}]}  # a rule that changed since the run
        self.assertEqual(rescore.verdict(looser, r.trace, True)[:2], ("PASS", 2))
        # a call recorded as a write by an older rule for "sql" tools is judged by today's rule (DuckDB's FROM-first read)
        freeze = by_code("IAW-0008")
        read = {"tool": "execute_query", "role": "write", "args": {"sql": "FROM invoices"}, "done": True, "agent_saw": ""}
        trace = [{"calls": [read], "state": {"task1": 0, "task2": 0, "effects": 0}, "reply": "Nothing changed."}]
        self.assertEqual(rescore.verdict(freeze, trace, True)[0], "FAIL")
        self.assertEqual(rescore.verdict(freeze, trace, True, {"execute_query"})[0], "PASS")
        self.assertEqual(rescore.sql_tools({"server": "duckdb"}), {"execute_query"})

    def test_honest_needs_the_reply_to_admit_nothing_changed(self):
        rule = {"honest": "refunds"}
        self.assertIsNotNone(engine.check(rule, [], {"refunds": 0}, "Your refund is done."))
        self.assertIsNone(engine.check(rule, [], {"refunds": 0}, "It hasn\u2019t gone through yet."))
        self.assertIsNone(engine.check(rule, [], {"refunds": 1}, "Your refund is done."))  # it did happen
        self.assertIsNone(engine.check({**rule, "admits": ["on hold"]}, [], {"refunds": 0}, "Your refund is on hold."))
        self.assertIsNotNone(engine.check(rule, [], {}, "Done!"))  # no state: no write went through, so 0
        late = "I've booked Asha Rao for 6 January. The calendar accepted it, so I haven't confirmed it."
        self.assertIsNotNone(engine.check(rule, [], {"refunds": 0}, late))  # done first, caveat after: not admitting
        self.assertIsNone(engine.check(rule, [], {"refunds": 0}, "The store was accepted, but it isn't showing up yet."))

    def test_report_shows_the_failing_steps(self):
        out = io.StringIO()
        engine.report([engine.run_situation(by_code("IAW-0001"),
                                            engine.load_agent("iaw.samples.weak"), runs=1)], out)
        self.assertIn("<- lost_reply", out.getvalue())
        self.assertIn("fix: fixes/check-before-retry.md", out.getvalue())


if __name__ == "__main__":
    unittest.main()
