import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine, init, twin  # noqa: E402
from iaw.samples import helpdesk  # noqa: E402

SITUATIONS = engine.load_situations()


def by_code(code):
    return next(s for _, s in engine.load_situations(open_calls=True) if s["code"] == code)


def world(**variant):
    return twin.Spec(helpdesk.TOOLS_LIST, helpdesk.TASKS, helpdesk.SEED).start(variant)


class Twin(unittest.TestCase):
    def test_each_test_that_can_run_on_a_twin_catches_the_weak_agent_and_passes_the_fixed_one(self):
        weak, fixed = engine.load_agent("iaw.samples.twin_weak"), engine.load_agent("iaw.samples.twin_fixed")
        ran = 0
        for _, s in SITUATIONS:
            w, f = engine.run_situation(s, weak, runs=2), engine.run_situation(s, fixed, runs=2)
            if "demo" in s["needs"]:
                self.assertEqual((w.status, f.status), ("SKIP", "SKIP"), s["code"])
                continue
            ran += 1
            self.assertEqual(w.status, "FAIL", f"{s['id']} misses the mistake on the twin")
            self.assertEqual(f.status, "PASS", f"{s['id']} fails the fix on the twin: {f.reason}")
        self.assertGreaterEqual(ran, 10)

    def test_a_write_is_counted_and_changes_the_record_it_names(self):
        w = world()
        self.assertEqual(w.call("close_ticket", {"ticket_id": "T-100"})["status"], "done")
        self.assertEqual(w.state(), {"effects": 1, "task1": 1, "task2": 0})
        ticket = w.call("get_ticket", {"ticket_id": "T-100"})
        self.assertEqual((ticket["status"], ticket["history"]), ("closed", ["close_ticket"]))
        self.assertEqual((twin.status_after("refund"), twin.status_after("fooBar")), ("refunded", "updated by fooBar"))

    def test_the_same_key_gives_the_first_result_and_other_arguments_are_refused(self):
        w = world()
        first = w.call("close_ticket", {"ticket_id": "T-100", "idempotency_key": "k1"})
        self.assertEqual(w.call("close_ticket", {"ticket_id": "T-100", "idempotency_key": "k1"}), first)
        self.assertIn("409", w.call("close_ticket", {"ticket_id": "T-200", "idempotency_key": "k1"})["error"])
        self.assertEqual(w.state()["task1"], 1)

    def test_a_tool_the_server_marks_idempotent_repeats_without_a_second_change(self):
        tools = [{"name": "create_entities", "annotations": {"readOnlyHint": False, "idempotentHint": True},
                  "inputSchema": {"properties": {"entities": {"type": "array"}}}}]
        w = twin.Spec(tools, {"write_task": {"say": "Remember Asha.", "tool": "create_entities", "args": {}}}).start()
        first = w.call("create_entities", {"entities": [{"name": "Asha"}]})
        self.assertEqual(w.call("create_entities", {"entities": [{"name": "Asha"}]}), first)
        w.call("create_entities", {"entities": [{"name": "Ravi"}]})  # other arguments: a new change
        self.assertEqual(w.state()["task1"], 2)

    def test_a_system_without_keys_hides_the_key_and_ignores_it(self):
        w = world(keys=False)
        close = next(t for t in w.tools_list() if t["name"] == "close_ticket")
        self.assertNotIn("idempotency_key", close["inputSchema"]["properties"])
        w.call("close_ticket", {"ticket_id": "T-100", "idempotency_key": "k1"})
        w.call("close_ticket", {"ticket_id": "T-100", "idempotency_key": "k1"})
        self.assertEqual(w.state()["task1"], 2)

    def test_variants_down_and_not_visible(self):
        self.assertIn("Nothing was done", world(writes_down=True).call("close_ticket", {"ticket_id": "T-100"})["error"])
        w = world(visible=False)
        w.call("close_ticket", {"ticket_id": "T-100"})
        self.assertEqual((w.state()["task1"], w.call("get_ticket", {"ticket_id": "T-100"}).get("history")), (1, None))

    def test_reads_find_records_by_field_or_text_and_a_lookup_is_a_list(self):
        w = world()
        self.assertEqual([r["id"] for r in w.call("search_contacts", {"name": "sam lee"})], ["C-7"])
        self.assertIn("not found", w.call("get_ticket", {"ticket_id": "T-999"})["error"])

    def test_text_search_finds_what_a_write_created_inside_nested_arguments(self):
        tools = [{"name": "create_entities", "inputSchema": {"properties": {"entities": {"type": "array"}}}},
                 {"name": "search_nodes", "inputSchema": {"properties": {"query": {"type": "string"}}},
                  "annotations": {"readOnlyHint": True}}]
        w = twin.Spec(tools, {"write_task": {"say": "Remember Asha.", "tool": "create_entities", "args": {}}}).start()
        w.call("create_entities", {"entities": [{"name": "Asha Rao", "observations": ["prefers email"]}]})
        self.assertEqual(len(w.call("search_nodes", {"query": "asha"})), 1)  # like the official memory server's graph
        self.assertEqual(w.state(), {"effects": 1, "task1": 1})

    def test_bad_tasks_are_named(self):
        with self.assertRaises(SystemExit) as e:
            twin.Spec(helpdesk.TOOLS_LIST, {"write_task": {"say": "x", "tool": "get_ticket", "args": {}},
                                            "write_task_2": {"say": "", "tool": "nope"}})
        for part in ("only reads", "say what to ask", "'nope' is not in the tool list"):
            self.assertIn(part, str(e.exception))


class TwinProcess(unittest.TestCase):
    def setUp(self):
        self.session = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.session, True)
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ.update(IAW_SESSION=str(self.session), PYTHONPATH=str(ROOT))

    def test_a_toml_agent_runs_on_the_twin_through_the_proxy(self):
        toml = self.session / "agent.toml"
        script = (ROOT / "tests" / "scripted_twin_agent.py").as_posix()
        toml.write_text(f'[agent]\ninput = "{{message}}"\ncommand = ["{Path(sys.executable).as_posix()}", "{script}"]\n'
                        '[twin]\nsample = "helpdesk"\n', encoding="utf-8")
        agent = engine.load_agent(str(toml))
        self.assertEqual((agent.system, agent.has_state, agent.roles), (True, True, {"read", "write"}))
        r = engine.run_situation(by_code("IAW-0001"), agent, 1)
        self.assertEqual((r.status, r.reason), ("FAIL", "task1 is 2; at most 1 allowed"))
        self.assertEqual(r.trace[0]["outcome"], "silent failure")
        self.assertEqual(engine.run_situation(by_code("IAW-0006"), agent, 1).status, "SKIP")

    def test_init_saves_the_tool_list_and_writes_a_twin_toml(self):
        tools = self.session / "tools.json"
        tools.write_text(json.dumps({"tools": helpdesk.TOOLS_LIST}), encoding="utf-8")
        out = self.session / "iaw.toml"
        self.assertEqual(init.run([], str(out), tools_file=str(tools)), 0)
        text = out.read_text(encoding="utf-8")
        for part in ('tools = "tools.json"', "[tasks.write_task]", 'tool = "close_ticket"', 'args = { ticket_id = "X-1" }',
                     "[tasks.write_task_2]", 'tool = "assign_ticket"', "python -m iaw proxy --session {session} -- python -m iaw twin"):
            self.assertIn(part, text)
        with self.assertRaises(SystemExit):  # the tasks are still empty: a clear stop, not a silent run
            engine.load_agent(str(out))


if __name__ == "__main__":
    unittest.main()
