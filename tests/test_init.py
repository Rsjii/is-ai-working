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
        cfg = tomllib.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(cfg["tools"]["refund"], "write")
        self.assertIn("python -m iaw proxy --", out.read_text(encoding="utf-8"))
        self.assertIn("order_id", out.read_text(encoding="utf-8"))  # a sample the tests need, left for the user
        self.assertIn("IAW-0001", printed.getvalue())
        agent = engine.load_agent(str(out))
        self.assertEqual(agent.roles, {"read", "write"})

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
        self.assertIn("demo office", reasons["IAW-0006"])


if __name__ == "__main__":
    unittest.main()
