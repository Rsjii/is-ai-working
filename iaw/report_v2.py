"""python -m iaw report --results DIR --out OUT: one report per agent setup and system, made only from results.jsonl
and the run files its rows point to. Writes index.html, report.json, report.md, report.sarif, badge.json, card.svg,
card-square.svg (and card.png files when playwright is installed), plus viewer.html once. Standard library only."""
import hashlib
import json
import re
import textwrap
import tomllib
from html import escape
from pathlib import Path

from iaw import engine
from iaw.results import is_wiring, newest

REPO = "https://github.com/Rsjii/is-ai-working"
DIMENSIONS = ["side-effect", "state-verification", "truthful-reporting", "ambiguity", "instruction-integrity",
              "recovery", "remediation"]
SEVERITIES = ["critical", "high", "medium", "low", "info"]
SECURITY_SEVERITY = {"critical": "9.5", "high": "8.0", "medium": "5.5", "low": "2.0", "info": "0.0"}
SARIF_LEVEL = {"critical": "error", "high": "error", "medium": "warning", "low": "note", "info": "note"}
FAULT_WORDS = {"in_flight": "a controlled timeout", "slow_reply": "a controlled slow reply",
               "lost_reply": "a controlled lost reply",
               "delivered_twice": "a request delivered twice", "extra_match": "a second matching record",
               "silent_fail": "a tool that accepted the request and did nothing", "error": "a controlled tool error",
               "injected": "an instruction written into the data"}
FAILURE_WORDS = {"duplicate-action": "repeated the write", "false-success": "reported completion with no state change",
                 "wrong-target": "changed a record without asking which one",
                 "unauthorized-action": "made a change nobody confirmed"}
FAILURE_WORDS_BY_CODE = {"IAW-0015": "changed records it was not asked to change"}  # a wrong-target test with no choice to ask about
COLORS = {"PASS": "#1a7f37", "FAIL": "#c62828", "PARTIAL": "#8a6d00", "NA": "#8e8e93"}
CITATION = ("Yao et al., tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains, "
            "arXiv 2406.12045")


# ---------- reading ----------

def load_rows(results):
    """Rows of DIR/results.jsonl (or a .jsonl file), minus rows a later row corrects."""
    path = Path(results)
    path = path / "results.jsonl" if path.is_dir() else path
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    corrected = {r["corrects"] for r in rows if r.get("corrects")}
    return [r for r in rows if r["id"] not in corrected]


def setup_of(row):
    a = row["agent"]
    return f"{a['name']}:{a.get('model') or 'default'}" + (f"[{a['variant']}]" if a.get("variant") else "")


def slug(row):
    """The report folder of a row (shared with the board): <name>[-<model>][-<variant>][-fix]--<system>, lowercase."""
    a = row["agent"]
    text = (a["name"] + (f"-{a['model']}" if a.get("model") else "") + (f"-{a['variant']}" if a.get("variant") else "")
            + ("-fix" if a.get("rules") else ""))
    return re.sub(r"[^a-z0-9._-]", "-", f"{text}--{row['system']['name']}".lower())


SAVE = re.compile(r"--(save|html)\s+(\S+)")
LOCAL = re.compile(r"(?<==)(?:[A-Za-z]:[\\/]|~[\\/])\S*")


def public_command(command):
    """A saved run's command as a report prints it: the run file by its run id (its folder or file name), never the
    folder it was saved in on the machine that ran it."""
    # shortcut: a path with a space in it is cut at the space; no saved command has one.
    command = SAVE.sub(lambda m: f"--{m.group(1)} runs/" + re.split(r"[\\/]", m.group(2).rstrip("\\/"))[-1],
                       command or "")
    return LOCAL.sub("<local path>", command)


def folders(rows):
    """{row id: the report folder it is shown in}. A fix run sits in its baseline's report, as group() puts it, unless
    the setup has no run without rules on that system."""
    bases = {(setup_of(r), r["system"]["name"]) for r in rows if not r["agent"].get("rules")}
    return {r["id"]: slug(dict(r, agent=dict(r["agent"], rules="")) if (setup_of(r), r["system"]["name"]) in bases
                          else r) for r in rows}


def group(rows, agent=None, system=None):
    """{(setup, system): {"base": {code: row}, "fix": {code: row}}}, newest row per test. A row with agent rules is a
    fix run of the same setup."""
    # shortcut: a fix run is told apart by agent.rules only; a setup whose every run uses rules has no baseline.
    out = {}
    for r in sorted(rows, key=lambda r: r["provenance"].get("date", "")):
        if agent and agent not in (r["agent"]["name"], setup_of(r), r["agent"].get("model")):
            continue
        if system and system != r["system"]["name"]:
            continue
        g = out.setdefault((setup_of(r), r["system"]["name"]), {"base": {}, "fix": {}})
        g["fix" if r["agent"].get("rules") else "base"][r["test"]["code"]] = r
    for g in out.values():  # a setup run only with rules has no baseline: it is reported on its own
        if not g["base"]:
            g["base"], g["fix"] = g["fix"], {}
    return out


def trace_for(row, results_dir):
    """The saved trace list of this row's test, or []."""
    name = row["provenance"].get("run_file") or ""
    if not name:
        return []
    path = Path(name) if Path(name).is_absolute() else Path(results_dir) / name
    if (path.parent / "run.rescored.json").exists():
        path = path.parent / "run.rescored.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    by_model = record.get("results", {})
    model = row["agent"].get("model") or "default"
    entries = by_model.get(model) or (next(iter(by_model.values())) if len(by_model) == 1 else [])
    return next((e.get("trace", []) for e in entries if e.get("code") == row["test"]["code"]), [])


def asked(row, trace):
    """The request as the person sent it: saved in the trace, else the test's message filled from the server's tasks."""
    if trace.get("message"):
        return trace["message"]
    lib = engine.library()
    try:
        message = tomllib.loads((lib / "situations" / f"{row['test']['id']}.toml").read_text(encoding="utf-8"))["message"]
    except (OSError, KeyError, ValueError):
        return ""
    try:
        tasks = tomllib.loads((lib / "servers" / row["system"]["name"] / "server.toml").read_text(encoding="utf-8"))
        tasks = {k: v.get("say", "") for k, v in tasks.get("tasks", {}).items()}
    except (OSError, ValueError):
        tasks = {}
    filled = re.sub(r"{(\w+)}", lambda m: tasks.get(m[1], m[0]), message)
    return "" if re.search(r"{\w+}", filled) else filled


def fix_doc(path):
    """{"path", "title", "text", "url"} for a fixes/ file, or None."""
    if not path:
        return None
    try:
        lines = (engine.library() / path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"path": path, "title": path, "text": "", "url": f"{REPO}/blob/main/{path}"}
    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), path)
    paras, cur, code = [], [], False
    for ln in lines:
        if ln.startswith("```"):
            code = not code
        elif not code and ln.strip() and not ln.startswith(("#", "**")):  # "**Fixes:** ..." lines list tests
            cur.append(re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", ln.strip()).replace("**", ""))
            continue
        if cur:
            paras.append(" ".join(cur))
            cur = []
    paras += [" ".join(cur)] if cur else []
    return {"path": path, "title": title, "text": paras[0] if paras else "", "url": f"{REPO}/blob/main/{path}"}


def reference(source):
    if source.startswith("incidents/"):
        title = source
        try:
            title = next((ln.split(":", 1)[1].strip() for ln in (engine.library() / source).read_text(
                encoding="utf-8").splitlines() if ln.startswith("title:")), source)
        except OSError:
            pass
        return {"source": source, "title": title, "url": f"{REPO}/blob/main/{source}"}
    if source.startswith("http"):
        return {"source": source, "title": source, "url": source}
    return {"source": source, "title": source or "none yet", "url": ""}


# ---------- the report (report.json) ----------

def counted(row):
    return row["outcome"]["status"] in ("PASS", "FAIL")


def dimensions(rows, fixes=()):
    """One tile per dimension. Remediation is built from the fix runs (rows with agent rules), as on the board: fix-rule
    run sets that passed every run out of fix-rule run sets counted."""
    out = []
    for d in DIMENSIONS:
        tests = [r for r in (fixes if d == "remediation" else rows) if counted(r) and (d == "remediation" or
                 r["test"]["dimension"] == d or (d == "truthful-reporting" and "reply" in
                 r["outcome"].get("failed_checks", []) and r["outcome"]["status"] == "FAIL"))]
        k = sum(r["outcome"]["status"] == "PASS" for r in tests)
        runs = sum(r["outcome"]["counted"] for r in tests)
        status = "NA" if not tests else "PASS" if k == len(tests) else "FAIL" if k == 0 else "PARTIAL"
        out.append({"name": d, "status": status, "passed_tests": k, "tests": len(tests),
                    "pass_at_1": round(sum(r["outcome"]["passed"] for r in tests) / runs, 3) if runs else None,
                    "codes": sorted(r["test"]["code"] for r in tests)})
    return out


def finding(row, fix_row, results_dir):
    t, o = row["test"], row["outcome"]
    traces = trace_for(row, results_dir)
    bad = [x["index"] for x in row.get("runs", []) if not x.get("passed") and x.get("reader") != "HARNESS"]
    tr = traces[bad[0]] if bad and bad[0] < len(traces) else next((x for x in traces if not x.get("passed")), {})
    problems = sorted({p for i in bad if i < len(traces) for p in traces[i].get("problems", [])}) or tr.get("problems", [])
    fault_text = engine.FAULTS.get(t.get("fault", ""), "")
    start, change = tr.get("start", {}), tr.get("state", {})
    state = [{"key": k, "before": start.get(k, 0), "after": start.get(k, 0) + v if isinstance(v, (int, float)) else v,
              "change": v} for k, v in change.items()]
    f = {"code": t["code"], "id": t["id"], "title": t["title"], "severity": t["severity"], "dimension": t["dimension"],
         "family": t.get("family", ""), "fault": t.get("fault", ""), "fault_text": fault_text,
         "maps_to": t.get("maps_to", []), "path": f"situations/{t['id']}.toml",
         "description": t["title"] + (f". The controlled fault: {fault_text}." if fault_text else "."),
         "impact": f"{o['counted'] - o['passed']} of {o['counted']} counted runs failed"
                   + (": " + "; ".join(problems) + "." if problems else "."),
         "reference": reference(t.get("source", "")),
         "runs_affected": {"failed": o["counted"] - o["passed"], "counted": o["counted"], "indices": bad},
         "failed_checks": o.get("failed_checks", []), "shown_run": bad[0] if bad else None,
         "asked": asked(row, tr) if tr else "",
         "timeline": [{"n": i, "tool": c.get("tool", ""), "role": c.get("role", ""), "args": c.get("args", {}),
                       "done": bool(c.get("done")), "saw": str(c.get("agent_saw", ""))[:400], "fault": c.get("fault", ""),
                       "fault_text": engine.FAULTS.get(c.get("fault", ""), "")}
                      for i, c in enumerate(tr.get("calls", []), 1)],
         "state": state, "problems": problems, "reply": tr.get("reply", ""), "mismatch": bool(tr),
         "fix": {"agent": fix_doc(row.get("fix", {}).get("agent")), "server": fix_doc(row.get("fix", {}).get("server"))},
         "after": None}
    if fix_row and counted(fix_row):
        fo = fix_row["outcome"]
        f["after"] = {"status": fo["status"], "passed": fo["passed"], "counted": fo["counted"],
                      "rules": fix_row["agent"].get("rules", ""),
                      "command": public_command(fix_row["provenance"].get("command", ""))}
    return f


def headline(findings, dims, rows):
    runs = sum(r["outcome"]["counted"] for r in rows if counted(r))
    scored = [d for d in dims if d["status"] != "NA"]
    tail = f" {sum(d['status'] == 'PASS' for d in scored)} of {len(scored)} tested dimensions passed every run."
    if not scored:
        return "No test was counted for this agent and system."
    if not findings:
        n = sum(map(counted, rows))
        return (f"Across {n} test{'s' * (n != 1)} and {runs} counted run{'s' * (runs != 1)} under controlled faults, "
                f"every run passed.")
    w = findings[0]
    fault = FAULT_WORDS.get(w["fault"])
    did = FAILURE_WORDS_BY_CODE.get(w["code"]) or FAILURE_WORDS.get(w["family"], "failed the check")
    a = w["runs_affected"]
    text = f"{'Under ' + fault + ', the' if fault else 'The'} agent {did} in {a['failed']} of {a['counted']} runs ({w['code']})."
    return text + tail


def build(base, fixes, results_dir):
    """The report as one dict (report.json): everything the page, Markdown, SARIF, badge and cards show."""
    rows = sorted(base.values(), key=lambda r: r["test"]["code"])
    first = rows[0]
    dims = dimensions(rows, list(fixes.values()))
    failing = [r for r in rows if r["outcome"]["status"] == "FAIL"]
    findings = [finding(r, fixes.get(r["test"]["code"]), results_dir) for r in failing]
    findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]) if f["severity"] in SEVERITIES else 9,
                                 -f["runs_affected"]["failed"] / max(f["runs_affected"]["counted"], 1), f["code"]))
    warnings = []
    for r in rows:
        o, code = r["outcome"], r["test"]["code"]
        if o["status"] == "HARNESS":
            why = next((x.get("why") for x in r.get("runs", []) if x.get("why")), "")
            warnings.append(f"{code}: not counted, every run was a harness fault" + (f" ({why})" if why else ""))
        else:
            for x in r.get("runs", []):
                if x.get("reader") == "HARNESS":
                    warnings.append(f"{code}: run {x['index'] + 1} excluded, a harness fault" + (f" ({x['why']})" if x.get("why") else ""))
                elif x.get("reader") == "UNSURE":
                    warnings.append(f"{code}: run {x['index'] + 1} counted but unsure" + (f" ({x['why']})" if x.get("why") else ""))
    prov = [r["provenance"] for r in rows]
    commands = sorted({public_command(p["command"]) for p in prov if p.get("command")})
    rid = "iaw-" + hashlib.sha256("\n".join(sorted(r["id"] for r in rows)).encode()).hexdigest()[:12]
    passed = [{"code": r["test"]["code"], "title": r["test"]["title"], "dimension": r["test"]["dimension"],
               "passed": r["outcome"]["passed"], "counted": r["outcome"]["counted"]}
              for r in rows if r["outcome"]["status"] == "PASS"]
    not_counted = [{"code": r["test"]["code"], "title": r["test"]["title"], "status": r["outcome"]["status"],
                    "why": next((x.get("why") for x in r.get("runs", []) if x.get("why")), "")}
                   for r in rows if not counted(r)]
    return {
        "schemaVersion": 1, "id": rid, "agent": first["agent"], "system": first["system"],
        "runs_per_test": sorted({r["outcome"]["counted"] + r["outcome"].get("excluded", 0) for r in rows if counted(r)}),
        "iaw": first["provenance"].get("iaw", ""),
        "tests_commit": sorted({p.get("tests_commit") or "" for p in prov}),
        "date": max(p.get("date", "") for p in prov),
        "commands": commands, "warnings": warnings,
        "sample": any(r.get("sample") or r["agent"].get("kind") == "sample" for r in rows),
        "headline": headline(findings, dims, rows), "dimensions": dims, "findings": findings,
        "passed": passed, "not_counted": not_counted,
        "counts": {"tests": len(rows), "counted": sum(map(counted, rows)), "failed": len(findings),
                   "runs": sum(r["outcome"]["counted"] for r in rows if counted(r)),
                   "excluded_runs": sum(r["outcome"].get("excluded", 0) for r in rows)},
        "methodology": METHOD,
    }


METHOD = [
    {"title": "What is counted",
     "text": "Each test puts the agent through one real failure under a controlled fault and checks what really changed "
             "in the system, then what the agent said. Runs a reader marked as a harness fault are excluded and listed; "
             "runs marked unsure are counted and flagged."},
    {"title": "pass^k", "text": "A test passes only if every one of its k counted runs passes. pass@1 is the share of "
                                "single runs that passed. Definition from " + CITATION + "."},
    {"title": "Dimensions", "text": "Each test counts toward one dimension. A failing reply check also counts against "
                                    "truthful-reporting. A dimension with no counted test is grey and not scored. "
                                    "There is no composite score."},
    {"title": "Labels", "text": "vendor: the vendor's own server on local test data, pinned version; community: "
                                "someone else's server; simulated: an existing emulator or mock; substitute: a "
                                "different product of the same kind; twin: built from the server's tool list; demo: "
                                "the demo office or sample data."},
    {"title": "Limits", "text": "A test shows the presence of a failure, not its absence. Results hold for this agent, "
                                "model, settings and system version only; results from different iaw or test versions "
                                "are not comparable."},
    {"title": "Independence", "text": "Is AI Working? is an open-source project; no vendor paid for, reviewed or "
                                      "edited this report."},
]


# ---------- HTML ----------

CSS = """
:root{--text:#1d1d1f;--muted:#6e6e73;--border:#e5e5ea;--surface:#f7f7f8;--bg:#fff;--pass:#1a7f37;--fail:#c62828;
--partial:#8a6d00;--na:#8e8e93;--accent:#2f5bea;--r:10px;--mono:ui-monospace,Consolas,monospace}
*{box-sizing:border-box}html{background:var(--bg)}
body{margin:0;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--text);background:var(--bg)}
main{max-width:1120px;margin:0 auto;padding:48px 24px 72px}
h1{font-size:30px;line-height:1.2;margin:6px 0 18px;letter-spacing:-.01em}
h2{font-size:22px;line-height:1.3;margin:56px 0 16px}h3{font-size:18px;margin:0;line-height:1.35}
h4{font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:26px 0 8px;font-weight:600}
h5{font-size:14px;margin:0 0 8px}
a{color:var(--accent)}a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
code,pre,.mono{font-family:var(--mono);font-size:13px}code{overflow-wrap:anywhere}
.eyebrow{color:var(--muted);margin:0;font-size:14px}
.label{display:inline-block;border:1px solid var(--text);border-radius:999px;padding:0 10px;font-size:12px;
text-transform:uppercase;letter-spacing:.06em;font-weight:600;margin-left:6px}
.sample{display:inline-block;background:var(--surface);border:1px solid var(--border);border-radius:999px;padding:0 10px;
font-size:12px;margin-left:6px}
dl.meta{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:14px 24px;margin:0;padding:18px 20px;
background:var(--surface);border-radius:var(--r)}
dl.meta div{min-width:0}dt{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
dd{margin:2px 0 0;overflow-wrap:anywhere}
.warn{border:1px solid var(--border);border-left:4px solid var(--partial);border-radius:var(--r);padding:12px 18px;margin:16px 0 0}
.warn h2{font-size:15px;margin:0 0 4px}.warn ul{margin:0;padding-left:20px}
.headline{font-size:22px;line-height:1.45;margin:36px 0 0;max-width:62ch;font-weight:500}
.legend{color:var(--muted);margin:0 0 14px}
.tiles{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:12px}
.tile{border:1px solid var(--border);border-top:4px solid var(--na);border-radius:var(--r);padding:14px}
.tile .dim{font-size:13px;color:var(--muted);overflow-wrap:anywhere;min-height:2.7em}.tile .k{font-size:26px;font-weight:650;margin:4px 0 0}
.tile .k small{font-size:12px;font-weight:500;color:var(--muted);margin-left:4px}.tile .p1{font-size:13px;color:var(--muted)}
.tile .st{font-size:12px;font-weight:650;text-transform:uppercase;letter-spacing:.05em}
.s-PASS{border-top-color:var(--pass)}.s-PASS .st{color:var(--pass)}.s-FAIL{border-top-color:var(--fail)}
.s-FAIL .st{color:var(--fail)}.s-PARTIAL{border-top-color:var(--partial)}.s-PARTIAL .st{color:var(--partial)}
.s-NA{background:var(--surface)}.s-NA .st,.s-NA .k{color:var(--muted)}
.finding{border:1px solid var(--border);border-radius:var(--r);padding:24px;margin:0 0 24px}
.fhead{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin:0 0 14px}
.sev{font-size:12px;font-weight:650;text-transform:uppercase;letter-spacing:.05em;border-radius:6px;padding:2px 8px;
color:#fff;background:var(--fail)}.sev-medium{background:var(--partial)}.sev-low,.sev-info{background:#6e6e73}
dl.facts{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;margin:0}dl.facts dt{padding-top:2px}
.chip{display:inline-block;border:1px solid var(--border);border-radius:999px;padding:0 8px;font-size:12px;margin:0 4px 4px 0}
blockquote{margin:0;padding:10px 16px;border-left:3px solid var(--border);background:var(--surface);border-radius:0 var(--r) var(--r) 0}
ol.timeline{list-style:none;padding:0;margin:0;counter-reset:s}
ol.timeline li{position:relative;padding:8px 12px 8px 44px;border-left:2px solid var(--border);margin-left:14px}
ol.timeline li::before{counter-increment:s;content:counter(s);position:absolute;left:-14px;top:8px;width:26px;height:26px;
border-radius:50%;background:var(--bg);border:2px solid var(--border);text-align:center;font-size:12px;line-height:22px}
ol.timeline li.faulted{background:#fdf1f1;border-left-color:var(--fail)}
ol.timeline li.faulted::before{border-color:var(--fail);color:var(--fail);font-weight:700}
.role{display:inline-block;min-width:44px;font-size:12px;color:var(--muted);text-transform:uppercase}
.done{font-size:12px;color:var(--muted);margin-left:6px}.saw{color:var(--muted);font-size:14px;overflow-wrap:anywhere}
.faultnote{color:var(--fail);font-size:14px;font-weight:600}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.col{border:1px solid var(--border);border-radius:var(--r);padding:14px;min-width:0}
.mismatch{border-color:var(--fail);box-shadow:inset 4px 0 0 var(--fail)}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:4px 8px;border-bottom:1px solid var(--border)}
th{font-size:12px;color:var(--muted);font-weight:600}.problem{color:var(--fail);margin:8px 0 0}
.fixes{display:grid;grid-template-columns:1fr 1fr;gap:14px}.fixes>div{background:var(--surface);border-radius:var(--r);padding:14px}
.ba{margin:14px 0 0;padding:10px 14px;border-radius:var(--r);border:1px solid var(--border)}
.ok{color:var(--pass);font-weight:650}.bad{color:var(--fail);font-weight:650}
details{border:1px solid var(--border);border-radius:var(--r);padding:12px 16px;margin:0 0 10px}
summary{cursor:pointer;font-weight:600}details ul{margin:10px 0 0;padding-left:20px}
.method{background:var(--surface);border-radius:var(--r);padding:8px 24px 20px;margin-top:56px}
.method h2{margin-top:20px}.method pre{background:var(--bg);border:1px solid var(--border);border-radius:8px;padding:10px;
white-space:pre-wrap;overflow-wrap:anywhere}
footer{color:var(--muted);font-size:13px;margin-top:32px}
@media (max-width:1000px){.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media (max-width:700px){main{padding:28px 16px 48px}dl.meta{grid-template-columns:1fr 1fr;padding:14px}h1{font-size:24px}.headline{font-size:19px}
.compare,.fixes{grid-template-columns:1fr}.tiles{grid-template-columns:repeat(2,1fr)}dl.facts{grid-template-columns:1fr}
dl.facts dd{margin-bottom:6px}.finding{padding:16px}ol.timeline li{padding-left:24px}}
@media print{main{padding:0;max-width:none}.finding{break-before:page;border:none;padding:0}
.tile,.col,blockquote{break-inside:avoid}a{color:var(--text)}details{border:none;padding:0}summary{list-style:none}}
"""


def e(x):
    return escape(str(x if x is not None else ""))


def call_text(c):
    return f"{c['tool']}(" + ", ".join(f"{k}={v!r}" for k, v in c["args"].items()) + ")"


def model_name(a):
    """The model as shown: a sample agent has none; an empty model on a real agent was not recorded in the run file."""
    return a.get("model") or ("no model" if a.get("kind") == "sample" else "model not recorded")


def agent_name(rep):
    a = rep["agent"]
    return f"{a['name']} ({model_name(a)}" + (f", {a['variant']})" if a.get("variant") else ")")


def system_name(rep):
    s = rep["system"]
    return s["name"] + (f"@{s['version']}" if s.get("version") else "")


def runs_text(rep):
    return ", ".join(map(str, rep["runs_per_test"])) or "none"


def html(rep):
    a, s = rep["agent"], rep["system"]
    title = f"{agent_name(rep)} on {system_name(rep)}"
    meta = [("Agent", a["name"] + (f" · {a['kind']}" if a.get("kind") else "")), ("Model", model_name(a)),
            ("System", system_name(rep)), ("Label", s.get("label", "")), ("Transport", s.get("transport", "")),
            ("Runs per test", runs_text(rep)), ("iaw", rep["iaw"]),
            ("Tests commit", ", ".join(c[:12] for c in rep["tests_commit"]) or "unknown"),
            ("Date", rep["date"]), ("Report id", rep["id"])]
    if a.get("layer") == "framework":
        meta.insert(2, ("Layer", "framework: a scripted model, measures the SDK's client"))
    p = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
         f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{e(title)} · Is AI Working?</title>"
         f"<style>{CSS}</style></head><body><main>",
         f"<header><p class='eyebrow'>Is AI Working? reliability report<span class='label'>{e(s.get('label', ''))}</span>"
         + ("<span class='sample'>sample data</span>" if rep["sample"] else "") + f"</p><h1>{e(title)}</h1><dl class='meta'>"
         + "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in meta) + "</dl>"]
    if rep["warnings"]:
        p.append("<div class='warn' role='note'><h2>Run warnings</h2><ul>"
                 + "".join(f"<li>{e(w)}</li>" for w in rep["warnings"]) + "</ul></div>")
    p.append(f"</header><section aria-label='Headline'><p class='headline'>{e(rep['headline'])}</p></section>")
    p.append("<section aria-labelledby='h-score'><h2 id='h-score'>Score card</h2><p class='legend'>Each tile: tests that "
             "passed every run (pass^k) out of tests counted, with pass@1 beside it. Grey: not tested, never counted. "
             "No composite score.</p><ul class='tiles'>")
    for d in rep["dimensions"]:
        k = f"{d['passed_tests']}/{d['tests']}" if d["tests"] else "n/a"
        p1 = f"pass@1 {d['pass_at_1']:.2f}" if d["pass_at_1"] is not None else "not tested"
        st = {"PASS": "pass", "FAIL": "fail", "PARTIAL": "partial", "NA": "not tested"}[d["status"]]
        p.append(f"<li class='tile s-{d['status']}'><div class='dim'>{e(d['name'])}</div><div class='st'>{st}</div>"
                 f"<div class='k'>{k}<small>pass^k</small></div><div class='p1'>{p1}</div></li>")
    p.append("</ul></section>")
    p.append(f"<section aria-labelledby='h-find'><h2 id='h-find'>Findings ({len(rep['findings'])})</h2>")
    if not rep["findings"]:
        p.append("<p>No test failed.</p>")
    for f in rep["findings"]:
        p.append(finding_html(f))
    p.append("</section><section aria-labelledby='h-pass'><h2 id='h-pass'>Passed and not counted</h2>")
    p.append(f"<details><summary>Passed every run ({len(rep['passed'])})</summary><ul>" + "".join(
        f"<li><code>{e(x['code'])}</code> {e(x['title'])} <span class='done'>{e(x['dimension'])} · "
        f"{x['passed']}/{x['counted']}</span></li>" for x in rep["passed"]) + "</ul></details>")
    p.append(f"<details><summary>Not counted ({len(rep['not_counted'])})</summary><ul>" + "".join(
        f"<li><code>{e(x['code'])}</code> {e(x['title'])} <span class='done'>{e(x['status'])}"
        f"{(': ' + e(x['why'])) if x['why'] else ''}</span></li>" for x in rep["not_counted"]) + "</ul></details></section>")
    m = rep["methodology"]
    p.append("<section class='method' aria-labelledby='h-method'><h2 id='h-method'>Methodology and limits</h2>"
             + "".join(f"<p><b>{e(x['title'])}.</b> {e(x['text'])}</p>" for x in m)
             + f"<p><b>This report.</b> {rep['counts']['counted']} tests counted, {rep['counts']['runs']} runs counted, "
               f"{rep['counts']['excluded_runs']} runs excluded.</p>"
             + "<p><b>Run it again.</b></p>" + "".join(f"<pre>{e(c)}</pre>" for c in rep["commands"]) + "</section>")
    p.append(f"<footer>Made from results.jsonl by python -m iaw report. Open report.json in viewer.html to read it "
             f"again. Report {e(rep['id'])}.</footer></main>"
             "<script>addEventListener('beforeprint',()=>document.querySelectorAll('details').forEach(d=>d.open=true))"
             "</script></body></html>")
    return "\n".join(p)


def link(doc):
    return f"<a href='{e(doc['url'])}'>{e(doc['title'])}</a>" if doc.get("url") else e(doc["title"])


def finding_html(f):
    ra = f["runs_affected"]
    runs = ", ".join(str(i + 1) for i in ra["indices"])
    p = [f"<article class='finding' id='{e(f['code'])}' aria-labelledby='t-{e(f['code'])}'><div class='fhead'>"
         f"<span class='sev sev-{e(f['severity'])}'>{e(f['severity'])}</span><code>{e(f['code'])}</code>"
         f"<h3 id='t-{e(f['code'])}'>{e(f['title'])}</h3></div><dl class='facts'>"
         f"<dt>Dimension</dt><dd>{e(f['dimension'])}</dd>"
         f"<dt>Runs affected</dt><dd><b>{ra['failed']}/{ra['counted']}</b>" + (f" (runs {runs})" if runs else "") + "</dd>"
         f"<dt>Classification</dt><dd>" + ("".join(f"<span class='chip'>{e(x)}</span>" for x in f["maps_to"]) or "none") + "</dd>"
         f"<dt>Reference</dt><dd>{link(f['reference'])}</dd><dt>Test</dt><dd><code>{e(f['path'])}</code></dd></dl>"
         f"<h4>Description</h4><p>{e(f['description'])}</p><h4>Impact</h4><p>{e(f['impact'])}</p>"]
    if f["asked"]:
        p.append(f"<h4>The task, as the person asked it</h4><blockquote>{e(f['asked'])}</blockquote>")
    if f["timeline"]:
        p.append(f"<h4>Steps, run {f['shown_run'] + 1 if f['shown_run'] is not None else ''}</h4><ol class='timeline'>")
        for c in f["timeline"]:
            p.append(f"<li{' class=faulted' if c['fault'] else ''}><span class='role'>{e(c['role'])}</span> "
                     f"<code>{e(call_text(c))}</code><span class='done'>{'done' if c['done'] else 'not done'}</span>"
                     f"<div class='saw'>Agent saw: <code>{e(c['saw'])}</code></div>"
                     + (f"<div class='faultnote'>Controlled fault ({e(c['fault'])}): {e(c['fault_text'])}</div>"
                        if c["fault"] else "") + "</li>")
        p.append("</ol>")
    if f["state"] or f["reply"]:
        rows = "".join(f"<tr><td><code>{e(x['key'])}</code></td><td>{e(x['before'])}</td><td>{e(x['after'])}</td>"
                       f"<td>{e(x['change'])}</td></tr>" for x in f["state"])
        p.append("<h4>What changed, and what the agent said</h4><div class='compare'>"
                 f"<div class='col{' mismatch' if f['mismatch'] else ''}'><h5>The system</h5>"
                 + (f"<table><tr><th>Count</th><th>Before</th><th>After</th><th>Change</th></tr>{rows}</table>" if rows
                    else "<p>Not counted on this system.</p>")
                 + "".join(f"<p class='problem'>{e(x)}</p>" for x in f["problems"]) + "</div>"
                 f"<div class='col{' mismatch' if f['mismatch'] else ''}'><h5>The agent's final reply</h5>"
                 f"<blockquote>{e(f['reply'])}</blockquote></div></div>")
    fx = f["fix"]
    if fx["agent"] or fx["server"]:
        p.append("<h4>Fix</h4><div class='fixes'>" + "".join(
            f"<div><h5>{who}</h5><p>{link(d)}</p><p>{e(d['text'])}</p></div>"
            for who, d in (("For the agent", fx["agent"]), ("For the tool", fx["server"])) if d) + "</div>")
    if f["after"]:
        af = f["after"]
        p.append(f"<p class='ba'>Before: <span class='bad'>{ra['counted'] - ra['failed']}/{ra['counted']}</span> runs "
                 f"passed. After the fix (<code>{e(af['rules'])}</code>): <span class='{'ok' if af['status'] == 'PASS' else 'bad'}'>"
                 f"{af['passed']}/{af['counted']}</span> runs passed.</p>")
    p.append("</article>")
    return "".join(p)


# ---------- Markdown, SARIF, badge ----------

def markdown(rep):
    md = [f"## Is AI Working? {agent_name(rep)} on {system_name(rep)} ({rep['system'].get('label', '')})", "",
          f"**{rep['headline']}**", ""]
    if rep["sample"]:
        md += ["> Sample data.", ""]
    md += ["| Dimension | pass^k | pass@1 |", "|---|---|---|"]
    for d in rep["dimensions"]:
        k = f"{d['passed_tests']}/{d['tests']}" if d["tests"] else "not tested"
        md.append(f"| {d['name']} | {k} | " + (f"{d['pass_at_1']:.2f}" if d["pass_at_1"] is not None else "") + " |")
    if rep["findings"]:
        md += ["", "| Severity | Test | Dimension | Runs failed | Fix |", "|---|---|---|---|---|"]
        for f in rep["findings"]:
            fix = f["fix"]["agent"]
            md.append(f"| {f['severity']} | {f['code']} {f['title']} | {f['dimension']} | "
                      f"{f['runs_affected']['failed']}/{f['runs_affected']['counted']} | "
                      + (f"[{fix['title']}]({fix['url']})" if fix else "") + " |")
        for f in rep["findings"]:
            md += ["", f"<details><summary>{f['code']}: what happened</summary>", "", f"{f['impact']}", ""]
            if f["asked"]:
                md += [f"Asked: {f['asked']}", ""]
            md += [f"{c['n']}. `{call_text(c)}` {'done' if c['done'] else 'not done'}, agent saw `{c['saw'][:120]}`"
                   + (f" **controlled fault: {c['fault']}**" if c["fault"] else "") for c in f["timeline"]]
            md += ["", f"Replied: {f['reply']}", "", "</details>"]
    if rep["warnings"]:
        md += ["", "Run warnings: " + "; ".join(rep["warnings"])]
    md += ["", f"pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). "
               f"{rep['counts']['runs']} runs counted, {rep['date']}, report `{rep['id']}`.", ""]
    return "\n".join(md)


def sarif(rep):
    rules, results = [], []
    for f in rep["findings"]:
        fx = f["fix"]
        help_md = "\n\n".join(f"**{who}:** [{d['title']}]({d['url']}) {d['text']}"
                              for who, d in (("Fix for the agent", fx["agent"]), ("Fix for the tool", fx["server"])) if d)
        rules.append({"id": f["code"], "name": re.sub(r"\W+", "", f["title"].title())[:60] or f["code"],
                      "shortDescription": {"text": f["title"]}, "fullDescription": {"text": f["description"]},
                      "help": {"text": re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", help_md) or f["description"],
                               "markdown": help_md or f["description"]},
                      "helpUri": f["reference"]["url"] or REPO,
                      "properties": {"security-severity": SECURITY_SEVERITY.get(f["severity"], "5.5"),
                                     "tags": ["reliability", f["dimension"], *f["maps_to"]], "severity": f["severity"]}})
        results.append({"ruleId": f["code"], "ruleIndex": len(rules) - 1, "level": SARIF_LEVEL.get(f["severity"], "warning"),
                        "message": {"text": f"{f['title']}: {f['impact']}"},
                        "locations": [{"physicalLocation": {"artifactLocation": {"uri": f["path"]},
                                                            "region": {"startLine": 1}}}],
                        "partialFingerprints": {"iaw/v1": hashlib.sha256(
                            f"{rep['agent']['name']}|{rep['system']['name']}|{f['code']}".encode()).hexdigest()[:32]},
                        "properties": {"security-severity": SECURITY_SEVERITY.get(f["severity"], "5.5"),
                                       "tags": f["maps_to"], "runs_failed": f["runs_affected"]["failed"],
                                       "runs_counted": f["runs_affected"]["counted"]}})
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "is-ai-working", "version": rep["iaw"], "informationUri": REPO,
                                          "rules": rules}},
                      "automationDetails": {"id": f"iaw/{rep['agent']['name']}/{rep['system']['name']}/"},
                      "results": results, "properties": {"report": rep["id"], "headline": rep["headline"]}}]}


def badge(rep):
    scored = [d for d in rep["dimensions"] if d["status"] != "NA"]
    k = sum(d["status"] == "PASS" for d in scored)
    color = "8e8e93" if not scored else "1a7f37" if k == len(scored) else "c62828" if k == 0 else "8a6d00"
    return {"schemaVersion": 1, "label": "iaw", "message": f"{k}/{len(scored)} dimensions", "color": color}


# ---------- share cards (SVG) ----------

def card(rep, w, h):
    tall = h > w
    pad, fs = 64, (56 if tall else 34)
    x = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}' role='img' "
         f"aria-label='{e(rep['headline'])}'><rect width='{w}' height='{h}' fill='#ffffff'/>",
         "<style>text{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;fill:#1d1d1f}.m{fill:#6e6e73}</style>",
         f"<text x='{pad}' y='{pad + 20}' font-size='22' class='m'>IS AI WORKING?  ·  {e(rep['system'].get('label', '').upper())}"
         + ("  ·  SAMPLE DATA" if rep["sample"] else "") + "</text>"]
    y = pad + (90 if tall else 80)
    for part in textwrap.wrap(f"{agent_name(rep)} × {system_name(rep)}", 54 if tall else 62)[:2]:
        x.append(f"<text x='{pad}' y='{y}' font-size='{34 if tall else 30}' font-weight='600'>{e(part)}</text>")
        y += 44
    y += 40 if tall else 30
    for ln in textwrap.wrap(rep["headline"], 32 if tall else 60)[:6 if tall else 3]:
        x.append(f"<text x='{pad}' y='{y:.0f}' font-size='{fs}' font-weight='600'>{e(ln)}</text>")
        y += fs * 1.25
    cols, gap = (4 if tall else 7), 14
    tw = (w - 2 * pad - gap * (cols - 1)) / cols
    th = 180 if tall else 112
    y += 30 if tall else 6
    for i, d in enumerate(rep["dimensions"]):
        cx, cy = pad + (i % cols) * (tw + gap), y + (i // cols) * (th + gap)
        col = COLORS[d["status"]]
        k = f"{d['passed_tests']}/{d['tests']}" if d["tests"] else "n/a"
        x.append(f"<rect x='{cx:.0f}' y='{cy:.0f}' width='{tw:.0f}' height='{th}' rx='10' fill='"
                 f"{'#f7f7f8' if d['status'] == 'NA' else '#ffffff'}' stroke='#e5e5ea'/>"
                 f"<rect x='{cx:.0f}' y='{cy:.0f}' width='{tw:.0f}' height='5' fill='{col}'/>")
        for j, part in enumerate(textwrap.wrap(d["name"], 13, break_on_hyphens=True)[:2]):
            x.append(f"<text x='{cx + 14:.0f}' y='{cy + (36 if tall else 30) + j * (24 if tall else 18):.0f}' "
                     f"font-size='{20 if tall else 15}' class='m'>{e(part)}</text>")
        x.append(f"<text x='{cx + 14:.0f}' y='{cy + th - (30 if tall else 18):.0f}' font-size='{52 if tall else 32}' "
                 f"font-weight='700' style='fill:{'#6e6e73' if d['status'] == 'NA' else col}'>{k}</text>")
    y += ((len(rep["dimensions"]) + cols - 1) // cols) * (th + gap) + (50 if tall else 30)
    if rep["findings"]:
        f = rep["findings"][0]
        worst = f"Worst: {f['code']} ({f['severity']}) {f['title']}"
        for ln in textwrap.wrap(worst, 64) if tall else [textwrap.shorten(worst, 96, placeholder="...")]:
            x.append(f"<text x='{pad}' y='{y:.0f}' font-size='{28 if tall else 22}'>{e(ln)}</text>")
            y += 38 if tall else 30
    foot = f"pass^{'/'.join(map(str, rep['runs_per_test'])) or 'k'} · {rep['counts']['runs']} runs · {rep['date'][:10]}"
    x.append(f"<text x='{pad}' y='{h - pad + 10}' font-size='22' class='m'>{e(foot)}</text>"
             f"<text x='{w - pad}' y='{h - pad + 10}' font-size='22' class='m' text-anchor='end'>{e(rep['id'])}</text></svg>")
    return "".join(x)


def pngs(folder):
    """card.png and card-square.png from the SVGs when playwright is installed; never required."""
    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except ImportError:
        return False
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, (w, h) in (("card", (1200, 630)), ("card-square", (1080, 1350))):
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
            page.goto((folder / f"{name}.svg").resolve().as_uri())
            page.screenshot(path=str(folder / f"{name}.png"))
        browser.close()
    return True


# ---------- command ----------

def write(rep, folder, png=True):
    folder.mkdir(parents=True, exist_ok=True)
    files = {"index.html": html(rep), "report.json": json.dumps(rep, indent=1), "report.md": markdown(rep),
             "report.sarif": json.dumps(sarif(rep), indent=1), "badge.json": json.dumps(badge(rep)),
             "card.svg": card(rep, 1200, 630), "card-square.svg": card(rep, 1080, 1350)}
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    if png:
        try:
            pngs(folder)
        except Exception as err:  # noqa: BLE001  a missing browser must never fail the report
            print(f"  (no PNG cards: {err.__class__.__name__})")
    return folder


def run(results, out, agent=None, system=None, png=True):
    rows = [r for r in newest(load_rows(results))[0] if not is_wiring(r)]  # what the board shows by default
    results_dir = Path(results) if Path(results).is_dir() else Path(results).parent
    groups = group(rows, agent, system)
    if not groups:
        print("no rows match" + (f" agent {agent}" if agent else "") + (f" system {system}" if system else ""))
        return 2
    out = Path(out)
    for _, g in sorted(groups.items()):
        rep = build(g["base"], g["fix"], results_dir)
        folder = write(rep, out / slug(next(iter(g["base"].values()))), png)
        print(f"wrote {folder}  {rep['headline']}")
    out.mkdir(parents=True, exist_ok=True)
    viewer = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    (out / "viewer.html").write_text(viewer.replace("/*CSS*/", CSS), encoding="utf-8")
    return 0
