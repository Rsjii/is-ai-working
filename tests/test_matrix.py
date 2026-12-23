"""Matrix tests use synthetic saved runs. No installed agents or servers required."""
import io
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import matrix


def spec(**changes):
    return dict(dict(lane="A", agent="claude-code", servers=["sqlite"], runs=5, only="IAW-0001"), **changes)


def save(job, status="PASS", reason=""):
    count = 0 if status == "SKIP" else job.runs
    rows = [dict(code=c, status=status, counted_runs=count, reason=reason,
                 trace=[{"calls": [{"tool": "sample"}]}] * count) for c in job.codes]
    data = dict(agent=job.agent, server=job.server, runs=job.runs, settings=job.settings,
                results={job.settings.get("model", "default"): rows})
    job.file.parent.mkdir(parents=True, exist_ok=True)
    job.file.write_text(json.dumps(data), encoding="utf-8")


class MatrixTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "runs"
        self.launched = []

    def jobs(self, *specs):
        return matrix.expand({"jobs": specs}, self.out, "2026-12-23")

    def fake(self, job, log):
        self.launched.append(job.name)
        save(job)
        return 0

    def batch(self, jobs, runner=None, check=lambda lane: [], **options):
        with redirect_stdout(io.StringIO()):
            return matrix.run_matrix(jobs, self.out, runner=runner or self.fake, check=check, **options)

    def status(self):
        return [json.loads(line) for line in (self.out / "matrix-status.jsonl").read_text("utf-8").splitlines()]

    def test_expansion_and_naming(self):
        jobs = self.jobs(spec(servers="new", sets=["model=ollama:qwen3:8b", "rules=a=b"],
                              only=["IAW-0001", "IAW-0003"]))
        self.assertEqual([j.server for j in jobs[::2]], matrix.NEW)
        self.assertEqual(len(jobs), 12)
        self.assertEqual(jobs[1].name, "2026-12-23-playwright-form-claude-code-ollama-qwen3-8b-IAW-0003")
        self.assertEqual(jobs[1].command()[1:], [
            "-m", "iaw", "run", "claude-code", "--server", "playwright-form", "--only", "IAW-0003",
            "--runs", "5", "--set", "model=ollama:qwen3:8b", "--set", "rules=a=b",
            "--set", "clinic_port=6300", "--save", str(jobs[1].file)])

    def test_profile_and_transport(self):
        plan = spec(servers="all", profile="real")
        del plan["only"]
        jobs = self.jobs(plan)
        self.assertEqual(len(jobs), len(list((matrix.ROOT / "servers").glob("*/server.toml"))))
        self.assertIn("IAW-0003", jobs[0].codes)
        self.assertEqual(jobs[0].selector, ["--profile", "real"])
        sdk = self.jobs(dict(plan, agent="sdk-strands", sets=["model=ollama:qwen3:8b"]))
        self.assertEqual({j.server for j in jobs} - {j.server for j in sdk}, {"sqlite-http", "excel-http"})

    def test_lane_sessions_ports_and_agent_vars(self):
        a, b, c = self.jobs(spec(servers=["excel-http"]), spec(lane="B", servers=["sqlite-http"], agent="codex",
                            env=dict(codex_home="private", IAW_SESSION=str(self.out / "B"), TEST="yes")),
                            spec(lane="C", servers=["mimic-stripe"]))
        self.assertEqual(len({j.env["IAW_SESSION"] for j in (a, b, c)}), 3)
        self.assertEqual(a.settings, {"xl_port": "6300", "xl_proxy_port": "6301"})
        self.assertEqual(b.settings, {"db_port": "6330", "db_proxy_port": "6331", "codex_home": "private"})
        self.assertEqual(b.env, dict(IAW_SESSION=str(self.out / "B"), TEST="yes"))
        self.assertEqual(c.settings, {"mimic_port": "6360"})

    def test_conflicts_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate job"):
            self.jobs(spec(), spec(lane="C"))
        with self.assertRaisesRegex(ValueError, "share IAW_SESSION"):
            self.jobs(spec(env={"IAW_SESSION": "same"}), spec(lane="C", env={"IAW_SESSION": "same"}))
        with self.assertRaises(ValueError):
            self.jobs(spec(profile="real"))

    def test_resume_truncated_and_completed_runs(self):
        jobs = self.jobs(spec(servers=["sqlite", "email", "git", "dbhub"]))
        save(jobs[0], "FAIL")
        save(jobs[1], "SKIP", "the fault never happened")
        jobs[2].file.parent.mkdir()
        jobs[2].file.write_text("{")
        self.assertEqual(self.batch(jobs, max_jobs=1), 0)
        self.assertEqual(self.launched, [jobs[2].name])
        self.assertEqual([r["status"] for r in self.status()], ["skipped", "skipped", "complete"])
        self.assertTrue((jobs[2].file.parent / "run.log").exists())
        self.assertFalse(jobs[3].file.exists())

    def test_partial_profile_is_not_complete(self):
        job, = self.jobs(spec())
        save(job)
        job.codes.add("IAW-0003")
        self.assertTrue(matrix.inspect_run(job))
        save(job)
        self.assertFalse(matrix.inspect_run(job))

    def test_retry_startup_once_and_keep_test_failure(self):
        def run(job, log):
            self.launched.append(job.name)
            if len(self.launched) == 1:
                save(job, "SKIP", "the agent's MCP server never started through python -m iaw proxy")
                return 0
            save(job, "FAIL")
            return 1
        jobs = self.jobs(spec())
        self.assertEqual(self.batch(jobs, run), 0)
        self.assertEqual(self.batch(jobs, run), 0)
        self.assertEqual(len(self.launched), 2)
        self.assertEqual(self.status()[0]["exit"], 1)
        self.assertEqual(self.status()[1]["status"], "skipped")

    def test_nonzero_exit_without_calls(self):
        def run(job, log):
            save(job, "SKIP", "the agent did not finish any run: (the agent exited with 2: error)")
            return 0
        self.assertEqual(self.batch(self.jobs(spec()), run), 1)
        row, = self.status()
        self.assertEqual(row["attempts"], 2)
        self.assertIn("without calls", row["reason"])

    def test_no_retry_after_calls(self):
        def run(job, log):
            session = Path(job.env["IAW_SESSION"])
            session.mkdir(parents=True)
            (session / "calls.jsonl").write_text("{}\n")
            return 1
        self.assertEqual(self.batch(self.jobs(spec()), run), 1)
        self.assertEqual(self.status()[0]["attempts"], 1)

    def test_lane_order_concurrency_and_limit(self):
        gate = threading.Barrier(2, timeout=5)
        def run(job, log):
            if job.server == "sqlite":
                gate.wait()
            return self.fake(job, log)
        jobs = self.jobs(spec(servers=["sqlite", "email"]), spec(lane="B", agent="codex"),
                         spec(lane="C", servers=["git"]))
        self.assertEqual(self.batch(jobs, run, lanes=2), 0)
        self.assertLess(self.launched.index(jobs[0].name), self.launched.index(jobs[1].name))
        self.assertEqual(len(self.status()), 4)
        self.launched.clear()
        self.assertEqual(self.batch(self.jobs(spec(servers=["dbhub"]), spec(lane="C", servers=["tasks"])),
                                    lanes=1), 0)
        self.assertEqual(len(self.launched), 2)

    def test_busy_lane_and_postflight(self):
        self.assertEqual(self.batch(self.jobs(spec()), check=lambda lane: [6310]), 1)
        self.assertFalse(self.launched)
        checks = iter([[], [6311], [6311]])
        with patch.object(matrix.time, "sleep"):
            self.assertEqual(self.batch(self.jobs(spec()), check=lambda lane: next(checks)), 1)
        self.assertIn("ports still in use", self.status()[-1]["reason"])

    @unittest.skipUnless(os.name == "nt", "Windows netstat and process job")
    def test_windows_isolation(self):
        lines = (" TCP  127.0.0.1:6329  0.0.0.0:0  LISTENING  123\n"
                 " TCP  [::]:6330       [::]:0     LISTENING  456\n"
                 " TCP  127.0.0.1:6399  0.0.0.0:0  TIME_WAIT  0\n")
        with patch.object(matrix.subprocess, "check_output", return_value=lines):
            self.assertEqual([matrix.listeners(k) for k in "ABC"], [[6329], [6330], []])
        self.assertEqual(matrix.run_windows([sys.executable, "-c", "raise SystemExit(3)"]), 3)

    @unittest.skipUnless(os.name == "nt", "Windows process job")
    def test_windows_reaps_leftover_child(self):
        # Only this attempt's child should lose its connection. The test's own
        # loopback listener stays open throughout.
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(4)
            child = ("import socket,time; "
                     f"s=socket.create_connection({listener.getsockname()!r}); "
                     "print('ready',flush=True); time.sleep(10)")
            parent = ("import subprocess,sys; "
                      f"p=subprocess.Popen([sys.executable,'-c',{child!r}],stdout=subprocess.PIPE); "
                      "assert p.stdout.readline().strip()==b'ready'")
            self.assertEqual(matrix.run_windows([sys.executable, "-c", parent]), 0)
            with listener.accept()[0] as conn:
                conn.settimeout(3)
                try:
                    self.assertEqual(conn.recv(1), b"")
                except ConnectionResetError:
                    pass

    def test_cli_dry_run_does_not_write(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = matrix.main(["--matrix", str(matrix.ROOT / "examples" / "matrix.example.toml"), "--out", str(self.out),
                                  "--only-lane", "B", "--max-jobs", "2", "--dry-run"])
        self.assertEqual(result, 0)
        self.assertEqual(len(output.getvalue().splitlines()), 2)
        self.assertTrue(all(line.startswith("B ") for line in output.getvalue().splitlines()))
        self.assertFalse(self.out.exists())
