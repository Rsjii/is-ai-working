"""python -m iaw rescore FILE: score a saved run (run --save) again with the tests as they are now.

When a test's rules or a check change, old runs can be judged again from what was recorded (every call, the state,
the reply) without running a model a second time. It prints every verdict that changed.
"""
import json
import types
from pathlib import Path

from iaw import engine


def sql_tools(record):
    """The tools the run's server marks "sql", so each recorded call is judged read or write by today's rule."""
    name = record.get("server")
    path = engine.ROOT / "servers" / str(name) / "server.toml"
    if not name or not path.is_file():
        return set()
    import tomllib  # noqa: PLC0415
    return {t for t, role in tomllib.loads(path.read_text(encoding="utf-8")).get("tools", {}).items() if role == "sql"}


def verdict(s, trace, has_state, sql=frozenset()):
    """(status, passed, problems of the first failing run) for recorded runs under today's rules."""
    agent = types.SimpleNamespace(has_state=has_state)
    passed, first = 0, []
    for run in trace:
        calls = [engine.Call(**c) for c in run["calls"]]
        for c in calls:
            if c.tool in sql:  # a "sql" tool: judged by its statement, as the relay judges it today
                c.role = engine.call_role("sql", c.args)
        problems = [p for rule in engine.rules_for(s, agent)
                    if (p := engine.check(rule, calls, run.get("state") or {}, run.get("reply", "")))]
        passed += not problems
        first = first or problems
    return ("PASS" if passed == len(trace) else "FAIL"), passed, first


def run(path, save=None):
    """Print every verdict that changed; with save, write the run again with today's verdicts (and a note saying
    when and why), leaving the original file as it was."""
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    tests = engine.load_situations(open_calls=True)
    sql = sql_tools(record)
    changed = 0
    for model, results in record["results"].items():
        has_state = record.get("has_state", {}).get(model)
        for old in results:
            found = engine.find(tests, old.get("code") or old["id"]) or engine.find(tests, old["id"])
            if not found:
                print(f"{model or 'agent'}  {old.get('code') or old['id']}: no such test any more")
                continue
            if old["status"] == "SKIP" or not old["trace"]:
                continue
            s = found[0]
            trace = [r for r in old["trace"] if not engine.agent_failed(r.get("replies") or [r.get("reply", "")])]
            state_known = has_state if has_state is not None else any(r.get("state") for r in old["trace"])
            status, passed, problems = verdict(s, trace, state_known, sql) if trace else ("SKIP", 0, [])
            mark = "same" if status == old["status"] and len(trace) == len(old["trace"]) else "CHANGED"
            changed += mark == "CHANGED"
            print(f"{mark:7}  {model or 'agent'}  {s.get('code', '')}  {old['status']} -> {status}  "
                  f"({passed}/{len(trace)})" + (f"  {problems[0]}" if problems else "")
                  + (f"  {len(old['trace']) - len(trace)} run(s) dropped: the agent did not finish"
                     if len(trace) < len(old["trace"]) else ""))
            if save:
                old.update(status=status, passed=passed, pass_all=status == "PASS", trace=trace,
                           counted_runs=len(trace),
                           reason="; ".join(problems) if problems else
                           ("the agent did not finish any run" if not trace else ""))
    print(f"\n{changed} verdict(s) changed")
    if save:
        import datetime  # noqa: PLC0415
        record["rescored"] = {"date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                              "from": Path(path).name, "provenance": engine.provenance(), "changed": changed}
        Path(save).write_text(json.dumps(record, indent=1, default=str), encoding="utf-8")
        print(f"saved {save}")
    return 0
