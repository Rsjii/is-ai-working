"""python -m iaw demo | run AGENT [options] | init -- SERVER | rescore FILE | results build RUNS --out DIR | validate |
update | office | twin | proxy -- SERVER | report --results DIR --out OUT | board --results DIR --out OUT"""
import argparse
import datetime
import json
import sys
from pathlib import Path

from iaw import engine

TWIN_NOTE = ("On a twin of your tools: how your agent handles what goes wrong around it. Your business's own rules "
             "were not tested; for those, run on your own test system.")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a reply with an emoji must not crash a run printed to a Windows file
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="python -m iaw", description="Run real AI agent failures as tests on your own agent.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="run every test on a careless sample agent and on the fixed one")
    r = sub.add_parser("run", help="run the tests on your agent")
    r.add_argument("agent", nargs="?", help="an agent in agents/ (claude-code, codex, gemini) used with --server, a .toml "
                                            "(any MCP agent), a .py file, or a module name; see docs/ARCHITECTURE.md")
    r.add_argument("--agent", dest="agent_opt", metavar="AGENT", help="the same as the first argument")
    r.add_argument("--server", help="a real MCP server in servers/ (calendar, sqlite, ...) to run the agent on")
    r.add_argument("--only", help="run one test, by code or id (IAW-0003)")
    r.add_argument("--profile", help="run a named set of tests from profiles/ (quick, money, ...)")
    r.add_argument("--models", help="run on several models, comma separated; fills {model} in a .toml agent's command "
                                    "and prints one table")
    r.add_argument("--runs", type=int, help="runs per test (default: the test's own)")
    r.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="fill {KEY} in a .toml agent's command, e.g. --set model=sonnet")
    r.add_argument("--remember-calls", action="store_true",
                   help="in a conversation, also show the agent its own earlier tool calls and their answers")
    r.add_argument("--save", metavar="FILE", help="write every run (calls, replies, results) to a JSON file")
    r.add_argument("--html", metavar="FILE", help="write one page with every result, the failing steps and the fix")
    i = sub.add_parser("init", help="read an MCP server's tools and write a starting iaw.toml: init -- <server command>")
    i.add_argument("--out", default="iaw.toml", help="file to write (never overwritten)")
    i.add_argument("--tools", metavar="FILE", help="a saved tool list (tools/list JSON) instead of starting a server")
    i.add_argument("server", nargs=argparse.REMAINDER)
    sub.add_parser("validate", help="check every test and profile")
    u = sub.add_parser("update", help="download the newest tests into ~/.iaw/library (not needed in a clone)")
    u.add_argument("--from", dest="source", help="an https URL or a .tar.gz file (default: the main branch on GitHub)")
    u.add_argument("--to", dest="dest", help="folder to put them in (default: ~/.iaw/library)")
    p.add_argument("--version", action="version", version=f"iaw {__import__('iaw').__version__}")
    o = sub.add_parser("office", help="serve the demo office as an MCP server (stdio), or as a REST API with --http")
    o.add_argument("--http", type=int, metavar="PORT", help="serve it as a REST API on this port instead")
    o.add_argument("--mcp-http", type=int, metavar="PORT", help="serve it as an MCP server over HTTP (POST /mcp)")
    sub.add_parser("twin", help="serve the twin of an agent's own tools as an MCP server (set up by run, from [twin])")
    rs = sub.add_parser("rescore", help="score a saved run again with the current tests, without running any model")
    rs.add_argument("file", help="a file written by run --save")
    rs.add_argument("--save", metavar="FILE", help="write the run again with today's verdicts (the original stays)")
    rb = sub.add_parser("results", help="turn saved runs into results.jsonl and summary.json: results build RUNS --out DIR")
    rb.add_argument("action", choices=["build"])
    rb.add_argument("paths", nargs="+", help="run files, or folders to search for them")
    rb.add_argument("--verdicts", metavar="FILE", action="append", default=[],
                    help="verdicts.jsonl: runs read by a person (HARNESS runs are not counted); may be given again")
    rb.add_argument("--previous", metavar="FILE", help="an earlier results.jsonl: keep its rows, add corrections")
    rb.add_argument("--out", required=True, metavar="DIR", help="folder for results.jsonl and summary.json")
    b = sub.add_parser("board", help="build the static results site from results.jsonl and the static facts")
    b.add_argument("--results", required=True, metavar="DIR", help="a folder with results.jsonl")
    b.add_argument("--facts", metavar="DIR", help="servers.toml and sdks.toml (default: DIR/facts or ../facts)")
    b.add_argument("--reports-url", default="../reports/", metavar="REL",
                   help="where the per-report pages are, relative to the site (default: ../reports/)")
    b.add_argument("--out", required=True, metavar="OUT", help="folder to write the site to")
    x = sub.add_parser("proxy", help="sit between an agent and an MCP server: proxy -- <server command>")
    x.add_argument("--session", help="the session folder (default: $IAW_SESSION); use it when the agent does not pass "
                                     "its environment on to MCP servers")
    x.add_argument("server", nargs=argparse.REMAINDER)
    b = sub.add_parser("behind", help="does an MCP server send a change again when its own database or API loses the "
                                      "reply: behind --to HOST:PORT --match WORD --call TOOL JSON -- <server command>")
    b.add_argument("--to", required=True, metavar="HOST:PORT", help="the test system the server writes to")
    b.add_argument("--match", required=True, metavar="WORD", help="a word only the change has, such as XADD or INSERT")
    b.add_argument("--call", required=True, nargs=2, metavar=("TOOL", "JSON"), help="the one tool call to make")
    b.add_argument("--lose", type=int, default=1, help="how many replies to lose (default 1)")
    b.add_argument("--timeout", type=int, default=120, help="seconds to wait for the server (default 120)")
    b.add_argument("server", nargs=argparse.REMAINDER, help="the server's command, with {port} for the relay's port")
    rp = sub.add_parser("report", help="one report per agent setup and system from results.jsonl: a page, JSON, "
                                       "Markdown, SARIF, a badge and share cards")
    rp.add_argument("--results", required=True, metavar="DIR", help="a folder with results.jsonl (or the file)")
    rp.add_argument("--agent", help="only this agent (name, name:model or model)")
    rp.add_argument("--system", help="only this system")
    rp.add_argument("--out", required=True, metavar="OUT", help="folder to write OUT/<agent>--<system>/ into")
    a = p.parse_args(argv)

    if a.cmd == "behind":
        from iaw import behind
        command = a.server[1:] if a.server[:1] == ["--"] else a.server
        try:
            arguments = json.loads(a.call[1])
        except ValueError as e:
            p.error(f"--call: the arguments are not JSON: {e}")
        return behind.run(command, a.to, a.match, a.call[0], arguments, a.lose, a.timeout)

    if a.cmd == "report":
        from iaw import report_v2
        return report_v2.run(a.results, a.out, a.agent, a.system)

    if a.cmd == "office":
        if a.mcp_http:
            from iaw import rest
            print(f"demo office MCP server on http://127.0.0.1:{a.mcp_http}/mcp")
            rest.office_mcp_server(a.mcp_http).serve_forever()
            return 0
        if a.http:
            from iaw import rest
            print(f"demo office REST API on http://127.0.0.1:{a.http}")
            rest.office_server(a.http).serve_forever()
            return 0
        from iaw import mcp
        mcp.office_server()
        return 0
    if a.cmd == "board":
        from iaw import board
        return board.run(a.results, a.out, a.facts, a.reports_url)
    if a.cmd == "twin":
        from iaw import mcp
        mcp.twin_server()
        return 0
    if a.cmd == "proxy":
        from iaw import mcp
        command = a.server[1:] if a.server[:1] == ["--"] else a.server
        if not command:
            p.error("give the server command after --")
        if a.session:
            import os
            os.environ["IAW_SESSION"] = a.session  # the server below inherits it too
        mcp.proxy(command)
        return 0
    if a.cmd == "rescore":
        from iaw import rescore
        return rescore.run(a.file, a.save)
    if a.cmd == "results":
        from iaw import results
        return results.build(a.paths, a.out, a.verdicts, a.previous)
    if a.cmd == "update":
        from iaw import update
        return update.run(a.source or update.DEFAULT, a.dest)
    if a.cmd == "init":
        from iaw import init
        command = a.server[1:] if a.server[:1] == ["--"] else a.server
        if not command and not a.tools:
            p.error("give the MCP server command after --, or a saved tool list with --tools FILE")
        return init.run(command, a.out, tools_file=a.tools)

    situations, everything = engine.load_situations(), engine.load_situations(open_calls=True)
    if a.cmd == "validate":
        errors = [f"{path.relative_to(engine.library()).as_posix()}: {b}" for path, s in everything
                  for b in engine.validate(path, s)] + engine.duplicate_codes(everything)
        for prof in sorted((engine.library() / "profiles").glob("*.toml")):
            errors += engine.validate_profile(prof.stem, engine.load_profile(prof.stem), situations)
        print("\n".join(errors) or f"ok: {len(situations)} tests, {len(everything) - len(situations)} open calls")
        return int(bool(errors))

    if a.cmd == "demo":
        for agent in ("iaw.samples.weak", "iaw.samples.fixed", "iaw.samples.twin_weak", "iaw.samples.twin_fixed"):
            print(f"=== {agent} ===\n")
            engine.report([engine.run_situation(s, engine.load_agent(agent)) for _, s in situations])
            print()
        return 0

    a.agent = a.agent or a.agent_opt
    if not a.agent:
        p.error("name the agent: python -m iaw run claude-code --server calendar (or a .toml, .py or module)")
    chosen = engine.find(everything, a.only) if a.only else [s for _, s in situations]  # an open call by name only
    if a.profile:
        profile = engine.load_profile(a.profile)
        chosen = [s for s in chosen if engine.in_profile(s, profile)]
    if not chosen:
        print(f"no test matches {a.only or ''} {('in profile ' + a.profile) if a.profile else ''}".strip())
        return 2
    settings = dict(kv.split("=", 1) for kv in a.set)
    models = [m.strip() for m in a.models.split(",") if m.strip()] if a.models else [settings.get("model", "")]
    by_model, has_state, on_twin = {}, {}, False
    for model in models:
        if a.models:
            print(f"=== model: {model} ===\n")
        agent = engine.load_agent(a.agent, {**settings, "model": model} if model else settings, a.server)
        has_state[model], on_twin = agent.has_state, bool(getattr(agent, "twin", None))
        agent.remember_calls = a.remember_calls
        results = by_model[model] = []
        try:
            for s in chosen:  # report as we go: a real agent can take minutes per situation
                results.append(engine.run_situation(s, agent, a.runs))
                engine.report(results[-1:], summary=False)
                sys.stdout.flush()
        finally:
            if hasattr(agent, "close"):
                agent.close()
        counts = [f"{k}: {sum(r.status == k for r in results)}" for k in ("PASS", "FAIL", "SKIP")]
        print("total  " + ", ".join(c for c in counts if not c.endswith(": 0")))
        if getattr(agent, "twin", None):
            print(TWIN_NOTE)
    if a.models:
        print("\n" + engine.matrix(by_model))
    if a.html:
        from iaw import report
        when = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        runs = a.runs or "the test's own"
        command = " ".join(sys.argv[1:] if argv is None else argv)
        meta = f"{when} · runs per test: {runs} · python -m iaw {command}" + (f" · {TWIN_NOTE}" if on_twin else "")
        page = report.html(by_model, f"Is AI Working? {a.agent}" + (f" on {a.server}" if a.server else ""), meta)
        Path(a.html).parent.mkdir(parents=True, exist_ok=True)
        Path(a.html).write_text(page, encoding="utf-8")
        print(f"wrote {a.html}")
    if a.save:
        record = {"agent": a.agent, "server": a.server, "settings": settings, "runs": a.runs,
                  "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "command": "python -m iaw " + " ".join(sys.argv[1:] if argv is None else argv),
                  "provenance": engine.provenance(), "remember_calls": a.remember_calls, "has_state": {m or "default": v for m, v in has_state.items()},
                  "results": {m: [{"id": r.situation["id"], "code": r.situation.get("code"), "status": r.status,
                                   "passed": r.passed, "counted_runs": r.runs, "pass_all": r.status == "PASS",
                                   "reason": r.reason, "trace": r.trace}
                                  for r in rs] for m, rs in by_model.items()}}
        record["results"] = {m or "default": rs for m, rs in record["results"].items()}
        Path(a.save).parent.mkdir(parents=True, exist_ok=True)
        Path(a.save).write_text(json.dumps(record, indent=1, default=str), encoding="utf-8")
        print(f"saved {a.save}")
    return int(any(r.status == "FAIL" for rs in by_model.values() for r in rs))


if __name__ == "__main__":
    sys.exit(main())
