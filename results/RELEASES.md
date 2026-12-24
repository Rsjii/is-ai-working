# Releases and corrections

Every release of the published results and every correction to them, newest first. A release pins the scanner
version, the test set commit and the server versions; results from different releases are not comparable. A
correction is a new row that names the row it replaces and says why; rows are never edited.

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
