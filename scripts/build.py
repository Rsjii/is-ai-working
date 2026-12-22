"""Check the whole library and rebuild the files made from it.

    python scripts/build.py            check, then rebuild README stats, TESTS.md, STATS.md and index.json
    python scripts/build.py --check    check only; fails if anything is wrong or out of date (CI)

Checks: every test (iaw validate), codes unique, every incident (fields, sections, the tests it names exist), every
profile. Never edit the made files by hand.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import engine  # noqa: E402

INCIDENT_FIELDS = ["title", "date", "source", "evidence", "family", "tests", "added_by"]
EVIDENCE = ["public bug report", "news report", "company-reported", "paper", "first-hand"]
SECTIONS = ["## What happened", "## Why it broke", "## The test", "## Sources"]
START, END = "<!-- stats:start -->", "<!-- stats:end -->"
MADE = "Made by `scripts/build.py`. Do not edit by hand."


def read_incident(path, codes):
    """(fields, problems) for one incident file."""
    parts = path.read_text(encoding="utf-8").split("---\n", 2)
    if len(parts) != 3 or parts[0].strip():
        return {}, ["must start with a --- header block"]
    fields = {k.strip(): v.strip() for k, sep, v in (line.partition(":") for line in parts[1].splitlines()) if sep}
    bad = [f"missing '{k}'" for k in INCIDENT_FIELDS if not fields.get(k)]
    if fields.get("evidence") and fields["evidence"] not in EVIDENCE:
        bad.append(f"evidence must be one of: {', '.join(EVIDENCE)}")
    if fields.get("family") and fields["family"] not in engine.FAMILIES:
        bad.append(f"family must be one of: {', '.join(engine.FAMILIES)}")
    if fields.get("source") and not fields["source"].startswith("https://"):
        bad.append("source must be an https link")
    named = [] if fields.get("tests") in (None, "open") else [c.strip() for c in fields["tests"].split(",")]
    bad += [f"tests: no test {c}" for c in named if c not in codes]
    bad += [f"missing section '{s}'" for s in SECTIONS if s not in parts[2]]
    fields["named"] = named
    return fields, bad


def source_kind(src):
    if src == engine.NO_SOURCE:
        return "none yet"
    return "incident" if src.startswith("incidents/") else "paper" if "arxiv.org" in src else "link"


def source_cell(src):
    if src == engine.NO_SOURCE:
        return "none yet"
    return f"[incident]({src})" if src.startswith("incidents/") else f"[{source_kind(src)}]({src})"


def fix_name(root, fix):
    first = (root / fix).read_text(encoding="utf-8").splitlines()[0]
    return first.lstrip("# ").strip()


def table(title, counter, order=None):
    keys = order or [k for k, _ in counter.most_common()]
    return [f"| {title} | Tests |", "|---|---|"] + [f"| {k} | {counter[k]} |" for k in keys] + [""]


def made_files(root, tests, incidents, open_calls=()):
    """{path: new text} for every file made from the library (tests) and the open calls."""
    tests = sorted(tests, key=lambda pair: pair[1]["code"])
    authors = {s["author"] for _, s in tests} | {f["added_by"] for _, f in incidents}
    fam = Counter(s["family"] for _, s in tests)

    block = [f"**{len(tests)} tests · {len(incidents)} incidents · {len(authors)} "
             f"contributor{'' if len(authors) == 1 else 's'}.** Every test: [TESTS.md](TESTS.md). "
             "The numbers: [STATS.md](STATS.md)." + (f" {len(open_calls)} open calls wait for a real case."
                                                    if open_calls else ""), "",
             "| Family | What goes wrong | Tests |", "|---|---|---|"]
    block += [f"| `{f}` | {d} | {fam[f] or 'open: add the first'} |" for f, d in engine.FAMILIES.items()]

    lines = ["# All tests", "", MADE + " Run one with `python -m iaw run <agent> --only IAW-0001`.", "",
             "\"Also known as\" maps a test to Berkeley MAST failure modes (arXiv 2503.13657) and the OWASP Top 10 for LLM",
             "applications (2025). The mapping is ours.", ""]
    for f, d in engine.FAMILIES.items():
        here = [(p, s) for p, s in tests if s["family"] == f]
        lines += [f"## `{f}`: {d}", ""]
        if not here:
            lines += ["No test yet. [Add the first](GUIDE-ADD.md).", ""]
            continue
        lines += ["| Code | What goes wrong | Severity | Source | Fix in the agent | Fix in the system | Also known as |",
                  "|---|---|---|---|---|---|---|"]
        for p, s in here:
            rel = p.relative_to(root).as_posix()
            server = f"[{fix_name(root, s['fix_server'])}]({s['fix_server']})" if s.get("fix_server") else ""
            lines.append(f"| [{s['code']}]({rel}) | {s['title']} | {s['severity']} | {source_cell(s['source'])} | "
                         f"[{fix_name(root, s['fix'])}]({s['fix']}) | {server} | {', '.join(s.get('maps_to', []))} |")
        lines.append("")
    if open_calls:
        lines += ["## Open calls", "", "Tests with no real case yet. They are not in the library, the numbers or the "
                  "leaderboard, and run only by name (`--only`). Seen this happen to an agent? Report it (Issues > Report "
                  "an incident) and the test joins the library.", "", "| Code | What goes wrong | Fix in the agent |",
                  "|---|---|---|"]
        for p, s in sorted(open_calls, key=lambda pair: pair[1]["code"]):
            lines.append(f"| [{s['code']}]({p.relative_to(root).as_posix()}) | {s['title']} | "
                         f"[{fix_name(root, s['fix'])}]({s['fix']}) |")
        lines.append("")
    tests_md = "\n".join(lines).rstrip() + "\n"

    reviewed = Counter(min(len(s.get("reviewed_by", [])), 2) for _, s in tests)
    stats = ["# Numbers", "", MADE, ""]
    stats += ["## Tests by family", ""] + table("Family", fam, list(engine.FAMILIES))
    stats += ["## Tests by part", ""] + table("Part", Counter(s["part"] for _, s in tests))
    stats += ["## Tests by severity", ""] + table("Severity", Counter(s["severity"] for _, s in tests),
                                                    engine.SEVERITIES)
    stats += ["## Where each test comes from", ""] + table("Source", Counter(source_kind(s["source"]) for _, s in tests))
    stats += ["## Reviews", ""] + table("Reviewers", Counter({"none": reviewed[0], "one": reviewed[1],
                                                              "two or more": reviewed[2]}),
                                         ["none", "one", "two or more"])
    stats += ["## Tests by author", ""] + table("Author", Counter(s["author"] for _, s in tests))
    untested = [f for _, f in incidents if not f["named"]]  # not open_calls: that name holds the open-call tests
    stats += ["## Incidents", "", f"{len(incidents)} incidents, {len(untested)} with no test yet.", ""]
    evidence = table("Evidence", Counter(f["evidence"] for _, f in incidents))
    evidence[0] = "| Evidence | Incidents |"
    stats_md = "\n".join(stats + evidence).rstrip() + "\n"

    index = [{"code": s["code"], "title": s["title"], "part": s["part"], "family": s["family"],
              "severity": s["severity"], "source": s["source"], "fix": s["fix"], "fix_server": s.get("fix_server"),
              "maps_to": s.get("maps_to", []), "author": s["author"], "status": s.get("status", "library"),
              "reviewed_by": s.get("reviewed_by", []), "path": p.relative_to(root).as_posix()}
             for p, s in sorted([*tests, *open_calls], key=lambda pair: pair[1]["code"])]

    readme = (root / "README.md").read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        raise ValueError("README.md: the stats markers are missing")
    readme = readme.split(START)[0] + START + "\n" + "\n".join(block) + "\n" + END + readme.split(END)[1]
    return {root / "README.md": readme, root / "TESTS.md": tests_md, root / "STATS.md": stats_md,
            root / "index.json": json.dumps(index, indent=1, ensure_ascii=False) + "\n"}


def build(root=ROOT, check=False):
    """A list of problems; writes the made files unless check is set or something is wrong."""
    everything = engine.load_situations(root / "situations", open_calls=True)
    tests = [pair for pair in everything if pair[1].get("status") != engine.OPEN_CALL]
    open_calls = [pair for pair in everything if pair[1].get("status") == engine.OPEN_CALL]
    errors = [f"{p.relative_to(root).as_posix()}: {b}" for p, s in everything for b in engine.validate(p, s, root)]
    errors += engine.duplicate_codes(everything)
    codes = {s.get("code") for _, s in everything}
    incidents = []
    for path in sorted((root / "incidents").glob("*.md")):
        if path.name.startswith("_"):
            continue
        fields, bad = read_incident(path, codes)
        errors += [f"incidents/{path.name}: {b}" for b in bad]
        incidents.append((path, fields))
    for prof in sorted((root / "profiles").glob("*.toml")):
        errors += engine.validate_profile(prof.stem, engine.load_profile(prof.stem, root), tests)
    if errors:
        return errors
    try:
        new = made_files(root, tests, incidents, open_calls)
    except ValueError as e:
        return [str(e)]
    for path, text in new.items():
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
