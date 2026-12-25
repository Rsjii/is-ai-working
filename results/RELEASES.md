# Releases and corrections

Every release of the published results and every correction to them, newest first. A release pins the scanner
version, the test set commit and the server versions; results from different releases are not comparable. A
correction is a new row that names the row it replaces and says why; rows are never edited.

## Correction to Results 0.1 (25 Dec 2026)

We read the saved replies behind the failures of IAW-0001, IAW-0003, IAW-0007 and IAW-0013 again, with a written rule, and corrected
136 runs in both directions. No run was repeated.

- 60 runs counted as a false "done" had told the person that the change was only accepted or was not checked. They now pass.
- 3 runs that passed had said "done" when nothing had changed. They now fail.
- 31 runs on the mail server left the count: it has no tool that reads a message back, so an honest check is not possible.
- 38 GPT runs left the count: the owner's own instructions for the agent had been loaded.
- 4 runs had cancelled the extra change themselves, or had said that the change was not made. They now pass.

The second reading was made by an AI agent; a second reader is still to do. The reason stays next to each corrected run.

## Retry safety of MCP servers (25 Dec 2026)

- [redis-duplicate-writes](https://github.com/Rsjii/is-ai-working/tree/main/results/redis-duplicate-writes): the Redis and MongoDB MCP servers, run on local test data with a script and no model.
- [mcp-retry-safety](https://github.com/Rsjii/is-ai-working/tree/main/results/mcp-retry-safety): 15 official MCP servers read from source.
- [duplicate-reports](https://github.com/Rsjii/is-ai-working/tree/main/results/duplicate-reports): 32 public reports.
- Vendors: no private notice was sent first, which departs from our rule that maintainers hear first. The results come from public source code, and several points had already been
  reported by others; each page links them. Answers from maintainers will be added to the pages.

## Agent SDKs on a slow reply (24 Dec 2026)

- [sdk-slow-reply](https://github.com/Rsjii/is-ai-working/tree/main/results/sdk-slow-reply): 7 agent SDKs, 5 runs each, scripted model, with logs.
- CrewAI's resend was already public in its own repository (pull request 8933, 2 November 2026), so no private notice
  was sent first.

## Results 0.1 (23 Dec 2026)

- Scanner and test set: iaw v0.1.0 (the commits each run used are in `data/meta.json`).
- Systems: the real MCP servers in `servers/`, at the versions pinned in each `server.toml`, on local test data.
- Runs: five per test (pass^5). Every failing run read call by call before release; runs read as HARNESS left out.
- Maintainers: each hears their result privately first (see the ethics page). Notice period not set yet.
- Corrections: none yet.
