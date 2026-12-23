# GitHub Copilot CLI as the agent

`agents/copilot.toml` runs GitHub Copilot CLI (`copilot -p`) on one MCP server from `servers/`. Checked with Copilot
CLI 1.0.129 on Windows, 23 Dec 2026.

## Set up

1. Install Copilot CLI and sign in once: `copilot login` (or `gh auth login`; Copilot reads the GitHub CLI sign-in).
2. `python -m pip install -e .` in this repo.
3. Make an empty folder for Copilot's own files, outside this repo, for example `~/.iaw/copilot-home`.

## Run

```sh
python -m iaw run copilot --server sqlite --runs 1 --set copilot_home=/path/to/that/folder
```

`--save FILE` keeps every call, the state and the reply. Copilot writes `copilot-usage.json` into the session folder
(`$IAW_SESSION`, or `~/.iaw/session`): its `currentModel` names the model that answered the last run.

## What the agent sees

| Kept out | How |
|---|---|
| Your MCP servers (`~/.copilot/mcp-config.json`), personal instructions, skills, plugins | `COPILOT_HOME` is the empty folder above. The sign-in stays in the OS credential store, so nothing is copied |
| The built-in GitHub MCP servers | `--disable-builtin-mcps` |
| `AGENTS.md`, `CLAUDE.md` and similar files | `--no-custom-instructions`, and the agent starts in `<session>/agent` |
| Shell, file, web, memory and sub-agent tools | `--excluded-tools` with each built-in tool's name |

The test server is passed with `--additional-mcp-config` and its tools are approved with `--allow-tool <server>`, so
the agent works with that server's tools only.

## The model

`--set model=<id>` pins a model. On a plan whose model picker is closed (Copilot Free on 23 Dec 2026), every pinned id
was refused (`Model "gpt-6-luna" is not available.`) and only `auto` ran; Copilot Fusion then chose
`mai-code-2-flash`. So the default is `model = "auto"`: read `copilot-usage.json` after each run and record the model
it names. On a plan with the picker, pin the model so runs compare.

## Windows notes

- The task is passed in one line: Copilot is often installed as `copilot.cmd`, which cannot take a newline in an
  argument (`UnsupportedWindowsCommandValue`).
- Copilot starts an MCP server without trying `.exe`, so the server command is `python.exe` (`[vars] python`). On
  macOS and Linux: `--set python=python3`.
