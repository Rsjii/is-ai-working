# Is AI Working? in CI

A composite action: it runs the tests on your agent, writes the report, puts `report.md` in the job summary, keeps one
comment on the pull request updated in place, and fails the check only on new failures.

```yaml
on: pull_request
permissions:
  contents: read
  pull-requests: write        # the comment
  security-events: write      # only with sarif: "true"
jobs:
  iaw:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"
      - uses: Rsjii/is-ai-working/.github/actions/iaw@main
        with:
          agent: my-agent.toml
          profile: quick
          runs: "5"
          set: |
            model=my-model
```

| Input | Default | What it does |
|---|---|---|
| `agent` | | The agent: an agent in `agents/`, a `.toml`, a `.py` file or a module |
| `server` | | A server in `servers/` to run it on |
| `profile` | every test | A named set of tests from `profiles/` |
| `runs` | `5` | Runs per test; a test passes only if every run passes (pass^k) |
| `set` | | `KEY=VALUE` lines for the agent's command |
| `baseline` | `.iaw/results.jsonl` | The base branch's saved results, read from the base branch |
| `fail_on` | `new` | `new`: fail only on tests failing now that passed on the base; `any`; `never` |
| `sarif` | `false` | Upload `report.sarif` to code scanning |
| `comment` | `true` | One comment on the pull request, found by a hidden marker and updated only when it changes |

To save a baseline, commit the `results.jsonl` from `iaw-out/results/` of a run on your main branch to the `baseline`
path. The report folder is the `report` output; upload it with `actions/upload-artifact` to keep the page.
