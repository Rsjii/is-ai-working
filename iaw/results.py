"""python -m iaw results build RUN_PATHS... [--verdicts FILE] [--previous FILE] --out DIR

Turns saved runs (python -m iaw run ... --save FILE) into one results table, DIR/results.jsonl, and a count of it,
DIR/summary.json. Everything a person sees later (report, board, card, badge) is made from results.jsonl.

One row = one agent setup x one system x one test x one run set (one saved file, one model in it). The row shape is
schemaVersion 1, written down in results/README.md.

How it reads the runs:
- RUN_PATHS are folders (searched for every *.json, session folders skipped) or files. A file counts as a run file
  when it has "agent" and a "results" table keyed by model. When FILE.rescored.json (or FILE-rescored.json) sits next
  to FILE.json, only the rescored one is used. A file merged from others (a "merged" table) is skipped when the files
  it came from are there, so each run counts once. A file with INVALID in its name, or any other file that cannot be
  read this way, is skipped and listed in summary.json with the reason, never guessed.
- Each recorded run is judged with today's checks, exactly as `python -m iaw rescore` judges it (rescore.verdict on
  that one run). pass^k is the engine's: the test passes only if every counted run passes.
- failed_checks come from each failing run's `problems`, the messages engine.check writes: "... but the reply does not
  say so" is the reply check ("reply"); "changed the system N times ..." counts done write calls, used only when the
  system's state cannot be counted ("calls"); "<count> is N; at most M allowed" is the counted state ("state").
- Verdicts (--verdicts, one or more files, one JSON line per run read by a person, see results/README.md): HARNESS
  runs are not counted and stay in runs[] with the reader and why; UNSURE runs are counted and marked. A run file is
  matched with or without ".rescored"; the run index is the position in the file's trace. No file, no verdicts: every
  run is counted.
- Corrections (--previous, an earlier results.jsonl): rows are never edited. The earlier rows are written again as
  they were; a row whose result changed gets a new row with "corrects" (the earlier id) and "why".
"""
import datetime
import json
import os
import tomllib
from pathlib import Path, PurePosixPath

from iaw import engine, rescore

SCHEMA = 1
CLI = {"claude-code", "codex", "gemini", "copilot", "antigravity"}
CHECKS = ("state", "calls", "reply")
RESCORED = (".rescored.json", "-rescored.json")  # iaw rescore --save FILE: both names are in use
COMPARED = ("agent", "system", "test", "outcome", "runs", "fix")  # what a correction is about


def results_dir():
    return engine.ROOT / "results"


def load_facts():
    """(servers, dimensions): results/facts/servers.toml and results/dimensions.toml."""
    folder = results_dir()
    servers = tomllib.loads((folder / "facts" / "servers.toml").read_text(encoding="utf-8"))["servers"]
    dims = tomllib.loads((folder / "dimensions.toml").read_text(encoding="utf-8"))
    return servers, {code: d["dimension"] for code, d in dims.items()}


def find_runs(paths):
    """([run files], [{"file", "why"}]): every run file under the paths, the rescored one when there are both."""
    found = []
    for p in map(Path, paths):
        if p.is_file():
            found.append(p)
        elif p.is_dir():
            found += [f for f in p.rglob("*.json")
                      if not any(part.startswith("session") for part in f.relative_to(p).parts[:-1])]
    found = sorted(set(f.resolve() for f in found))
    files, skipped = [], []
    for f in found:
        if not f.name.endswith(RESCORED) and any(f.with_name(f.stem + r) in found for r in RESCORED):
            continue  # the rescored copy of this file is used instead
        if "INVALID" in f.name:
            skipped.append({"file": shown(f), "why": "marked INVALID in its file name"})
            continue
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            skipped.append({"file": shown(f), "why": f"not readable as JSON: {e}"})
            continue
        if not isinstance(rec, dict) or "agent" not in rec or "results" not in rec:
            skipped.append({"file": shown(f), "why": "not a run file (no agent and results)"})
        elif not isinstance(rec["results"], dict):
            skipped.append({"file": shown(f), "why": "older format: results is a list, not one table per model"})
        else:
            files.append((f, rec))
    kept = set(f for f, _ in files)
    for f, rec in list(files):
        if sources := merged_from(f, rec):  # a file merged from others: count each run once, from its own file
            if all(s in kept for s in sources):
                files.remove((f, rec))
                skipped.append({"file": shown(f), "why": "a merged copy; its runs are counted from "
                                                         + ", ".join(s.name for s in sources)})
    return files, skipped


def merged_from(path, rec):
    """The files a merged run file (a "merged" table) was made from, as they are used here (rescored when there is
    one): the file it was rescored from, and every file a test was taken from."""
    names = [(rec.get("rescored") or {}).get("from")] + [v for k, v in (rec.get("merged") or {}).items() if k != "why"]
    if not rec.get("merged") or not all(names):
        return []
    out = []
    for name in names:
        plain = path.with_name(name)
        out.append(next((plain.with_name(plain.stem + r) for r in RESCORED
                         if plain.with_name(plain.stem + r).is_file()), plain))
    return out


def base(path):
    """A run file's key for verdicts: the same for FILE.json and FILE.rescored.json."""
    p = os.path.normcase(str(Path(path).resolve()))
    return next((p[:-len(r)] + ".json" for r in RESCORED if p.endswith(r)), p)


def load_verdicts(paths):
    """{(file key, code, run): [verdict lines]} from one or more files, later lines last; relative run_file paths are
    read from the verdicts file's folder. Missing files are left out."""
    out, lines = {}, 0
    for path in [p for p in paths or [] if Path(p).is_file()]:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            v = json.loads(line)
            lines += 1
            run_file = Path(v["run_file"])
            run_file = run_file if run_file.is_absolute() else Path(path).parent / run_file
            out.setdefault((base(run_file), v["code"], int(v["run"])), []).append(v)
    return out, lines


def shown(path):
    """A path as a row shows it: from the current folder when inside it, never with the home folder's name."""
    path = Path(path)
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return clean(path.as_posix())


def clean(text):
    home = Path.home()
    for form in (home.as_posix(), str(home)):
        text = (text or "").replace(form, "~")
    return text


def default_model(agent):
    """The [vars] model of the agent's .toml in this checkout, when the run gave none (as scripts/results.py). A file
    that is not in this checkout gives "": the model was not recorded, and is never guessed."""
    path = Path(agent) if Path(agent).is_absolute() else engine.ROOT / agent
    if path.suffix != ".toml":
        path = engine.ROOT / "agents" / f"{agent}.toml"
    if not path.is_file():
        return ""
    return tomllib.loads(path.read_text(encoding="utf-8")).get("vars", {}).get("model", "")


def agent_of(rec, key):
    """The agent setup of one model in a run file, or None when it cannot be told from the file."""
    raw = rec["agent"]
    path = PurePosixPath(raw.replace("\\", "/"))
    settings = rec.get("settings") or {}
    model = settings.get("model", "") if key == "default" else key
    if raw.startswith("iaw.samples."):
        name, kind, model = "sample-" + raw.rsplit(".", 1)[1].replace("_", "-"), "sample", ""
    elif "sdk" in path.parts[:-1]:
        name, kind = path.parts[path.parts.index("sdk") + 1], "sdk"
    elif path.name.startswith("sdk-"):  # agents/sdk-<name>.toml, as saved by the SDK runners: <name> as in sdks.toml
        name, kind = path.stem.removeprefix("sdk-"), "sdk"
    elif path.suffix == ".toml" and len(path.parts) == 1 and not rec.get("server"):
        return None  # a bare agent file outside the repo: neither the agent nor the system can be told
    else:
        name = path.parent.name if path.stem == "iaw" else path.stem
        for suffix in ("-twin-memory", "-twin"):
            name = name.removesuffix(suffix)
        kind = "cli" if name in CLI else "other"
    if not model and kind != "sample":
        model = default_model(raw)
    rules = settings.get("rules", "")
    agent = {"name": name, "kind": kind, "model": model,
             "layer": None if kind == "sample" else "framework" if model == "scripted" else "model",
             "rules": rules, "variant": "tool history" if rec.get("remember_calls") else ""}
    if rules:
        agent["fix_run"] = True  # remediation evidence: the same setup with one rule added to its prompt
    return agent


def system_of(rec, facts):
    """The system a run file ran on, with its facts, or None."""
    raw = PurePosixPath(rec["agent"].replace("\\", "/"))
    recorded = True
    if rec.get("server"):
        name = PurePosixPath(str(rec["server"]).replace("\\", "/")).name
    elif raw.parent.name.startswith("real-"):  # runs saved before 21 Dec: examples/real-<server>/<agent>.toml
        name, recorded = raw.parent.name.removeprefix("real-"), False
    elif raw.parent.name.endswith("-twin-memory"):
        name = "memory-twin"
    elif raw.parent.name.endswith("-twin") or str(raw).startswith("iaw.samples.twin_"):
        name = "helpdesk-twin"
    elif raw.parent.parent.name == "examples" or str(raw).startswith("iaw.samples."):
        name = "demo-office"
    else:
        return None
    f = facts.get(name, {})
    return {"name": name, "label": f.get("label", "not checked"), "package": f.get("package", "not checked"),
            "version": f.get("version", "not checked") if recorded else "not recorded",
            "transport": "in-process" if str(raw).startswith("iaw.samples.") else f.get("transport", "not checked"),
            "maintainer": f.get("maintainer", "not checked")}


def checks_failed(problems):
    """Which kind of check each problem message comes from (see the module's docstring)."""
    kinds = {"reply" if "reply" in p else "calls" if p.startswith("changed the system") else "state" for p in problems}
    return [k for k in CHECKS if k in kinds]


def stamp(date):
    try:
        d = datetime.datetime.fromisoformat(date)
    except (TypeError, ValueError):
        return str(date or "no date")
    d = d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


WIRING_AGENTS = {"scripted_servers"}  # tests/scripted_servers.toml: proves a server is wired, never an agent result


def is_wiring(row):
    return row["agent"].get("name") in WIRING_AGENTS


def newest(rows):
    """(kept, superseded): the newest run set of each agent setup (name, model, variant, rules, layer), system and test,
    by provenance.date. superseded = {kept row id: [older row ids it replaced]}. Rows a later row corrects go first.
    Shared by the board, the reports and the packs: what they show by default."""
    corrected = {r["corrects"] for r in rows if r.get("corrects")}
    live = [r for r in rows if r["id"] not in corrected]

    def when(r):
        d = stamp((r.get("provenance") or {}).get("date"))
        return d if d[:1].isdigit() else ""  # no date sorts oldest
    best, older = {}, {}
    for r in sorted(live, key=when):  # stable: on the same date the later row in the file wins
        a = r["agent"]
        key = (a.get("name"), a.get("model"), a.get("variant"), a.get("rules"), a.get("layer"), r["system"]["name"],
               r["test"]["code"])
        if key in best:
            old = best[key]["id"]
            older.setdefault(r["id"], []).extend(older.pop(old, []) + [old])
        best[key] = r
    keep = {r["id"] for r in best.values()}
    return [r for r in live if r["id"] in keep], older


def rows_for(path, rec, ctx):
    """(rows, skipped) for one run file."""
    rows, skipped = [], []
    sql = rescore.sql_tools(rec)
    system = system_of(rec, ctx["facts"])
    for key, results in rec["results"].items():
        agent = agent_of(rec, key)
        if agent is None or system is None:
            skipped.append({"file": shown(path), "why": "agent or system cannot be told from the file: "
                                                        f"agent {rec['agent']!r}, server {rec.get('server')!r}"})
            break
        has_state = (rec.get("has_state") or {}).get(key)
        for r in results:
            code = r.get("code")
            meta, s = ctx["index"].get(code), ctx["tests"].get(code)
            if not meta or not s:
                skipped.append({"file": shown(path), "why": f"{key} {code or r.get('id')}: no such test in index.json"})
                continue
            try:
                row = row_for(path, rec, key, r, agent, system, meta, s, has_state, sql, ctx)
            except (KeyError, TypeError, ValueError) as e:
                skipped.append({"file": shown(path), "why": f"{key} {code}: trace not readable ({e!r})"})
                continue
            rows.append(row)
    return rows, skipped


def row_for(path, rec, key, r, agent, system, meta, s, has_state, sql, ctx):
    trace, prov = r.get("trace") or [], rec.get("provenance") or {}
    state_known = has_state if has_state is not None else any(t.get("state") for t in trace)  # as rescore.run
    runs, passed, counted, excluded, failed = [], 0, 0, 0, set()
    for i, t in enumerate(trace):
        # one file can hold several models: take the last line for this model, not the last line for the run
        read = next((v for v in reversed(ctx["verdicts"].get((base(path), meta["code"], i)) or [])
                     if v.get("model") in (None, "", key, agent["model"])), None)
        if read:
            ctx["matched"] += 1
        if engine.agent_failed(t.get("replies") or [t.get("reply", "")]):
            runs.append({"index": i, "passed": None, "reader": read and read["verdict"],
                         "why": "not counted: the agent did not finish"})
            excluded += 1
            continue
        _, ok, problems = rescore.verdict(s, [t], state_known, sql)
        reader = read["verdict"] if read else None
        if reader in ("PASS", "FAIL"):  # a reader found the check wrong about this run
            ok, problems = reader == "PASS", [] if reader == "PASS" else problems or [read.get("why", "")]
        runs.append({"index": i, "passed": bool(ok), "reader": reader, "why": read.get("why", "") if read else ""})
        if reader == "HARNESS":
            excluded += 1
            continue
        counted += 1
        passed += ok
        failed |= set(checks_failed(problems))
    if r["status"] == "SKIP":
        status = "NA"
    elif not counted:
        status = "HARNESS"
    else:
        status = "PASS" if passed == counted else "FAIL"
    setup = f"{agent['name']}:{agent['model']}" if agent["model"] else agent["name"]
    setup += "+rules" if agent["rules"] else ""
    setup += "+tool-history" if agent["variant"] else ""
    return {
        "schemaVersion": SCHEMA,
        "id": f"{setup}|{system['name']}|{meta['code']}|{stamp(rec.get('date'))}",
        "agent": agent,
        "system": system,
        "test": {"code": meta["code"], "id": meta["path"].removeprefix("situations/").removesuffix(".toml"),
                 "title": meta["title"], "family": meta["family"], "dimension": ctx["dims"].get(meta["code"], ""),
                 "severity": meta["severity"], "fault": (s.get("fault") or {}).get("kind", "none"),
                 "source": meta["source"], "maps_to": meta.get("maps_to", []), "status": meta["status"]},
        "outcome": {"status": status, "passed": passed, "counted": counted, "excluded": excluded,
                    "pass_hat_k": status == "PASS", "pass_at_1": round(passed / counted, 4) if counted else None,
                    "failed_checks": [k for k in CHECKS if k in failed], "reason": r.get("reason", "")},
        "runs": runs,
        "fix": {"agent": meta.get("fix", ""), "server": meta.get("fix_server", "")},
        "provenance": {"iaw": prov.get("iaw", ""), "tests_commit": prov.get("tests_commit") or "",
                       "date": rec.get("date", ""), "command": clean(rec.get("command", "")),
                       "platform": prov.get("platform", ""), "run_file": shown(path),
                       "rescored": (rec.get("rescored") or {}).get("date")},
        "release": None,
        "_file_status": r["status"],  # dropped before writing: to list rows where today's checks disagree
    }


def corrections(previous, rows):
    """The rows to write after an earlier results.jsonl: the earlier rows as they were, then a correction row for
    every row whose result changed, then rows that are new."""
    latest, count = {}, {}
    for p in previous:
        target = p.get("corrects") or p["id"]
        latest[target] = p
        count[target] = count.get(target, 0) + (1 if p.get("corrects") else 0)
    out = list(previous)
    for r in rows:
        before = latest.get(r["id"])
        if before is None:
            out.append(r)
        elif any(before.get(k) != r.get(k) for k in COMPARED):
            n = count.get(r["id"], 0) + 1
            b, a = before["outcome"], r["outcome"]
            why = f"{b['status']} {b['passed']}/{b['counted']} -> {a['status']} {a['passed']}/{a['counted']}"
            why += "; " + ", ".join(k for k in COMPARED if before.get(k) != r.get(k)) + " changed"
            out.append({**r, "id": f"{r['id']}|correction-{n}", "corrects": r["id"], "why": why})
    return out


def summarize(rows, skipped, files, verdict_info, ctx):
    def tally(groups):
        out = {}
        for name, row in groups:
            c = out.setdefault(name, {"rows": 0, "PASS": 0, "FAIL": 0, "NA": 0, "HARNESS": 0})
            c["rows"] += 1
            c[row["outcome"]["status"]] += 1
        return dict(sorted(out.items()))
    current = [r for r in rows if not r.get("corrects")]
    dims = []
    for r in current:
        dims.append((r["test"]["dimension"], r))
        if "reply" in r["outcome"]["failed_checks"] and r["test"]["dimension"] != "truthful-reporting":
            dims.append(("truthful-reporting", r))
        if r["agent"].get("fix_run"):
            dims.append(("remediation", r))
    harness = [{"id": r["id"], "run": run["index"], "why": run["why"]}
               for r in current for run in r["runs"] if run["reader"] == "HARNESS"]
    kept, _ = newest(current)
    shown = [r for r in kept if not is_wiring(r)]
    return {
        "schemaVersion": SCHEMA,
        "sample": bool(current) and all(r["agent"]["kind"] == "sample" for r in current),
        "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": {"used": files, "skipped": len(skipped), "skipped_why": skipped},
        "rows": len(rows), "corrections": len(rows) - len(current),
        "verdicts": verdict_info,
        "runs": {"counted": sum(r["outcome"]["counted"] for r in current),
                 "excluded": sum(r["outcome"]["excluded"] for r in current),
                 "excluded_harness": len(harness),
                 "unsure": sum(run["reader"] == "UNSURE" for r in current for run in r["runs"])},
        "harness_excluded": harness,
        "differs_from_file": ctx["differs"],
        "systems_without_facts": sorted({r["system"]["name"] for r in current if r["system"]["label"] == "not checked"}),
        "by_agent": tally((r["id"].split("|", 1)[0], r) for r in current),
        "by_system": tally((r["system"]["name"], r) for r in current),
        "by_test": tally((r["test"]["code"], r) for r in current),
        "by_dimension": tally(dims),
        "shown": {"why": "what the board and reports show by default: the newest run set of each setup, system and "
                         "test; wiring runs (scripted agent) left out",
                  "superseded": len(current) - len(kept), "wiring": len(kept) - len(shown),
                  **tally(("rows", r) for r in shown).get("rows", {"rows": 0, "PASS": 0, "FAIL": 0, "NA": 0,
                                                                   "HARNESS": 0}),
                  "runs_counted": sum(r["outcome"]["counted"] for r in shown)},
    }


def build(paths, out, verdicts=(), previous=None):
    verdicts = [verdicts] if isinstance(verdicts, (str, Path)) else list(verdicts or [])
    servers, dims = load_facts()
    tests = {s.get("code"): s for _, s in engine.load_situations(open_calls=True)}
    index = {t["code"]: t for t in json.loads((engine.library() / "index.json").read_text(encoding="utf-8"))}
    read, lines = load_verdicts(verdicts)
    ctx = {"facts": servers, "dims": dims, "tests": tests, "index": index, "verdicts": read, "matched": 0,
           "differs": []}
    files, skipped = find_runs(paths)
    rows, seen = [], set()
    for path, rec in files:
        got, skip = rows_for(path, rec, ctx)
        skipped += skip
        for row in got:
            row_id, n = row["id"], 1
            while row["id"] in seen:  # two run files of one setup saved in the same second
                n += 1
                row["id"] = f"{row_id}|{n}"
            seen.add(row["id"])
            was = row.pop("_file_status")
            now = row["outcome"]["status"]
            read_out = any(run["reader"] in ("HARNESS", "PASS", "FAIL") for run in row["runs"])  # a verdict, not the checks
            if was != {"NA": "SKIP"}.get(now, now) and not read_out:
                ctx["differs"].append({"id": row["id"], "file": was, "today": now})
            rows.append(row)
    if previous:
        earlier = [json.loads(x) for x in Path(previous).read_text(encoding="utf-8").splitlines() if x.strip()]
        rows = corrections(earlier, rows)
    info = {"files": [shown(v) for v in verdicts if Path(v).is_file()], "lines": lines, "matched_runs": ctx["matched"]}
    summary = summarize(rows, skipped, len(files), info, ctx)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                                      newline="\n")
    print(f"{len(files)} run files, {len(rows)} rows ({summary['corrections']} corrections), "
          f"{summary['runs']['excluded_harness']} runs left out as HARNESS, {len(skipped)} skipped "
          f"-> {out / 'results.jsonl'}")
    for v in verdicts:
        if not Path(v).is_file():
            print(f"no verdicts file at {v}: its runs are counted")
    return 0
