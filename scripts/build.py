"""Check every file in cases/ and rebuild the lists in README.md, problems/README.md and parts/*.md.

    python scripts/build.py            check and rebuild
    python scripts/build.py --check    check only; fails if a table is out of date (CI)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["title", "company", "built", "part", "status", "verdict", "stuck_at", "evidence", "date", "source", "added_by"]
ALLOWED = {
    "part": ["support chat", "voice", "coding", "documents", "agents", "other"],
    "status": ["live", "pilot", "experiment", "prototype", "stopped", "not stated"],
    "verdict": ["Working", "Partly", "Not working", "Not proven"],
    "stuck_at": ["wrong answers", "testing", "cost", "data", "speed", "permissions", "handover to people",
                 "repeated actions", "measuring results", "other"],
    "evidence": ["company-reported", "news report", "public post", "public bug report", "first-hand"],
}
SECTIONS = ["## What was built", "## Is it working?", "## Where it got stuck", "## What fixed it", "## Still open",
            "## Sources"]
START, END = "<!-- cases:start -->", "<!-- cases:end -->"


def read_case(path):
    """Return (fields, problems) for one case file."""
    text = path.read_text(encoding="utf-8")
    parts = text.split("---\n", 2)
    if len(parts) != 3 or parts[0].strip():
        return {}, ["must start with a --- header block"]
    fields = {}
    for line in parts[1].splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    bad = [f"missing '{k}'" for k in REQUIRED if not fields.get(k)]
    bad += [f"{k} must be one of: {', '.join(v)}" for k, v in ALLOWED.items() if fields.get(k) and fields[k] not in v]
    if fields.get("source") and not fields["source"].startswith("https://"):
        bad.append("source must be an https link")
    bad += [f"missing section '{s}'" for s in SECTIONS if s not in parts[2]]
    return fields, bad


def cell(text):
    return text.replace("|", "\\|")


def build(root=ROOT, check=False):
    """Return a list of errors; write the tables unless check is set."""
    cases, errors = [], []
    for path in sorted((root / "cases").glob("*.md")):
        if path.name.startswith("_"):
            continue
        fields, bad = read_case(path)
        errors += [f"cases/{path.name}: {b}" for b in bad]
        cases.append((path.name, fields))
    if errors:
        return errors

    order = ALLOWED["verdict"]
    cases.sort(key=lambda c: (order.index(c[1]["verdict"]), c[1]["title"].lower()))
    counts = " · ".join(f"{v}: {n}" for v in order if (n := sum(f["verdict"] == v for _, f in cases)))
    table = [f"**{len(cases)} cases.** {counts}", "", "| Case | What was built | Part | Verdict | Where it got stuck | Evidence |",
             "|---|---|---|---|---|---|"]
    table += [f"| [{cell(f['title'])}](cases/{name}) | {cell(f['built'])} | {f['part']} | {f['verdict']} | {f['stuck_at']} | {f['evidence']} |"
              for name, f in cases]

    blocks = {root / "README.md": table}
    for part in ALLOWED["part"][:-1]:  # "other" has no page
        here = [f"- [{f['title']}](../cases/{n}) ({f['verdict']}, {f['stuck_at']})" for n, f in cases if f["part"] == part]
        blocks[root / "parts" / f"{part.replace(' ', '-')}.md"] = here or ["No case yet. Add the first one."]
    new_files = {}
    for path, block in blocks.items():
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if START not in old or END not in old:
            return [f"{path.relative_to(root).as_posix()}: list markers are missing"]
        new_files[path] = old.split(START)[0] + START + "\n" + "\n".join(block) + "\n" + END + old.split(END)[1]

    lines = ["# Where it gets stuck", "", "Made from the case files by `scripts/build.py`. Do not edit by hand.", ""]
    for place in ALLOWED["stuck_at"]:
        here = [(n, f) for n, f in cases if f["stuck_at"] == place]
        if here:
            lines += [f"## {place[0].upper() + place[1:]}", ""]
            lines += [f"- [{f['title']}](../cases/{n}) ({f['verdict']})" for n, f in here] + [""]
    new_files[root / "problems" / "README.md"] = "\n".join(lines).rstrip() + "\n"

    for path, text in new_files.items():
        if path.exists() and path.read_text(encoding="utf-8") == text:
            continue
        if check:
            errors.append(f"{path.relative_to(root).as_posix()} is out of date: run python scripts/build.py")
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    return errors


if __name__ == "__main__":
    problems = build(check="--check" in sys.argv[1:])
    print("\n".join(problems) if problems else "ok")
    sys.exit(bool(problems))
