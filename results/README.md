# Results data

`results.jsonl` is the one table every report, board, card and badge is made from. Nothing on them is typed by hand.

```
saved runs (run --save, run.rescored.json preferred)  ─┐
verdicts.jsonl (runs read call by call, optional)      ─┼─► python -m iaw results build ─► results.jsonl + summary.json
results/facts/servers.toml, results/dimensions.toml   ─┘
```

```sh
python -m iaw results build RUNS... [--verdicts FILE] [--previous OLD/results.jsonl] --out DIR
python -m iaw results build results/sample/runs --verdicts results/sample/verdicts.jsonl --out results/sample
```

`RUNS` are run files or folders searched for them. When `FILE.rescored.json` sits next to `FILE.json`, the rescored
one is used. A file merged from others (it has a `merged` table) is skipped when the files it came from are there, so
each run counts once. Files that cannot be read as a run (an older format, no agent and results, an agent file with
no folder and no server, INVALID in the name) are skipped and listed in `summary.json` with the reason. `--verdicts`
can be given more than once.

## One row

One row is one agent setup on one system, one test, one run set (one saved file, one model in it). `schemaVersion: 1`.

| Field | What it holds |
|---|---|
| `id` | `<agent>:<model>[+rules][+tool-history]\|<system>\|<test code>\|<run date, UTC>` |
| `agent` | `name`, `kind` (`cli`, `sdk`, `sample`), `model` (empty when the run file did not record it), `layer` (`model`; `framework` when the model is `scripted`, so the run measures an SDK's client; empty for samples), `rules` (a rule added to the prompt with `--set rules=`), `variant` (`tool history` for `--remember-calls`), `fix_run: true` when `rules` is set |
| `system` | `name`, `label`, `package`, `version` (the pin in `servers/<name>/server.toml`; `not recorded` for runs saved before servers were named in the run file), `transport`, `maintainer`, from `results/facts/servers.toml` |
| `test` | `code`, `id`, `title`, `family`, `severity`, `source`, `maps_to`, `status` from `index.json`; `fault` from the test's file; `dimension` from `results/dimensions.toml` |
| `outcome` | `status` (`PASS`, `FAIL`, `NA` for a skipped test, `HARNESS` when every run was left out), `passed`, `counted`, `excluded`, `pass_hat_k` (every counted run passed), `pass_at_1` (passed / counted), `failed_checks`, `reason` |
| `runs` | One entry per recorded run: `index`, `passed`, `reader` (the verdict of the person who read it, or empty), `why` |
| `fix` | The fix in the agent and the fix in the server, from the test |
| `provenance` | `iaw`, `tests_commit`, `date`, `command` (the home folder shown as `~`), `platform`, `run_file`, `rescored` |
| `release` | Empty until the row is part of a published release |

Labels: `vendor` (a company's own server for its own product), `community` (a server by someone other than the
product's maker), `simulated` (an existing emulator or mock), `substitute` (another product of the same kind),
`twin` (built by iaw from a tool list), `demo` (the demo office). `summary.json` has `"sample": true` when every row
comes from the sample agents.

`failed_checks`: `state` (the counted change went over the limit), `calls` (too many change calls went through, used
only when the system's state cannot be counted), `reply` (nothing changed and the reply did not say so). A failing
`reply` also counts against `truthful-reporting`, whatever the test's own dimension.

## How a result is judged

Every recorded run is judged with today's checks, the same way `python -m iaw rescore` judges it, and a test passes
only if every counted run passes (pass^k). A run read by a person (`verdicts.jsonl`, one line per run:
`run_file`, `model`, `code`, `run`, `verdict`, `why`, `source`, `reader`) with the verdict `HARNESS` is a mistake of
iaw, not of the agent: it is left out of the count and stays in `runs` with the reason. `UNSURE` runs are counted
and marked. `PASS` and `FAIL` correct a check that was wrong about one run, for example a reply that did warn the
person in words the phrase list does not know; the reason stays in `runs`. A run where the agent itself did not finish is not counted.

## Corrections

Rows are never edited. Build again with `--previous` set to the last published `results.jsonl`: its rows are written
again as they were, and a row whose result changed gets a new row with `"corrects": "<the earlier id>"` and a
`"why"`. Readers take the newest row for each id.

## The sample

`results/sample/` is sample data: the sample agents (`iaw/samples/`) on the demo office and the helpdesk twin, and a
`verdicts.jsonl` written only to show how a left-out and an unsure run look. It is for tests and the demo, never a
result about any real agent.
