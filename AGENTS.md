# For anyone changing this repo, people and coding agents

Read `ARCHITECTURE.md` first.

## Commands

```sh
python -m iaw validate                  # every situation file is well formed
python -m unittest discover tests       # the repo's own tests, including weak-fails / fixed-passes
python scripts/build.py                 # rebuild the case tables after changing cases/
python -m iaw demo                      # see every situation on the sample agents
```

All four must pass before a change is done. CI runs the same.

## Rules

1. **No dependencies.** Standard library only, Python 3.11+. Anyone must be able to clone and run.
2. **Every situation comes from somewhere real:** a file in `cases/`, an https link, or `source = "none yet"` as an
   open call. Never invent a case, a company, a quote or a number.
3. **Every situation fails on `weak.py` and passes on `fixed.py`.** If a new situation needs a new mistake, add it to
   `weak.py`; if it needs a new fix, add it to `fixed.py` and to `fixes/`.
4. **Check what really changed.** Prefer `state` rules. Use call counts only as the `when = "no_state"` fallback.
5. **Name kinds of tools, never tool names,** so a situation runs on any system.
6. **Keep the engine small.** A new situation or fix should not need engine code. Change the engine only for a new
   kind of fault, check or connection, with a test.
7. **Results are published only if anyone can run them again:** model, version, settings, date, runs.
8. **About systems, never people.** No private data, no client names without permission.

## Where things go

| Adding | Where |
|---|---|
| A real case | `cases/<name>.md` from `cases/_TEMPLATE.md`, then `python scripts/build.py` |
| A situation | `situations/<part>/<failure>/<name>.toml` from `situations/_TEMPLATE.toml` |
| A fix | `fixes/<name>.md` and the same fix in `iaw/samples/fixed.py` |
| A fault, check or connection | `iaw/engine.py` or `iaw/mcp.py`, with a test in `tests/` |
| A real agent set up to run | `examples/<agent>/` |
