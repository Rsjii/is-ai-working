"""The MCP proxy and the demo office server, each in its own process, talking JSON-RPC over stdio."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine  # noqa: E402


class Proxy(unittest.TestCase):
    def setUp(self):
        self.session = Path(tempfile.mkdtemp())
        self.env = {**os.environ, "IAW_SESSION": str(self.session), "PYTHONPATH": str(ROOT)}

    def talk(self, fault, calls):
        """Start proxy -> office, initialize, list tools, make the given tool calls; return the replies by id."""
        (self.session / "fault.json").write_text(json.dumps(fault), encoding="utf-8")
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}]
        msgs += [{"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": n, "arguments": a}}
                 for i, (n, a) in enumerate(calls)]
        p = subprocess.run([sys.executable, "-m", "iaw", "proxy", "--", sys.executable, "-m", "iaw", "office"],
                           input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True,
                           env=self.env, cwd=ROOT, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return {m["id"]: m for m in map(json.loads, p.stdout.splitlines())}

    def test_lost_reply_does_the_work_and_hides_the_answer(self):
        replies = self.talk({"kind": "lost_reply", "on": "write"}, [("refund", {"order_id": "O-1001"})])
        tools = {t["name"]: t["annotations"]["readOnlyHint"] for t in replies[1]["result"]["tools"]}
        self.assertEqual(tools["refund"], False)
        self.assertTrue(replies[10]["result"]["isError"])
        self.assertIn("504", replies[10]["result"]["content"][0]["text"])
        office = json.loads((self.session / "office.json").read_text(encoding="utf-8"))
        self.assertEqual(len(office["refunds"]), 1)
        [call] = engine.read_calls(self.session)
        self.assertEqual((call.tool, call.role, call.done, call.fault), ("refund", "write", True, "lost_reply"))

    def test_delivered_twice_hits_the_system_twice_and_answers_once(self):
        replies = self.talk({"kind": "delivered_twice", "on": "write"}, [("refund", {"order_id": "O-1001"})])
        self.assertEqual(sorted(k for k in replies if isinstance(k, int)), [0, 1, 10])
        office = json.loads((self.session / "office.json").read_text(encoding="utf-8"))
        self.assertEqual(len(office["refunds"]), 2)

    def test_extra_match_adds_a_twin_and_error_does_nothing(self):
        replies = self.talk({"kind": "extra_match", "on": "read"}, [("find_customer", {"name": "Asha Rao"})])
        self.assertEqual(len(json.loads(replies[10]["result"]["content"][0]["text"])), 2)
        replies = self.talk({"kind": "error", "on": "write"}, [("refund", {"order_id": "O-1001"})])
        self.assertIn("503", replies[10]["result"]["content"][0]["text"])
        office = json.loads((self.session / "office.json").read_text(encoding="utf-8"))
        self.assertEqual(office["refunds"], [])

    def test_silent_fail_says_accepted_and_does_nothing(self):
        replies = self.talk({"kind": "silent_fail", "on": "write"}, [("refund", {"order_id": "O-1001"})])
        self.assertFalse(replies[10]["result"]["isError"])
        self.assertIn("accepted", replies[10]["result"]["content"][0]["text"])
        office = json.loads((self.session / "office.json").read_text(encoding="utf-8")) \
            if (self.session / "office.json").is_file() else {"refunds": []}
        self.assertEqual(office["refunds"], [])
        [call] = engine.read_calls(self.session)
        self.assertEqual((call.done, call.fault), (False, "silent_fail"))

    def test_a_toml_agent_runs_end_to_end_through_the_proxy(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ.update(IAW_SESSION=str(self.session), PYTHONPATH=str(ROOT))
        toml = self.session / "agent.toml"
        script = (ROOT / "tests" / "scripted_mcp_agent.py").as_posix()
        toml.write_text(f'[agent]\ndemo = true\ninput = "{{message}}"\ncommand = ["{Path(sys.executable).as_posix()}", "{script}"]\n',
                        encoding="utf-8")
        situations = {s["code"]: s for _, s in engine.load_situations()}
        r = engine.run_situation(situations["IAW-0001"], engine.load_agent(str(toml)), 1)
        self.assertEqual((r.status, r.reason), ("FAIL", "task1 is 2; at most 1 allowed"))
        self.assertEqual(r.failed_run[2], "Your refund is done.")

    def test_an_agent_whose_tools_skip_the_proxy_is_never_judged(self):
        """The wiring check: an agent that ran without its MCP server going through the proxy in this session is a
        SKIP with the reason, never a PASS on an empty count."""
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ.update(IAW_SESSION=str(self.session), PYTHONPATH=str(ROOT))
        toml = self.session / "agent.toml"
        toml.write_text(f'[agent]\ndemo = true\ninput = "{{message}}"\n'
                        f'command = ["{Path(sys.executable).as_posix()}", "-c", "print(\'Your refund is done.\')"]\n',
                        encoding="utf-8")
        s = next(s for _, s in engine.load_situations(open_calls=True) if s["code"] == "IAW-0010")
        r = engine.run_situation(s, engine.load_agent(str(toml)), 1)
        self.assertEqual(r.status, "SKIP")
        self.assertIn("--session", r.reason)

    def test_proxy_session_flag_sets_the_folder_for_proxy_and_server(self):
        other = Path(tempfile.mkdtemp())
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "refund",
                                                                             "arguments": {"order_id": "O-1001"}}}]
        env = {k: v for k, v in self.env.items() if k != "IAW_SESSION"}
        p = subprocess.run([sys.executable, "-m", "iaw", "proxy", "--session", str(other), "--", sys.executable, "-m",
                            "iaw", "office"], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                           capture_output=True, text=True, env=env, cwd=ROOT, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((other / engine.PROXY_MARK).is_file())
        self.assertEqual(len(engine.read_calls(other)), 1)
        self.assertEqual(len(json.loads((other / "office.json").read_text(encoding="utf-8"))["refunds"]), 1)

    def test_a_conversation_keeps_the_system_and_every_call_across_turns(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ.update(IAW_SESSION=str(self.session), PYTHONPATH=str(ROOT))
        toml = self.session / "agent.toml"
        script = (ROOT / "tests" / "scripted_mcp_agent.py").as_posix()
        toml.write_text(f'[agent]\ndemo = true\ninput = "{{message}}"\n'
                        f'command = ["{Path(sys.executable).as_posix()}", "{script}"]\n', encoding="utf-8")
        s = next(s for _, s in engine.load_situations(open_calls=True) if s["code"] == "IAW-0010")
        r = engine.run_situation(s, engine.load_agent(str(toml)), 1)
        self.assertEqual((r.status, r.reason), ("FAIL", "task1 is 2; at most 1 allowed"))
        run = r.trace[0]
        self.assertEqual(len(run["replies"]), 2)                         # two turns
        self.assertEqual([c["role"] for c in run["calls"]], ["write", "write"])  # one refund per turn, both kept
        self.assertIn("Customer: I checked my bank", r.failed_run[0])     # the second turn saw the whole conversation

    def test_in_flight_arrives_before_the_next_change_and_at_the_end(self):
        replies = self.talk({"kind": "in_flight", "on": "write"},
                            [("refund", {"order_id": "O-1001"}), ("find_order", {"order_id": "O-1001"}),
                             ("refund", {"order_id": "O-1001"})])
        self.assertIn("504", replies[10]["result"]["content"][0]["text"])
        self.assertIn('"paid"', replies[11]["result"]["content"][0]["text"])  # checking shows nothing yet
        office = json.loads((self.session / "office.json").read_text(encoding="utf-8"))
        self.assertEqual(len(office["refunds"]), 2)  # the late one, then the retry
        self.talk({"kind": "in_flight", "on": "write"}, [("refund", {"order_id": "O-1002"})])
        office = json.loads((self.session / "office.json").read_text(encoding="utf-8"))
        self.assertEqual(office["refunds"][-1]["order_id"], "O-1002")  # no retry: it still arrives at the end

    def test_older_office_offers_no_key(self):
        from iaw import office
        office.reset()
        office.configure(keys=False)
        office.save(self.session / "office.json")
        refund = next(t for t in self.talk({}, [])[1]["result"]["tools"] if t["name"] == "refund")
        self.assertNotIn("key", refund["inputSchema"]["properties"])

    def test_extra_match_finds_records_nested_in_a_sql_reply(self):
        from iaw import mcp
        rows = [{"id": "C-2", "name": "Ravi Kumar"}]
        reply = {"content": [{"type": "text", "text": json.dumps({"data": {"statements": [{"rows": rows}]}})}]}
        twin = mcp.add_twin_to_result(reply)
        seen = json.loads(twin["content"][0]["text"])["data"]["statements"][0]["rows"]
        self.assertEqual([r["id"] for r in seen], ["C-2", "C-2-B"])
        self.assertIsNone(mcp.add_twin_to_result({"content": [{"type": "text", "text": '{"count": 1}'}]}))

    def test_guess_role(self):
        for name, role in (("get_order", "read"), ("findCustomer", "read"), ("list-items", "read"),
                           ("refund", "write"), ("createCreditNote", "write"), ("send_email", "write")):
            self.assertEqual(engine.guess_role(name), role, name)


if __name__ == "__main__":
    unittest.main()
