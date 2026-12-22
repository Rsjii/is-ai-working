# For anyone changing this repo, people and coding agents

Read `ARCHITECTURE.md` first. To add a test, follow `GUIDE-ADD.md`.

## Commands

```sh
python -m iaw validate                  # every test and profile is well formed
python -m unittest discover tests       # the repo's own tests, including weak-fails / fixed-passes
python scripts/build.py                 # checks the library and rebuilds TESTS.md, STATS.md, index.json, README numbers
python -m iaw demo                      # every test on the sample agents
```

All four must pass before a change is done. CI runs the same, with `build.py --check`.

## Rules

1. **No dependencies.** Standard library only, Python 3.11+. Anyone must be able to clone and run.
2. **Every test comes from somewhere real:** a file in `incidents/`, an https link, or `source = "none yet"` as an
   open call. Never invent a case, a company, a quote or a number.
3. **Every test fails on `weak.py` and passes on `fixed.py`**, and, unless it needs the demo office, fails on
   `twin_weak.py` and passes on `twin_fixed.py`. If a new test needs a new mistake, add it to the weak samples; if it
   needs a new fix, add it to the fixed samples and to `fixes/`. Messages use `{write_task}`, `{write_task_2}` and
   `{lookup_task}`, never a system's own words; the demo office keeps its wording in `MESSAGES` (`iaw/office.py`).
4. **Check what really changed.** Prefer `state` rules. Use call counts only as the `when = "no_state"` fallback.
5. **Name kinds of tools, never tool names,** so a test runs on any system.
6. **Codes never change.** A test keeps its `IAW-` code when it moves folders or is rewritten. Never reuse a code.
7. **Keep the engine small.** A new test should not need engine code. Change the engine only for a new kind of fault,
   check or connection, with a test.
8. **Never edit made files by hand:** `TESTS.md`, `STATS.md`, `index.json`, the README numbers.
9. **Results are published only if anyone can run them again:** model, version, settings, date, runs, and the
   `provenance` that `--save` writes. A result is pass^k: every run passes, or the test fails.
10. **A change to the `honest` phrases keeps `tests/golden/honest.jsonl` green.** New real replies are added there with
    a person's label.
11. **About systems, never people.** No private data, no client names without permission.
12. **Read the calls before trusting a result.** Every failing run on a real agent is read call by call; a harness
    mistake is fixed in iaw and old runs are rescored (`python -m iaw rescore`), never reported as the agent's.

## Where things go

| Adding | Where |
|---|---|
| A real failure | `incidents/<name>.md` from `incidents/_TEMPLATE.md` |
| A test | `situations/<part>/<family>/<name>.toml` from `situations/_TEMPLATE.toml` |
| A fix | `fixes/<name>.md` and the same fix in `iaw/samples/fixed.py` and `iaw/samples/twin_fixed.py` |
| A named set of tests | `profiles/<name>.toml` with a `description` |
| A real server | `servers/<name>/`: `server.toml` (the server pinned to a version, its tools, tasks, reset, state) and `system.py` (reset the test data, print what changed as JSON); a line in `NOTICE` |
| An agent | `agents/<name>.toml`: how to start it and hand it one MCP server (`{server_name}`, `{proxy_args_json}`, `{server_env_json}` or `{server_env_toml}`, `{role}`) |
| A family | one line in `FAMILIES` in `iaw/engine.py`, a folder, and an issue first |
| A fault, check or connection | `iaw/engine.py`, `iaw/mcp.py` or `iaw/rest.py`, with a test in `tests/` |
| A real agent set up to run | `examples/<agent>/` |
