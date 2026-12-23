"""Run a private matrix of iaw jobs, serially within each lane."""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine  # noqa: E402

PORTS = {"A": range(6300, 6330), "B": range(6330, 6360), "C": range(6360, 6400)}
NEW = ["playwright-form", "chrome-devtools-form", "dbhub", "backlot", "jira-emulator", "mimic-stripe"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    lane: str
    agent: str
    server: str
    runs: int
    settings: dict
    env: dict
    selector: list
    codes: set
    file: Path

    @property
    def name(self):
        return self.file.parent.name

    def command(self):
        settings = [arg for k, v in self.settings.items() for arg in ("--set", f"{k}={v}")]
        return [sys.executable, "-m", "iaw", "run", self.agent, "--server", self.server,
                *self.selector, "--runs", str(self.runs), *settings, "--save", str(self.file)]


def selectors(spec, situations):
    if ("only" in spec) == ("profile" in spec):
        raise ValueError("choose either profile or only")
    if "profile" in spec:
        name = spec["profile"]
        if not re.fullmatch(r"[\w-]+", name):
            raise ValueError("expected a profile name")
        profile = engine.load_profile(name)
        codes = {s["code"] for _, s in situations if s.get("status") != engine.OPEN_CALL
                 and engine.in_profile(s, profile)}
        if not codes:
            raise ValueError(f"empty profile {name}")
        return [(["--profile", name], codes)]
    codes = spec["only"]
    if isinstance(codes, str):
        codes = [codes]
    if not codes or not set(codes) <= {s["code"] for _, s in situations}:
        raise ValueError(f"invalid test selection {codes}")
    return [(["--only", c], {c}) for c in codes]


def expand(matrix, out, date):
    agents = {p.stem: tomllib.loads(p.read_text("utf-8")) for p in (ROOT / "agents").glob("*.toml")}
    servers = {p.parent.name: tomllib.loads(p.read_text("utf-8"))
               for p in sorted((ROOT / "servers").glob("*/server.toml"))}
    situations = engine.load_situations(open_calls=True)
    jobs, names, sessions = [], set(), {}
    for spec in matrix["jobs"]:
        lane, agent, runs = spec["lane"], spec["agent"], spec["runs"]
        if lane not in PORTS or agent not in agents or type(runs) is not int or runs < 1:
            raise ValueError(f"invalid lane, agent or runs for {agent}")
        config = agents[agent]
        settings = spec.get("sets", {})
        if isinstance(settings, list):
            settings = dict(pair.split("=", 1) for pair in settings)
        settings = {k: str(v) for k, v in settings.items()}
        env = {k: str(v) for k, v in spec.get("env", {}).items()}
        # Agent templates fill e.g. CODEX_HOME from the codex_home variable.
        for key in config.get("vars", {}):
            if key in env:
                settings[key] = env.pop(key)
        session = Path(env.get("IAW_SESSION", out / "sessions" / lane)).resolve()
        if sessions.setdefault(session, lane) != lane:
            raise ValueError(f"lanes share IAW_SESSION {session}")
        env["IAW_SESSION"] = str(session)
        selected = selectors(spec, situations)
        targets = spec["servers"]
        if targets == "new":
            targets = NEW
        if targets == "all":
            targets = [s for s, cfg in servers.items() if "http" not in cfg or "http_command" in config["agent"]]
        if not isinstance(targets, list) or not targets:
            raise ValueError("servers must be a list, 'all' or 'new'")
        for server in targets:
            if server not in servers:
                raise ValueError(f"unknown server {server}")
            cfg = servers[server]
            if "http" in cfg and "http_command" not in config["agent"]:
                raise ValueError(f"{agent} has no HTTP command for {server}")
            keys = [k for k in cfg.get("vars", {}) if k == "port" or k.endswith("_port")]
            ports = {k: str(PORTS[lane][i]) for i, k in enumerate(keys)}
            model = re.sub(r"[^a-zA-Z0-9_.-]+", "-", settings.get("model", ""))
            for selector, codes in selected:
                name = "-".join(filter(None, [date, server, agent, model, selector[1]]))
                if name.casefold() in names:
                    raise ValueError(f"duplicate job folder {name}")
                names.add(name.casefold())
                jobs.append(Job(lane, agent, server, runs, {**settings, **ports}, env, selector, codes,
                                out / name / "run.json"))
    if not jobs:
        raise ValueError("empty matrix")
    return jobs


def inspect_run(job):
    """A completed test can FAIL or SKIP. Only counted runs have traces."""
    try:
        data = json.loads(job.file.read_text("utf-8"))
        if (data["agent"], data["server"], data["runs"], data["settings"]) != (
                job.agent, job.server, job.runs, job.settings):
            return "run settings differ"
        rows = data["results"][job.settings.get("model") or "default"]
        if len(rows) != len(job.codes) or {r["code"] for r in rows} != job.codes:
            return "incomplete test selection"
        for r in rows:
            count = r["counted_runs"]
            if (r["status"] not in ("PASS", "FAIL", "SKIP") or not 0 <= count <= job.runs
                    or not isinstance(r["trace"], list) or len(r["trace"]) != count
                    or (count == 0) != (r["status"] == "SKIP")
                    or (0 < count < job.runs and not re.search(r"run\(s\) (never reached|not counted)", r["reason"]))):
                return "incomplete test result"
        if not any(r["trace"] for r in rows):
            reasons = " ".join(r.get("reason", "") for r in rows).lower()
            if "server never started" in reasons or "server did not start" in reasons:
                return "server did not start"
            if re.search(r"agent exited with -?[1-9]\d*", reasons) or "agent timed out" in reasons:
                return "agent exited without calls"
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return "missing or invalid run.json"
    return ""


def listeners(lane):
    args = ["netstat", "-ano"] if os.name == "nt" else ["netstat", "-ant"]
    lines = subprocess.check_output(args, text=True, errors="replace", timeout=15).splitlines()
    ports = set()
    for line in lines:
        fields = line.split()
        if fields and fields[0].lower().startswith("tcp") and ("LISTENING" in fields or "LISTEN" in fields):
            endpoint = fields[1 if os.name == "nt" else 3]
            port = int(endpoint.rsplit(":", 1)[-1])
            if port in PORTS[lane]:
                ports.add(port)
    return sorted(ports)


def run_windows(command, **kwargs):
    """Put the launcher in an unnamed Windows job before allowing it to spawn iaw."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    # Use the base interpreter for the gate so a venv redirector cannot spawn
    # the interpreter outside the job. The command itself uses the venv.
    gate = ("import subprocess,sys\n"
            "if sys.stdin.buffer.read(1): sys.exit(subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL))")
    try:
        with subprocess.Popen([sys._base_executable, "-I", "-S", "-c", gate, *command],
                              stdin=subprocess.PIPE, **kwargs) as proc:
            if not kernel.AssignProcessToJobObject(handle, ctypes.c_void_p(int(proc._handle))):
                raise ctypes.WinError(ctypes.get_last_error())
            proc.communicate(b"1")
            return proc.returncode
    finally:
        # iaw has already run [stop]. Only descendants of this attempt can remain.
        try:
            if not kernel.TerminateJobObject(handle, 1):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel.CloseHandle(handle)


def launch(job, log):
    env = {**os.environ, **job.env}
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    kwargs = dict(cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    if os.name == "nt":
        return run_windows(job.command(), **kwargs)
    with subprocess.Popen(job.command(), start_new_session=True, **kwargs) as proc:
        try:
            return proc.wait()
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def execute(job, row, runner, check):
    job.file.parent.mkdir(parents=True, exist_ok=True)
    calls = Path(job.env["IAW_SESSION"]) / "calls.jsonl"
    with (job.file.parent / "run.log").open("ab") as log:
        for attempt in (1, 2):
            if busy := check(job.lane):
                return f"ports already in use: {busy}"
            if job.file.exists():
                job.file.rename(job.file.with_name(f"run-{time.time_ns()}.incomplete"))
            log.write(f"\n{now()} attempt {attempt}\n".encode())
            log.flush()
            row.update(attempts=attempt, exit=None)
            previous = calls.stat().st_mtime_ns if calls.exists() else None
            try:
                row["exit"] = runner(job, log)
            except OSError as exc:
                log.write(f"{exc}\n".encode())
            busy = check(job.lane)
            if busy:
                time.sleep(0.5)
                if busy := check(job.lane):
                    return f"ports still in use: {busy}"
            reason = inspect_run(job)
            if not reason:
                return "" if row["exit"] in (0, 1) else "unexpected runner exit"
            if reason == "missing or invalid run.json" and not job.file.exists():
                reason = "runner exited before saving run.json"
            if reason not in ("server did not start", "agent exited without calls", "runner exited before saving run.json"):
                return reason
            if calls.is_file() and calls.stat().st_size and calls.stat().st_mtime_ns != previous:
                return "runner failed after calls"
            log.write(f"{reason}\n".encode())
        return reason


def run_matrix(jobs, out, lanes=3, dry_run=False, max_jobs=None, runner=launch, check=listeners):
    queues = {lane: [] for lane in PORTS}
    lock = Lock()

    def record(job, row):
        with lock, (out / "matrix-status.jsonl").open("a", encoding="utf-8") as status:
            row.update(job=job.name, lane=job.lane, end=now(), run_file=str(job.file))
            print(json.dumps(row), file=status)
            print(job.lane, job.name, row["status"], row["reason"], flush=True)

    def worker(queue):
        failed = False
        for job in queue:
            row = dict(start=now(), exit=None, attempts=0)
            try:
                reason = execute(job, row, runner, check)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                reason = str(exc)
            failed |= bool(reason)
            record(job, dict(row, status="failed" if reason else "complete", reason=reason))
        return failed

    if not dry_run:
        out.mkdir(parents=True, exist_ok=True)
    scheduled = 0
    for job in jobs:
        if max_jobs is not None and scheduled >= max_jobs:
            break
        if job.file.is_file() and not inspect_run(job):
            if dry_run:
                print("SKIP", job.lane, job.name, "complete")
            else:
                record(job, dict(start=now(), exit=None, attempts=0, status="skipped", reason="complete"))
            continue
        scheduled += 1
        if dry_run:
            print(job.lane, subprocess.list2cmdline(job.command()))
        else:
            queues[job.lane].append(job)
    if dry_run:
        return 0
    with ThreadPoolExecutor(max_workers=lanes) as pool:
        return int(max(pool.map(worker, queues.values())))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--lanes", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--only-lane", choices=PORTS)
    parser.add_argument("--max-jobs", type=int)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.max_jobs is not None and args.max_jobs < 1:
        parser.error("--max-jobs must be positive")
    out = args.out.resolve()
    try:
        matrix = tomllib.loads(args.matrix.read_text("utf-8-sig"))
        # Reuse the first batch's UTC date on a restart after midnight.
        status = out / "matrix-status.jsonl"
        date = now()[:10]
        if status.is_file() and status.stat().st_size:
            with status.open(encoding="utf-8") as stream:
                date = json.loads(next(stream))["job"][:10]
                datetime.strptime(date, "%Y-%m-%d")
        jobs = expand(matrix, out, date)
        if args.only_lane:
            jobs = [j for j in jobs if j.lane == args.only_lane]
        return run_matrix(jobs, out, args.lanes, args.dry_run, args.max_jobs)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
