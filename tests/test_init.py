"""init against the demo office, started as a real MCP server in its own process."""
import io
import os
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine, init  # noqa: E402

OFFICE = [sys.executable, "-m", "iaw", "office"]


class Init(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, {"IAW_SESSION": str(self.dir / "session"), "PYTHONPATH": str(ROOT)})
        env.start()
        self.addCleanup(env.stop)

    def test_reads_the_tools_and_their_hints(self):
        found = {n: (r, why) for n, r, why, _ in init.roles(init.list_tools(OFFICE))}
        self.assertEqual(found["find_order"], ("read", "server hint"))
        self.assertEqual(found["refund"], ("write", "server hint"))

    def test_role_from_the_name_when_there_is_no_hint(self):
        got = init.roles([{"name": "getInvoice"}, {"name": "issue_credit", "annotations": {"idempotentHint": True}}])
        self.assertEqual(got, [("getInvoice", "read", "name", False), ("issue_credit", "write", "name", True)])

    def test_writes_a_toml_the_runner_can_load(self):
        out = self.dir / "iaw.toml"
        with redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(init.run(OFFICE, out), 0)
        text = out.read_text(encoding="utf-8")
        cfg = tomllib.loads(text)
        self.assertEqual(cfg["tools"]["refund"], "write")
        self.assertIn("python -m iaw proxy --session {session} -- python -m iaw twin", text)
        self.assertEqual((cfg["twin"]["tools"], cfg["tasks"]["write_task"]["tool"]), ("iaw-tools.json", "refund"))
        self.assertTrue((self.dir / "iaw-tools.json").is_file())  # the tool list the twin is built from
        self.assertIn("IAW-0001", printed.getvalue())
        with self.assertRaises(SystemExit) as stop:  # the tasks are left for the user: a clear stop until filled
            engine.load_agent(str(out))
        self.assertIn("say what to ask", str(stop.exception))
        out.write_text(text.replace('say = ""', 'say = "Please do it."'), encoding="utf-8")
        agent = engine.load_agent(str(out))
        self.assertEqual((agent.roles, agent.system), ({"read", "write"}, True))

    def test_never_overwrites(self):
        out = self.dir / "iaw.toml"
        out.write_text("mine", encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(init.run(OFFICE, out), 1)
        self.assertEqual(out.read_text(encoding="utf-8"), "mine")

    def test_a_server_that_does_not_answer_is_reported(self):
        silent = [sys.executable, "-c", "import time; time.sleep(30)"]
        with self.assertRaises(RuntimeError):
            init.list_tools(silent, timeout=2)

    def test_plan_names_what_cannot_run(self):
        will, cannot = init.plan(engine.load_situations(), [("refund", "write", "name", False)])
        reasons = dict(cannot)
        self.assertIn("read tool", reasons["IAW-0005"])
        self.assertNotIn("IAW-0006", reasons)  # an open call: not in the library, so not planned


if __name__ == "__main__":
    unittest.main()
