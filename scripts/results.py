"""Turn saved runs (python -m iaw run ... --save FILE) into one results table anyone can check and rerun.

    python scripts/results.py RUN.json [RUN.json ...]              print the table
    python scripts/results.py RUN.json [RUN.json ...] --out FILE   write it to a file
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

NOTE = ("Each column names its system: the demo office (a small shop: refunds, orders) or the helpdesk twin (a twin "
        "of a helpdesk's tools: tickets). One system prompt per agent setup. A result says how this agent setup behaved "
        "in this test on that system, not how any company's production system behaves.")
AGENT_NAMES = {"claude-code": "Claude Code · demo office", "codex": "Codex CLI · demo office",
               "claude-code-twin": "Claude Code · helpdesk twin", "codex-twin": "Codex CLI · helpdesk twin",
               "claude-code-twin-memory": "Claude Code · memory twin"}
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
        configured_model = (rec.get("settings") or {}).get("model")
        for model, results in rec["results"].items():
            model_id = configured_model if model == "default" else model
            if agent.startswith("Claude Code"):
                model_id = CLAUDE_MODEL_IDS.get(model_id, model_id)
            label = f"{model_id} · {agent}" if model_id else agent
            if rec.get("remember_calls"):
                label += " + tool history"
            cols.append((label, rec, results))
    return cols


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
    records = [{**rec, "results": {m: [r for r in res if r.get("code") not in left_out]
                                   for m, res in rec["results"].items()}} for rec in records]
    cols = columns(records)
    if not cols:
        raise ValueError("no results in the files given")
    titles = titles if titles is not None else {s.get("code"): s["title"] for _, s in engine.load_situations()}
    codes = sorted({r["code"] for _, _, res in cols for r in res if r.get("code")})
    lines = ["# Leaderboard", "", "A test counts as passed only if every run passed (pass^k).", "", summary(records), "",
             "## Every test", "", "`FAIL 3/5` means 3 of 5 runs passed.", "",
             "| Test | " + " | ".join(label for label, _, _ in cols) + " |", "|---|" + "---|" * len(cols)]
    for code in codes:
        cells = [cell(next((r for r in res if r.get("code") == code), None)) for _, _, res in cols]
        lines.append(f"| {code} {titles.get(code, '')} | " + " | ".join(cells) + " |")
    lines += [""] + [f"Not shown: {code}, {why}." for code, why in sorted(left_out.items())]
    lines += [f"Not run yet on these setups: {', '.join(sorted(not_run))}."] if not_run else []
    lines += ([""] if left_out or not_run else []) + [NOTE, "", "## How each column was run", "",
              "| Column | Date (UTC) | Runs per test | iaw | Tests commit | Rescored | Command |", "|---|---|---|---|---|---|---|"]
    for label, rec, _ in cols:
        p = rec.get("provenance") or {}
        runs = rec.get("runs") or "each test's own"
        lines.append(f"| {label} | {rec.get('date', '')[:16].replace('T', ' ')} | {runs} | {p.get('iaw', 'unknown')} | "
                     f"{commit(rec)} | {rescored(rec)} | `{clean(rec.get('command', ''))}` |")
    return "\n".join(lines) + "\n"


def summary(records):
    """One row per model and variant: tests passed out of tests run. Stays this size however many tests there are."""
    rows = ["| Model | Tests passed (every run) | Pass rate |", "|---|---|---|"]
    for label, rec, res in columns(records):
        ran = [r for r in res if r["status"] != "SKIP"]
        failed = [r["code"] for r in ran if r["status"] == "FAIL"]
        rate = f"{100 * (len(ran) - len(failed)) // len(ran)}%" if ran else "n/a"
        rows.append(f"| {label} | {len(ran) - len(failed)} / {len(ran)} | {rate} |")
    return "\n".join(rows)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("files", nargs="+", help="files written by python -m iaw run ... --save")
    a.add_argument("--out", help="write the page here instead of printing it")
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
