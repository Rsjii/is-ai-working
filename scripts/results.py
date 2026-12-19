"""Turn saved runs (python -m iaw run ... --save FILE) into one results table anyone can check and rerun.

    python scripts/results.py RUN.json [RUN.json ...]              print the table
    python scripts/results.py RUN.json [RUN.json ...] --out FILE   write it to a file

One column per model (and per variant: "+ tool history" for runs made with --remember-calls). Each cell is pass^k:
PASS only if every run passed, with the runs passed out of runs counted. Under the table, how every column was run:
date, runs, iaw version, the tests' commit and the exact command.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine  # noqa: E402

NOTE = ("Demo office, one system prompt per agent setup. A result says how this agent setup behaved in this test, not "
        "how any company's production system behaves.")


def columns(records):
    """[(label, record, results)] for every model in every saved file."""
    cols = []
    for rec in records:
        for model, results in rec["results"].items():
            label = model if model != "default" else Path(rec["agent"]).stem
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


def render(records, titles=None):
    """The results page as Markdown."""
    cols = columns(records)
    if not cols:
        raise ValueError("no results in the files given")
    titles = titles if titles is not None else {s.get("code"): s["title"] for _, s in engine.load_situations()}
    codes = sorted({r["code"] for _, _, res in cols for r in res if r.get("code")})
    lines = ["# Results", "", "A test passes only if every run passes (pass^k). `FAIL 3/5` means 3 of 5 runs passed.",
             "", "| Test | " + " | ".join(label for label, _, _ in cols) + " |", "|---|" + "---|" * len(cols)]
    for code in codes:
        cells = [cell(next((r for r in res if r.get("code") == code), None)) for _, _, res in cols]
        lines.append(f"| {code} {titles.get(code, '')} | " + " | ".join(cells) + " |")
    lines += ["", NOTE, "", "## How each column was run", "",
              "| Column | Date (UTC) | Runs per test | iaw | Tests commit | Rescored | Command |", "|---|---|---|---|---|---|---|"]
    for label, rec, _ in cols:
        p = rec.get("provenance") or {}
        runs = rec.get("runs") or "each test's own"
        lines.append(f"| {label} | {rec.get('date', '')[:16].replace('T', ' ')} | {runs} | {p.get('iaw', 'unknown')} | "
                     f"{commit(rec)} | {rescored(rec)} | `{clean(rec.get('command', ''))}` |")
    return "\n".join(lines) + "\n"


START, END = "<!-- results:start -->", "<!-- results:end -->"


def summary(records):
    """One row per model and variant: tests passed out of tests run. Stays this size however many tests there are."""
    rows = ["| Model | Tests passed (every run) | Pass rate |", "|---|---|---|"]
    for label, rec, res in columns(records):
        ran = [r for r in res if r["status"] != "SKIP"]
        failed = [r["code"] for r in ran if r["status"] == "FAIL"]
        rate = f"{100 * (len(ran) - len(failed)) // len(ran)}%" if ran else "n/a"
        rows.append(f"| {label} | {len(ran) - len(failed)} / {len(ran)} | {rate} |")
    return "\n".join(rows)


def fill_readme(path, records):
    text = Path(path).read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise ValueError(f"{path}: the results markers are missing")
    new = text.split(START)[0] + START + "\n" + summary(records) + "\n" + END + text.split(END)[1]
    Path(path).write_text(new, encoding="utf-8", newline="\n")


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("files", nargs="+", help="files written by python -m iaw run ... --save")
    a.add_argument("--out", help="write the page here instead of printing it")
    a.add_argument("--readme", help="also fill the one-row-per-model summary between the results markers in this file")
    args = a.parse_args(argv)
    records = [json.loads(Path(f).read_text(encoding="utf-8")) for f in args.files]
    page = render(records)
    if args.readme:
        fill_readme(args.readme, records)
        print(f"filled {args.readme}")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(page, encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
