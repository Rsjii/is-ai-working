# Antigravity CLI as the agent

`agents/antigravity.toml` runs Antigravity CLI (`agy -p`) on one MCP server from `servers/`. Checked with `agy` 1.6.2
on Windows, 23 Dec 2026. (Gemini CLI's service moved to Antigravity CLI; `agents/gemini.toml` is kept as it was.)

## Set up

1. Install `agy` and sign in once by running `agy`.
2. `python -m pip install -e .` in this repo.
3. Make a folder for the agent's home, outside this repo, for example `~/.iaw/agy-home`, and copy one file into it from
   your own home: `.gemini/antigravity-unified-session` (an empty marker; the sign-in itself stays in the OS
   credential store). Check it: with `USERPROFILE` and `HOME` set to that folder, `agy models` lists your models.

## Run

```sh
python -m iaw run antigravity --server sqlite --runs 1 --set agy_home=/path/to/that/folder
```

`--save FILE` keeps every call, the state and the reply.

## What the agent sees

| Kept out | How |
|---|---|
| Your MCP servers (`~/.gemini/config/mcp_config.json`), settings, plugins, conversations | `USERPROFILE` and `HOME` point at the folder above, so `agy` reads its files there |
| A shared `agy` server you may have running | `--no-server` |
| Shell commands, file reads and writes, URLs | `--settings` with `deny` rules: `command(*)`, `unsandboxed(*)`, `read_file(*)`, `write_file(*)`, `read_url(*)`, `execute_url(*)`, `download_url(*)` |

The test server is written to `<session>/agent/.agents/mcp_config.json` (the workspace's MCP file) before each run, and
`allow: ["mcp(<server>/*)"]` lets the agent call its tools without asking. A tool that needs approval in a headless
run is refused, not asked, so the rule is needed.

## The model

`model = "gemini-helium-high"`, the model `agy` showed on 22 Dec 2026. `agy models` lists the slugs on your account;
pin another with `--set model=<slug>`. An unknown slug stops the run with an error, so the pinned model is the one used.

## Limits

- Over HTTP: no `http_command` yet. `agy` takes a remote server as `"serverUrl"` in the same MCP file.
- A trial account has a small quota: start with `--only <code> --runs 1`.
