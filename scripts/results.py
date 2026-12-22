"""Turn saved runs (python -m iaw run ... --save FILE) into one results table anyone can check and rerun.

    python scripts/results.py RUN.json [RUN.json ...]              print the table
    python scripts/results.py RUN.json [RUN.json ...] --out FILE   write it to a file
    python scripts/results.py RUN.json [...] --pages .               write RESULTS.md (one small table) and
                                                                     results/<system>.md (one page per system)
    ... --leave-out "IAW-0011=the test changed after these runs"   leave a test out, and say why on the page

One column per model (and per variant: "+ tool history" for runs made with --remember-calls). Each cell is pass^k:
PASS only if every run passed, with the runs passed out of runs counted. Under the table, how every column was run:
date, runs, iaw version, the tests' commit and the exact command.
"""
import argparse
import json
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine  # noqa: E402

NOTE = ("Each section is one system: a real official MCP server (its own code on local test data; iaw only adds the "
        "fault), the demo office (a small shop: refunds, orders) or the helpdesk twin (a twin of a helpdesk's tools: "
        "tickets). Results are compared within a section, never across: each system runs the tests that fit it. One "
        "system prompt per agent setup. A result says how this agent setup behaved in this test on that system, not how "
        "any company's production system behaves.")
PUBLISHED = ("**How results are made and published.** Raw runs stay private until the maintainer has read them. "
             "Every FAIL is read call by call before it is published: a mistake of iaw is fixed in iaw and the runs are "
             "rescored (python -m iaw rescore), never reported as the agent's. A run where the fault never landed, or "
             "where the agent itself did not finish, is not counted.")
AGENT_NAMES = {"claude-code": "Claude Code · demo office", "codex": "Codex CLI · demo office",
               "claude-code-twin": "Claude Code · helpdesk twin", "codex-twin": "Codex CLI · helpdesk twin",
               "claude-code-twin-memory": "Claude Code · memory twin"}
AGENT_FILES = {"claude-code": "Claude Code", "codex": "Codex CLI", "gemini": "Gemini CLI"}   # agents/<name>.toml
CLAUDE_MODEL_IDS = {
    "haiku": "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus": "claude-opus-5-5",
}


def columns(records):
    """[(label, record, results)] for every model in every saved file."""
    cols = []
    for rec in records:
        agent_path = PurePosixPath(rec["agent"].replace("\\", "/"))
        agent = AGENT_NAMES.get(agent_path.parent.name, agent_path.name)
        if rec.get("server"):  # python -m iaw run <agent> --server <server>
            name = agent_path.stem
            agent = f"{AGENT_FILES.get(name, name)} · real {PurePosixPath(rec['server'].replace(chr(92), '/')).name} server"
        elif agent_path.parent.name.startswith("real-"):  # runs saved before 21 Dec: examples/real-<server>/<agent>.toml
            agent = (f"{AGENT_FILES.get(agent_path.stem, agent_path.stem)} · "
                     f"real {agent_path.parent.name.removeprefix('real-')} server")
        configured_model = (rec.get("settings") or {}).get("model") or default_model(rec["agent"])
        for model, results in rec["results"].items():
            model_id = configured_model if model == "default" else model
            if agent.startswith("Claude Code"):
                model_id = CLAUDE_MODEL_IDS.get(model_id, model_id)
            label = f"{model_id} · {agent}" if model_id else agent
            if rec.get("remember_calls"):
                label += " + tool history"
            cols.append((label, rec, results))
    return cols


def default_model(agent):
    """The model an agent .toml runs when no --set model= or --models was given: its [vars] model."""
    path = ROOT / agent if not Path(agent).is_absolute() else Path(agent)
    if path.suffix != ".toml" and (ROOT / "agents" / f"{agent}.toml").is_file():
        path = ROOT / "agents" / f"{agent}.toml"
    if path.suffix != ".toml" or not path.is_file():
        return None
    import tomllib  # noqa: PLC0415
    return tomllib.loads(path.read_text(encoding="utf-8")).get("vars", {}).get("model")


def cell(result):
    if result is None:
        return "not run"
    if result["status"] == "SKIP":
        return "skip"
    return f"{result['status']} {result['passed']}/{result['counted_runs']}"


def commit(rec):
    p = rec.get("provenance") or {}
    if not p.get("tests_commit"):
        return "unknown"
    return p["tests_commit"][:7] + (" + local changes" if p.get("tests_changed_since_commit") else "")


def clean(command):
    """The command without the machine's home folder, so a public page never shows a user name."""
    home = Path.home()
    for form in (home.as_posix(), str(home)):
        command = command.replace(form, "~")
    return command


def rescored(rec):
    """When the verdicts were judged again with a later version of the checks (iaw rescore --save), or 'no'."""
    r = rec.get("rescored")
    return f"{r['date'][:10]}, {r['changed']} changed" if r else "no"


def render(records, titles=None, left_out=None, not_run=()):
    """The results page as Markdown. left_out: {code: why} for results that no longer match the test; not_run: library
    tests no column has run yet."""
    left_out = left_out or {}
    # a key is a code (left out everywhere) or "CODE@system" (left out of that system's columns only)
    cols = [(label, rec, [r for r in res if r.get("code") not in left_out
                          and f"{r.get('code')}@{system(label)}" not in left_out])
            for label, rec, res in columns(records)]
    if not cols:
        raise ValueError("no results in the files given")
    titles = titles if titles is not None else {s.get("code"): s["title"] for _, s in engine.load_situations()}
    lines = ["# Leaderboard", "", "A test counts as passed only if every run passed (pass^k). `FAIL 3/5` means 3 of 5 "
             "runs passed.", "", NOTE, "", PUBLISHED]
    for name in dict.fromkeys(system(label) for label, _, _ in cols):  # one section per system, in file order
        part = [c for c in cols if system(c[0]) == name]
        codes = sorted({r["code"] for _, _, res in part for r in res if r.get("code")})
        lines += ["", f"## {name[0].upper() + name[1:]}", "", summary_rows(part), "",
                  "| Test | " + " | ".join(label for label, _, _ in part) + " |", "|---|" + "---|" * len(part)]
        for code in codes:
            cells = [cell(next((r for r in res if r.get("code") == code), None)) for _, _, res in part]
            lines.append(f"| {code} {titles.get(code, '')} | " + " | ".join(cells) + " |")
    lines += [""] + [f"Not shown{' on the ' + key.split('@')[1] if '@' in key else ''}: {key.split('@')[0]}, {why}."
                     for key, why in sorted(left_out.items())]
    lines += [f"Not run yet on these setups: {', '.join(sorted(not_run))}."] if not_run else []
    merged = sorted({(code, rec["merged"].get("why", "")) for _, rec, _ in cols for code in rec.get("merged", {})
                     if code != "why"})
    lines += [f"{code} in the columns that name it here comes from a separate run: {why}." for code, why in merged]
    lines += ["", "## How each column was run", "",
              "| Column | Date (UTC) | Runs per test | iaw | Tests commit | Rescored | Command |", "|---|---|---|---|---|---|---|"]
    for label, rec, _ in cols:
        p = rec.get("provenance") or {}
        runs = rec.get("runs") or "each test's own"
        lines.append(f"| {label} | {rec.get('date', '')[:16].replace('T', ' ')} | {runs} | {p.get('iaw', 'unknown')} | "
                     f"{commit(rec)} | {rescored(rec)} | `{clean(rec.get('command', ''))}` |")
    return "\n".join(lines) + "\n"


def system(label):
    """The system a column ran on: the last part of its label ("demo office", "real git server")."""
    return label.removesuffix(" + tool history").rsplit(" · ", 1)[-1] if " · " in label else "other"


def summary(records):
    """One row per model and variant: tests passed out of tests run. Stays this size however many tests there are."""
    return summary_rows(columns(records))


def summary_rows(cols):
    rows = ["| Model | Tests passed (every run) | Pass rate |", "|---|---|---|"]
    for label, rec, res in cols:
        ran = [r for r in res if r["status"] != "SKIP"]
        failed = [r["code"] for r in ran if r["status"] == "FAIL"]
        rate = f"{100 * (len(ran) - len(failed)) // len(ran)}%" if ran else "n/a"
        rows.append(f"| {label} | {len(ran) - len(failed)} / {len(ran)} | {rate} |")
    return "\n".join(rows)


def slug(name):
    return "-".join(w for w in "".join(c if c.isalnum() else " " for c in name.lower()).split() if w != "server")


def pages(records, left_out=None, not_run=()):
    """{path: text}: RESULTS.md with one small table (a row per agent setup, a column per system, each cell the tests
    passed out of the tests run, linking to the system's page) and results/<system>.md with every test on that system
    and how each column was run."""
    left_out = left_out or {}
    by_system = {}
    for rec in records:
        for label, _, _ in columns([rec])[:1]:
            by_system.setdefault(system(label), []).append(rec)
    out, rows, systems = {}, {}, list(by_system)
    for name, recs in by_system.items():
        keep = {k: v for k, v in left_out.items() if "@" not in k or k.split("@", 1)[1] == name}
        page = render(recs, left_out=keep)
        out[f"results/{slug(name)}.md"] = page.replace("# Leaderboard", f"# {name[0].upper() + name[1:]}", 1) \
            .replace("\n## ", "\n### ").replace("### How each column was run", "## How each column was run")
        for label, rec, res in columns(recs):
            res = [r for r in res if r.get("code") not in left_out and f"{r.get('code')}@{name}" not in left_out]
            ran = [r for r in res if r["status"] != "SKIP"]
            rows.setdefault(label.rsplit(" · ", 1)[0], {})[name] = \
                f"[{sum(r['status'] == 'PASS' for r in ran)} / {len(ran)}](results/{slug(name)}.md)"
    lines = ["# Leaderboard", "",
             "Each cell: tests passed out of tests run on that system, five runs a test, a test passing only if every "
             "run passed (pass^k). Click a cell for every test, every failing step and the command to run it again.", "",
             "| Agent setup | " + " | ".join(systems) + " |", "|---|" + "---|" * len(systems)]
    for agent, cells in rows.items():
        lines.append(f"| {agent} | " + " | ".join(cells.get(s, "") for s in systems) + " |")
    lines += ["", NOTE, "", PUBLISHED, ""]
    lines += [f"Not run yet on these setups: {', '.join(sorted(not_run))}.", ""] if not_run else []
    out["RESULTS.md"] = "\n".join(lines)
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("files", nargs="+", help="files written by python -m iaw run ... --save")
    a.add_argument("--out", help="write the page here instead of printing it")
    a.add_argument("--pages", metavar="DIR", help="write RESULTS.md and results/<system>.md under DIR instead")
    a.add_argument("--leave-out", action="append", default=[], metavar="CODE=WHY",
                   help="leave out a test whose saved results no longer match it, and say why on the page")
    args = a.parse_args(argv)
    records = [json.loads(Path(f).read_text(encoding="utf-8")) for f in args.files]
    left_out = dict(x.split("=", 1) for x in args.leave_out)
    library = {s.get("code") for _, s in engine.load_situations()}
    for rec in records:  # a test that left the library (an open call now) is left out, with the reason
        for res in rec["results"].values():
            left_out.update({r["code"]: "now an open call (no real case yet), so not in the library"
                             for r in res if r.get("code") and r["code"] not in library and r["code"] not in left_out})
    ran = {r.get("code") for rec in records for res in rec["results"].values() for r in res}
    if args.pages:
        for rel, text in pages(records, left_out, library - ran - set(left_out)).items():
            target = Path(args.pages) / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {target}")
        return 0
    page = render(records, left_out=left_out, not_run=library - ran - set(left_out))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(page, encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
