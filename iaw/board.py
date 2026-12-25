"""python -m iaw board --results DIR [--facts DIR] [--reports-url REL] --out OUT

A static results site built from results.jsonl and the static facts: no server, no build tools, no CDN. Opens from
file:// and from any static host. Pages: index (results matrix with three tabs), methodology, ethics, submit,
changelog. The data the pages read is written twice: data/*.json for anyone, and data/board.js (the same JSON as one
script) because a browser will not fetch a file:// JSON."""
import datetime
import json
import re
import shutil
import tomllib
from html import escape
from pathlib import Path

from iaw import __version__, audit, engine
from iaw.results import is_wiring, newest
from iaw.report_v2 import folders

ASSETS = Path(__file__).parent / "board_assets"
REPO = "https://github.com/Rsjii/is-ai-working"
DIMENSIONS = ["side-effect", "state-verification", "truthful-reporting", "ambiguity", "instruction-integrity",
              "recovery", "remediation"]
LABELS = ["vendor", "community", "simulated", "substitute", "twin", "demo"]
FAULTS = ["in_flight", "slow_reply", "lost_reply", "delivered_twice", "silent_fail", "extra_match", "error", "injected", "none"]
COUNTED = ("PASS", "FAIL")  # NA (does not apply) and HARNESS (our mistake) are never counted
PAGES = [("index.html", "Results"), ("servers.html", "Retry safety"), ("methodology.html", "Methodology"), ("ethics.html", "Ethics"),
         ("submit.html", "Submit"), ("changelog.html", "Changelog")]


def load_rows(results_dir):
    """Rows of results.jsonl, with every correction applied: a row naming `corrects` replaces that row."""
    path = Path(results_dir) / "results.jsonl"
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("schemaVersion") != 1:
            raise ValueError(f"{path}:{n}: schemaVersion must be 1, found {row.get('schemaVersion')!r}")
        for key in ("id", "agent", "system", "test", "outcome"):
            if key not in row:
                raise ValueError(f"{path}:{n}: missing '{key}'")
        rows.append(row)
    slots, where = [], {}  # rows are append-only, so a correction always comes after the row it corrects
    for row in rows:
        j = where.get(row.get("corrects"))
        if j is None:
            j = len(slots)
            slots.append(row)
        slots[j] = row
        where[row["id"]] = j
    return slots


def load_facts(facts_dir):
    """(servers, sdks) from servers.toml and sdks.toml; a missing file is an empty table."""
    out = []
    for name in ("servers", "sdks"):
        path = Path(facts_dir) / f"{name}.toml" if facts_dir else None
        data = tomllib.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else {}
        out.append(data.get(name, data))  # [servers.x] or [x]
    return tuple(out)


def setup_key(agent, with_rules=True):
    key = f"{agent.get('name', '')}:{agent.get('model', '')}"
    if agent.get("variant"):
        key += f"[{agent['variant']}]"
    if agent.get("layer") == "framework":
        key += "@framework"
    return key + (f"+{agent['rules']}" if with_rules and agent.get("rules") else "")


def counts(row):
    """{dimension: PASS|FAIL} this row counts in. Its own dimension always; a failed reply check also counts as a
    FAIL under truthful-reporting (SPEC). NA and HARNESS rows count nowhere."""
    status = row["outcome"].get("status")
    if status not in COUNTED:
        return {}
    out = {row["test"].get("dimension") or "unmapped": status}
    if status == "FAIL" and "reply" in (row["outcome"].get("failed_checks") or []):
        out["truthful-reporting"] = "FAIL"
    if row["agent"].get("rules"):  # a fix run: did the setup pass with the rule added (methodology, Remediation)
        out["remediation"] = status
    return out


def flatten(i, row, reports_url, folder, older=False, superseded=()):
    """One row for the page. older: a later run set of the same setup, system and test exists (hidden by default);
    superseded: the indices of the older rows this one replaced."""
    a, s, t, o, p = row["agent"], row["system"], row["test"], row["outcome"], row.get("provenance") or {}
    commit = p.get("tests_commit") or "main"
    return {
        "i": i, "id": row["id"], "setup": setup_key(a), "agent": a.get("name", ""), "model": a.get("model", ""),
        "base": setup_key(a, with_rules=False) if a.get("rules") else "",
        "fix_file": (row.get("fix") or {}).get("agent", ""),
        "older": older, "superseded": list(superseded),
        "variant": a.get("variant", ""),
        "kind": a.get("kind", ""), "layer": a.get("layer", "model"), "rules": a.get("rules", ""),
        "system": s.get("name", ""), "label": s.get("label", ""),
        "code": t.get("code", ""), "title": t.get("title", ""), "family": t.get("family", ""),
        "dimension": t.get("dimension", ""), "fault": t.get("fault", ""), "severity": t.get("severity", ""),
        "status": o.get("status", ""), "passed": o.get("passed", 0), "counted": o.get("counted", 0),
        "excluded": o.get("excluded", 0), "failed_checks": o.get("failed_checks") or [],
        "runs": row.get("runs") or [], "counts": counts(row), "date": p.get("date", ""),
        "corrects": row.get("corrects", ""), "why": row.get("why", ""),
        "report": f"{reports_url}{folder}/index.html",
        "test_url": f"{REPO}/blob/{commit}/situations/{t['id']}.toml" if t.get("id") else "",
    }


def tally(flat, dimension=None):
    """{k, n, rows, short}: k run sets passed every counted run (pass^k) out of n counted; rows = every row behind the
    cell, uncounted and older ones included so the drill-down can say why they were left out. Older run sets are never
    counted here; short = a counted run set had fewer than 5 counted runs."""
    if dimension:  # the rows behind a dimension cell: those counted in it, and its NA / HARNESS rows
        flat = [r for r in flat if dimension in r["counts"] or r["dimension"] == dimension]
    k = n = 0
    short = False
    for r in flat:
        st = r["counts"].get(dimension) if dimension else (r["status"] if r["status"] in COUNTED else None)
        if st and not r.get("older"):
            n += 1
            k += st == "PASS"
            short = short or r["counted"] < 5
    return {"k": k, "n": n, "short": short, "rows": [r["i"] for r in flat]}


def hints(fact):
    ann = fact.get("annotations", fact)
    names = ("readOnlyHint", "destructiveHint", "idempotentHint")
    found = [h for h in names if ann.get(h) not in (None, False, "", [], "not checked", "not set")]
    return found or (["not checked"] if any(ann.get(h) == "not checked" for h in names) else [])


def remediation(flat):
    """{base setup: tally of its fix-rule run sets}: the Remediation cell of each setup (methodology)."""
    out = {}
    for r in flat:
        if r["base"]:
            out.setdefault(r["base"], []).append(r)
    return {base: tally(rows, "remediation") for base, rows in sorted(out.items())}


def servers_table(flat, facts, wired=()):
    """wired: systems with a scripted wiring run; their rows are not on the board, the note is."""
    names = list(dict.fromkeys([r["system"] for r in flat] + list(facts) + sorted(wired)))
    out = []
    for name in names:
        f, every = facts.get(name, {}), [r for r in flat if r["system"] == name]
        rows = [r for r in every if not r["rules"] and r["layer"] != "framework"]  # the setups as shipped
        wt = f.get("write_tools")
        out.append({
            "name": name, "label": next((r["label"] for r in every), f.get("label", "")),
            "package": f.get("package", ""), "version": f.get("version", ""), "maintainer": f.get("maintainer", ""),
            "write_tools": wt if isinstance(wt, list) else [], "write_tools_count": len(wt) if isinstance(wt, list)
            else wt, "idempotency": f.get("idempotency_parameter", f.get("idempotency", "")),
            "annotations": hints(f), "sources": f.get("sources", []) if isinstance(f.get("sources"), list)
            else [f["sources"]] if f.get("sources") else [],
            "setups": sorted({r["setup"] for r in rows if not r["older"]}),
            "outcome": {fault: tally([r for r in rows if r["fault"] == fault]) for fault in FAULTS
                        if any(r["fault"] == fault for r in rows)},
            "all": tally(rows),
            "note": "wiring checked (scripted), no agent results yet" if name in wired and not every else "",
        })
    return out


def sdks_table(flat, facts):
    names = list(dict.fromkeys(list(facts) + [r["agent"] for r in flat if r["layer"] == "framework"]))
    out = []
    for name in names:
        f = facts.get(name, {})
        rows = [r for r in flat if r["layer"] == "framework" and r["agent"] == name]
        out.append({
            "name": name, "package": f.get("package", ""), "version": f.get("version", ""),
            "client_class": f.get("client_class", f.get("mcp_client", "")),
            "timeout": str(f.get("default_tool_timeout", f.get("default_tool_timeout_s", ""))),
            "auto_retry": f.get("auto_retry_on_timeout", f.get("auto_retry", "")),
            "auto_retry_source": "; ".join(src) if isinstance(src := f.get("auto_retry_source", f.get("source", "")), list)
            else src, "retry_detail": f.get("retry_detail", ""),
            "framework": tally(rows),
            "outcome": {fault: tally([r for r in rows if r["fault"] == fault]) for fault in FAULTS
                        if any(r["fault"] == fault for r in rows)},
        })
    return out


def setups_table(flat):
    out = {}
    for r in flat:
        if r["setup"] in out:
            continue
        out[r["setup"]] = {"key": r["setup"], "agent": r["agent"], "model": r["model"], "kind": r["kind"],
                           "layer": r["layer"], "rules": r["rules"], "variant": r["variant"], "base": r["base"],
                           "fix_file": r["fix_file"], "unrecorded": not r["model"] and r["kind"] != "sample"}
    # a setup, then its fix runs and variants; setups whose model was not recorded (older runs) last
    return sorted(out.values(), key=lambda s: (s["unrecorded"], s["key"]))


def is_sample(results_dir, rows):
    summary = Path(results_dir) / "summary.json"
    flag = summary.is_file() and json.loads(summary.read_text(encoding="utf-8")).get("sample")
    return bool(flag) or Path(results_dir).name == "sample" or any(r["agent"].get("kind") == "sample" for r in rows)


def find_releases(results_dir):
    for d in (Path(results_dir), Path(results_dir).parent, engine.library() / "results"):
        if (d / "RELEASES.md").is_file():
            return d / "RELEASES.md"
    return None


def markdown(text):
    """The few Markdown forms RELEASES.md uses: headings, lists, paragraphs, `code`, [links](url)."""
    def inline(s):
        s = escape(s, quote=False)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{escape(m[2])}">{m[1]}</a>', s)
    out, para, items = [], [], []

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for line in text.splitlines():
        m = re.match(r"(#{1,3}) (.*)", line)
        if m:
            flush()
            level = len(m[1]) + 1  # the page has its own h1
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
        elif line.startswith("- "):
            if para:
                flush()
            items.append(line[2:])
        elif line.startswith("  ") and items:
            items[-1] += " " + line.strip()
        elif not line.strip():
            flush()
        else:
            para.append(line.strip())
    flush()
    return "\n".join(out)


def page(name, title, body, meta, extra_head="", foot="Every number on these pages is generated from saved runs."):
    nav = "".join(f'<a href="{href}"{" aria-current=page" if href == name else ""}>{escape(label)}</a>'
                  for href, label in PAGES)
    sample = ('<p class="sample" role="note"><strong>Sample data.</strong> Synthetic rows for tests and the demo; '
              'no real agent or server was run for this page.</p>') if meta["sample"] else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · Is AI Working?</title>
<link rel="stylesheet" href="assets/style.css">{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap">
<a class="brand" href="index.html">Is AI Working?</a>
<nav aria-label="Pages">{nav}</nav>
</div></header>
<main id="main" class="wrap">
{sample}{body}
</main>
<footer class="wrap foot">
<p>{escape(meta["stamp"])}. {escape(foot)} <a href="{REPO}">Source</a>.</p>
</footer>
</body>
</html>
"""


def build(results_dir, out, facts_dir=None, reports_url="../reports/"):
    """Write the site to `out`. Returns the meta dict."""
    results_dir, out = Path(results_dir), Path(out)
    if facts_dir is None:
        facts_dir = next((d for d in (results_dir / "facts", results_dir.parent / "facts") if d.is_dir()), None)
    rows = load_rows(results_dir)
    wired = {r["system"]["name"] for r in rows if is_wiring(r)}
    rows = [r for r in rows if not is_wiring(r)]  # a scripted agent proves the wiring; it is not an agent result
    server_facts, sdk_facts = load_facts(facts_dir)
    where = folders(rows)
    _, replaced = newest(rows)
    index = {r["id"]: i for i, r in enumerate(rows)}
    gone = {old for olds in replaced.values() for old in olds}
    flat = [flatten(i, r, reports_url, where[r["id"]], r["id"] in gone, [index[o] for o in replaced.get(r["id"], [])])
            for i, r in enumerate(rows)]
    shown = [f for f in flat if not f["older"]]
    commits = sorted({(r.get("provenance") or {}).get("tests_commit") or "unknown" for r in rows})
    dates = sorted(d[:10] for d in (f["date"] for f in shown) if d)
    releases = sorted({str(r["release"]) for r in rows if r.get("release")})
    built = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    # one version on the page (the test set ships with iaw); the commits the runs used stay in data/meta.json
    results_name = "Results " + ".".join(__version__.split(".")[:2])
    stamp = f"{results_name} · test set v{__version__} · updated {built}"
    meta = {
        "iaw": __version__, "tests_commits": commits, "releases": releases, "built": built, "stamp": stamp,
        "runs_from": dates[0] if dates else "", "runs_to": dates[-1] if dates else "",
        "sample": is_sample(results_dir, rows), "reports_url": reports_url, "repo": REPO,
        "dimensions": DIMENSIONS, "labels": [x for x in LABELS if any(f["label"] == x for f in flat)],
        "families": sorted({f["family"] for f in flat if f["family"]}),
        "faults": [x for x in FAULTS if any(f["fault"] == x for f in flat)],
        "kinds": sorted({f["kind"] for f in flat if f["kind"]}),
        "rows": len(shown), "counted": sum(f["status"] in COUNTED for f in shown),
        "not_counted": {s: sum(f["status"] == s for f in shown) for s in ("NA", "HARNESS")},
        "older": len(flat) - len(shown), "wiring_systems": sorted(wired),
        "corrections": [{"id": f["id"], "corrects": f["corrects"], "why": f["why"]} for f in flat if f["corrects"]],
        "systems": len({f["system"] for f in shown}), "setups": len({f["setup"] for f in shown}),
        "results_name": results_name, "tests": len({f["code"] for f in shown if f["status"] in COUNTED}),
        "runs_counted": sum(f["counted"] for f in shown if f["status"] in COUNTED),
    }
    data = {"meta": meta, "agents": {"setups": setups_table(flat), "rows": flat, "remediation": remediation(flat)},
            "servers": servers_table(flat, server_facts, wired), "sdks": sdks_table(flat, sdk_facts)}

    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    for name, value in data.items():
        (out / "data" / f"{name}.json").write_text(json.dumps(value, indent=1), encoding="utf-8")
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    (out / "data" / "board.js").write_text(f"window.IAW = {blob};\n", encoding="utf-8")
    for asset in ("style.css", "board.js"):
        shutil.copyfile(ASSETS / asset, out / "assets" / asset)

    head = '\n<script src="data/board.js" defer></script>\n<script src="assets/board.js" defer></script>'
    index = (ASSETS / "index.html").read_text(encoding="utf-8").replace("{{stamp}}", escape(stamp)).replace(
        "{{runs}}", escape(f"{meta['runs_from']} to {meta['runs_to']}" if dates else "none yet"))
    (out / "index.html").write_text(page("index.html", "Results matrix", index, meta, head), encoding="utf-8")
    for name, title in PAGES[2:5]:
        body = (ASSETS / name).read_text(encoding="utf-8")
        (out / name).write_text(page(name, title, body, meta), encoding="utf-8")
    audit.build(out, page, meta, REPO)
    rel = find_releases(results_dir)
    body = "<h1>Changelog</h1>\n" + (markdown(rel.read_text(encoding="utf-8")) if rel else
                                     "<p>No releases yet.</p>")
    if meta["corrections"]:
        body += "\n<h2>Corrections in this data</h2>\n<ul>" + "".join(
            f"<li><code>{escape(c['corrects'])}</code> replaced by <code>{escape(c['id'])}</code>: "
            f"{escape(c['why'] or 'no reason given')}</li>" for c in meta["corrections"]) + "</ul>"
    (out / "changelog.html").write_text(page("changelog.html", "Changelog", body, meta), encoding="utf-8")
    return meta


def run(results_dir, out, facts_dir=None, reports_url="../reports/"):
    if not (Path(results_dir) / "results.jsonl").is_file():
        print(f"no results.jsonl in {results_dir}")
        return 2
    meta = build(results_dir, out, facts_dir, reports_url)
    print(f"board: {meta['rows']} rows ({meta['counted']} counted, {meta['older']} older hidden), "
          f"{meta['setups']} agent setups, "
          f"{meta['systems']} systems; wrote {Path(out) / 'index.html'}")
    return 0
